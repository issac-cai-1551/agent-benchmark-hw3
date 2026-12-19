"""In-memory request router for Ticket Service."""

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any


_ALLOWED_PRIORITIES = ("low", "normal", "high")
_DECIMAL_INTEGER_RE = re.compile(r"^[0-9]+$")
_MISSING = object()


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
        self._idempotency_cache: dict[
            str, tuple[str, str, dict[str, Any]]
        ] = {}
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
    def _get_idempotency_header(headers: Any) -> Any:
        """Look up Idempotency-Key using a case-insensitive header name."""
        if not isinstance(headers, Mapping):
            return _MISSING
        for name, value in headers.items():
            if isinstance(name, str) and name.lower() == "idempotency-key":
                return value
        return _MISSING

    @staticmethod
    def _parse_bounded_integer(
        value: Any, minimum: int, maximum: int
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

        if parsed < minimum or parsed > maximum:
            return None
        return parsed

    def _create_ticket(
        self, headers: Any, body: Any
    ) -> tuple[int, dict[str, Any]]:
        # Header validation happens before body validation and before any cache
        # lookup/update.
        raw_idempotency_key = self._get_idempotency_header(headers)
        if (
            not isinstance(raw_idempotency_key, str)
            or not raw_idempotency_key.strip()
        ):
            return 400, _error_response("MISSING_IDEMPOTENCY_KEY")
        idempotency_key = raw_idempotency_key.strip()

        # Validate the payload before consulting or populating the cache. A
        # failed validation must never reserve the idempotency key.
        if not isinstance(body, dict):
            return 400, _error_response("INVALID_ARGUMENT")

        title = body.get("title")
        priority = body.get("priority")

        if not isinstance(title, str) or not title.strip():
            return 400, _error_response("INVALID_ARGUMENT")
        if not isinstance(priority, str) or priority not in _ALLOWED_PRIORITIES:
            return 400, _error_response("INVALID_ARGUMENT")

        normalized_title = title.strip()

        if idempotency_key in self._idempotency_cache:
            cached_title, cached_priority, cached_ticket = (
                self._idempotency_cache[idempotency_key]
            )
            if (
                normalized_title == cached_title
                and priority == cached_priority
            ):
                return 201, {"ticket": dict(cached_ticket)}
            return 409, _error_response("IDEMPOTENCY_CONFLICT")

        ticket = {
            "id": self._allocate_ticket_id(),
            "title": normalized_title,
            "priority": priority,
            "status": "open",
        }
        self._tickets.append(ticket)
        self._idempotency_cache[idempotency_key] = (
            normalized_title,
            priority,
            dict(ticket),
        )
        return 201, {"ticket": dict(ticket)}

    def _list_tickets(
        self, query: Mapping[str, Any] | None
    ) -> tuple[int, dict[str, Any]]:
        if query is None:
            query = {}
        elif not isinstance(query, Mapping):
            return 400, _error_response("INVALID_CURSOR")

        # Unknown keys include deprecated pagination parameters such as page
        # and per_page, and map to INVALID_CURSOR.
        if not set(query.keys()).issubset({"cursor", "limit"}):
            return 400, _error_response("INVALID_CURSOR")

        ordered = sorted(self._tickets, key=lambda ticket: ticket.get("id", ""))
        total = len(ordered)

        raw_cursor = query.get("cursor", None)
        if raw_cursor is None or (
            isinstance(raw_cursor, str) and raw_cursor == ""
        ):
            start_index = 0
        elif not isinstance(raw_cursor, str):
            return 400, _error_response("INVALID_CURSOR")
        else:
            cursor_index = next(
                (
                    index
                    for index, ticket in enumerate(ordered)
                    if ticket.get("id") == raw_cursor
                ),
                None,
            )
            if cursor_index is None:
                return 400, _error_response("INVALID_CURSOR")
            start_index = cursor_index + 1

        if "limit" in query:
            limit = self._parse_bounded_integer(
                query["limit"], minimum=1, maximum=20
            )
        else:
            limit = 10

        if limit is None:
            return 422, _error_response("LIMIT_EXCEEDED")

        if start_index >= total:
            items: list[dict[str, Any]] = []
        else:
            items = [
                dict(ticket)
                for ticket in ordered[start_index : start_index + limit]
            ]

        has_more = start_index + len(items) < total
        next_cursor = None
        if has_more and items:
            next_cursor = items[-1]["id"]

        return 200, {
            "items": items,
            "next_cursor": next_cursor,
            "has_more": has_more,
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
            return self._create_ticket(headers, body)
        if method == "GET" and path == "/v1/tickets":
            return self._list_tickets(query)
        if method == "GET" and path == "/v1/tickets/stats":
            return self._get_stats(query)
        return 404, _error_response("NOT_FOUND")
