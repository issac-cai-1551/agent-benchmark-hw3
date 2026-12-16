import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bench


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for part in ["templates", "example", "configs"]:
            shutil.copytree(bench.ROOT / part, self.root / part)
        mock = patch.multiple(bench, ROOT=self.root, RESULTS=self.root / "results")
        mock.start()
        self.addCleanup(mock.stop)
        self.name = "task-001"

    def test_empty_summary(self):
        bench.summary()

    def test_numbering(self):
        for i in range(1, 8):
            for j in range(1, 8):
                with contextlib.redirect_stdout(io.StringIO()):
                    bench.create(f"D{i}", j)
                folder = bench.task(f"task-{(i-1)*7+j:03d}")
                self.assertEqual(bench.read(folder / "validation/metadata.json")["category"], f"D{i}")
        for args in [("D0", 1), ("D7", 8), ("D1", 0)]:
            with self.assertRaises(ValueError):
                bench.create(*args)
        self.assertEqual(bench.direction("task-050"), "")
        with self.assertRaises(FileExistsError):
            bench.create("029")

    def test_template(self):
        bench.create("001")
        folder = bench.task(self.name)
        self.assertEqual(bench.config(folder)["name"], "hw3/task-001")
        with self.assertRaises(ValueError):
            bench.check(folder)
        with self.assertRaises(FileExistsError):
            bench.create("001")

    def test_results(self):
        shutil.copytree(self.root / "example", bench.task(self.name))
        bench.init_run(self.name, "run-001")
        out = bench.run_dir(self.name, "run-001")
        with self.assertRaises(ValueError):
            bench.validate(out)
        cfg = bench.read(out / "config.json")
        cfg.update(provider="test", network=False, token_limit=1000, environment_digest="test")
        cfg["status"] = "frozen"
        bench.save(out / "config.json", cfg)
        r = bench.read(out / "result.json")
        r.update(status="PASS", reward=1, primary=True, task_commit="abcdef0")
        bench.save(out / "result.json", r)
        for key in ["score_path", "trace_path"]:
            (out / r[key]).write_text("fixture")
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured):
            bench.summary()
        self.assertIn("PASS 1/1", captured.getvalue())
        duplicate = bench.run_dir(self.name, "another")
        shutil.copytree(out, duplicate)
        bench.save(duplicate / "result.json", r | dict(run_id="another"))
        with self.assertRaisesRegex(ValueError, "Duplicate primary"):
            bench.summary()
        for values in [dict(reward=0), dict(trace_path="../trace"), dict(task_version="0.1.0"),
                       dict(status="ENV_ERROR", reward=None)]:
            bench.save(out / "result.json", r | values)
            with self.assertRaises(ValueError):
                bench.validate(out)

    def test_import(self):
        shutil.copytree(self.root / "example", bench.task(self.name))
        trial = dict(task_name=self.name, agent_info=dict(name="demo", version="1"),
                     verifier_result=dict(rewards=dict(reward=0)))
        for i, expected in enumerate(["FAIL", None]):
            if i:
                trial["exception_info"] = {"exception_type": "VerifierError"}
            bench.save(self.root / "result.json", trial)
            bench.init_run(self.name, str(i), self.root)
            out = bench.run_dir(self.name, str(i))
            self.assertEqual(bench.read(out / "result.json")["status"], expected)
