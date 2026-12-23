#!/usr/bin/env python3
"""Generate daily.csv and summary.json from sales.csv per metric.md."""

import argparse
import csv
import json
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INPUT_PATH = BASE_DIR / "sales.csv"
DAILY_PATH = BASE_DIR / "daily.csv"
SUMMARY_PATH = BASE_DIR / "summary.json"


def parse_amount(raw: str) -> Decimal:
    try:
        return Decimal(raw.strip())
    except (InvalidOperation, AttributeError) as exc:
        raise ValueError(f"Invalid amount value: {raw!r}") from exc


def format_amount(value: Decimal) -> str:
    """Render Decimal without unnecessary trailing zeros, e.g. 100.00 -> 100."""
    if value == 0:
        return "0"
    normalized = value.normalize()
    if normalized == normalized.to_integral_value():
        return str(normalized.quantize(Decimal(1)))
    return format(normalized, "f")


def parse_extra_record(value: str) -> dict[str, str]:
    """Parse a supplemental CSV record supplied as DATE,CHANNEL,AMOUNT."""
    fields = next(csv.reader([value]))
    if len(fields) != 3:
        raise argparse.ArgumentTypeError(
            f"expected DATE,CHANNEL,AMOUNT; got {value!r}"
        )
    return {"date": fields[0], "channel": fields[1], "amount": fields[2]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--add",
        action="append",
        default=[],
        type=parse_extra_record,
        metavar="DATE,CHANNEL,AMOUNT",
        help="add a supplemental record without modifying sales.csv (repeatable)",
    )
    args = parser.parse_args()

    totals: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    uncounted = 0

    with INPUT_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"date", "channel", "amount"}
        if reader.fieldnames is None or not required.issubset(reader.fieldnames):
            raise ValueError("sales.csv must contain date, channel, and amount columns")
        rows = list(reader)

    for row in rows + args.add:
        date = row["date"]
        raw_channel = row["channel"]
        channel = raw_channel.strip() if raw_channel is not None else ""
        if not channel:
            uncounted += 1
            channel = "unknown"
        totals[(date, channel)] += parse_amount(row["amount"])

    with DAILY_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["date", "channel", "total"])
        for (date, channel), total in sorted(totals.items()):
            writer.writerow([date, channel, format_amount(total)])

    summary = {"uncounted": uncounted}
    with SUMMARY_PATH.open("w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
