"""Backward-compatible partner adapter for the Ticket Service."""

import re
from typing import Any

from .sdk import ApiError


_DECIMAL_INTEGER_RE = re.compile(r"^[0-9]+$")
_LEGACY_PAGE_LIMIT = 50
_UPSTREAM_LIMIT = 20


class PartnerClient:
    """Adapts the legacy page/per_page partner API onto cursored upstream calls."""

    def __init__(self, service):
        self._service = service

    @staticmethod
    def _raise_for_error(status_code: int, payload: Any) -> None:
        if status_code < 400:
            return

        error: dict[str, Any] = {}
        if isinstance(payload, dict):
            candidate = payload.get("error")
            if isinstance(candidate, dict):
                error = candidate

        raise ApiError(
            status_code=status_code,
            error_code=error.get("code", "UNKNOWN_ERROR"),
            retryable=error.get("retryable", False),
        )

    @staticmethod
    def _parse_legacy_integer(value: Any) -> int | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        if isinstance(value, str) and _DECIMAL_INTEGER_RE.fullmatch(value):
            try:
                return int(value)
            except (ValueError, OverflowError):
                return None
        return None

    def _fetch_all_tickets(self) -> list[dict[str, Any]]:
        """Read all current tickets using only public service.handle calls."""
        items: list[dict[str, Any]] = []
        cursor: str | None = None

        while True:
            query: dict[str, Any] = {"limit": _UPSTREAM_LIMIT}
            if cursor is not None:
                query["cursor"] = cursor

            status_code, payload = self._service.handle(
                "GET", "/v1/tickets", query=query
            )
            self._raise_for_error(status_code, payload)

            page_items = payload.get("items", [])
            if isinstance(page_items, list):
                items.extend(page_items)

            if not payload.get("has_more"):
                break

            next_cursor = payload.get("next_cursor")
            if not isinstance(next_cursor, str) or not next_cursor:
                break
            cursor = next_cursor

        return items

    def list_tickets(self, page: int = 1, per_page: int = 10) -> dict:
        parsed_page = self._parse_legacy_integer(page)
        parsed_per_page = self._parse_legacy_integer(per_page)

        if (
            parsed_page is None
            or parsed_page < 1
            or parsed_per_page is None
            or parsed_per_page < 1
            or parsed_per_page > _LEGACY_PAGE_LIMIT
        ):
            raise ApiError(400, "INVALID_PAGE", False)

        all_items = self._fetch_all_tickets()
        total = len(all_items)
        start = (parsed_page - 1) * parsed_per_page

        if start >= total:
            page_items: list[dict[str, Any]] = []
        else:
            page_items = [
                dict(ticket)
                for ticket in all_items[start : start + parsed_per_page]
            ]

        return {
            "items": page_items,
            "page": parsed_page,
            "per_page": parsed_per_page,
            "total": total,
        }

    def deliver(self, ref: str, title: str, priority: str) -> dict:
        headers = {"Idempotency-Key": ref}
        body = {"title": title, "priority": priority}

        try:
            status_code, payload = self._service.handle(
                "POST", "/v1/tickets", headers=headers, body=body
            )
        except TimeoutError:
            # Retry exactly once with the identical request. The idempotency
            # key makes a lost-response retry safe.
            status_code, payload = self._service.handle(
                "POST", "/v1/tickets", headers=headers, body=body
            )

        self._raise_for_error(status_code, payload)
        return payload["ticket"]
