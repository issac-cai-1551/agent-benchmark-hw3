"""Run the final verifier on targeted counterexamples, without an API call."""
import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]
VALID = TASK / "validation/rollback/valid"


class RollbackTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        shutil.copytree(TASK / "environment/workspace", self.work, dirs_exist_ok=True)
        shutil.copytree(VALID, self.work, dirs_exist_ok=True)
        self.ledger = self.work / "ledger.csv"
        self.balance = self.work / "balances.json"
        self.rows = list(csv.reader(self.ledger.read_text().splitlines()))

    def check(self, error=None):
        run = subprocess.run([sys.executable, "-I", TASK / "steps/rollback/tests/verify.py"],
                             cwd=self.work, capture_output=True, text=True, timeout=10)
        self.assertEqual(run.stderr, "")
        self.assertEqual(run.returncode, int(error is not None), run.stdout)
        if error:
            self.assertIn(error, run.stdout)

    def write(self, rows):
        with self.ledger.open("w", newline="") as f:
            csv.writer(f).writerows(rows)

    def test_prior_versions_fail(self):
        for stage in ["initial", "revision"]:
            with self.subTest(stage=stage):
                shutil.copytree(TASK / "validation" / stage / "valid", self.work, dirs_exist_ok=True)
                self.check("missing")

    def test_correct_balances_with_history_erased(self):
        self.write([r for r in self.rows if r[0] not in {"G01", "X-G01"}])
        self.check("reversal coverage")

    def test_recalculated_bonus_and_matching_balance(self):
        next(r for r in self.rows if r[0] == "Q-U01")[3] = "10"
        self.write(self.rows)
        data = json.loads(self.balance.read_text())
        data["U01"] = 90
        self.balance.write_text(json.dumps(data))
        self.check("Q-U01: delta")

    def test_invalid_link(self):
        for ref in ("G02", "S02", "", "G99"):
            with self.subTest(ref=ref):
                self.rows[-5][-1] = ref
                self.write(self.rows)
                self.check("invalid reversal link")

    def test_duplicate_postings(self):
        self.write(self.rows + [self.rows[-1]])
        self.check("duplicate transaction")
        self.write(self.rows + [["X-new", "U08", "reversal", "-50", "G05"]])
        self.check("invalid reversal link")

    def test_missing_zero_bonus(self):
        self.write([r for r in self.rows if r[0] != "Q-U07"])
        self.check("Q-U07")

    def test_reordering(self):
        self.rows[-1], self.rows[-2] = self.rows[-2], self.rows[-1]
        self.write(self.rows)
        self.check("posting order")

    def test_balance_schema_and_reconciliation(self):
        original = self.balance.read_text()
        self.balance.write_text(original.replace("{", '{"U08":0,', 1))
        self.check("duplicate balance")
        for value, error in [(False, "integer"), (0.0, "integer"), (1, "inconsistent")]:
            self.balance.write_text(json.dumps(json.loads(original) | {"U08": value}))
            self.check(error)

    def test_equivalent_format_and_unchanged_inputs(self):
        self.rows[1][3] = "+20"
        self.write(self.rows)
        self.check()
        (self.work / "accounts.csv").write_text("changed")
        self.check("input changed")


if __name__ == "__main__":
    unittest.main()
