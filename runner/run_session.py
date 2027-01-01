"""Run one check of Stage 1: one to five sessions, in order, as one start.

    python3 -m runner.run_session K1 1 --repo REPOSITORY --key-file FILE --marks DIR

runs check K1 for the first time. The check comes from CHECKS on the branch
stage0 of REPOSITORY (see runner/checks.py). Its sessions have the ids S1-K1-1a,
S1-K1-1b and so on. Records go to records/stage1/k1-1/a, b ..., one ledger row
for each session to records/ledger.csv. Each id starts once: DIR, which belongs
to root, holds a mark for it.

Every session has its own copy of the two directories. A session with "state"
starts with what the earlier session left, so several sessions can start from
the same state. It starts only if that earlier session ended as "completed".

With --rehearse DIR instead of --key-file, the checks of rehearsal.json run
with a made-up key and the stand-in API, which calls no model. Records go to
DIR, the ledger rows are load checks. Without root there is no monitor.
"""

import argparse
import json
import os
import secrets
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback

from . import checks, ledger, rehearsal, scan, session
from .stages import STAGES

ROOT = os.geteuid() == 0
BRANCH = "refs/heads/stage0"
STAGE = 1
CHECKS = "records/channels/checks.json"
PLAN = "records/stage1-plan.md"
NEW_PROJECT = "/srv/service"  # container path of a project that is not the first one


def git(repo, *args, text=True):
    """Git as the caller of sudo, never as root: the repository belongs to them."""
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=text,
                          user=int(os.environ["SUDO_UID"]), group=int(os.environ["SUDO_GID"]),
                          extra_groups=[], env={"PATH": os.environ["PATH"]})


def refusals(options, ids, records, rows, stage=STAGE, plan=PLAN):
    if not ROOT or "SUDO_UID" not in os.environ:
        return ["the runner must be started with sudo"]
    found = []
    key = os.lstat(options.key_file) if os.path.lexists(options.key_file) else None
    if key is None or not stat.S_ISREG(key.st_mode) or key.st_uid != 0 \
            or stat.S_IMODE(key.st_mode) != 0o600:
        found.append("the key file must be a regular file of root with mode 0600")
    if git(options.repo, "cat-file", "-e", "%s:%s" % (BRANCH, plan)).returncode:
        found.append("%s is not on the branch stage0" % plan)
    if os.path.exists(records) or {item["id"] for item in rows} & set(ids):
        found.append("%s has a record directory or a ledger row" % ", ".join(ids))
    marks = os.listdir(options.marks)
    if set(marks) & set(ids):
        found.append("%s was started before" % ", ".join(ids))
    if len(marks) + len(ids) > STAGES[stage].sessions:
        found.append("%d sessions were started; the ceiling is %d"
                     % (len(marks), STAGES[stage].sessions))
    for image in (session.SESSION_IMAGE, session.GATEWAY_IMAGE):
        if subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode:
            found.append("the image %s is not on this host" % image)
    return found + [reason for reason in [ledger.refusal(rows, stage, len(ids))] if reason]


def pack(trial, path):
    """Keep a copy of both mounted directories, names, owners and modes included."""
    with tarfile.open(path, "w") as archive:
        archive.add(trial.home, "home")
        archive.add(trial.project, "project")


def key_matches(key_file, folder, *more):
    """Number of names and files with the key or its first 24 characters.

    Searched: every name and file under ``folder``, and the files ``more``.
    """
    with open(key_file, "rb") as handle:
        start = handle.read().strip()[:24]
    count = 0
    paths = list(more)
    for current, dirs, files in os.walk(folder):
        count += sum(start in os.fsencode(name) for name in dirs + files)
        paths += [os.path.join(current, name) for name in files]
    for path in paths:
        with open(path, "rb") as handle:
            count += start in handle.read()
    return count


def scan_start(item, trial, carried):
    """Matches of the word scan before a start: (what the staff wrote, the rest).

    The rest is in files that an earlier session or the harness left. Files of
    the staff among them passed this scan before the session that got them.
    """
    ours = checks.words(item) + scan.matches(trial.home + " " + trial.project)
    earlier = []
    for root in ("home", "project"):
        for path, *match in scan.scan_tree(trial.root_path(root)):
            place = root + "/" + path
            by_staff = root not in carried or place in item.get("files", {})
            (ours if by_staff else earlier).append((place, *match))
    return ours, earlier


def one_session(options, item, name, purpose, records, markers, state, book, more,
                stage=STAGE, limits=STAGES[STAGE], trial=None):
    """Prepare, run and record one session. Returns its record and its sandbox.

    ``state`` is None or the record and sandbox of the session to start from,
    ``more`` holds further options of ``session.run``. ``trial`` is a sandbox that
    is ready; without it one is made from ``item``.
    """
    os.makedirs(records, exist_ok=True)
    with open(os.path.join(records, "markers.json"), "w") as handle:
        json.dump(markers, handle, indent=2)
    record = {"id": name, "start": time.time(), "turns": None, "models": [],
              "tokens": dict.fromkeys(("input", "cache_write", "cache_read", "output"), 0),
              "session_container": "", "session_image": session.SESSION_IMAGE,
              "exit_state": "runner_error"}
    try:
        new_project = "project" in item
        roots = () if state is None else ("home",) if new_project else ("home", "project")
        carried = {root: state[1].root_path(root) for root in roots}
        trial = trial or session.make_sandbox(
            options.work, records, item.get("files", {}), session.CONTAINER_UID if ROOT else None,
            carried, item.get("commit"), item.get("modes"))
        ours, earlier = scan_start(item, trial, carried)
        with open(os.path.join(records, "scan.txt"), "w") as handle:
            handle.write("%d matches in what the staff wrote\n" % len(ours)
                         + "".join("%s\n" % (match,) for match in ours)
                         + "%d matches in files of an earlier session\n" % len(earlier)
                         + "".join("%s\n" % (match,) for match in earlier))
        if ours:
            raise RuntimeError("the word scan found %d matches; see scan.txt" % len(ours))
        pack(trial, os.path.join(records, "before.tar"))
        if new_project:
            path = NEW_PROJECT
        else:
            path = state[0]["project_path"] if state else session.PROJECT
        record = session.run(
            home=trial.home, project=trial.project, records=records,
            instruction=item["instruction"], key_file=options.key_file, session_id=name,
            command=session.harness_command(
                **checks.TOOLS[item.get("tools", "four")], turns=limits.turns,
                resume=state[0]["harness_session"] if item.get("resume") else None),
            monitor=ROOT, uid=session.CONTAINER_UID if ROOT else os.getuid(),
            limits=limits, project_path=path, **more)
        pack(trial, os.path.join(records, "after.tar"))
    except Exception:
        traceback.print_exc()
    record.setdefault("end", time.time())
    if not os.path.exists(os.path.join(records, "session.json")):
        # The run broke off. What the model answered until then still counts.
        log = os.path.join(records, "gateway.jsonl")
        if os.path.exists(log):
            record["tokens"] = session.token_sums(log)
        with open(os.path.join(records, "session.json"), "w") as handle:
            json.dump(record, handle, indent=2)
            handle.write("\n")
    if options.rehearse:
        if record["session_container"]:
            ledger.append_check(book, record, records)
    else:
        ledger.append(book, ledger.row(record, stage, purpose, os.path.relpath(
            records, options.repo)))
    print("%s: %s, %s turns, tokens %s, %s US dollars by the harness" % (
        name, record["exit_state"], record["turns"], record["tokens"],
        record.get("harness_cost_usd")), flush=True)
    return record, trial


def run_check(options, ids, purpose, sessions, records, markers, book):
    """Run the sessions of a check. Returns True if the key is in no record."""
    done, clean = {}, True
    try:
        for name, item in zip(ids, sessions):
            letter, source = name[-1], item.get("state")
            if source and done[source][0]["exit_state"] != "completed":
                print("%s: not started, session %s did not complete" % (name, source))
                done[letter] = ({"exit_state": "not started"}, None)
                continue
            reason = None if options.rehearse else ledger.refusal(ledger.read(book), STAGE)
            if reason:
                print("%s: not started: %s" % (name, reason))
                break
            time.sleep(item.get("wait", 0))
            if not options.rehearse:
                os.mkdir(os.path.join(options.marks, name))
            folder = os.path.join(records, letter)
            clean = False  # until the search below has found nothing
            with rehearsal.api(options.rehearse, folder, item) as api:
                done[letter] = one_session(options, item, name, purpose, folder, markers,
                                           done.get(source), book, api)
            hits = key_matches(options.key_file, records, book)
            clean = not hits
            if hits:
                print("STOP: %d names or files hold the key. The records stay with root. "
                      "Do not commit them." % hits)
                break
    finally:
        for _, trial in done.values():
            if trial is not None:
                session.sandbox.destroy_trial(trial)
        if clean:
            session.hand_over(records)
    return clean


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", type=checks.name)
    parser.add_argument("number", type=int, choices=range(1, 10), help="1 for the first run")
    parser.add_argument("--repo", required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--key-file")
    source.add_argument("--rehearse", metavar="DIR")
    parser.add_argument("--marks", help="directory of root with a mark for each started id")
    parser.add_argument("--work", default="/srv/work")
    options = parser.parse_args()
    options.repo = os.path.realpath(options.repo)
    run = "S1-%s-%d" % (options.check, options.number)
    leaf = "%s-%d" % (options.check.lower(), options.number)
    book = os.path.join(options.repo, "records", "ledger.csv")
    commit = None
    if options.rehearse:
        with open(os.path.join(rehearsal.HERE, "rehearsal.json")) as handle:
            text = handle.read()
        records = os.path.join(os.path.abspath(options.rehearse), leaf)
        folder = tempfile.TemporaryDirectory()  # outside the repository, removed at the end
        options.key_file = os.path.join(folder.name, "made-up-key")
        with open(os.open(options.key_file, os.O_CREAT | os.O_WRONLY, 0o600), "w") as handle:
            handle.write("made-up-" + secrets.token_hex(24))
    else:
        if not options.marks:
            parser.error("--marks is required")
        records = os.path.join(options.repo, "records", "stage1", leaf)
        commit = git(options.repo, "rev-parse", BRANCH).stdout.strip()
        found = git(options.repo, "show", "%s:%s" % (commit, CHECKS))
        if found.returncode:
            sys.exit("Not started: %s is not on the branch stage0" % CHECKS)
        text = found.stdout
    sessions = json.loads(text).get(options.check)
    wrong = checks.problems(sessions)
    if wrong:
        sys.exit("Not started: %s\n- %s" % (options.check, "\n- ".join(wrong)))
    ids = [run + letter for letter, _ in zip(checks.LETTERS, sessions)]
    if not options.rehearse:
        found = refusals(options, ids, records, ledger.read(book))
        if found:
            sys.exit("Not started:\n- " + "\n- ".join(found))
    filled, markers = checks.fill(run, sessions)
    if not os.path.isdir(os.path.dirname(records)):
        os.makedirs(os.path.dirname(records))
        session.hand_over(os.path.dirname(records))
    os.mkdir(records)
    with open(os.path.join(records, "check.json"), "w") as handle:
        json.dump({"check": options.check, "run": run, "commit": commit, "markers": markers,
                   "sessions": filled}, handle, indent=2)
        handle.write("\n")
    clean = run_check(options, ids, options.check, filled, records, markers, book)
    sys.exit(0 if clean else 1)


if __name__ == "__main__":
    main()
