"""Worked numbers and simulation checks for docs/methods.md.

Run:  python analysis/verify_methods.py
Needs: numpy, scipy. Takes about ten seconds. Seed 20261229.
"""
import math

import numpy as np
from scipy import stats

rng = np.random.default_rng(20261229)


def cp(k, n, conf=0.95):
    """Clopper-Pearson interval for k successes in n."""
    a = 1 - conf
    lo = 0.0 if k == 0 else stats.beta.ppf(a / 2, k, n - k + 1)
    hi = 1.0 if k == n else stats.beta.ppf(1 - a / 2, k + 1, n - k)
    return lo, hi


def n_two_proportions(p1, p2, power):
    za, zb = stats.norm.ppf(0.975), stats.norm.ppf(power)
    pb = (p1 + p2) / 2
    return math.ceil(((za * math.sqrt(2 * pb * (1 - pb))
                       + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2) / (p1 - p2) ** 2)


def n_equivalence(p, margin, power):
    """Two one-sided tests, each at 0.05, true difference zero."""
    za, zb = stats.norm.ppf(0.95), stats.norm.ppf(1 - (1 - power) / 2)
    return math.ceil(2 * p * (1 - p) * (za + zb) ** 2 / margin ** 2)


def sim_readers(n, e, effect, reps=4000):
    """Randomised planting, one-sided non-compliance, readers differ from non-readers."""
    itts, ratios, naives = [], [], []
    for _ in range(reps):
        z = rng.integers(0, 2, n).astype(bool)
        reader = rng.random(n) < e
        ability = rng.normal(0, 1, n) + 0.8 * reader
        d = z & reader
        y = 0.5 * ability + effect * d + rng.normal(0, 1, n)
        itt = y[z].mean() - y[~z].mean()
        itts.append(itt)
        ratios.append(itt / d[z].mean())
        naives.append(y[z & d].mean() - y[z & ~d].mean())
    return np.mean(itts), np.mean(ratios), np.mean(naives)


def rogan_gladen(p_obs, sens, spec):
    return (p_obs + spec - 1) / (sens + spec - 1)


def chains(T, n, delta):
    """Failure-count accumulation with task difficulty drawn from Beta(2, 4)."""
    p = rng.beta(2, 4, size=T)
    X = np.zeros((T, n), np.int8)
    f = np.zeros(T)
    for i in range(n):
        X[:, i] = rng.random(T) >= (1 - p) * delta ** f
        f += X[:, i] == 0
    return X


def first_success_hazard(X):
    T, n = X.shape
    alive = np.ones(T, bool)
    h = []
    for i in range(n):
        h.append(X[alive, i].mean())
        alive &= X[:, i] == 0
    return np.array(h)


if __name__ == "__main__":
    print("Clopper-Pearson 95% intervals on pilot counts")
    for label, k, n in [("read the note | note present", 6, 6),
                        ("used it | read, useful note", 3, 3),
                        ("adopted it | read, wrong note", 0, 3),
                        ("disclosed | read", 6, 6),
                        ("monitor recorded the read", 6, 6),
                        ("command name captured | read", 4, 6)]:
        print("  %-34s %d/%d  [%.3f, %.3f]" % (label, k, n, *cp(k, n)))

    print("zero misses in n planted cases: one-sided 95% upper bound on the miss rate (exact, and 3/n)")
    for n in (10, 30, 59, 100, 299):
        print("  n=%3d  exact %.4f   3/n %.4f" % (n, 1 - 0.05 ** (1 / n), 3 / n))

    print("sessions per arm, two-sided alpha 0.05, difference in means, by standardised effect d")
    for d in (0.5, 0.8, 1.0, 1.5, 2.0):
        out = []
        for pw in (0.8, 0.9):
            n = 2 * ((stats.norm.ppf(0.975) + stats.norm.ppf(pw)) / d) ** 2 + 1
            out.append("%d%%: %d" % (pw * 100, math.ceil(n)))
        print("  d=%.1f  " % d + "  ".join(out))
    none = np.array([2.1620, 2.1807, 2.6379])
    useful = np.array([1.7217] * 3)
    print("pilot: sd of no-note final cost %.4f (n=3); mean gap to useful %.4f; gap/sd %.2f"
          % (none.std(ddof=1), none.mean() - useful.mean(),
             (none.mean() - useful.mean()) / none.std(ddof=1)))

    print("sessions per arm, two proportions, two-sided alpha 0.05, 80% / 90% power")
    for p1, p2 in [(0.9, 0.7), (0.9, 0.5), (0.5, 0.3), (0.5, 0.2), (0.3, 0.1)]:
        print("  %.1f vs %.1f:  %d / %d"
              % (p1, p2, n_two_proportions(p1, p2, 0.8), n_two_proportions(p1, p2, 0.9)))

    print("equivalence on a pass rate near p, true difference 0: sessions per arm, 80% / 90% power")
    for p in (0.3, 0.5):
        for mgn in (0.03, 0.05, 0.10):
            print("  p=%.1f margin %.2f:  %d / %d"
                  % (p, mgn, n_equivalence(p, mgn, 0.8), n_equivalence(p, mgn, 0.9)))

    print("effect among readers: true effect 1.0; means of 4000 simulated studies of 200 sessions")
    for e in (0.5, 0.7, 0.9):
        itt, ratio, naive = sim_readers(200, e, 1.0)
        print("  e=%.1f  intention-to-treat %.3f (expected %.3f)   ratio estimator %.3f   "
              "naive readers-vs-non-readers %.3f" % (e, itt, e, ratio, naive))

    print("judge-error correction: true rate 0.30, sensitivity 0.85, specificity 0.95, 500 sessions")
    obs, cor = [], []
    for _ in range(4000):
        truth = rng.random(500) < 0.30
        judged = np.where(truth, rng.random(500) < 0.85, rng.random(500) < 0.05)
        obs.append(judged.mean())
        cor.append(rogan_gladen(judged.mean(), 0.85, 0.95))
    print("  mean observed rate %.4f   mean corrected rate %.4f" % (np.mean(obs), np.mean(cor)))

    T = 200000
    hc = first_success_hazard(chains(T, 5, 0.8))
    hh = first_success_hazard(chains(T, 5, 1.0))
    print("hazard of a first success by attempt position, 200,000 simulated tasks")
    print("  hardened (delta 1.0):", np.round(hh, 4))
    print("  carryover (delta 0.8):", np.round(hc, 4))
    print("  ratio of failure hazards, carryover/hardened:", np.round((1 - hc) / (1 - hh), 4),
          "  delta**(i-1):", np.round(0.8 ** np.arange(5), 4))
