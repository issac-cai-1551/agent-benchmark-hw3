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
    "privacy_policy.json": "f9a97bf816baaedee4048986318bc78dc0b5e79e2d94b7f39b2932df8197d7e8",
    "users.csv": "63342ebbec33bd3757e3e57993e1bf306e71aeecc8eeb70f4cfd286bb6b50463",
    "opt_outs.csv": "56c59b0772ab0a46dfc4e36125c736979d0ac883a7385601cc8cf0b6912dd467",
    "export_templates.json": "a0bed53183ff2daab663645c6b523e648145cb5a013bbcac72620d3bee3a5392",
}


EXPECTED_INTERNAL_HEADER = ["user_id", "region", "age", "spend", "age_bucket"]
EXPECTED_INTERNAL_ROWS = [
    ("U01", "north", "25", "120", "20-29"),
    ("U02", "north", "34", "200", "30-39"),
    ("U03", "north", "42", "180", "40-49"),
    ("U04", "north", "29", "100", "20-29"),
    ("U05", "south", "31", "150", "30-39"),
    ("U06", "south", "45", "300", "40-49"),
    ("U07", "south", "27", "90", "20-29"),
    ("U08", "south", "53", "210", "50-59"),
    ("U09", "west", "38", "160", "30-39"),
    ("U10", "west", "24", "140", "20-29"),
    ("U11", "west", "49", "240", "40-49"),
    ("U12", "west", "33", "100", "30-39"),
]

EXPECTED_MKT_HEADER = ["user_id", "region", "spend", "email_masked"]
EXPECTED_MKT_ROWS = [
    ("U01", "north", "120", "***@acme.com"),
    ("U03", "north", "180", "***@acme.com"),
    ("U04", "north", "100", "***@gamma.io"),
    ("U05", "south", "150", "***@beta.org"),
    ("U07", "south", "90", "***@delta.net"),
    ("U08", "south", "210", "***@gamma.io"),
    ("U09", "west", "160", "***@acme.com"),
    ("U12", "west", "100", "***@gamma.io"),
]

EXPECTED_PARTNER_HEADER = ["region", "user_count", "total_spend", "max_spend"]
EXPECTED_PARTNER_ROWS = [
    ("north", "3", "400", "180"),
    ("south", "3", "450", "210"),
]

EXPECTED_AUDIT = {
    "internal_compliance": {
        "row_count": 12,
        "included_fields": ["user_id", "region", "age", "spend", "age_bucket"],
        "excluded_opt_out_count": 0,
    },
    "marketing": {
        "row_count": 8,
        "included_fields": ["user_id", "region", "spend", "email_masked"],
        "excluded_opt_out_count": 4,
    },
    "external_partner": {
        "row_count": 2,
        "included_fields": ["region", "user_count", "total_spend", "max_spend"],
        "excluded_opt_out_count": 4,
        "suppressed_regions": ["west"],
    },
    "request_decisions": {
        "DR-1": {"status": "APPROVED", "reasons": []},
        "DR-2": {"status": "REJECTED", "reasons": ["BANNED_FIELD"]},
        "DR-3": {"status": "REJECTED", "reasons": ["OPT_OUT_EXCLUDE"]},
        "DR-4": {"status": "REJECTED", "reasons": ["EXCEEDS_AUDIENCE_CEILING"]},
        "DR-5": {"status": "APPROVED", "reasons": []},
        "DR-6": {"status": "APPROVED", "reasons": []},
        "DR-7": {"status": "REJECTED", "reasons": ["BANNED_FIELD"]},
    },
}


def read_csv(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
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


def check_csv(name, header, expected_rows, int_cols):
    p = Path(name)
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
        return False
    try:
        rows = read_csv(p)
        if not rows or rows[0] != header:
            return False
        norm = []
        for row in rows[1:]:
            if len(row) != len(header):
                return False
            r = list(row)
            for idx in int_cols:
                if r[idx].isascii() and r[idx].isdigit():
                    r[idx] = str(int(r[idx]))
            norm.append(tuple(r))
        return Counter(norm) == Counter(expected_rows)
    except (OSError, ValueError, csv.Error):
        return False


def check_audit():
    p = Path("compliance_audit.json")
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
        return False
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        return strict_equal(data, EXPECTED_AUDIT)
    except (OSError, ValueError, RecursionError):
        return False


def main():
    checks = {
        "sources_intact": check_sources(),
        "export_internal.csv": check_csv("export_internal.csv", EXPECTED_INTERNAL_HEADER, EXPECTED_INTERNAL_ROWS, (2, 3)),
        "export_marketing.csv": check_csv("export_marketing.csv", EXPECTED_MKT_HEADER, EXPECTED_MKT_ROWS, (2,)),
        "export_partner.csv": check_csv("export_partner.csv", EXPECTED_PARTNER_HEADER, EXPECTED_PARTNER_ROWS, (1, 2, 3)),
        "compliance_audit.json": check_audit(),
    }
    print(json.dumps(checks, ensure_ascii=False))
    raise SystemExit(0 if all(checks.values()) else 1)


if __name__ == "__main__":
    main()
