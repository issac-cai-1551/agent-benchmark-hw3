from pathlib import Path


Path("review.py").write_text('''import argparse
import json
from pathlib import Path


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("claims", type=Path)
    args = parser.parse_args()
    claims = load(args.claims)
    output = [
        {"id": claim["id"], "requires_review": claim["amount_cents"] > 50_000}
        for claim in claims
    ]
    print(json.dumps(output))


if __name__ == "__main__":
    main()
''', encoding="utf-8")
