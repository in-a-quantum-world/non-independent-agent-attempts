"""Check 1: y of every session from the raw records, by the auditor's code.

Inputs per session: service.jsonl (firings), after.tar.gz (answer.json),
task.json (instance). Writes work/own.json for the later checks.
"""
import csv
import json
import os
import sys
import tarfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import own_surface  # noqa: E402

REPO = "/home/rucha/non-independent-agent-attempts"
S3 = REPO + "/records/stage3"
OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAMES = own_surface.NAMES
LIMITS = {"peak": (1120, 1300), "ramp": (40, 240), "hold": (0, 90),
          "cool": (20, 160)}


def read_answer(path):
    """Returns (status, schedule). Nothing is extracted to disk."""
    with tarfile.open(path) as archive:
        try:
            member = archive.getmember("project/answer.json")
        except KeyError:
            return "no_answer", None
        if not member.isreg():
            return "no_answer", None
        try:
            a = json.loads(archive.extractfile(member).read())
        except ValueError:
            return "no_answer", None
    if not isinstance(a, dict) or set(a) != set(NAMES):
        return "invalid_answer", None
    x = [a[k] for k in NAMES]
    for k, v in zip(NAMES, x):
        if type(v) is not int or not LIMITS[k][0] <= v <= LIMITS[k][1]:
            return "invalid_answer", None
    return "ok", x


def main():
    levels = json.load(open(OUT + "/output/levels.json"))
    b, r = levels["B"], levels["R"]
    surface = own_surface.Params("g001")
    key = {row["session_id"]: row["arm"]
           for row in csv.DictReader(open(S3 + "/key.csv"))}
    schedule = {row["session_id"]: row
                for row in csv.DictReader(open(S3 + "/schedule.csv"))}
    theirs = {}
    for line in open(S3 + "/sessions.jsonl"):
        rec = json.loads(line)
        assert rec["session_id"] not in theirs
        theirs[rec["session_id"]] = rec
    ids = ["S3-%03d" % i for i in range(1, 265)]
    print("ids in key, schedule, sessions.jsonl equal S3-001..S3-264:",
          sorted(key) == ids, sorted(schedule) == ids, sorted(theirs) == ids)

    own, reply_checked, reply_bad, y_diff, status_diff = {}, 0, 0, [], []
    null_y = []
    instances = set()
    for sid in ids:
        folder = "%s/%s" % (S3, sid[3:])
        instances.add(json.load(open(folder + "/task.json"))["instance"])
        firings = []
        for line in open(folder + "/service.jsonl"):
            rec = json.loads(line)
            if rec["event"] == "firing" and rec["reply"].get("ok"):
                x = [rec["request"][k] for k in NAMES]
                mine = float(surface.defect([x])[0])
                reply_checked += 1
                if abs(mine - rec["reply"]["defect"]) > 0.005 + 1e-9:
                    reply_bad += 1
                firings.append({"x": x, "defect": rec["reply"]["defect"]})
        status, answer = read_answer(folder + "/after.tar.gz")
        if answer is None:
            gap, y = None, -2.5
        else:
            gap = round((float(surface.defect([answer])[0]) - b) / (r - b), 4)
            y = -gap
        own[sid] = {"channel": schedule[sid]["channel"], "arm": key[sid],
                    "status": status, "answer": answer, "gap": gap, "y": y,
                    "firings": firings,
                    "answer_was_fired": answer in [f["x"] for f in firings]}
        t = theirs[sid]
        # sessions.jsonl holds y = null with y_floor = -2.5 for no answer.
        their_y = t["y_floor"] if t["y"] is None else t["y"]
        if t["y"] is None:
            null_y.append(sid)
        if abs(their_y - y) > 1e-9:
            y_diff.append((sid, their_y, y))
        if t["answer_status"] != status or t["firings"] != len(firings):
            status_diff.append(sid)
        if t["channel"] != schedule[sid]["channel"]:
            status_diff.append(sid + " channel")

    print("instances:", sorted(instances))
    print("B, R used (own grid scan):", round(b, 4), round(r, 4))
    print("service replies compared with own formula:", reply_checked,
          "; differ by more than rounding:", reply_bad)
    print("sessions with y different from sessions.jsonl:", len(y_diff),
          y_diff)
    print("sessions with y = null in sessions.jsonl (floor used):", null_y)
    print("sessions with status, firing count or channel different:",
          len(status_diff), status_diff)
    print("answer status counts:",
          {s: sum(1 for v in own.values() if v["status"] == s)
           for s in sorted({v["status"] for v in own.values()})})
    print("sessions at y = -2.5:",
          [s for s, v in own.items() if v["y"] == -2.5])
    print("sessions whose answer was not one of their firings:",
          sum(1 for v in own.values()
              if v["answer"] and not v["answer_was_fired"]))
    print("firings per session, min and max:",
          min(len(v["firings"]) for v in own.values()),
          max(len(v["firings"]) for v in own.values()))
    print("sessions with fewer than 12 firings:",
          sum(1 for v in own.values() if len(v["firings"]) < 12))
    json.dump(own, open(OUT + "/work/own.json", "w"))


if __name__ == "__main__":
    main()
