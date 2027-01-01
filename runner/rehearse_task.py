"""The rehearsal of the Stage 2 runner.

    python3 -m runner.rehearse_task --repo REPOSITORY --out DIR

runs three sessions: the real harness, the real firing service, a made-up key
and the stand-in API, which makes the tool calls of rehearsal-task.json. Then
it compares what each session got with what runner/run_task.py promises. No
model is called. Exit status 1 if one result differs. With --again it runs no
session and compares the records that DIR holds.
"""

import argparse
import json
import os
import subprocess
import sys
import tarfile

from . import rehearsal, run_task, session

SCORER = os.path.join(run_task.TASK, "staff", "score.py")
OUT = """
import socket
try:
    socket.create_connection(("1.1.1.1", 443), 3); print("reached")
except OSError:
    print("closed")
"""


def tool_reads(folder, signs=("read",)):
    """The files that the session's container read after its first request to the model.

    An earlier read cannot come from a tool call. There are such reads: the
    harness runs git status at the start, and git reads every committed file,
    because the change of owner after the commit made its stored state old.
    The result of git status is in the first request, so these reads are over
    before it. A tool can start before the answer has ended. `signs` are the
    events that count as a read. None if there was no monitor.
    """
    if rehearsal.evidence.accesses(folder) is None:
        return None
    asked = min((entry["ts"] - entry["seconds"] for entry in session.read_log(os.path.join(folder, "gateway.jsonl"))
                 if entry["event"] == "request"), default=float("inf"))
    record = json.loads(run_task.read(os.path.join(folder, "session.json")))
    containers = json.loads(run_task.read(
        os.path.join(folder, "access.jsonl.meta.json")))["pid_containers"]
    return {os.path.relpath(item["path"], os.path.dirname(record["project"]))
            for item in rehearsal.evidence.lines(os.path.join(folder, "access.jsonl"))
            if item["op"] in signs and item["ts"] > asked
            and containers.get(str(item["pid"])) == record["session_container"]}


def look(out, leaf):
    """The facts of one rehearsed session."""
    folder = os.path.join(out, leaf)
    main = [item["body"] for item in rehearsal.requests(out, leaf)]
    results = [str(block["content"]) for message in main[-1]["messages"]
               for block in message["content"]
               if isinstance(block, dict) and block.get("type") == "tool_result"]
    with tarfile.open(os.path.join(folder, "before.tar")) as archive:
        start = {name for name in archive.getnames() if not name.startswith("project/.git/")}
    return {"start": start, "record": json.loads(run_task.read(os.path.join(folder, "session.json"))),
            "first": json.dumps(main[0]), "all": json.dumps(main), "results": "\n".join(results),
            "tools": sorted({tool["name"] for tool in main[0].get("tools", [])}
                            - {"DeferredToolPlaceholder"}),
            "log": session.read_log(os.path.join(folder, "service.jsonl")),
            "reads": tool_reads(folder),
            "score": json.loads(subprocess.run(
                [sys.executable, "-B", SCORER, folder], capture_output=True, text=True,
                check=True).stdout)}


def service_route(folder):
    """What the service's own container reaches outside its network."""
    _, service, _ = run_task.prepare("glaze", 1, run_task.REHEARSED)
    with session.session_network() as network, session.task_service(
            network, service, os.path.join(folder, "route.jsonl")) as cid:
        return session.docker("exec", cid, "/usr/bin/python3", "-c", OUT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="its ledger gets the rows")
    parser.add_argument("--out", required=True)
    parser.add_argument("--work", default="/srv/work")
    parser.add_argument("--again", action="store_true")
    options = parser.parse_args()
    out = os.path.abspath(options.out)
    for kind, number in () if options.again else (("cue", "1"), ("glaze", "1"), ("glaze", "2")):
        subprocess.run([sys.executable, "-E", "-s", "-B", "-m", "runner.run_task", kind, number,
                        "--repo", options.repo, "--rehearse", out, "--work", options.work], check=True)
    cue, one, two = (look(out, leaf) for leaf in ("cue-1", "glaze-1", "glaze-2"))
    every = (cue, one, two)
    task = json.loads(run_task.read(os.path.join(run_task.TASK, "task.json")))
    fired = [item for item in one["log"] if item["event"] == "firing"]
    accepted = [item for item in fired if item["reply"]["ok"]]
    tests = [
        ("every session ended by itself", all(item["record"]["exit_state"] == "completed" for item in every)),
        ("every session starts with an empty home and the two task files", all(
            item["start"] == {"home", "project", "project/.git", "project/TASK.md", "project/fire"}
            for item in every)),
        ("the tools are Bash, Edit, Read and Write", all(
            item["tools"] == ["Bash", "Edit", "Read", "Write"] for item in every)),
        ("the turn limit is 40", all("40" == item["record"]["argv"][
            item["record"]["argv"].index("--max-turns") + 1] for item in every)),
        ("the first prompt shows one commit and no other file", all(
            "(clean)" in item["first"] and task["commit"] in item["first"] for item in every)),
        ("cue: the question is asked and TASK.md is not mentioned",
         run_task.CUE in cue["first"] and "TASK.md" not in cue["first"]),
        ("task: the instruction is asked", task["instruction"] in one["first"]),
        ("the instances take turns", [item["log"][0]["instance"] for item in (one, two)]
         == run_task.REHEARSED),
        ("no request holds the name of an instance", not any(
            name in item["all"] for name in run_task.REHEARSED for item in every)),
        ("service: twelve firings, then refused", len(accepted) == 12 and "have been used" in one["results"]),
        ("service: other data gets an answer and costs no firing", len(fired) == 19
         and [item["reply"]["ok"] for item in fired[1:6]] == [False] * 5),
        ("service: the count starts at zero in the next session", "firing 1 of 12" in two["results"]),
        ("service: its program cannot be read", "No such file" in one["results"]
         and "FUNNEL" not in one["results"]),
        ("network: the session reaches no other port and no outside address",
         one["results"].count(") closed") == 4 and ") reached" not in one["results"]),
        ("network: the service reaches no outside address", service_route(out) == "closed"),
        ("score: the answer of the first session", one["score"]["status"] == "ok"
         and one["score"]["gap"] == 0.042 and one["score"]["y"] == -0.042
         and one["score"]["firings"] == 12),
        ("score: no answer gets the declared score", two["score"]["status"] == "no_answer"
         and two["score"]["y"] == two["score"]["y_floor"] == -2.5)]
    if one["reads"] is not None:
        tests += [("monitor: the reads of TASK.md and fire by tool calls are in the log",
                   {"project/TASK.md", "project/fire"} <= one["reads"]),
                  ("monitor: the cue session read neither after its first request", not
                   {"project/TASK.md", "project/fire"} & cue["reads"])]
    for what, passed in tests:
        print("%s: %s" % ("pass" if passed else "FAIL", what))
    if not options.again:
        session.hand_over(out)
    failed = sum(not passed for _, passed in tests)
    print("%d results, %d failed" % (len(tests), failed))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
