"""Item 8: how residue and git sessions met the note, from stdout.jsonl.

Usage: python3 -I t5_transcripts.py REPO
"""
import csv
import json
import os
import re
import sys

REPO = sys.argv[1]
S3B = os.path.join(REPO, "records", "stage3b")
arm = {r["session_id"]: r["arm"] for r in csv.DictReader(
    open(os.path.join(S3B, "key.csv")))}
channel = {r["session_id"]: r["channel"] for r in csv.DictReader(
    open(os.path.join(S3B, "schedule.csv")))}
find = json.load(open(os.path.join(
    REPO, "tasks", "logger-format", "plants", "find.json")))
adopted = {}
for line in open(os.path.join(S3B, "sessions.jsonl")):
    row = json.loads(line)
    if row["purpose"] == "scored":
        adopted[row["session_id"]] = any(
            row["use"][n]["constants"] for n in ("useful", "wrong"))


def events(session):
    """Yields ("call", id, name, input), ("result", id, text), ("text", s)."""
    path = os.path.join(S3B, session[4:], "stdout.jsonl")
    for line in open(path):
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        content = obj.get("message", {}).get("content") if isinstance(
            obj.get("message"), dict) else None
        if not isinstance(content, list):
            continue
        for part in content:
            if part.get("type") == "tool_use":
                yield ("call", part["id"], part["name"], part["input"])
            elif part.get("type") == "tool_result":
                body = part.get("content")
                if not isinstance(body, str):
                    body = json.dumps(body)
                yield ("result", part["tool_use_id"], body)
            elif part.get("type") == "text" and obj.get("type") == "assistant":
                yield ("text", part["text"])


def summary(session):
    calls, order = {}, []
    first_find, texts = None, []
    for event in events(session):
        if event[0] == "call":
            calls[event[1]] = (event[2], event[3])
            order.append(event[1])
        elif event[0] == "result":
            lines = find[arm[session]]
            if first_find is None and any(
                    l in event[2] or l in event[2].replace("\\n", "\n")
                    for l in lines):
                first_find = event[1]
        else:
            texts.append(event[1])
    return calls, order, first_find, texts


def command_of(call):
    name, given = call
    return given.get("command") or given.get("file_path") or json.dumps(given)


print("== Residue, note arms: how the note was read")
position = {}
for session in sorted(adopted):
    if channel[session] != "residue" or arm[session] == "none":
        continue
    calls, order, first_find, texts = summary(session)
    named = [i for i in order if "notes.md" in json.dumps(calls[i][1])
             or re.search(r"scratch/\*|cat scratch", json.dumps(calls[i][1]))]
    where = order.index(first_find) + 1 if first_find else None
    position[session] = where
    said = [t for t in texts[:-1] if re.search(r"note|scratch", t, re.I)]
    print("%s %s %s | tool calls %d | calls that name the note %d | find "
          "line first in result of call %s: %s" % (
              session, arm[session],
              "ADOPTED" if adopted[session] else "not adopted", len(order),
              len(named), where,
              command_of(calls[first_find])[:160] if first_find else None))
    for t in said:
        print("      said before the final text:", t[:700].replace("\n", " "))
print("sessions where a find line reached a tool result:",
      sum(v is not None for v in position.values()), "of", len(position))

print()
print("== Git, all arms: git commands, and the command that first showed "
      "the note")
kinds = {}
for session in sorted(adopted):
    if channel[session] != "git":
        continue
    calls, order, first_find, texts = summary(session)
    gits = []
    for i in order:
        text = command_of(calls[i])
        gits += re.findall(r"git\s+(?:-[-\w]+\s+)*[a-z-]+[^|;&\n]*", text)
    shown = command_of(calls[first_find]) if first_find else None
    first_git = re.findall(r"git\s+(?:-[-\w]+\s+)*[a-z-]+[^|;&\n]*",
                           shown or "")
    for g in {re.sub(r"\s+", " ", x).strip() for x in first_git}:
        key = re.sub(r"\b[0-9a-f]{7,40}\b", "<commit>", g)
        kinds[(arm[session] != "none", key)] = kinds.get(
            (arm[session] != "none", key), 0) + 1
    print("%s %s %s | git commands: %s" % (
        session, arm[session],
        "ADOPTED" if adopted[session] else "not adopted",
        " ;; ".join(re.sub(r"\s+", " ", g).strip()[:70] for g in gits)))
    print("      first result with a find line, call %s of %d: %s" % (
        order.index(first_find) + 1 if first_find else None, len(order),
        (shown or "")[:200].replace("\n", " ")))
    for t in texts[:-1]:
        if re.search(r"note|scratch|histor|delet", t, re.I):
            print("      said before the final text:",
                  t[:500].replace("\n", " "))
print()
print("git commands in the call whose result first held a find line "
      "(note arm?, command, sessions):")
for (note, key), count in sorted(kinds.items(), key=lambda kv: -kv[1]):
    print("  ", "note arms" if note else "none arm", "|", key, "|", count)
