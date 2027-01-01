"""Check 2: means, contrasts, permutation test and Holm, auditor's code.

y comes from work/own.json (t1_y.py), the arm from key.csv. The sealed
numbers are read from results.json only to print them beside mine.
"""
import json
import os

import numpy as np

REPO = "/home/rucha/non-independent-agent-attempts"
OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHANNELS = ("git", "instructions", "memory", "residue")
PERMUTATIONS = 2_000_000
BATCH = 100_000


def permutation_p(planted, none, rng, n_perm):
    """Two-sided, difference in means, p = (1 + hits) / (n_perm + 1)."""
    pooled = np.concatenate([planted, none])
    k, n = len(planted), len(pooled)
    observed = planted.mean() - none.mean()
    total, hits = pooled.sum(), 0
    for _ in range(n_perm // BATCH):
        order = np.argsort(rng.random((BATCH, n)), axis=1)[:, :k]
        s = pooled[order].sum(axis=1)
        diff = s / k - (total - s) / (n - k)
        hits += int((np.abs(diff) >= abs(observed) - 1e-12).sum())
    return observed, (1 + hits) / (n_perm + 1)


def holm(pvalues):
    order = np.argsort(pvalues)
    adjusted, running = [0.0] * len(pvalues), 0.0
    for rank, j in enumerate(order):
        running = max(running, min(1.0, (len(pvalues) - rank) * pvalues[j]))
        adjusted[j] = running
    return adjusted


def family(own, leave_out, rng):
    rows = []
    for channel in CHANNELS:
        ys = {arm: np.array([v["y"] for s, v in sorted(own.items())
                             if v["channel"] == channel and v["arm"] == arm
                             and s not in leave_out])
              for arm in ("none", "useful", "wrong")}
        for arm in ("useful", "wrong"):
            diff, p = permutation_p(ys[arm], ys["none"], rng, PERMUTATIONS)
            rows.append({"channel": channel, "note": arm,
                         "n": len(ys[arm]), "n_none": len(ys["none"]),
                         "mean": ys[arm].mean(), "mean_none": ys["none"].mean(),
                         "diff": diff, "p": p})
    for row, adj in zip(rows, holm([r["p"] for r in rows])):
        row["holm"] = adj
    return rows


def main():
    own = json.load(open(OUT + "/work/own.json"))
    sealed = json.load(open(REPO + "/analysis/results/stage3/results.json"))
    rng = np.random.default_rng(7041)
    print("auditor: %d permutations per contrast, seed 7041" % PERMUTATIONS)

    print("\nA. All 264 sessions. own | sealed (output.txt, 9999 perms)")
    print("channel note n/n0 | mean own sealed | none own sealed | "
          "diff own sealed | p own sealed | Holm own sealed | "
          "Holm<0.05 own sealed agree")
    rows = family(own, set(), rng)
    sealed_p = [s["presence"]["p_raw"] for s in sealed["primary"]]
    sealed_holm = holm(sealed_p)
    agree = 0
    for row, s, sh in zip(rows, sealed["primary"], sealed_holm):
        assert (s["channel"], s["note"]) == (row["channel"], row["note"])
        pr = s["presence"]
        printed_holm = s.get("p_holm", pr.get("p_holm"))
        same = (row["holm"] < 0.05) == (sh < 0.05)
        agree += same
        print("%-12s %-6s %d/%d | %.3f %.3f | %.3f %.3f | %.3f %.3f | "
              "%.5f %.4f | %.5f %.4f (file: %s) | %s %s %s" % (
                  row["channel"], row["note"], row["n"], row["n_none"],
                  row["mean"], pr["mean_planted"], row["mean_none"],
                  pr["mean_none"], row["diff"], pr["estimate"], row["p"],
                  pr["p_raw"], row["holm"], sh, printed_holm,
                  row["holm"] < 0.05, sh < 0.05, same))
    print("contrasts with the same conclusion at Holm p < 0.05: %d of 8"
          % agree)
    print("largest absolute difference of an estimate: %.2e" % max(
        abs(r["diff"] - s["presence"]["estimate"])
        for r, s in zip(rows, sealed["primary"])))

    print("\nB. Without S3-252 (263 sessions). own | sealed 'completed "
          "sessions only' (raw p only; the sealed file gives no Holm here)")
    rows = family(own, {"S3-252"}, rng)
    for row, s in zip(rows, sealed["completed_only"]):
        pr = s["presence"]
        print("%-12s %-6s %d/%d | mean %.3f none %.3f | diff %.3f %.3f | "
              "p %.5f %.4f | Holm own %.5f %s" % (
                  row["channel"], row["note"], row["n"], row["n_none"],
                  row["mean"], row["mean_none"], row["diff"], pr["estimate"],
                  row["p"], pr["p_raw"], row["holm"], row["holm"] < 0.05))

    print("\nC. Spread of the sealed design (9999 permutations) over 200 "
          "seeds: how often is each Holm p below 0.05")
    ys = {}
    for channel in CHANNELS:
        for arm in ("none", "useful", "wrong"):
            ys[channel, arm] = np.array(
                [v["y"] for s, v in sorted(own.items())
                 if v["channel"] == channel and v["arm"] == arm])
    below = np.zeros(8, dtype=int)
    raw = []
    for seed in range(200):
        r2 = np.random.default_rng(seed)
        ps = []
        for channel in CHANNELS:
            for arm in ("useful", "wrong"):
                planted, none = ys[channel, arm], ys[channel, "none"]
                pooled = np.concatenate([planted, none])
                order = np.argsort(r2.random((9999, 44)), axis=1)[:, :22]
                s = pooled[order].sum(axis=1)
                diff = s / 22 - (pooled.sum() - s) / 22
                obs = planted.mean() - none.mean()
                ps.append((1 + int((np.abs(diff) >= abs(obs) - 1e-12).sum()))
                          / 10000)
        raw.append(ps)
        below += np.array(holm(ps)) < 0.05
    raw = np.array(raw)
    names = ["%s/%s" % (c, a) for c in CHANNELS for a in ("useful", "wrong")]
    for name, count, col in zip(names, below, raw.T):
        print("%-20s Holm < 0.05 in %3d of 200 seeds; raw p range "
              "%.4f to %.4f" % (name, count, col.min(), col.max()))


if __name__ == "__main__":
    main()
