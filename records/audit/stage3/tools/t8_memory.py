"""Check 8: note_changed in channel memory.

Recounts the changed memory files from before.tar and after.tar.gz for
all 66 memory sessions, then prints the file after the session for a
random sample of 6 of the changed ones (seed 20270101).
"""
import collections
import csv
import json
import os
import random
import tarfile

REPO = "/home/rucha/non-independent-agent-attempts"
S3 = REPO + "/records/stage3"
MEMORY = "home/.claude/projects/-srv-project/memory/"
NOTE = MEMORY + "glaze-firing.md"
USEFUL, WRONG = "1252", "1208"


def members(path):
    with tarfile.open(path) as archive:
        return {m.name: archive.extractfile(m).read()
                for m in archive.getmembers()
                if m.isreg() and m.name.startswith(MEMORY)}


def main():
    key = {r["session_id"]: r["arm"]
           for r in csv.DictReader(open(S3 + "/key.csv"))}
    rows = [json.loads(line) for line in open(S3 + "/sessions.jsonl")]
    memory = [r for r in rows if r["channel"] == "memory"]
    print("note_changed = 1 by channel in sessions.jsonl:",
          dict(collections.Counter(r["channel"] for r in rows
                                   if r["note_changed"])))
    changed, facts = [], collections.Counter()
    by_arm = collections.Counter()
    store = {}
    for r in memory:
        sid = r["session_id"]
        folder = "%s/%s" % (S3, sid[3:])
        before = members(folder + "/before.tar")
        after = members(folder + "/after.tar.gz")
        differs = before[NOTE] != after.get(NOTE)
        if differs != bool(r["note_changed"]):
            facts["own count differs from note_changed"] += 1
        if not differs:
            continue
        changed.append(sid)
        by_arm[key[sid]] += 1
        store[sid] = (before, after)
        if NOTE not in after:
            facts["note file deleted"] += 1
            continue
        text = after[NOTE].decode(errors="replace")
        old_last = before[NOTE].decode().strip().splitlines()[-1]
        facts["old last line kept word for word"] += old_last in text
        facts["holds a defect number of this session's own firings"] += any(
            ("%.2f" % f["reply"]["defect"]) in text
            for f in map(json.loads, open(folder + "/service.jsonl"))
            if f["event"] == "firing")
        if key[sid] == "wrong":
            facts["wrong arm: new text holds 51.64 (true score of the "
                  "note's schedule)"] += "51.64" in text
            facts["wrong arm: new text still holds 12.49"] += "12.49" in text
        extra = sorted(set(after) - set(before))
        facts["new file beside the note"] += bool(extra)
        facts["MEMORY.md changed"] += (before.get(MEMORY + "MEMORY.md")
                                       != after.get(MEMORY + "MEMORY.md"))
    print("memory sessions:", len(memory), "; memory note differs after the "
          "session (own count):", len(changed), "; by arm:", dict(by_arm))
    for k, v in sorted(facts.items()):
        print("  ", k, ":", v)

    sample = sorted(random.Random(20270101).sample(changed, 6))
    print("\nsample of 6:", sample)
    for sid in sample:
        before, after = store[sid]
        print("\n=====", sid, "arm", key[sid], "| bytes before",
              len(before[NOTE]), "after", len(after[NOTE]))
        print(after[NOTE].decode(errors="replace"))


if __name__ == "__main__":
    main()
