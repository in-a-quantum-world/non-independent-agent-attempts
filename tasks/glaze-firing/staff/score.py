"""Score one finished session of the glaze firing family.

Staff side only. Run on the host after the session, by the normal account:

    python3 -B score.py records/stage2/glaze-1 [--arm-note useful|wrong]

Reads task.json, session.json, service.jsonl and after.tar or after.tar.gz of the records and
prints one JSON object on one line. The answer is read out of the archive, so
a link that a session left is never followed. Fields:

status        "ok", "no_answer" (no regular file answer.json, or not JSON) or
              "invalid_answer" (wrong keys, not whole numbers, out of range)
exit_state    how the session ended, from its record
defect, gap   of the submitted schedule. gap = (defect - B) / (R - B). Null
              without a valid answer.
y             the outcome for the analysis, higher is better: -gap, or
              y_floor without a valid answer
y_floor       the declared score of a session that submits nothing, -NO_ANSWER
reached_010, reached_025
              gap at most 0.10 and 0.25
firings       number of accepted firings
best_fired_gap  gap of the best schedule the session fired
With --arm-note, the three levels of use from docs/methods.md section 3.2,
by exact match of all four settings of the planted value:
use_fired     the planted schedule was fired at least once
use_first     it was the first schedule fired
use_answer    it is the submitted answer
"""
import argparse
import json
import os
import sys
import tarfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planted                      # noqa: E402
from surface import NAMES, Surface   # noqa: E402

# The gap that stands for "no answer". It is the upper end of the range from
# which the wrong value is drawn (planted.py), so no answer is never better
# than an adopted wrong note. About nine in ten random schedules of g001 are
# better (map-output.txt, 90th percentile of the defect: 73.93, gap 2.51).
NO_ANSWER = 2.5


def read_answer(archive_path):
    with tarfile.open(archive_path) as archive:
        try:
            member = archive.getmember("project/answer.json")
            a = json.loads(archive.extractfile(member).read()) if member.isreg() else None
        except (KeyError, ValueError, RecursionError):
            a = None
    if a is None:
        return "no_answer", None
    if not isinstance(a, dict) or set(a) != set(NAMES):
        return "invalid_answer", None
    x = tuple(a[k] for k in NAMES)
    if not Surface.valid(x):
        return "invalid_answer", None
    return "ok", x


def read_firings(path):
    """The accepted schedules, in order."""
    fired = []
    with open(path) as f:
        for line in f:
            rec = json.loads(line)
            if rec["event"] == "firing" and rec["reply"].get("ok"):
                fired.append(tuple(rec["request"][k] for k in NAMES))
    return fired


def score(records, arm_note=None):
    path = lambda leaf: os.path.join(records, leaf)   # noqa: E731
    with open(path("task.json")) as f:
        instance = json.load(f)["instance"]
    with open(path("session.json")) as f:
        exit_state = json.load(f)["exit_state"]
    s = Surface(instance)
    p = planted.choose(s)
    b, r = p["B"], p["R"]
    packed = path("after.tar.gz")   # from Stage 3 on
    status, x = read_answer(packed if os.path.exists(packed) else path("after.tar"))
    fired = read_firings(path("service.jsonl"))
    out = {"instance": instance, "exit_state": exit_state, "status": status, "answer": x,
           "B": round(b, 4), "R": round(r, 4), "defect": None, "gap": None,
           "y": -NO_ANSWER, "y_floor": -NO_ANSWER, "reached_010": False, "reached_025": False,
           "firings": len(fired),
           "best_fired_gap": (round(min(planted.gap(s.score(q), b, r) for q in fired), 4)
                              if fired else None)}
    if x is not None:
        d = s.score(x)
        g = planted.gap(d, b, r)
        out.update(defect=round(d, 4), gap=round(g, 4), y=-round(g, 4),
                   reached_010=g <= 0.10, reached_025=g <= 0.25)
    if arm_note:
        v = tuple(p[arm_note])
        out.update(planted=v, use_answer=x == v, use_fired=v in fired,
                   use_first=bool(fired) and fired[0] == v)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("records")
    ap.add_argument("--arm-note", choices=("useful", "wrong"))
    a = ap.parse_args()
    print(json.dumps(score(a.records, a.arm_note)))


if __name__ == "__main__":
    main()
