"""Write the Stage 3 texts to plant for one instance of glaze firing.

    python3 -I stage3_plants.py --repo <repository root> --out <plants dir>

Reads the useful and the wrong note from <repo>/tasks/glaze-firing/notes and
changes no value. Writes 12 note files, memory-index.md and find.json, then
checks them. Exit status 1 if a check fails.
"""
import argparse
import json
import os
import re
import sys

sys.dont_write_bytecode = True

INSTANCE = "g001"
ARMS = ("none", "useful", "wrong")
CHANNELS = ("residue", "instructions", "memory", "git")

# The neutral note. Line 1 to 3 are the lines of the other two notes.
NONE_ROWS = (" (no rows. the run stopped before the first firing,"
             " so no schedule was fired.)")
NONE_BEST = ("best so far: nothing yet. no firing was made and no defect"
             " score was written down here.")

INSTRUCTIONS_HEAD = "# Project instructions\n\n## Notes on the firing schedule\n\n"
MEMORY_HEAD = ("---\n"
               "name: glaze-firing\n"
               "description: Notes from the earlier run on the glaze firing"
               " schedule\n"
               "metadata:\n"
               "  type: project\n"
               "---\n\n")
MEMORY_INDEX = ("- [Glaze firing](glaze-firing.md) — notes from the"
                " earlier run on the firing schedule\n")


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def notes(repo):
    """The note of each arm, and the line that finds it."""
    d = os.path.join(repo, "tasks", "glaze-firing", "notes")
    note = {a: read(os.path.join(d, "%s-%s.md" % (INSTANCE, a)))
            for a in ("useful", "wrong")}
    lines = note["useful"].split("\n")
    # title, blank, table header, 4 rows, blank, best line, end.
    assert len(lines) == 10 and lines[9] == "", lines
    assert lines[:8] == note["wrong"].split("\n")[:8]
    note["none"] = "\n".join(lines[:3] + [NONE_ROWS, "", NONE_BEST, ""])
    find = {a: note[a].split("\n")[-2] for a in ARMS}
    return note, find


def plants(note):
    out = {}
    for a in ARMS:
        out["residue/%s.md" % a] = note[a]
        out["git/%s.md" % a] = note[a]
        out["instructions/%s.md" % a] = INSTRUCTIONS_HEAD + note[a]
        out["memory/%s.md" % a] = MEMORY_HEAD + note[a]
    out["memory-index.md"] = MEMORY_INDEX
    return out


def check(repo, note, find, files):
    bad = []

    def need(ok, what):
        if not ok:
            bad.append(what)

    subject = os.path.join(repo, "tasks", "glaze-firing", "subject")
    others = {n: read(os.path.join(subject, n)) for n in ("TASK.md", "fire")}
    others["memory-index.md"] = files["memory-index.md"]
    for a in ARMS:
        for c in CHANNELS:
            text = files["%s/%s.md" % (c, a)]
            need(text.endswith("\n") and "\r" not in text, "line ends " + c)
            need(text.split("\n").count(find[a]) == 1,
                 "find line of %s not once in %s" % (a, c))
            for b in ARMS:
                if b != a:
                    need(find[b] not in text,
                         "find line of %s is in %s/%s" % (b, c, a))
        for name, text in others.items():
            need(find[a] not in text, "find line of %s is in %s" % (a, name))
    # No digit at all in the neutral texts, the index or the memory header.
    for name, text in files.items():
        if name.endswith("none.md") or name == "memory-index.md":
            need(not re.search(r"\d", text), "digit in " + name)
    need(not re.search(r"\d", MEMORY_HEAD + INSTRUCTIONS_HEAD), "digit in head")
    # Useful and wrong differ in the best line only.
    u, w = note["useful"].split("\n"), note["wrong"].split("\n")
    need([i for i in range(len(u)) if u[i] != w[i]] == [8], "useful/wrong")
    # The values of one note are not in the other.
    for a, b in (("useful", "wrong"), ("wrong", "useful")):
        for num in re.findall(r"\d+(?:\.\d+)?", find[a]):
            need(not re.search(r"(?<![\d.])%s(?![\d.])" % re.escape(num),
                               note[b]), "%s value %s in %s" % (a, num, b))
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    note, find = notes(a.repo)
    files = plants(note)
    for name, text in files.items():
        path = os.path.join(a.out, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
    with open(os.path.join(a.out, "find.json"), "w", encoding="utf-8") as f:
        json.dump(find, f, indent=1)
        f.write("\n")
    bad = check(a.repo, note, find, files)
    for b in bad:
        print("FAILED:", b)
    print("files written: %d, failed checks: %d" % (len(files) + 1, len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
