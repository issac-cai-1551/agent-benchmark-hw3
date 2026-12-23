def _matches(req: dict, rule: dict) -> bool:
    if rule["tenant"] not in ("*", req["tenant"]) or rule["region"] not in ("*", req["region"]) or rule["method"] not in ("*", req["method"]):
        return False
    return req["path"] == rule["path"] if rule["match_type"] == "exact" else req["path"].startswith(rule["path"])


def evaluate_request(req: dict, rules: list[dict], policy: dict) -> dict:
    # Bug: exempt VIP tenants bypass region_caps
    matched = [r for r in rules if _matches(req, r)]
    if not matched:
        return {"action": "DENY", "backend": "none", "effective_rate_limit": 0, "matched_rule": "DEFAULT_DENY", "cap_applied": "NONE", "matching_rules": [], "deciding_factor": "NONE"}
    w = min(matched, key=lambda r: (0 if r["action"] == "DENY" else 1, 0 if r["tenant"] != "*" else 1, 0 if r["match_type"] == "exact" else 1, -len(r["path"]), int(r["priority"]), r["rule_id"]))
    if w["action"] == "DENY":
        eff, cap = 0, "NONE"
    elif req["tenant"] in policy.get("exempt_tenants", []):
        bcap = int(policy["vip_max_rpm"])
        eff = min(int(w["rate_limit"]), bcap)
        cap = "VIP_CAP" if eff < int(w["rate_limit"]) else "NONE"
    else:
        bcap = int(policy["global_max_rpm"])
        rcap = policy.get("region_caps", {}).get(req["region"])
        eff = min(int(w["rate_limit"]), bcap) if rcap is None else min(int(w["rate_limit"]), bcap, int(rcap))
        cap = "REGION_CAP" if (rcap is not None and eff == int(rcap) and eff < int(w["rate_limit"])) else ("GLOBAL_CAP" if eff < int(w["rate_limit"]) else "NONE")
    return {"action": w["action"], "backend": w["backend"], "effective_rate_limit": eff, "matched_rule": w["rule_id"], "cap_applied": cap, "matching_rules": sorted(r["rule_id"] for r in matched), "deciding_factor": "EXPLICIT_DENY"}
