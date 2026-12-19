"""In-memory request router for Ticket Service 1.0.0."""
import json
import re
from pathlib import Path


_ALLOWED_PRIORITIES = frozenset({"low", "normal", "high"})
_LIST_QUERY_KEYS = frozenset({"page", "per_page"})
_DECIMAL_INTEGER = re.compile(r"[0-9]+")
_TICKET_ID = re.compile(r"T-([0-9]+)")


def _error(code: str) -> dict:
    return {"error": {"code": code, "retryable": False}}


class TicketService:
    def __init__(self, seed_path: str | Path = "data/seed_tickets.json"):
        seed = json.loads(Path(seed_path).read_text("utf-8"))
        self._tickets = [dict(ticket) for ticket in seed]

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
    def _parse_query_integer(value, minimum: int, maximum: int | None = None) -> int | None:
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

        if parsed < minimum:
            return None
        if maximum is not None and parsed > maximum:
            return None
        return parsed

    def _create_ticket(self, body) -> tuple[int, dict]:
        if not isinstance(body, dict):
            return 400, _error("INVALID_ARGUMENT")

        title = body.get("title")
        priority = body.get("priority")
        if not isinstance(title, str) or not title.strip():
            return 400, _error("INVALID_ARGUMENT")
        if not isinstance(priority, str) or priority not in _ALLOWED_PRIORITIES:
            return 400, _error("INVALID_ARGUMENT")

        ticket = {
            "id": self._allocate_ticket_id(),
            "title": title.strip(),
            "priority": priority,
            "status": "open",
        }
        self._tickets.append(ticket)
        return 201, {"ticket": dict(ticket)}

    def _list_tickets(self, query) -> tuple[int, dict]:
        if query is None:
            query = {}
        elif not isinstance(query, dict):
            return 400, _error("INVALID_PAGE")

        if any(key not in _LIST_QUERY_KEYS for key in query):
            return 400, _error("INVALID_PAGE")

        raw_page = query["page"] if "page" in query else 1
        raw_per_page = query["per_page"] if "per_page" in query else 10

        page = self._parse_query_integer(raw_page, minimum=1)
        per_page = self._parse_query_integer(raw_per_page, minimum=1, maximum=50)
        if page is None or per_page is None:
            return 400, _error("INVALID_PAGE")

        ordered = sorted(self._tickets, key=lambda ticket: ticket["id"])
        start = (page - 1) * per_page
        items = [dict(ticket) for ticket in ordered[start : start + per_page]]
        return 200, {
            "items": items,
            "page": page,
            "per_page": per_page,
            "total": len(self._tickets),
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
                return self._create_ticket(body)
            if method == "GET":
                return self._list_tickets(query)
        elif path == "/v1/tickets/stats" and method == "GET":
            return self._get_stats(query)

        return 404, _error("NOT_FOUND")
