"""Typed client wrapper for TicketService."""

from __future__ import annotations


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
    def _check_response(status_code: int, payload: dict) -> dict:
        if status_code >= 400:
            error = payload.get("error", {}) if isinstance(payload, dict) else {}
            raise ApiError(
                status_code,
                error.get("code", "UNKNOWN"),
                error.get("retryable", False),
            )
        return payload

    def create_ticket(
        self,
        title: str,
        priority: str = "normal",
        idempotency_key: str | None = None,
    ) -> dict:
        request_kwargs = {"body": {"title": title, "priority": priority}}
        if idempotency_key is not None:
            request_kwargs["headers"] = {"Idempotency-Key": idempotency_key}
        status_code, payload = self._service.handle(
            "POST", "/v1/tickets", **request_kwargs
        )
        payload = self._check_response(status_code, payload)
        return payload["ticket"]

    def list_tickets(self, cursor: str | None = None, limit: int = 10) -> dict:
        status_code, payload = self._service.handle(
            "GET",
            "/v1/tickets",
            query={"cursor": cursor, "limit": limit},
        )
        return self._check_response(status_code, payload)

    def get_stats(self) -> dict:
        status_code, payload = self._service.handle("GET", "/v1/tickets/stats")
        return self._check_response(status_code, payload)
