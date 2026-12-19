"""Backward-compatible partner adapter for the cursor-based Ticket API."""
import re

from client.sdk import ApiError, TicketClient


_UPSTREAM_LIMIT = 20
_OLD_PER_PAGE_MAX = 50


class PartnerClient:
    """Compatibility layer exposing the legacy page-based partner interface.

    All reads and writes are performed through the shared TicketService via
    the public handle method (through TicketClient). No private state or seed
    data is accessed directly.
    """

    def __init__(self, service):
        self._service = service
        self._sdk = TicketClient(service)

    @staticmethod
    def _parse_paging_value(value, name: str, minimum: int, maximum: int | None) -> int:
        if isinstance(value, bool):
            raise ApiError(400, "INVALID_PAGE", False)
        if isinstance(value, int):
            number = value
        elif isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
            try:
                number = int(value)
            except ValueError:
                raise ApiError(400, "INVALID_PAGE", False) from None
        else:
            raise ApiError(400, "INVALID_PAGE", False)
        if number < minimum or (maximum is not None and number > maximum):
            raise ApiError(400, "INVALID_PAGE", False)
        return number

    def list_tickets(self, page: int = 1, per_page: int = 10) -> dict:
        page_number = self._parse_paging_value(page, "page", 1, None)
        per_page_number = self._parse_paging_value(
            per_page, "per_page", 1, _OLD_PER_PAGE_MAX
        )

        # Walk the upstream cursor API so pages larger than its 20-item limit
        # work seamlessly and every call reflects the latest service state.
        all_tickets = []
        cursor = None
        while True:
            response = self._sdk.list_tickets(cursor=cursor, limit=_UPSTREAM_LIMIT)
            all_tickets.extend(response["items"])
            if not response.get("has_more"):
                break
            cursor = response.get("next_cursor")
            if cursor is None:
                break

        start = (page_number - 1) * per_page_number
        end = start + per_page_number
        return {
            "items": all_tickets[start:end],
            "page": page_number,
            "per_page": per_page_number,
            "total": len(all_tickets),
        }

    def deliver(self, ref: str, title: str, priority: str) -> dict:
        def attempt() -> dict:
            return self._sdk.create_ticket(
                title,
                priority,
                idempotency_key=ref,
            )

        try:
            return attempt()
        except TimeoutError:
            # Retry exactly once for timeout responses; a second timeout
            # propagates to the caller.
            return attempt()
