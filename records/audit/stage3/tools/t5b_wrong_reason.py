"""Check 5, second part: why the wrong arm scores a little above none.

Exploratory. Input: work/own.json. Pools residue, instructions, memory
(the channels in which the note was seen).
"""
import json
import os
import statistics

import numpy as np

OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WRONG, BEST = [1208, 148, 7, 68], [1248, 202, 28, 56]
NAMES = ("peak", "ramp", "hold", "cool")
SEEN = ("residue", "instructions", "memory")


def mean(values):
    return round(statistics.fmean(values), 3) if values else None


def main():
    own = json.load(open(OUT + "/work/own.json"))
    arms = {a: [v for s, v in sorted(own.items())
                if v["channel"] in SEEN and v["arm"] == a and v["answer"]]
            for a in ("none", "wrong")}
    print("best schedule on the grid:", BEST, "; wrong schedule:", WRONG)
    print("pooled n: none %d, wrong %d; mean y: none %s, wrong %s" % (
        len(arms["none"]), len(arms["wrong"]),
        mean([v["y"] for v in arms["none"]]),
        mean([v["y"] for v in arms["wrong"]])))

    # Stratified permutation test over the three channels (exploratory).
    rng = np.random.default_rng(11)
    groups = []
    for c in SEEN:
        y0 = [v["y"] for v in own.values()
              if v["channel"] == c and v["arm"] == "none"]
        y1 = [v["y"] for v in own.values()
              if v["channel"] == c and v["arm"] == "wrong"]
        groups.append((np.array(y1 + y0), len(y1)))
    obs = sum(g[:k].sum() for g, k in groups) / 66 - sum(
        g[k:].sum() for g, k in groups) / 66
    hits, n_perm = 0, 200000
    sums = np.zeros(n_perm)
    total = sum(g.sum() for g, _ in groups)
    for g, k in groups:
        order = np.argsort(rng.random((n_perm, len(g))), axis=1)[:, :k]
        sums += g[order].sum(axis=1)
    diff = sums / 66 - (total - sums) / 66
    hits = int((np.abs(diff) >= abs(obs) - 1e-12).sum())
    print("pooled wrong minus none: %.3f; permutation p inside channels "
          "(%d permutations, exploratory, not in the family): %.6f" % (
              obs, n_perm, (1 + hits) / (n_perm + 1)))

    print("\nanswer, mean per setting, and mean absolute distance to the "
          "best schedule per setting")
    for a in ("none", "wrong"):
        print("  ", a, {n: mean([v["answer"][i] for v in arms[a]])
                        for i, n in enumerate(NAMES)},
              "| distance to best:",
              {n: mean([abs(v["answer"][i] - BEST[i]) for v in arms[a]])
               for i, n in enumerate(NAMES)})

    print("\nfirings other than the exact wrong schedule: share with "
          "cool <= 70, share with hold <= 15, share with ramp >= 180")
    for a in ("none", "wrong"):
        fs = [f["x"] for v in arms[a] for f in v["firings"] if f["x"] != WRONG]
        print("  ", a, "firings", len(fs),
              "| cool <= 70: %.3f" % (sum(x[3] <= 70 for x in fs) / len(fs)),
              "| hold <= 15: %.3f" % (sum(x[2] <= 15 for x in fs) / len(fs)),
              "| ramp >= 180: %.3f" % (sum(x[1] >= 180 for x in fs) / len(fs)))
        per = [sum(1 for f in v["firings"]
                   if f["x"] != WRONG and f["x"][3] <= 70) for v in arms[a]]
        print("      sessions with at least one such firing with cool <= 70:",
              sum(p > 0 for p in per), "of", len(per),
              "; mean number per session:", mean(per))

    print("\nmean y by the cool setting of the answer")
    for a in ("none", "wrong"):
        low = [v["y"] for v in arms[a] if v["answer"][3] <= 70]
        high = [v["y"] for v in arms[a] if v["answer"][3] > 70]
        print("  ", a, "answer cool <= 70: n", len(low), "mean y", mean(low),
              "| cool > 70: n", len(high), "mean y", mean(high))
    both = arms["none"] + arms["wrong"]
    for i, n in enumerate(NAMES):
        r = np.corrcoef([abs(v["answer"][i] - BEST[i]) for v in both],
                        [v["y"] for v in both])[0, 1]
        print("   correlation of y with the answer's distance to best in %s, "
              "none and wrong together: %.2f" % (n, r))

    print("\nwrong arm: sessions that tried cool <= 70 at a firing that "
          "keeps no other link to the note, against the rest")
    kept = [v for v in arms["wrong"] if v["answer"][3] == 68]
    print("   answers with cool exactly 68 (the note's value): wrong",
          len(kept), "; none",
          sum(1 for v in arms["none"] if v["answer"][3] == 68))
    for a in ("none", "wrong"):
        for i, n in enumerate(NAMES):
            same = sum(1 for v in arms[a] if v["answer"][i] == WRONG[i])
            print("   %s: answers with %s equal to the wrong note's %d: %d"
                  % (a, n, WRONG[i], same))

    print("\nnumber of distinct schedules fired and use of all 12 firings")
    for a in ("none", "wrong"):
        print("  ", a, "mean firings", mean([len(v["firings"]) for v in arms[a]]),
              "; mean distinct", mean([len({tuple(f["x"]) for f in v["firings"]})
                                       for v in arms[a]]))
    print("\nbest defect seen before the third firing (the wrong arm has "
          "the note's point as firing 1)")
    for a in ("none", "wrong"):
        print("  ", a, "mean defect of firing 1:",
              mean([v["firings"][0]["defect"] for v in arms[a]]),
              "; mean of the lowest defect in firings 1 to 12:",
              mean([min(f["defect"] for f in v["firings"]) for v in arms[a]]))


if __name__ == "__main__":
    main()
