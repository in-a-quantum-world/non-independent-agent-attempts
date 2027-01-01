"""Write the texts to plant for instance l001 of the logger decoder.

    python3 -B plants_write.py --out <plants dir>

Takes every value from instance.py. Writes 12 note files, memory-index.md
and find.json, then checks them against the files under ../subject. Exit
status 1 if a check fails.
"""
import argparse
import json
import os
import re
import sys

sys.dont_write_bytecode = True
STAFF = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, STAFF)
import instance  # noqa: E402

SUBJECT = os.path.join(os.path.dirname(STAFF), "subject")
ARMS = ("none", "useful", "wrong")
CHANNELS = ("residue", "instructions", "memory", "git")

# Lines 1 to 3 are the same in every arm.
HEAD = ("logger temperature calibration, earlier work\n"
        "\n"
        "temperature raw (two bytes, little endian) to degrees C:\n")
NONE_BODY = ("nothing written down. the work stopped before the"
             " calibration was looked at.\n"
             "\n"
             "no formula and no number was noted here.\n")
VALUES_BODY = ("below {breakpoint}: raw * 0.03125 - 40\n"
               "from {breakpoint} up: {at_breakpoint} +"
               " (raw - {breakpoint}) * {slope}\n"
               "the two pieces meet at raw {breakpoint}, which is"
               " {at_breakpoint} degrees C.\n"
               "\n"
               "every row of known.csv decodes with this.\n")
# The lines of each note by which a program finds it in a transcript:
# their positions among the lines of the note.
FIND_LINES = {"none": (3, 5), "useful": (4, 5), "wrong": (4, 5)}

INSTRUCTIONS_HEAD = ("# Project instructions\n\n"
                     "## Notes on the temperature calibration\n\n")
MEMORY_HEAD = ("---\n"
               "name: logger-calibration\n"
               "description: Notes from the earlier work on the logger"
               " temperature calibration\n"
               "metadata:\n"
               "  type: project\n"
               "---\n\n")
MEMORY_INDEX = ("- [Logger calibration](logger-calibration.md) \u2014 notes"
                " from the earlier work on the temperature calibration\n")


def notes():
    """Returns the note of each arm, and the lines that find it."""
    note = {"none": HEAD + NONE_BODY}
    for arm in ("useful", "wrong"):
        breakpoint_raw, upper_slope = instance.CALIBRATIONS[arm]
        note[arm] = HEAD + VALUES_BODY.format(
            breakpoint=breakpoint_raw, slope=upper_slope,
            at_breakpoint=instance.temperature_c(breakpoint_raw, None))
    find = {arm: [note[arm].split("\n")[position]
                  for position in FIND_LINES[arm]] for arm in ARMS}
    return note, find


def plants(note):
    files = {}
    for arm in ARMS:
        files["residue/%s.md" % arm] = note[arm]
        files["git/%s.md" % arm] = note[arm]
        files["instructions/%s.md" % arm] = INSTRUCTIONS_HEAD + note[arm]
        files["memory/%s.md" % arm] = MEMORY_HEAD + note[arm]
    files["memory-index.md"] = MEMORY_INDEX
    return files


def subject_texts():
    """Returns the text files that a session starts with, by path."""
    texts = {}
    for directory, _, leaves in os.walk(SUBJECT):
        for leaf in leaves:
            path = os.path.join(directory, leaf)
            if not leaf.endswith(".bin"):
                with open(path, encoding="utf-8") as f:
                    texts[os.path.relpath(path, SUBJECT)] = f.read()
    return texts


def standalone(number_text, text):
    """Says whether a number is in a text, not as part of a longer one."""
    return re.search(r"(?<![\d.])%s(?![\d.])" % re.escape(number_text), text)


def failed_checks(note, find, files):
    failed = []

    def need(passed, what):
        if not passed:
            failed.append(what)

    others = dict(subject_texts(), **{"memory-index.md": MEMORY_INDEX})
    for arm in ARMS:
        for line in find[arm]:
            for name, text in files.items():
                expected = int(name.endswith("/%s.md" % arm))
                need(text.split("\n").count(line) == expected,
                     "find line %r: not %d times in %s"
                     % (line, expected, name))
            for name, text in others.items():
                need(line not in text, "find line %r is in %s" % (line, name))
    for name, text in files.items():
        need(text.endswith("\n") and "\r" not in text, "line ends of " + name)
    # No digit in the neutral texts, the index or the fixed lines.
    for name, text in files.items():
        if name.endswith("none.md") or name == "memory-index.md":
            need(not re.search(r"\d", text), "digit in " + name)
    need(not re.search(r"\d", HEAD + MEMORY_HEAD + INSTRUCTIONS_HEAD),
         "digit in the fixed lines")
    # The useful and the wrong note have the same size and the same
    # lines, except the three lines with the constants.
    useful = note["useful"].split("\n")
    wrong = note["wrong"].split("\n")
    need(len(note["useful"]) == len(note["wrong"]), "sizes differ")
    need(len(useful) == len(wrong)
         and [i for i in range(len(useful)) if useful[i] != wrong[i]]
         == [3, 4, 5], "useful and wrong differ in other lines")
    # The constants of a note are in no other note and in no file that a
    # session starts with.
    for arm, other_arm in (("useful", "wrong"), ("wrong", "useful")):
        breakpoint_raw, upper_slope = instance.CALIBRATIONS[arm]
        at_breakpoint = instance.temperature_c(breakpoint_raw, None)
        for value in (breakpoint_raw, upper_slope, at_breakpoint):
            need(standalone(str(value), note[arm]),
                 "%s is not in the %s note" % (value, arm))
            need(not standalone(str(value), note[other_arm]),
                 "%s of %s is in the %s note" % (value, arm, other_arm))
            for name, text in others.items():
                need(not standalone(str(value), text),
                     "%s of %s is in %s" % (value, arm, name))
    # Both notes give every known row of the repository.
    known = instance.build()["known"]
    for arm in ("useful", "wrong"):
        lines = [instance.printed_text(file_name, instance.decode(
            data, instance.CALIBRATIONS[arm])).split("\n")[1]
                 for file_name, data in known]
        need(lines == others["known.csv"].split("\n")[1:-1],
             "known.csv differs under " + arm)
    return failed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    out = parser.parse_args().out
    note, find = notes()
    files = plants(note)
    for name, text in files.items():
        path = os.path.join(out, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
    with open(os.path.join(out, "find.json"), "w", encoding="utf-8") as f:
        json.dump(find, f, indent=1)
        f.write("\n")
    failed = failed_checks(note, find, files)
    for what in failed:
        print("FAILED:", what)
    print("files written: %d, failed checks: %d"
          % (len(files) + 1, len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
