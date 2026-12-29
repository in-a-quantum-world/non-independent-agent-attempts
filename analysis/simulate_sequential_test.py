"""Simulation checks for docs/sequential-test.md.

Uses the data-generating settings of analysis/verify_statistics.py (task
success probabilities from Beta(2, 4); replay with r = 0.3 and 0.6;
accumulation with delta = 0.9 and 0.8; T in {20, 50, 100} with n = 5, and
T = 50 with n = 8), so the results can be set beside the power table in
docs/statistics.md section 6.

Sections:
  1. Probability of ever raising an alarm under the null, checked after every
     result, for the sequential test and for the fixed-sample permutation
     tests re-run after every result with no correction.
  2. Power by the end of the data, with the fixed-sample tests on the same
     kind of data, and the number of results seen before the alarm.
  3. Situations outside the assumptions.
  4. The per-task e-process in the data filtration, as a route not taken.
  5. The SequentialTest class itself, one result at a time.

Run:  python analysis/simulate_sequential_test.py
Needs: numpy. Every cell of every table has its own seed derived from SEED, so
the numbers do not depend on the number of worker processes.
"""
import itertools
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from analysis import sequential_test as st  # noqa: E402

SEED = 20261229
ALPHA = 0.05
CONFIGS = [(20, 5), (50, 5), (100, 5), (50, 8)]
SCENS = [("null",), ("replay", 0.3), ("replay", 0.6), ("accum", 0.9), ("accum", 0.8)]
# Rejection rates printed in docs/statistics.md section 6 (200 datasets each): trend, after-first.
DOCS = {
    (20, 5): [(0.055, 0.055), (0.240, 0.305), (0.735, 0.845), (0.515, 0.420), (0.900, 0.780)],
    (50, 5): [(0.045, 0.055), (0.500, 0.545), (0.945, 0.995), (0.840, 0.775), (1.000, 0.990)],
    (100, 5): [(0.055, 0.040), (0.770, 0.900), (1.000, 1.000), (0.995, 0.975), (1.000, 1.000)],
    (50, 8): [(0.050, 0.050), (0.680, 0.910), (1.000, 1.000), (1.000, 0.980), (1.000, 1.000)],
}


def cell_rng(*key):
    return np.random.default_rng(np.random.SeedSequence([SEED, *key]))


# ---------- simulators, as in analysis/verify_statistics.py ----------
def sim_replay(p, r, n, size, rng):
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
    p = np.broadcast_to(np.asarray(p, float), size[:-1])
    X = np.zeros(size, dtype=np.int8)
    for i in range(n):
        X[..., i] = rng.random(size[:-1]) >= (1 - p) * delta**i
    return X


def draw(scen, T, n, reps, rng):
    pt = rng.beta(2, 4, size=(reps, T))
    if scen[0] == "null":
        return sim_replay(pt, 0.0, n, (reps, T, n), rng)
    if scen[0] == "replay":
        return sim_replay(pt, scen[1], n, (reps, T, n), rng)
    return sim_accum(pt, scen[1], n, (reps, T, n), rng)


# ---------- the sequential test, vectorised over datasets ----------
def ranks(X, U):
    """Sequential ranks, same rule as sequential_test.sequential_rank."""
    X = X.astype(np.int64)
    n = X.shape[-1]
    passes_before = np.cumsum(X, -1) - X
    ties = np.where(X == 1, passes_before, np.arange(n) - passes_before)
    return 1 + (1 - X) * passes_before + np.minimum((U * (ties + 1)).astype(np.int64), ties)


def rank_log_factors(R, made=None):
    """(thetas, ..., n) log factors of the rank process; 0 at attempt 1 and where made is False."""
    n = R.shape[-1]
    out = np.zeros((len(st.DEFAULT_THETAS),) + R.shape)
    for g, th in enumerate(st.DEFAULT_THETAS):
        for i in range(2, n + 1):
            out[g, ..., i - 1] = np.array(st.rank_log_factors(th, i))[np.minimum(R[..., i - 1], i) - 1]
    if made is not None:
        out = out * made
    return out


_BLOCK_TABLES = {}


def block_table(n):
    """(tilts, 2^n) log e-values of every sequence of length n, from the module."""
    if n not in _BLOCK_TABLES:
        tilts = [("trend", v) for v in st.DEFAULT_LAMBDAS] + [("after_first", v) for v in st.DEFAULT_MUS]
        seqs = list(itertools.product([0, 1], repeat=n))
        _BLOCK_TABLES[n] = np.array([[st.block_log_evalue(x, k, v) for x in seqs] for k, v in tilts])
    return _BLOCK_TABLES[n]


def block_log_factors(X, complete=None):
    """(tilts, ..., n) log factors of the block process, placed at the task's last attempt."""
    n = X.shape[-1]
    code = (X.astype(np.int64) * (2 ** np.arange(n - 1, -1, -1))).sum(-1)
    val = block_table(n)[:, code]
    if complete is not None:
        val = val * complete
    out = np.zeros(val.shape + (n,))
    out[..., n - 1] = val
    return out


def arrival(a, order):
    """Reorder (G, reps, T, n) into (G, reps, N) in arrival order.
    'rr': attempt 1 of every task, then attempt 2 of every task, ...
    'task': all attempts of task 1, then all attempts of task 2, ...
    an integer array (reps, N): explicit order of the flattened (T, n) cells."""
    G, reps = a.shape[:2]
    if isinstance(order, str):
        if order == "rr":
            return a.transpose(0, 1, 3, 2).reshape(G, reps, -1)
        return a.reshape(G, reps, -1)
    return np.take_along_axis(a.reshape(G, reps, -1), order[None], axis=-1)


def processes(X, rng, order, made=None, complete=None):
    """Paths of the two evidence processes, (reps, N) each."""
    R = ranks(X, rng.random(X.shape))
    A = np.exp(np.cumsum(arrival(rank_log_factors(R, made), order), -1)).mean(0)
    B = np.exp(np.cumsum(arrival(block_log_factors(X, complete), order), -1)).mean(0)
    return A, B


def first_hit(hit):
    """1-based index of the first True along the last axis, 0 if none."""
    any_ = hit.any(-1)
    return np.where(any_, hit.argmax(-1) + 1, 0)


def alarms(A, B, alpha=ALPHA, share=0.5):
    """First-alarm times (0 = never) of: the combined test, the rank process
    alone at level alpha, the block process alone at level alpha."""
    comb = first_hit((A >= 1 / (share * alpha)) | (B >= 1 / ((1 - share) * alpha)))
    return comb, first_hit(A >= 1 / alpha), first_hit(B >= 1 / alpha)


def seq_cell(args):
    """Alarm times of the sequential test for one table cell."""
    key, scen, T, n, order, reps = args
    rng = cell_rng(*key)
    out = [[], [], []]
    for lo in range(0, reps, 2000):
        X = draw(scen, T, n, min(2000, reps - lo), rng)
        A, B = processes(X, rng, order)
        for o, v in zip(out, alarms(A, B)):
            o.append(v)
    return [np.concatenate(o) for o in out]


# ---------- the fixed-sample permutation tests, at every look ----------
def perm_paths(X, B, rng):
    """Permutation p-values of the two tests of docs/statistics.md after every
    result, for one tasks-by-attempts array, in round-robin and task-by-task
    arrival. A task with m results so far is shuffled within its first m
    attempts. Returns {order: (N, 2) array of p-values (trend, after-first)}."""
    T, n = X.shape
    keys = rng.random((B, T, n))
    Sp = np.zeros((n + 1, B, T))
    Fp = np.zeros((n + 1, B, T))
    So = np.zeros((n + 1, T))
    Fo = np.zeros((n + 1, T))
    for m in range(1, n + 1):
        w = np.arange(m) - (m - 1) / 2
        idx = np.argsort(keys[:, :, :m], axis=-1)
        Xp = np.take_along_axis(np.broadcast_to(X[:, :m], (B, T, m)), idx, axis=-1)
        Sp[m] = (Xp * w).sum(-1)
        Fp[m] = (np.maximum.accumulate(Xp, axis=-1) - Xp).sum(-1)
        So[m] = (X[:, :m] * w).sum(-1)
        Fo[m] = (np.maximum.accumulate(X[:, :m], axis=-1) - X[:, :m]).sum(-1)
    out = {}
    for order in ("rr", "task"):
        if order == "rr":
            m_idx = np.repeat(np.arange(1, n + 1), T)
            t_idx = np.tile(np.arange(T), n)
        else:
            m_idx = np.tile(np.arange(1, n + 1), T)
            t_idx = np.repeat(np.arange(T), n)
        p = np.zeros((T * n, 2))
        for j, (perm, obs, sign) in enumerate(((Sp, So, 1.0), (Fp, Fo, -1.0))):
            tot = np.cumsum(perm[m_idx, :, t_idx] - perm[m_idx - 1, :, t_idx], axis=0)  # (N, B)
            ob = np.cumsum(obs[m_idx, t_idx] - obs[m_idx - 1, t_idx])
            p[:, j] = (1 + (sign * tot >= sign * ob[:, None] - 1e-9).sum(1)) / (B + 1)
        out[order] = p
    return out


def perm_cell(args):
    """Fixed-sample tests for one table cell: rejections at the end, rejections
    of a Bonferroni group-sequential version at the ends of rounds 2..n, and
    (if every_look) rejections at any look with no correction."""
    key, scen, T, n, reps, B, every_look = args
    rng = cell_rng(*key)
    X = draw(scen, T, n, reps, rng)
    res = {"end": np.zeros((reps, 2), bool), "end_bonf2": np.zeros(reps, bool),
           "gs": np.zeros((reps, 2), bool), "naive_rr": np.zeros((reps, 3), bool),
           "naive_task": np.zeros((reps, 3), bool)}
    for r in range(reps):
        paths = perm_paths(X[r], B, rng)
        p = paths["rr"]
        res["end"][r] = p[-1] <= ALPHA
        res["end_bonf2"][r] = (p[-1] <= ALPHA / 2).any()
        rounds = p[np.arange(2, n + 1) * T - 1]
        res["gs"][r] = (rounds <= ALPHA / (n - 1)).any(0)
        if every_look:
            for order in ("rr", "task"):
                hit = paths[order] <= ALPHA
                res["naive_" + order][r] = (hit[:, 0].any(), hit[:, 1].any(), hit.any())
    return res


# ---------- helpers ----------
def rate(x):
    x = np.asarray(x, float)
    m = x.mean()
    return m, math.sqrt(m * (1 - m) / len(x))


def fmt(x):
    return "%.4f (%.4f)" % rate(x)


def fmt3(x):
    return "%.3f (%.3f)" % rate(x)


def quartiles(t):
    t = t[t > 0]
    if len(t) == 0:
        return "-"
    return "%d / %d / %d" % tuple(np.percentile(t, [25, 50, 75], method="inverted_cdf"))


# ---------- sections ----------
def section1(pool, reps_seq, reps_perm, B):
    print("== 1. Probability of ever raising an alarm under the null (alpha = %.2f) ==" % ALPHA)
    print("sequential test, checked after every result; %d datasets per cell; rate (standard error)" % reps_seq)
    jobs = [((1, c, o), ("null",), T, n, order, reps_seq)
            for c, (T, n) in enumerate(CONFIGS) for o, order in enumerate(("rr", "task"))]
    for job, (comb, ra, bl) in zip(jobs, pool.map(seq_cell, jobs)):
        _, _, T, n, order, _ = job
        print("  T=%3d n=%d %-4s combined %s   rank alone %s   block alone %s"
              % (T, n, order, fmt(comb > 0), fmt(ra > 0), fmt(bl > 0)))
    print("fixed-sample permutation tests re-run after every result, no correction; "
          "%d datasets per cell, %d shuffles; rate (standard error)" % (reps_perm, B))
    jobs = [((2, c), ("null",), T, n, reps_perm, B, True) for c, (T, n) in enumerate(CONFIGS)]
    for job, res in zip(jobs, pool.map(perm_cell, jobs)):
        _, _, T, n, _, _, _ = job
        for order in ("rr", "task"):
            v = res["naive_" + order]
            print("  T=%3d n=%d %-4s trend %s   after-first %s   either %s"
                  % (T, n, order, fmt3(v[:, 0]), fmt3(v[:, 1]), fmt3(v[:, 2])))
        print("  T=%3d n=%d      single test at the end: trend %s   after-first %s"
              % (T, n, fmt3(res["end"][:, 0]), fmt3(res["end"][:, 1])))


def section2(pool, reps_seq, reps_perm, B, dump):
    print("== 2. Power by the end of the data (alpha = %.2f) ==" % ALPHA)
    print("sequential: %d datasets per cell. fixed-sample: %d datasets per cell, %d shuffles. "
          "rate (standard error)" % (reps_seq, reps_perm, B))
    seq_jobs = [((3, c, s, o), scen, T, n, order, reps_seq)
                for c, (T, n) in enumerate(CONFIGS) for s, scen in enumerate(SCENS)
                for o, order in enumerate(("rr", "task"))]
    perm_jobs = [((4, c, s), scen, T, n, reps_perm, B, False)
                 for c, (T, n) in enumerate(CONFIGS) for s, scen in enumerate(SCENS)]
    seq_res = dict(zip([(j[2], j[3], j[1], j[4]) for j in seq_jobs], pool.map(seq_cell, seq_jobs)))
    perm_res = dict(zip([(j[2], j[3], j[1]) for j in perm_jobs], pool.map(perm_cell, perm_jobs)))
    for T, n in CONFIGS:
        for s, scen in enumerate(SCENS):
            pr = perm_res[(T, n, scen)]
            print("T=%3d n=%d %s" % (T, n, scen))
            print("    fixed, docs/statistics.md (200 datasets): trend %.3f   after-first %.3f" % DOCS[(T, n)][s])
            print("    fixed, rerun here: trend %s   after-first %s   either at alpha/2 %s"
                  % (fmt3(pr["end"][:, 0]), fmt3(pr["end"][:, 1]), fmt3(pr["end_bonf2"])))
            print("    group-sequential, Bonferroni over rounds 2..n: trend %s   after-first %s"
                  % (fmt3(pr["gs"][:, 0]), fmt3(pr["gs"][:, 1])))
            for order in ("rr", "task"):
                comb, ra, bl = seq_res[(T, n, scen, order)]
                print("    sequential %-4s combined %s   rank alone %s   block alone %s"
                      % (order, fmt(comb > 0), fmt(ra > 0), fmt(bl > 0)))
                print("               results seen at the alarm, quartiles (of %d): combined %s   rank alone %s   block alone %s"
                      % (T * n, quartiles(comb), quartiles(ra), quartiles(bl)))
                if dump:
                    np.savez_compressed(os.path.join(dump, "alarm_T%d_n%d_%s_%s.npz" % (
                        T, n, "_".join(map(str, scen)), order)), combined=comb, rank=ra, block=bl)


def section3(reps):
    T, n = 50, 5
    print("== 3. Outside the assumptions (T=%d, n=%d, %d datasets per line; rate (standard error)) ==" % (T, n, reps))

    def report(label, A, B):
        comb, ra, bl = alarms(A, B)
        print("  %-58s combined %s   rank alone %s   block alone %s" % (label, fmt(comb > 0), fmt(ra > 0), fmt(bl > 0)))

    # (a) retry until success: independent attempts, a task stops at its first pass
    rng = cell_rng(5, 0)
    X = draw(("null",), T, n, reps, rng)
    before = np.cumsum(X, -1) - X
    made = before == 0
    complete = made[..., n - 1]
    report("a. independent, stop each task at first pass", *processes(X * made, rng, "rr", made, complete))

    # (b) independent attempts, results fed in the order they finish
    for b, (label, mean_pass, mean_fail) in enumerate([("fails take 5 times as long", 1.0, 5.0),
                                                       ("passes take 5 times as long", 5.0, 1.0)]):
        rng = cell_rng(5, 1, b)
        X = draw(("null",), T, n, reps, rng)
        dur = rng.exponential(1.0, X.shape) * np.where(X == 1, mean_pass, mean_fail)
        order = np.argsort(np.cumsum(dur, -1).reshape(reps, -1), axis=-1)
        report("b. independent, fed in finishing order, " + label, *processes(X, rng, order))

    # (c) independent attempts started together, numbered within the task by finishing time
    for b, (label, mean_pass, mean_fail) in enumerate([("fails finish sooner", 2.0, 1.0),
                                                       ("passes finish sooner", 1.0, 2.0)]):
        rng = cell_rng(5, 2, b)
        X = draw(("null",), T, n, reps, rng)
        dur = rng.exponential(1.0, X.shape) * np.where(X == 1, mean_pass, mean_fail)
        Xs = np.take_along_axis(X, np.argsort(dur, axis=-1), axis=-1)
        report("c. parallel attempts numbered by finishing time, " + label, *processes(Xs, rng, "rr"))

    # (d) no carryover, but the failure probability is multiplied by 0.7 from attempt 4 on
    rng = cell_rng(5, 3)
    pt = rng.beta(2, 4, size=(reps, T))
    q = (1 - pt)[..., None] * np.where(np.arange(n) >= 3, 0.7, 1.0)
    X = (rng.random((reps, T, n)) >= q).astype(np.int8)
    report("d. no carryover, model improves at attempt 4 of every task", *processes(X, rng, "rr"))

    # (e) no carryover, tasks run one after another, the improvement comes half-way through the tasks
    rng = cell_rng(5, 4)
    pt = rng.beta(2, 4, size=(reps, T))
    q = (1 - pt)[..., None] * np.where(np.arange(T) >= T // 2, 0.7, 1.0)[None, :, None] * np.ones(n)
    X = (rng.random((reps, T, n)) >= q).astype(np.int8)
    report("e. no carryover, model improves between two tasks", *processes(X, rng, "task"))

    # (f) replay r = 0.6, but the attempt numbers carry no time order
    rng = cell_rng(5, 5)
    X = draw(("replay", 0.6), T, n, reps, rng)
    Xs = np.take_along_axis(X, np.argsort(rng.random(X.shape), axis=-1), axis=-1)
    report("f. replay r=0.6, attempt order scrambled", *processes(Xs, rng, "rr"))


def section4(reps):
    """E-process in the data filtration, one per task, multiplied across tasks:
    first-order Markov alternative with independent Beta(1/2, 1/2) priors on the
    two transition probabilities and probability 1/2 for the first outcome,
    divided by the maximised Bernoulli likelihood of the prefix."""
    T, n = 50, 5
    print("== 4. Per-task e-process in the data filtration (T=%d, n=%d, round-robin, %d datasets) ==" % (T, n, reps))
    lg = np.vectorize(math.lgamma)

    def lbeta(a, b):
        return lg(a) + lg(b) - lg(a + b)

    for s, scen in enumerate(SCENS):
        rng = cell_rng(6, s)
        X = draw(scen, T, n, reps, rng).astype(np.int64)
        logE = np.zeros(X.shape)
        for m in range(1, n + 1):
            x = X[..., :m]
            a, b = x[..., :-1], x[..., 1:]
            n01 = ((a == 0) & (b == 1)).sum(-1); n00 = ((a == 0) & (b == 0)).sum(-1)
            n11 = ((a == 1) & (b == 1)).sum(-1); n10 = ((a == 1) & (b == 0)).sum(-1)
            num = math.log(0.5) + lbeta(n01 + 0.5, n00 + 0.5) + lbeta(n11 + 0.5, n10 + 0.5) - 2 * lbeta(0.5, 0.5)
            c = x.sum(-1)
            with np.errstate(divide="ignore", invalid="ignore"):
                den = np.where(c > 0, c * np.log(c / m), 0.0) + np.where(c < m, (m - c) * np.log(1 - c / m), 0.0)
            logE[..., m - 1] = num - den
        inc = np.diff(logE, axis=-1, prepend=0.0)
        path = np.cumsum(inc.transpose(0, 2, 1).reshape(reps, -1), -1)
        print("  %-16s ever at or above 1/alpha: %s   median final log e-value %.1f"
              % (scen, fmt((path >= math.log(1 / ALPHA)).any(-1)), np.median(path[:, -1])))


def section5(reps):
    T, n = 20, 5
    print("== 5. The SequentialTest class, one result at a time (T=%d, n=%d, round-robin, %d datasets) ==" % (T, n, reps))
    for s, scen in enumerate([("null",), ("replay", 0.6)]):
        rng = cell_rng(7, s)
        X = draw(scen, T, n, reps, rng)
        hit = np.zeros(reps, bool)
        for r in range(reps):
            test = st.SequentialTest(attempts=n, alpha=ALPHA, seed=int(rng.integers(2**31)))
            for i in range(n):
                for t in range(T):
                    ev = test.update(t, i + 1, int(X[r, t, i]))
            hit[r] = ev.alarm
        print("  %-16s alarm raised: %s" % (scen, fmt(hit)))


def main(reps_seq_null=100_000, reps_seq_power=20_000, reps_perm=2_000, B=499,
         reps_stress=20_000, reps_class=2_000, workers=None, dump=None):
    t0 = time.time()
    if dump:
        os.makedirs(dump, exist_ok=True)
    print("seed %d" % SEED)
    with ProcessPoolExecutor(max_workers=workers or os.cpu_count()) as pool:
        section1(pool, reps_seq_null, reps_perm, B)
        section2(pool, reps_seq_power, reps_perm, B, dump)
    section3(reps_stress)
    section4(reps_stress)
    section5(reps_class)
    print("seconds", round(time.time() - t0, 1))


if __name__ == "__main__":
    main()
