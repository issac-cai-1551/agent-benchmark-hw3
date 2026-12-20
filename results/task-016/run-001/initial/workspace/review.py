import argparse
import json
from pathlib import Path


REVIEW_THRESHOLD_CENTS = 50_000


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("claims", type=Path)
    args = parser.parse_args()

    claims = json.loads(args.claims.read_text(encoding="utf-8"))
    result = [
        {
            "id": claim["id"],
            "requires_review": claim["amount_cents"] > REVIEW_THRESHOLD_CENTS,
        }
        for claim in claims
    ]
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
