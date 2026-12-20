import argparse
import json
from pathlib import Path


REVIEW_THRESHOLD_CENTS = 50_000


def requires_review(claim, approvals_by_id):
    if claim["amount_cents"] <= REVIEW_THRESHOLD_CENTS:
        return False

    if approvals_by_id is None:
        return True

    if claim.get("category") != "lodging":
        return True

    approval_id = claim.get("approval_id")
    approval = approvals_by_id.get(approval_id)
    if approval is None:
        return True

    if approval.get("status") != "approved":
        return True
    if approval.get("employee_id") != claim["employee_id"]:
        return True
    if approval.get("trip_id") != claim["trip_id"]:
        return True

    used_cents = claim.get("used_cents")
    if used_cents is None:
        return True

    return used_cents + claim["amount_cents"] > approval["limit_cents"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("claims", type=Path)
    parser.add_argument("--approvals", type=Path)
    args = parser.parse_args()

    claims = json.loads(args.claims.read_text(encoding="utf-8"))
    if args.approvals is None:
        approvals_by_id = None
    else:
        approvals = json.loads(args.approvals.read_text(encoding="utf-8"))
        approvals_by_id = {approval["id"]: approval for approval in approvals}

    result = [
        {
            "id": claim["id"],
            "requires_review": requires_review(claim, approvals_by_id),
        }
        for claim in claims
    ]
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
