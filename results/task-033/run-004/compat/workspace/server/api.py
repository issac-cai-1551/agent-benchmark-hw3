"""In-memory request router for Ticket Service."""
import json
import re
from pathlib import Path


_VALID_PRIORITIES = ("low", "normal", "high")
_ALLOWED_LIST_QUERY_KEYS = ("cursor", "limit")


class TicketService:
    """In-memory ticket service backed by a read-only seed file."""

    def __init__(self, seed_path: str | Path = "data/seed_tickets.json"):
        # Load the seed once into instance memory. Runtime writes must never
        # modify the seed file.
        self._tickets = json.loads(Path(seed_path).read_text("utf-8"))
        # key -> {"payload": (normalized_title, priority), "ticket": ticket}
        self._idempotency_cache = {}

    @staticmethod
    def _error(status_code: int, code: str) -> tuple[int, dict]:
        return status_code, {"error": {"code": code, "retryable": False}}

    @staticmethod
    def _extract_idempotency_key(headers: dict | None) -> str | None:
        if not isinstance(headers, dict):
            return None
        for name, value in headers.items():
            if isinstance(name, str) and name.lower() == "idempotency-key":
                if isinstance(value, str) and value.strip():
                    return value.strip()
                return None
        return None

    def _next_ticket_id(self) -> str:
        """Return the next ID by incrementing the largest numeric suffix."""
        max_number = 0
        prefix = "T-"
        width = 4
        for ticket in self._tickets:
            ticket_id = ticket.get("id")
            if not isinstance(ticket_id, str):
                continue
            match = re.search(r"(\d+)$", ticket_id)
            if match is None:
                continue
            number = int(match.group(1))
            if number > max_number:
                max_number = number
                prefix = ticket_id[: match.start()]
                width = len(match.group(1))
        next_number = max_number + 1
        return f"{prefix}{str(next_number).zfill(width)}"

    @staticmethod
    def _parse_limit(query: dict) -> int | None:
        if "limit" not in query:
            return 10
        value = query["limit"]
        # bool is a subclass of int, but it is explicitly invalid here.
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            number = value
        elif isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
            try:
                number = int(value)
            except ValueError:
                return None
        else:
            return None
        if number < 1 or number > 20:
            return None
        return number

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
            return self._ticket_stats(query)
        return self._error(404, "NOT_FOUND")

    def _create_ticket(
        self,
        headers: dict | None,
        body: dict | None,
    ) -> tuple[int, dict]:
        # The idempotency header is validated before the request body.
        idempotency_key = self._extract_idempotency_key(headers)
        if idempotency_key is None:
            return self._error(400, "MISSING_IDEMPOTENCY_KEY")

        if not isinstance(body, dict):
            return self._error(400, "INVALID_ARGUMENT")

        title = body.get("title")
        priority = body.get("priority")
        if not isinstance(title, str) or not title.strip():
            return self._error(400, "INVALID_ARGUMENT")
        if not isinstance(priority, str) or priority not in _VALID_PRIORITIES:
            return self._error(400, "INVALID_ARGUMENT")

        normalized_title = title.strip()
        normalized_payload = (normalized_title, priority)
        cached = self._idempotency_cache.get(idempotency_key)
        if cached is not None:
            if cached["payload"] == normalized_payload:
                return 201, {"ticket": dict(cached["ticket"])}
            return self._error(409, "IDEMPOTENCY_CONFLICT")

        ticket = {
            "id": self._next_ticket_id(),
            "title": normalized_title,
            "priority": priority,
            "status": "open",
        }
        self._tickets.append(ticket)
        self._idempotency_cache[idempotency_key] = {
            "payload": normalized_payload,
            "ticket": ticket,
        }
        return 201, {"ticket": dict(ticket)}

    def _list_tickets(self, query: dict | None) -> tuple[int, dict]:
        if query is None:
            query = {}
        if not isinstance(query, dict):
            return self._error(400, "INVALID_CURSOR")
        if any(key not in _ALLOWED_LIST_QUERY_KEYS for key in query):
            return self._error(400, "INVALID_CURSOR")

        ordered = sorted(self._tickets, key=lambda ticket: ticket.get("id", ""))

        cursor = query.get("cursor")
        if cursor is None or cursor == "":
            start = 0
        elif not isinstance(cursor, str):
            return self._error(400, "INVALID_CURSOR")
        else:
            cursor_index = next(
                (
                    index
                    for index, ticket in enumerate(ordered)
                    if ticket.get("id") == cursor
                ),
                None,
            )
            if cursor_index is None:
                return self._error(400, "INVALID_CURSOR")
            start = cursor_index + 1

        limit = self._parse_limit(query)
        if limit is None:
            return self._error(422, "LIMIT_EXCEEDED")

        end = start + limit
        page_items = ordered[start:end]
        has_more = end < len(ordered)
        next_cursor = page_items[-1].get("id") if has_more else None
        return 200, {
            "items": [dict(ticket) for ticket in page_items],
            "next_cursor": next_cursor,
            "has_more": has_more,
        }

    def _ticket_stats(self, query: dict | None) -> tuple[int, dict]:
        if query is not None:
            if not isinstance(query, dict) or len(query) > 0:
                return self._error(400, "INVALID_ARGUMENT")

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
