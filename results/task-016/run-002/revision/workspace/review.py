import argparse
import json
from pathlib import Path


REVIEW_THRESHOLD_CENTS = 50_000


def is_lodging_exempt(claim: dict, approvals_by_id: dict[str, dict]) -> bool:
    """Return whether a lodging claim is covered by an approved pre-approval."""
    if claim["category"] != "lodging" or "used_cents" not in claim:
        return False

    approval_id = claim.get("approval_id")
    if approval_id is None:
        return False

    approval = approvals_by_id.get(approval_id)
    if approval is None:
        return False

    return (
        approval["status"] == "approved"
        and approval["employee_id"] == claim["employee_id"]
        and approval["trip_id"] == claim["trip_id"]
        and claim["used_cents"] + claim["amount_cents"] <= approval["limit_cents"]
    )


def evaluate_claims(
    claims: list[dict], approvals_by_id: dict[str, dict] | None = None
) -> list[dict]:
    """Return approval decisions in the same order as the input claims."""
    approvals = approvals_by_id or {}
    results = []

    for claim in claims:
        requires_review = claim["amount_cents"] > REVIEW_THRESHOLD_CENTS
        if requires_review and is_lodging_exempt(claim, approvals):
            requires_review = False
        results.append({"id": claim["id"], "requires_review": requires_review})

    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("claims", type=Path)
    parser.add_argument("--approvals", type=Path, default=None)
    args = parser.parse_args()

    claims = json.loads(args.claims.read_text(encoding="utf-8"))

    approvals_by_id = None
    if args.approvals is not None:
        approvals = json.loads(args.approvals.read_text(encoding="utf-8"))
        approvals_by_id = {approval["id"]: approval for approval in approvals}

    result = evaluate_claims(claims, approvals_by_id)
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
