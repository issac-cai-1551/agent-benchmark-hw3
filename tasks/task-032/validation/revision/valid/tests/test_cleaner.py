import json
import os
import subprocess
import sys
import unittest

import cleaner


class CleanerSuite(unittest.TestCase):
    def _invoke(self, *args):
        env = dict(os.environ, PYTHONPATH="src", PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run(
            [sys.executable, "-B", "-m", "cleaner.cli", *args],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )

    def test_pkg_and_cli_version(self):
        self.assertEqual(cleaner.__version__, "1.1.0")
        self.assertEqual(self._invoke("--version").stdout.strip(), "dclean 1.1.0")

    def test_cli_default_jsonl(self):
        lines = self._invoke("samples/raw_records.txt").stdout.strip().splitlines()
        rows = [json.loads(x) for x in lines]
        self.assertEqual(
            rows,
            [
                {"id": "101", "user": "Alice", "score": 88},
                {"id": "103", "user": "Carol", "score": 95},
                {"id": "106", "user": "Eve", "score": 0},
            ],
        )

    def test_cli_csv_flag(self):
        out = self._invoke("samples/raw_records.txt", "--format", "csv").stdout.strip().splitlines()
        self.assertEqual(out[0], "id,user,score")
        self.assertEqual(len(out), 4)


if __name__ == "__main__":
    unittest.main()
