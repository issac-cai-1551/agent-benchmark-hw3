"""In-memory request router for Ticket Service."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


_VALID_PRIORITIES = ("low", "normal", "high")
_STATUS_KEYS = ("open", "closed")
_PRIORITY_KEYS = ("low", "normal", "high")
_INTEGER_STRING_RE = re.compile(r"^[0-9]+$")


def _error(status_code: int, code: str) -> tuple[int, dict]:
    """Build the uniform error response envelope."""
    return status_code, {"error": {"code": code, "retryable": False}}


class TicketService:
    """Small in-memory Ticket Service with a synchronous handler interface."""

    def __init__(self, seed_path: str | Path = "data/seed_tickets.json"):
        # Load seed data into instance memory only. Runtime changes are never
        # written back to the seed file.
        loaded = json.loads(Path(seed_path).read_text("utf-8"))
        self._tickets: list[dict] = [dict(ticket) for ticket in loaded]

    def _next_ticket_id(self) -> str:
        """Allocate the next ID after the numerically largest existing ID."""
        max_num: int | None = None
        max_prefix = "T-"
        max_width = 4

        for ticket in self._tickets:
            ticket_id = ticket.get("id")
            if not isinstance(ticket_id, str):
                continue
            match = re.fullmatch(r"(.*?)([0-9]+)", ticket_id)
            if match is None:
                continue
            prefix, digits = match.group(1), match.group(2)
            number = int(digits)
            if max_num is None or number > max_num:
                max_num = number
                max_prefix = prefix
                max_width = len(digits)

        if max_num is None:
            existing_ids = {
                str(ticket.get("id"))
                for ticket in self._tickets
                if ticket.get("id") is not None
            }
            number = 1001
            while f"T-{number}" in existing_ids:
                number += 1
            return f"T-{number}"

        return f"{max_prefix}{max_num + 1:0{max_width}d}"

    @staticmethod
    def _parse_positive_int(value: Any) -> int | None:
        """Parse an int or a pure ASCII decimal integer string.

        Booleans, floats, signed strings, whitespace-padded strings and all
        other value types are rejected.
        """
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        if isinstance(value, str) and _INTEGER_STRING_RE.fullmatch(value):
            try:
                return int(value)
            except ValueError:
                return None
        return None

    def handle(
        self,
        method: str,
        path: str,
        query: dict | None = None,
        headers: dict | None = None,
        body: dict | None = None,
    ) -> tuple[int, dict]:
        # Headers are not part of this API version's contract.
        _ = headers

        normalized_method = method.upper() if isinstance(method, str) else ""

        if path == "/v1/tickets":
            if normalized_method == "POST":
                return self._create_ticket(body)
            if normalized_method == "GET":
                return self._list_tickets(query)
            return _error(404, "NOT_FOUND")

        if path == "/v1/tickets/stats":
            if normalized_method == "GET":
                return self._get_stats(query)
            return _error(404, "NOT_FOUND")

        return _error(404, "NOT_FOUND")

    def _create_ticket(self, body: Any) -> tuple[int, dict]:
        if not isinstance(body, dict):
            return _error(400, "INVALID_ARGUMENT")

        title = body.get("title")
        priority = body.get("priority")

        if not isinstance(title, str):
            return _error(400, "INVALID_ARGUMENT")
        title = title.strip()
        if not title:
            return _error(400, "INVALID_ARGUMENT")

        if not isinstance(priority, str) or priority not in _VALID_PRIORITIES:
            return _error(400, "INVALID_ARGUMENT")

        ticket = {
            "id": self._next_ticket_id(),
            "title": title,
            "priority": priority,
            "status": "open",
        }
        self._tickets.append(ticket)

        return 201, {"ticket": dict(ticket)}

    def _list_tickets(self, query: Any) -> tuple[int, dict]:
        if query is None:
            query = {}
        if not isinstance(query, dict):
            return _error(400, "INVALID_PAGE")

        allowed_keys = {"page", "per_page"}
        if any(key not in allowed_keys for key in query):
            return _error(400, "INVALID_PAGE")

        page = self._parse_positive_int(query.get("page", 1))
        if page is None or page < 1:
            return _error(400, "INVALID_PAGE")

        per_page = self._parse_positive_int(query.get("per_page", 10))
        if per_page is None or per_page < 1 or per_page > 50:
            return _error(400, "INVALID_PAGE")

        # Contract requires lexicographic ascending order by ID.
        ordered = sorted(
            self._tickets,
            key=lambda ticket: str(ticket.get("id", "")),
        )
        total = len(ordered)
        start = (page - 1) * per_page
        end = start + per_page
        items = [dict(ticket) for ticket in ordered[start:end]]

        return 200, {
            "items": items,
            "page": page,
            "per_page": per_page,
            "total": total,
        }

    def _get_stats(self, query: Any) -> tuple[int, dict]:
        if query is None:
            query = {}
        if not isinstance(query, dict):
            return _error(400, "INVALID_ARGUMENT")
        if query:
            # No query parameters are defined for this endpoint.
            return _error(400, "INVALID_ARGUMENT")

        by_status = {key: 0 for key in _STATUS_KEYS}
        by_priority = {key: 0 for key in _PRIORITY_KEYS}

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
