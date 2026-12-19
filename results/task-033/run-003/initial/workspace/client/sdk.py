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

    def create_ticket(self, title: str, priority: str = "normal") -> dict:
        status_code, payload = self._service.handle(
            "POST",
            "/v1/tickets",
            body={"title": title, "priority": priority},
        )
        self._raise_for_error(status_code, payload)
        return payload["ticket"]

    def list_tickets(self, page: int = 1, per_page: int = 10) -> dict:
        status_code, payload = self._service.handle(
            "GET",
            "/v1/tickets",
            query={"page": page, "per_page": per_page},
        )
        self._raise_for_error(status_code, payload)
        return payload

    def get_stats(self) -> dict:
        status_code, payload = self._service.handle("GET", "/v1/tickets/stats")
        self._raise_for_error(status_code, payload)
        return payload
