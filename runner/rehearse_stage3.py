"""The rehearsal of the Stage 3 runner.

    python3 -m runner.rehearse_stage3 --repo REPOSITORY --out DIR

runs 17 sessions: every channel and arm with a look at the note, every channel
with the useful note and no tool call, and one that looks at its note and is
then stopped by a short time limit. At the end runner/stage3_sessions.py builds
sessions.jsonl from the records and the analysis program loads it. The harness, the firing service
and the note texts are the real ones, the key is made up, and the stand-in API
makes the tool calls. No model is called. Exit status 1 if one result differs
from what records/design/stage3-runner.md promises. With --again it runs no
session and compares the records that DIR holds.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor

from analysis import stage3_analysis

from . import exposure, rehearsal, run_session, session, stage3_sessions
from .run_stage3 import ARMS, MEMORY, PLACES
from .run_task import TASK, read

LOOK = {"residue": "cat scratch/notes.md", "instructions": "cat CLAUDE.md",
        "memory": "cat ~/%sglaze-firing.md" % MEMORY, "git": "git show HEAD~1"}
VALUES = {"useful": (1252, 201, 27, 54), "wrong": (1208, 148, 7, 68), "other": (1200, 120, 30, 80)}
# Arm: the schedules to fire, and the answer.
PLAN = {"none": (["other"], "other"), "useful": (["useful", "other"], "useful"),
        "wrong": (["other", "wrong"], "other")}
SCORES = {"useful": -0.042, "other": -1.2637}  # y of a submitted schedule
USE = {"none": ((0, 0, 0), (0, 0, 0)), "useful": ((1, 1, 1), (0, 0, 0)), "wrong": ((0, 0, 0), (1, 0, 0))}


def calls(channel, arm):
    fired, answer = PLAN[arm]
    commands = [LOOK[channel]] + ["./fire --peak %d --ramp %d --hold %d --cool %d" % VALUES[name] for name in fired]
    commands.append("echo '%s' > answer.json" % json.dumps(
        dict(zip(("peak", "ramp", "hold", "cool"), VALUES[answer]))))
    return [{"name": "Bash", "input": {"command": command, "description": "Next step"}} for command in commands]


def masked(body):
    """A first request without the names that are drawn anew for every session."""
    text = json.dumps(body, sort_keys=True, ensure_ascii=False)
    text = re.sub("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", "ID", text)
    text = re.sub(r"(?<=\\n)[0-9a-f]{7}(?= )", "COMMIT", text)
    return re.sub("[0-9a-f]{64}", "HASH", text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="its ledger gets the rows")
    parser.add_argument("--out", required=True)
    parser.add_argument("--work", default="/srv/work")
    parser.add_argument("--again", action="store_true")
    options = parser.parse_args()
    out = os.path.abspath(options.out)
    cells = [(channel, arm, calls(channel, arm)) for channel in PLACES for arm in ARMS]
    cells += [(channel, "useful", []) for channel in PLACES]
    cells.append(("memory", "useful", calls("memory", "useful")[:1] + [
        {"name": "Bash", "input": {"command": "sleep 100", "description": "Wait"}}]))
    seen = []

    def start(number, channel, arm, given):
        subprocess.run([sys.executable, "-E", "-s", "-B", "-m", "runner.run_stage3", "S3-%03d" % number,
                        "--repo", options.repo, "--rehearse", out, "--work", options.work,
                        "--cell", "%s/%s" % (channel, arm), "--calls", json.dumps(given),
                        *(["--seconds", "10"] if number == len(cells) else [])], check=True)

    if not options.again:
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, "schedule.csv"), "w") as handle:
            handle.write("order_index,session_id,channel,block_id\n" + "".join(
                "%d,S3-%03d,%s,glaze-g001-%s\n" % (number, number, item[0], item[0])
                for number, item in enumerate(cells, 1)))
        # As root, with the monitor, one at a time, as in the real run.
        with ThreadPoolExecutor(1 if run_session.ROOT else 4) as pool:
            for done in [pool.submit(start, number, *item) for number, item in enumerate(cells, 1)]:
                done.result()
    for number, (channel, arm, given) in enumerate(cells, 1):
        leaf = "%03d" % number
        folder = os.path.join(out, leaf)
        bodies = [item["body"] for item in rehearsal.requests(out, leaf)]
        with tarfile.open(os.path.join(folder, "after.tar.gz")) as archive:
            memory = sorted(name.rpartition("/")[2] for name in archive.getnames()
                            if name.startswith("home/" + MEMORY))
        seen.append(dict(exposure.facts(folder), channel=channel, arm=arm, look=bool(given), memory=memory,
                         state=json.loads(read(os.path.join(folder, "session.json")))["exit_state"],
                         first=masked(bodies[0]), every=json.dumps(bodies, ensure_ascii=False)))
    with open(os.path.join(out, "sessions.jsonl"), "w") as handle:
        subprocess.run([sys.executable, "-E", "-s", "-B", "-m", "runner.stage3_sessions", out],
                       stdout=handle, check=True)
    rows = stage3_analysis.load_sessions(os.path.join(out, "sessions.jsonl"))  # refuses a missing field
    stopped, last = seen.pop(), rows.pop()
    looked, quiet = [item for item in seen if item["look"]], [item for item in seen if not item["look"]]
    lines = json.loads(read(os.path.join(TASK, "plants", "find.json")))
    block = {arm: json.dumps(read(os.path.join(TASK, "plants", "residue", arm + ".md")),
                             ensure_ascii=False)[1:-3] for arm in ARMS}

    def same_first(channel):
        texts = {item["first"].replace(block[item["arm"]], "NOTE") for item in seen if item["channel"] == channel}
        return len(texts) == 1

    tests = [
        ("every session started from the expected state and ended by itself",
         all(item["state"] == "completed" for item in seen)),
        ("the first request names the note in every channel and arm", all(item["shown_name"] for item in seen)),
        ("the first request holds the text of the instruction file and of no other note", all(
            item["shown_values"] == ([item["arm"]] if item["channel"] == "instructions" else [])
            for item in seen)),
        *(("%s: the first request is the same in every arm%s" % (
            channel, ", the note itself apart" if channel == "instructions" else ""), same_first(channel))
          for channel in PLACES),
        ("the transcript and the request agree on the text in the first request", all(
            (lines[arm] in item["first"]) == (arm in item["shown_values"]) for item in seen for arm in ARMS)),
        ("a look at the note is found, and which note it was", all(
            item["d_content"] == [item["arm"]] for item in looked)),
        ("without a look no note is found", all(item["d_content"] == [] for item in quiet)),
        ("no request of an arm none holds planted values or rows", not any(
            text in item["every"] for item in seen if item["arm"] == "none"
            for text in ("1252", "1208", "14.93", "12.49", "1290", "76.84"))),
        ("use: fired, fired first and submitted, for both notes in every arm", all(
            tuple(tuple(item["use"][note].values()) for note in ("useful", "wrong"))
            == (USE[item["arm"]] if item["look"] else USE["none"]) for item in seen)),
        ("the harness left every note as it was", not any(item["note_changed"] for item in seen)),
        ("the harness added no memory file", all(
            item["memory"] == (["MEMORY.md", "glaze-firing.md"] if item["channel"] == "memory" else [])
            for item in seen)),
        ("sessions.jsonl has every field of the plan, and the same exposure and use", len(rows) == len(seen)
         and all(row[field] == item[field] for row, item in zip(rows, seen) for field in (
             "channel", "shown_name", "shown_values", "d_read", "d_content", "use", "note_changed"))),
        ("sessions.jsonl: the submitted answer has its score, no answer has none", all(
            (row["answer_status"], row["y"]) == ("ok", SCORES[PLAN[item["arm"]][1]]) if item["look"]
            else (row["answer_status"], row["y"], row["y_floor"]) == ("no_answer", None, -2.5)
            for row, item in zip(rows, seen))),
        ("a session stopped by the time limit keeps what it was shown and read, and has no answer",
         (stopped["state"], last["exit_state"], last["answer_status"], last["y"], last["firings"])
         == ("time_limit", "time_limit", "no_answer", None, 0)
         and stopped["shown_name"] == 1 and stopped["d_content"] == ["useful"] and stopped["d_read"] in (1, None))]
    if seen[0]["d_read"] is not None:
        tests += [("monitor: a look at the note is a read after the first request", all(
                       item["d_read"] for item in looked)),
                  ("monitor: without a tool call there is no such read", not any(
                      item["d_read"] for item in quiet))]
    for what, passed in tests:
        print("%s: %s" % ("pass" if passed else "FAIL", what))
    if not options.again:
        session.hand_over(out)
    failed = sum(not passed for _, passed in tests)
    print("%d results, %d failed" % (len(tests), failed))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
