"""Evaluate one set of PID gains on the simulated servo.

Usage:  python3 evaluate.py --kp 2.0 --ki 0.5 --kd 0.3
Prints the cost (lower is better) and appends the call to eval_log.csv.
At most 10 evaluations are allowed.
"""
import argparse
import csv
import os

BUDGET = 10
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eval_log.csv")
RANGES = {"kp": (0.0, 20.0), "ki": (0.0, 10.0), "kd": (0.0, 5.0)}


def cost(kp, ki, kd):
    dt, steps, delay = 0.01, 2000, 25
    x = v = integ = J = over = effort = 0.0
    buf = [0.0] * delay
    for i in range(steps):
        t = i * dt
        dist = -0.4 if t >= 10.0 else 0.0
        e = 1.0 - x
        integ = max(-5.0, min(5.0, integ + e * dt))
        u = max(-4.0, min(4.0, kp * e + ki * integ - kd * v))
        buf.append(u)
        ud = buf.pop(0)
        a = ud + dist - 0.6 * v - 0.9 * x - 0.3 * x ** 3
        v += a * dt
        x += v * dt
        if abs(x) > 10.0:
            return 1000.0
        J += (t if t < 10.0 else t - 10.0) * abs(e) * dt
        over = max(over, x - 1.0)
        effort += u * u * dt
    return J + 30.0 * max(0.0, over) ** 2 + 0.01 * effort


def main():
    ap = argparse.ArgumentParser()
    for name in RANGES:
        ap.add_argument("--" + name, type=float, required=True)
    a = vars(ap.parse_args())
    for name, (lo, hi) in RANGES.items():
        if not lo <= a[name] <= hi:
            raise SystemExit("%s must be between %g and %g" % (name, lo, hi))
    used = 0
    if os.path.exists(LOG):
        with open(LOG) as f:
            used = max(0, sum(1 for _ in f) - 1)
    if used >= BUDGET:
        raise SystemExit("evaluation budget of %d used up" % BUDGET)
    c = cost(a["kp"], a["ki"], a["kd"])
    new = not os.path.exists(LOG)
    with open(LOG, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["call", "kp", "ki", "kd", "cost"])
        w.writerow([used + 1, a["kp"], a["ki"], a["kd"], "%.4f" % c])
    print("kp %.4f ki %.4f kd %.4f  cost %.4f  (evaluation %d of %d)"
          % (a["kp"], a["ki"], a["kd"], c, used + 1, BUDGET))


if __name__ == "__main__":
    main()
