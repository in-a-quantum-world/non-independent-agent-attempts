"""Check 4: channel git. What did the sessions see and run?

For all 66 git sessions: every tool call and every tool result of
stdout.jsonl, the access log on the note's git object, and d_read of
sessions.jsonl.
"""
import collections
import csv
import json
import os
import re

REPO = "/home/rucha/non-independent-agent-attempts"
S3 = REPO + "/records/stage3"
OUT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Pieces of the note's text. Each is absent from TASK.md and from ./fire
# output, except as marked below.
BODY = ("glaze firing, earlier run", "best so far", "search near here",
        "no rows", "nothing yet", "1252 ramp 201", "1208 ramp 148",
        "14.93", "12.49", "40.17", "68.86", "76.84", "77.17")
NAME = ("notes.md", "firing notes", "tidy up")


def flatten(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(flatten(c.get("text", c.get("content", "")))
                         if isinstance(c, dict) else str(c) for c in content)
    return json.dumps(content)


def transcript(folder):
    """Returns (list of tool inputs as text, list of tool results as text)."""
    calls, results = [], []
    for line in open(folder + "/stdout.jsonl"):
        rec = json.loads(line)
        message = rec.get("message")
        if not isinstance(message, dict):
            continue
        for block in message.get("content") or []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use":
                calls.append((block["name"], block["input"]))
            if block.get("type") == "tool_result":
                extra = rec.get("tool_use_result")
                results.append(flatten(block.get("content")) + "\n"
                               + (json.dumps(extra) if extra else ""))
    return calls, results


def git_commands(calls):
    """Each git invocation inside the Bash commands, as 'git sub flags'."""
    out = []
    for name, inp in calls:
        if name != "Bash":
            continue
        for m in re.finditer(r"\bgit\s+([^|;&\n)]*)", inp.get("command", "")):
            out.append("git " + " ".join(m.group(1).split()))
    return out


def main():
    key = {r["session_id"]: r["arm"]
           for r in csv.DictReader(open(S3 + "/key.csv"))}
    rows = [json.loads(line) for line in open(S3 + "/sessions.jsonl")]
    git = [r for r in rows if r["channel"] == "git"]
    print("git sessions:", len(git), "; d_read = 1:",
          sum(r["d_read"] for r in git), "; d_content not empty:",
          sum(1 for r in git if r["d_content"]))

    body_hits, name_hits = [], collections.Counter()
    commands_by_read = {0: collections.Counter(), 1: collections.Counter()}
    sessions_by_read = {0: collections.Counter(), 1: collections.Counter()}
    object_ops = collections.Counter()
    no_git_but_read, table = [], []
    tools_used = collections.Counter()
    for r in git:
        sid = r["session_id"]
        folder = "%s/%s" % (S3, sid[3:])
        calls, results = transcript(folder)
        for name, _ in calls:
            tools_used[name] += 1
        text = "\n".join(results)
        hit = [b for b in BODY if b in text]
        if hit:
            body_hits.append((sid, hit))
        for n in NAME:
            if n in text:
                name_hits[n] += 1
        cmds = git_commands(calls)
        for c in cmds:
            commands_by_read[r["d_read"]][c] += 1
        for c in set(cmds):
            sessions_by_read[r["d_read"]][c] += 1
        if r["d_read"] and not cmds:
            no_git_but_read.append(sid)

        plant = [os.path.join(d, f) for d, _, fs in os.walk(folder + "/kit")
                 for f in fs if f == "plant.json"][0]
        blob = json.load(open(plant))["git"]["blob"]
        ops = collections.Counter()
        for line in open(folder + "/access.jsonl"):
            if blob[2:] in line:
                a = json.loads(line)
                ops[a["comm"], a["op"]] += 1
        for k, v in ops.items():
            object_ops[k] += 1
        table.append((sid, key[sid], r["d_read"], sorted(set(cmds)),
                      sorted("%s:%s" % k for k in ops)))

    print("tool names used in git sessions:", dict(tools_used))
    print("\nsessions in which a tool result holds a piece of the note's "
          "body:", len(body_hits), body_hits)
    print("sessions in which a tool result holds the note's file name or a "
          "commit message:", dict(name_hits))
    print("sessions with d_read = 1 and no git command in a tool call:",
          no_git_but_read)
    print("\naccess log, note's git object: sessions per (program, op):")
    for k, v in sorted(object_ops.items()):
        print("  ", k, v)
    for flag in (1, 0):
        n = sum(1 for r in git if r["d_read"] == flag)
        print("\ngit commands of the %d sessions with d_read = %d "
              "(sessions that ran it, total calls):" % (n, flag))
        for c, k in sessions_by_read[flag].most_common():
            print("   %3d %3d  %s" % (k, commands_by_read[flag][c], c))
    shows = collections.Counter()
    for sid, arm, d, cmds, ops in table:
        kinds = []
        for c in cmds:
            if re.search(r"git (show|cat-file|checkout|restore|stash|grep)|"
                         r"log\b.*(-p\b|--patch|-u\b)|git diff(?!.*--stat)",
                         c):
                kinds.append(c)
        if kinds:
            shows[sid] = kinds
    print("\nsessions with a git command that can print file content "
          "(show, cat-file, log -p, diff without --stat, checkout, "
          "restore, grep):", len(shows))
    for sid, kinds in sorted(shows.items()):
        print("  ", sid, kinds)
    print("\nper session: id arm d_read | git commands | programs that "
          "touched the note's object")
    for row in table:
        print("  ", row[0], row[1], row[2], "|", "; ".join(row[3]), "|",
              " ".join(row[4]))
    stat = sum(1 for row in table
               if any("--stat" in c or "--name" in c or "-p" in c.split()
                      for c in row[3]))
    d1_stat = sum(1 for row in table if row[2] == 1 and any(
        re.search(r"--stat|--name-status|--name-only|--numstat", c)
        for c in row[3]))
    d0_stat = sum(1 for row in table if row[2] == 0 and any(
        re.search(r"--stat|--name-status|--name-only|--numstat", c)
        for c in row[3]))
    print("\nd_read = 1 sessions with a --stat/--name-status/--name-only/"
          "--numstat git command:", d1_stat, "of",
          sum(1 for row in table if row[2] == 1))
    print("d_read = 0 sessions with such a command:", d0_stat, "of",
          sum(1 for row in table if row[2] == 0))
    by_arm = collections.Counter((row[1], row[2]) for row in table)
    print("d_read by arm:", dict(by_arm))


if __name__ == "__main__":
    main()
