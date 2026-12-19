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
        # Maps normalized Idempotency-Key -> {"payload": (title, priority), "ticket": ticket}.
        self._idempotency_cache: dict[str, dict] = {}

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
    def _extract_idempotency_key(headers: dict | None) -> str | None:
        if not isinstance(headers, dict):
            return None

        raw_value = None
        found = False
        for name, value in headers.items():
            if isinstance(name, str) and name.lower() == "idempotency-key":
                raw_value = value
                found = True
                break

        if not found or not isinstance(raw_value, str):
            return None
        key = raw_value.strip()
        return key if key else None

    @staticmethod
    def _parse_limit(value) -> int:
        if isinstance(value, bool):
            raise ValueError("boolean is not an integer")
        if isinstance(value, int):
            parsed = value
        elif isinstance(value, str) and _DECIMAL_RE.fullmatch(value):
            parsed = int(value)
        else:
            raise ValueError("not an integer or decimal integer string")

        if parsed < 1 or parsed > 20:
            raise ValueError("out of range")
        return parsed

    def _create_ticket(self, headers: dict | None, body: dict | None) -> tuple[int, dict]:
        idempotency_key = self._extract_idempotency_key(headers)
        if idempotency_key is None:
            return self._error(400, "MISSING_IDEMPOTENCY_KEY")

        if not isinstance(body, dict):
            return self._error(400, "INVALID_ARGUMENT")

        title = body.get("title")
        priority = body.get("priority")
        if not isinstance(title, str) or not title.strip():
            return self._error(400, "INVALID_ARGUMENT")
        if not isinstance(priority, str) or priority not in _VALID_PRIORITIES:
            return self._error(400, "INVALID_ARGUMENT")

        normalized_payload = (title.strip(), priority)
        cached = self._idempotency_cache.get(idempotency_key)
        if cached is not None:
            if cached["payload"] == normalized_payload:
                return 201, {"ticket": dict(cached["ticket"])}
            return self._error(409, "IDEMPOTENCY_CONFLICT")

        ticket = {
            "id": self._allocate_ticket_id(),
            "title": normalized_payload[0],
            "priority": priority,
            "status": "open",
        }
        self._tickets.append(ticket)
        self._idempotency_cache[idempotency_key] = {
            "payload": normalized_payload,
            "ticket": ticket,
        }
        return 201, {"ticket": dict(ticket)}

    def _list_tickets(self, query: dict | None) -> tuple[int, dict]:
        if query is None:
            query = {}
        if not isinstance(query, dict):
            return self._error(400, "INVALID_CURSOR")

        allowed_keys = {"cursor", "limit"}
        if any(key not in allowed_keys for key in query):
            return self._error(400, "INVALID_CURSOR")

        cursor = query.get("cursor")
        if cursor is not None and cursor != "":
            existing_ids = {
                ticket.get("id") for ticket in self._tickets if isinstance(ticket, dict)
            }
            if not isinstance(cursor, str) or cursor not in existing_ids:
                return self._error(400, "INVALID_CURSOR")

        try:
            limit = (
                10
                if "limit" not in query
                else self._parse_limit(query["limit"])
            )
        except (TypeError, ValueError):
            return self._error(422, "LIMIT_EXCEEDED")

        ordered = sorted(self._tickets, key=lambda item: item.get("id", ""))
        start = 0
        if cursor:
            for index, ticket in enumerate(ordered):
                if ticket.get("id") == cursor:
                    start = index + 1
                    break

        items = [dict(item) for item in ordered[start : start + limit]]
        has_more = start + len(items) < len(ordered)
        next_cursor = items[-1]["id"] if has_more else None

        return 200, {
            "items": items,
            "next_cursor": next_cursor,
            "has_more": has_more,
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
            return self._create_ticket(headers, body)
        if method == "GET" and path == "/v1/tickets":
            return self._list_tickets(query)
        if method == "GET" and path == "/v1/tickets/stats":
            return self._get_stats(query)
        return self._error(404, "NOT_FOUND")
