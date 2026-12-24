import csv
import hashlib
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
    "precedence_policy.json": "28fb29125f9134f47023de52a51fa110ef8ba6829c5db73aadf51b73a4040a84",
    "global_defaults.json": "5b89ab4e139e5e5e62a7bc4dc1423cc14f4c33279e121d0876947da6fd157b85",
    "services.json": "1ebaa40c0f6bfccb8016cfd4531b0d9cf2d5701e47645c7ca86f6be795dc8bbc",
    "env_constraints.json": "d532e309b03edd1a3ea133ebfe8cdb70d643e06a64004330feb42261451d02d9",
}


EXPECTED_DEPLOYMENTS = {
    "dev": {
        "checkout": {"replicas": 3, "timeout_ms": 3000, "feature_flags": ["idempotency_v2", "metrics_v1"], "frozen": False},
        "search": {"replicas": 3, "timeout_ms": 4500, "feature_flags": ["fuzzy_match", "metrics_v1"], "frozen": False},
        "inventory": {"replicas": 2, "timeout_ms": 6000, "feature_flags": ["metrics_v1"], "frozen": False},
        "notifier": {"replicas": 1, "timeout_ms": 4000, "feature_flags": ["async_retry", "metrics_v1"], "frozen": False},
    },
    "staging": {
        "checkout": {"replicas": 3, "timeout_ms": 3000, "feature_flags": ["idempotency_v2", "metrics_v1"], "frozen": False},
        "search": {"replicas": 3, "timeout_ms": 4500, "feature_flags": ["fuzzy_match", "metrics_v1"], "frozen": False},
        "inventory": {"replicas": 3, "timeout_ms": 6000, "feature_flags": ["metrics_v1"], "frozen": False},
        "notifier": {"replicas": 2, "timeout_ms": 4000, "feature_flags": ["async_retry", "batch_mode", "metrics_v1"], "frozen": False},
    },
    "prod": {
        "checkout": {"replicas": 4, "timeout_ms": 2500, "feature_flags": ["csrf_strict", "idempotency_v2", "metrics_v1", "strict_audit"], "frozen": True},
        "search": {"replicas": 5, "timeout_ms": 4500, "feature_flags": ["fuzzy_match", "metrics_v1"], "frozen": False},
        "inventory": {"replicas": 2, "timeout_ms": 2000, "feature_flags": ["metrics_v1"], "frozen": False},
        "notifier": {"replicas": 2, "timeout_ms": 4000, "feature_flags": ["async_retry", "metrics_v1"], "frozen": False},
    },
}

EXPECTED_HEADER = ["env", "service", "replicas", "timeout_ms", "feature_flags", "frozen"]
EXPECTED_ROWS = [
    ("dev", "checkout", "3", "3000", "idempotency_v2;metrics_v1", "false"),
    ("dev", "search", "3", "4500", "fuzzy_match;metrics_v1", "false"),
    ("dev", "inventory", "2", "6000", "metrics_v1", "false"),
    ("dev", "notifier", "1", "4000", "async_retry;metrics_v1", "false"),
    ("staging", "checkout", "3", "3000", "idempotency_v2;metrics_v1", "false"),
    ("staging", "search", "3", "4500", "fuzzy_match;metrics_v1", "false"),
    ("staging", "inventory", "3", "6000", "metrics_v1", "false"),
    ("staging", "notifier", "2", "4000", "async_retry;batch_mode;metrics_v1", "false"),
    ("prod", "checkout", "4", "2500", "csrf_strict;idempotency_v2;metrics_v1;strict_audit", "true"),
    ("prod", "search", "5", "4500", "fuzzy_match;metrics_v1", "false"),
    ("prod", "inventory", "2", "2000", "metrics_v1", "false"),
    ("prod", "notifier", "2", "4000", "async_retry;metrics_v1", "false"),
]

EXPECTED_AUDIT = {
    "CR-01": {"prod": {"status": "APPLIED", "reasons": []}},
    "CR-02": {"prod": {"status": "REJECTED", "reasons": ["FREEZE_LOCK"]}},
    "CR-03": {"prod": {"status": "APPLIED", "reasons": []}},
    "CR-04": {"prod": {"status": "REJECTED", "reasons": ["FREEZE_LOCK", "HARD_CAP"]}},
    "CR-05": {
        "dev": {"status": "APPLIED", "reasons": []},
        "staging": {"status": "APPLIED", "reasons": []},
        "prod": {"status": "APPLIED", "reasons": []},
    },
    "CR-06": {
        "dev": {"status": "APPLIED", "reasons": []},
        "staging": {"status": "APPLIED", "reasons": []},
        "prod": {"status": "REJECTED", "reasons": ["HARD_CAP"]},
    },
    "CR-07": {"staging": {"status": "APPLIED", "reasons": []}},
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


def check_json(name, expected):
    p = Path(name)
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
        return False
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        return strict_equal(data, expected)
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
        "effective_deployments.json": check_json("effective_deployments.json", EXPECTED_DEPLOYMENTS),
        "release_manifest.csv": check_manifest(),
        "change_audit.json": check_json("change_audit.json", EXPECTED_AUDIT),
    }
    print(json.dumps(checks, ensure_ascii=False))
    raise SystemExit(0 if all(checks.values()) else 1)


if __name__ == "__main__":
    main()
