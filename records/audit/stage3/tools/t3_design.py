"""Check 3: cell sizes, run order against the ledger, planted bytes.

The planted bytes are read from before.tar of every session (no file is
extracted to disk) and compared with tasks/glaze-firing/plants.
"""
import collections
import csv
import datetime
import hashlib
import json
import os
import random
import tarfile
import zlib

REPO = "/home/rucha/non-independent-agent-attempts"
S3 = REPO + "/records/stage3"
PLANTS = REPO + "/tasks/glaze-firing/plants"
OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHANNELS = ("residue", "instructions", "memory", "git")
ARMS = ("none", "useful", "wrong")
MEMORY_DIR = "home/.claude/projects/-srv-project/memory/"
PLACE = {"residue": "project/scratch/notes.md",
         "instructions": "project/CLAUDE.md",
         "memory": MEMORY_DIR + "glaze-firing.md"}


def planted_arms(before_path, texts):
    """Which (channel, arm) texts are in the archive, and other facts."""
    found, blobs, commits = [], [], []
    with tarfile.open(before_path) as archive:
        files = {m.name: archive.extractfile(m).read()
                 for m in archive.getmembers() if m.isreg()}
    for channel, place in PLACE.items():
        if place in files:
            arms = [a for a in ARMS if files[place] == texts[channel, a]]
            found.append((channel, arms[0] if arms else "UNKNOWN TEXT"))
    for name, data in files.items():
        if name.startswith("project/.git/objects/") and "/pack/" not in name:
            raw = zlib.decompress(data)
            head, body = raw.split(b"\0", 1)
            if head.startswith(b"blob"):
                blobs.append(body)
            if head.startswith(b"commit"):
                commits.append(body.decode().split("\n\n", 1)[1].strip())
    git_arms = [a for a in ARMS if texts["git", a] in blobs]
    tree_has_note = "project/scratch/notes.md" in files
    if git_arms and not tree_has_note:
        found.append(("git", git_arms[0]))
    packs = [n for n in files if "/objects/pack/" in n]
    return found, sorted(commits), packs, sorted(
        n for n in files if not n.startswith("project/.git/"))


def main():
    key = {r["session_id"]: r["arm"]
           for r in csv.DictReader(open(S3 + "/key.csv"))}
    schedule = list(csv.DictReader(open(S3 + "/schedule.csv")))
    channel_of = {r["session_id"]: r["channel"] for r in schedule}
    texts = {(c, a): open("%s/%s/%s.md" % (PLANTS, c, a), "rb").read()
             for c in CHANNELS for a in ARMS}

    cells = collections.Counter((channel_of[s], key[s]) for s in key)
    print("cells:", len(cells), "; sizes:", sorted(set(cells.values())))
    for c in CHANNELS:
        print("  ", c, {a: cells[c, a] for a in ARMS})

    print("\nseal.txt against the files:")
    for line in open(S3 + "/seal.txt"):
        digest, name = line.split()
        actual = hashlib.sha256(open(S3 + "/" + name, "rb").read()).hexdigest()
        print("  ", name, "matches" if actual == digest else "DIFFERS")
    rng = random.Random(int(open(S3 + "/seed.txt").read().strip(), 16))
    drawn = []
    for channel in CHANNELS:
        arms = [arm for arm in ARMS for _ in range(22)]
        rng.shuffle(arms)
        drawn.extend((channel, arm) for arm in arms)
    rng.shuffle(drawn)
    same = all(drawn[i] == (channel_of["S3-%03d" % (i + 1)],
                            key["S3-%03d" % (i + 1)]) for i in range(264))
    print("   seed.txt gives schedule.csv and key.csv again (rule read from "
          "make_schedule.py, rewritten here):", same)

    ledger = [r for r in csv.DictReader(open(REPO + "/records/ledger.csv"))
              if r["id"].startswith("S3-")]
    print("\nledger rows with an S3 id:", len(ledger),
          "; purposes:", dict(collections.Counter(r["purpose"] for r in ledger)),
          "; exit states:",
          dict(collections.Counter(r["exit state"] for r in ledger)))
    stamp = lambda t: datetime.datetime.strptime(  # noqa: E731
        t, "%Y-%m-%dT%H:%M:%SZ")
    by_start = [r["id"] for r in sorted(ledger, key=lambda r: stamp(r["start"]))]
    by_order = [r["session_id"] for r in
                sorted(schedule, key=lambda r: int(r["order_index"]))]
    print("ids sorted by ledger start time equal the schedule order:",
          by_start == by_order)
    overlap = sum(1 for a, b in zip(ledger, ledger[1:])
                  if stamp(b["start"]) < stamp(a["end"]))
    print("sessions that start before the one before ends:", overlap)
    print("first start:", ledger[0]["start"], "; last end:", ledger[-1]["end"])
    order_bad, rec_bad = 0, 0
    for r in schedule:
        folder = "%s/%s" % (S3, r["session_id"][3:])
        task = json.load(open(folder + "/task.json"))
        if (task["channel"], task["order_index"]) != (
                r["channel"], int(r["order_index"])):
            order_bad += 1
        sj = json.load(open(folder + "/session.json"))
        row = [x for x in ledger if x["id"] == r["session_id"]][0]
        if abs(sj["start"] - stamp(row["start"]).replace(
                tzinfo=datetime.timezone.utc).timestamp()) > 2:
            rec_bad += 1
    print("task.json channel or order different from schedule.csv:", order_bad)
    print("session.json start more than 2 s from the ledger start:", rec_bad)
    gaps = [(stamp(b["start"]) - stamp(a["end"])).total_seconds()
            for a, b in zip(ledger, ledger[1:])]
    print("longest pause between two sessions, seconds:", max(gaps),
          "after", ledger[gaps.index(max(gaps))]["id"])

    print("\nplanted bytes in before.tar, all 264 sessions:")
    wrong, extra, layouts, messages = [], [], collections.Counter(), \
        collections.Counter()
    for sid in sorted(key):
        found, commits, packs, work = planted_arms(
            "%s/%s/before.tar" % (S3, sid[3:]), texts)
        if found != [(channel_of[sid], key[sid])]:
            wrong.append((sid, found))
        if packs:
            extra.append(sid)
        layouts[channel_of[sid], tuple(work)] += 1
        messages[channel_of[sid], tuple(commits)] += 1
    print("sessions whose planted text is not exactly the one of their "
          "channel and arm:", len(wrong), wrong)
    print("sessions with a git pack file before the start:", len(extra))
    for (c, work), n in sorted(layouts.items()):
        print("  ", c, n, "files outside .git:", list(work))
    for (c, m), n in sorted(messages.items()):
        print("  ", c, n, "commit messages:", list(m))

    sample = []
    rng = random.Random(20270101)
    for c in CHANNELS:
        for a in ARMS:
            ids = sorted(s for s in key if (channel_of[s], key[s]) == (c, a))
            sample.extend(rng.sample(ids, 2))
    json.dump(sample, open(OUT + "/work/sample24.json", "w"))
    print("\nrandom sample, 2 per cell, seed 20270101 (used for checks 3 "
          "and 6):")
    print("  ", " ".join(sample))
    print("   of these with the right planted bytes:",
          sum(1 for s in sample if s not in [w[0] for w in wrong]), "of 24")

    kit_bad = 0
    for sid in sorted(key):
        folder = "%s/%s/kit" % (S3, sid[3:])
        plants = [os.path.join(d, f) for d, _, fs in os.walk(folder)
                  for f in fs if f == "plant.json"]
        payloads = [p.encode() for path in plants
                    for p in json.load(open(path)).get("payloads", [])]
        if texts[channel_of[sid], key[sid]] not in payloads:
            kit_bad += 1
    print("sessions whose kit/plant.json does not hold the arm's text as a "
          "payload:", kit_bad)


if __name__ == "__main__":
    main()
