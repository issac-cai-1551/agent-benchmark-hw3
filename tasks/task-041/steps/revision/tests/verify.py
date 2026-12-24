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

EXPECTED_EFFECTIVE_POLICY = {
    "precedence_order": [
        "EXPLICIT_DENY",
        "TENANT_OVERRIDE",
        "PATH_SPECIFICITY",
        "RULE_PRIORITY_NUM",
    ],
    "global_max_rpm": 200,
    "region_caps": {"ap": 150, "eu": 500},
    "exempt_tenants": ["acme"],
    "vip_max_rpm": 400,
    "default_fallback": {
        "action": "DENY",
        "backend": "none",
        "effective_rate_limit": 0,
        "matched_rule": "DEFAULT_DENY",
        "cap_applied": "NONE",
    },
}

EXPECTED_EFFECTIVE_ROUTES = {
    "R01": {"rule_id": "R01", "tenant": "*", "region": "*", "method": "GET", "path": "/v1/health", "match_type": "exact", "priority": 100, "action": "ALLOW", "backend": "health-svc", "rate_limit": 2000},
    "R02": {"rule_id": "R02", "tenant": "*", "region": "ap", "method": "*", "path": "/v1/admin", "match_type": "prefix", "priority": 50, "action": "DENY", "backend": "none", "rate_limit": 0},
    "R03": {"rule_id": "R03", "tenant": "acme", "region": "*", "method": "*", "path": "/v1/admin", "match_type": "prefix", "priority": 10, "action": "ALLOW", "backend": "admin-vip", "rate_limit": 600},
    "R04": {"rule_id": "R04", "tenant": "*", "region": "*", "method": "POST", "path": "/v1/orders", "match_type": "prefix", "priority": 20, "action": "ALLOW", "backend": "orders-v1", "rate_limit": 400},
    "R05": {"rule_id": "R05", "tenant": "*", "region": "*", "method": "POST", "path": "/v1/orders/bulk", "match_type": "exact", "priority": 80, "action": "ALLOW", "backend": "orders-bulk", "rate_limit": 150},
    "R06": {"rule_id": "R06", "tenant": "beta", "region": "*", "method": "POST", "path": "/v1/orders", "match_type": "prefix", "priority": 90, "action": "ALLOW", "backend": "orders-beta", "rate_limit": 450},
    "R07": {"rule_id": "R07", "tenant": "*", "region": "eu", "method": "GET", "path": "/v1/catalog", "match_type": "prefix", "priority": 40, "action": "ALLOW", "backend": "catalog-eu", "rate_limit": 800},
    "R08": {"rule_id": "R08", "tenant": "*", "region": "*", "method": "GET", "path": "/v1/catalog/items", "match_type": "prefix", "priority": 30, "action": "ALLOW", "backend": "catalog-items", "rate_limit": 1200},
    "R09": {"rule_id": "R09", "tenant": "gamma", "region": "ap", "method": "GET", "path": "/v1/catalog", "match_type": "prefix", "priority": 30, "action": "ALLOW", "backend": "catalog-gamma", "rate_limit": 300},
    "R10": {"rule_id": "R10", "tenant": "*", "region": "*", "method": "*", "path": "/v1/export", "match_type": "prefix", "priority": 50, "action": "ALLOW", "backend": "export-std", "rate_limit": 250},
    "R11": {"rule_id": "R11", "tenant": "*", "region": "eu", "method": "*", "path": "/v1/export", "match_type": "prefix", "priority": 90, "action": "DENY", "backend": "none", "rate_limit": 0},
    "R12": {"rule_id": "R12", "tenant": "acme", "region": "ap", "method": "*", "path": "/v1/export", "match_type": "prefix", "priority": 20, "action": "ALLOW", "backend": "export-vip", "rate_limit": 500},
    "R13": {"rule_id": "R13", "tenant": "acme", "region": "us", "method": "GET", "path": "/v1/catalog/items", "match_type": "prefix", "priority": 15, "action": "ALLOW", "backend": "catalog-vip", "rate_limit": 500},
    "R14": {"rule_id": "R14", "tenant": "*", "region": "*", "method": "POST", "path": "/v1/orders/create", "match_type": "exact", "priority": 95, "action": "ALLOW", "backend": "orders-create-v2", "rate_limit": 300},
}


EXPECTED_HEADER = ["req_id", "action", "backend", "effective_rate_limit", "matched_rule", "cap_applied"]
EXPECTED_ROWS = [
    ("Q01", "ALLOW", "health-svc", "400", "R01", "VIP_CAP"),
    ("Q02", "DENY", "none", "0", "R02", "NONE"),
    ("Q03", "ALLOW", "admin-vip", "400", "R03", "VIP_CAP"),
    ("Q04", "ALLOW", "orders-create-v2", "200", "R14", "GLOBAL_CAP"),
    ("Q05", "ALLOW", "orders-bulk", "150", "R05", "NONE"),
    ("Q06", "ALLOW", "orders-beta", "200", "R06", "GLOBAL_CAP"),
    ("Q07", "ALLOW", "catalog-eu", "200", "R07", "GLOBAL_CAP"),
    ("Q08", "ALLOW", "catalog-items", "200", "R08", "GLOBAL_CAP"),
    ("Q09", "ALLOW", "catalog-items", "200", "R08", "GLOBAL_CAP"),
    ("Q10", "ALLOW", "catalog-gamma", "150", "R09", "REGION_CAP"),
    ("Q11", "DENY", "none", "0", "R11", "NONE"),
    ("Q12", "ALLOW", "export-std", "150", "R10", "REGION_CAP"),
    ("Q13", "DENY", "none", "0", "DEFAULT_DENY", "NONE"),
    ("Q14", "DENY", "none", "0", "R02", "NONE"),
    ("Q15", "ALLOW", "export-vip", "150", "R12", "REGION_CAP"),
]

EXPECTED_CONFLICTS = {
    "Q02": {"matching_rules": ["R02", "R03"], "winner": "R02", "deciding_factor": "EXPLICIT_DENY"},
    "Q04": {"matching_rules": ["R04", "R14"], "winner": "R14", "deciding_factor": "PATH_SPECIFICITY"},
    "Q05": {"matching_rules": ["R04", "R05"], "winner": "R05", "deciding_factor": "PATH_SPECIFICITY"},
    "Q06": {"matching_rules": ["R04", "R05", "R06"], "winner": "R06", "deciding_factor": "TENANT_OVERRIDE"},
    "Q08": {"matching_rules": ["R07", "R08"], "winner": "R08", "deciding_factor": "PATH_SPECIFICITY"},
    "Q10": {"matching_rules": ["R08", "R09"], "winner": "R09", "deciding_factor": "TENANT_OVERRIDE"},
    "Q11": {"matching_rules": ["R10", "R11"], "winner": "R11", "deciding_factor": "EXPLICIT_DENY"},
    "Q15": {"matching_rules": ["R10", "R12"], "winner": "R12", "deciding_factor": "TENANT_OVERRIDE"},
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


def check_effective():
    try:
        ep = Path("effective_policy.json")
        er = Path("effective_routes.json")
        if any(p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000 for p in (ep, er)):
            return False
        pol = json.loads(ep.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        routes = json.loads(er.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        if not isinstance(pol, dict) or not isinstance(routes, list):
            return False
        if not strict_equal(pol, EXPECTED_EFFECTIVE_POLICY):
            return False
        if len(routes) != len(EXPECTED_EFFECTIVE_ROUTES):
            return False
        by_id = {}
        for r in routes:
            if not isinstance(r, dict) or type(r.get("rule_id")) is not str or r["rule_id"] in by_id:
                return False
            by_id[r["rule_id"]] = r
        return set(by_id.keys()) == set(EXPECTED_EFFECTIVE_ROUTES.keys()) and all(
            strict_equal(by_id[k], v) for k, v in EXPECTED_EFFECTIVE_ROUTES.items()
        )
    except (OSError, ValueError, KeyError, RecursionError):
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
        pol = json.loads(Path("effective_policy.json").read_text(encoding="utf-8-sig"))
        rules = json.loads(Path("effective_routes.json").read_text(encoding="utf-8-sig"))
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
        # Synthetic BOTH_CAP and RULE_ID_TIEBREAK tests
        both_pol = {
            "precedence_order": ["EXPLICIT_DENY", "TENANT_OVERRIDE", "PATH_SPECIFICITY", "RULE_PRIORITY_NUM"],
            "global_max_rpm": 200,
            "region_caps": {"ap": 200},
            "exempt_tenants": [],
            "vip_max_rpm": 400,
        }
        tie_rules = [
            {"rule_id": "A2", "tenant": "*", "region": "ap", "method": "GET", "path": "/x", "match_type": "prefix", "priority": 10, "action": "ALLOW", "backend": "b2", "rate_limit": 500},
            {"rule_id": "A1", "tenant": "*", "region": "ap", "method": "GET", "path": "/x", "match_type": "prefix", "priority": 10, "action": "ALLOW", "backend": "b1", "rate_limit": 500},
        ]
        res = fn({"req_id": "S2", "tenant": "gamma", "region": "ap", "method": "GET", "path": "/x/1"}, tie_rules, both_pol)
        return (
            res["matched_rule"] == "A1"
            and res["deciding_factor"] == "RULE_ID_TIEBREAK"
            and type(res["effective_rate_limit"]) is int
            and res["effective_rate_limit"] == 200
            and res["cap_applied"] == "BOTH_CAP"
        )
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
        "effective_configs": check_effective(),
        "gateway_engine.py": check_engine(),
        "routing_decisions.csv": check_csv(),
        "conflict_report.json": check_conflicts(),
    }
    print(json.dumps(checks, ensure_ascii=False))
    raise SystemExit(0 if all(checks.values()) else 1)


if __name__ == "__main__":
    main()
