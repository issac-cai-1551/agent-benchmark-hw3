import argparse
import json
import sys
from pathlib import Path


def allocate(data):
    stock = {
        warehouse["id"]: dict(warehouse["stock"])
        for warehouse in data["warehouses"]
    }

    assignments = []
    for order in data["orders"]:
        candidates = [order["home"], *order["alternates"]]
        chosen = None

        for warehouse_id in candidates:
            warehouse_stock = stock[warehouse_id]
            if all(
                warehouse_stock.get(sku, 0) >= quantity
                for sku, quantity in order["items"].items()
            ):
                chosen = warehouse_id
                break

        if chosen is None:
            assignments.append({"id": order["id"], "warehouse": None})
        else:
            for sku, quantity in order["items"].items():
                stock[chosen][sku] -= quantity
            assignments.append({"id": order["id"], "warehouse": chosen})

    return {"assignments": assignments, "stock": stock}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    args = parser.parse_args()

    with args.input.open("r", encoding="utf-8") as f:
        data = json.load(f)

    result = allocate(data)
    output = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    sys.stdout.buffer.write(output.encode("utf-8"))


if __name__ == "__main__":
    main()
