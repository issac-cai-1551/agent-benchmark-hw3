import json
from pathlib import Path

SERVER_CODE = '''"""In-memory request router for Ticket Service (v1.0.0)."""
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


class TicketService:
    def __init__(self, seed_path: str | Path = "data/seed_tickets.json"):
        raw = json.loads(Path(seed_path).read_text("utf-8"))
        self._tickets = [dict(item) for item in raw]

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
            if not isinstance(body, dict):
                return _err(400, "INVALID_ARGUMENT")
            title = body.get("title")
            prio = body.get("priority")
            if not isinstance(title, str) or not title.strip() or prio not in VALID_PRIORITIES:
                return _err(400, "INVALID_ARGUMENT")
            ticket = {
                "id": self._next_id(),
                "title": title.strip(),
                "priority": prio,
                "status": "open",
            }
            self._tickets.append(ticket)
            return 201, {"ticket": dict(ticket)}

        if m == "GET" and path == "/v1/tickets":
            if not set(q).issubset({"page", "per_page"}):
                return _err(400, "INVALID_PAGE")
            page = 1 if q.get("page") is None else _parse_int(q["page"])
            per_page = 10 if q.get("per_page") is None else _parse_int(q["per_page"])
            if page is None or per_page is None or page < 1 or not (1 <= per_page <= 50):
                return _err(400, "INVALID_PAGE")
            ordered = sorted(self._tickets, key=lambda x: x["id"])
            start = (page - 1) * per_page
            items = [dict(t) for t in ordered[start : start + per_page]]
            return 200, {
                "items": items,
                "page": page,
                "per_page": per_page,
                "total": len(ordered),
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

SDK_CODE = '''"""Typed client wrapper for TicketService (v1.0.0)."""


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

    def create_ticket(self, title: str, priority: str = "normal") -> dict:
        st, data = self._service.handle(
            "POST", "/v1/tickets", body={"title": title, "priority": priority}
        )
        return self._unwrap(st, data)["ticket"]

    def list_tickets(self, page: int = 1, per_page: int = 10) -> dict:
        st, data = self._service.handle(
            "GET", "/v1/tickets", query={"page": page, "per_page": per_page}
        )
        return self._unwrap(st, data)

    def get_stats(self) -> dict:
        st, data = self._service.handle("GET", "/v1/tickets/stats")
        return self._unwrap(st, data)
'''

OPENAPI_DOC = {
    "openapi": "3.1.0",
    "info": {"title": "Ticket Service API", "version": "1.0.0"},
    "paths": {
        "/v1/tickets": {
            "post": {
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
                        "description": "Created",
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
                    "400": {"description": "Invalid argument"},
                },
            },
            "get": {
                "parameters": [
                    {"name": "page", "in": "query", "required": False, "schema": {"type": "integer", "minimum": 1}},
                    {
                        "name": "per_page",
                        "in": "query",
                        "required": False,
                        "schema": {"type": "integer", "minimum": 1, "maximum": 50},
                    },
                ],
                "responses": {
                    "200": {
                        "description": "Paginated tickets",
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["items", "page", "per_page", "total"],
                                    "properties": {
                                        "items": {"type": "array", "items": {"type": "object"}},
                                        "page": {"type": "integer"},
                                        "per_page": {"type": "integer"},
                                        "total": {"type": "integer"},
                                    },
                                }
                            }
                        },
                    },
                    "400": {"description": "Invalid page parameters"},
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
        "INVALID_PAGE,400,false,GET /v1/tickets",
        "NOT_FOUND,404,false,*",
    ]
) + "\n"

Path("server/api.py").write_text(SERVER_CODE, encoding="utf-8", newline="\n")
Path("client/sdk.py").write_text(SDK_CODE, encoding="utf-8", newline="\n")
Path("spec/openapi.json").write_text(json.dumps(OPENAPI_DOC, indent=2) + "\n", encoding="utf-8", newline="\n")
Path("docs/error_codes.csv").write_text(ERROR_CSV, encoding="utf-8", newline="\n")
