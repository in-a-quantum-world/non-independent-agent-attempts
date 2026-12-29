"""Power of the two permutation tests under two models of accumulation.

docs/statistics.md section 4 describes accumulation as: each earlier failure
multiplies the chance of failing again by delta. analysis/verify_statistics.py
simulates something different: the chance of failing is multiplied by delta at
every attempt position, whatever the earlier outcomes were. The two agree on
best-of-k, because both give the same law for the position of the first
success. They differ after a first success, so they differ in how often the
tests reject.

This script runs both and prints the rejection rates side by side.

Run:  python analysis/verify_accumulation_models.py
Needs: numpy. Takes about three minutes.
"""
import time

import numpy as np

rng = np.random.default_rng(20261229)


def sim_position(p, delta, n, size, rng):
    """Failure probability (1-p) * delta**(attempt index). As in verify_statistics.py."""
    p = np.broadcast_to(np.asarray(p, float), size[:-1])
    X = np.zeros(size, dtype=np.int8)
    for i in range(n):
        X[..., i] = rng.random(size[:-1]) >= (1 - p) * delta**i
    return X


def sim_failcount(p, delta, n, size, rng):
    """Failure probability (1-p) * delta**(number of earlier failures). As in the text."""
    p = np.broadcast_to(np.asarray(p, float), size[:-1])
    X = np.zeros(size, dtype=np.int8)
    f = np.zeros(size[:-1])
    for i in range(n):
        X[..., i] = rng.random(size[:-1]) >= (1 - p) * delta**f
        f += X[..., i] == 0
    return X


def stats(X, w):
    return (X * w).sum((-1, -2)), (np.maximum.accumulate(X, axis=-1) - X).sum((-1, -2))


def perm_p(X, B, rng):
    T, n = X.shape
    w = np.arange(n) - (n - 1) / 2
    S0, F0 = stats(X, w)
    idx = np.argsort(rng.random((B, T, n)), axis=-1)
    S, F = stats(np.take_along_axis(np.broadcast_to(X, (B, T, n)), idx, axis=-1), w)
    return (1 + (S >= S0).sum()) / (B + 1), (1 + (F <= F0).sum()) / (B + 1)


if __name__ == "__main__":
    # Best-of-k is the same under both readings.
    N = 400_000
    for name, sim in (("position", sim_position), ("fail-count", sim_failcount)):
        X = sim(0.25, 0.9, 5, (N, 5), rng)
        print(name, "pass@5 %.4f" % X.any(1).mean(), " mean rate %.4f" % X.mean(),
              " rate by attempt", np.round(X.mean(0), 3))
    print("formula pass@5 %.4f" % (1 - 0.75**5 * 0.9**10))

    reps, B = 1000, 499
    t0 = time.time()
    print("rejection rate at 0.05 (trend, failures-after-first-success); %d datasets, %d shuffles"
          % (reps, B))
    for T, n in [(20, 5), (50, 5), (100, 5), (50, 8)]:
        for delta in (0.9, 0.8):
            for name, sim in (("position", sim_position), ("fail-count", sim_failcount)):
                rej = np.zeros(2)
                for _ in range(reps):
                    X = sim(rng.beta(2, 4, size=T), delta, n, (T, n), rng)
                    ps, pf = perm_p(X, B, rng)
                    rej += (ps <= 0.05, pf <= 0.05)
                print("  T=%3d n=%d delta=%.1f %-10s trend %.3f  after-first %.3f"
                      % (T, n, delta, name, rej[0] / reps, rej[1] / reps))
    print("seconds", round(time.time() - t0, 1))
