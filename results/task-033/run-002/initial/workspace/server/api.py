"""In-memory request router for Ticket Service."""
from __future__ import annotations

import json
import re
from pathlib import Path

_VALID_PRIORITIES = {"low", "normal", "high"}
_DECIMAL_RE = re.compile(r"^[0-9]+$")
_ID_RE = re.compile(r"^([A-Za-z]+-)(\d+)$")


class TicketService:
    def __init__(self, seed_path: str | Path = "data/seed_tickets.json"):
        # Load the read-only seed data into per-instance memory. Runtime
        # mutations only touch this in-memory list, never the seed file.
        self._tickets = json.loads(Path(seed_path).read_text("utf-8"))

    @staticmethod
    def _error(status_code: int, error_code: str) -> tuple[int, dict]:
        return status_code, {"error": {"code": error_code, "retryable": False}}

    def _allocate_ticket_id(self) -> str:
        prefix = "T-"
        max_number = 0
        number_width = 0

        for ticket in self._tickets:
            ticket_id = ticket.get("id") if isinstance(ticket, dict) else None
            if not isinstance(ticket_id, str):
                continue
            match = _ID_RE.match(ticket_id)
            if match is None:
                continue
            number = int(match.group(2))
            if number > max_number or (number == max_number and len(match.group(2)) > number_width):
                prefix = match.group(1)
                max_number = number
                number_width = len(match.group(2))

        next_number = max_number + 1
        digits = str(next_number)
        if number_width:
            digits = digits.zfill(number_width)
        return f"{prefix}{digits}"

    @staticmethod
    def _parse_query_int(value, minimum: int, maximum: int | None = None) -> int:
        if isinstance(value, bool):
            raise ValueError("boolean is not an integer")
        if isinstance(value, int):
            parsed = value
        elif isinstance(value, str) and _DECIMAL_RE.fullmatch(value):
            parsed = int(value)
        else:
            raise ValueError("not an integer or decimal integer string")

        if parsed < minimum or (maximum is not None and parsed > maximum):
            raise ValueError("out of range")
        return parsed

    def _create_ticket(self, body: dict | None) -> tuple[int, dict]:
        if not isinstance(body, dict):
            return self._error(400, "INVALID_ARGUMENT")

        title = body.get("title")
        priority = body.get("priority")
        if not isinstance(title, str) or not title.strip():
            return self._error(400, "INVALID_ARGUMENT")
        if not isinstance(priority, str) or priority not in _VALID_PRIORITIES:
            return self._error(400, "INVALID_ARGUMENT")

        ticket = {
            "id": self._allocate_ticket_id(),
            "title": title.strip(),
            "priority": priority,
            "status": "open",
        }
        self._tickets.append(ticket)
        return 201, {"ticket": dict(ticket)}

    def _list_tickets(self, query: dict | None) -> tuple[int, dict]:
        if query is None:
            query = {}
        if not isinstance(query, dict):
            return self._error(400, "INVALID_PAGE")

        allowed_keys = {"page", "per_page"}
        if any(key not in allowed_keys for key in query):
            return self._error(400, "INVALID_PAGE")

        try:
            page = (
                1
                if "page" not in query
                else self._parse_query_int(query["page"], minimum=1)
            )
            per_page = (
                10
                if "per_page" not in query
                else self._parse_query_int(query["per_page"], minimum=1, maximum=50)
            )
        except (TypeError, ValueError):
            return self._error(400, "INVALID_PAGE")

        ordered = sorted(self._tickets, key=lambda item: item.get("id", ""))
        start = (page - 1) * per_page
        if start >= len(ordered):
            items = []
        else:
            items = [dict(item) for item in ordered[start : start + per_page]]

        return 200, {
            "items": items,
            "page": page,
            "per_page": per_page,
            "total": len(ordered),
        }

    def _get_stats(self, query: dict | None) -> tuple[int, dict]:
        if query is not None and not isinstance(query, dict):
            return self._error(400, "INVALID_ARGUMENT")
        if query:
            return self._error(400, "INVALID_ARGUMENT")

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
        return self._error(404, "NOT_FOUND")
