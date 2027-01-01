#!/bin/bash
# Starts Stage 3 sessions one after the other and commits each record:
#     runner/stage3_run.sh S3-001 S3-002 ...
# Runs as the normal account. Stops at the first stop condition. The records of
# a session that stops the run are kept, but not committed.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
for name in "$@"; do
    folder=records/stage3/${name#S3-}
    network=$(mktemp -d)
    /usr/bin/python3 -m runner.watch_network "$network/network.json" &
    watcher=$!
    sudo -n /opt/stage3-runner/runner/stage3.sh "$name" ||
        { echo "STOP: $name: the runner ended with $?"; kill $watcher 2>/dev/null; exit 1; }
    wait $watcher && mv "$network/network.json" "$folder/" || true
    rmdir "$network" || true
    /usr/bin/python3 -m runner.stage3_report "$folder" || { echo "STOP: $name"; exit 1; }
    git add "$folder" records/ledger.csv
    git commit -qm "Record Stage 3 session $name"
done
