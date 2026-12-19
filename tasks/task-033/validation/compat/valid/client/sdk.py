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

    def create_ticket(self, title: str, priority: str = "normal", idempotency_key: str | None = None) -> dict:
        hdrs = None if idempotency_key is None else {"idempotency-key": idempotency_key}
        return self._call("POST", "/v1/tickets", headers=hdrs, body={"title": title, "priority": priority})["ticket"]

    def list_tickets(self, cursor: str | None = None, limit: int = 10) -> dict:
        q = {"limit": limit} if cursor is None else {"cursor": cursor, "limit": limit}
        return self._call("GET", "/v1/tickets", query=q)

    def get_stats(self) -> dict:
        return self._call("GET", "/v1/tickets/stats")
