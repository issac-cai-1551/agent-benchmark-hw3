"""Independently enumerate legal allocations from a reviewed stage-specific edge list."""
import csv
import hashlib
import io
import json
from pathlib import Path


def unique(pairs):
    if len(pairs) != len(dict(pairs)):
        raise ValueError("duplicate JSON key")
    return dict(pairs)


def read(name):
    p = Path(name)
    if p.is_symlink() or not p.is_file() or p.stat().st_size > 1_000_000:
        raise ValueError("missing, oversized or nonregular: " + name)
    return p.read_bytes()


def score(plan, spec):
    original = spec["original"]
    restored = sum(plan[v] == s for v, s in original.items())
    cost = sum(spec["routes"][v][s] for v, s in plan.items())
    return -restored, cost, tuple(plan[v] for v in sorted(plan))


def enumerate_scores(spec):
    choices = {v: [s for s in edges if s not in spec["closed"] and spec["locked"].get(v, s) == s]
               for v, edges in spec["routes"].items()}
    vendors = sorted(choices, key=lambda v: len(choices[v]))
    plan = {}

    def visit():
        if len(plan) == len(vendors):
            yield score(plan, spec)
            return
        v = vendors[len(plan)]
        for stall in choices[v]:
            if stall not in plan.values():
                plan[v] = stall
                yield from visit()
                del plan[v]

    yield from visit()


def load_plan(spec):
    csv_text = read("allocation.csv").decode("utf-8-sig")
    rows = csv.reader(io.StringIO(csv_text, newline=""), strict=True)
    if next(rows, None) != ["vendor_id", "stall_id"]:
        raise ValueError("allocation header")
    plan = {}
    for row in rows:
        if len(row) != 2:
            raise ValueError("allocation columns")
        v, s = row
        if v in plan:
            raise ValueError("duplicate vendor")
        if s in plan.values():
            raise ValueError("duplicate stall")
        if s in spec["closed"]:
            raise ValueError("closed stall")
        if s not in spec["routes"].get(v, {}):
            raise ValueError("unknown ID, incompatible facilities or unavailable route")
        if spec["locked"].get(v, s) != s:
            raise ValueError("broken confirmation")
        plan[v] = s
    if plan.keys() != spec["routes"].keys():
        raise ValueError("vendor coverage")
    return plan


def verify(spec, optimum):
    for file, digest in spec["inputs"].items():
        if hashlib.sha256(read(file)).hexdigest() != digest:
            raise ValueError("modified input: " + file)
    plan = load_plan(spec)
    actual = score(plan, spec)
    summary = json.loads(read("summary.json").decode("utf-8-sig"), object_pairs_hook=unique)
    expected = dict(restored_count=-actual[0], total_cost=actual[1], locked=spec["locked"],
                    moved_vendors=sorted(v for v, s in spec["original"].items() if plan[v] != s))
    if not isinstance(summary, dict) or summary.keys() != expected.keys():
        raise ValueError("summary schema")
    errors = []
    for key, value in expected.items():
        if type(summary[key]) is not type(value) or summary[key] != value:
            errors.append("summary mismatch: " + key)
    for index, label in enumerate(["restored count", "total cost", "lexicographic order"]):
        if actual[index] != optimum[index]:
            errors.append("suboptimal: " + label)
            break
    return errors


if __name__ == "__main__":
    try:
        spec = json.loads(Path(__file__).with_name("rules.json").read_text("utf-8"))
        scores = list(enumerate_scores(spec))
        optimum = min(scores)
        try:
            errors = verify(spec, optimum)
        except (ValueError, RecursionError, csv.Error) as exc:
            errors = [str(exc)]
        print(json.dumps(dict(feasible=len(scores), max_restored=-optimum[0], min_cost=optimum[1],
                              tied=sum(s[:2] == optimum[:2] for s in scores), errors=errors)))
        raise SystemExit(int(bool(errors)))
    except Exception as exc:
        print(json.dumps({"verifier_error": type(exc).__name__}))
        raise SystemExit(2)
