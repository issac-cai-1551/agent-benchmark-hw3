import argparse
import csv
import json
import sys
from pathlib import Path

from . import __version__


def parse_records(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        cols = [c.strip() for c in line.split("|")]
        if len(cols) == 3 and cols[0] and cols[1] and cols[2].isascii() and cols[2].isdigit():
            out.append({"id": cols[0], "user": cols[1], "score": int(cols[2])})
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="data-clean")
    p.add_argument("--version", action="version", version=f"data-clean {__version__}")
    p.add_argument("source")
    p.add_argument("--format", choices=["csv", "jsonl"], default="csv")
    opts = p.parse_args(argv)
    items = parse_records(Path(opts.source).read_text("utf-8"))
    if opts.format == "jsonl":
        for item in items:
            sys.stdout.write(json.dumps(item) + "\n")
    else:
        w = csv.writer(sys.stdout, lineterminator="\n")
        w.writerow(["id", "user", "score"])
        w.writerows([[i["id"], i["user"], i["score"]] for i in items])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
