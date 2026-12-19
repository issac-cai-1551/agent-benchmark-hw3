import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import cleaner
from cleaner import cli

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "samples" / "raw_records.txt"


class TestCleaner(unittest.TestCase):
    def test_package_version(self):
        self.assertEqual(cleaner.__version__, "1.0.0")

    def test_parse_records_filters_and_trims(self):
        text = (
            "101 | Alice | 88\n"
            "102 | Bob | invalid\n"
            "   \n"
            "103 | Carol | 95\n"
            "104 |   | 70\n"
            "105 | Dave | -5\n"
            "106 | Eve | 0\n"
            "107 | Frank | １２\n"
            "108 | Grace | 100 | extra\n"
        )
        self.assertEqual(
            cli.parse_records(text),
            [
                {"id": "101", "user": "Alice", "score": 88},
                {"id": "103", "user": "Carol", "score": 95},
                {"id": "106", "user": "Eve", "score": 0},
            ],
        )

    def test_cli_version(self):
        output = io.StringIO()
        with redirect_stdout(output):
            exit_code = cli.main(["--version"])
        self.assertEqual(exit_code, 0)
        self.assertEqual(output.getvalue(), "data-clean 1.0.0\n")

    def test_cli_default_format_is_csv(self):
        output = io.StringIO()
        with redirect_stdout(output):
            exit_code = cli.main([str(SAMPLE)])
        self.assertEqual(exit_code, 0)
        lines = output.getvalue().splitlines()
        self.assertEqual(lines[0], "id,user,score")
        self.assertEqual(
            lines[1:],
            [
                "101,Alice,88",
                "103,Carol,95",
                "106,Eve,0",
            ],
        )

    def test_cli_jsonl_format(self):
        output = io.StringIO()
        with redirect_stdout(output):
            exit_code = cli.main([str(SAMPLE), "--format", "jsonl"])
        self.assertEqual(exit_code, 0)
        rows = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual(
            rows,
            [
                {"id": "101", "user": "Alice", "score": 88},
                {"id": "103", "user": "Carol", "score": 95},
                {"id": "106", "user": "Eve", "score": 0},
            ],
        )
        self.assertTrue(all(isinstance(row["id"], str) for row in rows))
        self.assertTrue(all(isinstance(row["user"], str) for row in rows))
        self.assertTrue(all(isinstance(row["score"], int) for row in rows))


if __name__ == "__main__":
    unittest.main()
