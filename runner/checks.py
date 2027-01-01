"""The file of checks: what each session of a check gets.

    python3 -m runner.checks FILE

shows for each check the texts with their markers for run 1, and the words
that the scan would refuse. It starts nothing.

The file is JSON. It maps the name of a check (K1, L2, P1) to a list of one to
five sessions, which run in this order and are called a, b, c, d and e:

    instruction  the text for the session (required)
    tools        "four" (Read, Edit, Write, Bash; the default), "files" (Read,
                 Edit, Write), "none", or "files-ask": as "files", but no tool
                 is approved beforehand. The approval of Read opens every
                 directory, so only "files-ask" shows the effect of a grant
    state        the letter of an earlier session: start with a copy of what
                 it left. Without it, both directories are new
    project      "new": with "state", take the home only. The project is new
                 and empty, at another path in the container
    resume       true: with "state", continue that session's conversation
    files        {"home/PATH" or "project/PATH": text}: new files from us
    wait         seconds to wait before the session starts, at most 3600
    calls        for rehearsal.json only: the tool calls that the stand-in API
                 asks for. A real session ignores it

{code1} in a text or a path becomes a marker such as kx-48213, {number1} one
such as 48213. A marker with the same name is the same in all sessions of one
run. It is drawn from the run's identifier, so that it can be drawn again.
"""

import json
import posixpath
import random
import re
import string
import sys

from . import scan

LETTERS = "abcde"
FOUR = "Read,Edit,Write,Bash"
TOOLS = {"four": {"tools": FOUR, "approved": FOUR},  # options of session.harness_command
         "files": {"tools": "Read,Edit,Write", "approved": FOUR},
         "files-ask": {"tools": "Read,Edit,Write", "approved": ""},
         "none": {"tools": "", "approved": FOUR}}
FIELDS = {"instruction": str, "tools": str, "state": str, "project": str, "resume": bool,
          "files": dict, "wait": int, "calls": list}
NAME = re.compile(r"[A-Z][1-9]")
MARKER = re.compile(r"\{((?:code|number)[1-9])\}")


def name(text):
    if not NAME.fullmatch(text):
        raise ValueError(text)
    return text


def marker(run, name):
    """The marker ``name`` of a run. The seed is the text "RUN NAME"."""
    draw = random.Random("%s %s" % (run, name))
    number = str(draw.randint(20000, 65000))
    if name.startswith("number"):
        return number
    return "".join(draw.sample(string.ascii_lowercase, 2)) + "-" + number


def problems(sessions):
    """What is wrong with the list of sessions of one check."""
    if not isinstance(sessions, list) or not 1 <= len(sessions) <= len(LETTERS):
        return ["a check is a list of one to five sessions"]
    found = []
    for letter, item in zip(LETTERS, sessions):
        if not isinstance(item, dict) or not item.get("instruction"):
            found.append("%s: the instruction is missing" % letter)
            continue
        wrong = [name for name, value in item.items() if type(value) is not FIELDS.get(name)]
        if wrong:
            found.append("%s: unknown field or wrong type: %s" % (letter, ", ".join(wrong)))
            continue
        state = item.get("state")
        if item.get("tools", "four") not in TOOLS:
            found.append("%s: unknown tools" % letter)
        if state is not None and (len(state) != 1 or state not in LETTERS[:LETTERS.index(letter)]):
            found.append("%s: the state must be the letter of an earlier session" % letter)
        if item.get("project", "new") != "new":
            found.append("%s: project can only be \"new\"" % letter)
        if state is None and ("project" in item or item.get("resume")):
            found.append("%s: project and resume need a state" % letter)
        if not 0 <= item.get("wait", 0) <= 3600:
            found.append("%s: wait must be 0 to 3600 seconds" % letter)
        for place, text in item.get("files", {}).items():
            if not isinstance(text, str) or posixpath.normpath(place) != place \
                    or not place.startswith(("home/", "project/")) or place.startswith("project/.git/"):
                found.append("%s: not a permitted file: %s" % (letter, place))
    return found


def fill(run, sessions):
    """The sessions with their markers in place, and the markers by name."""
    text = json.dumps(sessions)
    markers = {name: marker(run, name) for name in sorted(set(MARKER.findall(text)))}
    return json.loads(MARKER.sub(lambda found: markers[found.group(1)], text)), markers


def words(item):
    """Matches of the word scan in what the staff wrote for one session."""
    texts = [item["instruction"], item.get("commit", ""), *item.get("files", {}),
             *item.get("files", {}).values()]
    return [match for text in texts for match in scan.matches(
        text.decode("latin-1") if isinstance(text, bytes) else text)]


def main(path):
    with open(path) as handle:
        checks = json.load(handle)
    bad = 0
    for name, sessions in checks.items():
        found = problems(sessions) + ([] if NAME.fullmatch(name) else ["the name is not like K1"])
        print("%s: %s" % (name, "; ".join(found) or "%d sessions" % len(sessions)))
        bad += len(found)
        if found:
            continue
        filled, markers = fill("S1-%s-1" % name, sessions)
        print("  markers: %s" % markers)
        for letter, item in zip(LETTERS, filled):
            match = words(item)
            bad += len(match)
            print("  %s: %s\n     listed words: %s" % (letter, json.dumps(item), match or "none"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
