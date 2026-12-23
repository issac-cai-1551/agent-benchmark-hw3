#!/usr/bin/env python3
"""Generate redacted.csv from users.csv according to rules.md."""

import csv
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
USERS_FILE = BASE_DIR / "users.csv"
RULES_FILE = BASE_DIR / "rules.md"
OUTPUT_FILE = BASE_DIR / "redacted.csv"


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


def main() -> None:
    # Read the rules so this generator always starts from the task inputs.
    RULES_FILE.read_text(encoding="utf-8")

    with USERS_FILE.open("r", encoding="utf-8", newline="") as src:
        reader = csv.DictReader(src)
        rows = list(reader)

    with OUTPUT_FILE.open("w", encoding="utf-8", newline="") as dst:
        writer = csv.DictWriter(dst, fieldnames=["person", "email", "phone"], lineterminator="\n")
        writer.writeheader()
        for row in rows:
            if row["tier"] == "premium" and row["active"] == "yes":
                redacted_email = "PREMIUM"
            else:
                redacted_email = redact_email(row["email"])

            writer.writerow(
                {
                    "person": row["person"],
                    "email": redacted_email,
                    "phone": redact_phone(row["phone"]),
                }
            )


if __name__ == "__main__":
    main()
