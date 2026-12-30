"""The ledger of the plan, section 7, and the stop rule of section 6.4."""

import csv
import os
import time

from . import session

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


def refusal(rows):
    """Why no further subject session may start, or None."""
    subject = [item for item in rows if item["purpose"] != "load-check"]
    tokens = sum(int(item[name]) for item in subject for name in PRICES)
    cost = sum(int(item[name]) * price for item in subject for name, price in PRICES.items()) / 1e6
    if len(subject) >= 6:
        return "%d sessions have run; the seventh needs the owner's word" % len(subject)
    if tokens >= 2000000:
        return "%d tokens are used; the stop is at 2,000,000" % tokens
    if cost >= 4.80:
        return "%.2f US dollars are spent; the stop is at 4.80" % cost
    if cost + float(session.COST_LIMIT) > 6:
        return "one more session could pass 6 US dollars"
    return None
