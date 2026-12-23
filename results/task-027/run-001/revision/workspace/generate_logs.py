#!/usr/bin/env python3
"""Generate local.csv and report.json from events.csv per policy.md.

Optional supplemental events are merged from supplemental_events.csv so that
the original input file events.csv never needs to be modified.
"""

from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
EVENTS_PATH = BASE_DIR / "events.csv"
SUPPLEMENTAL_EVENTS_PATH = BASE_DIR / "supplemental_events.csv"
POLICY_PATH = BASE_DIR / "policy.md"
LOCAL_CSV_PATH = BASE_DIR / "local.csv"
REPORT_JSON_PATH = BASE_DIR / "report.json"


def load_utc_offset_hours(policy_path: Path) -> int:
    """Read the UTC offset applied to local_time from policy.md."""
    text = policy_path.read_text(encoding="utf-8")
    match = re.search(r"UTC\s*时间加\s*(\d+)\s*小时", text)
    if match is None:
        match = re.search(r"\+\s*(\d+)\s*(?:hours?|小时)", text)
    if match is None:
        raise ValueError("Could not determine UTC offset from policy.md")
    return int(match.group(1))


def read_event_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def parse_utc_time(raw: str) -> datetime:
    raw = raw.strip()
    if raw.endswith("Z"):
        dt = datetime.fromisoformat(raw[:-1])
    else:
        dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_value(raw: str) -> Decimal:
    return Decimal(raw.strip())


def to_json_number(value: Decimal) -> int | float:
    if value == value.to_integral_value():
        return int(value)
    return float(value)


def main() -> None:
    offset_hours = load_utc_offset_hours(POLICY_PATH)

    rows: list[dict[str, str]] = []
    totals: dict[str, Decimal] = {}
    cross_day: list[str] = []
    seen_ids: set[str] = set()

    event_rows = read_event_rows(EVENTS_PATH) + read_event_rows(SUPPLEMENTAL_EVENTS_PATH)

    for row in event_rows:
        event_id = row["id"].strip()
        if event_id in seen_ids:
            raise ValueError(f"Duplicate event id: {event_id}")
        seen_ids.add(event_id)

        utc_dt = parse_utc_time(row["utc_time"])
        value = parse_value(row["value"])

        local_dt = utc_dt + timedelta(hours=offset_hours)
        local_time = local_dt.strftime("%Y-%m-%d %H:%M")
        day_shift = "yes" if local_dt.date() != utc_dt.date() else "no"

        rows.append(
            {
                "id": event_id,
                "local_time": local_time,
                "day_shift": day_shift,
            }
        )

        local_date = local_dt.strftime("%Y-%m-%d")
        totals[local_date] = totals.get(local_date, Decimal("0")) + value

        if day_shift == "yes":
            cross_day.append(event_id)

    with LOCAL_CSV_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["id", "local_time", "day_shift"],
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)

    report = {
        "totals": {
            date: to_json_number(totals[date]) for date in sorted(totals)
        },
        "cross_day": sorted(cross_day),
    }
    with REPORT_JSON_PATH.open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
