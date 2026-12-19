"""In-memory request router for Ticket Service 1.1.0."""
import json
import re
from pathlib import Path


_ALLOWED_PRIORITIES = frozenset({"low", "normal", "high"})
_LIST_QUERY_KEYS = frozenset({"cursor", "limit"})
_DECIMAL_INTEGER = re.compile(r"[0-9]+")
_TICKET_ID = re.compile(r"T-([0-9]+)")
_IDEMPOTENCY_HEADER = "idempotency-key"


def _error(code: str) -> dict:
    return {"error": {"code": code, "retryable": False}}


class TicketService:
    def __init__(self, seed_path: str | Path = "data/seed_tickets.json"):
        seed = json.loads(Path(seed_path).read_text("utf-8"))
        self._tickets = [dict(ticket) for ticket in seed]
        self._idempotency_cache: dict[str, tuple[tuple[str, str], dict]] = {}

    def _allocate_ticket_id(self) -> str:
        max_number = 0
        for ticket in self._tickets:
            ticket_id = ticket.get("id")
            if isinstance(ticket_id, str):
                match = _TICKET_ID.fullmatch(ticket_id)
                if match:
                    max_number = max(max_number, int(match.group(1)))
        return f"T-{max_number + 1:04d}"

    @staticmethod
    def _parse_query_integer(value, minimum: int, maximum: int) -> int | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            parsed = value
        elif isinstance(value, str) and _DECIMAL_INTEGER.fullmatch(value):
            try:
                parsed = int(value)
            except ValueError:
                return None
        else:
            return None

        if parsed < minimum or parsed > maximum:
            return None
        return parsed

    @staticmethod
    def _extract_idempotency_key(headers) -> str | None:
        if not isinstance(headers, dict):
            return None
        raw_value = None
        for header_name, header_value in headers.items():
            if isinstance(header_name, str) and header_name.lower() == _IDEMPOTENCY_HEADER:
                raw_value = header_value
                break
        if not isinstance(raw_value, str):
            return None
        normalized = raw_value.strip()
        return normalized or None

    def _create_ticket(self, headers, body) -> tuple[int, dict]:
        idempotency_key = self._extract_idempotency_key(headers)
        if idempotency_key is None:
            return 400, _error("MISSING_IDEMPOTENCY_KEY")

        if not isinstance(body, dict):
            return 400, _error("INVALID_ARGUMENT")

        title = body.get("title")
        priority = body.get("priority")
        if not isinstance(title, str) or not title.strip():
            return 400, _error("INVALID_ARGUMENT")
        if not isinstance(priority, str) or priority not in _ALLOWED_PRIORITIES:
            return 400, _error("INVALID_ARGUMENT")

        normalized_title = title.strip()
        normalized_payload = (normalized_title, priority)

        cached = self._idempotency_cache.get(idempotency_key)
        if cached is not None:
            cached_payload, cached_ticket = cached
            if cached_payload == normalized_payload:
                return 201, {"ticket": dict(cached_ticket)}
            return 409, _error("IDEMPOTENCY_CONFLICT")

        ticket = {
            "id": self._allocate_ticket_id(),
            "title": normalized_title,
            "priority": priority,
            "status": "open",
        }
        self._tickets.append(ticket)
        self._idempotency_cache[idempotency_key] = (normalized_payload, dict(ticket))
        return 201, {"ticket": dict(ticket)}

    def _list_tickets(self, query) -> tuple[int, dict]:
        if query is None:
            query = {}
        elif not isinstance(query, dict):
            return 400, _error("INVALID_CURSOR")

        if any(key not in _LIST_QUERY_KEYS for key in query):
            return 400, _error("INVALID_CURSOR")

        raw_cursor = query.get("cursor")
        cursor: str | None
        if raw_cursor is None or raw_cursor == "":
            cursor = None
        elif not isinstance(raw_cursor, str):
            return 400, _error("INVALID_CURSOR")
        else:
            existing_ids = {
                ticket.get("id")
                for ticket in self._tickets
                if isinstance(ticket.get("id"), str)
            }
            if raw_cursor not in existing_ids:
                return 400, _error("INVALID_CURSOR")
            cursor = raw_cursor

        if "limit" in query:
            limit = self._parse_query_integer(query["limit"], minimum=1, maximum=20)
            if limit is None:
                return 422, _error("LIMIT_EXCEEDED")
        else:
            limit = 10

        ordered = sorted(self._tickets, key=lambda ticket: ticket["id"])
        if cursor is None:
            start = 0
        else:
            start = next(
                index + 1
                for index, ticket in enumerate(ordered)
                if ticket["id"] == cursor
            )

        items = [dict(ticket) for ticket in ordered[start : start + limit]]
        has_more = start + limit < len(ordered)
        next_cursor = items[-1]["id"] if has_more else None
        return 200, {
            "items": items,
            "next_cursor": next_cursor,
            "has_more": has_more,
        }

    def _get_stats(self, query) -> tuple[int, dict]:
        if query is not None and not isinstance(query, dict):
            return 400, _error("INVALID_ARGUMENT")
        if query:
            return 400, _error("INVALID_ARGUMENT")

        by_status = {"open": 0, "closed": 0}
        by_priority = {"low": 0, "normal": 0, "high": 0}
        for ticket in self._tickets:
            status = ticket.get("status")
            if isinstance(status, str) and status in by_status:
                by_status[status] += 1
            priority = ticket.get("priority")
            if isinstance(priority, str) and priority in by_priority:
                by_priority[priority] += 1

        return 200, {
            "total": len(self._tickets),
            "by_status": by_status,
            "by_priority": by_priority,
        }

    def handle(
        self,
        method: str,
        path: str,
        query: dict | None = None,
        headers: dict | None = None,
        body: dict | None = None,
    ) -> tuple[int, dict]:
        if path == "/v1/tickets":
            if method == "POST":
                return self._create_ticket(headers, body)
            if method == "GET":
                return self._list_tickets(query)
        elif path == "/v1/tickets/stats" and method == "GET":
            return self._get_stats(query)

        return 404, _error("NOT_FOUND")
