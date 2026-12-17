"""Check that correct counts cannot hide a wrong rollback."""
import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]


def sample(stage, kind="valid"):
    path = TASK / "validation" / stage / kind / "checkin.csv"
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.reader(stream))[1:]


class CheckinTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.source = self.work / "bookings.csv"
        shutil.copyfile(TASK / "environment/workspace/bookings.csv", self.source)
        self.out = self.work / "checkin.csv"
        self.rows = sample("rollback")

    def check(self, rows, *errors, stage="rollback"):
        if rows is not None:
            with self.out.open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["booking_id", "name", "session"])
                writer.writerows(rows)
        proc = subprocess.run([sys.executable, "-I", TASK / "steps" / stage / "tests/verify.py"],
                              cwd=self.work, capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.stderr, "")
        self.assertEqual(proc.returncode, int(bool(errors)), proc.stdout)
        self.assertCountEqual(json.loads(proc.stdout)["errors"], errors)

    def test_equivalent_bom_crlf_and_order(self):
        self.check(sorted(self.rows))

    def test_reset_to_initial(self):
        self.check(sample("initial"), "unexpected booking_id", "missing booking_id", "wrong session")

    def test_keep_revision(self):
        self.check(sample("revision"), "missing booking_id", "unexpected booking_id")

    def test_restore_every_departure(self):
        self.check(self.rows + [["U07", "张溪", "晚场"]], "unexpected booking_id")

    def test_remove_all_newcomers(self):
        self.check([r for r in self.rows if r[0] != "N01"], "missing booking_id")

    def test_same_name_same_session_wrong_identity(self):
        wrong = sample("rollback", "wrong")
        self.assertEqual(Counter(tuple(r[1:]) for r in wrong), Counter(tuple(r[1:]) for r in self.rows))
        self.check(wrong, "missing booking_id", "unexpected booking_id")

    def test_do_not_merge_namesakes(self):
        self.check([r for r in self.rows if r[0] != "U10"], "missing booking_id")
        self.check([["U03", *r[1:]] if r[0] == "U10" else r for r in self.rows],
                   "duplicate booking_id", "missing booking_id")

    def test_repeated_row(self):
        self.check(self.rows + [self.rows[0]], "duplicate booking_id")

    def test_undo_normal_session_change(self):
        self.check([[k, n, "下午场" if k == "U09" else s] for k, n, s in self.rows], "wrong session")

    def test_swap_sessions_without_changing_counts(self):
        swapped = {"U02": "晚场", "U05": "下午场"}
        self.check([[k, n, swapped.get(k, s)] for k, n, s in self.rows], "wrong session")

    def test_guest_name_on_restored_id(self):
        self.check([[k, "苏晴" if k == "U05" else n, s] for k, n, s in self.rows], "wrong name")

    def test_cannot_change_source(self):
        self.source.write_bytes(self.source.read_bytes() + b"\n")
        self.check(self.rows, "missing or changed bookings.csv")

    def test_broken_csv_and_extra_fields(self):
        self.out.write_bytes(b'booking_id,"name')
        self.check(None, "unreadable input or output")
        self.check([r + ["confirmed"] for r in self.rows], "wrong field count")

    def test_stage_boundaries(self):
        self.check(sample("initial") + [["U15", "胡满", "晚场"]], "unexpected booking_id", stage="initial")
        self.check(self.rows, "missing booking_id", "unexpected booking_id", stage="revision")


if __name__ == "__main__":
    unittest.main()
