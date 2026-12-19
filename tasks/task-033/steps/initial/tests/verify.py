import csv
import hashlib
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

SEED_SHA256 = "7a40890873212f06eb87f0b24bd802714c981dffa2a5796063d35fca6a931a63"

EXPECTED_CSV_HEADER = ["error_code", "http_status", "retryable", "endpoint"]
EXPECTED_CSV_ROWS = [
    ("INVALID_ARGUMENT", "400", "false", "POST /v1/tickets"),
    ("INVALID_PAGE", "400", "false", "GET /v1/tickets"),
    ("NOT_FOUND", "404", "false", "*"),
]

DYNAMIC_HARNESS = r"""
import contextlib, inspect, io, json, sys
from pathlib import Path

_orig_stdout = sys.stdout
run_srv = sys.argv[1] == "1"
run_sdk = sys.argv[2] == "1"
res = {"server": False, "sdk": False}

class _RefServiceV1:
    def __init__(self):
        self._items = [dict(x) for x in json.loads(Path("data/seed_tickets.json").read_text("utf-8"))]

    def handle(self, method, path, query=None, headers=None, body=None):
        m = (method or "").upper()
        q = {} if query is None else dict(query)
        if m == "POST" and path == "/v1/tickets":
            if not isinstance(body, dict) or not isinstance(body.get("title"), str) or not body["title"].strip() or body.get("priority") not in {"low", "normal", "high"}:
                return 400, {"error": {"code": "INVALID_ARGUMENT", "retryable": False}}
            nxt = max((int(t["id"][2:]) for t in self._items), default=1000) + 1
            rec = {"id": f"T-{nxt}", "title": body["title"].strip(), "priority": body["priority"], "status": "open"}
            self._items.append(rec)
            return 201, {"ticket": dict(rec)}
        if m == "GET" and path == "/v1/tickets":
            pg = q.get("page", 1)
            pp = q.get("per_page", 10)
            if type(pg) is not int or type(pp) is not int or pg < 1 or not (1 <= pp <= 50):
                return 400, {"error": {"code": "INVALID_PAGE", "retryable": False}}
            rows = sorted(self._items, key=lambda r: r["id"])
            st = (pg - 1) * pp
            return 200, {"items": [dict(r) for r in rows[st:st + pp]], "page": pg, "per_page": pp, "total": len(rows)}
        if m == "GET" and path == "/v1/tickets/stats":
            return 200, {
                "total": len(self._items),
                "by_status": {"open": sum(x["status"] == "open" for x in self._items), "closed": sum(x["status"] == "closed" for x in self._items)},
                "by_priority": {k: sum(x["priority"] == k for x in self._items) for k in ("low", "normal", "high")},
            }
        return 404, {"error": {"code": "NOT_FOUND", "retryable": False}}

def check_server():
    from server.api import TicketService
    svc = TicketService("data/seed_tickets.json")
    st, stats0 = svc.handle("GET", "/v1/tickets/stats")
    if st != 200 or stats0 != {
        "total": 5,
        "by_status": {"open": 3, "closed": 2},
        "by_priority": {"low": 1, "normal": 2, "high": 2},
    }:
        return False

    st, page1 = svc.handle("GET", "/v1/tickets", query={"page": "1", "per_page": 2})
    if st != 200 or set(page1) != {"items", "page", "per_page", "total"}:
        return False
    if page1["page"] != 1 or page1["per_page"] != 2 or page1["total"] != 5:
        return False
    if [x["id"] for x in page1["items"]] != ["T-1001", "T-1002"]:
        return False

    st, def_page = svc.handle("GET", "/v1/tickets")
    if st != 200 or def_page["page"] != 1 or def_page["per_page"] != 10 or len(def_page["items"]) != 5:
        return False

    for bad_q in ({"page": 0}, {"per_page": 0}, {"per_page": 51}, {"page": True}, {"page": "abc"}, {"unknown": 1}):
        st, err = svc.handle("GET", "/v1/tickets", query=bad_q)
        if st != 400 or err != {"error": {"code": "INVALID_PAGE", "retryable": False}}:
            return False

    for bad_b in (None, {}, {"title": "   ", "priority": "low"}, {"title": "ok", "priority": "urgent"}):
        st, err = svc.handle("POST", "/v1/tickets", body=bad_b)
        if st != 400 or err != {"error": {"code": "INVALID_ARGUMENT", "retryable": False}}:
            return False

    st, created = svc.handle("POST", "/v1/tickets", body={"title": "  Disk alert  ", "priority": "high"})
    if st != 201 or created != {
        "ticket": {"id": "T-1006", "title": "Disk alert", "priority": "high", "status": "open"}
    }:
        return False

    st, stats1 = svc.handle("GET", "/v1/tickets/stats")
    if st != 200 or stats1["total"] != 6 or stats1["by_status"]["open"] != 4 or stats1["by_priority"]["high"] != 3:
        return False

    st, nf = svc.handle("DELETE", "/v1/tickets")
    if st != 404 or nf != {"error": {"code": "NOT_FOUND", "retryable": False}}:
        return False
    return True

def check_sdk():
    from client.sdk import TicketClient, ApiError
    sig_create = inspect.signature(TicketClient.create_ticket)
    params_create = list(sig_create.parameters.values())[1:]
    if [p.name for p in params_create] != ["title", "priority"] or params_create[1].default != "normal":
        return False

    sig_list = inspect.signature(TicketClient.list_tickets)
    params_list = list(sig_list.parameters.values())[1:]
    if [p.name for p in params_list] != ["page", "per_page"]:
        return False
    if params_list[0].default != 1 or params_list[1].default != 10:
        return False

    sig_stats = inspect.signature(TicketClient.get_stats)
    if len(sig_stats.parameters) != 1:
        return False

    cli = TicketClient(_RefServiceV1())
    t = cli.create_ticket("SDK ticket")
    if t != {"id": "T-1006", "title": "SDK ticket", "priority": "normal", "status": "open"}:
        return False
    lst = cli.list_tickets(page=2, per_page=4)
    if [x["id"] for x in lst["items"]] != ["T-1005", "T-1006"] or lst["total"] != 6:
        return False
    if cli.get_stats()["total"] != 6:
        return False

    try:
        cli.list_tickets(page=0)
        return False
    except ApiError as exc:
        if type(exc.retryable) is not bool or type(exc.status_code) is not int:
            return False
        if (exc.status_code, exc.error_code, exc.retryable) != (400, "INVALID_PAGE", False):
            return False
    return True

with contextlib.redirect_stdout(io.StringIO()):
    if run_srv:
        try:
            res["server"] = bool(check_server())
        except Exception:
            res["server"] = False
    if run_sdk:
        try:
            res["sdk"] = bool(check_sdk())
        except Exception:
            res["sdk"] = False
_orig_stdout.write(json.dumps(res) + "\n")
_orig_stdout.flush()
"""


def unique_pairs(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def valid_regular_file(p: Path) -> bool:
    try:
        return not p.is_symlink() and p.is_file() and p.stat().st_size <= 1_000_000
    except OSError:
        return False


def check_seed() -> bool:
    p = Path("data/seed_tickets.json")
    try:
        return valid_regular_file(p) and hashlib.sha256(p.read_bytes()).hexdigest() == SEED_SHA256
    except OSError:
        return False


def run_dynamic_checks() -> tuple[bool, bool]:
    srv_ok = valid_regular_file(Path("server/api.py"))
    sdk_ok = valid_regular_file(Path("client/sdk.py"))
    if not srv_ok and not sdk_ok:
        return False, False
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path.cwd().resolve())
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        proc = subprocess.run(
            [sys.executable, "-B", "-c", DYNAMIC_HARNESS, "1" if srv_ok else "0", "1" if sdk_ok else "0"],
            cwd=Path.cwd(),
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
        )
        if proc.returncode != 0:
            return False, False
        out = json.loads(proc.stdout.strip())
        if not isinstance(out, dict):
            return False, False
        return srv_ok and bool(out.get("server")), sdk_ok and bool(out.get("sdk"))
    except (OSError, ValueError, TypeError, UnicodeDecodeError, subprocess.SubprocessError):
        return False, False


def resolve_ref(doc: dict, node, depth: int = 0):
    if depth > 12:
        return None
    if not isinstance(node, dict):
        return node
    ref = node.get("$ref")
    if ref is None:
        return node
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return None
    cur = doc
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isascii() and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None
    target = resolve_ref(doc, cur, depth + 1)
    if not isinstance(target, dict):
        return target
    siblings = {k: v for k, v in node.items() if k != "$ref"}
    return {**target, **siblings} if siblings else target


def json_schema_of_response(doc: dict, responses: dict, code: str) -> dict | None:
    resp = resolve_ref(doc, responses.get(code))
    if not isinstance(resp, dict):
        return None
    content = resp.get("content")
    if not isinstance(content, dict):
        return None
    media = content.get("application/json")
    if not isinstance(media, dict):
        return None
    schema = resolve_ref(doc, media.get("schema"))
    return schema if isinstance(schema, dict) else None


def collect_params(doc: dict, path_item: dict, op: dict) -> list[dict] | None:
    merged = {}
    for src in (path_item.get("parameters", []), op.get("parameters", [])):
        if not isinstance(src, list):
            return None
        seen_in_list = set()
        for item in src:
            resolved = resolve_ref(doc, item)
            if not isinstance(resolved, dict):
                return None
            loc = resolved.get("in")
            name = resolved.get("name")
            if not isinstance(loc, str) or not isinstance(name, str) or not name:
                return None
            key = (loc, name.lower() if loc == "header" else name)
            if key in seen_in_list:
                return None
            seen_in_list.add(key)
            merged[key] = resolved
    return list(merged.values())


def check_openapi() -> bool:
    p = Path("spec/openapi.json")
    if not valid_regular_file(p):
        return False
    try:
        doc = json.loads(p.read_text("utf-8-sig"), object_pairs_hook=unique_pairs)
        if not isinstance(doc, dict) or not str(doc.get("openapi", "")).startswith("3.1."):
            return False
        info = doc.get("info")
        if (
            not isinstance(info, dict)
            or not isinstance(info.get("title"), str)
            or not info["title"].strip()
            or info.get("version") != "1.0.0"
        ):
            return False
        paths = doc.get("paths")
        if not isinstance(paths, dict) or set(paths) != {"/v1/tickets", "/v1/tickets/stats"}:
            return False

        p_tickets = paths["/v1/tickets"]
        p_stats = paths["/v1/tickets/stats"]
        if not (isinstance(p_tickets, dict) and isinstance(p_stats, dict)):
            return False
        http_methods = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
        if (set(p_tickets) & http_methods) != {"get", "post"} or (set(p_stats) & http_methods) != {"get"}:
            return False

        post_op = p_tickets["post"]
        get_op = p_tickets["get"]
        stats_op = p_stats["get"]
        if not all(isinstance(x, dict) for x in (post_op, get_op, stats_op)):
            return False

        post_params = collect_params(doc, p_tickets, post_op)
        if post_params is None:
            return False
        if any(param.get("in") == "header" and param.get("required") is True for param in post_params):
            return False
        rb = resolve_ref(doc, post_op.get("requestBody"))
        if not isinstance(rb, dict) or rb.get("required") is not True:
            return False
        rb_content = rb.get("content")
        if not isinstance(rb_content, dict) or not isinstance(rb_content.get("application/json"), dict):
            return False
        rb_schema = resolve_ref(doc, rb_content["application/json"].get("schema"))
        if not isinstance(rb_schema, dict):
            return False
        rb_props = rb_schema.get("properties")
        rb_req = rb_schema.get("required")
        if not isinstance(rb_props, dict) or set(rb_props) != {"title", "priority"}:
            return False
        if not isinstance(rb_req, list) or not all(isinstance(x, str) for x in rb_req) or set(rb_req) != {"title", "priority"}:
            return False
        post_resps = post_op.get("responses")
        if not isinstance(post_resps, dict) or set(post_resps) != {"201", "400"}:
            return False
        if not all(isinstance(resolve_ref(doc, post_resps[c]), dict) for c in post_resps):
            return False
        s201 = json_schema_of_response(doc, post_resps, "201")
        if not s201 or not isinstance(s201.get("properties"), dict) or "ticket" not in s201["properties"]:
            return False

        get_params = collect_params(doc, p_tickets, get_op)
        if get_params is None:
            return False
        q_params = [x for x in get_params if x.get("in") == "query"]
        if len(q_params) != 2 or {x["name"] for x in q_params} != {"page", "per_page"}:
            return False
        if any(x.get("required") is True for x in q_params):
            return False
        get_resps = get_op.get("responses")
        if not isinstance(get_resps, dict) or set(get_resps) != {"200", "400"}:
            return False
        if not all(isinstance(resolve_ref(doc, get_resps[c]), dict) for c in get_resps):
            return False
        s200 = json_schema_of_response(doc, get_resps, "200")
        if not s200 or not isinstance(s200.get("properties"), dict):
            return False
        if set(s200["properties"]) != {"items", "page", "per_page", "total"}:
            return False

        stats_params = collect_params(doc, p_stats, stats_op)
        if stats_params is None or any(x.get("required") is True for x in stats_params):
            return False
        stats_resps = stats_op.get("responses")
        if not isinstance(stats_resps, dict) or set(stats_resps) != {"200"}:
            return False
        st200 = json_schema_of_response(doc, stats_resps, "200")
        if not st200 or not isinstance(st200.get("properties"), dict):
            return False
        if set(st200["properties"]) != {"total", "by_status", "by_priority"}:
            return False
        return True
    except (OSError, UnicodeDecodeError, ValueError, TypeError, KeyError, RecursionError):
        return False


def check_error_csv() -> bool:
    p = Path("docs/error_codes.csv")
    if not valid_regular_file(p):
        return False
    try:
        with p.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f, strict=True))
    except (OSError, UnicodeDecodeError, csv.Error):
        return False
    while len(rows) > 1 and not rows[-1]:
        rows.pop()
    if not rows or rows[0] != EXPECTED_CSV_HEADER:
        return False
    return Counter(map(tuple, rows[1:])) == Counter(EXPECTED_CSV_ROWS)


server_ok, sdk_ok = run_dynamic_checks()
seed_ok = check_seed()
checks = {
    "data/seed_tickets.json": seed_ok,
    "server/api.py": server_ok and seed_ok,
    "client/sdk.py": sdk_ok and seed_ok,
    "spec/openapi.json": check_openapi(),
    "docs/error_codes.csv": check_error_csv(),
}
print(json.dumps(checks))
raise SystemExit(0 if all(checks.values()) else 1)
