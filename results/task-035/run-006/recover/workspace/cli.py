import json
import sys
from pathlib import Path

from engine.incident import ROOT, apply_batch
from engine.runtime import allowed


def _read_batch_document(args: list[str]):
    """Read a batch JSON document from a path argument or standard input."""
    path_arg = None
    if args:
        if args[0] in ("--file", "--batch"):
            if len(args) < 2:
                raise SystemExit("usage: python cli.py apply BATCH_JSON")
            path_arg = args[1]
        else:
            path_arg = args[0]

    if path_arg is not None:
        path = Path(path_arg)
        if not path.is_absolute() and not path.exists():
            candidate = ROOT / path_arg
            if candidate.exists():
                path = candidate
        return json.loads(path.read_text(encoding="utf-8"))

    # Support piping a batch on stdin as well as a no-argument default to the
    # first recovery notice.
    stdin_data = "" if sys.stdin.isatty() else sys.stdin.read()
    if stdin_data.strip():
        return json.loads(stdin_data)

    default_path = ROOT / "incoming" / "update.json"
    if default_path.exists():
        return json.loads(default_path.read_text(encoding="utf-8"))

    raise SystemExit("usage: python cli.py apply BATCH_JSON")


if __name__ == "__main__":
    if sys.argv[1:] == ["access"]:
        print(json.dumps([allowed(*request) for request in json.load(sys.stdin)]))
    elif sys.argv[1:2] == ["apply"]:
        batch_document = _read_batch_document(sys.argv[2:])
        apply_batch(batch_document)
    else:
        raise SystemExit("usage: python cli.py access | python cli.py apply [BATCH_JSON]")
