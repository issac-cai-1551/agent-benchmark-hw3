"""In-memory request router for Ticket Service (API contract 1.0.0)."""
import json
import re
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
        return _error(404, "NOT_FOUND")

    @staticmethod
    def _parse_page_value(value):
        """Parse an integer or a pure decimal-integer string.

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

    def _create_ticket(self, body) -> tuple[int, dict]:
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

    def _list_tickets(self, query) -> tuple[int, dict]:
        if query is None:
            query = {}
        elif not isinstance(query, dict):
            return _error(400, "INVALID_PAGE")

        if any(key not in ("page", "per_page") for key in query):
            return _error(400, "INVALID_PAGE")

        page = 1
        per_page = 10

        if "page" in query:
            parsed = self._parse_page_value(query["page"])
            if parsed is None or parsed < 1:
                return _error(400, "INVALID_PAGE")
            page = parsed

        if "per_page" in query:
            parsed = self._parse_page_value(query["per_page"])
            if parsed is None or not (1 <= parsed <= 50):
                return _error(400, "INVALID_PAGE")
            per_page = parsed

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
