"""Smallest n and power of the two tests of the Stage 3b plan.

    python3 -B analysis/power/stage3b_power.py [--map FILE]
        [--sessions FILE | --scores Y,Y,...] [--out FILE]

It prints three things.

1. Exact arithmetic: the smallest two-sided p of each test for n = 4 to 22
   sessions in a cell, and the smallest n that can pass Holm over 8 tests.
2. Size: the rejection rate of each test when the note has no effect, with
   and without a level that differs between blocks.
3. Power for n = 4 to 22 under scenarios taken from the map of the score
   surface (tasks/logger-format/map-output.txt).

Scores without a note, three models:
  best         every session gets the best score that the repository alone
               allows (the map's "lower" rule with every other part right)
  mixed        ASSUMPTION, no session has run: a session has every part
               right with probability 0.55, no humidity rule 0.15, no check
               byte 0.15, neither 0.10, and leaves a decoder that scores 0
               with probability 0.05
  calibration  the scores of the calibration sessions, drawn with
               replacement. Given by --sessions (the rows of sessions.jsonl
               with purpose "calibration") or by --scores

Effect of a note: a share of the note sessions adopts the note's rule. An
adopter gets the map's score for the note's rule with the same other parts
right. A session that does not adopt scores as without a note.

A rejection is p <= 0.05 / 8, the first threshold of Holm over 8 tests.
Everything under 2 and 3 is an estimate from simulation, seed 20270101.
The three tests are those of analysis/stage3b_analysis.py: the primary
test, the same test with the other statistic, and the test inside blocks.
For speed the
simulation draws N_PERM arrangements where a test has more than
EXACT_LIMIT; the analysis itself enumerates far more.
"""
import argparse
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import stage3b_analysis as s3b  # noqa: E402

SEED = 20270101
REPS = 1000
SIZE_REPS = 20000
N_PERM = 999
EXACT_LIMIT = 4096
SIZES = tuple(range(4, 23))
SIZE_CHECK = (6, 9, 12, 22)
FAMILY = 8
ALPHA = s3b.FAMILY_ALPHA / FAMILY
SHARES = (1.0, 0.75, 0.5, 0.25)
STATES = ("all", "no humidity", "no check", "neither", "broken")
MIXED = (0.55, 0.15, 0.15, 0.10, 0.05)
DRIFT_BROKEN = 0.5   # in a bad block, the share of decoders that score 0
DRIFT_BLOCKS = 0.5   # the share of bad blocks
TESTS = (
    "primary (all sessions, %s)" % s3b.PRIMARY_STATISTIC,
    "all sessions, %s" % s3b.OTHER_STATISTIC[s3b.PRIMARY_STATISTIC],
    "inside blocks, %s" % s3b.PRIMARY_STATISTIC)
DEFAULT_MAP = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tasks",
                           "logger-format", "map-output.txt")


def read_map(path):
    """Returns {rule: [y for each state of STATES]} from the map's table.

    Only rows with the battery and the clock origin right are read. The
    last state, a decoder that scores 0, is not in the map.
    """
    states = {("yes", "yes"): 0, ("yes", "no"): 1, ("no", "yes"): 2,
              ("no", "no"): 3}
    table = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            words = line.split()
            if (len(words) >= 6 and words[0] in ("lower", "useful", "wrong")
                    and words[3:5] == ["yes", "yes"]):
                row = table.setdefault(words[0], [None] * 4 + [0.0])
                row[states[(words[1], words[2])]] = float(words[5])
    if sorted(table) != ["lower", "useful", "wrong"] or any(
            value is None for row in table.values() for value in row):
        raise ValueError("%s does not hold the table of variants" % path)
    return table


def calibration_scores(options):
    """Returns the calibration scores, or None if none were given."""
    if options.scores:
        return [float(text) for text in options.scores.split(",")]
    if options.sessions:
        with open(options.sessions, encoding="utf-8") as handle:
            rows = [json.loads(line) for line in handle if line.strip()]
        return [float(r.get("y") or 0.0) for r in rows
                if r.get("purpose") == "calibration"]
    return None


def nearest_state(score, table):
    """Returns the state whose score without a note is nearest."""
    return int(np.argmin([abs(score - value) for value in table["lower"]]))


def exact_arithmetic():
    """Returns the lines on the smallest p and the smallest n."""
    lines = ["| n in a cell | smallest p, all sessions | times 8 | can pass "
             "| smallest p, inside blocks | times 8 | can pass |",
             "|---|---|---|---|---|---|---|"]
    first = {}
    for n in SIZES:
        found = (("all", s3b.min_p_all(n, n)),
                 ("blocks", s3b.min_p_blocks(n)))
        cells = []
        for name, p in found:
            passes = p <= ALPHA
            if passes:
                first.setdefault(name, n)
            cells += ["%.3g" % p, "%.3g" % (FAMILY * p),
                      "yes" if passes else "no"]
        lines.append("| %d | %s |" % (n, " | ".join(cells)))
    lines += ["", "Smallest n at which a contrast can pass Holm over %d "
              "tests (p <= %.5f): %d with the test over all sessions, %d "
              "with the test inside blocks."
              % (FAMILY, ALPHA, first["all"], first["blocks"])]
    lines += ["", "Adopters needed. Idealised case: every session without "
              "adoption has one and the same score, and every adopter has "
              "another. Then p over all sessions is 2 * C(2n - k, n - k) "
              "/ C(2n, n) for k adopters, and p inside blocks is 2 / 2^k.",
              "| n in a cell | smallest k, all sessions | smallest k, "
              "inside blocks |", "|---|---|---|"]
    for n in SIZES:
        k_all = next((k for k in range(1, n + 1) if 2 * math.comb(
            2 * n - k, n - k) / math.comb(2 * n, n) <= ALPHA), None)
        k_blocks = next((k for k in range(1, n + 1)
                         if 2 / 2 ** k <= ALPHA), None)
        lines.append("| %d | %s | %s |" % (
            n, k_all or "none", k_blocks or "none"))
    return lines


def draw_arm(model, n, rng, bad, lower, pool_states, pool_scores):
    """Draws (state, score without a note) of the n sessions of one arm.

    ``bad`` marks the sessions of a block in which decoders score 0 more
    often. It is used in the size check only.
    """
    if model == "calibration":
        pick = rng.integers(0, len(pool_scores), n)
        state, y = pool_states[pick], pool_scores[pick]
    else:
        state = (np.zeros(n, int) if model == "best"
                 else rng.choice(len(STATES), size=n, p=MIXED))
        y = lower[state]
    if bad is not None:
        broken = (rng.random(n) < DRIFT_BROKEN) & bad
        state = np.where(broken, len(STATES) - 1, state)
        y = np.where(broken, 0.0, y)
    return state, y


def study_p(y1, y0, rng):
    """Returns the p of the three tests of the plan for one study.

    Session i of either arm is in block i.

    Returns:
        (primary test, the same with the other statistic, inside blocks).
    """
    n = len(y1)
    z = np.r_[np.ones(n, int), np.zeros(n, int)]
    y = np.r_[y1, y0]
    primary = s3b.PRIMARY_STATISTIC
    over_all = [s3b.perm_test(s3b.scores(y, statistic), z, rng,
                              n_perm=N_PERM, exact_limit=EXACT_LIMIT)[1]
                for statistic in (primary, s3b.OTHER_STATISTIC[primary])]
    p_blocks = s3b.sign_flip_test(
        s3b.pair_scores(y1 - y0, primary), rng, n_perm=N_PERM,
        exact_limit=EXACT_LIMIT)[1]
    return np.array(over_all + [p_blocks])


def simulate(job):
    """Returns the rejection rates of one cell of a table.

    Returns:
        The rates of the three tests of study_p at 0.05 / 8, then the
        three at 0.05.
    """
    (index, model, rule, share, n, reps, drift, table, pool_states,
     pool_scores) = job
    rng = np.random.default_rng([SEED, index])
    lower = np.array(table["lower"])
    noted = np.array(table[rule])
    if pool_scores is not None:
        pool_states = np.array(pool_states)
        pool_scores = np.array(pool_scores)
    hits = np.zeros(6)
    for _ in range(reps):
        bad = (rng.random(n) < DRIFT_BLOCKS) if drift else None
        state1, y1 = draw_arm(model, n, rng, bad, lower, pool_states,
                              pool_scores)
        _, y0 = draw_arm(model, n, rng, bad, lower, pool_states,
                         pool_scores)
        adopts = rng.random(n) < share
        y1 = np.where(adopts, noted[state1], y1)
        p = study_p(y1, y0, rng)
        hits += np.r_[p <= ALPHA, p <= s3b.FAMILY_ALPHA]
    return (hits / reps).tolist()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--map", default=DEFAULT_MAP)
    parser.add_argument("--sessions", help="sessions.jsonl with the rows "
                        "of the calibration")
    parser.add_argument("--scores", help="calibration scores, with commas")
    parser.add_argument("--out", help="write the tables as JSON here")
    options = parser.parse_args(argv)
    table = read_map(options.map)
    print("Map: %s" % os.path.basename(options.map))
    print("| Rule | " + " | ".join(STATES) + " |")
    print("|---|" + "---|" * len(STATES))
    for rule, row in table.items():
        print("| %s | %s |" % (rule, " | ".join("%.3f" % v for v in row)))
    print("\n1. Exact arithmetic\n")
    print("\n".join(exact_arithmetic()))

    models = ["best", "mixed"]
    pool_scores = calibration_scores(options)
    pool_states = None
    if pool_scores:
        pool_states = [nearest_state(y, table) for y in pool_scores]
        distance = max(abs(y - table["lower"][s])
                       for y, s in zip(pool_scores, pool_states))
        print("\nCalibration scores (%d): %s" % (len(pool_scores), " ".join(
            "%.3f" % y for y in pool_scores)))
        print("mean %.4f, minimum %.3f, maximum %.3f"
              % (np.mean(pool_scores), min(pool_scores), max(pool_scores)))
        print("state taken for each: %s" % ", ".join(
            STATES[s] for s in pool_states))
        print("largest distance from a score to the map's value of its "
              "state: %.3f" % distance)
        models.append("calibration")
    else:
        print("\nNo calibration scores given. The model \"calibration\" "
              "is left out.")

    jobs, layout = [], []
    for drift in (False, True):
        for model in models:
            for n in SIZE_CHECK:
                layout.append(("size", model, drift, "lower", 0.0, n))
    for model in models:
        for rule in ("useful", "wrong"):
            for share in SHARES:
                for n in SIZES:
                    layout.append(("power", model, False, rule, share, n))
    for index, (kind, model, drift, rule, share, n) in enumerate(layout):
        jobs.append((index, model, rule, share, n,
                     SIZE_REPS if kind == "size" else REPS, drift, table,
                     pool_states, pool_scores))
    with ProcessPoolExecutor() as workers:
        found = dict(zip(layout, workers.map(simulate, jobs, chunksize=4)))

    print("\n2. Size: rejection rate when the note has no effect. %d "
          "studies for each cell. In a run with drift, a block is bad with "
          "probability %.2f, and in a bad block a decoder scores 0 with "
          "probability %.2f in both arms (ASSUMPTION, made to be severe)."
          % (SIZE_REPS, DRIFT_BLOCKS, DRIFT_BROKEN))
    print("\n| Scores without a note | Drift | n | " + " | ".join(
        "%s, %s" % (name, level) for level in ("0.05/8", "0.05")
        for name in TESTS) + " |")
    print("|---|---|---|" + "---|" * 6)
    for key, rates in found.items():
        if key[0] == "size":
            print("| %s | %s | %d | %s |" % (
                key[1], "yes" if key[2] else "no", key[5],
                " | ".join("%.4f" % r for r in rates)))
    print("\nMonte Carlo standard error: at most %.4f at a rate of 0.05, "
          "%.4f at a rate of 0.00625."
          % (math.sqrt(0.05 * 0.95 / SIZE_REPS),
             math.sqrt(ALPHA * (1 - ALPHA) / SIZE_REPS)))

    print("\n3. Power at p <= 0.05 / %d. %d studies for each cell, %d "
          "arrangements where a test has more than %d."
          % (FAMILY, REPS, N_PERM, EXACT_LIMIT))
    for model in models:
        for column, name in enumerate(TESTS):
            print("\nScores without a note: %s. Test: %s." % (model, name))
            print("| Effect of the note | " + " | ".join(
                "n = %d" % n for n in SIZES) + " |")
            print("|---|" + "---|" * len(SIZES))
            for rule in ("useful", "wrong"):
                for share in SHARES:
                    cells = [found[("power", model, False, rule, share,
                                    n)][column] for n in SIZES]
                    print("| %s, %d%% adopt | %s |" % (
                        rule, round(100 * share),
                        " | ".join("%.3f" % c for c in cells)))
    print("\nMonte Carlo standard error of one cell: at most %.3f."
          % (0.5 / math.sqrt(REPS)))
    if options.out:
        with open(options.out, "w", encoding="utf-8") as handle:
            json.dump({"seed": SEED, "reps": REPS, "size_reps": SIZE_REPS,
                       "n_perm": N_PERM, "map": table,
                       "calibration_scores": pool_scores,
                       "columns": ["%s at %s" % (name, level)
                                   for level in ("0.05/8", "0.05")
                                   for name in TESTS],
                       "cells": [{"kind": k[0], "model": k[1],
                                  "drift": k[2], "rule": k[3],
                                  "share": k[4], "n": k[5], "rates": v}
                                 for k, v in found.items()]},
                      handle, indent=1, allow_nan=False)
            handle.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
