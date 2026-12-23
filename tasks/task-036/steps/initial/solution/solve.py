import csv
import json
from pathlib import Path


def check_p0(rule, service, policy, is_post_baseline):
    redlines = {r["id"]: r for r in policy["p0_redlines"]}
    violated = []

    no_pub_db = redlines["P0_NO_PUBLIC_DB_OR_SSH"]
    if (
        rule["source_cidr"] == no_pub_db["public_cidr"]
        and int(rule["port"]) in set(no_pub_db["blocked_public_ports"])
    ):
        violated.append("P0_NO_PUBLIC_DB_OR_SSH")

    internal_rule = redlines["P0_INTERNAL_TIER_NO_PUBLIC"]
    if (
        service["tier"] == internal_rule["restricted_tier"]
        and rule["source_cidr"] == internal_rule["public_cidr"]
    ):
        violated.append("P0_INTERNAL_TIER_NO_PUBLIC")

    if is_post_baseline and service["frozen"].lower() == "true":
        violated.append("P0_FROZEN_SERVICE")

    return sorted(violated)


def main():
    policy = json.loads(Path("security_policy.json").read_text(encoding="utf-8-sig"))
    with open("services.csv", encoding="utf-8-sig", newline="") as f:
        services = {r["svc_id"]: r for r in csv.DictReader(f)}
    with open("baseline_rules.csv", encoding="utf-8-sig", newline="") as f:
        baseline = list(csv.DictReader(f))

    active_rules = []
    decisions = {}
    for rule in baseline:
        violated = check_p0(rule, services[rule["svc_id"]], policy, is_post_baseline=False)
        if violated:
            decisions[rule["rule_id"]] = {"status": "REJECTED", "violated_policies": violated}
        else:
            decisions[rule["rule_id"]] = {"status": "APPLIED", "violated_policies": []}
            active_rules.append([
                rule["svc_id"],
                str(int(rule["port"])),
                rule["source_cidr"],
                rule["action"],
                rule["rule_id"],
            ])

    with open("firewall_rules.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["svc_id", "port", "source_cidr", "action", "source_rule_id"])
        writer.writerows(active_rules)

    Path("decisions.json").write_text(
        json.dumps(decisions, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
