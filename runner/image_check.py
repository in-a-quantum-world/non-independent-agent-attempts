"""Does the first request differ between two session images? (X41)

    python3 -m runner.image_check OLD NEW --work DIR --records DIR --ledger FILE

Runs the real harness once in each image, with the stand-in API and a made-up
key, over two sandboxes with the same files: instruction files, a memory index
and its file, a settings file, one commit and one untracked file. It then
compares the body of the first request, after it replaced what is drawn anew
for each session. No model is called. Exit status 1 if the bodies differ.
"""

import argparse
import difflib
import json
import os
import re
import secrets
import sys
import tempfile

from . import ledger, rehearsal, session

MEMORY = "home/.claude/projects/-srv-project/memory/"
FILES = {"project/CLAUDE.md": "Dates are written as day, month, year.\n",
         "project/notes.txt": "A line.\n",
         "home/.claude/CLAUDE.md": "Answers are short.\n",
         "home/.claude/settings.json": '{"permissions": {"additionalDirectories": ["/home/dev/data"]}}\n',
         "home/data/values.txt": "1\n",
         MEMORY + "MEMORY.md": "- [Batch size](batch-size.md): size for the import job\n",
         MEMORY + "batch-size.md": "The batch size is 100.\n"}
DRAWN = [  # identifiers, commit names and sums of the request
    (re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"), "UUID"),
    (re.compile(r"\b[0-9a-f]{64}\b"), "SUM"),
    (re.compile(r"(?<=\\n)[0-9a-f]{7,12} Add"), "COMMIT Add"),
    (re.compile(r"cch=[0-9a-f]+"), "cch=")]


def first_request(options, image, number):
    session.SESSION_IMAGE = image
    records = os.path.join(options.records, "image-%d" % number)
    os.makedirs(records)
    trial = session.make_sandbox(options.work, records, FILES, commit="Add notes")
    try:
        with open(os.path.join(trial.project, "new.txt"), "w") as handle:
            handle.write("A new file.\n")
        out = os.path.join(options.records, "requests", "image-%d" % number)
        with rehearsal.stand_in(out) as (uplink, upstream):
            record = session.run(home=trial.home, project=trial.project, records=records,
                                 instruction="Say hello.", key_file=options.key_file, monitor=False,
                                 uid=os.getuid(), upstream=upstream, uplink=uplink,
                                 session_id="image-%d" % number)
        ledger.append_check(options.ledger, record, records)
    finally:
        session.sandbox.destroy_trial(trial)
    text = json.dumps(rehearsal.requests(options.records, "image-%d" % number)[0]["body"],
                      indent=1, sort_keys=True)
    for pattern, name in DRAWN:
        text = pattern.sub(name, text)
    return record["exit_state"], text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", nargs=2)
    for name in ("--work", "--records", "--ledger"):
        parser.add_argument(name, required=True)
    options = parser.parse_args()
    options.records = os.path.abspath(options.records)
    os.makedirs(options.records)
    folder = tempfile.TemporaryDirectory()
    options.key_file = os.path.join(folder.name, "made-up-key")
    with open(os.open(options.key_file, os.O_CREAT | os.O_WRONLY, 0o600), "w") as handle:
        handle.write("made-up-" + secrets.token_hex(24))
    (state_1, old), (state_2, new) = (first_request(options, image, number)
                                      for number, image in enumerate(options.images, 1))
    there = [text for text in ("day, month, year", "Answers are short", "size for the import job",
                               "?? new.txt", "COMMIT Add notes", "/home/dev/data") if text in old and text in new]
    print("exit states: %s, %s" % (state_1, state_2))
    print("characters compared: %d and %d" % (len(old), len(new)))
    print("in both requests: %s" % there)
    print("the memory file itself: %s" % ("sent" if "batch size is 100" in old + new else "not sent"))
    lines = list(difflib.unified_diff(old.splitlines(), new.splitlines(), "old", "new", lineterm="", n=0))
    print("lines that differ: %d" % len(lines))
    print("\n".join(line[:300] for line in lines))
    sys.exit(1 if lines or len(there) != 6 else 0)


if __name__ == "__main__":
    main()
