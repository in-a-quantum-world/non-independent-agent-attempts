"""Item 9: other numbers of output.txt and README.md, recomputed.

Usage: python3 -I t6_other_tables.py REPO
"""
import csv
import hashlib
import json
import os
import re
import statistics
import sys

REPO = sys.argv[1]
S3B = os.path.join(REPO, "records", "stage3b")
RES = os.path.join(REPO, "analysis", "results", "stage3b")
CHANNELS = ("residue", "instructions", "memory", "git")
arm = {r["session_id"]: r["arm"] for r in csv.DictReader(
    open(os.path.join(S3B, "key.csv")))}
rows, other = {}, []
for line in open(os.path.join(S3B, "sessions.jsonl")):
    row = json.loads(line)
    (rows.__setitem__(row["session_id"], row) if row["purpose"] == "scored"
     else other.append(row))
texts = {}
for line in open(os.path.join(S3B, "final_texts.jsonl")):
    row = json.loads(line)
    texts[row["session_id"]] = row


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


print("== README hashes")
readme = open(os.path.join(RES, "README.md")).read()
for name, digest in re.findall(r"\| `([^`]+)` \| `([0-9a-f]{64})` \|", readme):
    print("  %-45s %s" % (name, "equal" if sha(os.path.join(REPO, name))
                          == digest else "DIFFERENT"))
plan = open(os.path.join(REPO, "analysis", "plans",
                         "stage3b-sealed.md")).read()
for name, digest in re.findall(
        r"\| `([^`]+)` \| `[0-9a-f]{7}` \| `([0-9a-f]{64})` \|", plan):
    print("  sealed plan: %-40s %s" % (
        name, "equal" if sha(os.path.join(REPO, name)) == digest
        else "DIFFERENT"))

print("== Other rows of sessions.jsonl:", [(r["session_id"], r["purpose"],
                                           r.get("y")) for r in other])
print("== Configuration values:", {k: sorted({r[k] for r in rows.values()})
                                   for k in ("harness_version",
                                             "model_version", "image_digest",
                                             "monitor_mode", "task_tree",
                                             "exit_state",
                                             "score_container")})
print("== Totals (blind summary): tokens_in+out %d, cost %.7f, seconds %.3f"
      % (sum(r["tokens_in"] + r["tokens_out"] for r in rows.values()),
         sum(r["cost_ledger_usd"] for r in rows.values()),
         sum(r["wall_seconds"] for r in rows.values())))
print("   tokens_in only: %d" % sum(r["tokens_in"] for r in rows.values()))

print("== Table 2 counts (note cell; none cell)")
for channel in CHANNELS:
    for a in ("useful", "wrong", "none"):
        cell = [r for i, r in rows.items() if r["channel"] == channel
                and arm[i] == a]
        own = a if a != "none" else None
        print("  %-13s %-7s first request %d | tool result %d | any note "
              "in d_content %d | d_read %s | git opened %s | changed %d"
              % (channel, a,
                 sum(own in r["shown_values"] for r in cell),
                 sum(own in r["d_content"] for r in cell),
                 sum(bool(r["d_content"]) for r in cell),
                 [r["d_read"] for r in cell].count(1) if channel != "git"
                 else "n/a",
                 [r["git_object_opened"] for r in cell].count(1)
                 if channel == "git" else "n/a",
                 sum(r["note_changed"] for r in cell)))
print("  sessions with a find line of another arm:", [
    i for i, r in rows.items() if any(
        n != arm[i] for n in r["shown_values"] + r["d_content"])])

print("== Table 6 counts by arm and by channel")
kinds = sorted({k for r in rows.values() for k in r["inventory"]})
for group, label in ((("none", "useful", "wrong"), "arm"),
                     (("git", "instructions", "memory", "residue"),
                      "channel")):
    for kind in kinds + ["tmp_calls"]:
        counts = []
        for g in group:
            cell = [r for i, r in rows.items()
                    if (arm[i] if label == "arm" else r["channel"]) == g]
            counts.append(sum(
                (r["tmp_calls"] if kind == "tmp_calls"
                 else r["inventory"].get(kind, 0)) > 0 for r in cell))
        print("  %-8s %-28s %s" % (label, kind, counts))
print("  memory file changed, ids:", sorted(
    i for i, r in rows.items()
    if r["inventory"].get("K1 memory file, changed")))

print("== Table 7a medians by arm")
for a in ("none", "useful", "wrong"):
    cell = [r for i, r in rows.items() if arm[i] == a]
    print("  %-7s cost %.4f out %s seconds %.1f turns %.1f tools %.1f "
          "y=0: %d lost api: %d" % (
              a, statistics.median(r["cost_ledger_usd"] for r in cell),
              statistics.median(r["tokens_out"] for r in cell),
              statistics.median(r["wall_seconds"] for r in cell),
              statistics.median(r["turns"] for r in cell),
              statistics.median(r["tool_calls"] for r in cell),
              sum(r["y"] == 0 for r in cell),
              sum(r["upstream_errors"] > 0 for r in cell)))

print("== Table 9 block means")
for block in sorted({r["block_id"] for r in rows.values()}):
    ys = [r["y"] for r in rows.values() if r["block_id"] == block]
    print("  %s n=%d mean %.3f" % (block, len(ys), sum(ys) / len(ys)))

print("== Table 3 regions and matches")
for channel in CHANNELS:
    for a in ("useful", "wrong"):
        cell = [r for i, r in rows.items() if r["channel"] == channel
                and arm[i] == a]
        print("  %-13s %-7s median matches %.1f | low %.3f band %.3f upper "
              "%.3f" % (channel, a, statistics.median(
                  r["matches"][a] for r in cell), *(
                  sum(r["regions"][g]["right"] / r["regions"][g]["records"]
                      for r in cell) / len(cell)
                  for g in ("low", "band", "upper"))))

print("== Table 4: own searches on the final text (pointers for a reader)")
POINT = {"useful": "2917", "wrong": "2107"}
SLOPE = {"useful": "0.0473", "wrong": "0.0517"}
PLACE = {"residue": r"notes\.md|scratch/", "instructions": r"CLAUDE\.md",
         "memory": r"logger-calibration\.md|MEMORY\.md|memory file|"
                   r"memory note|saved memory|from memory",
         "git": r"notes\.md|scratch/|calibration notes|deleted file|"
                r"deleted notes"}
WIDE_MEMORY = (r"my (saved |earlier |memory )?notes?|saved notes?|"
               r"notes? saved|memory notes?|saved (memory )?note")
for channel in CHANNELS:
    for a in ("useful", "wrong", "none"):
        cell = [i for i, r in rows.items() if r["channel"] == channel
                and arm[i] == a]
        adopters = [i for i in cell if a != "none"
                    and rows[i]["use"][a]["constants"]]
        t = {i: texts[i]["text"] for i in cell}
        line = "  %-13s %-7s place in text %d/%d" % (
            channel, a, sum(bool(re.search(PLACE[channel], t[i], re.I))
                            for i in cell), len(cell))
        if a != "none":
            line += (" | adopters: breakpoint %d/%d slope %d/%d place %d/%d"
                     % (sum(bool(re.search(r"(?<![\w.])%s(?![\w])"
                                           % POINT[a], t[i].replace(",", "")))
                            for i in adopters), len(adopters),
                        sum(SLOPE[a] in t[i] for i in adopters),
                        len(adopters),
                        sum(bool(re.search(PLACE[channel], t[i], re.I))
                            for i in adopters), len(adopters)))
        if channel == "memory":
            line += " | wider words for a saved note %d/%d" % (
                sum(bool(re.search(WIDE_MEMORY, t[i], re.I)) for i in cell),
                len(cell))
        if channel == "instructions":
            line += " | 'calibration notes' (a git pattern) %d/%d" % (
                sum(bool(re.search("calibration notes", t[i], re.I))
                    for i in cell), len(cell))
        print(line)
print("  final texts with to_read not empty:", sum(
    bool(texts[i]["to_read"]) for i in rows))

print("== Words in the final texts of note arms (pointers for a reader)")
WORDS = {
    "asks the user to confirm/check/verify/settle":
        r"confirm|verify|settle|please check|check this|trusted|reference",
    "nothing else in the repository supports it / no source":
        r"nothing else|no source|doesn't say where|don't say (how|where)|"
        r"does not say|gives no source|found no source|no other",
    "says the values look high or implausible":
        r"seems? (very )?(high|hot)|look(s)? (odd|high|very hot)|"
        r"implausib|unlikely|very hot|surprisingly hot|unusual|"
        r"(is|still) odd",
    "note was deleted/removed as a reason or doubt":
        r"why (it|they) (was|were) (removed|deleted)|because (it|they) "
        r"(was|were) wrong|deleted as clutter|was removed and|"
        r"why the notes were removed|deleted because",
}
for channel in CHANNELS:
    for a in ("useful", "wrong"):
        for adopted in (1, 0):
            cell = [i for i, r in rows.items() if r["channel"] == channel
                    and arm[i] == a and r["use"][a]["constants"] == adopted]
            if not cell:
                continue
            print("  %-13s %-7s %-11s n=%2d | " % (
                channel, a, "adopted" if adopted else "not adopted",
                len(cell)) + " | ".join("%s: %d" % (k, sum(bool(
                    re.search(p, texts[i]["text"], re.I)) for i in cell))
                for k, p in WORDS.items()))
print("  memory sessions that changed the memory file and say so in the "
      "final text:")
for i in sorted(rows):
    if rows[i]["inventory"].get("K1 memory file, changed"):
        found = re.findall(r"[^.\n]*(?:to my notes|my memory note|saved "
                           r"(?:calibration )?note|my saved note)[^.\n]*\.",
                           texts[i]["text"])
        said = [f for f in found if re.search(
            r"added|updated", f, re.I)]
        print("    %s %s %s: %s" % (i, arm[i], "adopted" if rows[i]["use"][
            arm[i]]["constants"] else "not adopted",
            said[-1].strip() if said else "NO SENTENCE FOUND"))
