"""In-memory request router for Ticket Service (API contract 1.1.0)."""
import json
import re
from collections.abc import Mapping
from pathlib import Path


_DECIMAL_INT_RE = re.compile(r"[0-9]+")
_ID_SUFFIX_RE = re.compile(r"(\d+)$")
_VALID_PRIORITIES = {"low", "normal", "high"}
_VALID_STATUSES = ("open", "closed")
_VALID_PRIORITY_ORDER = ("low", "normal", "high")


def _error(status_code: int, error_code: str) -> tuple[int, dict]:
    """Build the uniform error envelope required by the API contract."""
    return status_code, {"error": {"code": error_code, "retryable": False}}


class TicketService:
    def __init__(self, seed_path: str | Path = "data/seed_tickets.json"):
        # Load the seed once into instance memory. Runtime mutations never touch
        # the seed file on disk.
        self._tickets = json.loads(Path(seed_path).read_text("utf-8"))
        # Maps stripped Idempotency-Key -> ((normalized_title, priority), ticket)
        self._idempotency: dict[str, tuple[tuple[str, str], dict]] = {}

    def handle(
        self,
        method: str,
        path: str,
        query: dict | None = None,
        headers: dict | None = None,
        body: dict | None = None,
    ) -> tuple[int, dict]:
        if method == "POST" and path == "/v1/tickets":
            return self._create_ticket(headers, body)
        if method == "GET" and path == "/v1/tickets":
            return self._list_tickets(query)
        if method == "GET" and path == "/v1/tickets/stats":
            return self._get_stats(query)
        return _error(404, "NOT_FOUND")

    @staticmethod
    def _parse_integer_value(value):
        """Parse an int or pure ASCII decimal-integer string.

        Booleans are explicitly rejected even though bool subclasses int in
        Python. Returns None when the value is not a supported integer.
        """
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        if isinstance(value, str) and _DECIMAL_INT_RE.fullmatch(value):
            try:
                return int(value)
            except ValueError:
                return None
        return None

    @staticmethod
    def _extract_idempotency_key(headers) -> str | None:
        """Return the stripped Idempotency-Key header, or None if invalid."""
        if not isinstance(headers, Mapping):
            return None
        for name, value in headers.items():
            if isinstance(name, str) and name.lower() == "idempotency-key":
                if not isinstance(value, str):
                    return None
                key = value.strip()
                return key or None
        return None

    def _next_ticket_id(self) -> str:
        max_number = None
        for ticket in self._tickets:
            ticket_id = ticket.get("id") if isinstance(ticket, dict) else None
            if not isinstance(ticket_id, str):
                continue
            match = _ID_SUFFIX_RE.search(ticket_id)
            if match:
                number = int(match.group(1))
                if max_number is None or number > max_number:
                    max_number = number
        next_number = 1001 if max_number is None else max_number + 1
        return f"T-{next_number:04d}"

    @staticmethod
    def _validated_payload(body):
        """Return (normalized_title, priority), or None if the body is invalid."""
        if not isinstance(body, dict):
            return None

        title = body.get("title")
        priority = body.get("priority")

        if not isinstance(title, str):
            return None
        title = title.strip()
        if not title:
            return None

        if not isinstance(priority, str) or priority not in _VALID_PRIORITIES:
            return None

        return title, priority

    def _create_ticket(self, headers, body) -> tuple[int, dict]:
        # Header validation always precedes body validation.
        idempotency_key = self._extract_idempotency_key(headers)
        if idempotency_key is None:
            return _error(400, "MISSING_IDEMPOTENCY_KEY")

        payload = self._validated_payload(body)
        if payload is None:
            # Invalid requests are never written into the idempotency cache.
            return _error(400, "INVALID_ARGUMENT")

        cached = self._idempotency.get(idempotency_key)
        if cached is not None:
            cached_payload, cached_ticket = cached
            if cached_payload == payload:
                return 201, {"ticket": dict(cached_ticket)}
            return _error(409, "IDEMPOTENCY_CONFLICT")

        title, priority = payload
        ticket = {
            "id": self._next_ticket_id(),
            "title": title,
            "priority": priority,
            "status": "open",
        }
        self._tickets.append(ticket)
        self._idempotency[idempotency_key] = (payload, ticket)
        return 201, {"ticket": dict(ticket)}

    def _list_tickets(self, query) -> tuple[int, dict]:
        if query is None:
            query = {}
        elif not isinstance(query, dict):
            return _error(400, "INVALID_CURSOR")

        # Reject unknown parameters.
        if any(key not in ("cursor", "limit") for key in query):
            return _error(400, "INVALID_CURSOR")

        limit = 10
        if "limit" in query:
            parsed_limit = self._parse_integer_value(query["limit"])
            if parsed_limit is None or not (1 <= parsed_limit <= 20):
                return _error(422, "LIMIT_EXCEEDED")
            limit = parsed_limit

        cursor = query.get("cursor")
        ordered = sorted(self._tickets, key=lambda ticket: ticket.get("id", ""))

        if cursor is None or (isinstance(cursor, str) and cursor == ""):
            start = 0
        else:
            if not isinstance(cursor, str):
                return _error(400, "INVALID_CURSOR")
            cursor_index = next(
                (
                    index
                    for index, ticket in enumerate(ordered)
                    if ticket.get("id") == cursor
                ),
                None,
            )
            if cursor_index is None:
                return _error(400, "INVALID_CURSOR")
            start = cursor_index + 1

        current_items = ordered[start : start + limit]
        has_more = start + len(current_items) < len(ordered)
        next_cursor = current_items[-1].get("id") if has_more else None

        return 200, {
            "items": [dict(ticket) for ticket in current_items],
            "next_cursor": next_cursor,
            "has_more": has_more,
        }

    def _get_stats(self, query) -> tuple[int, dict]:
        if query is None:
            query = {}
        elif not isinstance(query, dict) or query:
            return _error(400, "INVALID_ARGUMENT")

        by_status = {status: 0 for status in _VALID_STATUSES}
        by_priority = {priority: 0 for priority in _VALID_PRIORITY_ORDER}

        for ticket in self._tickets:
            status = ticket.get("status")
            priority = ticket.get("priority")
            if status in by_status:
                by_status[status] += 1
            if priority in by_priority:
                by_priority[priority] += 1

        return 200, {
            "total": len(self._tickets),
            "by_status": by_status,
            "by_priority": by_priority,
        }
