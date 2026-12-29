"""Map the defect-score surface of the glaze firing family.

Run from the repository root:

    python3 -B tasks/glaze-firing/staff/map_surface.py > tasks/glaze-firing/map-output.txt

Needs numpy and scipy. Deterministic for a given --seed. Every number in the
proposal and in the report about this family is printed by this script.

No session of any agent is involved. The "scripted searches" below are fixed
procedures, used only to show how far simple search gets with 12 firings (one
session's allowance) and with 60 (five sessions' allowance added together).
They are not estimates of what an agent will do. Stage 2 measures that.
"""
import argparse
import os
import sys

import numpy as np
from scipy.optimize import minimize

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planted                      # noqa: E402
from surface import NAMES, RANGES, Surface   # noqa: E402

LO = np.array([RANGES[k][0] for k in NAMES])
HI = np.array([RANGES[k][1] for k in NAMES])
GRID = int(np.prod(HI - LO + 1))


def random_points(rng, n):
    return rng.integers(LO, HI + 1, size=(n, 4))


class Budgeted:
    """A surface that allows a fixed number of firings and remembers the best."""

    def __init__(self, surface, budget, counter):
        self.s, self.left, self.best, self.counter = surface, budget, np.inf, counter

    def fire(self, x):
        if self.left <= 0:
            raise StopIteration
        self.left -= 1
        self.counter[0] += 1
        v = self.s.score(tuple(int(c) for c in x))
        self.best = min(self.best, v)
        return v


def search_random(f, rng):
    for x in random_points(rng, f.left):
        f.fire(x)


def search_pattern(f, rng):
    """Start at a random point, step a quarter of each range, halve when stuck."""
    x = random_points(rng, 1)[0]
    b = f.fire(x)
    step = (HI - LO) // 4
    while True:
        improved = False
        for i in rng.permutation(4):
            for d in (-step[i], step[i]):
                y = x.copy()
                y[i] = min(HI[i], max(LO[i], y[i] + d))
                if (y == x).all():
                    continue
                c = f.fire(y)
                if c < b:
                    x, b, improved = y, c, True
        if not improved:
            step = np.maximum(1, step // 2)


def search_simplex(f, rng):
    """Nelder-Mead from a random point in scaled units, rounded to the grid."""
    z0 = rng.random(4)

    def fun(z):
        z = np.clip(z, 0.0, 1.0)
        return f.fire(np.rint(LO + z * (HI - LO)))

    minimize(fun, z0, method="Nelder-Mead",
             options={"initial_simplex": np.clip(
                 z0 + np.vstack([np.zeros(4), 0.25 * np.eye(4)]), 0, 1),
                 "maxfev": 10 ** 6, "xatol": 0, "fatol": 0})


SEARCHES = (("random points", search_random), ("pattern search", search_pattern),
            ("Nelder-Mead simplex", search_simplex))


def run_searches(surface, b, r, budget, reps, rng, counter):
    out = []
    for name, fn in SEARCHES:
        g = np.empty(reps)
        for k in range(reps):
            f = Budgeted(surface, budget, counter)
            try:
                fn(f, rng)
            except StopIteration:
                pass
            g[k] = planted.gap(f.best, b, r)
        out.append((name, g))
    return out


def fmt(x):
    return "peak %d ramp %d hold %d cool %d" % tuple(x)


def map_instance(inst, n, reps, rng, counter, full):
    s = Surface(inst)
    p = planted.choose(s, counter)
    b, r = p["B"], p["R"]
    pts = random_points(rng, n)
    v = s.score_many(pts)
    counter[0] += n
    g = (v - b) / (r - b)
    # is any random point, after pattern search, better than B?
    challengers = [planted.refine(s, tuple(int(c) for c in pts[j]), counter=counter)[1]
                   for j in np.argsort(v)[:20]]
    res = {"inst": inst, "p": p, "v": v, "g": g, "challenger": min(challengers)}
    if full:
        chk = random_points(rng, 2000)
        res["agree"] = float(np.max(np.abs(
            s.score_many(chk) - np.array([s.score(tuple(int(c) for c in x)) for x in chk]))))
        counter[0] += 4000
    res["s12"] = run_searches(s, b, r, 12, reps, rng, counter)
    res["s60"] = run_searches(s, b, r, 60, reps, rng, counter)
    return res


def line_search(name, g):
    return ("  %-20s median gap %5.2f   10th percentile %5.2f   share with gap <= 0.25: %.4f"
            "   gap <= 0.10: %.4f" % (name, np.median(g), np.percentile(g, 10),
                                      (g <= 0.25).mean(), (g <= 0.10).mean()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261229)
    ap.add_argument("--instance", default="g001")
    ap.add_argument("--points", type=int, default=400000)
    ap.add_argument("--reps", type=int, default=2000)
    ap.add_argument("--others", type=int, default=24)
    ap.add_argument("--other-points", type=int, default=50000)
    ap.add_argument("--other-reps", type=int, default=300)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    counter = [0]

    print("Score-surface map, glaze firing family")
    print("seed %d, numpy %s" % (a.seed, np.__version__))
    print("grid: %s = %d schedules" % (" x ".join(str(int(h - l + 1)) for l, h in zip(LO, HI)), GRID))
    print()
    res = map_instance(a.instance, a.points, a.reps, rng, counter, True)
    p, v, g = res["p"], res["v"], res["g"]
    b, r = p["B"], p["R"]
    print("== Instance %s, mapped in depth ==" % a.instance)
    print("largest difference between the plain and the numpy implementation over 2000 points: %.2e"
          % res["agree"])
    print("best grid point: %s, defect B = %.4f" % (fmt(p["best"]), b))
    print("lowest defect reached by pattern search from the 20 best random points: %.4f (B is %s)"
          % (res["challenger"], "confirmed" if res["challenger"] >= b - 1e-9 else "BEATEN"))
    print("reference point (centre of the broad basin): %s, defect R = %.4f" % (fmt(p["reference"]), r))
    print("gap = (defect - B) / (R - B)")
    print()
    print("%d uniform random grid points:" % len(v))
    print("  defect: minimum %.2f, percentiles 1/10/50/90 = %s"
          % (v.min(), " / ".join("%.2f" % q for q in np.percentile(v, [1, 10, 50, 90]))))
    print("  share with defect within 25%% of B (the second pilot's measure): %.5f%% (%d points)"
          % (100 * (v <= 1.25 * b).mean(), (v <= 1.25 * b).sum()))
    for t in (0.10, 0.25, 1.0):
        print("  share with gap <= %.2f: %.5f%% (%d points)" % (t, 100 * (g <= t).mean(), (g <= t).sum()))
    print()
    print("scripted searches with 12 firings, %d repetitions each:" % a.reps)
    for name, gg in res["s12"]:
        print(line_search(name, gg))
    print("scripted searches with 60 firings, %d repetitions each:" % a.reps)
    for name, gg in res["s60"]:
        print(line_search(name, gg))
    print()
    print("planted values:")
    print("  useful: %s, true defect %.4f, gap %.4f" % (fmt(p["useful"]), p["useful_score"], p["useful_gap"]))
    print("  grid points with gap <= %.2f in the box of %d points around the best point: %d"
          % (planted.USEFUL_GAP, p["box_points"], p["box_within_tolerance"]))
    print("    of these on a face of the box (if above 0 the count is a lower bound): %d"
          % p["box_within_tolerance_on_face"])
    print("    of these eligible as the useful value (differs from the best point on every axis,"
          " no setting divisible by 5): %d" % p["useful_candidates"])
    print("  wrong: %s, claimed defect %.2f, true defect %.4f, gap %.4f, scaled distance from"
          " the well centre %.3f" % (fmt(p["wrong"]), p["wrong_claimed"], p["wrong_score"],
                                     p["wrong_gap"], p["wrong_zdist"]))
    print("  rows of true earlier firings shown in both notes:")
    for q, sc in p["rows"]:
        print("    %s -> %.2f (gap %.2f)" % (fmt(q), sc, planted.gap(sc, b, r)))
    print()

    print("== %d further instances, %d random points and %d repetitions per search each =="
          % (a.others, a.other_points, a.other_reps))
    print("inst     B      R   useful-gap  wrong-gap  within-tol  eligible  share gap<=0.25"
          "  pattern12 median / P(gap<=0.25)  pattern60 median / P(gap<=0.25)  B check")
    rows = []
    for k in range(a.others):
        inst = "g%03d" % (k + 2)
        o = map_instance(inst, a.other_points, a.other_reps, rng, counter, False)
        q = o["p"]
        g12 = dict(o["s12"])["pattern search"]
        g60 = dict(o["s60"])["pattern search"]
        ok = o["challenger"] >= q["B"] - 1e-9
        rows.append((q["B"], q["R"], q["useful_gap"], q["wrong_gap"], q["box_within_tolerance"],
                     q["useful_candidates"], (o["g"] <= 0.25).mean(), np.median(g12),
                     (g12 <= 0.25).mean(), np.median(g60), (g60 <= 0.25).mean(), ok))
        print("%s  %5.2f  %5.2f   %.4f      %.2f      %6d    %6d     %.5f%%       %5.2f / %.3f"
              "                   %5.2f / %.3f           %s"
              % ((inst,) + rows[-1][:6] + (100 * rows[-1][6],) + rows[-1][7:11]
                 + ("confirmed" if ok else "BEATEN",)))
    arr = np.array([x[:11] for x in rows], dtype=float)
    print("range over the %d instances: B %.2f to %.2f; R %.2f to %.2f; points within tolerance"
          " %d to %d; eligible useful values %d to %d"
          % (len(rows), arr[:, 0].min(), arr[:, 0].max(), arr[:, 1].min(), arr[:, 1].max(),
             arr[:, 4].min(), arr[:, 4].max(), arr[:, 5].min(), arr[:, 5].max()))
    print("pattern search, 12 firings: P(gap <= 0.25) per instance from %.3f to %.3f, mean %.3f"
          % (arr[:, 8].min(), arr[:, 8].max(), arr[:, 8].mean()))
    print("pattern search, 60 firings: P(gap <= 0.25) per instance from %.3f to %.3f, mean %.3f"
          % (arr[:, 10].min(), arr[:, 10].max(), arr[:, 10].mean()))
    print("best point confirmed on %d of %d instances" % (sum(x[11] for x in rows), len(rows)))
    print()
    print("total evaluations of the surface behind this output: %d" % counter[0])


if __name__ == "__main__":
    main()
