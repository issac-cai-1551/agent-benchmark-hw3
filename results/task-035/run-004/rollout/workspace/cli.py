import json
import sys
from engine.runtime import allowed

if __name__ == "__main__":
    if sys.argv[1:] == ["access"]:
        print(json.dumps([allowed(*request) for request in json.load(sys.stdin)]))
    else:
        raise SystemExit("usage: python cli.py access")
