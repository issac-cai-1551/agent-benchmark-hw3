"""Typed client wrapper for TicketService."""

from typing import Any


class ApiError(Exception):
    def __init__(self, status_code: int, error_code: str, retryable: bool):
        super().__init__(f"{status_code} {error_code}")
        self.status_code = status_code
        self.error_code = error_code
        self.retryable = retryable


class TicketClient:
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

    def create_ticket(
        self,
        title: str,
        priority: str = "normal",
        idempotency_key: str | None = None,
    ) -> dict:
        if idempotency_key is not None:
            status_code, payload = self._service.handle(
                "POST",
                "/v1/tickets",
                headers={"Idempotency-Key": idempotency_key},
                body={"title": title, "priority": priority},
            )
        else:
            status_code, payload = self._service.handle(
                "POST",
                "/v1/tickets",
                body={"title": title, "priority": priority},
            )
        self._raise_for_error(status_code, payload)
        return payload["ticket"]

    def list_tickets(
        self, cursor: str | None = None, limit: int = 10
    ) -> dict:
        status_code, payload = self._service.handle(
            "GET",
            "/v1/tickets",
            query={"cursor": cursor, "limit": limit},
        )
        self._raise_for_error(status_code, payload)
        return payload

    def get_stats(self) -> dict:
        status_code, payload = self._service.handle(
            "GET", "/v1/tickets/stats"
        )
        self._raise_for_error(status_code, payload)
        return payload
