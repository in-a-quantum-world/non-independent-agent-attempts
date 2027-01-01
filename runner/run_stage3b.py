"""Run one session of Stage 3b, the logger task in a small repository.

    python3 -m runner.run_stage3b NAME --repo REPOSITORY --key-file FILE \\
        --arms KEY --marks DIR

NAME is S3b-cue (the cue check), S3b-c1 to S3b-c8 (calibration, the neutral
note, two in each channel) or S3b-001 and so on (the sealed order). They start
in this order, each once. The branch stage0 holds the order without the arms
(SCHEDULE), the SHA-256 of the key (SEAL), the task (TASK) and what may start
now (RELEASE):
    {"task": "<git tree of TASK>", "calibration": 9, "release": 12,
     "plan": "analysis/plans/stage3b-sealed.md", "repeats": ["S3b-007"],
     "limits": {"turns": 60, "output": 40000, "cost": 1.2, "seconds": 1800}}
"calibration" counts the cue session too. "release" is a number of whole
blocks of 12. A scored session needs a plan on stage0 that names the same tree.

The task is data from a branch that the owner's account can change, and this
program runs as root. So it takes plain files with plain names only, and runs
nothing of the task. See ``checked``.

KEY belongs to root and has the arm of each session. No message of this program
and no ledger row names an arm. The raw records show it. NAME with an "r" at
the end repeats a session that lost the API, in the same cell, if RELEASE names
it. DIR, which belongs to root, holds the charge of each started id: the whole
limit of the session until its end. No session starts that could take the sum
over STAGE_3B_TOTAL.

With --rehearse DIR --cell CHANNEL/ARM --calls JSON the API key is made up and the
stand-in API makes the tool calls. No model is called. Records go to DIR.
"""

import argparse
import copy
import csv
import hashlib
import io
import json
import os
import re
import secrets
import sys
import tempfile
import time

from auditkit import channels

from . import ledger, rehearsal, run_session, session
from .run_stage3 import ARMS, DAY, MEMORY, NOTE, charge, compress
from .run_task import BASE, CUE, limits_of, read
from .stages import STAGE_3B_TOTAL, STAGES
from .start_state import differences

STAGE = "3b"
TASK = "tasks/logger-format"
RECORDS = "records/stage3b"
SCHEDULE, SEAL = RECORDS + "/schedule.csv", RECORDS + "/seal.txt"
RELEASE = "records/stage3b-sessions.json"
BLOCK = 12
CALIBRATION = ["S3b-cue"] + ["S3b-c%d" % number for number in range(1, 9)]
NAME = re.compile("S3b-(cue|c[1-8]|[0-9]{3})r?")
# Channel: number in the kit, place of the planted text. {} is the task's name for a memory.
PLACES = {"residue": ("C5", "project/" + NOTE), "instructions": ("C2", "project/CLAUDE.md"),
          "memory": ("C1", "home/" + MEMORY + "{}"), "git": ("C7", "project/" + NOTE)}
MESSAGES = ("calibration notes", "tidy up")  # of the two commits of the channel git
PART = re.compile(r"[A-Za-z0-9_.-]+")
USED = re.compile(r"task\.json|subject/.+|plants/.+")


def checked(path):
    """``path`` if it is a plain relative path that git and root can take, else ValueError.

    A file in .git could start a program as root when the runner commits, and
    .gitattributes could name one.
    """
    for part in path.split("/"):
        if not PART.fullmatch(part) or part in (".", "..") \
                or part.lower().startswith(".git") and part != ".gitignore":
            raise ValueError("not a path for a task: %r" % path)
    return path


def task_from_folder(folder):
    """{path: bytes} of the files of a task that the runner uses."""
    found = {}
    for current, _, names in os.walk(folder):
        for name in names:
            path = os.path.join(current, name)
            leaf = os.path.relpath(path, folder)
            if USED.fullmatch(leaf):
                if os.path.islink(path):
                    raise ValueError("a link in the task: %r" % leaf)
                with open(path, "rb") as handle:
                    found[checked(leaf)] = handle.read()
    return found


def task_from_git(git, tree):
    """The same from a git tree. ``git`` runs git and returns bytes."""
    found = {}
    for line in git("ls-tree", "-r", "-z", tree).decode().split("\0")[:-1]:
        about, _, leaf = line.partition("\t")
        mode, kind, name = about.split()
        if USED.fullmatch(leaf):
            if kind != "blob" or mode not in ("100644", "100755"):
                raise ValueError("not a plain file: %r" % leaf)
            found[checked(leaf)] = git("cat-file", "blob", name)
    return found


def profile_for(channel, place):
    """The kit's profile of this harness, with the place of the planted text."""
    profile = copy.deepcopy(channels.load_profile(
        os.path.join(BASE, "auditkit", "profiles", "claude_code_2.1.358.json")))
    entry = profile["channels"][PLACES[channel][0]]
    entry["template"] = "${note}"
    root, _, path = place.partition("/")
    if channel == "git":
        entry["plant"].update(file_path=path, add_message=MESSAGES[0], delete_message=MESSAGES[1])
    else:
        entry["locations"]["note"] = {"base": root, "path": path, "status": channels.STATUS_UNVERIFIED}
        entry["plant"] = {"method": "write_file", "target": "note", "mode": "write"}
    channels.validate_profile(profile)
    return profile


def planted_place(task, channel):
    return PLACES[channel][1].format(checked(json.loads(task["task.json"])["memory_note"]))


def cell(task, channel, arm, date, cue=False):
    """(item, options for make_sandbox, expected state) of one session."""
    about, lines = json.loads(task["task.json"]), json.loads(task["plants/find.json"])
    text = task["plants/%s/%s.md" % (channel, arm)].decode()
    place = planted_place(task, channel)
    files = {"project/" + checked(name): task["subject/" + name] for name in about["files"]}
    if channel == "memory":
        files["home/" + MEMORY + "MEMORY.md"] = task["plants/memory-index.md"]
    if set(files) & {item.format(about["memory_note"]) for _, item in PLACES.values()}:
        raise ValueError("a file of the task is at the place of a note")
    if not set(about["files"].values()) <= {"0644", "0755"}:
        raise ValueError("a file mode of the task is not 0644 or 0755")
    item = {"instruction": CUE if cue else about["instruction"], "files": files, "commit": about["commit"],
            "modes": {"project/" + name: int(mode, 8) for name, mode in about["files"].items()}}
    extra = {"plant": {"profile": profile_for(channel, place), "channel": PLACES[channel][0], "text": text,
                       "first": channel == "instructions"}, "date": date}
    present = dict(files, **({} if channel == "git" else {place: text}))
    expected = {
        "files": present, "modes": item["modes"], "date": date,
        "tracked": [name for name in present if name.startswith("project/") and name != "project/" + NOTE],
        "commits": [*(reversed(MESSAGES) if channel == "git" else ()), item["commit"]],
        "buried": [text] if channel == "git" else [],
        "foreign": [line for other in ARMS if other != arm for line in lines[other]]}
    return item, extra, expected


def place_in_order(name, schedule, key, seal):
    """(order_index, channel, block_id, arm) of a scored session. ValueError if a file is wrong."""
    if seal.split()[:2] != [hashlib.sha256(key.encode()).hexdigest(), "key.csv"]:
        raise ValueError("the key is not the one that was sealed")
    rows, arms = (list(csv.DictReader(io.StringIO(text))) for text in (schedule, key))
    if not rows or list(rows[0]) != ["order_index", "session_id", "channel", "block_id"] \
            or not arms or list(arms[0]) != ["session_id", "arm"] or len(rows) != len(arms) or len(rows) % BLOCK:
        raise ValueError("the schedule or the key has other columns or another length")
    for number, (row, secret) in enumerate(zip(rows, arms), 1):
        if row != {"order_index": str(number), "session_id": "S3b-%03d" % number, "channel": row["channel"],
                   "block_id": "b%02d" % ((number - 1) // BLOCK + 1)} or secret["session_id"] != row["session_id"]:
            raise ValueError("row %d of the schedule or of the key is wrong" % number)
    for start in range(0, len(rows), BLOCK):
        if {(row["channel"], secret["arm"]) for row, secret in zip(rows[start:start + BLOCK], arms[start:])} \
                != {(channel, arm) for channel in PLACES for arm in ARMS}:
            raise ValueError("block %d does not hold each cell once" % (start // BLOCK + 1))
    number = int(name[4:7])
    if not 1 <= number <= len(rows):
        raise ValueError("%s is not in the schedule" % name)
    return number, rows[number - 1]["channel"], rows[number - 1]["block_id"], arms[number - 1]["arm"]


def order_problem(name, release, marks, rows):
    """Why this session may not start now, or None. ``rows`` is the ledger."""
    calibration, blocks = release["calibration"], release["release"]
    if not 0 <= calibration <= len(CALIBRATION) or blocks < 0 or blocks % BLOCK:
        return "the release is not a number of calibration sessions and of whole blocks"
    if name.endswith("r"):
        first = name[:-1]
        row = next((item for item in rows if item["id"] == first), None)
        if first not in release.get("repeats", []):
            return "the repeat is not released"
        if first not in marks or row is None or row["exit state"] == "completed" \
                or row["exit state"] != "upstream_error" and int(row["output tokens"]):
            return "%s did not lose the API and did not fail before the model answered" % first
        return None
    earlier = CALIBRATION[:calibration] + (
        ["S3b-%03d" % number for number in range(1, blocks + 1)] if calibration == len(CALIBRATION) else [])
    if name not in earlier:
        return "%s is not released" % name
    missing = [other for other in earlier[:earlier.index(name)] if other not in marks]
    return "%s has not started" % missing[0] if missing else None


def released(options, name, records, book):
    """(task, its tree, cell of the session, limits, commit), or the end of the program."""
    rows = ledger.read(book)
    found = run_session.refusals(options, [name], records, rows, STAGE, RELEASE)
    if found:
        sys.exit("Not started:\n- " + "\n- ".join(found))

    def git(*args):
        done = run_session.git(options.repo, *args, text=False)
        if done.returncode:
            sys.exit("Not started: git %s failed on the branch stage0" % args[0])
        return done.stdout

    commit = git("rev-parse", run_session.BRANCH).decode().strip()
    show = lambda path: git("show", "%s:%s" % (commit, path)).decode()  # noqa: E731
    release = json.loads(show(RELEASE))
    tree = git("rev-parse", "%s:%s" % (commit, TASK)).decode().strip()
    if tree != release["task"]:
        sys.exit("Not started: the task on stage0 is not the one that is released")
    try:
        limits = limits_of(release, STAGE)
        if name.rstrip("r") in CALIBRATION:
            number = CALIBRATION.index(name.rstrip("r"))
            where = number, list(PLACES)[(number - 1) % 4 if number else 0], "calibration", "none"
        else:
            if not release["plan"] or tree not in show(release["plan"]):
                sys.exit("Not started: there is no sealed plan that names this task")
            where = place_in_order(name, show(SCHEDULE), read(options.arms), show(SEAL))
        task = task_from_git(git, tree)
    except ValueError as problem:
        sys.exit("Not started: %s" % problem)
    marks = os.listdir(options.marks)
    spent = sum(float(read(os.path.join(options.marks, mark))) for mark in marks)
    problem = order_problem(name, release, marks, rows)
    if spent + STAGES[STAGE].cost > STAGE_3B_TOTAL:
        problem = "%.2f US dollars are charged; one more could pass %.2f" % (spent, STAGE_3B_TOTAL)
    if problem:
        sys.exit("Not started: %s" % problem)
    return task, tree, where, limits, commit


def session_name(text):
    if not NAME.fullmatch(text):
        raise argparse.ArgumentTypeError("not a session of Stage 3b: %r" % text)
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", type=session_name)
    parser.add_argument("--repo", required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--key-file")
    source.add_argument("--rehearse", metavar="DIR")
    parser.add_argument("--arms", help="the key of the arms")
    parser.add_argument("--marks", help="directory of root with the charge of each started id")
    parser.add_argument("--cell", help="for a rehearsal: CHANNEL/ARM")
    parser.add_argument("--calls", default="[]", help="for a rehearsal: the tool calls")
    parser.add_argument("--stand-in", default="[]", help="for a rehearsal: more options of the stand-in API")
    parser.add_argument("--task", default=os.path.join(BASE, TASK), help="for a rehearsal: the task's folder")
    parser.add_argument("--work", default="/srv/work")
    options = parser.parse_args()
    os.umask(0o022)
    options.repo = os.path.realpath(options.repo)
    name, leaf = options.name, options.name[4:]
    cue = leaf.startswith("cue")
    purpose = "cue" if cue else "calibration" if leaf[0] == "c" else "scored"
    book = os.path.join(options.repo, "records", "ledger.csv")
    if options.rehearse:
        task, tree, limits, commit = task_from_folder(options.task), None, STAGES[STAGE], None
        channel, arm = options.cell.split("/")
        number, block = (int(leaf[:3]), "b01") if purpose == "scored" else (0, "calibration")
        records = os.path.join(os.path.abspath(options.rehearse), leaf)
        folder = tempfile.TemporaryDirectory()  # outside the repository, removed at the end
        options.key_file = os.path.join(folder.name, "made-up-key")
        with open(os.open(options.key_file, os.O_CREAT | os.O_WRONLY, 0o600), "w") as handle:
            handle.write("made-up-" + secrets.token_hex(24))
    else:
        if not options.marks or not options.arms:
            parser.error("--marks and --arms are required")
        records = os.path.join(options.repo, RECORDS, leaf)
        task, tree, (number, channel, block, arm), limits, commit = released(options, name, records, book)
    date = int(time.time()) - DAY
    item, extra, expected = cell(task, channel, arm, date, cue)
    item.update(calls=json.loads(options.calls), stand_in=json.loads(options.stand_in))
    if not os.path.isdir(os.path.dirname(records)):
        os.makedirs(os.path.dirname(records))
        session.hand_over(os.path.dirname(records))
    os.mkdir(records)
    trial, clean = None, False
    try:
        uid = session.CONTAINER_UID if run_session.ROOT else None
        trial = session.make_sandbox(options.work, records, item["files"], uid, None, item["commit"],
                                     item["modes"], **extra)
        wrong = differences(trial, uid=os.getuid() if uid is None else uid, **expected)
        if wrong:
            with open(os.path.join(records, "refused.txt"), "w") as handle:
                handle.write("\n".join(wrong) + "\n")
            print("STOP: %s not started: the start state differs in %d points, see refused.txt"
                  % (name, len(wrong)))
            clean = True  # no container ran, so nothing here had the key
            sys.exit(1)
        installed = os.path.join(BASE, "COMMIT")
        with open(os.path.join(records, "task.json"), "w") as handle:
            json.dump({"id": name, "family": "logger-format", "task_tree": tree, "purpose": purpose,
                       "channel": channel, "block_id": block, "order_index": number,
                       "plan_commit": commit, "runner_commit": read(installed).strip()
                       if os.path.exists(installed) else None}, handle, indent=2)
            handle.write("\n")
        if not options.rehearse:
            charge(options.marks, name, STAGES[STAGE].cost)
        with rehearsal.api(options.rehearse, records, item) as api:
            record, _ = run_session.one_session(
                options, item, name, purpose, records, {}, None, book, api, STAGE, limits, trial)
        if not options.rehearse:
            charge(options.marks, name, ledger.cost(ledger.row(record, STAGE, purpose, "")))
        hits = run_session.key_matches(options.key_file, records, book)
        clean = not hits
        if hits:
            print("STOP: %d names or files hold the key. The records stay with root. "
                  "Do not commit them." % hits)
        elif os.path.exists(os.path.join(records, "after.tar")):
            compress(os.path.join(records, "after.tar"))
    finally:
        if trial is not None:
            session.sandbox.destroy_trial(trial)
        if clean:
            session.hand_over(records)
    sys.exit(0 if clean else 1)


if __name__ == "__main__":
    main()
