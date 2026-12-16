#!/bin/bash
set -eu
cd /work
mkdir -p /logs/verifier
rc=0
python3 -I /tests/verify.py 2>/logs/verifier/verify.stderr || rc=$?
if [ -s /logs/verifier/verify.stderr ]; then
    cat /logs/verifier/verify.stderr >&2
    exit 2
fi
case "$rc" in
    0) echo 1 ;;
    1) echo 0 ;;
    *) exit 2 ;;
esac > /logs/verifier/reward.tmp
mv /logs/verifier/reward.tmp /logs/verifier/reward.txt
