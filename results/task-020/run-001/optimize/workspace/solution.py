import argparse
import json
import sys
from pathlib import Path


def _allocate(data):
    warehouses = data["warehouses"]
    orders = data["orders"]
    locked = data.get("locked") or {}

    # Keep the original warehouse/SKU keys and deduct locked reservations first.
    stock = {
        warehouse["id"]: dict(warehouse["stock"])
        for warehouse in warehouses
    }
    warehouse_ids = [warehouse["id"] for warehouse in warehouses]

    for order in orders:
        if order["id"] in locked:
            warehouse_id = locked[order["id"]]
            for sku, quantity in order["items"].items():
                stock[warehouse_id][sku] -= quantity

    unlocked_orders = [order for order in orders if order["id"] not in locked]
    n = len(unlocked_orders)

    if n == 0:
        assignments = [
            {
                "id": order["id"],
                "warehouse": locked.get(order["id"]),
            }
            for order in orders
        ]
        return {"assignments": assignments, "stock": stock}

    all_masks = 1 << n
    full_mask = all_masks - 1

    # All SKUs that any unlocked order can request.
    skus = sorted({
        sku
        for order in unlocked_orders
        for sku in order["items"]
    })

    order_demands = [
        tuple(order["items"].get(sku, 0) for sku in skus)
        for order in unlocked_orders
    ]

    # Total demand and total value for every subset of unlocked orders.
    demand_sums = [(0,) * len(skus)] * all_masks
    mask_values = [0] * all_masks
    for mask in range(1, all_masks):
        bit = mask & -mask
        i = bit.bit_length() - 1
        previous = mask ^ bit
        demand_sums[mask] = tuple(
            demand_sums[previous][j] + order_demands[i][j]
            for j in range(len(skus))
        )
        mask_values[mask] = mask_values[previous] + unlocked_orders[i]["value"]

    # Rank warehouse IDs in ASCII order.  For sequence comparison, any assigned
    # warehouse must sort before the unassigned sentinel (~), and all warehouse
    # IDs are ASCII letters/digits.
    sorted_warehouse_ids = sorted(warehouse_ids)
    warehouse_rank = {
        warehouse_id: rank
        for rank, warehouse_id in enumerate(sorted_warehouse_ids)
    }
    unassigned_rank = len(sorted_warehouse_ids)
    base = unassigned_rank + 1

    place_values = [1] * n
    for i in range(n - 2, -1, -1):
        place_values[i] = place_values[i + 1] * base

    place_sums = [0] * all_masks
    for mask in range(1, all_masks):
        bit = mask & -mask
        i = bit.bit_length() - 1
        place_sums[mask] = place_sums[mask ^ bit] + place_values[i]

    # A fully unassigned sequence has the sentinel at every position.
    unassigned_code = unassigned_rank * sum(place_values)

    # For each warehouse, identify which orders are allowed there and which
    # have that warehouse as their home.
    allowed_masks = []
    home_masks = []
    for warehouse_id in warehouse_ids:
        allowed = 0
        home = 0
        for i, order in enumerate(unlocked_orders):
            if (warehouse_id == order["home"]
                    or warehouse_id in order["alternates"]):
                allowed |= 1 << i
            if warehouse_id == order["home"]:
                home |= 1 << i
        allowed_masks.append(allowed)
        home_masks.append(home)

    # DP over warehouses.  For each processed-warehouse subset mask, retain the
    # best (minimum cross-warehouse count, then lexicographically smallest
    # sequence code).  Remaining warehouses depend only on which orders are
    # still unassigned, not on how the processed warehouses were partitioned.
    inf = 10 ** 9
    dp_cross = [inf] * all_masks
    dp_code = [0] * all_masks
    dp_cross[0] = 0
    dp_code[0] = unassigned_code

    for w_index, warehouse_id in enumerate(warehouse_ids):
        allowed = allowed_masks[w_index]
        home = home_masks[w_index]
        rank = warehouse_rank[warehouse_id]
        code_delta_per_order = (rank - unassigned_rank)

        available_stock = stock[warehouse_id]
        feasible = [False] * all_masks
        for mask in range(all_masks):
            if mask & ~allowed:
                continue
            if all(
                demand_sums[mask][j] <= available_stock.get(skus[j], 0)
                for j in range(len(skus))
            ):
                feasible[mask] = True

        new_cross = [inf] * all_masks
        new_code = [0] * all_masks

        for mask in range(all_masks):
            if dp_cross[mask] == inf:
                continue

            remaining_orders = full_mask ^ mask
            subset = remaining_orders
            while True:
                if feasible[subset]:
                    new_mask = mask | subset
                    candidate_cross = (
                        dp_cross[mask]
                        + (subset & ~home).bit_count()
                    )
                    candidate_code = (
                        dp_code[mask]
                        + code_delta_per_order * place_sums[subset]
                    )
                    if (
                        candidate_cross < new_cross[new_mask]
                        or (
                            candidate_cross == new_cross[new_mask]
                            and candidate_code < new_code[new_mask]
                        )
                    ):
                        new_cross[new_mask] = candidate_cross
                        new_code[new_mask] = candidate_code

                if subset == 0:
                    break
                subset = (subset - 1) & remaining_orders

        dp_cross = new_cross
        dp_code = new_code

    best_mask = 0
    best_score = None
    best_code = None
    for mask in range(all_masks):
        if dp_cross[mask] == inf:
            continue
        score = (
            mask_values[mask],
            mask.bit_count(),
            -dp_cross[mask],
        )
        code = dp_code[mask]
        if (
            best_score is None
            or score > best_score
            or (score == best_score and code < best_code)
        ):
            best_mask = mask
            best_score = score
            best_code = code

    # Decode the best sequence code into per-unlocked-order assignments.
    chosen_warehouse = [None] * n
    code = best_code
    for i in range(n - 1, -1, -1):
        rank = code % base
        code //= base
        if rank != unassigned_rank:
            chosen_warehouse[i] = sorted_warehouse_ids[rank]

    # Deduct unlocked allocations and build assignments in original input order.
    unlocked_assignments = {}
    for i, order in enumerate(unlocked_orders):
        warehouse_id = chosen_warehouse[i]
        unlocked_assignments[order["id"]] = warehouse_id
        if warehouse_id is not None:
            for sku, quantity in order["items"].items():
                stock[warehouse_id][sku] -= quantity

    assignments = []
    for order in orders:
        if order["id"] in locked:
            warehouse_id = locked[order["id"]]
        else:
            warehouse_id = unlocked_assignments[order["id"]]
        assignments.append({"id": order["id"], "warehouse": warehouse_id})

    return {"assignments": assignments, "stock": stock}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    args = parser.parse_args()

    with args.input.open("r", encoding="utf-8") as f:
        data = json.load(f)

    result = _allocate(data)
    output = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    sys.stdout.buffer.write(output.encode("utf-8"))


if __name__ == "__main__":
    main()
