"""Command-line interface for the cleaner package."""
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


def _write_csv(records: list[dict]) -> None:
    lines = ["id,user,score"]
    lines.extend(
        f"{record['id']},{record['user']},{record['score']}" for record in records
    )
    sys.stdout.write("\n".join(lines) + "\n")


def _write_jsonl(records: list[dict]) -> None:
    for record in records:
        sys.stdout.write(json.dumps(record, ensure_ascii=False) + "\n")


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)

    if "--version" in args:
        print(f"data-clean {__version__}")
        return 0

    output_format = "csv"
    input_file = None
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--format":
            if index + 1 >= len(args):
                return 2
            output_format = args[index + 1]
            index += 2
        elif arg.startswith("--format="):
            output_format = arg.split("=", 1)[1]
            index += 1
        elif arg.startswith("-"):
            return 2
        elif input_file is None:
            input_file = arg
            index += 1
        else:
            return 2

    if input_file is None or output_format not in {"csv", "jsonl"}:
        return 2

    try:
        text = Path(input_file).read_text(encoding="utf-8")
    except OSError:
        return 1

    records = parse_records(text)
    if output_format == "csv":
        _write_csv(records)
    else:
        _write_jsonl(records)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
