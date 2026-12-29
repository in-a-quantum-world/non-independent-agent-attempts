"""Power of the sequential independence test under failure-count accumulation.

analysis/simulate_sequential_test.py draws its accumulation scenarios from the
position-based simulator (failure probability multiplied by delta at every
attempt position). docs/statistics.md section 4 describes a different model:
each earlier FAILURE multiplies the chance of failing again by delta. This
script reruns the accumulation rows of the power table under that model, with
the same sequential test, thresholds, task difficulties and sizes.

One position-based cell is rerun first as a consistency check against the
value printed in docs/sequential-test.md.

Run:  python analysis/simulate_sequential_failcount.py
Needs: numpy. Takes a few minutes.
"""
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from analysis import simulate_sequential_test as sim  # noqa: E402

REPS = 20_000


def sim_failcount(p, delta, n, size, rng):
    """Failure probability (1-p) * delta**(number of earlier failures)."""
    p = np.broadcast_to(np.asarray(p, float), size[:-1])
    X = np.zeros(size, dtype=np.int8)
    f = np.zeros(size[:-1])
    for i in range(n):
        X[..., i] = rng.random(size[:-1]) >= (1 - p) * delta**f
        f += X[..., i] == 0
    return X


def cell(model, delta, T, n, order, key):
    """Alarm rates (combined, rank alone, block alone) and standard error of the first."""
    rng = sim.cell_rng(*key)
    hits = np.zeros(3)
    for lo in range(0, REPS, 2000):
        reps = min(2000, REPS - lo)
        pt = rng.beta(2, 4, size=(reps, T))
        draw = sim_failcount if model == "fail-count" else sim.sim_accum
        X = draw(pt, delta, n, (reps, T, n), rng)
        A, B = sim.processes(X, rng, order)
        hits += [(v > 0).sum() for v in sim.alarms(A, B)]
    r = hits / REPS
    return r, np.sqrt(r[0] * (1 - r[0]) / REPS)


if __name__ == "__main__":
    t0 = time.time()
    r, se = cell("position", 0.9, 50, 5, "rr", (9, 0))
    print("check, position model, T=50 n=5 delta=0.9 rr: combined %.4f (%.4f); "
          "docs/sequential-test.md prints 0.5412" % (r[0], se))
    print("failure-count accumulation; %d datasets per cell; alarm by the end of the data" % REPS)
    print("  T   n  delta  order   combined (se)      rank alone   block alone")
    k = 1
    for T, n in sim.CONFIGS:
        for delta in (0.9, 0.8):
            for order in ("rr", "task"):
                r, se = cell("fail-count", delta, T, n, order, (9, k))
                k += 1
                print("%3d  %2d   %.1f   %-5s   %.4f (%.4f)   %.4f       %.4f"
                      % (T, n, delta, order, r[0], se, r[1], r[2]))
    print("seconds", round(time.time() - t0, 1))
