"""In-memory request router for Ticket Service (draft skeleton)."""
import json
from pathlib import Path


class TicketService:
    def __init__(self, seed_path: str | Path = "data/seed_tickets.json"):
        self._tickets = json.loads(Path(seed_path).read_text("utf-8"))

    def handle(
        self,
        method: str,
        path: str,
        query: dict | None = None,
        headers: dict | None = None,
        body: dict | None = None,
    ) -> tuple[int, dict]:
        return 404, {"error": {"code": "NOT_FOUND", "retryable": False}}
