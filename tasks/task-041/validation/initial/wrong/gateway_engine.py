def evaluate_request(req: dict, rules: list[dict], policy: dict) -> dict:
    # Bug: lets TENANT_OVERRIDE beat EXPLICIT_DENY
    matched = [r for r in rules if r["tenant"] in ("*", req["tenant"]) and r["region"] in ("*", req["region"]) and r["method"] in ("*", req["method"]) and (req["path"] == r["path"] if r["match_type"] == "exact" else req["path"].startswith(r["path"]))]
    if not matched:
        return {"action": "DENY", "backend": "none", "effective_rate_limit": 0, "matched_rule": "DEFAULT_DENY", "cap_applied": "NONE", "matching_rules": [], "deciding_factor": "NONE"}
    w = min(matched, key=lambda r: (0 if r["tenant"] != "*" else 1, 0 if r["action"] == "DENY" else 1, r["priority"]))
    return {"action": w["action"], "backend": w["backend"], "effective_rate_limit": int(w["rate_limit"]), "matched_rule": w["rule_id"], "cap_applied": "NONE", "matching_rules": sorted(r["rule_id"] for r in matched), "deciding_factor": "TENANT_OVERRIDE"}
