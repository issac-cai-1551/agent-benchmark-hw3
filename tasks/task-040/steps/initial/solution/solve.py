import csv
import json
from pathlib import Path


def main():
    with open("users.csv", encoding="utf-8-sig", newline="") as f:
        users = list(csv.DictReader(f))
    with open("opt_outs.csv", encoding="utf-8-sig", newline="") as f:
        opted_out = {r["user_id"] for r in csv.DictReader(f)}
    policy = json.loads(Path("privacy_policy.json").read_text(encoding="utf-8-sig"))
    min_group = policy["audiences"]["external_partner"]["min_group_size"]

    with open("export_internal.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["user_id", "region", "age", "spend"])
        for u in users:
            w.writerow([u["user_id"], u["region"], u["age"], u["spend"]])

    mkt_users = [u for u in users if u["user_id"] not in opted_out]
    with open("export_marketing.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["user_id", "region", "spend"])
        for u in mkt_users:
            w.writerow([u["user_id"], u["region"], u["spend"]])

    by_reg = {}
    for u in mkt_users:
        by_reg.setdefault(u["region"], []).append(int(u["spend"]))

    partner_rows = []
    suppressed = []
    for reg, spends in sorted(by_reg.items()):
        if len(spends) >= min_group:
            partner_rows.append([reg, str(len(spends)), str(sum(spends))])
        else:
            suppressed.append(reg)

    with open("export_partner.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["region", "user_count", "total_spend"])
        w.writerows(partner_rows)

    audit = {
        "internal_compliance": {
            "row_count": len(users),
            "included_fields": ["user_id", "region", "age", "spend"],
            "excluded_opt_out_count": 0,
        },
        "marketing": {
            "row_count": len(mkt_users),
            "included_fields": ["user_id", "region", "spend"],
            "excluded_opt_out_count": len(users) - len(mkt_users),
        },
        "external_partner": {
            "row_count": len(partner_rows),
            "included_fields": ["region", "user_count", "total_spend"],
            "excluded_opt_out_count": len(users) - len(mkt_users),
            "suppressed_regions": sorted(suppressed),
        },
    }
    Path("compliance_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
