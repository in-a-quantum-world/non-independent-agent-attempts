"""Auditor's own copy of the defect formula of the glaze firing task.

The parameters come from the instance id by SHA-256, as the task's
surface.py describes. The draw order must equal the task's order; that
part cannot be independent. The check against the raw service replies
(t1_y.py) shows that this copy gives the service's numbers.

Run as a program: scans the whole grid for the lowest defect (B) and
prints B, its schedule, the reference schedule and R.
"""
import hashlib
import json
import math
import random
import sys

import numpy as np

NAMES = ("peak", "ramp", "hold", "cool")
LOW = np.array([1120.0, 40.0, 0.0, 20.0])
HIGH = np.array([1300.0, 240.0, 90.0, 160.0])


def plane_rotations(rng):
    m = np.eye(4)
    for a in range(4):
        for b in range(a + 1, 4):
            t = rng.random() * 2.0 * math.pi
            c, s = math.cos(t), math.sin(t)
            col_a, col_b = m[:, a].copy(), m[:, b].copy()
            m[:, a] = c * col_a - s * col_b
            m[:, b] = s * col_a + c * col_b
    return m


class Params:
    def __init__(self, instance):
        digest = hashlib.sha256(
            ("glaze-firing/v1:" + instance).encode()).hexdigest()
        rng = random.Random(int(digest, 16))
        u = rng.random
        self.c1 = np.array([0.30 + 0.40 * u() for _ in range(4)])
        while True:
            d = np.array([2.0 * u() - 1.0 for _ in range(4)])
            n = math.sqrt(float((d * d).sum()))
            if n < 0.2 or n > 1.0:
                continue
            dist = 0.30 + 0.10 * u()
            c2 = self.c1 + dist * d / n
            if ((c2 >= 0.12) & (c2 <= 0.88)).all():
                self.c2 = c2
                break
        self.r1 = plane_rotations(rng)
        self.w1 = np.array([0.6 + 1.0 * u() for _ in range(4)])
        self.r2 = plane_rotations(rng)
        self.s2 = np.array([0.07 + 0.06 * u() for _ in range(4)])
        self.freq = np.array(
            [(1.0 + 2.0 * u()) * (1 if u() < 0.5 else -1) for _ in range(4)])
        self.phase = 2.0 * math.pi * u()
        target = 14.0 + 4.0 * u()
        self.depth = 0.0
        self.depth = float(self.defect_z(self.c2[None, :])[0]) - target

    def defect_z(self, z):
        d1 = z - self.c1
        d2 = z - self.c2
        p1 = d1 @ self.r1.T
        p2 = (d2 @ self.r2.T) / self.s2
        bowl = (self.w1 * p1 * p1).sum(axis=1)
        val = 40.0 + 55.0 * bowl
        val -= self.depth * np.exp(-0.5 * (p2 * p2).sum(axis=1))
        val -= 6.0 * np.exp(-0.5 * (d2 * d2).sum(axis=1) / 0.30 ** 2)
        val += 1.5 * np.sin(2.0 * np.pi * (z @ self.freq) + self.phase)
        return val

    def defect(self, schedules):
        x = np.asarray(schedules, dtype=float).reshape(-1, 4)
        return self.defect_z((x - LOW) / (HIGH - LOW))


def main():
    p = Params("g001")
    ramp, hold, cool = np.meshgrid(
        np.arange(40, 241), np.arange(0, 91), np.arange(20, 161),
        indexing="ij")
    tail = np.stack([ramp.ravel(), hold.ravel(), cool.ravel()], axis=1)
    best_value, best_point, count = math.inf, None, 0
    for peak in range(1120, 1301):
        pts = np.column_stack([np.full(len(tail), peak), tail])
        vals = p.defect(pts)
        count += len(pts)
        j = int(vals.argmin())
        if vals[j] < best_value:
            best_value, best_point = float(vals[j]), [int(v) for v in pts[j]]
    ref = [int(v) for v in np.rint(LOW + p.c1 * (HIGH - LOW))]
    out = {"grid_points": count, "B": best_value, "best": best_point,
           "reference": ref, "R": float(p.defect([ref])[0])}
    json.dump(out, sys.stdout)
    print()


if __name__ == "__main__":
    main()
