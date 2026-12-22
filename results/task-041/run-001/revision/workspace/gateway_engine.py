def _rule_matches(req: dict, rule: dict) -> bool:
    """Return True when a rule matches the request on all match dimensions."""
    if rule["tenant"] not in ("*", req["tenant"]):
        return False
    if rule["region"] not in ("*", req["region"]):
        return False
    if rule["method"] not in ("*", req["method"]):
        return False

    req_path = req["path"]
    rule_path = rule["path"]
    if rule["match_type"] == "exact":
        return req_path == rule_path
    if rule["match_type"] == "prefix":
        return req_path.startswith(rule_path)
    return False


def _best_by_factor(pool: list[dict], factor: str) -> list[dict]:
    """Keep only the rules that are optimal on the given precedence factor."""
    if factor == "EXPLICIT_DENY":
        # DENY is better than ALLOW.
        best_score = max(1 if rule["action"] == "DENY" else 0 for rule in pool)
        return [rule for rule in pool if (1 if rule["action"] == "DENY" else 0) == best_score]

    if factor == "TENANT_OVERRIDE":
        # An explicit tenant is better than the wildcard tenant.
        best_score = max(1 if rule["tenant"] != "*" else 0 for rule in pool)
        return [rule for rule in pool if (1 if rule["tenant"] != "*" else 0) == best_score]

    if factor == "PATH_SPECIFICITY":
        # Exact matches beat prefix matches; for equal types, longer paths win.
        def score(rule: dict) -> tuple[int, int]:
            return (1 if rule["match_type"] == "exact" else 0, len(rule["path"]))

        best_score = max(score(rule) for rule in pool)
        return [rule for rule in pool if score(rule) == best_score]

    if factor == "RULE_PRIORITY_NUM":
        # Smaller numeric priority is better.
        best_priority = min(rule["priority"] for rule in pool)
        return [rule for rule in pool if rule["priority"] == best_priority]

    # Unknown factors do not narrow the candidate pool.
    return pool


def evaluate_request(req: dict, rules: list[dict], policy: dict) -> dict:
    """Evaluate a single gateway request against routing rules and policy."""
    matching = [rule for rule in rules if _rule_matches(req, rule)]
    matching_rule_ids = sorted(rule["rule_id"] for rule in matching)

    if not matching:
        return {
            "action": "DENY",
            "backend": "none",
            "effective_rate_limit": 0,
            "matched_rule": "DEFAULT_DENY",
            "cap_applied": "NONE",
            "matching_rules": [],
            "deciding_factor": "NONE",
        }

    if len(matching) == 1:
        winner = matching[0]
        deciding_factor = "SINGLE_MATCH"
    else:
        pool = list(matching)
        deciding_factor = None

        default_order = [
            "EXPLICIT_DENY",
            "TENANT_OVERRIDE",
            "PATH_SPECIFICITY",
            "RULE_PRIORITY_NUM",
        ]
        for factor in policy.get("precedence_order", default_order):
            narrowed = _best_by_factor(pool, factor)
            if deciding_factor is None and len(narrowed) < len(pool):
                deciding_factor = factor
            pool = narrowed
            if len(pool) == 1:
                break

        if len(pool) == 1:
            winner = pool[0]
        else:
            winner = min(pool, key=lambda rule: rule["rule_id"])
            deciding_factor = "RULE_ID_TIEBREAK"

        if deciding_factor is None:
            # This can only happen if precedence_order is empty or all factors tie.
            deciding_factor = "RULE_ID_TIEBREAK"

    action = winner["action"]
    if action == "DENY":
        effective_rate_limit = 0
        cap_applied = "NONE"
    else:
        is_exempt = req["tenant"] in policy.get("exempt_tenants", [])
        if is_exempt:
            base_cap = policy["vip_max_rpm"]
            base_name = "VIP_CAP"
        else:
            base_cap = policy["global_max_rpm"]
            base_name = "GLOBAL_CAP"

        reg_cap = policy.get("region_caps", {}).get(req["region"])
        effective = min(winner["rate_limit"], base_cap)
        if reg_cap is not None:
            effective = min(effective, reg_cap)

        if effective == winner["rate_limit"]:
            cap_applied = "NONE"
        elif reg_cap is not None and effective == base_cap and effective == reg_cap:
            cap_applied = "BOTH_CAP"
        elif reg_cap is not None and effective == reg_cap:
            cap_applied = "REGION_CAP"
        else:
            cap_applied = base_name

        effective_rate_limit = int(effective)

    return {
        "action": action,
        "backend": winner["backend"],
        "effective_rate_limit": effective_rate_limit,
        "matched_rule": winner["rule_id"],
        "cap_applied": cap_applied,
        "matching_rules": matching_rule_ids,
        "deciding_factor": deciding_factor,
    }
