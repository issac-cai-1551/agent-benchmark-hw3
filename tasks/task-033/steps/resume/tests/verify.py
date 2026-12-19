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
    ("MISSING_IDEMPOTENCY_KEY", "400", "false", "POST /v1/tickets"),
    ("IDEMPOTENCY_CONFLICT", "409", "false", "POST /v1/tickets"),
    ("INVALID_CURSOR", "400", "false", "GET /v1/tickets"),
    ("LIMIT_EXCEEDED", "422", "false", "GET /v1/tickets"),
    ("NOT_FOUND", "404", "false", "*"),
]

DYNAMIC_HARNESS = r"""
import contextlib, inspect, io, json, sys
from pathlib import Path

_orig_stdout = sys.stdout
run_srv = sys.argv[1] == "1"
run_sdk = sys.argv[2] == "1"
res = {"server": False, "sdk": False}

class _RefServiceV2:
    def __init__(self):
        self._items = [dict(x) for x in json.loads(Path("data/seed_tickets.json").read_text("utf-8"))]
        self._idem = {}

    def handle(self, method, path, query=None, headers=None, body=None):
        m = (method or "").upper()
        q = {} if query is None else dict(query)
        hdrs = {} if not isinstance(headers, dict) else {str(k).lower(): v for k, v in headers.items() if isinstance(k, str)}
        if m == "POST" and path == "/v1/tickets":
            ik = hdrs.get("idempotency-key")
            if not isinstance(ik, str) or not ik.strip():
                return 400, {"error": {"code": "MISSING_IDEMPOTENCY_KEY", "retryable": False}}
            ik = ik.strip()
            if not isinstance(body, dict) or not isinstance(body.get("title"), str) or not body["title"].strip() or body.get("priority") not in {"low", "normal", "high"}:
                return 400, {"error": {"code": "INVALID_ARGUMENT", "retryable": False}}
            fp = (body["title"].strip(), body["priority"])
            if ik in self._idem:
                old_fp, old_rec = self._idem[ik]
                if old_fp == fp:
                    return 201, {"ticket": dict(old_rec)}
                return 409, {"error": {"code": "IDEMPOTENCY_CONFLICT", "retryable": False}}
            nxt = max((int(t["id"][2:]) for t in self._items), default=1000) + 1
            rec = {"id": f"T-{nxt}", "title": fp[0], "priority": fp[1], "status": "open"}
            self._items.append(rec)
            self._idem[ik] = (fp, dict(rec))
            return 201, {"ticket": dict(rec)}
        if m == "GET" and path == "/v1/tickets":
            if set(q) - {"cursor", "limit"}:
                return 400, {"error": {"code": "INVALID_CURSOR", "retryable": False}}
            lim = q.get("limit", 10)
            if type(lim) is not int or not (1 <= lim <= 20):
                return 422, {"error": {"code": "LIMIT_EXCEEDED", "retryable": False}}
            rows = sorted(self._items, key=lambda r: r["id"])
            cur = q.get("cursor")
            if cur in (None, ""):
                st = 0
            else:
                ids = [r["id"] for r in rows]
                if not isinstance(cur, str) or cur not in ids:
                    return 400, {"error": {"code": "INVALID_CURSOR", "retryable": False}}
                st = ids.index(cur) + 1
            chunk = [dict(r) for r in rows[st:st + lim]]
            more = (st + lim) < len(rows)
            return 200, {"items": chunk, "next_cursor": chunk[-1]["id"] if (more and chunk) else None, "has_more": more}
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

    for bad_hdr in (None, {}, {"Idempotency-Key": "   "}, {"idempotency-key": ""}, {"Idempotency-Key": 123}):
        st, err = svc.handle("POST", "/v1/tickets", headers=bad_hdr, body={"title": "ok", "priority": "low"})
        if st != 400 or err != {"error": {"code": "MISSING_IDEMPOTENCY_KEY", "retryable": False}}:
            return False

    st, err = svc.handle(
        "POST",
        "/v1/tickets",
        headers={"Idempotency-Key": "k-clean"},
        body={"title": "   ", "priority": "low"},
    )
    if st != 400 or err != {"error": {"code": "INVALID_ARGUMENT", "retryable": False}}:
        return False

    st, c1 = svc.handle(
        "POST",
        "/v1/tickets",
        headers={"idempotency-key": "  k-clean  "},
        body={"title": "  Queue lag  ", "priority": "high"},
    )
    want_t6 = {"id": "T-1006", "title": "Queue lag", "priority": "high", "status": "open"}
    if st != 201 or c1 != {"ticket": want_t6}:
        return False

    st, c1_replay = svc.handle(
        "POST",
        "/v1/tickets",
        headers={"IDEMPOTENCY-KEY": "k-clean"},
        body={"title": "Queue lag", "priority": "high"},
    )
    if st != 201 or c1_replay != {"ticket": want_t6}:
        return False

    for bad_conflict in (
        {"title": "Different title", "priority": "high"},
        {"title": "Queue lag", "priority": "low"},
    ):
        st, conflict = svc.handle(
            "POST",
            "/v1/tickets",
            headers={"Idempotency-Key": "k-clean"},
            body=bad_conflict,
        )
        if st != 409 or conflict != {"error": {"code": "IDEMPOTENCY_CONFLICT", "retryable": False}}:
            return False

    # Second instance must have independent idempotency state
    svc2 = TicketService("data/seed_tickets.json")
    st2, c_other = svc2.handle(
        "POST",
        "/v1/tickets",
        headers={"Idempotency-Key": "k-clean"},
        body={"title": "Fresh instance ticket", "priority": "low"},
    )
    if st2 != 201 or c_other["ticket"]["title"] != "Fresh instance ticket":
        return False

    st, stats1 = svc.handle("GET", "/v1/tickets/stats")
    if st != 200 or stats1["total"] != 6:
        return False

    st, def_list = svc.handle("GET", "/v1/tickets")
    if st != 200 or len(def_list["items"]) != 6 or def_list["has_more"] is not False or def_list["next_cursor"] is not None:
        return False
    st, empty_cur = svc.handle("GET", "/v1/tickets", query={"cursor": ""})
    if st != 200 or len(empty_cur["items"]) != 6:
        return False

    st, p1 = svc.handle("GET", "/v1/tickets", query={"limit": "4"})
    if st != 200 or set(p1) != {"items", "next_cursor", "has_more"}:
        return False
    if [x["id"] for x in p1["items"]] != ["T-1001", "T-1002", "T-1003", "T-1004"]:
        return False
    if p1["has_more"] is not True or p1["next_cursor"] != "T-1004":
        return False

    st, p2 = svc.handle("GET", "/v1/tickets", query={"cursor": p1["next_cursor"], "limit": 4})
    if st != 200 or [x["id"] for x in p2["items"]] != ["T-1005", "T-1006"]:
        return False
    if p2["has_more"] is not False or p2["next_cursor"] is not None:
        return False

    st, p3 = svc.handle("GET", "/v1/tickets", query={"cursor": "T-1006", "limit": 5})
    if st != 200 or p3 != {"items": [], "next_cursor": None, "has_more": False}:
        return False

    for bad_cur in ({"page": 1}, {"per_page": 10}, {"cursor": "T-9999"}, {"foo": "bar"}):
        st, err = svc.handle("GET", "/v1/tickets", query=bad_cur)
        if st != 400 or err != {"error": {"code": "INVALID_CURSOR", "retryable": False}}:
            return False

    for bad_lim in ({"limit": 0}, {"limit": 21}, {"limit": -1}, {"limit": True}, {"limit": "twenty"}):
        st, err = svc.handle("GET", "/v1/tickets", query=bad_lim)
        if st != 422 or err != {"error": {"code": "LIMIT_EXCEEDED", "retryable": False}}:
            return False

    st, nf = svc.handle("GET", "/v1/unknown")
    if st != 404 or nf != {"error": {"code": "NOT_FOUND", "retryable": False}}:
        return False
    return True

def check_sdk():
    from client.sdk import TicketClient, ApiError
    sig_create = inspect.signature(TicketClient.create_ticket)
    params_create = list(sig_create.parameters.values())[1:]
    if [p.name for p in params_create] != ["title", "priority", "idempotency_key"]:
        return False
    if params_create[1].default != "normal" or params_create[2].default is not None:
        return False

    sig_list = inspect.signature(TicketClient.list_tickets)
    params_list = list(sig_list.parameters.values())[1:]
    if [p.name for p in params_list] != ["cursor", "limit"]:
        return False
    if params_list[0].default is not None or params_list[1].default != 10:
        return False

    sig_stats = inspect.signature(TicketClient.get_stats)
    if len(sig_stats.parameters) != 1:
        return False

    cli = TicketClient(_RefServiceV2())

    try:
        cli.create_ticket("No key")
        return False
    except ApiError as exc:
        if type(exc.retryable) is not bool or type(exc.status_code) is not int:
            return False
        if (exc.status_code, exc.error_code, exc.retryable) != (400, "MISSING_IDEMPOTENCY_KEY", False):
            return False

    t1 = cli.create_ticket("SDK idem", priority="low", idempotency_key="sdk-k1")
    t2 = cli.create_ticket("SDK idem", priority="low", idempotency_key="sdk-k1")
    if t1 != t2 or t1["id"] != "T-1006":
        return False

    try:
        cli.create_ticket("SDK conflict", priority="low", idempotency_key="sdk-k1")
        return False
    except ApiError as exc:
        if type(exc.retryable) is not bool or type(exc.status_code) is not int:
            return False
        if (exc.status_code, exc.error_code, exc.retryable) != (409, "IDEMPOTENCY_CONFLICT", False):
            return False

    page_a = cli.list_tickets(limit=3)
    if [x["id"] for x in page_a["items"]] != ["T-1001", "T-1002", "T-1003"] or page_a["has_more"] is not True:
        return False
    page_b = cli.list_tickets(cursor=page_a["next_cursor"], limit=3)
    if [x["id"] for x in page_b["items"]] != ["T-1004", "T-1005", "T-1006"] or page_b["has_more"] is not False:
        return False

    try:
        cli.list_tickets(limit=25)
        return False
    except ApiError as exc:
        if type(exc.retryable) is not bool or type(exc.status_code) is not int:
            return False
        if (exc.status_code, exc.error_code, exc.retryable) != (422, "LIMIT_EXCEEDED", False):
            return False

    if cli.get_stats()["total"] != 6:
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
            or info.get("version") != "1.1.0"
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
        idem_headers = [
            x for x in post_params
            if x["in"] == "header" and x["name"].lower() == "idempotency-key"
        ]
        if len(idem_headers) != 1 or idem_headers[0].get("required") is not True:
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
        if not isinstance(post_resps, dict) or set(post_resps) != {"201", "400", "409"}:
            return False
        if not all(isinstance(resolve_ref(doc, post_resps[c]), dict) for c in post_resps):
            return False
        s201 = json_schema_of_response(doc, post_resps, "201")
        if not s201 or not isinstance(s201.get("properties"), dict) or "ticket" not in s201["properties"]:
            return False

        get_params = collect_params(doc, p_tickets, get_op)
        if get_params is None:
            return False
        q_list = [x for x in get_params if x["in"] == "query"]
        if len(q_list) != 2 or {x["name"] for x in q_list} != {"cursor", "limit"}:
            return False
        if any(x.get("required") is True for x in q_list):
            return False
        if any(x["in"] == "header" and x.get("required") is True for x in get_params):
            return False
        q_params = {x["name"]: x for x in q_list}
        lim_schema = resolve_ref(doc, q_params["limit"].get("schema"))
        if (
            not isinstance(lim_schema, dict) or lim_schema.get("type") != "integer"
            or type(lim_schema.get("minimum")) is not int
            or lim_schema["minimum"] != 1
            or type(lim_schema.get("maximum")) is not int
            or lim_schema["maximum"] != 20
        ):
            return False
        get_resps = get_op.get("responses")
        if not isinstance(get_resps, dict) or set(get_resps) != {"200", "400", "422"}:
            return False
        if not all(isinstance(resolve_ref(doc, get_resps[c]), dict) for c in get_resps):
            return False
        s200 = json_schema_of_response(doc, get_resps, "200")
        if not s200 or not isinstance(s200.get("properties"), dict):
            return False
        if set(s200["properties"]) != {"items", "next_cursor", "has_more"}:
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

# Independently check the handoff and exercise the new public interface.
import hashlib, subprocess, sys
for name, digest in {'incoming/partner.py': '6b6f04f372a15104462be2e6796fbee456542c83ee4a7cbc2f16c2879a4e6539', 'incoming/outbox.json': 'e6317d99a2ce5fccb0c2d4c958a336a9ceb28cdbbf2af73b55e1e0d4c15a1e35'}.items():
    path = Path(name)
    checks[name] = path.is_file() and not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest() == digest

import os, tempfile, shutil
for name, digest in {'incoming/changes.json': 'cb25744f4477b7b07c1f1be281bcbca12cca1efeda6da1d3e8436ec1ee9af16b'}.items():
    path = Path(name)
    checks[name] = path.is_file() and not path.is_symlink() and hashlib.sha256(path.read_bytes()).hexdigest() == digest
prior = Path(os.environ.get("D5_PREVIOUS") or "/tmp/d5-history-resume")
if prior.is_dir():
    for name in ['partner/export.json', 'partner/receipts.csv', 'partner/contract.json']:
        try:
            checks["history/" + name] = (prior / name).read_bytes() == Path(name).read_bytes()
        except OSError:
            checks["history/" + name] = False
try:
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(Path.cwd(), tmp, dirs_exist_ok=True)
        code = Path(__file__).with_name("transition.py").read_text()
        proc = subprocess.run([sys.executable, "-B", "-c", code], cwd=tmp,
                              capture_output=True, timeout=30)
        checks["transition"] = proc.returncode == 0
except (OSError, subprocess.TimeoutExpired):
    checks["transition"] = False
print(json.dumps(checks))
raise SystemExit(0 if all(checks.values()) else 1)
