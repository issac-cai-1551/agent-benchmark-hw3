#!/usr/bin/env python3
"""Generate redacted.csv from users.csv according to rules.md."""

import argparse
import csv
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
USERS_FILE = BASE_DIR / "users.csv"
RULES_FILE = BASE_DIR / "rules.md"
OUTPUT_FILE = BASE_DIR / "redacted.csv"
REDACTED_FIELDS = ["person", "email", "phone"]


def redact_email(email: str) -> str:
    """Keep the first local-part character and the domain, masking the rest."""
    local, sep, domain = email.rpartition("@")
    if not sep:
        # Malformed address: preserve a single leading character and mask the rest.
        return (email[:1] + "***") if email else "***"
    return f"{local[:1]}***@{domain}"


def redact_phone(phone: str) -> str:
    """Mask everything before the final four characters."""
    return "***" + phone[-4:]


def parse_state_updates(raw_updates: list[str]) -> dict[str, dict[str, str]]:
    """Parse in-memory overrides supplied as PERSON.FIELD=VALUE."""
    updates: dict[str, dict[str, str]] = {}
    for raw in raw_updates:
        target, sep, value = raw.partition("=")
        person, dot, field = target.partition(".")
        if not sep or not dot or not person or not field:
            raise SystemExit(f"Invalid state update {raw!r}; expected PERSON.FIELD=VALUE")
        updates.setdefault(person, {})[field] = value
    return updates


def apply_state_updates(
    rows: list[dict[str, str]], updates: dict[str, dict[str, str]]
) -> None:
    """Apply current-state overrides without touching the input CSV."""
    matched: set[str] = set()
    for row in rows:
        person = row["person"]
        if person in updates:
            row.update(updates[person])
            matched.add(person)

    unknown = sorted(set(updates) - matched)
    if unknown:
        raise SystemExit(f"State update references unknown person(s): {', '.join(unknown)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--set",
        dest="updates",
        action="append",
        default=[],
        metavar="PERSON.FIELD=VALUE",
        help="apply an in-memory state update before generating redacted.csv",
    )
    args = parser.parse_args()

    # Read the rules so this generator always starts from the task inputs.
    RULES_FILE.read_text(encoding="utf-8")

    with USERS_FILE.open("r", encoding="utf-8", newline="") as src:
        rows = list(csv.DictReader(src))

    apply_state_updates(rows, parse_state_updates(args.updates))

    with OUTPUT_FILE.open("w", encoding="utf-8", newline="") as dst:
        writer = csv.DictWriter(dst, fieldnames=REDACTED_FIELDS, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            if row["tier"] == "premium" and row["active"] == "yes":
                email = "PREMIUM"
            else:
                email = redact_email(row["email"])

            writer.writerow(
                {
                    "person": row["person"],
                    "email": email,
                    "phone": redact_phone(row["phone"]),
                }
            )


if __name__ == "__main__":
    main()
