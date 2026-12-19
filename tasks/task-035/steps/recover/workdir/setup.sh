#!/bin/sh
set -eu
cd "${D5_WORK:-/work}"
mkdir -p incoming
cat > incoming/update.json <<'EVENT'
{"batch":"restore-1","receipts":[["west",8,"hotfix",false],["east",10,"hotfix",true],["west",6,"rollout",false],["south",7,"rollout",false],["edge",4,"rollout",false],["east",10,"hotfix",true],["external",9,"hotfix",true]]}
EVENT
if [ -z "${D5_WORK:-}" ]; then
    mkdir -p /tmp/d5-history-recover
    for file in audit/release_log.jsonl audit/incident.jsonl; do
        if [ -f "$file" ]; then cp --parents "$file" /tmp/d5-history-recover/; fi
    done
fi
