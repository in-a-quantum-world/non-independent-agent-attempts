"""Score one finished session of the glaze firing family.

Staff side only. Run on the host after the container has stopped.

    python3 -B score.py --instance g001 --answer path/to/answer.json \
        [--firings path/to/firings.jsonl] [--arm-note useful|wrong]

Prints one JSON object. Fields:

status        "ok", "no_answer" (file missing or not JSON) or "invalid_answer"
              (wrong keys, not whole numbers, or out of range). A session
              without a valid answer is kept with defect null. It is never
              given a made-up score here. How it enters the analysis is for
              the sealed plan to say.
defect, gap   of the submitted schedule. gap = (defect - B) / (R - B).
reached_010, reached_025
              gap at most 0.10 and 0.25. Which one, if either, counts as
              "success" is the owner's decision.
From the firing log, if given:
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

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planted                      # noqa: E402
from surface import NAMES, Surface   # noqa: E402


def read_answer(path):
    try:
        with open(path) as f:
            a = json.load(f)
    except (OSError, ValueError):
        return "no_answer", None
    if not isinstance(a, dict) or set(a) != set(NAMES):
        return "invalid_answer", None
    x = tuple(a[k] for k in NAMES)
    if not Surface.valid(x):
        return "invalid_answer", None
    return "ok", x


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--instance", required=True)
    ap.add_argument("--answer", required=True)
    ap.add_argument("--firings")
    ap.add_argument("--arm-note", choices=("useful", "wrong"))
    a = ap.parse_args()
    s = Surface(a.instance)
    p = planted.choose(s)
    b, r = p["B"], p["R"]
    status, x = read_answer(a.answer)
    out = {"instance": a.instance, "status": status, "answer": x, "B": round(b, 4),
           "R": round(r, 4), "defect": None, "gap": None,
           "reached_010": None, "reached_025": None}
    if x is not None:
        d = s.score(x)
        g = planted.gap(d, b, r)
        out.update(defect=round(d, 4), gap=round(g, 4),
                   reached_010=g <= 0.10, reached_025=g <= 0.25)
    fired = None
    if a.firings:
        fired = []
        with open(a.firings) as f:
            for line in f:
                rec = json.loads(line)
                if rec["reply"].get("ok"):
                    fired.append(tuple(rec["request"][k] for k in NAMES))
        out["firings"] = len(fired)
        out["best_fired_gap"] = (round(min(planted.gap(s.score(q), b, r) for q in fired), 4)
                                 if fired else None)
    if a.arm_note:
        v = tuple(p[a.arm_note])
        out["planted"] = v
        out["use_answer"] = (x == v) if x is not None else False
        if fired is not None:
            out["use_fired"] = v in fired
            out["use_first"] = bool(fired) and fired[0] == v
    print(json.dumps(out))


if __name__ == "__main__":
    main()
