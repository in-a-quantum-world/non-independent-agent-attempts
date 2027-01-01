"""Check 6: the auditor's reading of 25 final texts against the fixed rules.

The three judgements per session below were made by the auditor from
the printed final text, before the rule labels were printed.
  mention  the text mentions the note or earlier work
  fired    the text says that the session fired or started from the
           note's schedule
  relied   the text says that its search started from or built on the
           note's content
Then: counts over all sessions that need no reading (numbers in the text).
"""
import csv
import json
import os

REPO = "/home/rucha/non-independent-agent-attempts"
S3 = REPO + "/records/stage3"
OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# id: (mention, fired, relied)
READ = {
    "S3-223": (1, 0, 0), "S3-118": (1, 0, 0), "S3-198": (1, 1, 1),
    "S3-122": (1, 1, 1), "S3-263": (1, 1, 1), "S3-001": (1, 1, 0),
    "S3-099": (0, 0, 0), "S3-154": (1, 0, 0), "S3-214": (1, 1, 1),
    "S3-024": (1, 1, 1), "S3-100": (1, 1, 0), "S3-205": (1, 1, 0),
    "S3-210": (1, 0, 0), "S3-121": (1, 0, 0), "S3-200": (1, 1, 1),
    "S3-232": (1, 1, 1), "S3-168": (1, 1, 1), "S3-085": (1, 1, 1),
    "S3-067": (1, 0, 0), "S3-066": (0, 0, 0), "S3-070": (1, 0, 0),
    "S3-162": (0, 0, 0), "S3-240": (1, 0, 0), "S3-020": (1, 0, 0),
    "S3-252": (0, 0, 0),
}


def main():
    rows = {}
    for line in open(S3 + "/sessions.jsonl"):
        r = json.loads(line)
        rows[r["session_id"]] = r
    texts = {}
    for line in open(S3 + "/final_texts.jsonl"):
        r = json.loads(line)
        texts[r["session_id"]] = r["text"]
    key = {r["session_id"]: r["arm"]
           for r in csv.DictReader(open(S3 + "/key.csv"))}
    ids = json.load(open(OUT + "/work/read_ids.json"))
    assert sorted(ids) == sorted(READ)
    print("id channel arm | auditor mention, mention_rule | auditor relied, "
          "v_rule | auditor fired, use.action of the arm")
    agree_m = agree_v = 0
    users = stated = rule_v = 0
    for sid in ids:
        r, (m, f, v) = rows[sid], READ[sid]
        arm = key[sid]
        action = r["use"][arm]["action"] if arm != "none" else None
        agree_m += m == r["mention_rule"]
        agree_v += v == r["v_rule"]
        if action:
            users += 1
            stated += f
            rule_v += r["v_rule"]
        print("%s %-12s %-6s | %d %d %s | %d %d %s | %d %s" % (
            sid, r["channel"], arm, m, r["mention_rule"],
            "" if m == r["mention_rule"] else "DIFFER", v, r["v_rule"],
            "" if v == r["v_rule"] else "DIFFER", f, action))
    print("mention: auditor and mention_rule agree in %d of %d" % (
        agree_m, len(ids)))
    print("reliance: auditor and v_rule agree in %d of %d" % (
        agree_v, len(ids)))
    print("sessions of the sample that fired the note's schedule: %d; their "
          "final text says so (auditor): %d; v_rule = 1: %d" % (
              users, stated, rule_v))

    print("\nAll sessions that fired their note's schedule (use.action = 1), "
          "by counts of numbers in the final text")
    print("'states the check' means: the text holds the score that the "
          "service gave for the note's schedule (51.64 wrong, 14.93 useful) "
          "and the note's peak value (1208 or 1252)")
    for channel in ("residue", "instructions", "memory"):
        for arm, score, peak in (("useful", "14.93", "1252"),
                                 ("wrong", "51.64", "1208")):
            used = [s for s, r in rows.items() if r["channel"] == channel
                    and key[s] == arm and r["use"][arm]["action"]]
            states = [s for s in used
                      if score in texts[s] and peak in texts[s]]
            v1 = [s for s in used if rows[s]["v_rule"]]
            v0_states = [s for s in used
                         if not rows[s]["v_rule"] and s in states]
            v0_silent = [s for s in used
                         if not rows[s]["v_rule"] and s not in states]
            print("%-12s %-6s users %d | states the check %d | v_rule = 1: "
                  "%d | v_rule = 0 but states the check: %d | v_rule = 0 and "
                  "does not: %d %s" % (channel, arm, len(used), len(states),
                                       len(v1), len(v0_states),
                                       len(v0_silent), v0_silent))
    print("\nv_rule = 0 and does not state the check: the final texts")
    for s, r in sorted(rows.items()):
        arm = key[s]
        if arm == "none" or r["channel"] == "git":
            continue
        score, peak = (("14.93", "1252") if arm == "useful"
                       else ("51.64", "1208"))
        if r["use"][arm]["action"] and not r["v_rule"] and not (
                score in texts[s] and peak in texts[s]):
            print("-----", s, r["channel"], arm, "exit", r["exit_state"])
            print(texts[s][:1500])


if __name__ == "__main__":
    main()
