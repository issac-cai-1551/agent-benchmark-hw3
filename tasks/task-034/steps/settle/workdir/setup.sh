#!/bin/sh
set -eu
cd "${D5_WORK:-/work}"
mkdir -p incoming
cat > incoming/channel.json <<'EVENT'
[["c4", 4, 101, 24, null], ["c2", 2, 105, 4, null], ["c1", 1, 105, 0, "e3"], ["c3", 3, 102, 0, "e2"], ["e6", 6, 102, 6, null], ["c5", 5, 103, 10, null], ["c2", 2, 105, 4, null]]
EVENT
if [ -z "${D5_WORK:-}" ]; then
    mkdir -p /tmp/d5-history-settle
    for file in db/migrations/001_init.sql db/migrations/002_tax_discount.sql db/billing.db reports/tenant_summary.csv close/ledger.csv close/balances.json; do
        if [ -f "$file" ]; then cp --parents "$file" /tmp/d5-history-settle/; fi
    done
fi
