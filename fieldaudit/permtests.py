"""The two within-task permutation tests of docs/statistics.md section 6.

The logic follows `stats` and `perm_p` in analysis/verify_statistics.py. The
differences are that tasks may have different numbers of attempts (each task is
shuffled within itself and uses weights centred on its own length), that tasks
with no pass or no fail are skipped because their statistics do not change
under shuffling, and that shuffles are drawn in chunks to bound memory.
"""
from collections import defaultdict

import numpy as np

DEFAULT_SHUFFLES = 9999
DEFAULT_SEED = 20261226


def stats(X, w):
    """Trend and failures-after-first-success statistics, summed over the last
    two axes (tasks, attempts). Same definition as the reference script."""
    S = (X * w).sum((-1, -2))
    F = (np.maximum.accumulate(X, axis=-1) - X).sum((-1, -2))
    return S, F


def is_informative(x):
    """A task carries information only if it has at least one pass and one fail."""
    x = np.asarray(x)
    return bool(x.any() and not x.all())


def observed(seqs):
    """Observed (S, F) for a list of 0/1 sequences of any lengths."""
    S = F = 0.0
    for x in seqs:
        x = np.asarray(x, dtype=np.int64)[None, :]
        n = x.shape[-1]
        s, f = stats(x, np.arange(n) - (n - 1) / 2)
        S += float(s)
        F += float(f)
    return S, F


def perm_test(seqs, B=DEFAULT_SHUFFLES, seed=DEFAULT_SEED, max_cells=4_000_000):
    """One-sided permutation p-values for a list of per-task 0/1 sequences.

    Trend: large S is extreme (passes sit late). Failures after the first
    success: small F is extreme (a task once solved stays solved).
    p = (1 + number of shuffles at least as extreme) / (B + 1).

    Returns a dict. The p-values are None when no task is informative, because
    then every shuffle gives the observed value and there is nothing to test.
    """
    seqs = [np.asarray(x, dtype=np.int8) for x in seqs]
    info = [x for x in seqs if is_informative(x)]
    S0, F0 = observed(info)
    out = {
        "n_tasks": len(seqs),
        "n_informative": len(info),
        "n_attempts": int(sum(len(x) for x in seqs)),
        "S": S0,
        "F": int(F0),
        "B": B,
        "seed": seed,
        "p_trend": None,
        "p_after_first": None,
        "S_null_mean": None,
        "F_null_mean": None,
    }
    if not info:
        return out
    rng = np.random.default_rng(seed)
    by_len = defaultdict(list)
    for x in info:
        by_len[len(x)].append(x)
    S = np.zeros(B)
    F = np.zeros(B)
    for n in sorted(by_len):
        X = np.stack(by_len[n])
        T = X.shape[0]
        w = np.arange(n) - (n - 1) / 2
        step = max(1, max_cells // (T * n))
        for lo in range(0, B, step):
            b = min(step, B - lo)
            idx = np.argsort(rng.random((b, T, n)), axis=-1)
            Xp = np.take_along_axis(np.broadcast_to(X, (b, T, n)), idx, axis=-1)
            s, f = stats(Xp, w)
            S[lo:lo + b] += s
            F[lo:lo + b] += f
    eps = 1e-9  # S is a sum of half-integers; guard the comparison against rounding
    out["p_trend"] = float((1 + (S >= S0 - eps).sum()) / (B + 1))
    out["p_after_first"] = float((1 + (F <= F0 + eps).sum()) / (B + 1))
    out["S_null_mean"] = float(S.mean())
    out["F_null_mean"] = float(F.mean())
    return out


def holm(pvalues):
    """Holm step-down adjusted p-values, in the input order."""
    p = np.asarray(pvalues, dtype=float)
    m = len(p)
    order = np.argsort(p, kind="stable")
    adj = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * p[i])
        adj[i] = min(1.0, running)
    return adj.tolist()


def rate_by_position(seqs):
    """Success rate at each attempt position: list of (passes, attempts, rate)."""
    seqs = [np.asarray(x) for x in seqs]
    n = max((len(x) for x in seqs), default=0)
    out = []
    for i in range(n):
        vals = [int(x[i]) for x in seqs if len(x) > i]
        out.append((sum(vals), len(vals), sum(vals) / len(vals)))
    return out
