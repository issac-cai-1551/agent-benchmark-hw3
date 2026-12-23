import csv
import json
from collections import Counter
from pathlib import Path


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate keys")
    return dict(pairs)


EXPECTED_DEPLOYMENTS = {
    "dev": {
        "checkout": {"replicas": 3, "timeout_ms": 3000, "feature_flags": ["idempotency_v2", "metrics_v1"], "frozen": False},
        "search": {"replicas": 2, "timeout_ms": 1500, "feature_flags": ["fuzzy_match", "metrics_v1"], "frozen": False},
        "inventory": {"replicas": 2, "timeout_ms": 2000, "feature_flags": ["metrics_v1"], "frozen": False},
        "notifier": {"replicas": 1, "timeout_ms": 4000, "feature_flags": ["async_retry", "metrics_v1"], "frozen": False},
    },
    "staging": {
        "checkout": {"replicas": 3, "timeout_ms": 3000, "feature_flags": ["idempotency_v2", "metrics_v1"], "frozen": False},
        "search": {"replicas": 2, "timeout_ms": 1500, "feature_flags": ["fuzzy_match", "metrics_v1"], "frozen": False},
        "inventory": {"replicas": 3, "timeout_ms": 2000, "feature_flags": ["metrics_v1"], "frozen": False},
        "notifier": {"replicas": 1, "timeout_ms": 4000, "feature_flags": ["async_retry", "metrics_v1"], "frozen": False},
    },
    "prod": {
        "checkout": {"replicas": 4, "timeout_ms": 2500, "feature_flags": ["idempotency_v2", "metrics_v1", "strict_audit"], "frozen": True},
        "search": {"replicas": 4, "timeout_ms": 1500, "feature_flags": ["fuzzy_match", "metrics_v1"], "frozen": False},
        "inventory": {"replicas": 2, "timeout_ms": 2000, "feature_flags": ["metrics_v1"], "frozen": False},
        "notifier": {"replicas": 2, "timeout_ms": 4000, "feature_flags": ["async_retry", "metrics_v1"], "frozen": False},
    },
}

EXPECTED_HEADER = ["env", "service", "replicas", "timeout_ms", "feature_flags", "frozen"]
EXPECTED_ROWS = [
    ("dev", "checkout", "3", "3000", "idempotency_v2;metrics_v1", "false"),
    ("dev", "search", "2", "1500", "fuzzy_match;metrics_v1", "false"),
    ("dev", "inventory", "2", "2000", "metrics_v1", "false"),
    ("dev", "notifier", "1", "4000", "async_retry;metrics_v1", "false"),
    ("staging", "checkout", "3", "3000", "idempotency_v2;metrics_v1", "false"),
    ("staging", "search", "2", "1500", "fuzzy_match;metrics_v1", "false"),
    ("staging", "inventory", "3", "2000", "metrics_v1", "false"),
    ("staging", "notifier", "1", "4000", "async_retry;metrics_v1", "false"),
    ("prod", "checkout", "4", "2500", "idempotency_v2;metrics_v1;strict_audit", "true"),
    ("prod", "search", "4", "1500", "fuzzy_match;metrics_v1", "false"),
    ("prod", "inventory", "2", "2000", "metrics_v1", "false"),
    ("prod", "notifier", "2", "4000", "async_retry;metrics_v1", "false"),
]


def check_sources():
    try:
        for name in ("precedence_policy.json", "global_defaults.json", "services.json", "env_constraints.json"):
            p = Path(name)
            if p.is_symlink() or not p.is_file():
                return False
            json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        pol = json.loads(Path("precedence_policy.json").read_text(encoding="utf-8-sig"))
        g = json.loads(Path("global_defaults.json").read_text(encoding="utf-8-sig"))
        svcs = json.loads(Path("services.json").read_text(encoding="utf-8-sig"))
        cons = json.loads(Path("env_constraints.json").read_text(encoding="utf-8-sig"))
        return (
            pol.get("priority_order") == ["HARD_CAP", "FREEZE_LOCK", "ENV_OVERRIDE", "ALL_ENV_CHANGE", "SERVICE_DEFAULT", "GLOBAL_DEFAULT"]
            and g.get("replicas") == 2 and g.get("timeout_ms") == 2000
            and set(svcs.keys()) == {"checkout", "search", "inventory", "notifier"}
            and cons.get("prod", {}).get("max_timeout_ms") == 5000
            and cons.get("prod", {}).get("frozen_services") == ["checkout"]
        )
    except (OSError, ValueError, RecursionError):
        return False


def check_deployments():
    p = Path("effective_deployments.json")
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
        return False
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        return data == EXPECTED_DEPLOYMENTS
    except (OSError, ValueError, RecursionError):
        return False


def check_manifest():
    p = Path("release_manifest.csv")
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
            for idx in (2, 3):
                if r[idx].isascii() and r[idx].isdigit():
                    r[idx] = str(int(r[idx]))
            norm.append(tuple(r))
        return Counter(norm) == Counter(EXPECTED_ROWS)
    except (OSError, ValueError, csv.Error):
        return False


def main():
    checks = {
        "sources_intact": check_sources(),
        "effective_deployments.json": check_deployments(),
        "release_manifest.csv": check_manifest(),
    }
    print(json.dumps(checks, ensure_ascii=False))
    raise SystemExit(0 if all(checks.values()) else 1)


if __name__ == "__main__":
    main()
