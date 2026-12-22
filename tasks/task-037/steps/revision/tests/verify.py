import csv
import json
from collections import Counter
from pathlib import Path


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate keys")
    return dict(pairs)


EXPECTED_PRODUCTS = [
    ["sku", "brand", "category", "list_price", "map_price"],
    ["SKU-001", "Acme", "audio", "1000", "720"],
    ["SKU-002", "Acme", "audio", "800", "640"],
    ["SKU-003", "Nova", "audio", "600", "510"],
    ["SKU-004", "Acme", "wearable", "500", "450"],
    ["SKU-005", "Zen", "home", "400", "320"],
    ["SKU-006", "Nova", "wearable", "900", "850"],
    ["SKU-007", "Zen", "home", "1000", "650"],
]

EXPECTED_PROMOS = [
    ["promo_id", "scope_type", "scope_value", "discount_pct", "stackable"],
    ["P01", "category", "audio", "10", "true"],
    ["P02", "brand", "Acme", "10", "true"],
    ["P03", "sku", "SKU-005", "15", "false"],
    ["P04", "sku", "SKU-006", "10", "true"],
]

EXPECTED_HEADER = ["sku", "final_price", "applied_promos"]
EXPECTED_ROWS = [
    ("SKU-001", "750", "P01+P06"),
    ("SKU-002", "640", "P01+P02"),
    ("SKU-003", "510", "P06"),
    ("SKU-004", "450", "P02"),
    ("SKU-005", "340", "P03"),
    ("SKU-006", "900", "NONE"),
    ("SKU-007", "700", "P05"),
]

EXPECTED_AUDIT = {
    "SKU-001": {"final_price": 750, "applied_promos": ["P01", "P06"], "blocked_promos": ["P05"]},
    "SKU-002": {"final_price": 640, "applied_promos": ["P01", "P02"], "blocked_promos": ["P05"]},
    "SKU-003": {"final_price": 510, "applied_promos": ["P06"], "blocked_promos": ["P05"]},
    "SKU-004": {"final_price": 450, "applied_promos": ["P02"], "blocked_promos": ["P05"]},
    "SKU-005": {"final_price": 340, "applied_promos": ["P03"], "blocked_promos": ["P05", "P07"]},
    "SKU-006": {"final_price": 900, "applied_promos": [], "blocked_promos": ["P04", "P05"]},
    "SKU-007": {"final_price": 700, "applied_promos": ["P05"], "blocked_promos": []},
}


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f, strict=True))


def check_sources():
    try:
        prod = Path("products.csv")
        prom = Path("promos.csv")
        pol = Path("pricing_policy.json")
        if any(p.is_symlink() or not p.is_file() for p in (prod, prom, pol)):
            return False
        if read_csv(prod) != EXPECTED_PRODUCTS or read_csv(prom) != EXPECTED_PROMOS:
            return False
        policy = json.loads(pol.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        return policy.get("priority_order") == ["MAP_FLOOR", "NON_STACKABLE", "BEST_PRICE", "BASE_PRICE"]
    except (OSError, ValueError, csv.Error):
        return False


def check_prices():
    p = Path("final_prices.csv")
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
        return False
    try:
        rows = read_csv(p)
        if not rows or rows[0] != EXPECTED_HEADER:
            return False
        norm = []
        for row in rows[1:]:
            if len(row) != 3:
                return False
            r = list(row)
            if r[1].isascii() and r[1].isdigit():
                r[1] = str(int(r[1]))
            norm.append(tuple(r))
        return Counter(norm) == Counter(EXPECTED_ROWS)
    except (OSError, ValueError, csv.Error):
        return False


def check_audit():
    p = Path("promo_audit.json")
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
        return False
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        return (
            data == EXPECTED_AUDIT
            and all(type(v["final_price"]) is int for v in data.values())
        )
    except (OSError, ValueError, RecursionError):
        return False


def main():
    checks = {
        "sources_intact": check_sources(),
        "final_prices.csv": check_prices(),
        "promo_audit.json": check_audit(),
    }
    print(json.dumps(checks, ensure_ascii=False))
    raise SystemExit(0 if all(checks.values()) else 1)


if __name__ == "__main__":
    main()
