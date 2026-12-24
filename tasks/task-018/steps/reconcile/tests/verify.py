import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def at(day, hour):
    return f"2026-12-{day:02d}T{hour:02d}:00:00Z"


def cancellation(name, venue="A", start=10, end=12, early=False):
    return dict(type="cancel", event_id=f"cancel-{name}", booking_id=name, venue=venue,
                starts_at=at(20, start), ends_at=at(20, end),
                cancelled_at=at(19 if early else 20, start if early else start - 1))


def closure(event_id, name, version=1, active=True, venue="A", start=9, end=11):
    return dict(type="closure", event_id=event_id, notice_id=name, version=version,
                active=active, venue=venue, starts_at=at(20, start), ends_at=at(20, end))


def expected(entries):
    balances = {}
    rows = []
    for event_id, booking_id, delta in entries:
        rows.append(dict(event_id=event_id, booking_id=booking_id, delta_cents=delta))
        balances[booking_id] = balances.get(booking_id, 0) + delta
    return {"entries": rows, "balances": balances}


def call(script, work, *args):
    completed = subprocess.run([sys.executable, "-I", str(script), *args], cwd=work,
                               capture_output=True, timeout=5)
    if completed.returncode < 0:
        raise RuntimeError(f"billing.py terminated by signal {-completed.returncode}")
    if completed.returncode:
        raise ValueError(f"{args[0]} exited {completed.returncode}")
    return completed.stdout


def checkpoint(script, work, events, entries):
    batch = work / "incoming.json"
    raw = json.dumps(events).encode()
    batch.write_bytes(raw)
    call(script, work, "apply", "state", batch.name)
    if not batch.is_file() or batch.read_bytes() != raw:
        raise ValueError("event input changed")
    actual = json.loads(call(script, work, "report", "state"))
    if actual == expected(entries):
        if any(isinstance(row["delta_cents"], bool) for row in actual["entries"]):
            raise ValueError("delta_cents must be a number, not a boolean")
        if any(isinstance(amount, bool) for amount in actual["balances"].values()):
            raise ValueError("balance must be a number, not a boolean")
    else:
        raise ValueError(f"expected {expected(entries)!r}, got {actual!r}")


def check_persistence(script):
    original = cancellation("audit")
    snapshots = set()
    for changes in ({}, {"venue": "B"}, {"starts_at": at(20, 11)},
                    {"ends_at": at(20, 13)}, {"cancelled_at": at(20, 8)}):
        with TemporaryDirectory() as directory:
            work = Path(directory)
            event = dict(original, **changes)
            checkpoint(script, work, [event], [("cancel-audit", "audit", 3000)])
            state = work / "state"
            if not state.is_file():
                raise ValueError("missing persistent state")
            snapshot = state.read_bytes()
            if snapshot in snapshots:
                raise ValueError(f"distinct cancellations produced identical state: {changes}")
            snapshots.add(snapshot)


def scenario(script, work):
    overlap_late = cancellation("z-main")
    overlap_early = cancellation("a-edge", start=8, end=10)
    other = cancellation("other", venue="B")
    touching = cancellation("touch", start=11)
    always_free = cancellation("early", early=True)
    rows = [
        ("cancel-z-main", "z-main", 3000), ("cancel-a-edge", "a-edge", 3000),
        ("cancel-other", "other", 3000), ("cancel-touch", "touch", 3000),
        ("cancel-early", "early", 0),
    ]
    checkpoint(script, work, [overlap_late, overlap_early, other, touching, always_free], rows)
    first = closure("notice-p1", "primary")
    second = closure("notice-s1", "secondary", start=10, end=12)
    rows += [
        ("notice-p1", "a-edge", -3000), ("notice-p1", "z-main", -3000),
        ("notice-s1", "touch", -3000),
    ]
    checkpoint(script, work, [first, second], rows)
    withdrawn = closure("notice-p3", "primary", version=3, active=False)
    stale = closure("notice-p2", "primary", version=2)
    equal = closure("notice-p3-copy", "primary", version=3, active=False)
    fresh_cancel = cancellation("new", start=8, end=10)
    rows += [("notice-p3", "a-edge", 3000), ("cancel-new", "new", 3000)]
    checkpoint(script, work, [withdrawn, stale, equal, fresh_cancel, first], rows)
    moved = closure("notice-s2", "secondary", version=2, venue="B")
    rows += [
        ("notice-s2", "other", -3000), ("notice-s2", "touch", 3000),
        ("notice-s2", "z-main", 3000),
    ]
    checkpoint(script, work, [moved], rows)
    checkpoint(script, work, [moved, withdrawn, overlap_early, second], rows)
    alternate = closure("notice-s2-alt", "secondary", version=2, active=False)
    checkpoint(script, work, [alternate, cancellation("other-new", venue="B")],
               rows + [("cancel-other-new", "other-new", 0)])


def main():
    script = Path("billing.py").resolve()
    if not script.is_file():
        print("Missing billing.py")
        return 1
    try:
        with TemporaryDirectory() as directory:
            scenario(script, Path(directory))
        check_persistence(script)
    except (ValueError, subprocess.TimeoutExpired) as error:
        print(error)
        return 1
    except (OSError, RuntimeError) as error:
        print(f"Grading error: {error}")
        return 2
    print("All billing checkpoints passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
