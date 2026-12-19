"""D5 v2 regression probes. Run inside the offline test container."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class HardTransitions(unittest.TestCase):
    def probe(self, number, stage, previous, rel, before, after, key):
        task = ROOT / "tasks" / f"task-0{number}"
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "current"
            shutil.copytree(task / "environment/workspace", work)
            shutil.copytree(task / "validation" / stage / "valid", work, dirs_exist_ok=True)
            env = os.environ.copy()
            if previous:
                env["D5_PREVIOUS"] = str(task / "validation" / previous / "valid")
            target = work / rel
            for changed in (False, True):
                if changed:
                    data = target.read_text()
                    self.assertIn(before, data)
                    target.write_text(data.replace(before, after, 1))
                run = subprocess.run(
                    [sys.executable, "-I", task / "steps" / stage / "tests/verify.py"],
                    env=env, cwd=work, capture_output=True, text=True, timeout=60,
                )
                self.assertEqual(run.stderr, "")
                self.assertEqual(run.returncode, int(changed), run.stdout)
                self.assertIs(json.loads(run.stdout)[key], not changed)

    def test_schema_type(self):
        self.probe(33, "revision", None, "spec/openapi.json",
                   '"type": "integer", "minimum": 1, "maximum": 20',
                   '"type": "boolean", "minimum": 1, "maximum": 20', "spec/openapi.json")

    def test_published_migration_comment(self):
        rel = "db/migrations/001_init.sql"
        self.probe(34, "revision", "initial", rel, "CREATE TABLE",
                   "-- republished\nCREATE TABLE", "history/" + rel)

    def test_joint_disable(self):
        self.probe(35, "hotfix", "rollout", "engine/evaluator.py",
                   "blocked = set(force_disable or ())",
                   "blocked = set(force_disable or ())\n        if len(blocked) > 1: blocked.clear()",
                   "engine/evaluator.py")

    def test_lost_receipt(self):
        self.probe(33, "compat", None, "client/partner.py",
                   "except TimeoutError:", "except ValueError:", "transition")

    def test_rounding_drift(self):
        self.probe(34, "close", "revision", "billing/close.py",
                   "total*(n+qty)//units-total*n//units", "total*qty//units", "transition")

    def test_premature_fallback(self):
        self.probe(35, "reconcile", "hotfix", "engine/fleet.py",
                   'if plan=="none"', 'if plan in ("none","apply_hotfix")', "transition")
