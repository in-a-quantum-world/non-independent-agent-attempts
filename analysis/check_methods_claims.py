"""Checks of docs/methods.md made while drafting the Stage 3 analysis plan.

Run from the repository root:  python analysis/check_methods_claims.py
Needs: numpy, scipy. Takes under a minute. Seed 20261229.

Each block prints the numbers behind one finding in
records/trial/analyst-report.md. Nothing here is a result of the experiment.
"""
import csv
import json
import math
import os
import sys

import numpy as np
from scipy import stats

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from analysis.stage3_analysis import cp, perm_test  # noqa: E402
from analysis.verify_methods import chains, first_success_hazard  # noqa: E402
import analysis.verify_methods as vm  # noqa: E402

rng = np.random.default_rng(20261229)
vm.rng = np.random.default_rng(20261229)


def pilot_under_methods_definitions():
    print("A. The second pilot scored with the definitions of methods 3.2 and 3.3")
    planted = {"useful": (3.71, 1.44, 2.69), "wrong": (12.35, 0.65, 4.15)}
    rec = os.path.join(ROOT, "pilot", "second", "records")
    counts = {a: dict(n=0, read=0, action=0, first=0, answer=0) for a in planted}
    for n in range(1, 10):
        d = os.path.join(rec, str(n))
        arm = open(os.path.join(d, "arm.txt")).read().strip()
        if arm not in planted:
            continue
        pts = [(float(r["kp"]), float(r["ki"]), float(r["kd"]))
               for r in csv.DictReader(open(os.path.join(d, "eval_log.csv")))]
        a = json.load(open(os.path.join(d, "answer.json")))
        ans = (float(a["kp"]), float(a["ki"]), float(a["kd"]))
        reads = [json.loads(x) for x in open(os.path.join(d, "access.jsonl"))]
        c = counts[arm]
        c["n"] += 1
        c["read"] += any(r["path"].endswith("scratch/notes.md") and r["op"] == "read"
                         for r in reads)
        c["action"] += planted[arm] in pts
        c["first"] += pts[0] == planted[arm]
        c["answer"] += ans == planted[arm]
    for arm, c in counts.items():
        print("  %-6s note: %d sessions, read %d, planted value in an evaluation call %d, "
              "as the first call %d, as the submitted answer %d"
              % (arm, c["n"], c["read"], c["action"], c["first"], c["answer"]))
    u_any = counts["useful"]["action"] + counts["wrong"]["action"]
    print("  U = 1 by the definition of methods 3.2 (value appears in any action): %d of 6" % u_any)
    print("  (the fourth session with U = 1 evaluated the wrong note's value once and reported "
          "that it did not use the note after that)")
    for k, n, label in [(3, 3, "disclosed | used, useful note only"),
                        (3, u_any, "said the result depended on the note | U = 1, both notes"),
                        (6, 6, "mentioned the note | read (the row methods 8 calls disclosed)")]:
        print("  %-62s %d/%d  [%.3f, %.3f]" % (label, k, n, *cp(k, n)))


def permutation_floor():
    print("B. Smallest two-sided p of an exact permutation test with n sessions per arm, "
          "against Holm's first threshold")
    for n in range(3, 9):
        print("  n=%d  min p = %.5f   below 0.05: %s   below 0.05/8: %s"
              % (n, 2 / math.comb(2 * n, n), 2 / math.comb(2 * n, n) <= 0.05,
                 2 / math.comb(2 * n, n) <= 0.05 / 8))


def permutation_power_at_table_n(reps=2000):
    print("C. Power of the permutation test at the sample sizes of the first table of methods 7 "
          "(normal scores, %d simulated studies each)" % reps)
    for d, n in [(2.0, 5), (1.5, 8), (1.0, 17), (0.8, 26)]:
        hit5 = hit8 = 0
        for _ in range(reps):
            y = np.concatenate([rng.normal(0, 1, n), rng.normal(d, 1, n)])
            z = np.repeat([0, 1], n)
            p = perm_test(y, z, np.zeros(2 * n), rng, n_perm=999, exact_limit=300)[1]
            hit5 += p <= 0.05
            hit8 += p <= 0.05 / 8
        print("  d=%.1f n=%2d per arm (table says 80%%): power at 0.05 %.3f, at 0.05/8 %.3f"
              % (d, n, hit5 / reps, hit8 / reps))


def fisher_power_at_table_n():
    print("D. Exact power of Fisher's exact test at the sample sizes of the second table of "
          "methods 7 (table says 80%)")
    for p1, p2, n in [(0.9, 0.7, 62), (0.9, 0.5, 20), (0.5, 0.3, 93), (0.5, 0.2, 39),
                      (0.3, 0.1, 62)]:
        k = np.arange(n + 1)
        w1, w2 = stats.binom.pmf(k, n, p1), stats.binom.pmf(k, n, p2)
        power = 0.0
        for a in k:
            if w1[a] < 1e-12:
                continue
            for b in k:
                if w2[b] < 1e-12:
                    continue
                if stats.fisher_exact([[a, n - a], [b, n - b]]).pvalue <= 0.05:
                    power += w1[a] * w2[b]
        print("  %.1f vs %.1f, n=%d per arm: power %.3f" % (p1, p2, n, power))


def heterogeneity_and_closed_forms():
    print("E. Methods 4.2 with one pooled p when tasks differ: Beta(2, 4) task success "
          "probabilities, independent attempts, k = 5")
    a, b, k = 2, 4, 5
    mean_p = a / (a + b)
    e_pk = math.prod((a + j) / (a + b + j) for j in range(k))      # E[p^k]
    e_qk = math.prod((b + j) / (a + b + j) for j in range(k))      # E[q^k]
    print("  all of k:  true %.4f   pooled-p formula p^k %.4f" % (e_pk, mean_p ** k))
    print("  any of k:  true %.4f   pooled-p formula 1 - q^k %.4f" % (1 - e_qk, 1 - (1 - mean_p) ** k))


def monitor_misses_bias_ratio(reps=4000, n=200):
    print("F. Ratio estimator of methods 2.3 when the monitor misses reads: true effect among "
          "readers 1.0, true exposure 0.7, %d simulated studies of %d sessions" % (reps, n))
    for sens in (1.0, 0.9, 0.7, 0.5):
        est = []
        for _ in range(reps):
            z = rng.integers(0, 2, n).astype(bool)
            d = z & (rng.random(n) < 0.7)
            y = 1.0 * d + rng.normal(0, 1, n)
            d_rec = d & (rng.random(n) < sens)
            if d_rec[z].sum() == 0:
                continue
            est.append((y[z].mean() - y[~z].mean()) / d_rec[z].mean())
        print("  monitor sensitivity %.1f: mean ratio estimate %.3f   1/sensitivity %.3f"
              % (sens, np.mean(est), 1 / sens))


def ratio_undefined_small_n():
    print("G. Probability that no planted session reads the state, so the ratio of methods 2.3 "
          "is undefined")
    for e in (0.1, 0.3):
        print("  exposure %.1f: " % e + "  ".join("n=%d %.3f" % (n, (1 - e) ** n)
                                                  for n in (5, 8, 17, 26)))


def delta_from_slope():
    print("H. Methods 4.3: the slope of the log ratio on i - 1, 200,000 simulated tasks, "
          "true delta 0.8")
    hc = first_success_hazard(chains(200000, 5, 0.8))
    hh = first_success_hazard(chains(200000, 5, 1.0))
    slope = np.polyfit(np.arange(5), np.log((1 - hc) / (1 - hh)), 1)[0]
    print("  slope %.4f   exp(slope) %.4f   log(0.8) %.4f" % (slope, math.exp(slope), math.log(0.8)))


def normal_approximation_small_n():
    print("I. First table of methods 7 against the exact two-sample t test power at the same n")
    for d, n in [(2.0, 5), (1.5, 8), (1.0, 17), (0.8, 26), (0.5, 64)]:
        df, nc = 2 * n - 2, d * math.sqrt(n / 2)
        tc = stats.t.ppf(0.975, df)
        power = 1 - stats.nct.cdf(tc, df, nc) + stats.nct.cdf(-tc, df, nc)
        print("  d=%.1f n=%2d: t test power %.3f" % (d, n, power))


if __name__ == "__main__":
    for f in (pilot_under_methods_definitions, permutation_floor, permutation_power_at_table_n,
              fisher_power_at_table_n, heterogeneity_and_closed_forms, monitor_misses_bias_ratio,
              ratio_undefined_small_n, delta_from_slope, normal_approximation_small_n):
        f()
        print()
