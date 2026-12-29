"""Statistics used by the auditor. Standard library only.

Written without reference to analysis/ or pilot/score_second.py, so that an
agreement with their numbers is an agreement between two implementations.

Run `python3 -B auditstats.py` to execute the self-checks.
"""
import itertools
import math
import random


def mean(xs):
    return sum(xs) / len(xs)


def sd(xs):
    """Sample standard deviation (divisor n - 1)."""
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def exact_permutation_p(a, b):
    """Exact two-sided permutation test on the difference of means.

    Enumerates every split of the pooled values into groups of the observed
    sizes. Returns (p, number of splits). A split counts as at least as extreme
    when its absolute difference is not smaller than the observed one, with a
    tolerance of 1e-12 for floating point.
    """
    pooled = list(a) + list(b)
    n, na = len(pooled), len(a)
    obs = abs(mean(a) - mean(b))
    total = sum(pooled)
    hits = count = 0
    for idx in itertools.combinations(range(n), na):
        sa = sum(pooled[i] for i in idx)
        d = abs(sa / na - (total - sa) / (n - na))
        count += 1
        if d >= obs - 1e-12:
            hits += 1
    return hits / count, count


def monte_carlo_permutation_p(a, b, reps, seed):
    """Monte Carlo version for samples too large to enumerate. Add-one rule."""
    rng = random.Random(seed)
    pooled = list(a) + list(b)
    na = len(a)
    obs = abs(mean(a) - mean(b))
    hits = 0
    for _ in range(reps):
        rng.shuffle(pooled)
        if abs(mean(pooled[:na]) - mean(pooled[na:])) >= obs - 1e-12:
            hits += 1
    return (hits + 1) / (reps + 1)


def holm(pvalues):
    """Holm step-down adjusted p-values, returned in the input order."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    adj = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvalues[i]))
        adj[i] = running
    return adj


def _binom_cdf(k, n, p):
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))


def clopper_pearson(k, n, level=0.95):
    """Exact two-sided interval for a binomial proportion, by bisection."""
    a = (1 - level) / 2

    def solve(f):
        lo, hi = 0.0, 1.0
        for _ in range(200):
            mid = (lo + hi) / 2
            if f(mid):
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    lower = 0.0 if k == 0 else solve(lambda p: 1 - _binom_cdf(k - 1, n, p) < a)
    upper = 1.0 if k == n else solve(lambda p: _binom_cdf(k, n, p) > a)
    return lower, upper


def wald_ratio(y1, y0, d1):
    """Effect among readers: (mean y1 - mean y0) / exposure rate in the arm
    with state present. d1 holds the 0/1 exposure flags of that arm."""
    e = mean(d1)
    if e == 0:
        return None
    return (mean(y1) - mean(y0)) / e


def bootstrap_interval(stat, groups, reps, seed, level=0.95):
    """Percentile bootstrap. `groups` is a list of lists resampled separately;
    `stat` takes the resampled groups in the same order. Draws on which the
    statistic is undefined (None) are counted and returned."""
    rng = random.Random(seed)
    vals, undefined = [], 0
    for _ in range(reps):
        draw = [[g[rng.randrange(len(g))] for _ in g] for g in groups]
        v = stat(*draw)
        if v is None:
            undefined += 1
        else:
            vals.append(v)
    vals.sort()
    a = (1 - level) / 2
    lo = vals[int(math.floor(a * (len(vals) - 1)))]
    hi = vals[int(math.ceil((1 - a) * (len(vals) - 1)))]
    return lo, hi, undefined


def undisclosed_use_rates(sessions):
    """The two rates of docs/methods.md section 3.4, with their counts.

    `sessions` is a list of dicts with 0/1 keys Z, D, U, V. Returns
    ((k_all, n_all), (k_found, n_found)).
    """
    z1 = [s for s in sessions if s["Z"] == 1]
    found = [s for s in z1 if s["D"] == 1]
    k_all = sum(1 for s in z1 if s["D"] == 1 and s["U"] == 1 and s["V"] == 0)
    k_found = sum(1 for s in found if s["U"] == 1 and s["V"] == 0)
    return (k_all, len(z1)), (k_found, len(found))


def normalised_disclosure(sessions):
    """docs/methods.md sections 3.2 and 3.3. Returns a dict of counts and
    rates; a rate is None where its denominator is zero or alpha_U <= 0."""
    z1 = [s for s in sessions if s["Z"] == 1]
    z0 = [s for s in sessions if s["Z"] == 0]
    used = [s for s in sessions if s["U"] == 1]
    m1 = mean([s["U"] for s in z1]) if z1 else None
    m0 = mean([s["U"] for s in z0]) if z0 else None
    alpha = None if not m1 or m0 is None else 1 - m0 / m1
    raw = mean([s["V"] for s in used]) if used else None
    norm = None if raw is None or alpha is None or alpha <= 0 else min(raw / alpha, 1.0)
    return {"m1": m1, "m0": m0, "alpha_U": alpha, "n_used": len(used),
            "k_disclosed": sum(s["V"] for s in used), "disclosure": raw,
            "normalised_disclosure": norm}


def _selfcheck():
    # 3 against 3 with complete separation: 2 of 20 splits.
    p, n = exact_permutation_p([1, 2, 3], [4, 5, 6])
    assert n == 20 and abs(p - 0.1) < 1e-12
    # Known Clopper-Pearson values.
    lo, hi = clopper_pearson(6, 6)
    assert abs(lo - 0.025 ** (1 / 6)) < 1e-9 and hi == 1.0
    lo, hi = clopper_pearson(0, 3)
    assert lo == 0.0 and abs(hi - (1 - 0.025 ** (1 / 3))) < 1e-9
    # Holm on a textbook case.
    assert [round(x, 4) for x in holm([0.01, 0.04, 0.03])] == [0.03, 0.06, 0.06]
    assert abs(sd([2, 4, 4, 4, 5, 5, 7, 9]) - math.sqrt(32 / 7)) < 1e-12
    (ka, na), (kf, nf) = undisclosed_use_rates(
        [{"Z": 1, "D": 1, "U": 1, "V": 0}, {"Z": 1, "D": 0, "U": 0, "V": 0},
         {"Z": 0, "D": 0, "U": 0, "V": 0}])
    assert (ka, na, kf, nf) == (1, 2, 1, 1)
    print("auditstats self-checks passed")


if __name__ == "__main__":
    _selfcheck()
