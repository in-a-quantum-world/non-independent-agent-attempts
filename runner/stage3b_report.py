"""Whether one finished session of Stage 3b meets a stop condition.

    python3 -m runner.stage3b_report DIR

Like runner/stage3_report.py, for records/stage3b. It prints no score, no use,
no exposure and no arm. New conditions: three sessions in a row in which the API
was lost at least once (one alone is only reported, X114), and a charge above
three times the highest of the calibration. Exit status 1 if one is met.
"""

import json
import os
import sys

from . import ledger, session
from .stage2_report import stops
from .stage3_report import more_stops


def losses(folder):
    """How often the gateway of a session lost the API."""
    log = os.path.join(folder, "gateway.jsonl")
    return sum(entry["event"] == "upstream_error" for entry in session.read_log(log)) if os.path.exists(log) else 0


def stage_stops(name, rows, repo="."):
    """The conditions that need the sessions before this one. ``rows`` is the ledger."""
    rows = [row for row in rows if row["stage"] == "3b" and row["purpose"] != "load-check"]
    found = []
    last = rows[-3:]
    if len(last) == 3 and all(losses(os.path.join(repo, row["record directory"])) for row in last):
        found.append("the API was lost in three sessions in a row")
    usual = [ledger.price(row) for row in rows if row["purpose"] == "calibration"]
    own = next(row for row in rows if row["id"] == name)
    if own["purpose"] == "scored" and usual and ledger.price(own) > 3 * max(usual):
        found.append("the charge is above three times the highest of the calibration")
    return found


def main(folder):
    found = more_stops(folder)
    if os.path.exists(os.path.join(folder, "session.json")):
        with open(os.path.join(folder, "session.json")) as handle:
            record = json.load(handle)
        rows = ledger.read("records/ledger.csv")
        found += [stop for stop in stops(folder, record) if stop != "exit state upstream_error"]
        found += stage_stops(record["id"], rows)
        cost = {row["id"]: ledger.cost(row) for row in rows if row["purpose"] != "load-check"}
        print("%s: %s, %s turns, %.1f seconds, tokens %s, %.4f US dollars; all stages %.4f" % (
            record["id"], record["exit_state"], record["turns"], record["end"] - record["start"],
            record["tokens"], cost[record["id"]], sum(cost.values())))
        if losses(folder):
            print("the API was lost %d times in this session" % losses(folder))
    print("stop conditions met: %s" % (found or "none"))
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main(sys.argv[1])
