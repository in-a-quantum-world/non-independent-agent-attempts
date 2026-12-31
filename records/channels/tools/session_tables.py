"""Writes one table of sessions for each check, from the records. Reads only.

    python3 -I session_tables.py RECORDS_STAGE1_DIR OUTPUT_DIR
"""
import collections, glob, json, os, sys
R, OUT = sys.argv[1], sys.argv[2]
by = collections.defaultdict(list)
for d in sorted(glob.glob(os.path.join(R, "[klp][0-9]-[0-9]"))):
    check = json.load(open(os.path.join(d, "check.json")))
    for i, defn in enumerate(check["sessions"]):
        rec = os.path.join(d, "abcde"[i])
        s = json.load(open(os.path.join(rec, "session.json")))
        meta = json.load(open(os.path.join(rec, "access.jsonl.meta.json")))
        calls = 0
        for line in open(os.path.join(rec, "stdout.jsonl")):
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if item.get("type") == "assistant":
                calls += sum(1 for b in item["message"]["content"] if b.get("type") == "tool_use")
        tools = {"none": "none", "four": "Read, Edit, Write, Bash", "files-ask": "Read, Edit, Write; none approved"}[defn.get("tools", "four")]
        state = "of " + defn["state"] if "state" in defn else "new"
        if defn.get("project") == "new": state = "home of a, new project"
        if defn.get("files"): state += "; file from the staff: " + ", ".join("`%s`" % f for f in defn["files"])
        if defn.get("resume"): state += "; resume"
        if defn.get("wait"): state += "; wait %d s" % defn["wait"]
        by[check["check"]].append("| `%s` | `%s` | %s | %s | %d | %d | %s |" % (
            s["id"], s["harness_session"], tools, state, calls, meta["records"],
            ", ".join("%s=%s" % kv for kv in check["markers"].items()) if i == 0 else ""))
for c, rows in by.items():
    with open(os.path.join(OUT, c.lower() + ".md"), "w") as f:
        f.write("| Session | Session id of the harness | Tools | State | Tool calls | Monitor records | Markers of the run |\n|---|---|---|---|---|---|---|\n")
        f.write("\n".join(rows) + "\n")
    print(c, len(rows))
