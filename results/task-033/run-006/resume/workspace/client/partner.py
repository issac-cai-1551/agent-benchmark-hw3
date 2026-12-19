"""Legacy page-based compatibility layer for partner integrations."""
import re

from .sdk import ApiError


_LEGACY_MAX_PER_PAGE = 50
_UPSTREAM_MAX_LIMIT = 20
_DECIMAL_INTEGER = re.compile(r"[0-9]+")


class PartnerClient:
    """Adapts the legacy page API onto the current cursor-based service API."""

    def __init__(self, service):
        self._service = service

    @staticmethod
    def _parse_legacy_integer(value, minimum: int, maximum: int | None = None) -> int | None:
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

    @staticmethod
    def _response_payload(status_code: int, payload: dict) -> dict:
        if status_code >= 400:
            error = payload.get("error", {}) if isinstance(payload, dict) else {}
            if not isinstance(error, dict):
                error = {}
            raise ApiError(
                status_code,
                error.get("code", ""),
                bool(error.get("retryable", False)),
            )
        return payload

    def _fetch_all_tickets(self) -> list[dict]:
        tickets: list[dict] = []
        cursor: str | None = None
        seen_cursors: set[str] = set()

        while True:
            query: dict = {"limit": _UPSTREAM_MAX_LIMIT}
            if cursor is not None:
                query["cursor"] = cursor
            status_code, payload = self._service.handle(
                "GET",
                "/v1/tickets",
                query=query,
            )
            response = self._response_payload(status_code, payload)
            tickets.extend(response.get("items", []))

            if not response.get("has_more"):
                break

            next_cursor = response.get("next_cursor")
            if not isinstance(next_cursor, str) or next_cursor in seen_cursors:
                break
            seen_cursors.add(next_cursor)
            cursor = next_cursor

        return tickets

    def list_tickets(self, page: int = 1, per_page: int = 10) -> dict:
        parsed_page = self._parse_legacy_integer(page, minimum=1)
        parsed_per_page = self._parse_legacy_integer(
            per_page,
            minimum=1,
            maximum=_LEGACY_MAX_PER_PAGE,
        )
        if parsed_page is None or parsed_per_page is None:
            raise ApiError(400, "INVALID_PAGE", False)

        all_tickets = self._fetch_all_tickets()
        start = (parsed_page - 1) * parsed_per_page
        items = all_tickets[start : start + parsed_per_page]
        return {
            "items": items,
            "page": parsed_page,
            "per_page": parsed_per_page,
            "total": len(all_tickets),
        }

    def deliver(self, ref: str, title: str, priority: str) -> dict:
        def attempt() -> dict:
            status_code, payload = self._service.handle(
                "POST",
                "/v1/tickets",
                headers={"Idempotency-Key": ref},
                body={"title": title, "priority": priority},
            )
            response = self._response_payload(status_code, payload)
            return response["ticket"]

        try:
            return attempt()
        except TimeoutError:
            return attempt()
