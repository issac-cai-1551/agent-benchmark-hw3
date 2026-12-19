#!/bin/sh
set -eu
cd "${D5_WORK:-/work}"
if [ -z "${D5_WORK:-}" ]; then
    mkdir -p /tmp/d5-history-revision
    for file in db/migrations/001_init.sql; do
        if [ -f "$file" ]; then cp --parents "$file" /tmp/d5-history-revision/; fi
    done
fi
