import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("claims", type=Path)
    args = parser.parse_args()
    claims = json.loads(args.claims.read_text(encoding="utf-8"))
    raise NotImplementedError(f"Review {len(claims)} claims")


if __name__ == "__main__":
    main()
