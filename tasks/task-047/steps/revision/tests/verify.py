"""Standalone verifier. Only read trusted fixtures next to this file and data in cwd."""
import hashlib
import json
from pathlib import Path


def unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate key")
    return dict(pairs)


def read(name):
    path = Path(name)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1_000_000:
        raise ValueError("missing, oversized or non-regular file")
    return path.read_bytes()


def compare(actual, expected, label, errors):
    if type(actual) is not type(expected):
        errors.append(f"{label}: type")
    elif isinstance(expected, dict):
        for key in sorted(expected.keys() - actual.keys()):
            errors.append(f"{label}.{key}: missing")
        for key in sorted(actual.keys() - expected.keys()):
            errors.append(f"{label}.{key}: unexpected")
        for key in sorted(actual.keys() & expected.keys()):
            compare(actual[key], expected[key], f"{label}.{key}", errors)
    elif actual != expected:
        errors.append(f"{label}: value")


def resolve(defaults, sites):
    return {name: defaults | local for name, local in sites.items()}


def verify(gold):
    errors = []
    for name, digest in gold["inputs"].items():
        if hashlib.sha256(read(name)).hexdigest() != digest:
            errors.append(f"{name}: input modified")
    local, view = [json.loads(read(name).decode("utf-8-sig"), object_pairs_hook=unique)
                   for name in ("overrides.json", "effective.json")]
    expected = gold["overrides"]
    compare(local, expected, "overrides", errors)
    compare(view, resolve(gold["defaults"], expected), "effective", errors)
    if isinstance(local, dict) and all(isinstance(site, dict) for site in local.values()):
        compare(view, resolve(gold["defaults"], local), "consistency", errors)
        compare(resolve(gold["probe"], local), resolve(gold["probe"], expected), "inheritance", errors)
    return errors


try:
    fixture = json.loads(Path(__file__).with_name("expected.json").read_text("utf-8"))
    try:
        errors = verify(fixture)
    except (ValueError, RecursionError) as exc:
        errors = [str(exc)]
    print(json.dumps({"pass": not errors, "errors": errors[:30]}))
    raise SystemExit(int(bool(errors)))
except Exception as exc:
    print(json.dumps({"verifier_error": type(exc).__name__}))
    raise SystemExit(2)
