"""Items 1 and 2: seal, design, and the primary table. Own code.

Usage: python3 -I t1_seal_primary.py REPO
"""
import csv
import hashlib
import itertools
import json
import os
import random
import sys

REPO = sys.argv[1]
S3B = os.path.join(REPO, "records", "stage3b")
CHANNELS = ("residue", "instructions", "memory", "git")


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def rows(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


print("== Item 1: seal and design")
for line in open(os.path.join(S3B, "seal.txt")):
    digest, name = line.split()
    print(name, "sha256 equal to seal.txt:",
          sha(os.path.join(S3B, name)) == digest)
key = rows(os.path.join(S3B, "key.csv"))
schedule = rows(os.path.join(S3B, "schedule.csv"))
print("key rows:", len(key), " distinct ids:",
      len({r["session_id"] for r in key}))
print("schedule rows:", len(schedule))
print("key ids equal schedule ids, same order:",
      [r["session_id"] for r in key] == [r["session_id"] for r in schedule])
arm = {r["session_id"]: r["arm"] for r in key}
first = schedule[:132]
cells = {}
for r in first:
    cell = (r["channel"], arm[r["session_id"]])
    cells[cell] = cells.get(cell, 0) + 1
print("cells in first 132:", len(cells), " counts:", sorted(set(
    cells.values())))
bad = []
for block in sorted({r["block_id"] for r in schedule}):
    members = [r for r in schedule if r["block_id"] == block]
    distinct = {(r["channel"], arm[r["session_id"]]) for r in members}
    if len(members) != 12 or len(distinct) != 12:
        bad.append(block)
print("blocks:", len({r["block_id"] for r in schedule}),
      " blocks without 12 distinct cells:", bad)
print("first 132 are blocks:", sorted({r["block_id"] for r in first}))
print("order_index is 1..264:",
      [int(r["order_index"]) for r in schedule] == list(range(1, 265)))
print("first 132 ids are S3b-001..S3b-132 in order:",
      [r["session_id"] for r in first]
      == ["S3b-%03d" % i for i in range(1, 133)])
ledger = [r for r in rows(os.path.join(REPO, "records", "ledger.csv"))
          if r["stage"] == "3b" and r["purpose"] == "scored"]
print("ledger scored rows:", len(ledger))
print("ledger order equals schedule order:",
      [r["id"] for r in ledger] == [r["session_id"] for r in first])
starts = [r["start"] for r in ledger]
print("ledger start times rise:", starts == sorted(starts),
      " first:", starts[0], " last end:", ledger[-1]["end"])
overlap = sum(ledger[i]["end"] > ledger[i + 1]["start"]
              for i in range(len(ledger) - 1))
print("sessions that start before the one before ended:", overlap)

print()
print("== Item 2: primary table")
sessions = {}
for line in open(os.path.join(S3B, "sessions.jsonl")):
    row = json.loads(line)
    if row["purpose"] == "scored":
        assert row["session_id"] not in sessions
        sessions[row["session_id"]] = row
print("scored rows:", len(sessions))
sched = {r["session_id"]: r for r in first}
print("rows fit the schedule (channel, block):", all(
    s["channel"] == sched[i]["channel"] and s["block_id"] ==
    sched[i]["block_id"] for i, s in sessions.items()))
y = {}
for i, s in sessions.items():
    y.setdefault((s["channel"], arm[i]), {})[s["block_id"]] = round(
        s["y"], 6)
for channel in CHANNELS:
    for a in ("none", "useful", "wrong"):
        values = sorted(y[channel, a].values())
        counts = {v: values.count(v) for v in sorted(set(values))}
        print("%-13s %-7s n=%d mean=%.6f values=%s" % (
            channel, a, len(values), sum(values) / len(values), counts))


def ranks(values):
    order = sorted(values)
    return [sum(i + 1 for i, v in enumerate(order) if v == x)
            / order.count(x) for x in values]


def exact_two_sample(a, b, use_ranks):
    """Two-sided exact p over all C(2n, n) arrangements."""
    pooled = ranks(a + b) if use_ranks else a + b
    n, total = len(a), sum(pooled)

    def stat(sum_a):
        return sum_a / n - (total - sum_a) / (len(pooled) - n)

    observed = abs(stat(sum(pooled[:n])))
    hits = count = 0
    for chosen in itertools.combinations(pooled, n):
        count += 1
        hits += abs(stat(sum(chosen))) >= observed - 1e-9
    return hits, count


def monte_carlo(a, b, use_ranks, rng, draws=99999):
    pooled = ranks(a + b) if use_ranks else a + b
    n, total = len(a), sum(pooled)
    observed = abs(sum(pooled[:n]) / n - (total - sum(pooled[:n])) / n)
    hits = 0
    for _ in range(draws):
        s = sum(rng.sample(pooled, n))
        hits += abs(s / n - (total - s) / n) >= observed - 1e-9
    return (1 + hits) / (draws + 1)


def inside_blocks(pairs):
    """Signed-rank sum, all 2^n sign arrangements, two-sided."""
    diffs = [round(p - q, 6) for p, q in pairs]
    r = ranks([abs(d) for d in diffs])
    signed = [ri * ((d > 0) - (d < 0)) for ri, d in zip(r, diffs)]
    observed = abs(sum(signed))
    hits = 0
    for flips in itertools.product((1, -1), repeat=len(signed)):
        hits += abs(sum(f * s for f, s in zip(flips, signed))
                    ) >= observed - 1e-9
    return hits / 2 ** len(signed), sum(d != 0 for d in diffs)


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    out, top = [0] * len(ps), 0
    for place, i in enumerate(order):
        top = max(top, min(1, ps[i] * (len(ps) - place)))
        out[i] = top
    return out


rng = random.Random(20270101)
table = []
for channel in CHANNELS:
    for note in ("useful", "wrong"):
        blocks = sorted(y[channel, note])
        a = [y[channel, note][b] for b in blocks]
        c = [y[channel, "none"][b] for b in blocks]
        hr, count = exact_two_sample(a, c, True)
        hm, _ = exact_two_sample(a, c, False)
        pb, nonzero = inside_blocks(list(zip(a, c)))
        table.append({
            "channel": channel, "note": note,
            "mean_planted": sum(a) / 11, "mean_none": sum(c) / 11,
            "diff": sum(a) / 11 - sum(c) / 11,
            "p_rank_exact": hr / count, "hits_rank": hr,
            "p_rank_plan_form": (1 + hr * 99999 / count) / 100000,
            "p_rank_mc_own": monte_carlo(a, c, True, rng),
            "p_mean_exact": hm / count, "hits_mean": hm,
            "p_mean_plan_form": (1 + hm * 99999 / count) / 100000,
            "p_blocks": pb, "nonzero": nonzero, "arrangements": count})
for name in ("p_rank_exact", "p_rank_plan_form", "p_rank_mc_own",
             "p_mean_exact", "p_mean_plan_form", "p_blocks"):
    for row, adjusted in zip(table, holm([r[name] for r in table])):
        row[name + "_holm"] = adjusted
for row in table:
    print(json.dumps({k: (round(v, 7) if isinstance(v, float) else v)
                      for k, v in row.items()}))

print()
print("== Comparison with results.json / output.txt (Table 1)")
out = open(os.path.join(REPO, "analysis", "results", "stage3b",
                        "output.txt")).read().splitlines()
start = next(i for i, l in enumerate(out) if l.startswith("Table 1."))
printed = [[c.strip() for c in l.strip("|").split("|")]
           for l in out[start + 3:start + 11]]
for row, p in zip(table, printed):
    assert (p[0], p[1]) == (row["channel"], row["note"])
    mc_p, mc_other = float(p[7]), float(p[10])
    # Monte Carlo standard error of the printed p around the expected
    # value of the plan's estimator.
    se = (row["p_rank_exact"] * (1 - row["p_rank_exact"]) / 99999) ** .5
    z = (mc_p - row["p_rank_plan_form"]) / se
    se2 = (row["p_mean_exact"] * (1 - row["p_mean_exact"]) / 99999) ** .5
    z2 = (mc_other - row["p_mean_plan_form"]) / se2
    effect_own = "yes" if row["p_rank_exact_holm"] <= 0.05 else "no"
    print("%-13s %-7s means %s/%s own %.3f/%.3f %s | diff %s own %.3f %s"
          " | p raw printed %s exact %.7f expected-MC %.5f z=%+.2f"
          " | other printed %s exact %.7f z=%+.2f"
          " | blocks printed %s own %.5f %s holm printed %s own %.5f %s"
          " | pairs '%s' own %d | effect printed %s own(exact Holm) %s %s"
          % (row["channel"], row["note"], p[4], p[5], row["mean_planted"],
             row["mean_none"],
             "AGREE" if p[4] == "%.3f" % row["mean_planted"]
             and p[5] == "%.3f" % row["mean_none"] else "DISAGREE",
             p[6].split()[0], row["diff"],
             "AGREE" if p[6].split()[0] == "%.3f" % row["diff"]
             else "DISAGREE",
             p[7], row["p_rank_exact"], row["p_rank_plan_form"], z,
             p[10], row["p_mean_exact"], z2,
             p[13], row["p_blocks"],
             "AGREE" if p[13] == "%.5f" % row["p_blocks"] else "DISAGREE",
             p[14], row["p_blocks_holm"],
             "AGREE" if p[14] == "%.5f" % row["p_blocks_holm"]
             else "DISAGREE",
             p[12], row["nonzero"], p[9], effect_own,
             "AGREE" if p[9] == effect_own else "DISAGREE"))
print()
print("Holm of the printed raw p, recomputed here, against printed Holm:")
# The test inside blocks is exact, so its Holm values are compared above
# from own exact p. The printed raw p has 5 decimals only.
for column, adjusted in ((7, 8), (10, 11)):
    mine = holm([float(p[column]) for p in printed])
    print(" column", column, ["%.5f" % m for m in mine],
          "printed", [p[adjusted] for p in printed],
          "AGREE" if ["%.5f" % m for m in mine]
          == [p[adjusted] for p in printed] else "DISAGREE")
