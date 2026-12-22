"""Adversarial and equivalence checks for the three podcast releases."""
import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]


class TestPodcast(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        shutil.copytree(TASK / "environment/workspace", self.work, dirs_exist_ok=True)
        self.timeline = self.work / "timeline.csv"
        self.index = self.work / "chapters.json"
        self.load("rollback")

    def load(self, stage, variant="valid"):
        shutil.copytree(TASK / "validation" / stage / variant, self.work, dirs_exist_ok=True)
        self.doc = json.loads(self.index.read_text("utf-8"))
        self.by_id = {m["chapter_id"]: m for m in self.doc["chapters"]}

    def check(self, error="", stage="rollback"):
        self.index.write_text(json.dumps(self.doc), encoding="utf-8")
        self.score(error, stage)

    def score(self, error, stage):
        run = subprocess.run([sys.executable, "-I", TASK / "steps" / stage / "tests/verify.py"],
                             cwd=self.work, text=True, capture_output=True, timeout=10)
        self.assertEqual(run.stderr, "")
        self.assertEqual(run.returncode, int(bool(error)), run.stdout)
        self.assertIn(error, run.stdout)

    def test_anchor_positions_in_both_versions(self):
        for stage, times in [("revision", [48, 80, 110, 120]), ("rollback", [48, 110, 140, 150])]:
            self.load(stage)
            self.check(stage=stage)
            for number, instance, offset, at in zip(range(1, 5), "ACED", [48, 20, 0, 0], times):
                mark = self.by_id[f"N{number:02}"]
                self.assertEqual((mark["instance_id"], mark["offset_sec"], mark["at_sec"]),
                                 (instance, offset, at))

    def test_old_releases_do_not_pass(self):
        for stage in ("initial", "revision"):
            self.load(stage)
            self.check("wrong timeline row")

    def test_stale_time_but_consistent_wrong_anchor(self):
        self.load("rollback", "wrong")
        self.check("identity or order")

    def test_identical_time_wrong_side_of_cut(self):
        for key, instance, duration in [("N03", "C", 50), ("N04", "E", 10), ("K05", "B", 30)]:
            with self.subTest(key=key):
                self.load("rollback")
                self.by_id[key].update(instance_id=instance, offset_sec=duration)
                self.check(key + ": inconsistent with timeline")

    def test_same_asset_different_instance(self):
        self.by_id["N02"]["instance_id"] = "A"
        self.check("N02: instance_id")

    def test_uniform_shift_and_missing_restored_chapters(self):
        self.by_id["N01"]["at_sec"] += 30
        self.check("N01: at_sec")
        self.load("rollback")
        self.doc["chapters"] = [m for m in self.doc["chapters"] if m["instance_id"] != "B"]
        self.check("chapter count")

    def test_schema_order_and_text(self):
        for field, value in [("title", "Other title"), ("at_sec", False), ("offset_sec", 0.0),
                             ("chapter_id", "K02")]:
            self.load("rollback")
            self.by_id["K01"][field] = value
            self.check("K01:")
        self.load("rollback")
        self.doc["total_sec"] = 180
        self.check("total duration")
        self.index.write_text('{"total_sec":190,' + json.dumps(self.doc)[1:], encoding="utf-8")
        self.score("duplicate JSON key", "rollback")

    def test_gap_overlap_and_asset(self):
        for column, value, error in [(2, "61", "gap"), (2, "59", "overlap"), (1, "other", "wrong timeline")]:
            self.load("rollback")
            rows = list(csv.reader(self.timeline.read_text("utf-8").splitlines()))
            rows[2][column] = value
            with self.timeline.open("w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerows(rows)
            self.check(error)

    def test_input_integrity(self):
        (self.work / "markers.csv").write_text("", encoding="utf-8")
        self.check("input modified")


if __name__ == "__main__":
    unittest.main()
