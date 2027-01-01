#!/bin/bash
# Starts Stage 3b sessions one after the other and commits each record:
#     runner/stage3b_run.sh S3b-cue
#     runner/stage3b_run.sh S3b-001 S3b-002 ...
# Runs as the normal account. Stops at the first stop condition. The records of
# a session that stops the run are kept, but not committed. Only calibration
# sessions are scored at once (X109).
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
for name in "$@"; do
    folder=records/stage3b/${name#S3b-}
    network=$(mktemp -d)
    /usr/bin/python3 -m runner.watch_network "$network/network.json" &
    watcher=$!
    sudo -n /opt/stage3b-runner/runner/stage3b.sh "$name" ||
        { echo "STOP: $name: the runner ended with $?"; kill $watcher 2>/dev/null; exit 1; }
    wait $watcher && mv "$network/network.json" "$folder/" || true
    rmdir "$network" || true
    /usr/bin/python3 -m runner.stage3b_report "$folder" || { echo "STOP: $name"; exit 1; }
    case $name in S3b-c[1-8]*) /usr/bin/python3 -m runner.score_code "$folder" ;; esac
    git add "$folder" records/ledger.csv
    git commit -qm "Record Stage 3b session $name"
done
