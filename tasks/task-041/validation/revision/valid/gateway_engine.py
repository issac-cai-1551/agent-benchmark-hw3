def _matches(req: dict, rule: dict) -> bool:
    if rule["tenant"] not in ("*", req["tenant"]) or rule["region"] not in ("*", req["region"]) or rule["method"] not in ("*", req["method"]):
        return False
    return req["path"] == rule["path"] if rule["match_type"] == "exact" else req["path"].startswith(rule["path"])


def _score(dim: str, rule: dict):
    if dim == "EXPLICIT_DENY":
        return 1 if rule["action"] == "DENY" else 0
    if dim == "TENANT_OVERRIDE":
        return 1 if rule["tenant"] != "*" else 0
    if dim == "PATH_SPECIFICITY":
        return (1 if rule["match_type"] == "exact" else 0, len(rule["path"]))
    return -int(rule["priority"]) if dim == "RULE_PRIORITY_NUM" else 0


def evaluate_request(req: dict, rules: list[dict], policy: dict) -> dict:
    matched = [r for r in rules if _matches(req, r)]
    ids = sorted(r["rule_id"] for r in matched)
    if not matched:
        return {"action": "DENY", "backend": "none", "effective_rate_limit": 0, "matched_rule": "DEFAULT_DENY", "cap_applied": "NONE", "matching_rules": [], "deciding_factor": "NONE"}
    pool = list(matched)
    factor = "SINGLE_MATCH" if len(pool) == 1 else None
    if len(pool) > 1:
        for dim in policy["precedence_order"]:
            best = max(_score(dim, r) for r in pool)
            nxt = [r for r in pool if _score(dim, r) == best]
            if len(nxt) < len(pool) and factor is None:
                factor = dim
            pool = nxt
            if len(pool) == 1:
                break
        if len(pool) > 1:
            pool.sort(key=lambda r: r["rule_id"])
            if factor is None:
                factor = "RULE_ID_TIEBREAK"
    w = pool[0]
    if w["action"] == "DENY":
        eff, cap = 0, "NONE"
    else:
        ex = req["tenant"] in policy.get("exempt_tenants", [])
        bcap = int(policy.get("vip_max_rpm", policy["global_max_rpm"])) if ex else int(policy["global_max_rpm"])
        bname = "VIP_CAP" if ex else "GLOBAL_CAP"
        rcaps = policy.get("region_caps", {})
        rcap = int(rcaps[req["region"]]) if req["region"] in rcaps else None
        raw = int(w["rate_limit"])
        eff = min(raw, bcap) if rcap is None else min(raw, bcap, rcap)
        if eff == raw:
            cap = "NONE"
        elif eff == bcap and rcap is not None and eff == rcap:
            cap = "BOTH_CAP"
        elif rcap is not None and eff == rcap:
            cap = "REGION_CAP"
        else:
            cap = bname
    return {"action": w["action"], "backend": w["backend"], "effective_rate_limit": eff, "matched_rule": w["rule_id"], "cap_applied": cap, "matching_rules": ids, "deciding_factor": factor}
