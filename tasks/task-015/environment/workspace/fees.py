import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bookings", type=Path)
    args = parser.parse_args()
    records = json.loads(args.bookings.read_text(encoding="utf-8"))
    raise NotImplementedError(f"Calculate fees for {len(records)} records")


if __name__ == "__main__":
    main()
