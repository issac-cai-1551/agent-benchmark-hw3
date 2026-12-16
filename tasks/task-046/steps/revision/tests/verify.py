"""Score only the two submissions and the integrity of the two source CSVs."""
import csv
import hashlib
import io
import json
import re
from pathlib import Path

TESTS = Path(__file__).resolve().parent
HEADER = ["txn_id", "account_id", "kind", "delta", "ref_id"]


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate balance key")
    return dict(pairs)


def load(name):
    path = Path(name)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1_000_000:
        raise ValueError("missing, oversized or invalid file: " + name)
    return path.read_bytes()


def parse(content):
    reader = csv.reader(io.StringIO(content, newline=""), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("ledger header")
    rows = {}
    for row in reader:
        if len(row) != 5 or not re.fullmatch(r"[+-]?[0-9]+", row[3]):
            raise ValueError(f"bad ledger row {reader.line_num}")
        txn, account, kind, amount, ref = row
        if txn in rows:
            raise ValueError("duplicate transaction ID")
        rows[txn] = (account, kind, int(amount), ref)
    return rows


def verify(gold, expected):
    errors = []
    for name, digest in gold["inputs"].items():
        if hashlib.sha256(load(name)).hexdigest() != digest:
            errors.append(name + ": input changed")
    actual = parse(load("ledger.csv").decode("utf-8-sig"))
    balance = json.loads(load("balances.json").decode("utf-8-sig"), object_pairs_hook=unique)
    if type(balance) is not dict or balance.keys() != gold["opening"].keys():
        raise ValueError("balance accounts")
    if any(type(n) is not int for n in balance.values()):
        raise ValueError("balance must be an integer")

    if actual.keys() != expected.keys():
        errors.append({"missing": sorted(expected.keys() - actual.keys()),
                       "unexpected_count": len(actual.keys() - expected.keys())})
    elif list(actual) != list(expected):
        errors.append("posting order")
    derived = gold["opening"].copy()
    reversed_ids = set()
    for txn, (account, kind, amount, ref) in actual.items():
        if txn in expected:
            for field, value, wanted in zip(HEADER[1:], actual[txn], expected[txn]):
                if value != wanted:
                    errors.append(txn + ": " + field)
        if account not in derived:
            raise ValueError("unknown account")
        derived[account] += amount
        if kind == "reversal":
            if ref in reversed_ids or actual.get(ref) != (account, "gift", -amount, ""):
                errors.append("invalid reversal link")
            reversed_ids.add(ref)
    if reversed_ids != {row[3] for row in expected.values() if row[1] == "reversal"}:
        errors.append("reversal coverage")
    for account, target in gold["balances"].items():
        if balance[account] != target:
            errors.append(account + ": final balance")
        if derived[account] != balance[account]:
            errors.append(account + ": inconsistent with ledger")
    return errors


if __name__ == "__main__":
    try:
        fixture = json.loads((TESTS / "expected.json").read_text("utf-8"))
        reference = parse((TESTS / "expected.csv").read_text("utf-8"))
        try:
            errors = verify(fixture, reference)
        except (ValueError, RecursionError, csv.Error) as exc:
            errors = [str(exc)]
        print(json.dumps({"pass": not errors, "errors": errors[:30]}))
        raise SystemExit(int(bool(errors)))
    except Exception as exc:
        print(json.dumps({"verifier_error": type(exc).__name__}))
        raise SystemExit(2)
