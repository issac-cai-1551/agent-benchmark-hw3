"""Regression checks beyond bench.py's four cases per stage."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TASK = Path(__file__).resolve().parents[1]


class RollbackTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        shutil.copytree(TASK / "environment/workspace", self.work, dirs_exist_ok=True)
        self.load_stage("rollback")

    def load_stage(self, stage):
        shutil.copytree(TASK / "validation" / stage / "valid", self.work, dirs_exist_ok=True)

    def check(self, expected, diagnostic):
        process = subprocess.run([sys.executable, "-I", TASK / "steps/rollback/tests/verify.py"],
                                 cwd=self.work, capture_output=True, text=True, timeout=10)
        self.assertEqual(process.stderr, "")
        self.assertEqual(process.returncode, expected, process.stdout)
        self.assertIn(diagnostic, process.stdout)

    def test_prior_versions_are_not_solutions(self):
        for stage in ("initial", "revision"):
            with self.subTest(stage=stage):
                self.load_stage(stage)
                self.check(1, "overrides.")

    def test_invisible_changes(self):
        path = self.work / "overrides.json"
        for site, replacement in [
            ("B", {"slot_minutes": 30, "reminders": False, "max_active": 2}),
            ("C", {}), ("D", {}), ("E", {"slot_minutes": 20, "reminders": False}),
        ]:
            with self.subTest(site=site):
                self.load_stage("rollback")
                local = json.loads(path.read_text())
                local[site] = replacement
                path.write_text(json.dumps(local))
                self.check(1, "inheritance." + site)

    def test_earlier_value_overwrites_permanent_ticket(self):
        for filename in ("overrides.json", "effective.json"):
            path = self.work / filename
            data = json.loads(path.read_text())
            data["A"]["slot_minutes"] = 45
            path.write_text(json.dumps(data))
        self.check(1, "overrides.A.slot_minutes")

    def test_view_must_agree(self):
        shutil.copyfile(TASK / "validation/revision/valid/effective.json", self.work / "effective.json")
        self.check(1, "consistency.")

    def test_malformed_outputs(self):
        path = self.work / "overrides.json"
        data = path.read_text()
        for invalid, message in [
            (data.replace("false", "0", 1), "type"),
            (data.replace("60", "60.0", 1), "type"),
            (data.replace("{", '{"A": {}, ', 1), "duplicate key"),
            ("null", "type"), ("{", "errors"),
        ]:
            with self.subTest(message=message):
                path.write_text(invalid)
                self.check(1, message)

    def test_untouched_inputs_and_equivalent_format(self):
        self.check(0, '"pass": true')
        (self.work / "defaults.json").write_text("{}")
        self.check(1, "input modified")


if __name__ == "__main__":
    unittest.main()
