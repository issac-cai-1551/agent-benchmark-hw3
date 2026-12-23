import csv
import json
from pathlib import Path

TIER_RANK = {"STRATEGIC": 0, "EMERGENCY": 1, "STANDARD": 2}


def allocate(routes_list, orders_list, locked_assignments=None):
    locked_assignments = locked_assignments or {}
    routes = {
        r["route_id"]: {
            "route_id": r["route_id"],
            "zone": r["zone"],
            "cold": r["cold_capable"].lower() == "true",
            "cap": int(r["capacity_units"]),
            "cost": int(r["cost_per_unit"]),
            "status": r["status"],
            "used": 0,
            "orders": [],
        }
        for r in routes_list
    }
    plan = {}
    exceptions = []

    for oid, rid in sorted(locked_assignments.items()):
        order = next(o for o in orders_list if o["order_id"] == oid)
        rt = routes[rid]
        if rt["status"] == "OPEN" and (order["temp_class"] != "COLD" or rt["cold"]) and rt["used"] + int(order["units"]) <= rt["cap"]:
            u = int(order["units"])
            rt["used"] += u
            rt["orders"].append(oid)
            plan[oid] = ["ALLOCATED", rid, str(u), str(u * rt["cost"])]

    remaining = [o for o in orders_list if o["order_id"] not in plan]
    remaining.sort(key=lambda o: (TIER_RANK[o["priority_tier"]], o["order_id"]))

    for o in remaining:
        oid = o["order_id"]
        u = int(o["units"])
        zone = o["zone"]
        need_cold = o["temp_class"] == "COLD"
        open_zone = [rt for rt in routes.values() if rt["zone"] == zone and rt["status"] == "OPEN"]
        compat = [rt for rt in open_zone if (not need_cold or rt["cold"])]
        eligible = [rt for rt in compat if rt["cap"] - rt["used"] >= u]
        if eligible:
            best = min(eligible, key=lambda rt: (rt["cost"], rt["route_id"]))
            best["used"] += u
            best["orders"].append(oid)
            plan[oid] = ["ALLOCATED", best["route_id"], str(u), str(u * best["cost"])]
        else:
            plan[oid] = ["UNFULFILLED", "NONE", str(u), "0"]
            if not open_zone:
                reason = "ROUTE_CLOSED"
            elif need_cold and not compat:
                reason = "NO_COLD_ROUTE"
            else:
                reason = "INSUFFICIENT_CAPACITY"
            exceptions.append([oid, reason])

    with open("dispatch_plan.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["order_id", "status", "route_id", "units", "cost"])
        for o in orders_list:
            w.writerow([o["order_id"]] + plan[o["order_id"]])

    util = {
        rid: {
            "used_units": rt["used"],
            "remaining_units": rt["cap"] - rt["used"],
            "orders": sorted(rt["orders"]),
        }
        for rid, rt in routes.items()
    }
    Path("route_utilization.json").write_text(
        json.dumps(util, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    with open("exceptions.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["order_id", "reason"])
        w.writerows(exceptions)


def main():
    with open("routes.csv", encoding="utf-8-sig", newline="") as f:
        routes_list = list(csv.DictReader(f))
    with open("orders.csv", encoding="utf-8-sig", newline="") as f:
        orders_list = list(csv.DictReader(f))
    allocate(routes_list, orders_list)


if __name__ == "__main__":
    main()
