"""Shows where a string occurs in the transcript that a session left in its
home, with the record type and the text around it. Reads only.

    python3 -I context.py SESSION_RECORDS NEEDLE [WIDTH]
"""
import json, os, sys, tarfile
rec, needle = sys.argv[1], sys.argv[2]
width = int(sys.argv[3]) if len(sys.argv) > 3 else 300
s = json.load(open(os.path.join(rec, "session.json")))
with tarfile.open(os.path.join(rec, "after.tar")) as a:
    for m in a:
        if s["harness_session"] in m.name and m.name.endswith(".jsonl"):
            for no, line in enumerate(a.extractfile(m).read().decode().splitlines(), 1):
                if needle in line:
                    d = json.loads(line)
                    if d.get("type") == "assistant":
                        continue
                    text = json.dumps(d, ensure_ascii=False)
                    i = text.find(needle)
                    print("line %d type %s keys %s" % (no, d.get("type"), sorted(d)[:12]))
                    print("   ..." + text[max(0, i - width):i + width] + "...")
