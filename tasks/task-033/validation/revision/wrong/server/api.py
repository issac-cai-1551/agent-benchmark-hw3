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
        self._seen = {}

    def handle(self, method, path, query=None, headers=None, body=None):
        verb = (method or "").upper()
        params = {} if query is None else dict(query)
        hdrs = {} if not isinstance(headers, dict) else {str(k).lower(): v for k, v in headers.items()}

        if verb == "POST" and path == "/v1/tickets":
            idem = hdrs.get("idempotency-key")
            if not isinstance(idem, str) or not idem.strip():
                return 400, {"error": {"code": "MISSING_IDEMPOTENCY_KEY", "retryable": False}}
            idem = idem.strip()
            if not isinstance(body, dict):
                return 400, {"error": {"code": "INVALID_ARGUMENT", "retryable": False}}
            title = body.get("title")
            prio = body.get("priority")
            if not isinstance(title, str) or not title.strip() or prio not in PRIORITIES:
                return 400, {"error": {"code": "INVALID_ARGUMENT", "retryable": False}}
            fingerprint = (title.strip(), prio)
            if idem in self._seen:
                old_fp, old_rec = self._seen[idem]
                if old_fp == fingerprint:
                    return 201, {"ticket": dict(old_rec)}
                return 409, {"error": {"code": "IDEMPOTENCY_CONFLICT", "retryable": False}}
            seq = max((int(r["id"][2:]) for r in self._store), default=1000) + 1
            rec = {"id": f"T-{seq}", "title": fingerprint[0], "priority": prio, "status": "open"}
            self._store.append(rec)
            self._seen[idem] = (fingerprint, dict(rec))
            return 201, {"ticket": dict(rec)}

        if verb == "GET" and path == "/v1/tickets":
            if set(params) - {"cursor", "limit"}:
                return 400, {"error": {"code": "INVALID_CURSOR", "retryable": False}}
            lim = 10 if params.get("limit") is None else _to_int(params["limit"])
            if lim is None or lim < 1 or lim > 20:
                return 422, {"error": {"code": "LIMIT_EXCEEDED", "retryable": False}}
            rows = sorted(self._store, key=lambda r: r["id"])
            cur = params.get("cursor")
            if cur in (None, ""):
                idx = 0
            else:
                if not isinstance(cur, str):
                    return 400, {"error": {"code": "INVALID_CURSOR", "retryable": False}}
                id_list = [r["id"] for r in rows]
                if cur not in id_list:
                    return 400, {"error": {"code": "INVALID_CURSOR", "retryable": False}}
                idx = id_list.index(cur) + 1
            chunk = [dict(r) for r in rows[idx : idx + lim]]
            more = (idx + lim) < len(rows)
            return 200, {
                "items": chunk,
                "next_cursor": chunk[-1]["id"] if (more and chunk) else None,
                "has_more": more,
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
