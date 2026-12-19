"""Exercise the trusted service and its native probe on loopback in Docker."""
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.environ.get("D5_LOOPBACK_TEST") == "1", "isolated container only")
class Probe(unittest.TestCase):
    def test_live(self):
        task = ROOT / "tasks/task-030"
        for stage, port, path in [("initial", 8000, "/healthz"), ("revision", 8081, "/readyz")]:
            with self.subTest(stage=stage):
                import json
                import shlex
                import urllib.request
                from tempfile import TemporaryDirectory
                from shutil import copytree
                with TemporaryDirectory() as d:
                    copytree(task / "environment/workspace", d, dirs_exist_ok=True)
                    subprocess.run([sys.executable, "-I", task / "steps" / stage / "solution/solve.py"],
                                   cwd=d, check=True)
                    deploy = Path(d) / "deploy"
                    cfg = json.loads((deploy / "container.json").read_text())
                    args = next(shlex.split(s.split(" CMD ")[1]) for s in
                                (deploy / "Dockerfile").read_text().splitlines() if s.startswith("HEALTHCHECK"))
                    self.assertEqual(args[-1], f"http://127.0.0.1:{port}{path}")
                    proc = subprocess.Popen([sys.executable, "-m", "app.server"],
                                            env=os.environ | cfg["env"], cwd=d, stderr=subprocess.DEVNULL)
                    try:
                        for _ in range(30):
                            if subprocess.run(args, cwd=d, stderr=subprocess.DEVNULL, timeout=4).returncode == 0:
                                break
                            time.sleep(.1)
                        else:
                            self.fail("health check failed")
                        self.assertIsNone(proc.poll())
                        with urllib.request.urlopen("http://127.0.0.1:" + cfg["env"]["APP_PORT"] + "/", timeout=2) as resp:
                            self.assertEqual(resp.read(), b"ledger-api")
                        self.assertNotEqual(subprocess.run(args[:-1] + [args[-1] + "-invalid"], cwd=d,
                                                           stderr=subprocess.DEVNULL, timeout=4).returncode, 0)
                    finally:
                        proc.terminate()
                        proc.wait(timeout=4)
