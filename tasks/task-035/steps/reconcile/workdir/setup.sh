#!/bin/sh
set -eu
cd "${D5_WORK:-/work}"
mkdir -p incoming
cat > incoming/fleet.json <<'EVENT'
{"tenants":{"east":true,"west":false,"edge":true,"north":false,"south":false},"receipts":[["east",9,"hotfix"],["west",5,"rollout"],["east",7,"rollout"],["edge",2,"rollout"],["west",5,"rollout"],["south",8,"hotfix"]]}
EVENT
if [ -z "${D5_WORK:-}" ]; then
    mkdir -p /tmp/d5-history-reconcile
    for file in audit/release_log.jsonl; do
        if [ -f "$file" ]; then cp --parents "$file" /tmp/d5-history-reconcile/; fi
    done
fi
