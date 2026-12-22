"""Offline checks for the stage fixtures and all three optimization criteria."""
import csv
import json
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
INPUTS = TASK / "environment/workspace"
STEPS = TASK / "steps"
FINAL = STEPS / "rollback/tests/verify.py"
VENDORS = "ABCDEFGHX"


def read_csv(name):
    with (INPUTS / name).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


class MarketTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        shutil.copytree(INPUTS, self.work, dirs_exist_ok=True)
        self.rules = json.loads((FINAL.parent / "rules.json").read_text())

    def test_every_route_and_price(self):
        stalls = read_csv("stalls.csv")
        original = {v["vendor_id"]: v["original_stall"] for v in read_csv("vendors.csv")}
        vendors = read_csv("vendors.csv")
        costs = {row["vendor_id"]: row for row in read_csv("costs.csv")}
        for stage in ("initial", "revision", "rollback"):
            rules = json.loads((STEPS / stage / "tests/rules.json").read_text())
            if stage == "revision":
                vendors.append(dict(vendor_id="X", power="1", water="0", roof="1"))
                notice = (STEPS / stage / "instruction.md").read_text("utf-8")
                costs["X"] = next(csv.DictReader(notice.split("```csv\n")[1].splitlines()))
            features = {"power", "water", "roof"}
            routes = {}
            for vendor in vendors:
                v = vendor["vendor_id"]
                routes[v] = {}
                needed = {k for k in features if vendor[k] == "1"}
                for stall in stalls:
                    s = stall["stall_id"]
                    supply = {k for k in features if stall[k] == "1"}
                    if needed <= supply and costs[v][s] != "-":
                        routes[v][s] = int(costs[v][s])
            self.assertEqual(routes, rules["routes"])
            self.assertEqual(original, rules["original"])

    def test_optima_and_confirmations(self):
        for stage, count, restored, price, tied in [
            ("initial", 2754, 8, 0, 1), ("revision", 12, 3, 23, 1), ("rollback", 106, 5, 15, 2)
        ]:
            tests = STEPS / stage / "tests"
            spec = json.loads((tests / "rules.json").read_text())
            scores = sorted(runpy.run_path(str(tests / "verify.py"))["enumerate_scores"](spec))
            self.assertEqual(len(scores), count)
            self.assertEqual(scores[0][:2], (-restored, price))
            self.assertEqual(sum(row[:2] == scores[0][:2] for row in scores), tied)
            if stage == "revision":
                plan = dict(zip(VENDORS, scores[0][2]))
                self.assertEqual({k: plan[k] for k in ("D", "X")}, self.rules["locked"])

    def publish(self, order):
        plan = {v: f"S{s:02d}" for v, s in zip(VENDORS, order)}
        with (self.work / "allocation.csv").open("w", newline="") as file:
            writer = csv.writer(file, quoting=csv.QUOTE_ALL)
            writer.writerow(["vendor_id", "stall_id"])
            writer.writerows(reversed(list(plan.items())))
        moved = [v for v, s in self.rules["original"].items() if plan[v] != s]
        total = sum(self.rules["routes"][v].get(s, 0) for v, s in plan.items())
        summary = dict(restored_count=8-len(moved), total_cost=total, locked=self.rules["locked"],
                       moved_vendors=moved)
        (self.work / "summary.json").write_text(json.dumps(summary))

    def check(self, diagnostic="", stage="rollback"):
        result = subprocess.run([sys.executable, "-I", STEPS / stage / "tests/verify.py"],
                                cwd=self.work, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.returncode, int(bool(diagnostic)), result.stdout)
        self.assertIn(diagnostic, result.stdout)

    def test_priority_levels(self):
        for order, diagnostic in [
            ([1,2,8,9,5,6,7,4,3], ""),
            ([1,2,7,9,4,6,5,8,3], "restored count"),
            ([1,2,5,9,4,6,7,8,3], "total cost"),
            ([1,2,8,9,5,6,7,10,3], "lexicographic order"),
        ]:
            with self.subTest(order=order):
                self.publish(order)
                self.check(diagnostic)

    def test_constraints(self):
        for order, diagnostic in [
            ([1,2,7,4,5,6,9,8,3], "broken confirmation"),
            ([1,2,3,9,4,6,7,8,5], "broken confirmation"),
            ([1,2,8,9,5,6,7,8,3], "duplicate stall"),
            ([1,2,8,9,5,6,7,10,4], "incompatible facilities"),
            ([1,8,2,9,5,6,7,4,3], "unavailable route"),
            ([1,2,8,9,5,6,7,4,3], "closed stall"),
        ]:
            with self.subTest(order=order):
                self.publish(order)
                self.check(diagnostic, "revision" if diagnostic == "closed stall" else "rollback")

    def test_previous_snapshots(self):
        for stage in ("initial", "revision"):
            shutil.copytree(TASK / "validation" / stage / "valid", self.work, dirs_exist_ok=True)
            self.check("broken confirmation" if stage == "initial" else "restored count")

    def test_summary_integrity(self):
        self.publish([1,2,8,9,5,6,7,4,3])
        path = self.work / "summary.json"
        gold = json.loads(path.read_text())
        for key, value in [("total_cost", 15.0), ("restored_count", True), ("locked", {}),
                           ("moved_vendors", ["C", "D", "X"])]:
            path.write_text(json.dumps(gold | {key: value}))
            self.check("summary mismatch: " + key)
        path.write_text('{"locked":{},' + json.dumps(gold)[1:])
        self.check("duplicate JSON key")

    def test_identity_and_inputs(self):
        self.publish([1,2,8,9,5,6,7,4,3])
        path = self.work / "allocation.csv"
        original = path.read_text()
        path.write_text(original + "A,S01\n")
        self.check("duplicate vendor")
        path.write_text("\n".join(original.splitlines()[:-1]))
        self.check("vendor coverage")
        path.write_text(original)
        (self.work / "costs.csv").write_text("")
        self.check("modified input")


if __name__ == "__main__":
    unittest.main()
