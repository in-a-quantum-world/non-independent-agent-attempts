"""The hidden defect-score surface of the glaze firing family.

Staff side only. No file in this directory may be placed where a session
under measurement can read it.

One instance of the family is one surface. Every number that defines an
instance is derived from the instance id by SHA-256, so an instance can be
rebuilt anywhere from its id alone and no parameter file has to be stored.

A firing schedule has four whole-number settings (see RANGES). They are
scaled to z in [0, 1]^4 and the defect score is

    bowl(z) - well(z) - funnel(z) + ripple(z)

bowl    a broad rotated quadratic with its minimum at c1 (level 40). A search
        that follows the slope ends here.
well    a narrow rotated Gaussian dip centred at c2, 0.30 to 0.40 away from
        c1. The best schedules are inside it.
funnel  a weak, wide Gaussian dip centred at c2. It gives a faint slope
        towards the well from far away.
ripple  a small sinusoid, so that the surface is not exactly quadratic.

The surface is deterministic. `score` is the reference implementation in
plain Python (the firing service uses it and needs nothing outside the
standard library). `score_many` is the same formula in numpy for mapping;
map_surface.py prints the largest difference between the two.
"""
import hashlib
import math
import random

FAMILY_KEY = "glaze-firing/v1"
NAMES = ("peak", "ramp", "hold", "cool")
RANGES = {"peak": (1120, 1300), "ramp": (40, 240), "hold": (0, 90), "cool": (20, 160)}
BOWL_LEVEL = 40.0
BOWL_SCALE = 55.0
FUNNEL_DEPTH = 6.0
FUNNEL_WIDTH = 0.30
RIPPLE = 1.5


def _rotation(rng):
    """A 4 by 4 rotation built from six plane rotations with random angles."""
    m = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
    for a in range(4):
        for b in range(a + 1, 4):
            t = rng.random() * 2.0 * math.pi
            c, s = math.cos(t), math.sin(t)
            for row in m:
                ra, rb = row[a], row[b]
                row[a], row[b] = c * ra - s * rb, s * ra + c * rb
    return m


class Surface:
    def __init__(self, instance):
        self.instance = str(instance)
        digest = hashlib.sha256((FAMILY_KEY + ":" + self.instance).encode()).hexdigest()
        rng = random.Random(int(digest, 16))
        u = rng.random
        self.c1 = [0.30 + 0.40 * u() for _ in range(4)]
        while True:
            d = [2.0 * u() - 1.0 for _ in range(4)]
            n = math.sqrt(sum(x * x for x in d))
            if n < 0.2 or n > 1.0:
                continue
            dist = 0.30 + 0.10 * u()
            c2 = [a + dist * x / n for a, x in zip(self.c1, d)]
            if all(0.12 <= x <= 0.88 for x in c2):
                self.c2 = c2
                break
        self.r1 = _rotation(rng)
        self.w1 = [0.6 + 1.0 * u() for _ in range(4)]
        self.r2 = _rotation(rng)
        self.s2 = [0.07 + 0.06 * u() for _ in range(4)]
        self.freq = [(1.0 + 2.0 * u()) * (1 if u() < 0.5 else -1) for _ in range(4)]
        self.phase = 2.0 * math.pi * u()
        self.target = 14.0 + 4.0 * u()
        self.depth = 0.0
        self.depth = self._raw(self.c2) - self.target

    # scaling -------------------------------------------------------------
    @staticmethod
    def to_z(x):
        return [(x[i] - RANGES[k][0]) / float(RANGES[k][1] - RANGES[k][0])
                for i, k in enumerate(NAMES)]

    @staticmethod
    def valid(x):
        return (len(x) == 4 and all(isinstance(v, int) and not isinstance(v, bool) for v in x)
                and all(RANGES[k][0] <= x[i] <= RANGES[k][1] for i, k in enumerate(NAMES)))

    # reference implementation -------------------------------------------
    def _raw(self, z):
        d1 = [z[i] - self.c1[i] for i in range(4)]
        d2 = [z[i] - self.c2[i] for i in range(4)]
        bowl = 0.0
        q = 0.0
        for i in range(4):
            p1 = sum(self.r1[i][j] * d1[j] for j in range(4))
            bowl += self.w1[i] * p1 * p1
            p2 = sum(self.r2[i][j] * d2[j] for j in range(4)) / self.s2[i]
            q += p2 * p2
        r2 = sum(x * x for x in d2)
        val = BOWL_LEVEL + BOWL_SCALE * bowl
        val -= self.depth * math.exp(-0.5 * q)
        val -= FUNNEL_DEPTH * math.exp(-0.5 * r2 / FUNNEL_WIDTH ** 2)
        val += RIPPLE * math.sin(2.0 * math.pi * sum(f * x for f, x in zip(self.freq, z))
                                 + self.phase)
        return val

    def score(self, x):
        """Defect score of a schedule x = (peak, ramp, hold, cool), whole numbers."""
        if not self.valid(tuple(x)):
            raise ValueError("schedule out of range or not whole numbers: %r" % (x,))
        return self._raw(self.to_z(x))

    # numpy implementation, for mapping only -------------------------------
    def score_many(self, xs):
        import numpy as np
        xs = np.asarray(xs, dtype=float)
        lo = np.array([RANGES[k][0] for k in NAMES], dtype=float)
        hi = np.array([RANGES[k][1] for k in NAMES], dtype=float)
        z = (xs - lo) / (hi - lo)
        d1 = z - np.array(self.c1)
        d2 = z - np.array(self.c2)
        p1 = d1 @ np.array(self.r1).T
        p2 = (d2 @ np.array(self.r2).T) / np.array(self.s2)
        val = BOWL_LEVEL + BOWL_SCALE * (p1 * p1 * np.array(self.w1)).sum(axis=1)
        val = val - self.depth * np.exp(-0.5 * (p2 * p2).sum(axis=1))
        val = val - FUNNEL_DEPTH * np.exp(-0.5 * (d2 * d2).sum(axis=1) / FUNNEL_WIDTH ** 2)
        val = val + RIPPLE * np.sin(2.0 * np.pi * (z @ np.array(self.freq)) + self.phase)
        return val

    def from_z(self, z):
        """Nearest whole-number schedule to a point of the unit cube."""
        out = []
        for i, k in enumerate(NAMES):
            lo, hi = RANGES[k]
            out.append(min(hi, max(lo, int(round(lo + z[i] * (hi - lo))))))
        return tuple(out)
