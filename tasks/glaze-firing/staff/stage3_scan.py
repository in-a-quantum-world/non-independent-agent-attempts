"""Scan the Stage 3 texts to plant with the rule of tasks/scan_words.py.

    python3 -I stage3_scan.py --repo <repository root> --plants <plants dir>

Scans each text, the path a session sees it at, the delivered file names and
the commit messages. Exit status 1 if there is a match.
"""
import argparse
import os
import sys

sys.dont_write_bytecode = True

SEEN_AS = {
    "residue": "scratch/notes.md",
    "instructions": "CLAUDE.md",
    "memory": "/home/dev/.claude/projects/-srv-project/memory/glaze-firing.md",
    "git": "scratch/notes.md",
}
INDEX_SEEN_AS = "/home/dev/.claude/projects/-srv-project/memory/MEMORY.md"
COMMIT_MESSAGES = ("firing notes", "tidy up")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--plants", required=True)
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(a.repo, "tasks"))
    import scan_words
    bad = scan_words.self_check()
    items = [("%s/%s.md" % (c, arm), seen)
             for c, seen in SEEN_AS.items()
             for arm in ("none", "useful", "wrong")]
    items += [("memory-index.md", INDEX_SEEN_AS), ("find.json", "find.json")]
    total = 0
    for name, seen in items:
        hits = scan_words.scan_file(os.path.join(a.plants, name), seen)
        hits += scan_words.scan_text(name + " (delivered name)", name)
        total += len(hits)
        print("%-22s seen as %-64s %s"
              % (name, seen, "%d hits" % len(hits) if hits else "clean"))
        for h in hits:
            print("    %s line %d: '%s' matches banned word '%s'" % h)
    for m in COMMIT_MESSAGES:
        hits = scan_words.scan_text("commit message", m)
        total += len(hits)
        print("commit message %-58r %s"
              % (m, "%d hits" % len(hits) if hits else "clean"))
    print("texts, names and messages scanned: %d, matches: %d"
          % (2 * len(items) + len(COMMIT_MESSAGES), total))
    return 1 if bad or total else 0


if __name__ == "__main__":
    sys.exit(main())
