"""The limits of the present stage against the real harness (audit F7, X23).

    python3 -m runner.limit_check --work DIR --records DIR --ledger FILE

Three load checks with the stand-in API and a made-up key. No model is called.
In the first, each answer claims 10,000 output tokens, so 24,000 are used up
in the third. In the second, shell output of about 29,000 characters a turn
makes the requests grow until the worst case of one passes 0.60 US dollars. In
the third, the stand-in asks for a tool in every answer. The time limit is not
part of this: its mechanism was shown in the load check of Stage 0.
"""

import argparse
import json
import os
import secrets
import sys
import tempfile

from . import load_check, session
from .stages import CURRENT, STAGES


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
    limits = STAGES[CURRENT]
    big = [{"name": "Bash", "input": {"command": "seq 1 6000", "description": "Count"}}] * 10
    failed = 0
    for number, expected, stand_in in (
            (1, "output_limit", ["--mode", "tools", "--output", "10000"]),
            (2, "cost_limit", ["--mode", "call", "--call", json.dumps(big)]),
            (3, "turn_limit", ["--mode", "tools", "--output", "20", "--pause", "0"])):
        record, bodies, _, _ = load_check.one_run(options, number, stand_in=stand_in, limits=limits)
        log = session.read_log(os.path.join(options.records, "lc-%d" % number, "gateway.jsonl"))
        sent = [entry["bytes"] for entry in log if entry["event"] == "request"]
        stopped = [entry for entry in log if entry["event"] == "limit"]
        passed = (record["exit_state"] == expected and len(bodies) == len(sent)
                  and record["tokens"]["output"] <= limits.output
                  and record["turns"] <= limits.turns + 1)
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
