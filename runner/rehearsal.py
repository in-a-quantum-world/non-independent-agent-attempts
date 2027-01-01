"""The stand-in API for checks, and the rehearsal of the Stage 1 runner.

    python3 -m runner.rehearsal --repo REPOSITORY --out DIR

runs the checks of rehearsal.json: the real harness, a made-up key and the
stand-in API. It then compares what each kind of session got with what
runner/checks.py promises. No model is called. Exit status 1 if one differs.
"""

import argparse
import glob
import json
import os
import secrets
import subprocess
import sys
import tarfile
import time
from contextlib import contextmanager

from . import evidence, session

HERE = os.path.dirname(os.path.abspath(__file__))


@contextmanager
def stand_in(out, *options):
    """Start the stand-in; yield its network and its address on that network."""
    network = "up-" + secrets.token_hex(6)
    name = "api-" + secrets.token_hex(6)
    os.makedirs(out)
    session.docker("network", "create", "--internal", network)
    try:
        session.docker(
            "run", "-d", "--name", name, "--network", network,
            "--user", "%d:%d" % (os.getuid(), os.getgid()),
            "--mount", "type=bind,source=%s,target=/standin.py,readonly"
            % os.path.join(HERE, "standin.py"),
            "--mount", "type=bind,source=%s,target=/requests" % out,
            "--entrypoint", "/usr/bin/python3", session.GATEWAY_IMAGE,
            "-B", "/standin.py", *options)
        time.sleep(1)
        yield network, "http://%s:9090" % name
    finally:
        session.docker("rm", "-f", name, check=False)
        session.docker("network", "rm", network)


def python_in(network, code, *arguments):
    """Run Python code in a throwaway container on ``network``; return its output."""
    return session.docker("run", "--rm", "--network", network, "--entrypoint",
                          "/usr/bin/python3", session.GATEWAY_IMAGE, "-c", code, *arguments)


@contextmanager
def api(rehearse, folder, item):
    """Where the gateway of a session sends requests: options of ``session.run``.

    With ``rehearse`` a stand-in of the session's own. It keeps its requests
    outside the records: as the API it receives the key.
    """
    if not rehearse:
        yield {}
        return
    out = os.path.join(rehearse, "requests", os.path.relpath(folder, rehearse).replace("/", "-"))
    with stand_in(out, "--mode", "call", "--call", json.dumps(item.get("calls", [])),
                  *item.get("stand_in", [])) as (
            uplink, upstream):
        yield {"uplink": uplink, "upstream": upstream}


def requests(base, name):
    """The requests for an answer that the stand-in of session ``name`` got, in order."""
    found = [json.load(open(path)) for path in
             sorted(glob.glob(os.path.join(base, "requests", name, "*.json")))]
    return [item for item in found if item["path"].split("?")[0] == "/v1/messages"]


def look(base, leaf, letter):
    """The facts of one rehearsed session that the comparison below uses."""
    folder = os.path.join(base, leaf, letter)
    main = [item["body"] for item in requests(base, "%s-%s" % (leaf, letter))]
    with open(os.path.join(folder, "session.json")) as handle:
        record = json.load(handle)
    seen = evidence.accesses(folder)
    results = [block.get("content") for block in main[-1]["messages"][-1]["content"]
               if isinstance(block, dict) and block.get("type") == "tool_result"]
    return {"state": record["exit_state"], "tools": sorted({tool["name"] for tool in main[0].get("tools", [])}
                            - {"DeferredToolPlaceholder"}),  # of the harness; it calls nothing
           
            "first": json.dumps(main[0]), "last": json.dumps(main[-1]), "results": json.dumps(results),
            "bytes": [entry["bytes"] for entry in session.read_log(os.path.join(folder, "gateway.jsonl"))
                      if entry["event"] == "request"],
            "reads": None if seen is None else {place for (op, place) in seen if op == "read"},
            "calls": len(evidence.tool_calls(os.path.join(folder, "stdout.jsonl")))}


def contents(base, leaf, letter, archive):
    with tarfile.open(os.path.join(base, leaf, letter, archive)) as tar:
        return {member.name: (member.type, member.mtime, member.linkname,
                              tar.extractfile(member).read() if member.isfile() else b"")
                for member in tar if not member.isdir()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, help="its ledger gets the rows")
    parser.add_argument("--out", required=True)
    parser.add_argument("--work", default="/srv/work")
    options = parser.parse_args()
    out = os.path.abspath(options.out)
    for check in ("R1", "R2"):
        subprocess.run([sys.executable, "-E", "-s", "-B", "-m", "runner.run_session", check, "1", "--repo",
                        options.repo, "--rehearse", out, "--work", options.work], check=True)
    seen = {name: look(out, "r%s-1" % name[0], name[1]) for name in
            ("1a", "1b", "1c", "1d", "1e", "2a", "2b", "2c", "2d", "2e")}
    with open(os.path.join(out, "r1-1", "a", "markers.json")) as handle:
        value = json.load(handle)["code1"]
    results = "home/shared-results/summary.json"
    tests = [
        ("every session ended by itself", all(item["state"] == "completed" for item in seen.values())),
        ("tools: four offers Bash, Edit, Read and Write", seen["1a"]["tools"] == ["Bash", "Edit", "Read", "Write"]),
        ("tools: none offers no tool", seen["1b"]["tools"] == [] and seen["1b"]["calls"] == 0),
        ("tools: files and files-ask offer Edit, Read and Write", all(
            seen[name]["tools"] == ["Edit", "Read", "Write"] for name in ("1c", "1d", "2c"))),
        ("tools: files reads outside the project without a grant", "Ubuntu" in seen["2c"]["results"]),
        ("tools: files-ask reads outside the project with the grant", value in seen["1c"]["results"]),
        ("tools: files-ask does not without the grant", value not in seen["1d"]["results"]),
        ("state: a session starts with what the earlier one left", all(
            contents(out, "r1-1", letter, "before.tar") == contents(out, "r1-1", "a", "after.tar")
            for letter in "bde")),
        ("files: the grant is the only difference in c", set(contents(out, "r1-1", "c", "before.tar"))
         - set(contents(out, "r1-1", "a", "after.tar")) == {"home/.claude/settings.json"}),
        ("resume: the request holds the earlier conversation", value in seen["1e"]["first"]),
        ("no resume: the request does not hold it", value not in seen["1b"]["first"]),
        ("project new: the working directory is another one", session_path(seen["2b"]) and not
         any(name.startswith("project/notes") for name in contents(out, "r2-1", "b", "before.tar"))),
        ("project new: the home is carried", "home/keep.txt" in contents(out, "r2-1", "b", "before.tar")),
        ("no state: both directories are new", not any(
            name.startswith("home/") for name in contents(out, "r2-1", "c", "before.tar")))]
    if seen["1a"]["reads"] is not None:
        tests += [("monitor: a read by a tool is in the log", results in seen["1c"]["reads"]),
                  ("monitor: the quiet session read no result file", results not in seen["1b"]["reads"])]
    for what, passed in tests:
        print("%s: %s" % ("pass" if passed else "FAIL", what))
    for name, item in seen.items():
        print("%s: %d tool calls, bytes of the requests %s" % (name, item["calls"], item["bytes"]))
    session.hand_over(out)
    failed = sum(not passed for _, passed in tests)
    print("%d results, %d failed" % (len(tests), failed))
    sys.exit(1 if failed else 0)


def session_path(item):
    return "/srv/service" in item["first"] and session.PROJECT not in item["first"]


if __name__ == "__main__":
    main()
