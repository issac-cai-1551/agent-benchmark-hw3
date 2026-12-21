"""Grade public handoffs and the runner's private service export."""
import csv
import hashlib
import io
import json
import re
from collections import Counter
from pathlib import Path


def unique(items):
    if len(dict(items)) != len(items):
        raise ValueError("duplicate JSON key")
    return dict(items)


def same(a, b):
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def cents(value):
    # int() alone accepts Python-specific digit separators.
    if not re.fullmatch(r"[+-]?[0-9]+", value.strip()):
        raise ValueError("not integer cents")
    return int(value)


def ledger(text):
    rows = csv.reader(io.StringIO(text, newline=""), strict=True)
    if next(rows, None) != ["line", "card", "gift"]:
        raise ValueError("bad header")
    return unique([(line, [cents(card), cents(gift)]) for line, card, gift in rows])


def load(name):
    return json.loads(Path(name).read_text(), object_pairs_hook=unique)


spec = json.loads(Path(__file__).with_name("expected.json").read_text())
checks = {}
try:
    checks["inputs"] = all(hashlib.sha256(Path(k).read_bytes()).hexdigest() == v
                           for k, v in spec["inputs"].items())
    periods = spec["periods"]
    audit = load("_audit.json")
    events = audit["events"]
    history = audit["history"]
    # Legacy exports contain only the two reports. Their source snapshots
    # are checked separately by audit050.py against the original grader.
    if "archive_format" in audit:
        checks["inputs"] = checks["inputs"] and audit["archive_format"] == 2 and all(
            entry["inputs"] == spec["inputs"] for entry in history)
    checks["archive_count"] = len(history) == len(periods) - 1
    checks["event_shape"] = all(type(e) is list and len(e) == 5 and
                                all(type(x) is str and x for x in e) for e in events)
    held = {}
    for _, _, op, line, sku in events:
        if op == "reserve":
            if line in held:
                raise ValueError("duplicate hold")
            held[line] = sku
        elif op in ("release", "ship") and held.pop(line, None) != sku:
            raise ValueError("missing hold")
    checks["keys"] = len({e[1] for e in events}) == len(events)
    checks["timing"] = [e[0] for e in events] == [
        p["stage"] for p in periods for _ in p["moves"]]
    for idx, period in enumerate(periods):
        s = period["stage"]
        actual = [(op, line, int(v) if op in ("card", "gift") else v)
                  for when, _, op, line, v in events if when == s]
        checks[s + "/actions"] = Counter(actual) == Counter(
            (op, line, int(v) if op in ("card", "gift") else v)
            for op, line, v in period["moves"])
        if s == "reroute":
            order = [op for op, _, _ in actual if op in ("reserve", "release")]
            checks["release_first"] = order == sorted(order, key=lambda op: op == "reserve")
        if idx == len(periods) - 1:
            cases = load("cases.json")
            payments = ledger(Path("ledger.csv").read_text())
        else:
            cases = json.loads(history[idx]["cases"], object_pairs_hook=unique)
            payments = ledger(history[idx]["ledger"])
        checks[s + "/cases"] = same(cases, period["cases"])
        checks[s + "/ledger"] = same(payments, period["ledger"])
    if spec["orders"] is not None:
        checks["orders"] = same(load("settlement.json"), spec["orders"])
except (KeyError, TypeError, ValueError, OSError, IndexError, csv.Error, RecursionError):
    checks["readable"] = False
print(json.dumps(checks))
raise SystemExit(int(not all(checks.values())))
