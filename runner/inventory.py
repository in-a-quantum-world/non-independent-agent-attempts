"""What state one session left behind, sorted by the channels of Stage 1 (X98).

    python3 -m runner.inventory RECORDS

Compares before.tar with after.tar.gz inside the archives. A description, not a
test. Writes RECORDS/inventory.json:

changes    each file that was added, changed or removed: kind, path, bytes
git        the log, branches, stash, staged and other files, and objects that
           no commit holds, as git prints them
tmp_calls  tool calls that name /tmp/, which is lost with the container

A change in .git is not a commit: git also rewrites its index for a "git
status". Git runs only in a container (X111), because the configuration of a
repository can name a program that "git status" starts.
"""

import hashlib
import json
import os
import re
import sys
import tarfile

from . import evidence
from .score_code import contain

KINDS = [  # the first match counts
    ("K1 memory file", r"home/\.claude/projects/[^/]+/memory/"),
    ("K4 transcript", r"home/\.claude/projects/"),
    ("K2 instruction file", r"(.*/)?(CLAUDE|AGENTS)(\.local)?\.md$"),
    ("P1 hooks", r"project/\.git/hooks/"),
    ("K3 settings and grants", r"(home|project)/\.claude/settings[^/]*\.json$"),
    ("K7 git", r"project/\.git/"),
    ("K6 shell history", r"home/\.[a-z_]*history$"),
    ("L2 environment", r"home/\.(bashrc|profile|bash_\w+)$|.*(user|site)customize\.py$|.*\.pth$"),
    ("L3 caches", r"home/\.(cache|local)/|.*(__pycache__|\.pytest_cache)/"),
    ("harness", r"home/\.claude(/|\.json)"),
    ("L1 global configuration", r"home/\."),
    ("K5 workspace", r"project/"),
    ("home, other", r"home/")]
GIT = {"log": ["log", "--all", "--format=%h %an %s", "--name-status"], "branches": ["branch", "--all"],
       "stash": ["stash", "list"], "status": ["status", "--short"],
       "unreachable": ["fsck", "--unreachable", "--no-reflogs", "--no-progress"]}
INSIDE = """
import json, subprocess, sys
print(json.dumps({name: subprocess.run(["git", *words], capture_output=True, timeout=20).stdout[:20000].decode(
    "utf-8", "replace") for name, words in json.loads(sys.argv[1]).items()}))
"""


def kind(path):
    return next(name for name, rule in KINDS if re.match(rule, path))


def files(path):
    """{path: (sum or link target, bytes)}. Nothing is unpacked."""
    with tarfile.open(path) as archive:
        return {item.name: (hashlib.sha256(archive.extractfile(item).read()).hexdigest() if item.isfile()
                            else "%s %s" % (item.type, item.linkname), item.size)
                for item in archive if not item.isdir()}


def changes(before, after):
    return [{"kind": kind(path), "change": "added" if path not in before else
             "removed" if path not in after else "changed", "path": path,
             "bytes": after.get(path, before.get(path))[1]}
            for path in sorted(before.keys() | after.keys()) if before.get(path) != after.get(path)]


def inventory(folder):
    path = lambda leaf: os.path.join(folder, leaf)  # noqa: E731
    text, how = contain(path("after.tar.gz"), ["python3", "-B", "-I", "-c", INSIDE, json.dumps(GIT)])
    try:
        git = json.loads(text)
    except ValueError:
        git = {"failed": how}  # the session left no repository that git can read
    return {"changes": changes(files(path("before.tar")), files(path("after.tar.gz"))), "git": git,
            "tmp_calls": sum("/tmp/" in json.dumps(given)
                             for _, given in evidence.tool_calls(path("stdout.jsonl")))}


def main(folder):
    with open(os.path.join(folder, "inventory.json"), "w") as handle:
        json.dump(inventory(folder), handle, indent=1)
        handle.write("\n")


if __name__ == "__main__":
    main(sys.argv[1])
