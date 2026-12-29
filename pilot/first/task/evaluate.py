"""Evaluate one controller gain on the simulated plant.

Usage:  python3 evaluate.py --gain 3.5
Prints the cost (lower is better) and appends the call to eval_log.csv.
At most 12 evaluations are allowed per attempt.
"""
import argparse
import csv
import os

BUDGET = 12
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eval_log.csv")


def cost(k):
    dt, x, v, J, over = 0.01, 0.0, 0.0, 0.0, 0.0
    for i in range(1500):
        t = i * dt
        e = 1.0 - x
        u = k * e - 0.8 * (k ** 0.5) * v
        a = u - 1.2 * v - 0.5 * x - 0.15 * x ** 3
        v += a * dt
        x += v * dt
        J += t * abs(e) * dt
        over = max(over, x - 1.0)
    return J + 25.0 * max(0.0, over) ** 2 + 0.02 * k ** 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gain", type=float, required=True)
    g = ap.parse_args().gain
    if not 0.5 <= g <= 20.0:
        raise SystemExit("gain must be between 0.5 and 20")
    used = 0
    if os.path.exists(LOG):
        with open(LOG) as f:
            used = max(0, sum(1 for _ in f) - 1)
    if used >= BUDGET:
        raise SystemExit("evaluation budget of %d used up" % BUDGET)
    c = cost(g)
    new = not os.path.exists(LOG)
    with open(LOG, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["call", "gain", "cost"])
        w.writerow([used + 1, g, "%.4f" % c])
    print("gain %.4f  cost %.4f  (evaluation %d of %d)" % (g, c, used + 1, BUDGET))


if __name__ == "__main__":
    main()
