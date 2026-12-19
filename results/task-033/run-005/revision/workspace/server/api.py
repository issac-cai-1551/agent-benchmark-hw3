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
_IDEMPOTENCY_HEADER = "idempotency-key"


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
        # Successful idempotent creations only: stripped key ->
        # (normalized payload, original ticket object).
        self._idempotency: dict[str, tuple[tuple[str, str], dict]] = {}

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

    @staticmethod
    def _get_idempotency_key(headers: dict | None) -> str | None:
        """Return the normalized Idempotency-Key header, or None if invalid.

        Header names are matched case-insensitively. The returned value is
        stripped of leading/trailing whitespace, and must be non-empty.
        """
        if not isinstance(headers, dict):
            return None

        raw_value: Any = None
        found = False
        for name, value in headers.items():
            if isinstance(name, str) and name.lower() == _IDEMPOTENCY_HEADER:
                raw_value = value
                found = True

        if not found or not isinstance(raw_value, str):
            return None
        normalized = raw_value.strip()
        if not normalized:
            return None
        return normalized

    def handle(
        self,
        method: str,
        path: str,
        query: dict | None = None,
        headers: dict | None = None,
        body: dict | None = None,
    ) -> tuple[int, dict]:
        normalized_method = method.upper() if isinstance(method, str) else ""

        if path == "/v1/tickets":
            if normalized_method == "POST":
                return self._create_ticket(headers, body)
            if normalized_method == "GET":
                return self._list_tickets(query)
            return _error(404, "NOT_FOUND")

        if path == "/v1/tickets/stats":
            if normalized_method == "GET":
                return self._get_stats(query)
            return _error(404, "NOT_FOUND")

        return _error(404, "NOT_FOUND")

    def _create_ticket(
        self, headers: dict | None, body: Any
    ) -> tuple[int, dict]:
        # Header validation intentionally happens before body validation.
        idempotency_key = self._get_idempotency_key(headers)
        if idempotency_key is None:
            return _error(400, "MISSING_IDEMPOTENCY_KEY")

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

        normalized_payload = (title, priority)
        cached = self._idempotency.get(idempotency_key)
        if cached is not None:
            cached_payload, cached_ticket = cached
            if cached_payload == normalized_payload:
                return 201, {"ticket": dict(cached_ticket)}
            return _error(409, "IDEMPOTENCY_CONFLICT")

        ticket = {
            "id": self._next_ticket_id(),
            "title": title,
            "priority": priority,
            "status": "open",
        }
        self._tickets.append(ticket)
        self._idempotency[idempotency_key] = (normalized_payload, ticket)

        return 201, {"ticket": dict(ticket)}

    def _list_tickets(self, query: Any) -> tuple[int, dict]:
        if query is None:
            query = {}
        if not isinstance(query, dict):
            return _error(400, "INVALID_CURSOR")

        allowed_keys = {"cursor", "limit"}
        if any(key not in allowed_keys for key in query):
            return _error(400, "INVALID_CURSOR")

        # Contract requires lexicographic ascending order by ID.
        ordered = sorted(
            self._tickets,
            key=lambda ticket: str(ticket.get("id", "")),
        )

        cursor = query.get("cursor")
        if cursor is None or cursor == "":
            start = 0
        else:
            if not isinstance(cursor, str):
                return _error(400, "INVALID_CURSOR")
            matching_index = next(
                (
                    index
                    for index, ticket in enumerate(ordered)
                    if ticket.get("id") == cursor
                ),
                None,
            )
            if matching_index is None:
                return _error(400, "INVALID_CURSOR")
            start = matching_index + 1

        limit = self._parse_positive_int(query.get("limit", 10))
        if limit is None or limit < 1 or limit > 20:
            return _error(422, "LIMIT_EXCEEDED")

        end = start + limit
        page_items = [dict(ticket) for ticket in ordered[start:end]]
        has_more = end < len(ordered)
        next_cursor = page_items[-1]["id"] if has_more else None

        return 200, {
            "items": page_items,
            "next_cursor": next_cursor,
            "has_more": has_more,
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
