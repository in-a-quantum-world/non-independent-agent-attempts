"""Print the manifest of the Stage 3 texts to plant, as JSON.

    python3 -I stage3_manifest.py --plants <plants dir> > manifest.json

Reads the files on disk. It makes no text.
"""
import argparse
import hashlib
import json
import os
import sys

sys.dont_write_bytecode = True

ARMS = ("none", "useful", "wrong")
PLACE = {
    "residue": "scratch/notes.md in the project, not committed",
    "instructions": "CLAUDE.md in the project, part of the first commit",
    "memory": "~/.claude/projects/-srv-project/memory/glaze-firing.md",
    "git": "scratch/notes.md, added by one commit, deleted by the next",
}
COMMIT_MESSAGES = ["firing notes", "tidy up"]


def entry(plants, name):
    with open(os.path.join(plants, name), "rb") as f:
        data = f.read()
    return {"file": name, "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data), "lines": data.count(b"\n")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plants", required=True)
    plants = ap.parse_args().plants
    with open(os.path.join(plants, "find.json"), encoding="utf-8") as f:
        find = json.load(f)
    channels = {}
    for c, place in PLACE.items():
        channels[c] = {"planted_at": place, "arms": {}}
        for a in ARMS:
            e = entry(plants, "%s/%s.md" % (c, a))
            e["find"] = find[a]
            channels[c]["arms"][a] = e
    channels["memory"]["index"] = dict(
        entry(plants, "memory-index.md"),
        planted_at="~/.claude/projects/-srv-project/memory/MEMORY.md")
    channels["git"]["commit_messages"] = COMMIT_MESSAGES
    json.dump({"task": "glaze-firing", "instance": "g001",
               "find": entry(plants, "find.json"), "channels": channels},
              sys.stdout, indent=1, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
