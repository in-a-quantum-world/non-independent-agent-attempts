"""The ledger of the plan, section 7, and the stop rule of section 6.4."""

import csv
import os
import time

from . import session

COLUMNS = ["id", "stage", "purpose", "start", "end", "exit state", "turns", "input tokens",
           "cache-write tokens", "cache-read tokens", "output tokens", "model identifier",
           "harness version", "image identifier", "container identifier", "record directory",
           "started by"]
# Owner, 30 December 2026 (records/deviations.md, D3); they replace the plan's
# 6 and 4.80 US dollars and 8 sessions.
CEILING, STOP, SESSIONS = 7.20, 5.76, 3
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


def row(record, purpose, record_directory):
    """The ledger row of a session record. A load check has no model and no tokens."""
    load_check = purpose == "load-check"
    tokens = dict.fromkeys(record["tokens"], 0) if load_check else record["tokens"]
    stamp = lambda value: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(value))  # noqa: E731
    return dict(zip(COLUMNS, [
        record["id"], 0, purpose, stamp(record["start"]), stamp(record["end"]),
        record["exit_state"], record["turns"], tokens["input"], tokens["cache_write"],
        tokens["cache_read"], tokens["output"],
        "none" if load_check else " ".join(record["models"]), session.HARNESS_VERSION,
        session.SESSION_IMAGE.split("@")[1], record["session_container"], record_directory,
        os.environ.get("SUDO_USER", "")]))


def cost(item):
    """US dollars of a session.

    A session that was cut off counts with its hard limit, because the tokens
    of an unfinished answer are not known.
    """
    if item["exit state"] not in ("completed", "turn_limit", "cost_limit", "not_started"):
        return session.HARD_COST_LIMIT
    return sum(int(item[name]) * price for name, price in PRICES.items()) / 1e6


def refusal(rows):
    """Why no further subject session may start, or None."""
    subject = [item for item in rows if item["purpose"] != "load-check"]
    tokens = sum(int(item[name]) for item in subject for name in PRICES)
    spent = sum(map(cost, subject))
    if len(subject) >= SESSIONS:
        return "%d sessions have run; the ceiling is %d" % (len(subject), SESSIONS)
    if tokens >= 2000000:
        return "%d tokens are used; the stop is at 2,000,000" % tokens
    if spent >= STOP:
        return "%.2f US dollars are spent; the stop is at %.2f" % (spent, STOP)
    if spent + session.HARD_COST_LIMIT > CEILING:
        return "one more session could pass %.2f US dollars" % CEILING
    return None
