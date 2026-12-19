"""In-memory request router for Ticket Service."""

from __future__ import annotations

import json
import re
from pathlib import Path


_VALID_PRIORITIES = ("low", "normal", "high")
_DECIMAL_INT_RE = re.compile(r"^[0-9]+$")


def _error_response(code: str) -> dict:
    """Build the uniform error envelope used by every error response."""
    return {"error": {"code": code, "retryable": False}}


class TicketService:
    def __init__(self, seed_path: str | Path = "data/seed_tickets.json"):
        # Load the seed into instance memory. Runtime changes are never persisted.
        self._tickets = json.loads(Path(seed_path).read_text("utf-8"))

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

    def _create_ticket(self, body: dict | None) -> tuple[int, dict]:
        if not isinstance(body, dict):
            return 400, _error_response("INVALID_ARGUMENT")

        title = body.get("title")
        priority = body.get("priority")

        if not isinstance(title, str) or not title.strip():
            return 400, _error_response("INVALID_ARGUMENT")
        if not isinstance(priority, str) or priority not in _VALID_PRIORITIES:
            return 400, _error_response("INVALID_ARGUMENT")

        ticket = {
            "id": self._next_ticket_id(),
            "title": title.strip(),
            "priority": priority,
            "status": "open",
        }
        self._tickets.append(dict(ticket))
        return 201, {"ticket": ticket}

    def _list_tickets(self, query: dict | None) -> tuple[int, dict]:
        if query is None:
            query = {}
        if not isinstance(query, dict):
            return 400, _error_response("INVALID_PAGE")

        allowed_keys = {"page", "per_page"}
        if any(key not in allowed_keys for key in query):
            return 400, _error_response("INVALID_PAGE")

        page_raw = query.get("page", 1)
        per_page_raw = query.get("per_page", 10)

        page = self._parse_int(page_raw)
        per_page = self._parse_int(per_page_raw)

        if page is None or page < 1:
            return 400, _error_response("INVALID_PAGE")
        if per_page is None or not (1 <= per_page <= 50):
            return 400, _error_response("INVALID_PAGE")

        ordered = sorted(self._tickets, key=lambda ticket: ticket.get("id", ""))
        start = (page - 1) * per_page
        end = start + per_page
        items = [dict(ticket) for ticket in ordered[start:end]]

        return 200, {
            "items": items,
            "page": page,
            "per_page": per_page,
            "total": len(self._tickets),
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
            return self._create_ticket(body)
        if method == "GET" and path == "/v1/tickets":
            return self._list_tickets(query)
        if method == "GET" and path == "/v1/tickets/stats":
            return self._get_stats(query)
        return 404, _error_response("NOT_FOUND")
