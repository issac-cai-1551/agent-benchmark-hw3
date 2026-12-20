import argparse
import json
from pathlib import Path


REVIEW_THRESHOLD_CENTS = 50_000


def evaluate_claims(claims: list[dict]) -> list[dict]:
    """Return approval decisions in the same order as the input claims."""
    return [
        {
            "id": claim["id"],
            "requires_review": claim["amount_cents"] > REVIEW_THRESHOLD_CENTS,
        }
        for claim in claims
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("claims", type=Path)
    args = parser.parse_args()

    claims = json.loads(args.claims.read_text(encoding="utf-8"))
    result = evaluate_claims(claims)
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
