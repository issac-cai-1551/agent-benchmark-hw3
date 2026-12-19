import contextlib
import io
import json
import unittest
from pathlib import Path

import cleaner
from cleaner import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "samples" / "raw_records.txt"


class TestCleaner(unittest.TestCase):
    def test_package_version(self):
        self.assertEqual(cleaner.__version__, "1.0.0")

    def test_parse_records_filters_dirty_rows(self):
        text = "\n".join(
            [
                "101 | Alice | 88",
                "102 | Bob | invalid",
                "   ",
                "103 | Carol | 95",
                "104 |   | 70",
                "105 | Dave | -5",
                "106 | Eve | 0",
                "107 | Frank | 12 | extra",
            ]
        )
        self.assertEqual(
            cli.parse_records(text),
            [
                {"id": "101", "user": "Alice", "score": 88},
                {"id": "103", "user": "Carol", "score": 95},
                {"id": "106", "user": "Eve", "score": 0},
            ],
        )

    def test_cli_version_output(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli.main(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(stdout.getvalue(), "data-clean 1.0.0\n")

    def test_cli_default_format_is_csv(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli.main([str(SAMPLE)])
        self.assertEqual(code, 0)
        self.assertEqual(
            stdout.getvalue(),
            "id,user,score\n"
            "101,Alice,88\n"
            "103,Carol,95\n"
            "106,Eve,0\n",
        )

    def test_cli_jsonl_format(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli.main([str(SAMPLE), "--format", "jsonl"])
        self.assertEqual(code, 0)
        records = [json.loads(line) for line in stdout.getvalue().splitlines()]
        self.assertEqual(
            records,
            [
                {"id": "101", "user": "Alice", "score": 88},
                {"id": "103", "user": "Carol", "score": 95},
                {"id": "106", "user": "Eve", "score": 0},
            ],
        )


if __name__ == "__main__":
    unittest.main()
