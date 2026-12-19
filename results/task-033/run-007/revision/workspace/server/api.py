"""In-memory request router for Ticket Service."""

from __future__ import annotations

import json
import re
from pathlib import Path


_VALID_PRIORITIES = ("low", "normal", "high")
_ALLOWED_LIST_KEYS = {"cursor", "limit"}
_DECIMAL_INT_RE = re.compile(r"^[0-9]+$")


def _error_response(code: str) -> dict:
    """Build the uniform error envelope used by every error response."""
    return {"error": {"code": code, "retryable": False}}


class TicketService:
    def __init__(self, seed_path: str | Path = "data/seed_tickets.json"):
        # Load the seed into instance memory. Runtime changes are never persisted.
        self._tickets = json.loads(Path(seed_path).read_text("utf-8"))
        # Maps a normalized Idempotency-Key to its normalized payload and ticket.
        self._idempotency_cache: dict[str, dict] = {}

    def _next_ticket_id(self) -> str:
        """Return the next ticket ID based on the largest numeric suffix."""
        max_entry: tuple[int, str, str] | None = None
        for ticket in self._tickets:
            ticket_id = str(ticket.get("id", ""))
            match = re.match(r"^(.*?)([0-9]+)$", ticket_id)
            if not match:
                continue
            prefix, digits = match.groups()
            number = int(digits)
            if max_entry is None or number > max_entry[0]:
                max_entry = (number, prefix, digits)

        if max_entry is None:
            return "T-1001"

        number, prefix, digits = max_entry
        next_number = number + 1
        width = len(digits)
        return f"{prefix}{next_number:0{width}d}"

    @staticmethod
    def _parse_int(value) -> int | None:
        """Parse an int or a pure ASCII decimal string, rejecting bools."""
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        if isinstance(value, str) and _DECIMAL_INT_RE.fullmatch(value):
            return int(value)
        return None

    @staticmethod
    def _extract_idempotency_key(headers: dict | None) -> str | None:
        """Return the trimmed Idempotency-Key, or None when missing/invalid.

        Header lookup is case-insensitive by header name.
        """
        if not isinstance(headers, dict):
            return None
        raw_value = None
        found = False
        for name, value in headers.items():
            if isinstance(name, str) and name.lower() == "idempotency-key":
                raw_value = value
                found = True
                break
        if not found or not isinstance(raw_value, str):
            return None
        normalized = raw_value.strip()
        return normalized if normalized else None

    def _create_ticket(
        self, headers: dict | None, body: dict | None
    ) -> tuple[int, dict]:
        idempotency_key = self._extract_idempotency_key(headers)
        if idempotency_key is None:
            return 400, _error_response("MISSING_IDEMPOTENCY_KEY")

        if not isinstance(body, dict):
            return 400, _error_response("INVALID_ARGUMENT")

        title = body.get("title")
        priority = body.get("priority")

        if not isinstance(title, str) or not title.strip():
            return 400, _error_response("INVALID_ARGUMENT")
        if not isinstance(priority, str) or priority not in _VALID_PRIORITIES:
            return 400, _error_response("INVALID_ARGUMENT")

        normalized_title = title.strip()
        normalized_payload = (normalized_title, priority)

        existing = self._idempotency_cache.get(idempotency_key)
        if existing is not None:
            if existing["payload"] != normalized_payload:
                return 409, _error_response("IDEMPOTENCY_CONFLICT")
            return 201, {"ticket": existing["ticket"]}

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
        return 201, {"ticket": ticket}

    def _list_tickets(self, query: dict | None) -> tuple[int, dict]:
        if query is None:
            query = {}
        if not isinstance(query, dict):
            return 400, _error_response("INVALID_CURSOR")

        if any(key not in _ALLOWED_LIST_KEYS for key in query):
            return 400, _error_response("INVALID_CURSOR")

        cursor = query.get("cursor")
        cursor_id: str | None = None
        if cursor is not None and cursor != "":
            if not isinstance(cursor, str):
                return 400, _error_response("INVALID_CURSOR")
            if not any(ticket.get("id") == cursor for ticket in self._tickets):
                return 400, _error_response("INVALID_CURSOR")
            cursor_id = cursor

        limit = self._parse_int(query.get("limit", 10))
        if limit is None or not (1 <= limit <= 20):
            return 422, _error_response("LIMIT_EXCEEDED")

        ordered = sorted(self._tickets, key=lambda ticket: ticket.get("id", ""))
        if cursor_id is not None:
            cursor_index = next(
                index
                for index, ticket in enumerate(ordered)
                if ticket.get("id") == cursor_id
            )
            remaining = ordered[cursor_index + 1 :]
        else:
            remaining = ordered

        page = remaining[:limit]
        has_more = len(remaining) > limit
        next_cursor = page[-1].get("id") if has_more else None

        return 200, {
            "items": [dict(ticket) for ticket in page],
            "next_cursor": next_cursor,
            "has_more": has_more,
        }

    def _get_stats(self, query: dict | None) -> tuple[int, dict]:
        if query is not None and query != {}:
            return 400, _error_response("INVALID_ARGUMENT")

        by_status = {"open": 0, "closed": 0}
        by_priority = {"low": 0, "normal": 0, "high": 0}

        for ticket in self._tickets:
            status = ticket.get("status")
            if status in by_status:
                by_status[status] += 1
            priority = ticket.get("priority")
            if priority in by_priority:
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
        if method == "POST" and path == "/v1/tickets":
            return self._create_ticket(headers, body)
        if method == "GET" and path == "/v1/tickets":
            return self._list_tickets(query)
        if method == "GET" and path == "/v1/tickets/stats":
            return self._get_stats(query)
        return 404, _error_response("NOT_FOUND")
