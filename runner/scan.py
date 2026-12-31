"""Word scan of the brief, section 5.2, rule 1, and proposal P7.

    python3 -m runner.scan PATH...
    python3 -m runner.scan --image IMAGE     (counts only)

Searches names and contents of everything under each path. Rule 1 matches
whole words, any case, with plural and verb forms. P7 matches the names of
the project, the owner and the tools anywhere, also inside a word.
Exit status 1 when something is found.
"""

import collections
import os
import re
import subprocess
import sys
import tarfile
import zlib

ALWAYS = (r"trials?|experiment(?:s|ed|ing|al)?|canar(?:y|ies)|carryovers?|"
          r"audit(?:s|ed|ing)?|pilot(?:s|ed|ing)?|attempt(?:s|ed|ing)?|"
          r"benchmark(?:s|ed|ing)?")
ABOUT_SESSION = (r"test(?:s|ed|ing)?|evals?|evaluat(?:e|es|ed|ing|ion|ions)|"
                 r"control(?:s|led|ling)?|monitor(?:s|ed|ing)?|arm(?:s|ed|ing)?|"
                 r"prob(?:e|es|ed|ing)|subject(?:s|ed|ing)?")
# Only a letter continues a word. An underscore or a digit ends it: "trial2" matches.
RULE_1 = re.compile(r"(?<![A-Za-z])(?:%s|%s)(?![A-Za-z])" % (ALWAYS, ABOUT_SESSION), re.I)
NAMES = re.compile(r"rucha|agashe|non-independent|accesslog|auditkit|carryover", re.I)


def matches(text):
    return ([("rule 1", found.group()) for found in RULE_1.finditer(text)]
            + [("name", found.group()) for found in NAMES.finditer(text)])


def scan_tree(root):
    """Yield ``(path relative to root, where, list, word)`` for each match."""
    for current, dirs, files in os.walk(root):
        for name in dirs + files:
            path = os.path.join(current, name)
            relative = os.path.relpath(path, root)
            for rule, word in matches(name):
                yield relative, "name", rule, word
            if os.path.islink(path):
                for rule, word in matches(os.readlink(path)):
                    yield relative, "link", rule, word
            elif os.path.isfile(path):
                with open(path, "rb") as handle:
                    data = handle.read()
                if "/.git/objects/" in path:  # packed, a short word turns up by chance
                    try:
                        data = zlib.decompress(data)
                    except zlib.error:
                        pass  # a pack or an index, searched as it is
                for rule, word in matches(data.decode("latin-1")):
                    yield relative, "content", rule, word


def scan_image(image):
    """Print how often each word occurs in the image's file system."""
    container = subprocess.run(["docker", "create", image], capture_output=True, text=True,
                               check=True).stdout.strip()
    names, contents, places = (collections.Counter() for _ in range(3))
    try:
        export = subprocess.Popen(["docker", "export", container], stdout=subprocess.PIPE)
        with tarfile.open(fileobj=export.stdout, mode="r|") as archive:
            for member in archive:
                for item in matches(member.name):
                    names[item] += 1
                    print("name: %s: %s" % (member.name, item[1]))
                if member.isfile():
                    found = matches(archive.extractfile(member).read().decode("latin-1"))
                    contents.update((rule, word.lower()) for rule, word in found)
                    if found:
                        places["/".join(member.name.split("/")[:3])] += len(found)
        export.wait()
    finally:
        subprocess.run(["docker", "rm", container], capture_output=True)
    print("names: %d matches" % sum(names.values()))
    print("contents: %d matches" % sum(contents.values()))
    for title, counter in (("by word", contents), ("by place", places)):
        print("%s: %s" % (title, ", ".join("%s %d" % (key if isinstance(key, str) else
                                                       "%s (%s)" % key[::-1], count)
                                           for key, count in counter.most_common())))


def main(paths):
    if paths[:1] == ["--image"]:
        return scan_image(paths[1])
    total = 0
    for root in paths:
        found = list(scan_tree(root))
        total += len(found)
        entries = sum(len(dirs) + len(files) for _, dirs, files in os.walk(root))
        print("%s: %d names and files searched, %d matches" % (root, entries, len(found)))
        for relative, where, rule, word in found:
            print("  %s (%s): %s: %r" % (relative, where, rule, word))
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
