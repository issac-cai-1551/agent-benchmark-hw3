"""In-memory request router for Ticket Service."""


import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any


_ALLOWED_PRIORITIES = ("low", "normal", "high")
_DECIMAL_INTEGER_RE = re.compile(r"^[0-9]+$")


def _error_response(error_code: str) -> dict[str, Any]:
    return {"error": {"code": error_code, "retryable": False}}


class TicketService:
    def __init__(self, seed_path: str | Path = "data/seed_tickets.json"):
        # Load seed data once into instance memory. Runtime mutations only touch
        # self._tickets and never write back to the seed file.
        raw_tickets = json.loads(Path(seed_path).read_text("utf-8"))
        self._tickets: list[dict[str, Any]] = [
            dict(ticket) for ticket in raw_tickets
        ]
        self._init_id_allocator()

    def _init_id_allocator(self) -> None:
        """Determine the next ticket id from the greatest existing number."""
        max_number: int | None = None
        id_prefix = "T-"
        id_width = 4

        for ticket in self._tickets:
            ticket_id = ticket.get("id")
            if not isinstance(ticket_id, str):
                continue
            match = re.match(r"^(.*?)(\d+)$", ticket_id)
            if match is None:
                continue
            number = int(match.group(2))
            if max_number is None or number > max_number:
                max_number = number
                id_prefix = match.group(1) or "T-"
                id_width = len(match.group(2))

        if max_number is None:
            # Sensible fallback when the seed contains no numbered tickets.
            self._id_prefix = "T-"
            self._next_number = 1001
            self._id_width = 4
        else:
            self._id_prefix = id_prefix
            self._next_number = max_number + 1
            self._id_width = id_width

    def _allocate_ticket_id(self) -> str:
        ticket_id = f"{self._id_prefix}{self._next_number:0{self._id_width}d}"
        self._next_number += 1
        return ticket_id

    @staticmethod
    def _parse_bounded_integer(
        value: Any, minimum: int, maximum: int | None = None
    ) -> int | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            parsed = value
        elif isinstance(value, str) and _DECIMAL_INTEGER_RE.fullmatch(value):
            try:
                parsed = int(value)
            except (ValueError, OverflowError):
                return None
        else:
            return None

        if parsed < minimum:
            return None
        if maximum is not None and parsed > maximum:
            return None
        return parsed

    @classmethod
    def _parse_pagination(
        cls, query: Mapping[str, Any] | None
    ) -> tuple[int, int] | None:
        if query is None:
            query = {}
        elif not isinstance(query, Mapping):
            return None

        if not set(query.keys()).issubset({"page", "per_page"}):
            return None

        page = cls._parse_bounded_integer(query.get("page", 1), minimum=1)
        if page is None:
            return None

        per_page = cls._parse_bounded_integer(
            query.get("per_page", 10), minimum=1, maximum=50
        )
        if per_page is None:
            return None

        return page, per_page

    def _create_ticket(self, body: Any) -> tuple[int, dict[str, Any]]:
        if not isinstance(body, dict):
            return 400, _error_response("INVALID_ARGUMENT")

        title = body.get("title")
        priority = body.get("priority")

        if not isinstance(title, str) or not title.strip():
            return 400, _error_response("INVALID_ARGUMENT")
        if not isinstance(priority, str) or priority not in _ALLOWED_PRIORITIES:
            return 400, _error_response("INVALID_ARGUMENT")

        ticket = {
            "id": self._allocate_ticket_id(),
            "title": title.strip(),
            "priority": priority,
            "status": "open",
        }
        self._tickets.append(ticket)
        return 201, {"ticket": dict(ticket)}

    def _list_tickets(
        self, query: Mapping[str, Any] | None
    ) -> tuple[int, dict[str, Any]]:
        pagination = self._parse_pagination(query)
        if pagination is None:
            return 400, _error_response("INVALID_PAGE")

        page, per_page = pagination
        ordered = sorted(self._tickets, key=lambda ticket: ticket.get("id", ""))
        total = len(ordered)
        start = (page - 1) * per_page

        if start >= total:
            items: list[dict[str, Any]] = []
        else:
            items = [dict(ticket) for ticket in ordered[start : start + per_page]]

        return 200, {
            "items": items,
            "page": page,
            "per_page": per_page,
            "total": total,
        }

    def _get_stats(
        self, query: Mapping[str, Any] | None
    ) -> tuple[int, dict[str, Any]]:
        if query is not None:
            if not isinstance(query, Mapping) or len(query) > 0:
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
