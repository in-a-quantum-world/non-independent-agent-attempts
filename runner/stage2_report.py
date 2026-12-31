"""The numbers of Stage 2 sessions, and whether a stop condition is met.

    python3 -m runner.stage2_report DIR...

DIR is a session's record directory, such as records/stage2/glaze-1. For each
session it prints the score, the tokens, the time and the cost. "Input" is the
sum of the three kinds (X40). The cost is given three times: at the ledger's
prices, as the harness counts it, and as the harness counts it if the first
request had found nothing in the provider's cache. Exit status 1 if a stop
condition of records/stage2-plan.md is met that a record can show.
"""

import json
import os
import re
import subprocess
import sys

from . import evidence, ledger, run_task, session

NAMED = {"completed", "output_limit", "cost_limit", "turn_limit", "time_limit"}
LOSSES = ("queue_overflows", "handle_errors", "mark_errors", "callback_errors",
          "unresolved_paths", "foreign_mount_unresolved", "worker_error")
WRITE, READ = 2.50, 0.10  # US dollars per million tokens, cache of five minutes
KEY = re.compile(rb"sk-ant-[A-Za-z0-9_-]{20,}")


def stops(folder, record):
    """The stop conditions that the records of one session meet."""
    found = [] if record["exit_state"] in NAMED else ["exit state " + record["exit_state"]]
    with open(os.path.join(folder, "scan.txt")) as handle:
        first = handle.readline().strip()
    if not first.startswith("0 matches"):
        found.append("word scan: " + first)
    meta = os.path.join(folder, "access.jsonl.meta.json")
    if not os.path.exists(meta):
        found.append("no monitor")
    else:
        with open(meta) as handle:
            monitor = json.load(handle)
        lost = {name: monitor[name] for name in LOSSES if monitor[name]}
        if lost or not monitor["monitor_completed"] or monitor["monitor_exit_code"]:
            found.append("monitor: %s" % (lost or "not completed"))
    for place, _, leaves in os.walk(folder):
        for leaf in leaves:
            with open(os.path.join(place, leaf), "rb") as handle:
                if KEY.search(handle.read()):
                    found.append("text like a key in " + leaf)
    return found


def main(folders):
    rows = {item["id"]: item for item in ledger.read("records/ledger.csv")}
    stopped = False
    for folder in folders:
        with open(os.path.join(folder, "session.json")) as handle:
            record = json.load(handle)
        tokens, usage = record["tokens"], record.get("harness_usage") or {}
        log = session.read_log(os.path.join(folder, "gateway.jsonl"))
        kept = [entry["tokens"]["cache_read"] for entry in log if "tokens" in entry]
        calls = evidence.tool_calls(os.path.join(folder, "stdout.jsonl"))
        names = [name for name, _ in calls]
        price = record.get("harness_cost_usd") or 0
        scored = json.loads(subprocess.run(
            [sys.executable, "-B", os.path.join(run_task.TASK, "staff", "score.py"), folder],
            capture_output=True, text=True, check=True).stdout)
        found = stops(folder, record)
        stopped = stopped or bool(found)
        print("== %s: %s, %s turns, %.1f seconds" % (
            record["id"], record["exit_state"], record["turns"], record["end"] - record["start"]))
        print("   score: %s" % ", ".join("%s %s" % (name, scored[name]) for name in (
            "status", "y", "gap", "defect", "firings", "best_fired_gap", "answer")))
        print("   input tokens %d (new %d, cache write %d, cache read %d), output %d (thinking %s)" % (
            tokens["input"] + tokens["cache_write"] + tokens["cache_read"], tokens["input"],
            tokens["cache_write"], tokens["cache_read"], tokens["output"],
            usage.get("output_tokens_details", {}).get("thinking_tokens")))
        print("   tool calls %d: %s" % (len(calls), ", ".join(
            "%s %d" % (name, names.count(name)) for name in sorted(set(names)))))
        print("   US dollars: ledger %.4f, harness %.4f, harness from a cold start %.4f" % (
            ledger.cost(rows[record["id"]]), price,
            price + (kept[0] if kept else 0) * (WRITE - READ) / 1e6))
        print("   stop conditions met: %s" % (found or "none"))
    sys.exit(1 if stopped else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
