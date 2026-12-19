import json
import sys
from engine.runtime import allowed


def _read_batch(path_arg):
    if path_arg is None:
        return json.load(sys.stdin)
    with open(path_arg, "r", encoding="utf-8") as batch_file:
        return json.load(batch_file)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["access"]:
        print(json.dumps([allowed(*request) for request in json.load(sys.stdin)]))
    elif args and args[0] == "apply" and len(args) <= 2:
        from engine.incident import apply_batch

        batch = _read_batch(args[1] if len(args) == 2 else None)
        apply_batch(batch)
        raise SystemExit(0)
    else:
        raise SystemExit("usage: python cli.py access | python cli.py apply <batch.json>")
