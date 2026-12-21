import json
import sys
from pathlib import Path


def allocate(payload):
    orders = payload["orders"]
    stock = {warehouse["id"]: dict(warehouse["stock"]) for warehouse in payload["warehouses"]}
    locked = payload.get("locked", {})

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
    best = None
    remaining_value = [0] * (len(orders) + 1)
    for index in range(len(orders) - 1, -1, -1):
        remaining_value[index] = remaining_value[index + 1] + orders[index]["value"]
    chosen = []

    def search(index, value, count, moved, assignment):
        nonlocal best, chosen
        optimistic = (-value - remaining_value[index], -count - (len(orders) - index), moved)
        if best is not None and optimistic > best[:3]:
            return
        if index == len(orders):
            key = (-value, -count, moved, tuple(warehouse or "~" for warehouse in assignment))
            if best is None or key < best:
                best, chosen = key, assignment.copy()
            return
        order = orders[index]
        fixed = order["id"] in locked
        for warehouse in [locked[order["id"]]] if fixed else choices(order):
            if not fixed and warehouse is not None:
                if not fits(order, warehouse):
                    continue
                consume(order, warehouse, 1)
            assignment.append(warehouse)
            search(index + 1, value + (order["value"] if warehouse else 0),
                   count + bool(warehouse), moved + bool(warehouse and warehouse != order["home"]),
                   assignment)
            assignment.pop()
            if not fixed and warehouse is not None:
                consume(order, warehouse, -1)

    search(0, 0, 0, 0, [])
    for order, warehouse in zip(orders, chosen, strict=True):
        if warehouse is not None and order["id"] not in locked:
            consume(order, warehouse, 1)

    return {"assignments": [{"id": order["id"], "warehouse": warehouse}
                            for order, warehouse in zip(orders, chosen, strict=True)],
            "stock": stock}


if __name__ == "__main__":
    print(json.dumps(allocate(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))))
