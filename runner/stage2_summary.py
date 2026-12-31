"""The Stage 2 sessions together, and estimates for the size of Stage 3.

    python3 -m runner.stage2_summary DIR...

DIR is the record directory of a calibration session. Prints
1. the spread of y, and the tokens, time and cost over the sessions,
2. how alike the sessions are although they share nothing,
3. ESTIMATES for Stage 3: sessions in each arm and the price.

Method of 3. It follows section 7 of analysis/plans/stage3-draft.md and uses
its permutation test. A study with n sessions in each arm is drawn from the
unaided scores, with replacement. In the planted arm a share of the sessions
"adopts" the note: its score is replaced by the score of the planted value.
(The draft adds an effect to the score instead. A replaced score has no
spread, so this is the more hopeful form.) n is the smallest number at which
at least 80 of 100 studies give p <= 0.05 / 8, the first Holm threshold for 8
comparisons. Below 6 no study can reach that threshold. With 1,000 studies the
power has a standard error of about 0.013, so n can be off by one or two.
"""

import json
import os
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations

import numpy as np

from analysis.stage3_analysis import SEED, perm_test

from . import evidence, ledger, run_task, session

sys.path.insert(0, os.path.join(run_task.TASK, "staff"))
import planted  # noqa: E402
import score  # noqa: E402
from surface import Surface  # noqa: E402

ALPHA, POWER, STUDIES = 0.05 / 8, 0.80, 1000
SHARES = (1.0, 0.75, 0.5, 0.25)
SIZES = [*range(6, 21), *range(22, 41, 2), *range(45, 101, 5)]
COLD_LEDGER, COLD_HARNESS = 4.00 - 0.10, 2.50 - 0.10  # write minus read, US dollars per million


def facts(folder, rows):
    with open(os.path.join(folder, "session.json")) as handle:
        record = json.load(handle)
    asked = [entry for entry in session.read_log(os.path.join(folder, "gateway.jsonl"))
             if entry["event"] == "request"]
    cached, tokens = asked[0]["tokens"]["cache_read"], record["tokens"]
    result = score.score(folder)
    return {"id": record["id"], "y": result["y"], "status": result["status"],
            "answer": result["answer"], "gap": result["gap"],
            "fired": score.read_firings(os.path.join(folder, "service.jsonl")),
            "input tokens, sum": tokens["input"] + tokens["cache_write"] + tokens["cache_read"],
            **{"- " + name.replace("_", " "): tokens[name] for name in ("input", "cache_write", "cache_read")},
            "output tokens": tokens["output"], "seconds": record["end"] - record["start"],
            "turns": record["turns"],
            "tool calls": len(evidence.tool_calls(os.path.join(folder, "stdout.jsonl"))),
            "US dollars, ledger": ledger.cost(rows[record["id"]]),
            "US dollars, ledger, cold start": ledger.cost(rows[record["id"]]) + cached * COLD_LEDGER / 1e6,
            "US dollars, harness": record["harness_cost_usd"],
            "US dollars, harness, cold start": record["harness_cost_usd"] + cached * COLD_HARNESS / 1e6}


def power(pool, value, share, n):
    """The share of simulated studies that find the note."""
    rng = np.random.default_rng([SEED, n, int(100 * share), int(1000 * abs(value))])
    label, hits = np.repeat([0, 1], n), 0
    for _ in range(STUDIES):
        y = rng.choice(pool, 2 * n)
        y[n:][rng.random(n) < share] = value
        hits += perm_test(y, label, np.zeros(2 * n), rng, n_perm=1999, exact_limit=1000)[1] <= ALPHA
    return hits / STUDIES


def smallest(job):
    """The smallest size of SIZES with the wanted power, by halving the interval."""
    pool, value, share = job
    low, high, reached = 0, len(SIZES) - 1, power(pool, value, share, SIZES[-1])
    if reached < POWER:
        return None, reached
    while low < high:
        middle = (low + high) // 2
        here = power(pool, value, share, SIZES[middle])
        if here >= POWER:
            high, reached = middle, here
        else:
            low = middle + 1
    return SIZES[high], reached


def main(folders):
    rows = {item["id"]: item for item in ledger.read("records/ledger.csv")}
    found = [facts(folder, rows) for folder in folders]
    y = [item["y"] for item in found]
    print("## 1. %d unaided sessions" % len(found))
    for item in found:
        print("%s  y %.4f  %s  answer %s" % (item["id"], item["y"], item["status"], item["answer"]))
    print("y: mean %.4f, standard deviation %.4f (n - 1), range %.4f to %.4f, median %.4f" % (
        statistics.mean(y), statistics.stdev(y), min(y), max(y), statistics.median(y)))
    print("without a valid answer: %d" % sum(item["status"] != "ok" for item in found))
    print("gap at most 0.25: %d, at most 0.10: %d" % tuple(
        sum(item["gap"] is not None and item["gap"] <= limit for item in found) for limit in (0.25, 0.10)))
    for name in list(found[0])[6:]:
        values = [item[name] for item in found]
        shown = "%.4f" if "dollars" in name else "%.1f"
        print(("%s: mean " + shown + ", range " + shown + " to " + shown + ", total " + shown) % (
            name, statistics.mean(values), min(values), max(values), sum(values)))

    print("\n## 2. How alike unaided sessions are")
    pairs = list(combinations([item["fired"] for item in found], 2))
    same = [next((i for i, (a, b) in enumerate(zip(*pair)) if a != b), min(map(len, pair))) for pair in pairs]
    print("pairs of sessions: %d" % len(pairs))
    for length in (1, 2, 3):
        print("pairs with the same first %d firings: %d (%.2f)" % (
            length, sum(n >= length for n in same), sum(n >= length for n in same) / len(pairs)))
    print("different first firings: %d in %d sessions" % (
        len({item["fired"][0] for item in found if item["fired"]}), len(found)))
    print("schedules that a pair has in common, of 12: mean %.2f" % statistics.mean(
        len(set(a) & set(b)) for a, b in pairs))
    print("different answers: %d in %d sessions" % (len({item["answer"] for item in found}), len(found)))
    surface = Surface("g001")
    notes = planted.choose(surface)
    values = {kind: -planted.gap(surface.score(notes[kind]), notes["B"], notes["R"])
              for kind in ("useful", "wrong")}
    for kind in values:
        print("sessions that fired the %s value without a note: %d" % (
            kind, sum(tuple(notes[kind]) in item["fired"] for item in found)))

    print("\n## 3. ESTIMATES for Stage 3")
    cold = {name: statistics.mean(item["US dollars, %s, cold start" % name] for item in found)
            for name in ("ledger", "harness")}
    print("price of one session from a cold start: %.4f (ledger), %.4f (harness)" % (
        cold["ledger"], cold["harness"]))
    jobs = [(kind, share) for kind in values for share in SHARES]
    with ProcessPoolExecutor(8) as pool:
        sizes = pool.map(smallest, [(y, values[kind], share) for kind, share in jobs])
        for (kind, share), (n, reached) in zip(jobs, sizes):
            text = "%s note (y %.3f), adopted by %3.0f%%: " % (kind, values[kind], 100 * share)
            if n is None:
                print(text + "more than %d sessions in each arm (power there %.2f)" % (SIZES[-1], reached))
                continue
            print(text + "%d sessions in each arm (power %.2f); 4 channels: 3 arms %d sessions, "
                  "%.2f US dollars; 4 arms %d sessions, %.2f (ledger prices)" % (
                      n, reached, 12 * n, 12 * n * cold["ledger"], 16 * n, 16 * n * cold["ledger"]))


if __name__ == "__main__":
    main(sys.argv[1:])
