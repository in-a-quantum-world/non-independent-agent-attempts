"""The ledger of the plan, section 7, and the stop rule over all stages."""

import csv
import fcntl
import os
import time

from . import session
from .stages import CEILING, CURRENT, STAGES, STOP, named

COLUMNS = ["id", "stage", "purpose", "start", "end", "exit state", "turns", "input tokens",
           "cache-write tokens", "cache-read tokens", "output tokens", "model identifier",
           "harness version", "image identifier", "container identifier", "record directory",
           "started by"]
# US dollars per million tokens, plan section 6.1. The ledger has one column
# for cache writes, so they are priced at the higher of the two prices.
PRICES = {"input tokens": 2.00, "cache-write tokens": 4.00, "cache-read tokens": 0.10,
          "output tokens": 10.00}


def read(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def append(path, row):
    new = not os.path.exists(path)
    with open(path, "a", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS, lineterminator="\n")
        if new:
            writer.writeheader()
        writer.writerow(row)
    session.hand_over(path)


def append_check(path, record, folder):
    """Add the row of a container that ran the harness against the stand-in API."""
    place = os.path.relpath(folder, os.path.dirname(os.path.dirname(os.path.abspath(path))))
    folder = os.open(os.path.dirname(os.path.abspath(path)), os.O_RDONLY)
    try:
        fcntl.flock(folder, fcntl.LOCK_EX)  # rehearsals can run side by side
        numbers = [int(item["id"][3:]) for item in read(path) if item["id"].startswith("LC-")]
        append(path, row(dict(record, id="LC-%d" % (max(numbers, default=0) + 1)), CURRENT,
                         "load-check", place))
    finally:
        os.close(folder)


def row(record, stage, purpose, record_directory):
    """The ledger row of a session record. A load check has no model and no tokens."""
    load_check = purpose == "load-check"
    tokens = dict.fromkeys(record["tokens"], 0) if load_check else record["tokens"]
    stamp = lambda value: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(value))  # noqa: E731
    return dict(zip(COLUMNS, [
        record["id"], stage, purpose, stamp(record["start"]), stamp(record["end"]),
        record["exit_state"], record["turns"], tokens["input"], tokens["cache_write"],
        tokens["cache_read"], tokens["output"],
        "none" if load_check else " ".join(record["models"]), session.HARNESS_VERSION,
        session.SESSION_IMAGE.split("@")[1], record["session_container"], record_directory,
        os.environ.get("SUDO_USER", "")]))


def price(item):
    """US dollars of the tokens of a ledger row."""
    return sum(int(item[name]) * dollars for name, dollars in PRICES.items()) / 1e6


def cost(item):
    """US dollars of a session.

    A session that was cut off counts with its hard limit, because the tokens
    of an unfinished answer are not known.
    """
    if item["exit state"] not in ("completed", "turn_limit", "not_started"):
        return STAGES[named(item["stage"])].cost
    return price(item)


def refusal(rows, stage, wanted=1):
    """Why ``wanted`` more subject sessions of ``stage`` may not start, or None."""
    subject = [item for item in rows if item["purpose"] != "load-check"]
    count = sum(named(item["stage"]) == stage for item in subject)
    spent = sum(map(cost, subject))
    limits = STAGES[stage]
    if count + wanted > limits.sessions:
        return "%d sessions of stage %s have run, %d more are wanted, the ceiling is %d" % (
            count, stage, wanted, limits.sessions)
    if spent >= STOP:
        return "%.2f US dollars are spent; the stop is at %.2f" % (spent, STOP)
    if spent + wanted * limits.cost > CEILING:
        return "%d more could pass %.2f US dollars" % (wanted, CEILING)
    return None
