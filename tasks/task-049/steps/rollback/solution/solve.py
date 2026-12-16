import csv
import json
from functools import lru_cache
from pathlib import Path


def table(name, key):
    with Path(name).open(encoding="utf-8", newline="") as stream:
        return {row[key]: row for row in csv.DictReader(stream)}


vendors = table("vendors.csv", "vendor_id")
stalls = table("stalls.csv", "stall_id")
prices = table("costs.csv", "vendor_id")
original = {v: row["original_stall"] for v, row in vendors.items()}
vendors["X"] = {"power": "1", "water": "0", "roof": "1"}
prices["X"] = dict(zip(sorted(stalls), "7 1 4 3 6 5 - 3 5 -".split()))
closed = []
locked = {"D": "S09", "X": "S03"}
names = sorted(vendors)
available = {}
for v in names:
    available[v] = [
        s for s in stalls if s not in closed and locked.get(v, s) == s and prices[v][s] != "-"
        and all(int(stalls[s][key]) >= int(vendors[v][key]) for key in ("power", "water", "roof"))
    ]


@lru_cache(None)
def best(i, taken):
    if i == len(names):
        return 0, 0, ()
    v = names[i]
    options = []
    for s in available[v]:
        if s in taken:
            continue
        tail = best(i + 1, taken | {s})
        if tail is not None:
            misses, cost, order = tail
            options.append((misses + (v in original and original[v] != s),
                            cost + int(prices[v][s]), (s,) + order))
    return min(options, default=None)


misses, cost, order = best(0, frozenset())
assignment = dict(zip(names, order))
moved = sorted(v for v in original if assignment[v] != original[v])
summary = dict(restored_count=len(original) - misses, moved_vendors=moved, locked=locked, total_cost=cost)
with Path("allocation.csv").open("w", encoding="utf-8", newline="") as file:
    writer = csv.writer(file, lineterminator="\n")
    writer.writerow(["vendor_id", "stall_id"])
    writer.writerows(assignment.items())
Path("summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
