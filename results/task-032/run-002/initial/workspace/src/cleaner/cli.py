"""Command-line interface for the cleaner package."""

from __future__ import annotations

import argparse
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
        records.append({"id": rec_id, "user": user, "score": int(score_str)})
    return records


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="data-clean")
    parser.add_argument(
        "--version",
        action="store_true",
        help="print the package version and exit",
    )
    parser.add_argument(
        "--format",
        choices=("csv", "jsonl"),
        default="csv",
        help="output format (default: csv)",
    )
    parser.add_argument(
        "input_file",
        nargs="?",
        help="path to the UTF-8 input file",
    )
    return parser


def main(argv=None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(f"data-clean {__version__}")
        return 0

    if args.input_file is None:
        parser.print_usage(sys.stderr)
        print("data-clean: error: an input file path is required", file=sys.stderr)
        return 2

    rows = parse_records(Path(args.input_file).read_text("utf-8"))

    if args.format == "jsonl":
        for row in rows:
            print(json.dumps(row, ensure_ascii=False))
    else:
        print("id,user,score")
        for row in rows:
            print(f"{row['id']},{row['user']},{row['score']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
