"""Typed client wrapper for TicketService 1.0.0."""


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
            if not isinstance(error, dict):
                error = {}
            error_code = error.get("code", "")
            retryable = bool(error.get("retryable", False))
            raise ApiError(status_code, error_code, retryable)
        return payload

    def create_ticket(self, title: str, priority: str = "normal") -> dict:
        status_code, payload = self._service.handle(
            "POST",
            "/v1/tickets",
            body={"title": title, "priority": priority},
        )
        response = self._check_response(status_code, payload)
        return response["ticket"]

    def list_tickets(self, page: int = 1, per_page: int = 10) -> dict:
        status_code, payload = self._service.handle(
            "GET",
            "/v1/tickets",
            query={"page": page, "per_page": per_page},
        )
        return self._check_response(status_code, payload)

    def get_stats(self) -> dict:
        status_code, payload = self._service.handle("GET", "/v1/tickets/stats")
        return self._check_response(status_code, payload)
