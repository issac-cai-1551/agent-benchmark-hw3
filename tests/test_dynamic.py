import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bench

TASK = bench.ROOT / "tasks/task-029"


class Dynamic(unittest.TestCase):
    def test_stale_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work"
            shutil.copytree(TASK / "environment/workspace", work)
            old = TASK / "validation/initial/valid"
            current = TASK / "validation/revision/valid"
            for item in sorted(old.iterdir()):
                with self.subTest(file=item.name):
                    shutil.copytree(current, work, dirs_exist_ok=True)
                    shutil.copy(item, work)
                    run = subprocess.run([sys.executable, "-I", TASK / "steps/revision/tests/verify.py"],
                                         cwd=work, capture_output=True, text=True)
                    self.assertEqual(run.returncode, 1)
                    self.assertEqual([k for k, v in json.loads(run.stdout).items() if not v], [item.name])

    def test_stages(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(bench, "RESULTS", Path(tmp)):
            bench.init_run("task-029", "test")
            d = Path(tmp) / "task-029/test"
            r = bench.read(d / "result.json")
            cfg = bench.read(d / "config.json")
            cfg.update(agent="test", agent_version="test", model="test", context_mode="resume")
            bench.save(d / "config.json", cfg)
            r.update(task_commit="a123456", reward=0, status="FAIL")
            for step, status in zip(r["stages"], ["PASS", "FAIL"], strict=True):
                step.update(status=status, reward=bench.VALID[status])
                (d / step["snapshot_path"]).write_text("fixture")
            for key in ["trace_path", "score_path"]:
                (d / r[key]).write_text("fixture")
            bench.save(d / "result.json", r)
            digest = bench.validate(d)[1]
            cfg["budgets"]["initial"]["max_steps"] += 5
            bench.save(d / "config.json", cfg)
            self.assertEqual(bench.validate(d)[1], digest)
            bench.save(d / "result.json", r | {"status": "PASS", "reward": 1})
            with self.assertRaises(ValueError):
                bench.validate(d)
