class ApiError(Exception):
    def __init__(self, status_code: int, error_code: str, retryable: bool):
        super().__init__(error_code)
        self.status_code = status_code
        self.error_code = error_code
        self.retryable = retryable


class TicketClient:
    def __init__(self, service):
        self._svc = service

    def _call(self, method, path, **kwargs):
        code, data = self._svc.handle(method, path, **kwargs)
        if code >= 400:
            e = data["error"]
            raise ApiError(code, e["code"], bool(e["retryable"]))
        return data

    def create_ticket(self, title: str, priority: str = "normal") -> dict:
        return self._call("POST", "/v1/tickets", body={"title": title, "priority": priority})["ticket"]

    def list_tickets(self, page: int = 1, per_page: int = 10) -> dict:
        return self._call("GET", "/v1/tickets", query={"page": page, "per_page": per_page})

    def get_stats(self) -> dict:
        return self._call("GET", "/v1/tickets/stats")
