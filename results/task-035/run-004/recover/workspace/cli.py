import json
import sys

from engine.incident import apply_batch
from engine.runtime import allowed


def _read_batch(args):
    if not args:
        return json.load(sys.stdin)
    if len(args) == 1:
        if args[0] == "-":
            return json.load(sys.stdin)
        with open(args[0], "r", encoding="utf-8") as batch_file:
            return json.load(batch_file)
    if len(args) == 2 and args[0] in ("-f", "--file"):
        with open(args[1], "r", encoding="utf-8") as batch_file:
            return json.load(batch_file)
    raise SystemExit("usage: python cli.py access | apply [batch.json]")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["access"]:
        print(json.dumps([allowed(*request) for request in json.load(sys.stdin)]))
    elif args and args[0] == "apply":
        apply_batch(_read_batch(args[1:]))
    else:
        raise SystemExit("usage: python cli.py access | apply [batch.json]")
