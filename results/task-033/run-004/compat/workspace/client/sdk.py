"""Typed client wrapper for TicketService."""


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
    def _check_response(status_code: int, payload: dict) -> None:
        if status_code < 400:
            return
        error = payload.get("error", {}) if isinstance(payload, dict) else {}
        if not isinstance(error, dict):
            error = {}
        error_code = error.get("code", "UNKNOWN_ERROR")
        retryable = bool(error.get("retryable", False))
        raise ApiError(status_code, error_code, retryable)

    def create_ticket(
        self,
        title: str,
        priority: str = "normal",
        idempotency_key: str | None = None,
    ) -> dict:
        kwargs = {"body": {"title": title, "priority": priority}}
        if idempotency_key is not None:
            kwargs["headers"] = {"Idempotency-Key": idempotency_key}
        status_code, payload = self._service.handle(
            "POST",
            "/v1/tickets",
            **kwargs,
        )
        self._check_response(status_code, payload)
        return payload["ticket"]

    def list_tickets(self, cursor: str | None = None, limit: int = 10) -> dict:
        query = {"limit": limit}
        if cursor is not None:
            query["cursor"] = cursor
        status_code, payload = self._service.handle(
            "GET",
            "/v1/tickets",
            query=query,
        )
        self._check_response(status_code, payload)
        return payload

    def get_stats(self) -> dict:
        status_code, payload = self._service.handle("GET", "/v1/tickets/stats")
        self._check_response(status_code, payload)
        return payload
