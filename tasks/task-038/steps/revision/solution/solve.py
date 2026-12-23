import csv
import json
from pathlib import Path

CHANGE_REQUESTS = [
    {"id": "CR-01", "change_type": "NORMAL", "scope": "prod", "service": "search", "fields": {"replicas": 5}},
    {"id": "CR-02", "change_type": "NORMAL", "scope": "prod", "service": "checkout", "fields": {"timeout_ms": 3500}},
    {"id": "CR-03", "change_type": "SECURITY_HOTFIX", "scope": "prod", "service": "checkout", "fields": {"feature_flags_add": ["csrf_strict"]}},
    {"id": "CR-04", "change_type": "SECURITY_HOTFIX", "scope": "prod", "service": "checkout", "fields": {"replicas": 8}},
    {"id": "CR-05", "change_type": "NORMAL", "scope": "ALL", "service": "search", "fields": {"replicas": 3, "timeout_ms": 4500}},
    {"id": "CR-06", "change_type": "NORMAL", "scope": "ALL", "service": "inventory", "fields": {"timeout_ms": 6000}},
    {"id": "CR-07", "change_type": "NORMAL", "scope": "staging", "service": "notifier", "fields": {"replicas": 2, "feature_flags_add": ["batch_mode"]}},
]


def resolve_baseline(g, services, constraints):
    deployments = {}
    for env in constraints["envs"]:
        deployments[env] = {}
        frozen_set = set(constraints[env]["frozen_services"])
        for svc, cfg in services.items():
            ov = cfg.get("env_overrides", {}).get(env, {})
            deployments[env][svc] = {
                "replicas": ov.get("replicas", cfg.get("replicas", g["replicas"])),
                "timeout_ms": ov.get("timeout_ms", cfg.get("timeout_ms", g["timeout_ms"])),
                "feature_flags": sorted(
                    set(g.get("feature_flags", []))
                    | set(cfg.get("feature_flags", []))
                    | set(ov.get("feature_flags", []))
                ),
                "frozen": svc in frozen_set,
            }
    return deployments


def check_target(cr, env, constraints):
    ec = constraints[env]
    fields = cr["fields"]
    reasons = []

    if "replicas" in fields:
        rep = fields["replicas"]
        if not (ec["min_replicas"] <= rep <= ec["max_replicas"]):
            reasons.append("HARD_CAP")
    if "timeout_ms" in fields:
        to = fields["timeout_ms"]
        if to <= 0 or to > ec["max_timeout_ms"]:
            reasons.append("HARD_CAP")

    if cr["service"] in ec["frozen_services"]:
        if cr["change_type"] == "NORMAL":
            reasons.append("FREEZE_LOCK")
        elif cr["change_type"] == "SECURITY_HOTFIX":
            if "replicas" in fields or "timeout_ms" in fields:
                reasons.append("FREEZE_LOCK")

    return sorted(set(reasons))


def main():
    g = json.loads(Path("global_defaults.json").read_text(encoding="utf-8-sig"))
    services = json.loads(Path("services.json").read_text(encoding="utf-8-sig"))
    constraints = json.loads(Path("env_constraints.json").read_text(encoding="utf-8-sig"))

    deployments = resolve_baseline(g, services, constraints)
    audit = {}
    applied_by_target = {}

    for cr in CHANGE_REQUESTS:
        envs = constraints["envs"] if cr["scope"] == "ALL" else [cr["scope"]]
        audit[cr["id"]] = {}
        for env in envs:
            reasons = check_target(cr, env, constraints)
            if reasons:
                audit[cr["id"]][env] = {"status": "REJECTED", "reasons": reasons}
            else:
                audit[cr["id"]][env] = {"status": "APPLIED", "reasons": []}
                applied_by_target.setdefault((env, cr["service"]), []).append(cr)

    # Apply ALL_ENV_CHANGE first, then ENV_OVERRIDE so ENV_OVERRIDE always wins.
    for (env, svc), crs in applied_by_target.items():
        target = deployments[env][svc]
        for tier in ("ALL_ENV_CHANGE", "ENV_OVERRIDE"):
            for cr in crs:
                cr_tier = "ALL_ENV_CHANGE" if cr["scope"] == "ALL" else "ENV_OVERRIDE"
                if cr_tier != tier:
                    continue
                fields = cr["fields"]
                if "replicas" in fields:
                    target["replicas"] = fields["replicas"]
                if "timeout_ms" in fields:
                    target["timeout_ms"] = fields["timeout_ms"]
                if "feature_flags_add" in fields:
                    target["feature_flags"] = sorted(
                        set(target["feature_flags"]) | set(fields["feature_flags_add"])
                    )

    rows = []
    for env in constraints["envs"]:
        for svc, cfg in deployments[env].items():
            flags = cfg["feature_flags"]
            rows.append([
                env,
                svc,
                str(cfg["replicas"]),
                str(cfg["timeout_ms"]),
                ";".join(flags) if flags else "NONE",
                "true" if cfg["frozen"] else "false",
            ])

    Path("effective_deployments.json").write_text(
        json.dumps(deployments, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    with open("release_manifest.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["env", "service", "replicas", "timeout_ms", "feature_flags", "frozen"])
        w.writerows(rows)
    Path("change_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
