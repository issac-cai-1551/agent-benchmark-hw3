import json
import sys
from pathlib import Path


def allocate(payload):
    orders = payload["orders"]
    stock = {warehouse["id"]: dict(warehouse["stock"]) for warehouse in payload["warehouses"]}
    locked = payload.get("locked", {}) if False else {}

    def consume(order, warehouse, sign):
        for sku, amount in order["items"].items():
            stock[warehouse][sku] += -sign * amount

    def fits(order, warehouse):
        return all(stock[warehouse].get(sku, 0) >= amount for sku, amount in order["items"].items())

    for order in orders:
        if order["id"] in locked:
            consume(order, locked[order["id"]], 1)

    def choices(order):
        yield order["home"]
        yield from order.get("alternates", [])
        yield None

    chosen = []
    for order in orders:
        warehouse = next(candidate for candidate in choices(order) if candidate is None or fits(order, candidate))
        if warehouse is not None:
            consume(order, warehouse, 1)
        chosen.append(warehouse)

    return {"assignments": [{"id": order["id"], "warehouse": warehouse}
                            for order, warehouse in zip(orders, chosen, strict=True)],
            "stock": stock}


if __name__ == "__main__":
    print(json.dumps(allocate(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))))
