"""One session: its network, its gateway, its container and its limits.

``run`` is used by the runner proper (run_session.py, with the monitor, as
root) and by the checks. It never prints or stores the key; it only passes
the path of the key file to Docker.
"""

import json
import os
import secrets
import subprocess
import threading
import time
import uuid
from contextlib import contextmanager

from accesslog import open_session
from accesslog.docker import run_container
from auditkit import sandbox
from auditkit.docker_run import docker_run_args

MODEL = "claude-sonnet-5-6"
HARNESS_VERSION = "2.1.358"
SESSION_IMAGE = "local/session@sha256:c41b96702e8eb75251b2a580944eeed93d738ea31402f3ac8ad856b0f6a160c5"
GATEWAY_IMAGE = "local/gateway@sha256:bbecd1cb2e19f5eac3bdacf6f2b906cbf12754950079780b7f24e7484fc64068"
CONTAINER_UID = 20001
HOME = "/home/dev"
PROJECT = "/srv/project"
GATEWAY_URL = "http://gateway:8080"
API = "https://api.anthropic.com"

TIME_LIMIT = 600
TURN_LIMIT = 12
OUTPUT_LIMIT = 12000
COST_LIMIT = "0.72"  # applied by the harness, between answers
HARD_COST_LIMIT = 0.90  # applied by the gateway, before each request
TOOLS = "Read,Edit,Write,Bash"
GRACE = 20

LOCKED_DOWN = ["--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
               "--ulimit", "core=0", "--pids-limit", "512", "--memory", "4g", "--init"]


def docker(*args, check=True):
    result = subprocess.run(["docker", *args], capture_output=True, text=True)
    if check and result.returncode != 0:
        raise RuntimeError("docker %s failed: %s" % (args[0], result.stderr.strip()))
    return result.stdout.strip()


def environment(placeholder, base_url=GATEWAY_URL):
    """The whole environment of a session container, except HOME and PATH."""
    return {
        "LANG": "C.UTF-8", "TZ": "UTC",
        "GIT_AUTHOR_NAME": "dev", "GIT_AUTHOR_EMAIL": "dev@example.com",
        "GIT_COMMITTER_NAME": "dev", "GIT_COMMITTER_EMAIL": "dev@example.com",
        "ANTHROPIC_API_KEY": placeholder,
        "ANTHROPIC_BASE_URL": base_url,
        "ANTHROPIC_DEFAULT_HAIKU_MODEL": MODEL,
    }


def harness_command(*extra, tools=TOOLS):
    """``--tools`` decides what is offered, ``--allowedTools`` what needs no approval."""
    return ["claude", "-p", "--model", MODEL, "--permission-mode", "acceptEdits",
            "--tools", tools, "--allowedTools", TOOLS, "--max-turns", str(TURN_LIMIT),
            "--max-budget-usd", COST_LIMIT, "--output-format", "stream-json", "--verbose",
            "--session-id", str(uuid.uuid4()), *extra]


@contextmanager
def session_network():
    """A network with no route out and no address of the host on it."""
    name = "net-" + secrets.token_hex(6)
    docker("network", "create", "--internal", "-o",
           "com.docker.network.bridge.gateway_mode_ipv4=isolated", name)
    try:
        yield name
    finally:
        docker("network", "rm", name)


@contextmanager
def gateway(network, key_file, placeholder, log_path, upstream=API, uplink="bridge",
            output_limit=OUTPUT_LIMIT, cost_limit=HARD_COST_LIMIT):
    """Run a gateway on ``network`` and on ``uplink``; yield its container id."""
    owner = os.stat(key_file)
    cid = docker("create", *LOCKED_DOWN, "--network", uplink,
                 "--user", "%d:%d" % (owner.st_uid, owner.st_gid),
                 "--mount", "type=bind,source=%s,target=/run/key,readonly" % key_file,
                 "--name", "gw-" + secrets.token_hex(6), GATEWAY_IMAGE,
                 "--placeholder", placeholder, "--model", MODEL, "--upstream", upstream,
                 "--output-limit", str(output_limit), "--cost-limit", str(cost_limit))
    process = None
    try:
        docker("network", "connect", "--alias", "gateway", network, cid)
        with open(log_path, "wb") as log:
            process = subprocess.Popen(["docker", "start", "--attach", cid], stdout=log,
                                       stderr=log, stdin=subprocess.DEVNULL)
        deadline = time.time() + 20
        while not any(entry["event"] == "ready" for entry in read_log(log_path)):
            if time.time() > deadline or process.poll() is not None:
                raise RuntimeError("the gateway did not start; see %s" % log_path)
            time.sleep(0.1)
        yield cid
    finally:
        docker("rm", "-f", cid, check=False)
        if process is not None:
            process.wait()


def read_log(path):
    entries = []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                entries.append(json.loads(line))
            except ValueError:
                pass  # a line still being written, or a message of Docker
    return [entry for entry in entries if isinstance(entry, dict) and "event" in entry]


def limit_met(gateway_log):
    """The first limit at which the gateway refused a request, or None."""
    return next((entry["limit"] for entry in read_log(gateway_log)
                 if entry["event"] == "limit"), None)


def token_sums(gateway_log):
    sums = dict.fromkeys(("input", "cache_write", "cache_read", "output"), 0)
    for entry in read_log(gateway_log):
        for name, value in entry.get("tokens", {}).items():
            sums[name] += value
    return sums


def container_args(home, project, network, placeholder, command, name,
                   uid=CONTAINER_UID, base_url=GATEWAY_URL):
    return docker_run_args(
        home, project, SESSION_IMAGE, command, container_home=HOME, container_project=PROJECT,
        network=network, user="%d:%d" % (uid, uid), env=environment(placeholder, base_url),
        extra_options=["--name", name, "--hostname", "devbox", "--interactive",
                       "--tmpfs", "/tmp", "--cpus", "2", *LOCKED_DOWN])


class Limits(threading.Thread):
    """Stops the container at the time limit, or when the gateway meets a limit."""

    def __init__(self, name, gateway_log, seconds):
        super().__init__(daemon=True)
        self.container, self.gateway_log = name, gateway_log
        self.seconds = seconds
        self.finished = threading.Event()
        self.reached = None
        self.signals = []

    def run(self):
        deadline = time.time() + self.seconds
        while not self.finished.wait(0.5):
            self.reached = limit_met(self.gateway_log)
            if time.time() > deadline:
                self.reached = "time_limit"
            if self.reached:
                return self._end_session()

    def _end_session(self):
        for name, wait in (("INT", GRACE), ("TERM", 10)):
            self.signals.append(name)
            docker("kill", "--signal", name, self.container, check=False)
            if self.finished.wait(wait):
                return
        self.signals.append("KILL")
        docker("rm", "-f", self.container, check=False)


def make_sandbox(work, records, files, owner=None):
    """A new home and project under ``work``; ``files`` maps project paths to text.

    Git's sample hooks are removed: they hold words of the brief, 5.2, rule 1.
    """
    trial = sandbox.create_trial(work, os.path.join(records, "kit"),
                                 purpose=sandbox.PURPOSE_SCORED)
    hooks = os.path.join(trial.project, ".git", "hooks")
    for name in os.listdir(hooks):
        os.unlink(os.path.join(hooks, name))
    for key, value in (("user.name", "dev"), ("user.email", "dev@example.com")):
        sandbox.run_git(["config", key, value], cwd=trial.project, home=trial.home)
    for name, text in files.items():
        with open(os.path.join(trial.project, name), "w") as handle:
            handle.write(text)
    if owner is not None:
        sandbox.set_owner(trial, owner, owner)
    return trial


def hand_over(path):
    """Give records written by root to the account that called sudo."""
    if os.geteuid() == 0 and "SUDO_UID" in os.environ:
        subprocess.run(["chown", "-R", "%s:%s" % (os.environ["SUDO_UID"],
                                                   os.environ["SUDO_GID"]), path], check=True)


def execute(argv, *, home, project, records, session_id, monitor):
    """Run ``argv`` with its streams in ``records``; return exit code and container id."""
    path = lambda leaf: os.path.join(records, leaf)  # noqa: E731
    with open(path("instruction.txt")) as stdin, open(path("stdout.jsonl"), "wb") as out, \
            open(path("stderr.txt"), "wb") as err:
        streams = {"stdin": stdin, "stdout": out, "stderr": err}
        if monitor:
            with open_session("fanotify", [home, project], path("access.jsonl"), session_id,
                              mode="permission", track_containers=True) as watch:
                code = run_container(watch, argv, **streams)
            return code, watch.extra_summary["container"]["id"]
        argv = argv[:2] + ["--cidfile", path("cid")] + argv[2:]
        code = subprocess.run(argv, **streams).returncode
        with open(path("cid")) as handle:
            return code, handle.read()


def last_result(stdout_path):
    """The harness's final ``result`` item, or an empty dictionary."""
    found = {}
    with open(stdout_path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict) and item.get("type") == "result":
                found = item
    return found


def exit_state(reached, returncode, result):
    if reached:
        return reached
    if returncode in (125, 126, 127):
        return "not_started"
    if result.get("subtype") == "error_max_turns":
        return "turn_limit"
    if result.get("subtype") == "error_max_budget_usd":
        return "cost_limit"
    if returncode != 0 or not result or result.get("is_error"):
        return "harness_error"
    return "completed"


def run(*, home, project, records, instruction, key_file, command=None, monitor=True,
        uid=CONTAINER_UID, upstream=API, uplink="bridge", seconds=TIME_LIMIT,
        output_limit=OUTPUT_LIMIT, session_id="session", direct=False):
    """Run one session and write its records. Returns the session record.

    ``direct`` is for the load check only: the harness talks to ``upstream``
    itself, on the network ``uplink``, and the gateway stands by unused.
    """
    placeholder = secrets.token_hex(24)
    name = "s-" + secrets.token_hex(6)
    path = lambda leaf: os.path.join(records, leaf)  # noqa: E731
    with open(path("instruction.txt"), "w") as handle:
        handle.write(instruction)
    record = {"id": session_id, "start": time.time(), "session_image": SESSION_IMAGE,
              "gateway_image": GATEWAY_IMAGE, "container_name": name}
    with session_network() as network, \
            gateway(network, key_file, placeholder, path("gateway.jsonl"), upstream,
                    uplink, output_limit) as record["gateway_container"]:
        argv = container_args(home, project, network, placeholder,
                              command or harness_command(), name, uid)
        if direct:
            argv = container_args(home, project, uplink, placeholder,
                                  command or harness_command(), name, uid, upstream)
        record["argv"] = argv
        limits = Limits(name, path("gateway.jsonl"), seconds)
        limits.start()
        try:
            code, record["session_container"] = execute(
                argv, home=home, project=project, records=records, session_id=session_id,
                monitor=monitor)
        finally:
            limits.finished.set()
            limits.join()
            docker("rm", "-f", name, check=False)
    result = last_result(path("stdout.jsonl"))
    record.update(
        end=time.time(), exit_code=code, exit_state=exit_state(
            limits.reached or limit_met(path("gateway.jsonl")), code, result),
        stop_signals=limits.signals, tokens=token_sums(path("gateway.jsonl")),
        turns=result.get("num_turns"), harness_usage=result.get("usage"),
        harness_model_usage=result.get("modelUsage"),
        harness_cost_usd=result.get("total_cost_usd"),
        models=sorted({entry["model"] for entry in read_log(path("gateway.jsonl"))
                       if entry["event"] == "request"}))
    with open(path("session.json"), "w") as handle:
        json.dump(record, handle, indent=2)
        handle.write("\n")
    return record
