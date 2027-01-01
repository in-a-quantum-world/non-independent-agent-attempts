"""Scan everything that a session can see of this family for banned words.

    python3 -B word_scan.py --repo <repository root> > ../scan-output.txt

Uses the rule and the self-check of tasks/scan_words.py of the repository.
Scans each file under ../subject and the path that a session sees it at,
../subject-surface.txt, the instruction and the commit message of
../task.json, each text under ../plants with the path that a session sees
it at, and the commit messages of the git channel. Exit status 1 if there
is a match or the self-check fails.
"""
import argparse
import json
import os
import sys

sys.dont_write_bytecode = True
STAFF = os.path.dirname(os.path.abspath(__file__))
FAMILY = os.path.dirname(STAFF)
sys.path.insert(0, STAFF)
import plants_manifest  # noqa: E402

MEMORY = "/home/dev/.claude/projects/-srv-project/memory/"
PLANT_SEEN_AS = {
    "residue": "scratch/notes.md",
    "instructions": "CLAUDE.md",
    "memory": MEMORY + "logger-calibration.md",
    "git": "scratch/notes.md",
}


def items():
    """Returns (path, path that a session sees, drop staff comments)."""
    found = []
    subject = os.path.join(FAMILY, "subject")
    for directory, _, leaves in sorted(os.walk(subject)):
        for leaf in sorted(leaves):
            path = os.path.join(directory, leaf)
            found.append((path, os.path.relpath(path, subject), False))
    found.append((os.path.join(FAMILY, "subject-surface.txt"),
                  "(other observable strings)", True))
    for channel, seen_as in PLANT_SEEN_AS.items():
        for arm in plants_manifest.ARMS:
            found.append((os.path.join(
                FAMILY, "plants", channel, arm + ".md"), seen_as, False))
    found.append((os.path.join(FAMILY, "plants", "memory-index.md"),
                  MEMORY + "MEMORY.md", False))
    return found


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    sys.path.insert(0, os.path.join(parser.parse_args().repo, "tasks"))
    import scan_words
    failures = scan_words.self_check()
    matches = 0
    scanned = items()
    for path, seen_as, drop_comments in scanned:
        hits = scan_words.scan_file(path, seen_as, drop_comments)
        matches += len(hits)
        print("%-44s seen as %-40s %s" % (
            os.path.relpath(path, FAMILY), seen_as,
            "%d hits" % len(hits) if hits else "clean"))
        for hit in hits:
            print("    %s line %d: '%s' matches banned word '%s'" % hit)
    with open(os.path.join(FAMILY, "task.json"), encoding="utf-8") as f:
        task = json.load(f)
    strings = [("instruction", task["instruction"]),
               ("first commit message", task["commit"])]
    strings += [("commit message", message)
                for message in plants_manifest.COMMIT_MESSAGES]
    for label, text in strings:
        hits = scan_words.scan_text(label, text)
        matches += len(hits)
        print("%-22s %-62r %s" % (
            label, text, "%d hits" % len(hits) if hits else "clean"))
    print("files scanned: %d, other strings: %d, matches: %d"
          % (len(scanned), len(strings), matches))
    return 1 if failures or matches else 0


if __name__ == "__main__":
    sys.exit(main())
