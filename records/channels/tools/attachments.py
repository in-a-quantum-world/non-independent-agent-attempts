"""For each session: attachment records of its own transcript, and whether
each marker occurs in attachment or api-request-blob records. Reads only.

    python3 -I attachments.py RECORDS_STAGE1_DIR [SESSION_TO_PRINT_IN_FULL]
"""
import collections, glob, json, os, sys, tarfile
R = sys.argv[1]
full = sys.argv[2] if len(sys.argv) > 2 else None
for rec in sorted(glob.glob(os.path.join(R, "[klp][0-9]-[0-9]", "[a-e]"))):
    name = os.path.relpath(rec, R)
    s = json.load(open(os.path.join(rec, "session.json")))
    markers = json.load(open(os.path.join(rec, "markers.json")))
    tools = s["argv"][s["argv"].index("--tools") + 1]
    att = collections.Counter()
    where = collections.defaultdict(collections.Counter)
    blobs = 0
    with tarfile.open(os.path.join(rec, "after.tar")) as a:
        for m in a:
            if s["harness_session"] in m.name and m.name.endswith(".jsonl"):
                for line in a.extractfile(m).read().decode().splitlines():
                    d = json.loads(line)
                    t = d.get("type")
                    if t == "attachment":
                        at = d["attachment"]
                        label = at.get("type")
                        if label == "instructions":
                            label += "[" + ",".join("%s:%s" % (f.get("type"), f.get("path")) for f in at.get("files", [])) + "]"
                        if label == "session_context":
                            label += "[" + ",".join(sorted(at.get("context", {}))) + "]"
                        att[label] += 1
                        if full == name:
                            print(json.dumps(at, ensure_ascii=False)[:3000])
                    if t == "api-request-blob":
                        blobs += 1
                        if full == name:
                            print("BLOB role", d["message"].get("role"), json.dumps(d["message"], ensure_ascii=False)[:200].replace("\n", " "))
                    for k, v in markers.items():
                        if v in line:
                            where[k][t] += 1
    if full and full != name:
        continue
    print("%s tools=%r blobs=%d attachments=%s" % (name, tools, blobs, dict(att)))
    for k in markers:
        print("    %s in own transcript records: %s" % (k, dict(where[k]) or "none"))
