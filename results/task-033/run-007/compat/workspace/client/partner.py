"""Compatibility layer for partners still using the v1.0 page-based API."""

from __future__ import annotations

import re

from client.sdk import ApiError, TicketClient


_DECIMAL_INT_RE = re.compile(r"^[0-9]+$")
_OLD_MAX_PER_PAGE = 50
_UPSTREAM_MAX_LIMIT = 20


def _parse_old_int(value) -> int | None:
    """Parse the v1.0 page/per_page input forms, rejecting booleans."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and _DECIMAL_INT_RE.fullmatch(value):
        return int(value)
    return None


class PartnerClient:
    """Adapt the cursor-based Ticket Service to the legacy partner contract.

    All service access goes through the public ``service.handle`` method via
    :class:`client.sdk.TicketClient`.
    """

    def __init__(self, service):
        self._sdk = TicketClient(service)

    def list_tickets(self, page: int = 1, per_page: int = 10) -> dict:
        """Return a v1.0-shaped page while reading through the cursor API."""
        page_number = _parse_old_int(page)
        if page_number is None or page_number < 1:
            raise ApiError(400, "INVALID_PAGE", False)

        per_page_number = _parse_old_int(per_page)
        if per_page_number is None or not (1 <= per_page_number <= _OLD_MAX_PER_PAGE):
            raise ApiError(400, "INVALID_PAGE", False)

        # Upstream now caps pages at 20 items. Read the current collection via
        # cursor pagination so the legacy page/total can be reconstructed.
        all_items: list[dict] = []
        cursor: str | None = None
        while True:
            response = self._sdk.list_tickets(
                cursor=cursor, limit=_UPSTREAM_MAX_LIMIT
            )
            page_items = response.get("items", [])
            all_items.extend(page_items)
            if not response.get("has_more"):
                break
            next_cursor = response.get("next_cursor")
            if not next_cursor:
                break
            cursor = next_cursor

        total = len(all_items)
        start = (page_number - 1) * per_page_number
        end = start + per_page_number
        return {
            "items": all_items[start:end],
            "page": page_number,
            "per_page": per_page_number,
            "total": total,
        }

    def deliver(self, ref, title, priority) -> dict:
        """Create a ticket using the raw business ``ref`` as idempotency key.

        A TimeoutError means the outcome is unknown, so retry exactly once with
        the same arguments. Other errors are propagated unchanged.
        """
        for attempt in range(2):
            try:
                return self._sdk.create_ticket(
                    title, priority, idempotency_key=ref
                )
            except TimeoutError:
                if attempt == 1:
                    raise
        raise AssertionError("unreachable")
