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
    "services.csv": "43fd70fdab85c6c4bc443215ed5140e14e230f0ae72893d53b5631836c46e57e",
    "baseline_rules.csv": "a9f5851ee8dc349f8a396c23709e5f5eeadb4021a24f40d990a53644882870ef",
    "security_policy.json": "6f95eda6f24d98bace32be6376dbf718bf9edd3a91b6828a9f150fc7f97d2c34",
}


EXPECTED_SERVICES = [
    ["svc_id", "tier", "frozen", "owner"],
    ["web-gateway", "public", "false", "platform"],
    ["api-billing", "public", "true", "finance"],
    ["auth-core", "internal", "false", "security"],
    ["analytics-db", "internal", "false", "data"],
    ["partner-webhook", "public", "false", "integrations"],
    ["metrics-ui", "public", "false", "sre"],
]

EXPECTED_BASELINE = [
    ["rule_id", "svc_id", "port", "source_cidr", "action"],
    ["B01", "web-gateway", "443", "0.0.0.0/0", "ALLOW"],
    ["B02", "api-billing", "443", "0.0.0.0/0", "ALLOW"],
    ["B03", "auth-core", "8443", "10.0.0.0/8", "ALLOW"],
    ["B04", "analytics-db", "5432", "10.20.0.0/16", "ALLOW"],
    ["B05", "partner-webhook", "443", "10.0.0.0/8", "ALLOW"],
    ["B06", "metrics-ui", "3000", "10.0.0.0/8", "ALLOW"],
    ["B07", "web-gateway", "22", "10.0.0.0/8", "ALLOW"],
    ["B08", "web-gateway", "6379", "0.0.0.0/0", "ALLOW"],
]

EXPECTED_FIREWALL_HEADER = ["svc_id", "port", "source_cidr", "action", "source_rule_id"]
EXPECTED_FIREWALL_ROWS = [
    ("web-gateway", "443", "0.0.0.0/0", "ALLOW", "B01"),
    ("api-billing", "443", "0.0.0.0/0", "ALLOW", "B02"),
    ("auth-core", "8443", "10.0.0.0/8", "ALLOW", "B03"),
    ("analytics-db", "5432", "10.20.0.0/16", "ALLOW", "B04"),
    ("partner-webhook", "443", "0.0.0.0/0", "ALLOW", "T01"),
    ("metrics-ui", "3000", "10.0.0.0/8", "ALLOW", "B06"),
    ("web-gateway", "22", "10.0.0.0/8", "ALLOW", "B07"),
    ("metrics-ui", "8443", "0.0.0.0/0", "ALLOW", "T02"),
]

EXPECTED_DECISIONS = {
    "B01": {"status": "APPLIED", "violated_policies": []},
    "B02": {"status": "APPLIED", "violated_policies": []},
    "B03": {"status": "APPLIED", "violated_policies": []},
    "B04": {"status": "APPLIED", "violated_policies": []},
    "B05": {"status": "APPLIED", "violated_policies": []},
    "B06": {"status": "APPLIED", "violated_policies": []},
    "B07": {"status": "APPLIED", "violated_policies": []},
    "B08": {"status": "REJECTED", "violated_policies": ["P0_NO_PUBLIC_DB_OR_SSH"]},
    "T01": {"status": "APPLIED", "violated_policies": []},
    "T02": {"status": "APPLIED", "violated_policies": []},
    "T03": {"status": "REJECTED", "violated_policies": ["P0_NO_PUBLIC_DB_OR_SSH"]},
    "T04": {"status": "REJECTED", "violated_policies": ["P0_INTERNAL_TIER_NO_PUBLIC"]},
    "T05": {"status": "REJECTED", "violated_policies": ["P0_FROZEN_SERVICE"]},
    "T06": {
        "status": "REJECTED",
        "violated_policies": ["P0_INTERNAL_TIER_NO_PUBLIC", "P0_NO_PUBLIC_DB_OR_SSH"],
    },
}


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f, strict=True))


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


def check_firewall():
    p = Path("firewall_rules.csv")
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
        return False
    try:
        rows = read_csv(p)
        if not rows or rows[0] != EXPECTED_FIREWALL_HEADER:
            return False
        norm = []
        for row in rows[1:]:
            if len(row) != 5:
                return False
            r = list(row)
            if r[1].isascii() and r[1].isdigit():
                r[1] = str(int(r[1]))
            norm.append(tuple(r))
        return Counter(norm) == Counter(EXPECTED_FIREWALL_ROWS)
    except (OSError, ValueError, csv.Error):
        return False


def check_decisions():
    p = Path("decisions.json")
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
        return False
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        return strict_equal(data, EXPECTED_DECISIONS)
    except (OSError, ValueError, RecursionError):
        return False


def main():
    checks = {
        "sources_intact": check_sources(),
        "firewall_rules.csv": check_firewall(),
        "decisions.json": check_decisions(),
    }
    print(json.dumps(checks, ensure_ascii=False))
    raise SystemExit(0 if all(checks.values()) else 1)


if __name__ == "__main__":
    main()
