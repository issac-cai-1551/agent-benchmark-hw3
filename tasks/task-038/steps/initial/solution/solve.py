import csv
import json
from pathlib import Path


def resolve_baseline():
    g = json.loads(Path("global_defaults.json").read_text(encoding="utf-8-sig"))
    services = json.loads(Path("services.json").read_text(encoding="utf-8-sig"))
    constraints = json.loads(Path("env_constraints.json").read_text(encoding="utf-8-sig"))

    deployments = {}
    rows = []
    for env in constraints["envs"]:
        deployments[env] = {}
        frozen_set = set(constraints[env]["frozen_services"])
        for svc, cfg in services.items():
            ov = cfg.get("env_overrides", {}).get(env, {})
            replicas = ov.get("replicas", cfg.get("replicas", g["replicas"]))
            timeout_ms = ov.get("timeout_ms", cfg.get("timeout_ms", g["timeout_ms"]))
            flags = sorted(
                set(g.get("feature_flags", []))
                | set(cfg.get("feature_flags", []))
                | set(ov.get("feature_flags", []))
            )
            frozen = svc in frozen_set
            deployments[env][svc] = {
                "replicas": replicas,
                "timeout_ms": timeout_ms,
                "feature_flags": flags,
                "frozen": frozen,
            }
            rows.append([
                env,
                svc,
                str(replicas),
                str(timeout_ms),
                ";".join(flags) if flags else "NONE",
                "true" if frozen else "false",
            ])
    return deployments, rows


def main():
    deployments, rows = resolve_baseline()
    Path("effective_deployments.json").write_text(
        json.dumps(deployments, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    with open("release_manifest.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["env", "service", "replicas", "timeout_ms", "feature_flags", "frozen"])
        w.writerows(rows)


if __name__ == "__main__":
    main()
