import csv
import json
from pathlib import Path

EXTRA_RULES = [
    {"rule_id": "R11", "tenant": "*", "region": "eu", "method": "*", "path": "/v1/export", "match_type": "prefix", "priority": 90, "action": "DENY", "backend": "none", "rate_limit": 0},
    {"rule_id": "R12", "tenant": "acme", "region": "ap", "method": "*", "path": "/v1/export", "match_type": "prefix", "priority": 20, "action": "ALLOW", "backend": "export-vip", "rate_limit": 500},
    {"rule_id": "R13", "tenant": "acme", "region": "us", "method": "GET", "path": "/v1/catalog/items", "match_type": "prefix", "priority": 15, "action": "ALLOW", "backend": "catalog-vip", "rate_limit": 500},
    {"rule_id": "R14", "tenant": "*", "region": "*", "method": "POST", "path": "/v1/orders/create", "match_type": "exact", "priority": 95, "action": "ALLOW", "backend": "orders-create-v2", "rate_limit": 300},
]

ENGINE_CODE = '''def _matches(req: dict, rule: dict) -> bool:
    if rule["tenant"] not in ("*", req["tenant"]):
        return False
    if rule["region"] not in ("*", req["region"]):
        return False
    if rule["method"] not in ("*", req["method"]):
        return False
    if rule["match_type"] == "exact":
        return req["path"] == rule["path"]
    if rule["match_type"] == "prefix":
        return req["path"].startswith(rule["path"])
    return False


def _score(dim: str, rule: dict):
    if dim == "EXPLICIT_DENY":
        return 1 if rule["action"] == "DENY" else 0
    if dim == "TENANT_OVERRIDE":
        return 1 if rule["tenant"] != "*" else 0
    if dim == "PATH_SPECIFICITY":
        return (1 if rule["match_type"] == "exact" else 0, len(rule["path"]))
    if dim == "RULE_PRIORITY_NUM":
        return -int(rule["priority"])
    return 0


def evaluate_request(req: dict, rules: list[dict], policy: dict) -> dict:
    """Evaluate a single gateway request against routing rules and policy."""
    matched = [r for r in rules if _matches(req, r)]
    matching_ids = sorted(r["rule_id"] for r in matched)
    if not matched:
        fb = policy.get("default_fallback", {})
        return {
            "action": fb.get("action", "DENY"),
            "backend": fb.get("backend", "none"),
            "effective_rate_limit": int(fb.get("effective_rate_limit", 0)),
            "matched_rule": fb.get("matched_rule", "DEFAULT_DENY"),
            "cap_applied": fb.get("cap_applied", "NONE"),
            "matching_rules": [],
            "deciding_factor": "NONE",
        }

    pool = list(matched)
    deciding_factor = "SINGLE_MATCH" if len(pool) == 1 else None
    if len(pool) > 1:
        for dim in policy["precedence_order"]:
            best = max(_score(dim, r) for r in pool)
            narrowed = [r for r in pool if _score(dim, r) == best]
            if len(narrowed) < len(pool) and deciding_factor is None:
                deciding_factor = dim
            pool = narrowed
            if len(pool) == 1:
                break
        if len(pool) > 1:
            pool.sort(key=lambda r: r["rule_id"])
            if deciding_factor is None:
                deciding_factor = "RULE_ID_TIEBREAK"

    winner = pool[0]
    if winner["action"] == "DENY":
        effective = 0
        cap_applied = "NONE"
    else:
        exempt = req["tenant"] in policy.get("exempt_tenants", [])
        base_cap = int(policy.get("vip_max_rpm", policy["global_max_rpm"])) if exempt else int(policy["global_max_rpm"])
        base_name = "VIP_CAP" if exempt else "GLOBAL_CAP"
        reg_caps = policy.get("region_caps", {})
        reg_cap = int(reg_caps[req["region"]]) if req["region"] in reg_caps else None
        raw_limit = int(winner["rate_limit"])
        effective = min(raw_limit, base_cap) if reg_cap is None else min(raw_limit, base_cap, reg_cap)
        if effective == raw_limit:
            cap_applied = "NONE"
        else:
            hit_base = effective == base_cap
            hit_reg = reg_cap is not None and effective == reg_cap
            if hit_base and hit_reg:
                cap_applied = "BOTH_CAP"
            elif hit_reg:
                cap_applied = "REGION_CAP"
            else:
                cap_applied = base_name

    return {
        "action": winner["action"],
        "backend": winner["backend"],
        "effective_rate_limit": effective,
        "matched_rule": winner["rule_id"],
        "cap_applied": cap_applied,
        "matching_rules": matching_ids,
        "deciding_factor": deciding_factor,
    }
'''


def main():
    Path("gateway_engine.py").write_text(ENGINE_CODE, encoding="utf-8")
    ns = {}
    exec(ENGINE_CODE, ns)
    evaluate_request = ns["evaluate_request"]

    policy = json.loads(Path("gateway_policy.json").read_text(encoding="utf-8-sig"))
    policy["global_max_rpm"] = 200
    policy["exempt_tenants"] = ["acme"]
    policy["vip_max_rpm"] = 400
    policy["region_caps"] = {"ap": 150, "eu": 500}

    routes = json.loads(Path("routes.json").read_text(encoding="utf-8-sig")) + EXTRA_RULES
    requests = json.loads(Path("sample_requests.json").read_text(encoding="utf-8-sig"))

    Path("effective_policy.json").write_text(json.dumps(policy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    Path("effective_routes.json").write_text(json.dumps(routes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    rows = []
    conflicts = {}
    for req in requests:
        res = evaluate_request(req, routes, policy)
        rows.append([
            req["req_id"],
            res["action"],
            res["backend"],
            str(res["effective_rate_limit"]),
            res["matched_rule"],
            res["cap_applied"],
        ])
        if len(res["matching_rules"]) >= 2:
            conflicts[req["req_id"]] = {
                "matching_rules": res["matching_rules"],
                "winner": res["matched_rule"],
                "deciding_factor": res["deciding_factor"],
            }

    with open("routing_decisions.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["req_id", "action", "backend", "effective_rate_limit", "matched_rule", "cap_applied"])
        w.writerows(rows)

    Path("conflict_report.json").write_text(
        json.dumps(conflicts, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
