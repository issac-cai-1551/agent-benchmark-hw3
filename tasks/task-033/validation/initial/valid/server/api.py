from collections import Counter
import json
from pathlib import Path

PRIORITIES = ("low", "normal", "high")


def _to_int(x):
    if type(x) is int:
        return x
    if isinstance(x, str):
        t = x.strip()
        if t.startswith("-") and len(t) > 1 and t[1:].isascii() and t[1:].isdigit():
            return -int(t[1:])
        if t.isascii() and t.isdigit():
            return int(t)
    return None


class TicketService:
    def __init__(self, seed_path="data/seed_tickets.json"):
        self._store = [dict(r) for r in json.loads(Path(seed_path).read_text("utf-8"))]

    def handle(self, method, path, query=None, headers=None, body=None):
        verb = (method or "").upper()
        params = {} if query is None else dict(query)

        if verb == "POST" and path == "/v1/tickets":
            if not isinstance(body, dict):
                return 400, {"error": {"code": "INVALID_ARGUMENT", "retryable": False}}
            title = body.get("title")
            prio = body.get("priority")
            if not isinstance(title, str) or not title.strip() or prio not in PRIORITIES:
                return 400, {"error": {"code": "INVALID_ARGUMENT", "retryable": False}}
            seq = max((int(r["id"][2:]) for r in self._store), default=1000) + 1
            rec = {"id": f"T-{seq}", "title": title.strip(), "priority": prio, "status": "open"}
            self._store.append(rec)
            return 201, {"ticket": dict(rec)}

        if verb == "GET" and path == "/v1/tickets":
            if set(params) - {"page", "per_page"}:
                return 400, {"error": {"code": "INVALID_PAGE", "retryable": False}}
            pg = 1 if params.get("page") is None else _to_int(params["page"])
            sz = 10 if params.get("per_page") is None else _to_int(params["per_page"])
            if pg is None or sz is None or pg < 1 or sz < 1 or sz > 50:
                return 400, {"error": {"code": "INVALID_PAGE", "retryable": False}}
            rows = sorted(self._store, key=lambda r: r["id"])
            offset = (pg - 1) * sz
            return 200, {
                "items": [dict(r) for r in rows[offset : offset + sz]],
                "page": pg,
                "per_page": sz,
                "total": len(rows),
            }

        if verb == "GET" and path == "/v1/tickets/stats":
            sc = Counter(r["status"] for r in self._store)
            pc = Counter(r["priority"] for r in self._store)
            return 200, {
                "total": len(self._store),
                "by_status": {"open": sc["open"], "closed": sc["closed"]},
                "by_priority": {"low": pc["low"], "normal": pc["normal"], "high": pc["high"]},
            }

        return 404, {"error": {"code": "NOT_FOUND", "retryable": False}}
