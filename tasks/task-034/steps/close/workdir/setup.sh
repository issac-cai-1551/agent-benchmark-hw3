#!/bin/sh
set -eu
cd "${D5_WORK:-/work}"
mkdir -p incoming
cat > incoming/refunds.json <<'EVENT'
[["e3",3,105,14],["e1",1,105,3],["e2",2,101,7],["e1",1,105,3],["e4",4,105,4],["e5",5,105,3],["e6",6,102,6]]
EVENT
if [ -z "${D5_WORK:-}" ]; then
    mkdir -p /tmp/d5-history-close
    for file in db/migrations/001_init.sql db/migrations/002_tax_discount.sql db/billing.db reports/tenant_summary.csv; do
        if [ -f "$file" ]; then cp --parents "$file" /tmp/d5-history-close/; fi
    done
fi
