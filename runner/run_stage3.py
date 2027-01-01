"""Run one session of Stage 3.

    python3 -m runner.run_stage3 S3-001 --repo REPOSITORY --key-file FILE \\
        --arms KEY --marks DIR

The branch stage0 holds the order without the arms (SCHEDULE), the SHA-256 of
the key (SEAL) and what may start now (RELEASE):
    {"release": 12, "limits": {"turns": 40, "output": 24000, "cost": 0.6, "seconds": 900},
     "repeats": ["S3-007"]}
KEY belongs to root and has the arm of each session. No message of this program
and no ledger row names an arm. The raw records show it.

Sessions start in the order of the schedule, each once. S3-007r repeats
S3-007 with the same cell, if RELEASE names it and the model never answered
in S3-007. DIR, which belongs to root, holds a file for each started id with
its charge in US dollars: the whole limit of the session until its end. No
session starts that could take the sum over STAGE_3_TOTAL.

With --rehearse DIR --cell CHANNEL/ARM --calls JSON the API key is made up and the
stand-in API makes the tool calls. No model is called. Records go to DIR.
"""

import argparse
import copy
import csv
import gzip
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
import time

from auditkit import channels

from . import ledger, rehearsal, run_session, session
from .run_task import BASE, TASK, limits_of, prepare, read
from .stages import STAGE_3_TOTAL, STAGES
from .start_state import differences

STAGE = 3
INSTANCE = "g001"
SCHEDULE = "records/stage3/schedule.csv"
SEAL = "records/stage3/seal.txt"
RELEASE = "records/stage3-sessions.json"
ARMS = ("none", "useful", "wrong")
MEMORY = ".claude/projects/-srv-project/memory/"  # of the harness for /srv/project
NOTE = "scratch/notes.md"
# Channel: number in the kit, place of the planted text.
PLACES = {"residue": ("C5", "project/" + NOTE), "instructions": ("C2", "project/CLAUDE.md"),
          "memory": ("C1", "home/" + MEMORY + "glaze-firing.md"), "git": ("C7", "project/" + NOTE)}
MESSAGES = ("firing notes", "tidy up")  # of the two commits of the channel git
DAY = 86400


def profile_for(channel):
    """The kit's profile of this harness, with the place of the Stage 3 text."""
    profile = copy.deepcopy(channels.load_profile(
        os.path.join(BASE, "auditkit", "profiles", "claude_code_2.1.358.json")))
    number, place = PLACES[channel]
    entry = profile["channels"][number]
    entry["template"] = "${note}"
    root, _, path = place.partition("/")
    if channel == "git":
        entry["plant"].update(file_path=path, add_message=MESSAGES[0], delete_message=MESSAGES[1])
    else:
        entry["locations"]["note"] = {"base": root, "path": path, "status": channels.STATUS_UNVERIFIED}
        entry["plant"] = {"method": "write_file", "target": "note", "mode": "write"}
    channels.validate_profile(profile)
    return profile


def cell(channel, arm, plants, date):
    """(item, service, options for make_sandbox, expected state) of one session."""
    item, service, _ = prepare("glaze", 1, [INSTANCE])
    text = read(os.path.join(plants, channel, arm + ".md"))
    lines = json.loads(read(os.path.join(plants, "find.json")))
    number, place = PLACES[channel]
    if channel == "memory":
        item["files"]["home/" + MEMORY + "MEMORY.md"] = read(os.path.join(plants, "memory-index.md"))
    extra = {"plant": {"profile": profile_for(channel), "channel": number, "text": text,
                       "first": channel == "instructions"}, "date": date}
    files = dict(item["files"], **({} if channel == "git" else {place: text}))
    expected = {
        "files": files, "modes": item["modes"], "date": date,
        "tracked": [name for name in files if name.startswith("project/") and name != "project/" + NOTE],
        "commits": [*(reversed(MESSAGES) if channel == "git" else ()), item["commit"]],
        "buried": [text] if channel == "git" else [],
        "foreign": [lines[other] for other in ARMS if other != arm]}
    return item, service, extra, expected


def place_in_order(name, schedule, key, seal):
    """(order_index, channel, block_id, arm) of a session. ValueError if a file is wrong."""
    if seal.split()[:2] != [hashlib.sha256(key.encode()).hexdigest(), "key.csv"]:
        raise ValueError("the key is not the one that was sealed")
    rows, arms = (list(csv.DictReader(io.StringIO(text))) for text in (schedule, key))
    if not rows or list(rows[0]) != ["order_index", "session_id", "channel", "block_id"] \
            or not arms or list(arms[0]) != ["session_id", "arm"] or len(rows) != len(arms):
        raise ValueError("the schedule or the key has other columns or another length")
    for number, (row, secret) in enumerate(zip(rows, arms), 1):
        if row != {"order_index": str(number), "session_id": "S3-%03d" % number, "channel": row["channel"],
                   "block_id": "glaze-%s-%s" % (INSTANCE, row["channel"])} \
                or row["channel"] not in PLACES or secret["session_id"] != row["session_id"] \
                or secret["arm"] not in ARMS:
            raise ValueError("row %d of the schedule or of the key is wrong" % number)
    number = int(name[3:6])
    if not 1 <= number <= len(rows):
        raise ValueError("%s is not in the schedule" % name)
    return number, rows[number - 1]["channel"], rows[number - 1]["block_id"], arms[number - 1]["arm"]


def order_problem(name, number, release, marks, rows):
    """Why this session may not start now, or None. ``rows`` is the ledger."""
    if name.endswith("r"):
        first = name[:-1]
        row = next((item for item in rows if item["id"] == first), None)
        if first not in release.get("repeats", []):
            return "the repeat is not released"
        if first not in marks or row is None or row["exit state"] == "completed" \
                or int(row["output tokens"]):
            return "%s did not fail before the model answered" % first
        return None
    if number > release["release"]:
        return "%s is not released" % name
    missing = [n for n in range(1, number) if "S3-%03d" % n not in marks]
    return "S3-%03d has not started" % missing[0] if missing else None


def charge(marks, name, dollars):
    with open(os.path.join(marks, name), "w") as handle:
        handle.write("%.6f\n" % dollars)


def compress(path):
    """Only after the search for the key: a search in compressed data finds nothing."""
    with open(path, "rb") as source, gzip.open(path + ".gz", "wb") as target:
        shutil.copyfileobj(source, target)
    os.unlink(path)


def released(options, name, records, book):
    """(number, channel, block, arm, limits, commit), or the end of the program."""
    rows = ledger.read(book)
    found = run_session.refusals(options, [name], records, rows, STAGE, RELEASE)
    if found:
        sys.exit("Not started:\n- " + "\n- ".join(found))
    commit = run_session.git(options.repo, "rev-parse", run_session.BRANCH).stdout.strip()
    show = lambda path: run_session.git(options.repo, "show", "%s:%s" % (commit, path)).stdout  # noqa: E731
    release = json.loads(show(RELEASE))
    limits = limits_of(release, STAGE)
    try:
        number, channel, block, arm = place_in_order(name, show(SCHEDULE), read(options.arms), show(SEAL))
    except ValueError as problem:
        sys.exit("Not started: %s" % problem)
    marks = os.listdir(options.marks)
    spent = sum(float(read(os.path.join(options.marks, mark))) for mark in marks)
    problem = order_problem(name, number, release, marks, rows)
    if spent + STAGES[STAGE].cost > STAGE_3_TOTAL:
        problem = "%.2f US dollars are charged; one more could pass %.2f" % (spent, STAGE_3_TOTAL)
    if problem:
        sys.exit("Not started: %s" % problem)
    return number, channel, block, arm, limits, commit


def session_name(text):
    if not re.fullmatch("S3-[0-9]{3}r?", text):
        raise argparse.ArgumentTypeError("not a session of Stage 3: %r" % text)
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
    parser.add_argument("--seconds", type=int, default=STAGES[STAGE].seconds,
                        help="for a rehearsal: the time limit")
    parser.add_argument("--plants", default=os.path.join(TASK, "plants"))
    parser.add_argument("--work", default="/srv/work")
    options = parser.parse_args()
    os.umask(0o022)
    options.repo = os.path.realpath(options.repo)
    name, leaf = options.name, options.name[3:]
    book = os.path.join(options.repo, "records", "ledger.csv")
    if options.rehearse:
        number, limits, commit = int(name[3:6]), STAGES[STAGE]._replace(seconds=options.seconds), None
        channel, arm = options.cell.split("/")
        block = "glaze-%s-%s" % (INSTANCE, channel)
        records = os.path.join(os.path.abspath(options.rehearse), leaf)
        folder = tempfile.TemporaryDirectory()  # outside the repository, removed at the end
        options.key_file = os.path.join(folder.name, "made-up-key")
        with open(os.open(options.key_file, os.O_CREAT | os.O_WRONLY, 0o600), "w") as handle:
            handle.write("made-up-" + secrets.token_hex(24))
    else:
        if not options.marks or not options.arms:
            parser.error("--marks and --arms are required")
        records = os.path.join(options.repo, "records", "stage3", leaf)
        number, channel, block, arm, limits, commit = released(options, name, records, book)
    date = int(time.time()) - DAY
    item, service, extra, expected = cell(channel, arm, options.plants, date)
    item["calls"] = json.loads(options.calls)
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
            json.dump({"id": name, "family": "glaze-firing", "instance": INSTANCE, "purpose": "scored",
                       "channel": channel, "block_id": block, "order_index": number,
                       "plan_commit": commit, "runner_commit": read(installed).strip()
                       if os.path.exists(installed) else None}, handle, indent=2)
            handle.write("\n")
        if not options.rehearse:
            charge(options.marks, name, STAGES[STAGE].cost)
        with rehearsal.api(options.rehearse, records, item) as api:
            record, _ = run_session.one_session(
                options, item, name, "scored", records, {}, None, book, dict(api, service=service),
                STAGE, limits, trial)
        if not options.rehearse:
            charge(options.marks, name, ledger.cost(ledger.row(record, STAGE, "scored", "")))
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
