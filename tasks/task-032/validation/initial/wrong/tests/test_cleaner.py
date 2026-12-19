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
        self.assertEqual(cleaner.__version__, "1.0.0")
        self.assertEqual(self._invoke("--version").stdout.strip(), "data-clean 1.0.0")

    def test_cli_default_csv(self):
        out = self._invoke("samples/raw_records.txt").stdout.strip().splitlines()
        self.assertEqual(out, ["id,user,score", "101,Alice,88", "103,Carol,95", "106,Eve,0"])

    def test_cli_jsonl_flag(self):
        out = self._invoke("samples/raw_records.txt", "--format", "jsonl").stdout.strip().splitlines()
        self.assertEqual(len(out), 3)


if __name__ == "__main__":
    unittest.main()
