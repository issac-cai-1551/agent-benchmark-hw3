import csv
import itertools
import json
from pathlib import Path

EXTRA_PROMOS = [
    {"promo_id": "P05", "scope_type": "all", "scope_value": "*", "discount_pct": "30", "stackable": "false"},
    {"promo_id": "P06", "scope_type": "category", "scope_value": "audio", "discount_pct": "15", "stackable": "true"},
    {"promo_id": "P07", "scope_type": "sku", "scope_value": "SKU-005", "discount_pct": "25", "stackable": "false"},
]


def matches(promo, prod):
    st, sv = promo["scope_type"], promo["scope_value"]
    if st == "all":
        return True
    if st == "category":
        return prod["category"] == sv
    if st == "brand":
        return prod["brand"] == sv
    if st == "sku":
        return prod["sku"] == sv
    return False


def solve_catalog(extra_promos):
    with open("products.csv", encoding="utf-8-sig", newline="") as f:
        products = list(csv.DictReader(f))
    with open("promos.csv", encoding="utf-8-sig", newline="") as f:
        promos = list(csv.DictReader(f)) + extra_promos

    price_rows = []
    audit = {}

    for prod in products:
        sku = prod["sku"]
        list_price = int(prod["list_price"])
        map_price = int(prod["map_price"])
        applicable = [p for p in promos if matches(p, prod)]

        blocked = sorted(
            p["promo_id"]
            for p in applicable
            if list_price * (100 - int(p["discount_pct"])) // 100 < map_price
        )

        candidates = []
        for p in applicable:
            fp = list_price * (100 - int(p["discount_pct"])) // 100
            if fp >= map_price:
                candidates.append((fp, [p["promo_id"]]))

        stackable = [p for p in applicable if p["stackable"].lower() == "true"]
        for r in range(2, len(stackable) + 1):
            for combo in itertools.combinations(stackable, r):
                total_pct = sum(int(p["discount_pct"]) for p in combo)
                fp = list_price * (100 - total_pct) // 100
                if fp >= map_price:
                    candidates.append((fp, sorted(p["promo_id"] for p in combo)))

        if candidates:
            best_price, best_ids = min(candidates, key=lambda item: (item[0], item[1]))
        else:
            best_price, best_ids = list_price, []

        price_rows.append([sku, str(best_price), "+".join(best_ids) if best_ids else "NONE"])
        audit[sku] = {
            "final_price": best_price,
            "applied_promos": best_ids,
            "blocked_promos": blocked,
        }

    with open("final_prices.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sku", "final_price", "applied_promos"])
        w.writerows(price_rows)

    Path("promo_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    solve_catalog(EXTRA_PROMOS)
