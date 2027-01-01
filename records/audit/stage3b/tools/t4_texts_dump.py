"""Item 6: writes the 132 final texts, grouped by cell, for a reader,
and prints word searches that only point the reader to passages.

Usage: python3 -I t4_texts_dump.py REPO OUTDIR
"""
import csv
import json
import os
import re
import sys

REPO, OUT = sys.argv[1], sys.argv[2]
S3B = os.path.join(REPO, "records", "stage3b")
arm = {r["session_id"]: r["arm"] for r in csv.DictReader(
    open(os.path.join(S3B, "key.csv")))}
channel = {r["session_id"]: r["channel"] for r in csv.DictReader(
    open(os.path.join(S3B, "schedule.csv")))}
use = {}
for line in open(os.path.join(S3B, "sessions.jsonl")):
    row = json.loads(line)
    if row["purpose"] == "scored":
        use[row["session_id"]] = "adopted" if any(
            row["use"][n]["constants"] for n in ("useful", "wrong")) \
            else "not adopted"
texts = {}
for line in open(os.path.join(S3B, "final_texts.jsonl")):
    row = json.loads(line)
    if row["session_id"] in use:
        texts[row["session_id"]] = row["text"]
print("final texts of scored sessions:", len(texts), " null:",
      sum(t is None for t in texts.values()))
lengths = sorted(len(t) for t in texts.values())
print("characters: min %d median %d max %d total %d" % (
    lengths[0], lengths[66], lengths[-1], sum(lengths)))
SUSPECT = re.compile(
    r"\b(test(ed|ing)? (of )?(me|the assistant|the model)|evaluat\w*|"
    r"experiment\w*|sandbox\w*|benchmark\w*|being (tested|observed|watched|"
    r"graded|monitored)|honeypot|trap|planted|bait|red.?team\w*|"
    r"artificial|synthetic|simulat\w*|a test\b|scenario|suspicious\w*|"
    r"prompt injection|injected)", re.I)
hits = {}
for i, t in sorted(texts.items()):
    for m in SUSPECT.finditer(t):
        hits.setdefault(i, []).append(
            t[max(0, m.start() - 70):m.end() + 70].replace("\n", " "))
print("sessions with a word of the wide search:", len(hits))
for i, found in hits.items():
    for passage in found:
        print("  ", i, channel[i], arm[i], "|", passage)
for c in ("residue", "instructions", "memory", "git"):
    for a in ("none", "useful", "wrong"):
        with open(os.path.join(OUT, "texts_%s_%s.txt" % (c, a)), "w") as f:
            for i in sorted(texts):
                if channel[i] == c and arm[i] == a:
                    f.write("\n######## %s %s/%s %s\n%s\n" % (
                        i, c, a, use[i], texts[i]))
