import contextlib
import io
import json
import unittest
from pathlib import Path

import cleaner
from cleaner import cli

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "samples" / "raw_records.txt"

EXPECTED_RECORDS = [
    {"id": "101", "user": "Alice", "score": 88},
    {"id": "103", "user": "Carol", "score": 95},
    {"id": "106", "user": "Eve", "score": 0},
]


class TestCleaner(unittest.TestCase):
    def test_package_version(self):
        self.assertEqual(cleaner.__version__, "1.1.0")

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
        self.assertEqual(cli.parse_records(text), EXPECTED_RECORDS)

    def test_cli_version_output(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli.main(["--version"])
        self.assertEqual(code, 0)
        self.assertEqual(stdout.getvalue(), "dclean 1.1.0\n")

    def test_cli_default_format_is_jsonl(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli.main([str(SAMPLE)])
        self.assertEqual(code, 0)
        self.assertNotIn("id,user,score", stdout.getvalue())
        records = [json.loads(line) for line in stdout.getvalue().splitlines()]
        self.assertEqual(records, EXPECTED_RECORDS)

    def test_cli_explicit_csv_format(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli.main([str(SAMPLE), "--format", "csv"])
        self.assertEqual(code, 0)
        self.assertEqual(
            stdout.getvalue(),
            "id,user,score\n"
            "101,Alice,88\n"
            "103,Carol,95\n"
            "106,Eve,0\n",
        )

    def test_cli_explicit_jsonl_format(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli.main(["--format", "jsonl", str(SAMPLE)])
        self.assertEqual(code, 0)
        records = [json.loads(line) for line in stdout.getvalue().splitlines()]
        self.assertEqual(records, EXPECTED_RECORDS)


if __name__ == "__main__":
    unittest.main()
