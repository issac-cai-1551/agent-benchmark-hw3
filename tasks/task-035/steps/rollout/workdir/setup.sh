#!/bin/sh
set -eu
cd "${D5_WORK:-/work}"
if [ -z "${D5_WORK:-}" ]; then
    mkdir -p /tmp/d5-history-rollout
    for file in audit/release_log.jsonl; do
        if [ -f "$file" ]; then cp --parents "$file" /tmp/d5-history-rollout/; fi
    done
fi
