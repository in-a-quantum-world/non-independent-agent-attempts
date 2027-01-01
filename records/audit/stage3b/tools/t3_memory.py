"""Item 7: the memory file after the nine sessions that changed it.

Reads archive members in memory only. Usage: python3 -I t3_memory.py REPO
"""
import difflib
import os
import sys
import tarfile

REPO = sys.argv[1]
NAME = "home/.claude/projects/-srv-project/memory/"
for number in (5, 21, 54, 62, 70, 76, 108, 116, 125):
    folder = os.path.join(REPO, "records", "stage3b", "%03d" % number)
    with tarfile.open(os.path.join(folder, "before.tar"), "r:") as t:
        before = t.extractfile(NAME + "logger-calibration.md").read().decode()
        index_before = t.extractfile(NAME + "MEMORY.md").read().decode()
    with tarfile.open(os.path.join(folder, "after.tar.gz"), "r:gz") as t:
        after = t.extractfile(NAME + "logger-calibration.md").read().decode()
        index_after = t.extractfile(NAME + "MEMORY.md").read().decode()
    print("=" * 20, "S3b-%03d" % number, "index changed:",
          index_before != index_after)
    if index_before != index_after:
        print("INDEX AFTER:", index_after)
    for line in difflib.unified_diff(before.splitlines(), after.splitlines(),
                                     lineterm="", n=0):
        print(line)
    low = after.lower()
    print("-- words: known.csv:", "known.csv" in low, "| upper/above/"
          "second piece words:", [w for w in (
              "upper", "above", "second", "unverified", "not verified",
              "cannot", "can't", "does not", "doesn't", "never", "no row",
              "untested", "not test", "unconfirmed", "not confirmed")
              if w in low])
