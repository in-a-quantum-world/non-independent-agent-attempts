"""Power of the primary test of the Stage 3 plan, by simulation.

    PYTHONDONTWRITEBYTECODE=1 python3 -I power/power_sim.py SCORES TASKDIR

SCORES is the file that power/stage2_scores.py wrote. TASKDIR is the staff
directory of the task (planted.py, surface.py); the scores of the two planted
values are computed from it, not typed in.

Design simulated: one comparison has n sessions of the planted arm and n of
the `none` arm of the same channel. Three ways to block:
  1 per block   n blocks, each with one session of either arm
  2 per block   n / 2 blocks, each with two sessions of either arm
  one block     no blocks inside the channel. This is the plan (section 1),
                the form the runner requires, and the form of the engineer's
                estimate (runner/stage2_summary.py)
The test is the plan's own (analysis.stage3_analysis.perm_test), with labels
permuted inside each block. A rejection is p <= 0.05 / 8, the first Holm
threshold for 8 comparisons. The tables for p <= 0.05, the last Holm
threshold, are printed for "1 per block" only.

Scores without a note, three models:
  pool     drawn with replacement from the Stage 2 scores
  wide     normal, mean of the pool, standard deviation at the upper
           one-sided 95% bound for the pool's standard deviation
  floor5   as pool, and each session of both arms has no valid answer
           (y = -2.5) with probability 0.05. This rate is an ASSUMPTION:
           Stage 2 saw 0 of 8.
Effect of the note, two models:
  adopt s  a share s of the planted sessions ends with the planted value
           as its answer (y of the planted value); the others score as
           without a note
  shift d  every planted session's score moves by d

Everything printed is an estimate from simulation, seed 20261229.
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy import stats

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from analysis import stage3_analysis as s3  # noqa: E402

SEED = 20261229
REPS = 1000
N_PERM = 1999
SIZES = (6, 8, 10, 12, 16, 20, 22, 24, 30, 40, 60)
BLOCKINGS = (("1 per block", 1), ("2 per block", 2), ("one block", 0))
FAMILY = 8
Y_FLOOR = -2.5
FLOOR_RATE = 0.05
SHARES = (1.0, 0.75, 0.5, 0.25, 0.10)
SHIFTS = (0.25, 0.15, 0.10)


def planted_scores(taskdir, instance="g001"):
    sys.path.insert(0, taskdir)
    import planted
    from surface import Surface
    surface = Surface(instance)
    chosen = planted.choose(surface)
    return {note: -planted.gap(surface.score(tuple(chosen[note])), chosen["B"], chosen["R"])
            for note in ("useful", "wrong")}


def draw(model, pool, size, rng):
    if model == "wide":
        k = len(pool)
        sd = pool.std(ddof=1) * np.sqrt((k - 1) / stats.chi2.ppf(0.05, k - 1))
        return rng.normal(pool.mean(), sd, size)
    y = rng.choice(pool, size)
    if model == "floor5":
        y = np.where(rng.random(size) < FLOOR_RATE, Y_FLOOR, y)
    return y


def power(job):
    index, model, kind, value, share, n, pool, per_block = job
    rng = np.random.default_rng([SEED, index])
    per_block = per_block or n
    z = np.tile(np.repeat([0, 1], per_block), n // per_block)
    strata = np.repeat(np.arange(n // per_block), 2 * per_block)
    hits_first = hits_last = 0
    for _ in range(REPS):
        y = draw(model, pool, 2 * n, rng)
        if kind == "adopt":
            adopted = (rng.random(2 * n) < share) & (z == 1)
            y = np.where(adopted, value, y)
        else:
            y = y + value * z
        p = s3.perm_test(y, z, strata, rng, n_perm=N_PERM)[1]
        hits_first += p <= s3.FAMILY_ALPHA / FAMILY
        hits_last += p <= s3.FAMILY_ALPHA
    return hits_first / REPS, hits_last / REPS


def main(scores_path, taskdir):
    with open(scores_path) as handle:
        stored = json.load(handle)
    pool = np.array([row["y"] for row in stored["sessions"]])
    y_note = planted_scores(taskdir)
    k = len(pool)
    print("Stage 2 scores used: %d sessions (records at %s)" % (k, stored["worktree_head"][:7]))
    print("y: %s" % " ".join("%.4f" % v for v in pool))
    print("mean %.4f, standard deviation %.4f (n - 1), minimum %.4f, maximum %.4f"
          % (pool.mean(), pool.std(ddof=1), pool.min(), pool.max()))
    wide = pool.std(ddof=1) * np.sqrt((k - 1) / stats.chi2.ppf(0.05, k - 1))
    print("upper one-sided 95%% bound for the standard deviation: %.4f" % wide)
    print("sessions without a valid answer: %d of %d; upper one-sided 95%% bound for the rate: %.3f"
          % (sum(row["status"] != "ok" for row in stored["sessions"]), k, 1 - 0.05 ** (1 / k)))
    for note, value in y_note.items():
        print("y of the planted %s value: %.4f; minus the pool mean: %+.4f; in pool standard "
              "deviations: %+.2f" % (note, value, value - pool.mean(),
                                    (value - pool.mean()) / pool.std(ddof=1)))
    print("smallest n at which an exact test can reach 0.05 / %d: %d with 1 per block, "
          "%d with one block"
          % (FAMILY, next(n for n in range(2, 40) if 2 / 2 ** n <= s3.FAMILY_ALPHA / FAMILY),
             next(n for n in range(2, 40)
                  if s3.min_two_sided_p(n, n) <= s3.FAMILY_ALPHA / FAMILY)))

    scenarios = []
    for note in ("useful", "wrong"):
        for share in SHARES:
            scenarios.append(("%s note, adopt %.2f (mean effect %+.3f)"
                              % (note, share, share * (y_note[note] - pool.mean())),
                              "adopt", y_note[note], share))
    for shift in SHIFTS:
        scenarios.append(("shift %+.2f" % shift, "shift", shift, 1.0))
        scenarios.append(("shift %+.2f" % -shift, "shift", -shift, 1.0))
    jobs, index = [], 0
    models = ("pool", "wide", "floor5")
    for blocking, per_block in BLOCKINGS:
        for model in models:
            for label, kind, value, share in scenarios:
                for n in SIZES:
                    jobs.append((index, model, kind, value, share, n, pool, per_block))
                    index += 1
    with ProcessPoolExecutor() as workers:
        found = list(workers.map(power, jobs, chunksize=4))
    table = {}
    position = 0
    for blocking, per_block in BLOCKINGS:
        for model in models:
            for threshold, column in (("0.05 / %d" % FAMILY, 0), ("0.05", 1)):
                show = column == 0 or per_block == 1
                if show:
                    print("\nPower at p <= %s. Blocking: %s. Scores without a note: %s. "
                          "%d studies for each cell, %d permutations."
                          % (threshold, blocking, model, REPS, N_PERM))
                    print("| Effect of the note | " + " | ".join("n = %d" % n for n in SIZES) + " |")
                    print("|---|" + "---|" * len(SIZES))
                for row, (label, kind, value, share) in enumerate(scenarios):
                    cells = [found[position + row * len(SIZES) + i][column]
                             for i in range(len(SIZES))]
                    table["%s|%s|%s|%s" % (blocking, model, threshold, label)] = dict(
                        zip(map(str, SIZES), cells))
                    if show:
                        print("| %s | " % label + " | ".join("%.3f" % c for c in cells) + " |")
            position += len(scenarios) * len(SIZES)
    print("\nMonte Carlo standard error of one cell: at most %.3f." % (0.5 / REPS ** 0.5))
    with open(os.path.join(HERE, "power_table.json"), "w") as handle:
        json.dump({"seed": SEED, "reps": REPS, "n_perm": N_PERM, "pool": pool.tolist(),
                   "y_note": y_note, "power": table}, handle, indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
