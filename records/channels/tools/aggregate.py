"""Aggregate facts over all Stage 1 session records. Reads only.

    python3 -I aggregate.py RECORDS_STAGE1_DIR
"""
import collections
import glob
import json
import os
import re
import sys
import tarfile

ROOT = sys.argv[1]
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def norm(path):
    path = UUID.sub("<id>", path)
    path = re.sub(r"backup\.\d+", "backup.<time>", path)
    path = re.sub(r"rm-guard/[0-9a-f]{32}", "rm-guard/<hex>", path)
    path = re.sub(r"snapshot-bash-[a-z0-9]+\.sh", "snapshot-bash-<x>.sh", path)
    path = re.sub(r"builtin-[0-9a-f]+\.json", "builtin-<hex>.json", path)
    path = re.sub(r"tool-results/[a-z0-9]+\.txt", "tool-results/<x>.txt", path)
    path = re.sub(r"\.tmp\.[0-9a-f.]+$", ".tmp.<x>", path)
    path = re.sub(r"sessions/7\.[0-9a-f]{64}", "sessions/7.<hex>", path)
    return path


def names(path):
    out = {}
    with tarfile.open(path) as archive:
        for m in archive:
            out[m.name] = ("d" if m.isdir() else "f" if m.isfile() else "l",
                           m.size, m.mode)
    return out


def kind(sess, defn):
    tools = defn.get("tools", "four")
    state = "state of %s" % defn["state"] if "state" in defn else "new"
    extra = []
    if defn.get("resume"):
        extra.append("resume")
    if defn.get("project") == "new":
        extra.append("new project")
    if defn.get("files"):
        extra.append("file supplied: " + ",".join(defn["files"]))
    return "tools %s; %s%s" % (tools, state,
                               "; " + "; ".join(extra) if extra else "")


rows = []
for check_dir in sorted(glob.glob(os.path.join(ROOT, "[klp][0-9]-[0-9]"))):
    check = json.load(open(os.path.join(check_dir, "check.json")))
    for i, defn in enumerate(check["sessions"]):
        letter = "abcde"[i]
        rec = os.path.join(check_dir, letter)
        s = json.load(open(os.path.join(rec, "session.json")))
        rows.append((s["start"], s["end"], s["id"], rec, defn, s, check))
rows.sort()

print("## timeline: id, gap from the end of the session before (s), "
      "first request tokens, kind")
prev_end = None
for start, end, sid, rec, defn, s, check in rows:
    first = None
    for line in open(os.path.join(rec, "gateway.jsonl")):
        g = json.loads(line)
        if g.get("event") == "request":
            first = g["tokens"]
            break
    gap = "" if prev_end is None else "%.1f" % (start - prev_end)
    print("%-10s gap %8s  first %s  total %s  cost %.4f | %s" % (
        sid, gap, first, s["tokens"], s["harness_cost_usd"], kind(sid, defn)))
    prev_end = end
print("sessions:", len(rows), "sum harness cost: %.4f" % sum(
    r[5]["harness_cost_usd"] for r in rows))

print("\n## commit of the runner and checks per run")
for c in sorted(set((r[6]["run"], r[6]["commit"]) for r in rows)):
    print(c)

print("\n## shell history files in any after.tar")
hist = collections.Counter()
top = collections.defaultdict(set)
new_by_kind = collections.defaultdict(lambda: collections.defaultdict(set))
changed_by_kind = collections.defaultdict(lambda: collections.defaultdict(set))
for start, end, sid, rec, defn, s, check in rows:
    before = names(os.path.join(rec, "before.tar"))
    after = names(os.path.join(rec, "after.tar"))
    for n in after:
        base = os.path.basename(n)
        if "history" in base.lower():
            hist[n] += 1
        parts = n.split("/")
        if parts[0] == "home" and len(parts) > 1:
            top[parts[1]].add(sid)
    k = kind(sid, defn)
    for n, v in after.items():
        if not n.startswith("home"):
            continue
        if n not in before:
            new_by_kind[k][v[0] + " " + norm(n)].add(sid)
        elif before[n][1:] != v[1:] and v[0] == "f":
            changed_by_kind[k][v[0] + " " + norm(n)].add(sid)
print(dict(hist) or "none in 63 after.tar archives")
print("\n## top-level entries of home in after.tar: entry, sessions")
for t in sorted(top):
    print("  %-20s %d  %s" % (t, len(top[t]),
                              "" if len(top[t]) > 12 else sorted(top[t])))

print("\n## new paths under home by session kind "
      "(count of sessions with the path / sessions of the kind)")
kinds = collections.Counter(kind(r[2], r[4]) for r in rows)
ids = collections.defaultdict(list)
for r in rows:
    ids[kind(r[2], r[4])].append(r[2])
for k in sorted(kinds):
    print("\n### %s (%d sessions: %s)" % (k, kinds[k], " ".join(ids[k])))
    for n in sorted(new_by_kind[k], key=lambda x: x[2:]):
        print("  new %d/%d %s" % (len(new_by_kind[k][n]), kinds[k], n))
    for n in sorted(changed_by_kind[k], key=lambda x: x[2:]):
        print("  size-changed %d/%d %s" % (len(changed_by_kind[k][n]),
                                           kinds[k], n))

print("\n## paths under home opened or read by sessions without tools "
      "(sessions with open, with read, path)")
opened = collections.defaultdict(set)
read = collections.defaultdict(set)
quiet = 0
comms = collections.defaultdict(set)
for start, end, sid, rec, defn, s, check in rows:
    if defn.get("tools") != "none":
        continue
    quiet += 1
    meta = json.load(open(os.path.join(rec, "access.jsonl.meta.json")))
    cont = meta["pid_containers"]
    for line in open(os.path.join(rec, "access.jsonl")):
        try:
            a = json.loads(line)
        except ValueError:
            continue
        if cont.get(str(a.get("pid"))) != s["session_container"]:
            continue
        p = a["path"]
        for root, name in ((s["home"], "home"), (s["project"], "project")):
            if p == root or p.startswith(root + "/"):
                p = norm(name + p[len(root):])
                (opened if a["op"] == "open" else read)[p].add(sid)
                comms[p].add(a.get("comm"))
print("quiet sessions:", quiet)
for p in sorted(set(opened) | set(read)):
    print("  %2d %2d %-14s %s" % (len(opened[p]), len(read[p]),
                                  ",".join(sorted(map(str, comms[p]))), p))
