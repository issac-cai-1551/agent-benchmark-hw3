"""Exercise plausible mistakes using only the shipped input and each stage's verifier."""
import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALID = [2, 4, 6, 7, 9, 11, 14, 16, 21, 23]
ONLINE = [1, 6, 8, 9, 11, 16, 21, 22]


class RosterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.source = self.work / "registrations.csv"
        self.out = self.work / "roster.csv"
        shutil.copyfile(ROOT / "environment/workspace/registrations.csv", self.source)
        with self.source.open(encoding="utf-8", newline="") as f:
            self.header, *data = csv.reader(f)
        self.rows = {int(row[0][1:]): row for row in data}

    def write(self, ids):
        with self.out.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(self.header)
            writer.writerows(self.rows[i] for i in ids)

    def verify(self, error=None, stage="rollback"):
        script = ROOT / "steps" / stage / "tests/verify.py"
        proc = subprocess.run([sys.executable, "-I", script], cwd=self.work, timeout=10,
                              capture_output=True, text=True)
        self.assertEqual(proc.stderr, "")
        self.assertEqual(proc.returncode, int(error is not None), proc.stdout)
        errors = json.loads(proc.stdout)["errors"]
        if error:
            self.assertIn(error, errors)
        else:
            self.assertEqual(errors, [])

    def test_equivalent_bom_crlf_and_reversed_order(self):
        self.write(reversed(VALID))
        self.verify()

    def test_stale_versions(self):
        for stage, reason in [("initial", "duplicate group"), ("revision", "missing group")]:
            with self.subTest(stage=stage):
                shutil.copyfile(ROOT / "validation" / stage / "valid/roster.csv", self.out)
                self.verify(reason)

    def test_append_all_approved_offline(self):
        self.write(ONLINE + [2, 4, 5, 7, 10, 13, 14, 18, 23])
        self.verify("duplicate group")

    def test_restore_missing_groups_only(self):
        self.write(ONLINE + [4, 14])
        self.verify("wrong winner")

    def test_offline_priority(self):
        self.write([5 if i == 6 else i for i in VALID])
        self.verify("wrong winner")

    def test_latest_before_status(self):
        self.write([i for i in VALID if i not in (2, 14, 23)])
        self.verify("missing group")
        self.write([3 if i == 2 else i for i in VALID])
        self.verify("ineligible submission")

    def test_group_by_person_only(self):
        self.write([i for i in VALID if i not in (2, 4, 21)])
        self.verify("missing group")

    def test_ties_dates_and_seconds(self):
        for correct, wrong in [(7, 8), (9, 10), (11, 12), (16, 17), (23, 22), (14, 13)]:
            with self.subTest(correct=correct):
                self.write([wrong if i == correct else i for i in VALID])
                self.verify("wrong winner")

    def test_copy_meal_from_old_record(self):
        self.rows[2][-1] = self.rows[1][-1]
        self.write(VALID)
        self.verify("changed source fields")

    def test_changed_input(self):
        self.write(VALID)
        self.source.write_bytes(self.source.read_bytes() + b"\n")
        self.verify("missing or changed input")

    def test_repeated_record_and_malformed_csv(self):
        self.write(VALID + [4])
        self.verify("repeated record_id")
        self.out.write_text('record_id,"unterminated', encoding="utf-8")
        self.verify("unreadable input or output")

    def test_early_dedup_and_premature_restore(self):
        self.write(VALID)
        self.verify("record selection mismatch", stage="initial")
        self.verify("ineligible submission", stage="revision")


if __name__ == "__main__":
    unittest.main()
