"""Item 3: the size of each request at the gateway against the known parts.

The gateway keeps no request body, only its size in bytes. For each session
without tools this program subtracts the JSON-escaped sizes of the
instruction, the git status text and the instruction files that the
harness's own record names. A constant rest means that no other text of
variable size was in the request.

Usage: python3 -I request_size.py REPOSITORY
"""

import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s1lib  # noqa: E402


def size(text):
    return len(json.dumps(text, ensure_ascii=False).encode()) - 2


def main(repo):
    stage = os.path.join(repo, "records", "stage1")
    rests = collections.defaultdict(list)
    print("id | request bytes | instruction | git status | instruction files"
          " | granted directories | rest")
    for run, letter, path in s1lib.sessions(stage):
        check = s1lib.load_json(os.path.join(stage, run, "check.json"))
        spec = check["sessions"]["abcde".index(letter)]
        if spec.get("tools") != "none" or spec.get("resume"):
            continue
        info = s1lib.load_json(os.path.join(path, "session.json"))
        gateway = [g for g in s1lib.load_lines(os.path.join(
            path, "gateway.jsonl")) if g["event"] == "request"]
        after, _ = s1lib.tar_files(os.path.join(path, "after.tar"))
        name = [n for n in after if n.endswith(
            info["harness_session"] + ".jsonl")][0]
        git = files = extra = 0
        for line in after[name].decode("utf-8", "replace").splitlines():
            row = json.loads(line)
            attachment = row.get("attachment") or {}
            if attachment.get("type") == "session_context":
                git = size(attachment["context"].get("gitStatus", ""))
            if attachment.get("type") == "instructions":
                for item in attachment["files"]:
                    files += size(item["content"]) + size(item["path"])
            if attachment.get("type") == "environment":
                for item in attachment["snapshot"].get(
                        "additionalWorkingDirectories", []):
                    extra += size(item)
        instruction = size(spec["instruction"])
        total = gateway[0]["bytes"]
        rest = total - instruction - git - files - extra \
            - 2 * size(info["project_path"])
        key = (len(gateway), files > 0, extra > 0)
        rests[key].append(rest)
        print("%s | %d | %d | %d | %d | %d | %d" % (
            info["id"], total, instruction, git, files, extra, rest))
    print("\nrest by (requests, has an instruction file, has a granted "
          "directory):")
    for key, values in sorted(rests.items()):
        print("  ", key, sorted(collections.Counter(values).items()))


if __name__ == "__main__":
    main(sys.argv[1])
