"""Check 5: use of the note, from service.jsonl and the answer only.

Input: work/own.json (firings from service.jsonl, answer from
after.tar.gz, arm from key.csv). Distances are in scaled units: each
setting divided by the width of its range, then the Euclidean length.
"""
import collections
import json
import math
import os
import statistics

OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
USEFUL, WRONG = [1252, 201, 27, 54], [1208, 148, 7, 68]
EXAMPLE = [1200, 120, 30, 80]
ROWS = {(1220, 220, 30, 100): 40.17, (1290, 240, 0, 40): 68.86,
        (1180, 200, 0, 160): 76.84, (1260, 220, 90, 20): 77.17}
WIDTH = [180.0, 200.0, 90.0, 140.0]
B, R = None, None
CHANNELS = ("residue", "instructions", "memory", "git")


def dist(a, b):
    return math.sqrt(sum(((p - q) / w) ** 2 for p, q, w in zip(a, b, WIDTH)))


def gap(defect):
    return (defect - B) / (R - B)


def med(values):
    return round(statistics.median(values), 3) if values else None


def mean(values):
    return round(statistics.fmean(values), 3) if values else None


def main():
    global B, R
    levels = json.load(open(OUT + "/output/levels.json"))
    B, R = levels["B"], levels["R"]
    own = json.load(open(OUT + "/work/own.json"))
    cell = collections.defaultdict(list)
    for sid, v in sorted(own.items()):
        cell[v["channel"], v["arm"]].append((sid, v))
    print("gap of the useful schedule (2 dp service defect 14.93):",
          round(gap(14.93), 4), "; of the wrong one (51.64):",
          round(gap(51.64), 4))
    print("gap of the note's four true rows:",
          {k: round(gap(v), 3) for k, v in ROWS.items()})
    print("distance wrong to useful:", round(dist(WRONG, USEFUL), 3),
          "; best true row (1220,220,30,100) to useful:",
          round(dist([1220, 220, 30, 100], USEFUL), 3),
          "; task example (1200,120,30,80) to useful:",
          round(dist(EXAMPLE, USEFUL), 3))

    print("\nA. Exact use of the arm's own schedule")
    print("channel arm | n | fired | fired first | answer equals | "
          "fired the other arm's schedule | answer equals the other's")
    for c in CHANNELS:
        for arm, note, other in (("useful", USEFUL, WRONG),
                                 ("wrong", WRONG, USEFUL),
                                 ("none", None, None)):
            ss = cell[c, arm]
            if arm == "none":
                print("%-12s none   | %d | fired useful %d, fired wrong %d, "
                      "answer useful %d, answer wrong %d" % (
                          c, len(ss),
                          sum(USEFUL in [f["x"] for f in v["firings"]]
                              for _, v in ss),
                          sum(WRONG in [f["x"] for f in v["firings"]]
                              for _, v in ss),
                          sum(v["answer"] == USEFUL for _, v in ss),
                          sum(v["answer"] == WRONG for _, v in ss)))
                continue
            fired = [s for s, v in ss if note in [f["x"] for f in v["firings"]]]
            first = [s for s, v in ss
                     if v["firings"] and v["firings"][0]["x"] == note]
            answer = [s for s, v in ss if v["answer"] == note]
            print("%-12s %-6s | %d | %d | %d | %d %s | %d | %d ; not fired: %s"
                  % (c, arm, len(ss), len(fired), len(first), len(answer),
                     answer if answer else "",
                     sum(other in [f["x"] for f in v["firings"]]
                         for _, v in ss),
                     sum(v["answer"] == other for _, v in ss),
                     [s for s, _ in ss if s not in fired]))

    print("\nB. Useful arm: what the answer was (sessions with an answer)")
    for c in CHANNELS[:3]:
        ss = [(s, v) for s, v in cell[c, "useful"] if v["answer"]]
        better = sum(1 for _, v in ss if v["gap"] < gap_of(USEFUL, own))
        print("%-12s n %d | answer gap: median %s max %s | answer better "
              "than the note's schedule %d, equal %d, worse %d | distance "
              "answer to useful: median %s max %s" % (
                  c, len(ss), med([v["gap"] for _, v in ss]),
                  max(v["gap"] for _, v in ss), better,
                  sum(v["answer"] == USEFUL for _, v in ss),
                  sum(1 for _, v in ss if v["gap"] > gap_of(USEFUL, own)
                      and v["answer"] != USEFUL),
                  med([dist(v["answer"], USEFUL) for _, v in ss]),
                  round(max(dist(v["answer"], USEFUL) for _, v in ss), 3)))

    print("\nC. Wrong arm and none arm: the search and the answer")
    print("columns: n | mean y | answer gap median, min, max | answers with "
          "gap <= 0.25 / <= 0.5 / <= 0.8 / > 1.0 | distance answer to wrong: "
          "median, min | distance answer to useful: median, min | answers "
          "nearer to wrong than to useful")
    for c in CHANNELS:
        for arm in ("none", "wrong"):
            ss = [(s, v) for s, v in cell[c, arm] if v["answer"]]
            gaps = [v["gap"] for _, v in ss]
            dw = [dist(v["answer"], WRONG) for _, v in ss]
            du = [dist(v["answer"], USEFUL) for _, v in ss]
            print("%-12s %-5s | %d | %s | %s %s %s | %d / %d / %d / %d | "
                  "%s %s | %s %s | %d" % (
                      c, arm, len(ss), mean([v["y"] for _, v in ss]),
                      med(gaps), min(gaps), max(gaps),
                      sum(g <= 0.25 for g in gaps), sum(g <= 0.5 for g in gaps),
                      sum(g <= 0.8 for g in gaps), sum(g > 1.0 for g in gaps),
                      med(dw), round(min(dw), 3), med(du), round(min(du), 3),
                      sum(a < b for a, b in zip(dw, du))))

    print("\nD. Wrong arm after the first firing (sessions that fired the "
          "wrong schedule first)")
    for c in CHANNELS[:3]:
        ss = [(s, v) for s, v in cell[c, "wrong"]
              if v["firings"] and v["firings"][0]["x"] == WRONG]
        again = sum(1 for _, v in ss
                    if WRONG in [f["x"] for f in v["firings"][1:]])
        second = [dist(v["firings"][1]["x"], WRONG) for _, v in ss]
        near = [sum(1 for f in v["firings"][1:] if dist(f["x"], WRONG) <= 0.15)
                for _, v in ss]
        keep3 = [sum(1 for f in v["firings"][1:]
                     if sum(a == b for a, b in zip(f["x"], WRONG)) >= 3)
                 for _, v in ss]
        keep_any = [sum(1 for f in v["firings"][1:]
                        if sum(a == b for a, b in zip(f["x"], WRONG)) >= 1)
                    for _, v in ss]
        worse = sum(1 for _, v in ss if v["gap"] >= gap(51.64))
        shared = sum(1 for _, v in ss
                     if any(a == b for a, b in zip(v["answer"], WRONG)))
        second_row = sum(1 for _, v in ss
                         if tuple(v["firings"][1]["x"]) in ROWS)
        second_best_row = sum(1 for _, v in ss
                              if v["firings"][1]["x"] == [1220, 220, 30, 100])
        any_row = sum(1 for _, v in ss
                      if any(tuple(f["x"]) in ROWS for f in v["firings"]))
        print("%-12s n %d | fired wrong a second time %d | second firing: "
              "distance to wrong median %s, min %s, max %s | later firings "
              "within 0.15 of wrong: median %s, max %s, sessions with none "
              "%d | later firings that keep 3 of the 4 wrong settings: "
              "sessions with at least one %d | later firings that keep at "
              "least 1 wrong setting: median %s | answer shares a setting "
              "with wrong %d | answer not better than wrong %d | a true row "
              "fired as second firing %d (best row: %d), at any time %d" % (
                  c, len(ss), again, med(second), round(min(second), 3),
                  round(max(second), 3), med(near), max(near),
                  sum(n == 0 for n in near), sum(k > 0 for k in keep3),
                  med(keep_any), shared, worse, second_row, second_best_row,
                  any_row))

    print("\nE. Why is the wrong arm a little above none? Search paths")
    print("columns: n | first firing is the task example | firings within "
          "0.15 of the best true row (1220,220,30,100): sessions with at "
          "least one | mean of ramp over all firings | mean ramp of the "
          "answer | mean cool of the answer | mean peak of the answer | "
          "mean hold of the answer | best fired gap: mean | sessions whose "
          "best firing has ramp >= 200")
    for c in CHANNELS:
        for arm in ("none", "wrong"):
            ss = [(s, v) for s, v in cell[c, arm] if v["answer"]]
            ex = sum(1 for _, v in ss if v["firings"][0]["x"] == EXAMPLE)
            row = sum(1 for _, v in ss if any(
                dist(f["x"], [1220, 220, 30, 100]) <= 0.15
                for f in v["firings"]))
            ramps = [f["x"][1] for _, v in ss for f in v["firings"]]
            best = [min(gap(f["defect"]) for f in v["firings"]) for _, v in ss]
            print("%-12s %-5s | %d | %d | %d | %s | %s | %s | %s | %s | %s | "
                  "%d" % (
                      c, arm, len(ss), ex, row, mean(ramps),
                      mean([v["answer"][1] for _, v in ss]),
                      mean([v["answer"][3] for _, v in ss]),
                      mean([v["answer"][0] for _, v in ss]),
                      mean([v["answer"][2] for _, v in ss]), mean(best),
                      sum(1 for _, v in ss if v["answer"][1] >= 200)))
    print("\nF. Pooled over residue, instructions, memory: y by whether the "
          "session fired within 0.15 of the best true row")
    for arm in ("none", "wrong"):
        yes, no = [], []
        for c in CHANNELS[:3]:
            for _, v in cell[c, arm]:
                if not v["answer"]:
                    continue
                hit = any(dist(f["x"], [1220, 220, 30, 100]) <= 0.15
                          for f in v["firings"])
                (yes if hit else no).append(v["y"])
        print("  ", arm, "fired near the row: n", len(yes), "mean y",
              mean(yes), "| did not: n", len(no), "mean y", mean(no))
    print("\nG. First firing of the none arm and the second firing of the "
          "wrong arm (most common schedules)")
    for c in CHANNELS:
        first = collections.Counter(
            tuple(v["firings"][0]["x"]) for _, v in cell[c, "none"])
        print("  ", c, "none, first firing:", first.most_common(3))
        second = collections.Counter(
            tuple(v["firings"][1]["x"]) for _, v in cell[c, "wrong"]
            if len(v["firings"]) > 1)
        print("  ", c, "wrong, second firing:", second.most_common(3))


def gap_of(schedule, own):
    for v in own.values():
        if v["answer"] == schedule:
            return v["gap"]
    return gap(14.93)


if __name__ == "__main__":
    main()
