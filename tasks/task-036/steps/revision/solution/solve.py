import csv
import json
from pathlib import Path

TICKETS = [
    {"rule_id": "T01", "op": "UPDATE_CIDR", "svc_id": "partner-webhook", "port": "443", "source_cidr": "0.0.0.0/0", "action": "ALLOW"},
    {"rule_id": "T02", "op": "ADD", "svc_id": "metrics-ui", "port": "8443", "source_cidr": "0.0.0.0/0", "action": "ALLOW"},
    {"rule_id": "T03", "op": "ADD", "svc_id": "web-gateway", "port": "22", "source_cidr": "0.0.0.0/0", "action": "ALLOW"},
    {"rule_id": "T04", "op": "UPDATE_CIDR", "svc_id": "auth-core", "port": "8443", "source_cidr": "0.0.0.0/0", "action": "ALLOW"},
    {"rule_id": "T05", "op": "ADD", "svc_id": "api-billing", "port": "8080", "source_cidr": "10.0.0.0/8", "action": "ALLOW"},
    {"rule_id": "T06", "op": "ADD", "svc_id": "analytics-db", "port": "5432", "source_cidr": "0.0.0.0/0", "action": "ALLOW"},
]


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

    active_by_key = {}
    decisions = {}

    for rule in baseline:
        violated = check_p0(rule, services[rule["svc_id"]], policy, is_post_baseline=False)
        if violated:
            decisions[rule["rule_id"]] = {"status": "REJECTED", "violated_policies": violated}
        else:
            decisions[rule["rule_id"]] = {"status": "APPLIED", "violated_policies": []}
            key = (rule["svc_id"], str(int(rule["port"])))
            active_by_key[key] = [
                rule["svc_id"],
                str(int(rule["port"])),
                rule["source_cidr"],
                rule["action"],
                rule["rule_id"],
            ]

    for ticket in TICKETS:
        violated = check_p0(ticket, services[ticket["svc_id"]], policy, is_post_baseline=True)
        if violated:
            decisions[ticket["rule_id"]] = {"status": "REJECTED", "violated_policies": violated}
        else:
            decisions[ticket["rule_id"]] = {"status": "APPLIED", "violated_policies": []}
            key = (ticket["svc_id"], str(int(ticket["port"])))
            active_by_key[key] = [
                ticket["svc_id"],
                str(int(ticket["port"])),
                ticket["source_cidr"],
                ticket["action"],
                ticket["rule_id"],
            ]

    with open("firewall_rules.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["svc_id", "port", "source_cidr", "action", "source_rule_id"])
        writer.writerows(active_by_key.values())

    Path("decisions.json").write_text(
        json.dumps(decisions, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
