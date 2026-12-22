import csv
import importlib.util
import json
from collections import Counter
from pathlib import Path


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate keys")
    return dict(pairs)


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
        for name in ("gateway_policy.json", "routes.json", "sample_requests.json"):
            p = Path(name)
            if p.is_symlink() or not p.is_file():
                return False
            json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        pol = json.loads(Path("gateway_policy.json").read_text(encoding="utf-8-sig"))
        routes = json.loads(Path("routes.json").read_text(encoding="utf-8-sig"))
        reqs = json.loads(Path("sample_requests.json").read_text(encoding="utf-8-sig"))
        return (
            pol.get("global_max_rpm") == 1000
            and pol.get("exempt_tenants") == []
            and len(routes) == 10
            and len(reqs) == 15
        )
    except (OSError, ValueError, RecursionError):
        return False


def check_effective():
    try:
        ep = Path("effective_policy.json")
        er = Path("effective_routes.json")
        if any(p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000 for p in (ep, er)):
            return False
        pol = json.loads(ep.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        routes = json.loads(er.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        return (
            pol.get("global_max_rpm") == 200
            and pol.get("exempt_tenants") == ["acme"]
            and pol.get("vip_max_rpm") == 400
            and pol.get("region_caps") == {"ap": 150, "eu": 500}
            and len(routes) == 14
            and {r["rule_id"] for r in routes} == {f"R{i:02d}" for i in range(1, 15)}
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
        return res["matched_rule"] == "A1" and res["deciding_factor"] == "RULE_ID_TIEBREAK" and res["effective_rate_limit"] == 200 and res["cap_applied"] == "BOTH_CAP"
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
        return data == EXPECTED_CONFLICTS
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
