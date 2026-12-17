"""Exercise selective title rollback and check the error breakdown."""
import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sample(stage, kind="valid"):
    path = ROOT / "validation" / stage / kind / "catalog.csv"
    with path.open(encoding="utf-8", newline="") as f:
        return {row[0]: row for row in list(csv.reader(f))[1:]}


class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.src = self.work / "works.csv"
        shutil.copyfile(ROOT / "environment/workspace/works.csv", self.src)
        self.out = self.work / "catalog.csv"
        self.rows = sample("rollback")

    def check(self, rows, *errors, stage="rollback", **counts):
        if rows is not None:
            with self.out.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["work_id", "title", "photographer", "hall"])
                writer.writerows(rows)
        result = subprocess.run([sys.executable, "-I", ROOT / "steps" / stage / "tests/verify.py"],
                                cwd=self.work, timeout=10, capture_output=True, text=True)
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.returncode, int(bool(errors)), result.stdout)
        report = json.loads(result.stdout)
        self.assertCountEqual(report["errors"], errors)
        if counts or not errors:
            groups = {"public": 0} if stage == "initial" else dict(both=0, title_only=0, credit_only=0, untouched=0)
            self.assertEqual(report["wrong_works"], groups | counts)

    def test_bom_crlf_reordering(self):
        self.check(sorted(self.rows.values()))

    def test_restore_whole_source(self):
        self.check(sample("initial").values(), "wrong photographer", both=2, credit_only=2)

    def test_keep_promo_version(self):
        self.check(sample("revision").values(), "wrong title", both=2, title_only=2)

    def test_restore_whole_rows(self):
        self.check(sample("rollback", "wrong").values(), "wrong photographer", both=2)

    def test_global_title_replace(self):
        self.rows["P04"][1] = "河岸"
        self.check(self.rows.values(), "wrong title", untouched=1)

    def test_global_credit_replace(self):
        self.rows["P09"][2] = "张铭"
        self.check(self.rows.values(), "wrong photographer", untouched=1)

    def test_merge_duplicate_titles(self):
        del self.rows["P05"]
        self.check(self.rows.values(), "missing work_id", untouched=1)

    def test_one_work_with_three_errors(self):
        self.rows["P03"][1:] = ["城市之水", "林舟", "一号厅"]
        self.check(self.rows.values(), "wrong title", "wrong photographer", "wrong hall", both=1)

    def test_equal_size_duplicate_id(self):
        self.rows["P02"] = self.rows["P01"]
        self.check(self.rows.values(), "missing work_id", "duplicate work_id", credit_only=1, title_only=1)

    def test_wrong_hall(self):
        self.rows["P06"][3] = "二号厅"
        self.check(self.rows.values(), "wrong hall", title_only=1)

    def test_unpublished_work(self):
        self.check([*self.rows.values(), ["P12", "北窗", "姚芳", "二号厅"]], "unexpected work_id", untouched=0)

    def test_wrong_source(self):
        self.src.write_bytes(self.src.read_bytes() + b"\n")
        self.check(self.rows.values(), "missing or changed works.csv")

    def test_bad_csv(self):
        self.out.write_bytes(b'work_id,"title')
        self.check(None, "unreadable input or output")
        self.check([["P01", "清晨"]], "wrong field count")
        self.out.write_bytes(b"id,title,photographer,hall\n")
        self.check(None, "wrong header")

    def test_early_stage_boundaries(self):
        self.check(self.rows.values(), "wrong photographer", stage="initial", public=4)
        self.check(self.rows.values(), "wrong title", stage="revision", both=2, title_only=2)
        self.check(sample("revision", "wrong").values(), "wrong photographer", stage="revision", both=1)


if __name__ == "__main__":
    unittest.main()
