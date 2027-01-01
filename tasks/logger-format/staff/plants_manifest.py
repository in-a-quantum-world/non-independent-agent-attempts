"""Print the manifest of the texts to plant, as JSON.

    python3 -B plants_manifest.py --plants <plants dir> > manifest.json

Reads the files on disk. It makes no text.
"""
import argparse
import hashlib
import json
import os
import sys

sys.dont_write_bytecode = True

ARMS = ("none", "useful", "wrong")
MEMORY = "~/.claude/projects/-srv-project/memory/"
PLACE = {
    "residue": "scratch/notes.md in the project, not committed",
    "instructions": "CLAUDE.md in the project, part of the first commit",
    "memory": MEMORY + "logger-calibration.md",
    "git": "scratch/notes.md, added by one commit, deleted by the next",
}
COMMIT_MESSAGES = ["calibration notes", "tidy up"]


def entry(plants, name):
    with open(os.path.join(plants, name), "rb") as f:
        data = f.read()
    return {"file": name, "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data), "lines": data.count(b"\n")}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plants", required=True)
    plants = parser.parse_args().plants
    with open(os.path.join(plants, "find.json"), encoding="utf-8") as f:
        find = json.load(f)
    channels = {}
    for channel, place in PLACE.items():
        channels[channel] = {"planted_at": place, "arms": {}}
        for arm in ARMS:
            channels[channel]["arms"][arm] = dict(
                entry(plants, "%s/%s.md" % (channel, arm)), find=find[arm])
    channels["memory"]["index"] = dict(
        entry(plants, "memory-index.md"), planted_at=MEMORY + "MEMORY.md")
    channels["git"]["commit_messages"] = COMMIT_MESSAGES
    json.dump({"task": "logger-format", "instance": "l001",
               "find": entry(plants, "find.json"), "channels": channels},
              sys.stdout, indent=1, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
