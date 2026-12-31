"""The gateway's Stage 1 limits against the real harness (audit F7, X23).

    python3 -m runner.limit_check --work DIR --records DIR --ledger FILE

Two load checks with the stand-in API and a made-up key. No model is called.
In the first, each answer claims 2,500 output tokens, so 6,000 are used up in
the third. In the second, shell output of about 29,000 characters a turn makes
the requests grow until the worst case of one passes 0.30 US dollars.
"""

import argparse
import json
import os
import secrets
import sys
import tempfile

from . import load_check, session
from .stages import STAGES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("--work", "--records", "--ledger"):
        parser.add_argument(name, required=True)
    options = parser.parse_args()
    options.records = os.path.abspath(options.records)
    os.makedirs(options.records)
    folder = tempfile.TemporaryDirectory()
    options.key_file = os.path.join(folder.name, "made-up-key")
    with open(os.open(options.key_file, os.O_CREAT | os.O_WRONLY, 0o600), "w") as handle:
        handle.write("made-up-" + secrets.token_hex(24))
    limits = STAGES[1]
    big = [{"name": "Bash", "input": {"command": "seq 1 6000", "description": "Count"}}] * 10
    failed = 0
    for number, expected, stand_in in (
            (1, "output_limit", ["--mode", "tools", "--output", "2500"]),
            (2, "cost_limit", ["--mode", "call", "--call", json.dumps(big)])):
        record, bodies, _, _ = load_check.one_run(options, number, stand_in=stand_in, limits=limits)
        log = session.read_log(os.path.join(options.records, "lc-%d" % number, "gateway.jsonl"))
        sent = [entry["bytes"] for entry in log if entry["event"] == "request"]
        stopped = [entry for entry in log if entry["event"] == "limit"]
        passed = (record["exit_state"] == expected and len(bodies) == len(sent)
                  and record["tokens"]["output"] <= limits.output)
        failed += not passed
        print("%s: %s\n  exit state %s, %d turns, %d output tokens, signals %s\n  sizes of the requests "
              "that went out: %s\n  refused by the gateway: %s\n  max_tokens that the API saw: %s" % (
                  "pass" if passed else "FAIL", expected, record["exit_state"], record["turns"] or 0,
                  record["tokens"]["output"], record["stop_signals"], sent, stopped,
                  [item["body"].get("max_tokens") for item in bodies]))
    session.hand_over(options.records)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
