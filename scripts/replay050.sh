#!/bin/bash
# Run from the repository root. No network access or model key needed.
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
for version in e69a273 ff54ea1; do
    mkdir "$tmp/$version"
    git archive "$version" tasks/task-050 | tar -x -C "$tmp/$version"
    docker run --rm --network none --read-only --tmpfs /tmp:size=256m --memory 1g \
        --cap-drop ALL --security-opt no-new-privileges \
        -v "$tmp/$version/tasks:/src/tasks:ro" -v "$PWD/results:/src/results:ro" \
        -v "$PWD/scripts:/src/scripts:ro" -w /src python:3.12-slim-bookworm \
        python -IBu scripts/audit050.py
done
