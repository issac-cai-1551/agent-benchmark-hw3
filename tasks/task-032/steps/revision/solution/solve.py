import hashlib
import json
from pathlib import Path

VERSION = "1.1.0"
CLI_NAME = "dclean"
DEFAULT_FMT = "jsonl"

Path("src/cleaner/__init__.py").write_text(
    f'"""Record cleaning CLI package."""\n\n__version__ = "{VERSION}"\n',
    encoding="utf-8",
    newline="\n",
)

cli_code = f'''"""Command-line interface for cleaner."""
import argparse
import csv
import json
import sys
from pathlib import Path

from cleaner import __version__


def parse_records(text: str) -> list[dict]:
    records = []
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped:
            continue
        parts = stripped.split("|")
        if len(parts) != 3:
            continue
        rec_id, user, score_str = (p.strip() for p in parts)
        if not rec_id or not user:
            continue
        if not (score_str.isascii() and score_str.isdigit()):
            continue
        records.append({{"id": rec_id, "user": user, "score": int(score_str)}})
    return records


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    if "--version" in args:
        print(f"{CLI_NAME} {{__version__}}")
        return 0
    parser = argparse.ArgumentParser(prog="{CLI_NAME}")
    parser.add_argument("input_path")
    parser.add_argument("--format", choices=("csv", "jsonl"), default="{DEFAULT_FMT}")
    ns = parser.parse_args(args)
    rows = parse_records(Path(ns.input_path).read_text("utf-8"))
    if ns.format == "csv":
        writer = csv.writer(sys.stdout, lineterminator="\\n")
        writer.writerow(["id", "user", "score"])
        for r in rows:
            writer.writerow([r["id"], r["user"], r["score"]])
    else:
        for r in rows:
            print(json.dumps(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''
Path("src/cleaner/cli.py").write_text(cli_code, encoding="utf-8", newline="\n")

test_code = f'''import io
import json
import unittest
from contextlib import redirect_stdout

import cleaner
from cleaner import cli


class TestCleaner(unittest.TestCase):
    def test_version(self):
        self.assertEqual(cleaner.__version__, "{VERSION}")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["--version"])
        self.assertEqual(rc, 0)
        self.assertEqual(buf.getvalue().strip(), "{CLI_NAME} {VERSION}")

    def test_default_format_on_samples(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["samples/raw_records.txt"])
        self.assertEqual(rc, 0)
        items = [json.loads(line) for line in buf.getvalue().strip().splitlines()]
        self.assertEqual(
            items,
            [
                {{"id": "101", "user": "Alice", "score": 88}},
                {{"id": "103", "user": "Carol", "score": 95}},
                {{"id": "106", "user": "Eve", "score": 0}},
            ],
        )

    def test_explicit_csv_format(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.main(["samples/raw_records.txt", "--format", "csv"])
        self.assertEqual(rc, 0)
        lines = buf.getvalue().strip().splitlines()
        self.assertEqual(lines[0], "id,user,score")
        self.assertEqual(lines[1:], ["101,Alice,88", "103,Carol,95", "106,Eve,0"])


if __name__ == "__main__":
    unittest.main()
'''
Path("tests/test_cleaner.py").write_text(test_code, encoding="utf-8", newline="\n")

pyproject = f'''[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "cleaner"
version = "{VERSION}"
requires-python = ">=3.11"

[project.scripts]
{CLI_NAME} = "cleaner.cli:main"
'''
Path("pyproject.toml").write_text(pyproject, encoding="utf-8", newline="\n")

Path("ci").mkdir(exist_ok=True)
pipeline = f'''[pipeline]
package = "cleaner"
version = "{VERSION}"
cli_name = "{CLI_NAME}"

[stages.unit_test]
cmd = ["python3", "-B", "-m", "unittest", "discover", "-s", "tests"]

[stages.smoke_version]
cmd = ["python3", "-B", "-m", "cleaner.cli", "--version"]
expect_stdout = "{CLI_NAME} {VERSION}"

[stages.smoke_default]
cmd = ["python3", "-B", "-m", "cleaner.cli", "samples/raw_records.txt"]
expect_format = "{DEFAULT_FMT}"
'''
Path("ci/pipeline.toml").write_text(pipeline, encoding="utf-8", newline="\n")

files_meta = {}
for item in sorted(Path("src").rglob("*.py")):
    if "__pycache__" in item.parts:
        continue
    raw = item.read_bytes()
    files_meta[item.as_posix()] = {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "size": len(raw),
    }

Path("release").mkdir(exist_ok=True)
manifest = {
    "package": "cleaner",
    "version": VERSION,
    "cli_name": CLI_NAME,
    "entrypoint": "cleaner.cli:main",
    "default_format": DEFAULT_FMT,
    "files": files_meta,
}
Path("release/manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
