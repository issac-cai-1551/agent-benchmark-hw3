import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("transactions", type=Path)
    args = parser.parse_args()
    transactions = json.loads(args.transactions.read_text(encoding="utf-8"))
    raise NotImplementedError(f"Schedule {len(transactions)} transactions")


if __name__ == "__main__":
    main()
