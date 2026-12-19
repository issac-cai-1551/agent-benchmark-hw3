"""In-memory request router for Ticket Service."""
import json
import re
from pathlib import Path


_VALID_PRIORITIES = ("low", "normal", "high")


class TicketService:
    """In-memory ticket service backed by a read-only seed file."""

    def __init__(self, seed_path: str | Path = "data/seed_tickets.json"):
        # Load the seed once into instance memory. Runtime writes must never
        # modify the seed file.
        self._tickets = json.loads(Path(seed_path).read_text("utf-8"))

    @staticmethod
    def _error(status_code: int, code: str) -> tuple[int, dict]:
        return status_code, {"error": {"code": code, "retryable": False}}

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
    def _parse_query_int(
        query: dict,
        name: str,
        default: int,
        minimum: int,
        maximum: int | None,
    ) -> int | None:
        if name not in query:
            return default
        value = query[name]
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
        if number < minimum:
            return None
        if maximum is not None and number > maximum:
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
            return self._create_ticket(body)
        if method == "GET" and path == "/v1/tickets":
            return self._list_tickets(query)
        if method == "GET" and path == "/v1/tickets/stats":
            return self._ticket_stats(query)
        return self._error(404, "NOT_FOUND")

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
            "id": self._next_ticket_id(),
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
        if any(key not in ("page", "per_page") for key in query):
            return self._error(400, "INVALID_PAGE")

        page = self._parse_query_int(query, "page", 1, 1, None)
        per_page = self._parse_query_int(query, "per_page", 10, 1, 50)
        if page is None or per_page is None:
            return self._error(400, "INVALID_PAGE")

        ordered = sorted(self._tickets, key=lambda ticket: ticket.get("id", ""))
        start = (page - 1) * per_page
        items = [dict(ticket) for ticket in ordered[start : start + per_page]]
        return 200, {
            "items": items,
            "page": page,
            "per_page": per_page,
            "total": len(self._tickets),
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
