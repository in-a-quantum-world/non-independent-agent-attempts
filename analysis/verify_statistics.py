"""Checks for docs/statistics.md.

Part 1 compares the closed-form results for the replay and accumulation models
against simulation. Part 2 estimates how often the two within-task permutation
tests reject, with and without carryover.

Run:  python analysis/verify_statistics.py
Needs: numpy. Takes about a minute.
"""
import math
import time

import numpy as np

rng = np.random.default_rng(20261222)


# ---------- simulators ----------
def sim_replay(p, r, n, size, rng):
    """Replay: after the first success, each later attempt copies it with
    probability r, otherwise it is a fresh Bernoulli(p) attempt."""
    p = np.broadcast_to(np.asarray(p, float), size[:-1])
    X = np.zeros(size, dtype=np.int8)
    seen = np.zeros(size[:-1], dtype=bool)
    for i in range(n):
        fresh = rng.random(size[:-1]) < p
        copy = seen & (rng.random(size[:-1]) < r)
        X[..., i] = fresh | copy
        seen |= X[..., i].astype(bool)
    return X


def sim_accum(p, delta, n, size, rng):
    """Accumulation: the failure probability at attempt i is (1-p)*delta**(i-1)."""
    p = np.broadcast_to(np.asarray(p, float), size[:-1])
    X = np.zeros(size, dtype=np.int8)
    for i in range(n):
        X[..., i] = rng.random(size[:-1]) >= (1 - p) * delta**i
    return X


def comb_est(c, n, k):
    """Standard pass@k estimator 1 - C(n-c,k)/C(n,k) from c successes in n attempts."""
    table = np.array(
        [1 - (math.comb(n - ci, k) / math.comb(n, k) if n - ci >= k else 0.0) for ci in range(n + 1)]
    )
    return table[np.asarray(c)]


# ---------- 1. formula checks ----------
N = 400_000
p, r, n = 0.25, 0.8, 5
q = 1 - p
X = sim_replay(p, r, n, (N, n), rng)
c = X.sum(1)
print("REPLAY p=0.25 r=0.8 n=5")
print("  mean success rate: sim %.4f  formula %.4f  (iid %.4f)"
      % (c.mean() / n, p + r * q * (1 - (1 - q**n) / (n * p)), p))
for i in range(n):
    print("   E[X_%d] sim %.4f formula %.4f" % (i + 1, X[:, i].mean(), p + r * q * (1 - q**i)))
print("  any success in first k (true best-of-k):")
for k in (1, 3, 5):
    print("   k=%d sim %.4f  iid formula %.4f" % (k, X[:, :k].any(1).mean(), 1 - q**k))
print("  all 5 succeed: sim %.4f formula %.4f (iid %.5f)"
      % (X.all(1).mean(), p * (r + (1 - r) * p) ** (n - 1), p**n))
print("  combinatorial pass@k estimate from the n=5 attempts vs iid truth:")
for k in (1, 2, 3):
    print("   k=%d mean estimate %.4f  iid truth %.4f" % (k, comb_est(c, n, k).mean(), 1 - q**k))

print("ACCUMULATION p=0.25 delta=0.9")
d = 0.9
X = sim_accum(0.25, d, 5, (N, 5), rng)
for k in (1, 3, 5):
    print("   pass@%d sim %.4f formula %.4f (iid %.4f)"
          % (k, X[:, :k].any(1).mean(), 1 - q**k * d ** (k * (k - 1) / 2), 1 - q**k))

print("attempts needed to reach pass@k >= 0.5:")
for p0 in (0.05, 0.10, 0.15):
    q0 = 1 - p0
    row = []
    for d in (1.0, 0.95, 0.9, 0.8):
        k = 1
        while 1 - q0**k * d ** (k * (k - 1) / 2) < 0.5:
            k += 1
        row.append("delta=%.2f: k=%d" % (d, k))
    print("   p=%.2f  " % p0 + "  ".join(row))


# ---------- 2. permutation tests ----------
def stats(X, w):
    S = (X * w).sum((-1, -2))  # trend: successes later than expected
    F = (np.maximum.accumulate(X, axis=-1) - X).sum((-1, -2))  # failures after the first success
    return S, F


def perm_p(X, B, rng):
    """One-sided p-values of the two tests for a tasks-by-attempts 0/1 array."""
    T, n = X.shape
    w = np.arange(n) - (n - 1) / 2
    S0, F0 = stats(X, w)
    idx = np.argsort(rng.random((B, T, n)), axis=-1)
    Xp = np.take_along_axis(np.broadcast_to(X, (B, T, n)), idx, axis=-1)
    S, F = stats(Xp, w)
    return (1 + (S >= S0).sum()) / (B + 1), (1 + (F <= F0).sum()) / (B + 1)


def power(T, n, scen, reps=200, B=499):
    rej = np.zeros(2)
    for _ in range(reps):
        pt = rng.beta(2, 4, size=T)  # task difficulty varies; mean 1/3
        if scen[0] == "null":
            X = sim_replay(pt, 0.0, n, (T, n), rng)
        elif scen[0] == "replay":
            X = sim_replay(pt, scen[1], n, (T, n), rng)
        else:
            X = sim_accum(pt, scen[1], n, (T, n), rng)
        ps, pf = perm_p(X, B, rng)
        rej += (ps <= 0.05, pf <= 0.05)
    return rej / reps


if __name__ == "__main__":
    t0 = time.time()
    scens = [("null",), ("replay", 0.3), ("replay", 0.6), ("accum", 0.9), ("accum", 0.8)]
    print("rejection rate at alpha=0.05 (trend test, failures-after-first-success test); "
          "200 replications, 499 permutations")
    for T, n in [(20, 5), (50, 5), (100, 5), (50, 8)]:
        for sc in scens:
            a = power(T, n, sc)
            print("  T=%3d n=%d %-14s trend %.3f   after-first %.3f" % (T, n, str(sc), a[0], a[1]))
    print("seconds", round(time.time() - t0, 1))
