"""Command-line interface for cleaner (draft skeleton)."""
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


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    if args == ["--version"]:
        print(f"cleaner-dev {__version__}")
        return 0
    if not args:
        return 2
    rows = parse_records(Path(args[0]).read_text("utf-8"))
    print(len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
