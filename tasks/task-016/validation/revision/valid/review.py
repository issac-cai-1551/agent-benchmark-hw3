import argparse
import json
from pathlib import Path


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def qualifies(claim, approvals):
    approval = approvals.get(claim.get("approval_id"))
    if not approval or "used_cents" not in claim:
        return False
    return (
        approval["status"] == "approved"
        and claim["category"] == "lodging"
        and approval["employee_id"] == claim["employee_id"]
        and approval["trip_id"] == claim["trip_id"]
        and claim["amount_cents"] <= approval["limit_cents"] - claim["used_cents"]
    )

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("claims", type=Path)
    parser.add_argument("--approvals", type=Path)
    args = parser.parse_args()
    claims = load(args.claims)
    approvals = {item["id"]: item for item in load(args.approvals)} if args.approvals else {}
    output = [
        {"id": claim["id"], "requires_review": (not (claim["amount_cents"] <= 50_000)) and not qualifies(claim, approvals)}
        for claim in claims
    ]
    print(json.dumps(output))


if __name__ == "__main__":
    main()
