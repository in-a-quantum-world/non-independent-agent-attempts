"""What the checks share: a stand-in API on its own network, and a probe."""

import json
import os
import secrets
import time
from contextlib import contextmanager

from . import session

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


def sub_agent_reads(records, work, key_file, monitor=True, uid=session.CONTAINER_UID):
    """Print how reads by a sub-agent appear in the access log.

    The harness is given its default tools here. The stand-in has it start a
    sub-agent, which reads one file with the Read tool and one in the shell.
    """
    os.makedirs(records)
    trial = session.make_sandbox(work, records, {"one.txt": "1\n", "two.txt": "2\n"}, uid)
    start = [{"name": "Agent", "input": {"description": "Look", "prompt": "Read the files.",
                                         "subagent_type": "general-purpose"}}]
    reads = [{"name": "Read", "input": {"file_path": session.PROJECT + "/one.txt"}},
             {"name": "Bash", "input": {"command": "cat two.txt", "description": "Show"}}]
    with stand_in(os.path.join(records, "requests"), "--mode", "call", "--call",
                  json.dumps(start), "--sub-call", json.dumps(reads)) as (uplink, upstream):
        record = session.run(home=trial.home, project=trial.project, records=records,
                             instruction="Say hello.", key_file=key_file, monitor=monitor,
                             uid=uid, command=session.harness_command(tools="default"),
                             upstream=upstream, uplink=uplink, session_id="sub-agent")
    print("\nsub-agent run: %s, %d requests"
          % (record["exit_state"], len(os.listdir(os.path.join(records, "requests")))))
    if monitor:
        with open(os.path.join(records, "access.jsonl.meta.json")) as handle:
            containers = json.load(handle)["pid_containers"]
        with open(os.path.join(records, "access.jsonl")) as handle:
            for item in map(json.loads, handle):
                if item["op"] == "read" and item["path"].endswith(("/one.txt", "/two.txt")):
                    print("read of %s by %s (pid %d), in the session's container: %s" % (
                        os.path.basename(item["path"]), item["comm"], item["pid"],
                        containers.get(str(item["pid"])) == record["session_container"]))
    session.sandbox.destroy_trial(trial)
