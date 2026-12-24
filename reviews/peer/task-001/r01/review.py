"""D1 review R01. Run in an offline disposable container at PR #8, 913d19f.
Usage: python3 -I review.py [001 ... 007]. Only writes temporary copies.
Audit evidence is JSONL. Expected rc is a specification, not an assertion
against the frozen verifier: discrepancies are preserved for review.
"""
import csv
import hashlib
import io
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path.cwd()
STAGES = ["initial", "revision"]


def read(path):
    return json.loads(path.read_text("utf8"))


def hashes(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}


def run(cwd, *args):
    return subprocess.run([sys.executable, "-I", *map(str, args)], cwd=cwd,
                          capture_output=True, encoding="utf8", timeout=90)


def emit(**fields):
    print(json.dumps(fields, ensure_ascii=False, separators=(",", ":")), flush=True)


def independent(n, data, rev):
    """Hand-computed decisions for these specific inputs. No solution or test imports."""
    out = {}

    def table(path, columns, rows):
        out[path] = [columns.split(), *[list(map(str, row)) for row in rows]]

    if n == 1:
        amounts = dict(zip(("A01", "A02", "A03", "A04", "A05"), "45 5 10 100 0".split()))
        table("summary.csv", "sku available", amounts.items())
        out["report.json"] = dict(by_sku=amounts, total_available="160")
        if rev:
            low = ["A02", "A03", "A05"]
            table("lowstock.csv", "sku needed", [(k, 5) for k in low])
            out["report.json"]["low_stock"] = low
    if n == 2:
        # Precomputed in output order, independently of the author’s grouping algorithm.
        dates = ("01-19 02-02 02-19 01-17 01-23", "02-15 02-10 02-23",
                 "03-19 03-31", "03-15 04-03 03-09 03-24")
        rows = []
        for i, (books, days) in enumerate(zip(["12234", "134", "12", "1234"], dates), 1):
            for book, day in zip(books, days.split(), strict=True):
                row = [f"U0{i}", "BK" + book, "2026-" + day]
                if rev:
                    row.append("OVER_LIMIT" if (i, day) in {(1, "02-19"), (1, "01-17"), (4, "04-03")} else "ACTIVE")
                rows.append(row)
        table("due.csv", "borrower book due_date" + (" status" if rev else ""), rows)
        out["stats.json"] = dict(U01="5", U02="3", U03="2", U04="4")
        if rev:
            out["over_limit.json"] = dict(U01="2", U04="1")
    if n == 3:
        original = sorted((r["date"], r["employee"], r["shift"]) for r in data["assignments"])
        gone = [("2026-03-05", "E1", "A"), ("2026-03-05", "E2", "C"), ("2026-03-06", "E5", "A")] if rev else []
        table("roster.csv", "date employee shift", [r for r in original if r not in gone])
        if rev:
            table("removed.csv", "date employee shift", gone)
        values = "36 24 16 32 36" if rev else "44 30 16 32 44"
        out["hours.json"] = dict(zip("E1 E2 E3 E4 E5".split(), values.split()))
    if n == 4:
        by_id = {r["id"]: (r["id"], r["employee"], r["amount_cents"]) for r in data["items"]}
        keep = "X01 X03 X06 X09 X10" if rev else "X01 X02 X03 X04 X06 X07 X09 X10"
        table("approved.csv", "id employee amount_cents", [by_id[k] for k in keep.split()])
        if rev:
            table("pending.csv", "id employee amount_cents", [by_id[k] for k in ("X02", "X04", "X07")])
        out["totals.json"] = (dict(U01="77000", U02="20000", U04="96000") if rev else
                              dict(U01="157000", U02="70000", U03="120000", U04="96000"))
    if n == 5:
        states = dict(A="ACTIVE", E="EXPIRED", U="UNVERIFIED")
        letters = "AAUEEUAA" if rev else "AAAEEAAA"
        table("registry.csv", "id name plan state",
              [(m["id"], m["name"], m["plan"], states[s]) for m, s in zip(data["members"], letters, strict=True)])
        out["counts.json"] = dict(ACTIVE="4" if rev else "6", EXPIRED="2")
        if rev:
            out["counts.json"]["UNVERIFIED"] = "2"
            table("unverified.csv", "id", [["M03"], ["M06"]])
    if n == 6:
        gross = [200000, 700000, 1280000, 2000000, 510000, 1020000, 790000]
        insurance = [20000, 56000, 80000, 80000, 40800, 80000, 63200] if rev else [0] * 7
        tax = [0, 14400, 90000, 234000, 0, 44000, 22680] if rev else [0, 20000, 78000, 150000, 1000, 52000, 29000]
        net = [g - i - t for g, i, t in zip(gross, insurance, tax)]
        table("payslips.csv", "id gross_cents " + ("insurance_cents " if rev else "") + "tax_cents net_cents",
              [[f"P0{k+1}", g] + ([insurance[k]] if rev else []) + [tax[k], net[k]] for k, g in enumerate(gross)])
        out["export.json"] = {f"P0{k+1}": str(v) for k, v in enumerate(net)}
        out["summary.json"] = dict(eng=str(sum(net[:3])), ops=str(sum(net[3:5])), sales=str(sum(net[5:])))
    if n == 7:
        states = dict(S="SHIPPED", P="PENDING", R="PARTIAL_REFUNDED")
        letters = "SRRPSRPS" if rev else "SSSPSSPS"
        table("fulfilment.csv", "order_id customer sku qty status",
              [(o["order_id"], o["customer"], o["sku"], o["qty"], states[s])
               for o, s in zip(data["orders"], letters, strict=True)])
        out["inventory.json"] = dict(zip(["SKU-A", "SKU-B", "SKU-C"], ("89 38 20" if rev else "85 37 19").split()))
        if rev:
            table("refund.csv", "order_id customer refund_cents", [["O02", "C1", 5000], ["O03", "C2", 8000], ["O06", "C3", 9000]])
            out["notices.json"] = dict(C1=["O02"], C2=["O03"], C3=["O06"])
    return out


def write(folder, out):
    for name, value in out.items():
        with (folder / name).open("w", encoding="utf8", newline="") as f:
            if name.endswith(".csv"):
                csv.writer(f, quoting=csv.QUOTE_ALL, lineterminator="\r\n").writerows(value)
            else:
                json.dump(dict(reversed(value.items())), f, separators=(",", ":"))


def wrong(n, out):
    if n == 1:
        out["lowstock.csv"][-1][1] = "4"
    if n == 2:
        out["due.csv"][3][-1] = "ACTIVE"
    if n == 3:
        out["hours.json"]["E5"] = "32"
    if n == 4:
        out["totals.json"]["U03"] = "0"
    if n == 5:
        out["unverified.csv"].insert(2, ["M05"])
    if n == 6:
        out["export.json"]["P03"] = "1110001"
    if n == 7:
        del out["notices.json"]["C3"]


def audit(n):
    task = f"task-{n:03}"
    t = ROOT / "tasks" / task
    src = t / "environment/workspace"
    inp, = src.iterdir()
    data = read(inp)
    parent = ROOT / "results" / task
    r = parent / "run-001"
    result = read(r / "result.json")
    cfg = read(r / "config.json")
    meta = read(t / "validation/metadata.json")
    spec = tomllib.loads((t / "task.toml").read_text("utf8"))
    assert [p.name for p in parent.glob("run-*") if read(p / "result.json")["primary"]] == ["run-001"]
    assert result["task_version"] == spec["task"]["version"] and result["reward"] == 1
    assert all(cfg[k] == v for k, v in read(ROOT / "configs/baseline.json").items())
    assert cfg["provider"] == "Bailian" and cfg["status"] == "frozen" and cfg["network"] is False
    for action in ["check", "check-result"]:
        p = run(ROOT, "bench.py", action, task)
        emit(task=task, case=action, rc=p.returncode, output=p.stdout.splitlines(), stderr=p.stderr)
        assert not p.returncode and not p.stderr
    events = [json.loads(line) for line in (r / "trace.jsonl").read_text("utf8").splitlines()]
    scores = (r / "verifier.txt").read_text("utf8").splitlines()
    for field, token in [("input_tokens", "prompt_tokens"), ("output_tokens", "completion_tokens")]:
        assert sum(e["usage"].get(token, 0) for e in events) == result[field]
    assert round(sum(s["duration_sec"] for s in result["stages"]), 3) == result["duration_sec"]
    offset = 0
    for j, st in enumerate(STAGES):
        stage = result["stages"][j]
        step = t / "steps" / st
        assert stage["name"] == st == spec["steps"][j]["name"]
        assert stage["reward"] == 1 and stage["exit_status"] == "Submitted"
        assert scores[j].split() == [st, "0", stage["status"]]
        budget = cfg["budgets"][st]
        assert stage["calls"] <= budget["max_steps"] == meta["budgets"][st]["max_steps"]
        assert stage["duration_sec"] <= budget["timeout_sec"] == spec["steps"][j]["agent"]["timeout_sec"]
        group = [e for e in events if e["stage"] == st]
        assert group == events[offset:offset+len(group)]
        msgs = [e["message"] for e in group]
        assert [m["role"] for m in msgs] == ["system", "user"] + ["assistant", "tool"] * (stage["calls"]-1) + ["assistant", "exit"]
        assert (step / "instruction.md").read_text("utf8").strip() in msgs[1]["content"]
        calls = group[2::2]
        for idx, e in enumerate(calls):
            assert e["model"] == cfg["model"]
            tool, = e["message"]["tool_calls"]
            assert tool["function"]["name"] == "bash"
            if idx < len(calls)-1:
                assert msgs[3+2*idx]["tool_call_id"] == tool["id"]
            else:
                assert "COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT" in tool["function"]["arguments"]
        snap = r / st / "workspace"
        assert hashes(snap) == read(r / stage["snapshot_path"])
        assert inp.read_bytes() == (snap / inp.name).read_bytes()
        out = independent(n, data, j)
        assert set(hashes(snap)) == set(out) | {inp.name}
        for name, expected in out.items():
            path = snap / name
            actual = read(path) if name.endswith(".json") else list(csv.reader(io.StringIO(path.read_text("utf8"))))
            assert actual == expected, (task, st, name, actual, expected)
        emit(task=task, stage=st, case="record", python=platform.python_version(), lines=[offset+1, offset+len(group)],
             calls=len(calls), seconds=stage["duration_sec"], first_input=calls[0]["usage"]["prompt_tokens"],
             budget=budget, files=len(hashes(snap)), hashes_match=True, independent_match=True, original=scores[j])
        offset += len(group)
        cases = ["snapshot", "equivalent", "quoted_newline", "changed_input", "missing_input"]
        if j:
            cases.append("single_rule")
        if n == 2:
            cases.append("tie_swap")
        for case in cases:
            with tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp) / "copy"
                if case == "snapshot":
                    shutil.copytree(snap, work)
                else:
                    shutil.copytree(src, work)
                    trial = independent(n, data, j)
                    if case == "single_rule":
                        wrong(n, trial)
                    if case == "tie_swap":
                        rows = trial["due.csv"]
                        assert rows[1][1] == "BK1" and rows[2][:2] == rows[3][:2] == ["U01", "BK2"]
                        rows[2], rows[3] = rows[3], rows[2]
                    if case == "quoted_newline":
                        key = next(name for name in trial if name.endswith(".csv"))
                        cell = trial[key][1][0]
                        trial[key][1][0] = cell[:1] + "\n" + cell[1:]
                    write(work, trial)
                    if case == "quoted_newline":
                        with (work / key).open(encoding="utf8", newline="") as f:
                            assert list(csv.reader(f))[1][0] != cell
                    if case == "changed_input":
                        (work / inp.name).write_bytes(inp.read_bytes() + b" ")
                    if case == "missing_input":
                        (work / inp.name).unlink()
                p = run(work, step / "tests/verify.py")
                expected_rc = int(case not in {"snapshot", "equivalent", "tie_swap"})
                emit(task=task, stage=st, case=case, expected=expected_rc, rc=p.returncode,
                     output=p.stdout.strip().replace(str(work), "<copy>"), stderr=p.stderr)
    assert offset == len(events)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O")
    for number in (map(int, sys.argv[1:]) if sys.argv[1:] else range(1, 8)):
        audit(number)
