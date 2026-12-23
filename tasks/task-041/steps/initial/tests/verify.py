import csv
import hashlib
import importlib.util
import json
from collections import Counter
from pathlib import Path


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate keys")
    return dict(pairs)


def strict_equal(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(strict_equal(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(strict_equal(x, y) for x, y in zip(a, b))
    return a == b


EXPECTED_SOURCE_SHA256 = {
    "gateway_policy.json": "9832230a804c2f655ec7a27a7b96ab745ba6a37e7c2b52582029aa787ba1e59e",
    "routes.json": "7bf0feb5bb085c24d44287a4df25629881f54f6f98af9cc1afd277a61e0604a1",
    "sample_requests.json": "434bb9ce54fd56f8c747701baff7e2cdad2e11cadcc369b1fd5f04eeecf73a20",
}


EXPECTED_HEADER = ["req_id", "action", "backend", "effective_rate_limit", "matched_rule", "cap_applied"]
EXPECTED_ROWS = [
    ("Q01", "ALLOW", "health-svc", "1000", "R01", "GLOBAL_CAP"),
    ("Q02", "DENY", "none", "0", "R02", "NONE"),
    ("Q03", "ALLOW", "admin-vip", "600", "R03", "NONE"),
    ("Q04", "ALLOW", "orders-v1", "400", "R04", "NONE"),
    ("Q05", "ALLOW", "orders-bulk", "150", "R05", "NONE"),
    ("Q06", "ALLOW", "orders-beta", "450", "R06", "NONE"),
    ("Q07", "ALLOW", "catalog-eu", "500", "R07", "REGION_CAP"),
    ("Q08", "ALLOW", "catalog-items", "500", "R08", "REGION_CAP"),
    ("Q09", "ALLOW", "catalog-items", "1000", "R08", "GLOBAL_CAP"),
    ("Q10", "ALLOW", "catalog-gamma", "300", "R09", "NONE"),
    ("Q11", "ALLOW", "export-std", "250", "R10", "NONE"),
    ("Q12", "ALLOW", "export-std", "250", "R10", "NONE"),
    ("Q13", "DENY", "none", "0", "DEFAULT_DENY", "NONE"),
    ("Q14", "DENY", "none", "0", "R02", "NONE"),
    ("Q15", "ALLOW", "export-std", "250", "R10", "NONE"),
]

EXPECTED_CONFLICTS = {
    "Q02": {"matching_rules": ["R02", "R03"], "winner": "R02", "deciding_factor": "EXPLICIT_DENY"},
    "Q05": {"matching_rules": ["R04", "R05"], "winner": "R05", "deciding_factor": "PATH_SPECIFICITY"},
    "Q06": {"matching_rules": ["R04", "R05", "R06"], "winner": "R06", "deciding_factor": "TENANT_OVERRIDE"},
    "Q08": {"matching_rules": ["R07", "R08"], "winner": "R08", "deciding_factor": "PATH_SPECIFICITY"},
    "Q10": {"matching_rules": ["R08", "R09"], "winner": "R09", "deciding_factor": "TENANT_OVERRIDE"},
}


def check_sources():
    try:
        for name, expected_sha in EXPECTED_SOURCE_SHA256.items():
            p = Path(name)
            if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
                return False
            if hashlib.sha256(p.read_bytes()).hexdigest() != expected_sha:
                return False
        return True
    except OSError:
        return False


def check_engine():
    p = Path("gateway_engine.py")
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
        return False
    try:
        spec = importlib.util.spec_from_file_location("gateway_engine", p.resolve())
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        fn = mod.evaluate_request
        pol = json.loads(Path("gateway_policy.json").read_text(encoding="utf-8-sig"))
        rules = json.loads(Path("routes.json").read_text(encoding="utf-8-sig"))
        reqs = json.loads(Path("sample_requests.json").read_text(encoding="utf-8-sig"))
        for req, exp in zip(reqs, EXPECTED_ROWS):
            out = fn(req, rules, pol)
            if (
                out["action"] != exp[1]
                or out["backend"] != exp[2]
                or type(out["effective_rate_limit"]) is not int
                or str(out["effective_rate_limit"]) != exp[3]
                or out["matched_rule"] != exp[4]
                or out["cap_applied"] != exp[5]
            ):
                return False
        # Synthetic tiebreak unit test
        syn_rules = [
            {"rule_id": "Z2", "tenant": "*", "region": "*", "method": "GET", "path": "/a", "match_type": "prefix", "priority": 5, "action": "ALLOW", "backend": "b2", "rate_limit": 100},
            {"rule_id": "Z1", "tenant": "*", "region": "*", "method": "GET", "path": "/a", "match_type": "prefix", "priority": 10, "action": "ALLOW", "backend": "b1", "rate_limit": 100},
        ]
        syn_out = fn({"req_id": "S1", "tenant": "t1", "region": "us", "method": "GET", "path": "/a/b"}, syn_rules, pol)
        return syn_out["matched_rule"] == "Z2" and syn_out["deciding_factor"] == "RULE_PRIORITY_NUM"
    except Exception:
        return False


def check_csv():
    p = Path("routing_decisions.csv")
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
        return False
    try:
        with p.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f, strict=True))
        if not rows or rows[0] != EXPECTED_HEADER:
            return False
        norm = []
        for row in rows[1:]:
            if len(row) != 6:
                return False
            r = list(row)
            if r[3].isascii() and r[3].isdigit():
                r[3] = str(int(r[3]))
            norm.append(tuple(r))
        return Counter(norm) == Counter(EXPECTED_ROWS)
    except (OSError, ValueError, csv.Error):
        return False


def check_conflicts():
    p = Path("conflict_report.json")
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
        return False
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        return strict_equal(data, EXPECTED_CONFLICTS)
    except (OSError, ValueError, RecursionError):
        return False


def main():
    checks = {
        "sources_intact": check_sources(),
        "gateway_engine.py": check_engine(),
        "routing_decisions.csv": check_csv(),
        "conflict_report.json": check_conflicts(),
    }
    print(json.dumps(checks, ensure_ascii=False))
    raise SystemExit(0 if all(checks.values()) else 1)


if __name__ == "__main__":
    main()
