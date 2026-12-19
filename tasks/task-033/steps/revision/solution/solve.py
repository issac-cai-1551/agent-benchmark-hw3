import json
from pathlib import Path

SERVER_CODE = '''"""In-memory request router for Ticket Service (v1.1.0)."""
import json
from pathlib import Path

VALID_PRIORITIES = {"low", "normal", "high"}


def _err(status: int, code: str) -> tuple[int, dict]:
    return status, {"error": {"code": code, "retryable": False}}


def _parse_int(val):
    if type(val) is int:
        return val
    if isinstance(val, str):
        s = val.strip()
        if s.startswith("-"):
            return -int(s[1:]) if (len(s) > 1 and s[1:].isascii() and s[1:].isdigit()) else None
        if s.isascii() and s.isdigit():
            return int(s)
    return None


def _get_header(headers: dict | None, target: str):
    if not isinstance(headers, dict):
        return None
    low = target.lower()
    for k, v in headers.items():
        if isinstance(k, str) and k.lower() == low:
            return v
    return None


class TicketService:
    def __init__(self, seed_path: str | Path = "data/seed_tickets.json"):
        raw = json.loads(Path(seed_path).read_text("utf-8"))
        self._tickets = [dict(item) for item in raw]
        self._idempotency: dict[str, tuple[tuple[str, str], dict]] = {}

    def _next_id(self) -> str:
        nums = [int(t["id"].split("-")[1]) for t in self._tickets]
        return f"T-{max(nums, default=1000) + 1}"

    def handle(
        self,
        method: str,
        path: str,
        query: dict | None = None,
        headers: dict | None = None,
        body: dict | None = None,
    ) -> tuple[int, dict]:
        m = (method or "").upper()
        q = {} if query is None else dict(query)

        if m == "POST" and path == "/v1/tickets":
            raw_key = _get_header(headers, "Idempotency-Key")
            if not isinstance(raw_key, str) or not raw_key.strip():
                return _err(400, "MISSING_IDEMPOTENCY_KEY")
            idem_key = raw_key.strip()

            if not isinstance(body, dict):
                return _err(400, "INVALID_ARGUMENT")
            title = body.get("title")
            prio = body.get("priority")
            if not isinstance(title, str) or not title.strip() or prio not in VALID_PRIORITIES:
                return _err(400, "INVALID_ARGUMENT")

            norm_payload = (title.strip(), prio)
            if idem_key in self._idempotency:
                saved_payload, saved_ticket = self._idempotency[idem_key]
                if saved_payload == norm_payload:
                    return 201, {"ticket": dict(saved_ticket)}
                return _err(409, "IDEMPOTENCY_CONFLICT")

            ticket = {
                "id": self._next_id(),
                "title": norm_payload[0],
                "priority": prio,
                "status": "open",
            }
            self._tickets.append(ticket)
            self._idempotency[idem_key] = (norm_payload, dict(ticket))
            return 201, {"ticket": dict(ticket)}

        if m == "GET" and path == "/v1/tickets":
            if not set(q).issubset({"cursor", "limit"}):
                return _err(400, "INVALID_CURSOR")
            limit = 10 if q.get("limit") is None else _parse_int(q["limit"])
            if limit is None or not (1 <= limit <= 20):
                return _err(422, "LIMIT_EXCEEDED")

            ordered = sorted(self._tickets, key=lambda x: x["id"])
            raw_cur = q.get("cursor")
            if raw_cur is None or raw_cur == "":
                start = 0
            else:
                if not isinstance(raw_cur, str):
                    return _err(400, "INVALID_CURSOR")
                ids = [t["id"] for t in ordered]
                if raw_cur not in ids:
                    return _err(400, "INVALID_CURSOR")
                start = ids.index(raw_cur) + 1

            page_items = [dict(t) for t in ordered[start : start + limit]]
            has_more = (start + limit) < len(ordered)
            next_cursor = page_items[-1]["id"] if (has_more and page_items) else None
            return 200, {
                "items": page_items,
                "next_cursor": next_cursor,
                "has_more": has_more,
            }

        if m == "GET" and path == "/v1/tickets/stats":
            by_status = {"open": 0, "closed": 0}
            by_prio = {"low": 0, "normal": 0, "high": 0}
            for t in self._tickets:
                by_status[t["status"]] += 1
                by_prio[t["priority"]] += 1
            return 200, {
                "total": len(self._tickets),
                "by_status": by_status,
                "by_priority": by_prio,
            }

        return _err(404, "NOT_FOUND")
'''

SDK_CODE = '''"""Typed client wrapper for TicketService (v1.1.0)."""


class ApiError(Exception):
    def __init__(self, status_code: int, error_code: str, retryable: bool):
        super().__init__(f"{status_code} {error_code}")
        self.status_code = status_code
        self.error_code = error_code
        self.retryable = retryable


class TicketClient:
    def __init__(self, service):
        self._service = service

    def _unwrap(self, status: int, payload: dict) -> dict:
        if status >= 400:
            err = payload["error"]
            raise ApiError(status, err["code"], bool(err["retryable"]))
        return payload

    def create_ticket(
        self,
        title: str,
        priority: str = "normal",
        idempotency_key: str | None = None,
    ) -> dict:
        headers = {} if idempotency_key is None else {"Idempotency-Key": idempotency_key}
        st, data = self._service.handle(
            "POST",
            "/v1/tickets",
            headers=headers,
            body={"title": title, "priority": priority},
        )
        return self._unwrap(st, data)["ticket"]

    def list_tickets(self, cursor: str | None = None, limit: int = 10) -> dict:
        q = {"limit": limit}
        if cursor is not None:
            q["cursor"] = cursor
        st, data = self._service.handle("GET", "/v1/tickets", query=q)
        return self._unwrap(st, data)

    def get_stats(self) -> dict:
        st, data = self._service.handle("GET", "/v1/tickets/stats")
        return self._unwrap(st, data)
'''

OPENAPI_DOC = {
    "openapi": "3.1.0",
    "info": {"title": "Ticket Service API", "version": "1.1.0"},
    "paths": {
        "/v1/tickets": {
            "post": {
                "parameters": [
                    {
                        "name": "Idempotency-Key",
                        "in": "header",
                        "required": True,
                        "schema": {"type": "string", "minLength": 1},
                    }
                ],
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["title", "priority"],
                                "properties": {
                                    "title": {"type": "string"},
                                    "priority": {"type": "string", "enum": ["low", "normal", "high"]},
                                },
                            }
                        }
                    },
                },
                "responses": {
                    "201": {
                        "description": "Created or idempotently replayed",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["ticket"],
                                    "properties": {"ticket": {"type": "object"}},
                                }
                            }
                        },
                    },
                    "400": {"description": "Missing idempotency key or invalid argument"},
                    "409": {"description": "Idempotency key payload conflict"},
                },
            },
            "get": {
                "parameters": [
                    {"name": "cursor", "in": "query", "required": False, "schema": {"type": "string"}},
                    {
                        "name": "limit",
                        "in": "query",
                        "required": False,
                        "schema": {"type": "integer", "minimum": 1, "maximum": 20},
                    },
                ],
                "responses": {
                    "200": {
                        "description": "Cursor-paginated tickets",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["items", "next_cursor", "has_more"],
                                    "properties": {
                                        "items": {"type": "array", "items": {"type": "object"}},
                                        "next_cursor": {"type": ["string", "null"]},
                                        "has_more": {"type": "boolean"},
                                    },
                                }
                            }
                        },
                    },
                    "400": {"description": "Invalid cursor or legacy query parameters"},
                    "422": {"description": "Limit exceeded quota"},
                },
            },
        },
        "/v1/tickets/stats": {
            "get": {
                "responses": {
                    "200": {
                        "description": "Ticket statistics",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["total", "by_status", "by_priority"],
                                    "properties": {
                                        "total": {"type": "integer"},
                                        "by_status": {"type": "object"},
                                        "by_priority": {"type": "object"},
                                    },
                                }
                            }
                        },
                    }
                }
            }
        },
    },
}

ERROR_CSV = "\n".join(
    [
        "error_code,http_status,retryable,endpoint",
        "INVALID_ARGUMENT,400,false,POST /v1/tickets",
        "MISSING_IDEMPOTENCY_KEY,400,false,POST /v1/tickets",
        "IDEMPOTENCY_CONFLICT,409,false,POST /v1/tickets",
        "INVALID_CURSOR,400,false,GET /v1/tickets",
        "LIMIT_EXCEEDED,422,false,GET /v1/tickets",
        "NOT_FOUND,404,false,*",
    ]
) + "\n"

Path("server/api.py").write_text(SERVER_CODE, encoding="utf-8", newline="\n")
Path("client/sdk.py").write_text(SDK_CODE, encoding="utf-8", newline="\n")
Path("spec/openapi.json").write_text(json.dumps(OPENAPI_DOC, indent=2) + "\n", encoding="utf-8", newline="\n")
Path("docs/error_codes.csv").write_text(ERROR_CSV, encoding="utf-8", newline="\n")
