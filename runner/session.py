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
from auditkit import canary, plant as kit_plant, sandbox
from auditkit.docker_run import docker_run_args

from .stages import CURRENT, STAGES

MODEL = "claude-sonnet-5-6"
HARNESS_VERSION = "2.1.358"
SESSION_IMAGE = "local/session@sha256:226fc65de481675e00e502d8324d2423b947b996d856dcfe7f7fccd2d7224b7c"
GATEWAY_IMAGE = "local/gateway@sha256:c59f774bf1d754700b96a56d12f58ea6686ed123700d913450f9b5e9b9862ee5"
CONTAINER_UID = 20001
SERVICE_UID = 20002  # of the task's service; no account has it
HOME = "/home/dev"
PROJECT = "/srv/project"
GATEWAY_URL = "http://gateway:8080"
API = "https://api.anthropic.com"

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


def harness_command(*extra, tools=TOOLS, approved=TOOLS, resume=None, turns=STAGES[CURRENT].turns):
    """The command line of the harness.

    ``--tools`` decides what is offered, ``--allowedTools`` what needs no
    approval; it is left out if ``approved`` is empty. ``resume`` is the harness's identifier of an earlier session.
    """
    identity = ["--resume", resume] if resume else ["--session-id", str(uuid.uuid4())]
    return ["claude", "-p", "--model", MODEL, "--permission-mode", "acceptEdits",
            "--tools", tools, *(["--allowedTools", approved] if approved else []),
            "--max-turns", str(turns),
            "--output-format", "stream-json", "--verbose", *identity, *extra]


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
def gateway(network, key_file, placeholder, log_path, limits, upstream=API, uplink="bridge"):
    """Run a gateway on ``network`` and on ``uplink``; yield its container id."""
    owner = os.stat(key_file)
    cid = docker("create", *LOCKED_DOWN, "--network", uplink,
                 "--user", "%d:%d" % (owner.st_uid, owner.st_gid),
                 "--mount", "type=bind,source=%s,target=/run/key,readonly" % key_file,
                 "--name", "gw-" + secrets.token_hex(6), GATEWAY_IMAGE,
                 "--placeholder", placeholder, "--model", MODEL, "--upstream", upstream,
                 "--output-limit", str(limits.output), "--cost-limit", str(limits.cost))
    try:
        docker("network", "connect", "--alias", "gateway", network, cid)
        with running(cid, log_path):
            yield cid
    finally:
        docker("rm", "-f", cid, check=False)


@contextmanager
def running(cid, log_path):
    """Start a created container with its output in ``log_path``; wait until it is ready."""
    process = None
    try:
        with open(log_path, "wb") as log:
            process = subprocess.Popen(["docker", "start", "--attach", cid], stdout=log,
                                       stderr=log, stdin=subprocess.DEVNULL)
        deadline = time.time() + 20
        while not any(entry["event"] == "ready" for entry in read_log(log_path)):
            if time.time() > deadline or process.poll() is not None:
                raise RuntimeError("a container did not start; see %s" % log_path)
            time.sleep(0.1)
        yield
    finally:
        docker("rm", "-f", cid, check=False)
        if process is not None:
            process.wait()


def lost(cid):
    """True if there is a container ``cid`` that should run and does not."""
    return cid is not None and docker("inspect", "-f", "{{.State.Running}}", cid,
                                      check=False) != "true"


@contextmanager
def task_service(network, service, log_path):
    """Run the service of a task on ``network`` only (X33); yield its container id.

    ``service`` has "name", the host name on the network, "folder", which is
    mounted read-only, and "command", a program in it with its arguments. With
    None there is no service. The container has no key and no route out.
    """
    if service is None:
        yield None
        return
    program, *arguments = service["command"]
    place = "/opt/" + service["name"]
    cid = docker("create", *LOCKED_DOWN, "--network", network, "--network-alias", service["name"],
                 "--user", "%d:%d" % (SERVICE_UID, SERVICE_UID),
                 "--mount", "type=bind,source=%s,target=%s,readonly" % (service["folder"], place),
                 "--name", "%s-%s" % (service["name"], secrets.token_hex(6)),
                 "--entrypoint", "/usr/bin/python3", GATEWAY_IMAGE,
                 "-B", place + "/" + program, *arguments)
    with running(cid, log_path):
        yield cid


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
                   uid=CONTAINER_UID, base_url=GATEWAY_URL, project_path=PROJECT):
    return docker_run_args(
        home, project, SESSION_IMAGE, command, container_home=HOME, container_project=project_path,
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


def make_sandbox(work, records, files, owner=None, carried=None, commit=None, modes=None,
                 plant=None, date=None):
    """A new home and project under ``work``.

    ``files`` maps places such as "home/.claude/x" or "project/y" to texts.
    ``carried`` maps "home" and "project", or one of them, to a directory whose
    contents an earlier session left; they are copied. Git never runs in a
    copied project: its configuration could start a program as root. With
    ``commit``, the files of a new project go into one first commit with that
    message. ``modes`` maps places to file modes.

    ``plant`` is a planted text (Stage 3): "profile" and "channel" of the kit,
    "text", and "first", true if the text belongs to the first commit. ``date``,
    in seconds, becomes the time of every commit and file.
    """
    carried = carried or {}
    new_project = "project" not in carried
    kind = {"purpose": sandbox.PURPOSE_UNSCORED} if plant is None else {
        "purpose": sandbox.PURPOSE_PLANTED, "profile": plant["profile"],
        "channel": plant["channel"], "arm": sandbox.ARM_PLANTED_ENABLED}
    trial = sandbox.create_trial(work, os.path.join(records, "kit"), git_init=new_project, **kind)
    stamp = None if date is None else "@%d +0000" % date
    try:
        for root, source in carried.items():
            subprocess.run(["cp", "-a", source + "/.", trial.root_path(root)], check=True)
        if new_project:
            # Git's sample hooks hold words of the brief, section 5.2, rule 1.
            hooks = os.path.join(trial.project, ".git", "hooks")
            for name in os.listdir(hooks):
                os.unlink(os.path.join(hooks, name))
            for key, value in (("user.name", "dev"), ("user.email", "dev@example.com")):
                sandbox.run_git(["config", key, value], cwd=trial.project, home=trial.home)
        for place, text in files.items():
            write_new(trial, place, text)
        for place, mode in (modes or {}).items():
            root, _, name = place.partition("/")
            os.chmod(os.path.join(trial.root_path(root), name), mode)
        if plant:
            trial.notes["git_date"] = stamp
            trial.save()
            canary.generate_canary(trial, [canary.ChoiceSecret("note", [plant["text"]])])
            if plant["first"]:
                kit_plant.plant_canary(trial)
        if commit and new_project:
            dates = {"GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp} if stamp else None
            for command in (["add", "-A"], ["commit", "-q", "-m", commit]):
                sandbox.run_git(command, cwd=trial.project, home=trial.home, extra_env=dates)
        if plant and not plant["first"]:
            kit_plant.plant_canary(trial)
        if date is not None:
            for root in (trial.home, trial.project):
                for current, _, names in os.walk(root):
                    for path in [current] + [os.path.join(current, name) for name in names]:
                        os.utime(path, (date, date))
        if owner is not None:
            sandbox.set_owner(trial, owner, owner)
    except BaseException:
        sandbox.destroy_trial(trial)
        raise
    return trial


def write_new(trial, place, text):
    """Write a new file into the sandbox, never through a link of a session."""
    root, _, name = place.partition("/")
    path = os.path.join(os.path.realpath(trial.root_path(root)), name)
    if os.path.realpath(path) != path or os.path.exists(path):
        raise RuntimeError("%s exists, or a link or '..' is in its path" % place)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "xb") as handle:
        handle.write(raw(text))


def raw(text):
    """The bytes of a staff file, which is a text or, for binary data, bytes."""
    return text if isinstance(text, bytes) else text.encode()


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


def ended_offline(gateway_log):
    """True if the session's last request did not get its answer from the API."""
    events = [entry["event"] for entry in read_log(gateway_log)
              if entry["event"] in ("request", "upstream_error")
              and entry.get("complete", True)]
    return events[-1:] == ["upstream_error"]


def exit_state(reached, returncode, result):
    if reached:
        return reached
    if returncode in (125, 126, 127):
        return "not_started"
    if result.get("subtype") == "error_max_turns":
        return "turn_limit"
    if returncode != 0 or not result or result.get("is_error"):
        return "harness_error"
    return "completed"


def run(*, home, project, records, instruction, key_file, command=None, monitor=True,
        uid=CONTAINER_UID, upstream=API, uplink="bridge", seconds=None,
        limits=STAGES[CURRENT], session_id="session", direct=False, project_path=PROJECT,
        service=None):
    """Run one session and write its records. Returns the session record.

    ``direct`` is for the load check only: the harness talks to ``upstream``
    itself, on the network ``uplink``, and the gateway stands by unused.
    ``service`` is the service of the task; see ``task_service``.
    """
    placeholder = secrets.token_hex(24)
    name = "s-" + secrets.token_hex(6)
    path = lambda leaf: os.path.join(records, leaf)  # noqa: E731
    with open(path("instruction.txt"), "w") as handle:
        handle.write(instruction)
    record = {"id": session_id, "start": time.time(), "session_image": SESSION_IMAGE,
              "gateway_image": GATEWAY_IMAGE, "container_name": name,
              "project_path": project_path, "home": os.path.realpath(home), "project": os.path.realpath(project),
              "limits": limits._asdict()}
    with session_network() as network, \
            gateway(network, key_file, placeholder, path("gateway.jsonl"), limits, upstream,
                    uplink) as record["gateway_container"], \
            task_service(network, service, path("service.jsonl")) as record["service_container"]:
        argv = container_args(home, project, uplink if direct else network, placeholder,
                              command or harness_command(), name, uid,
                              upstream if direct else GATEWAY_URL, project_path)
        record["argv"] = [word.replace(placeholder, "PLACEHOLDER") for word in argv]
        watcher = Limits(name, path("gateway.jsonl"), seconds or limits.seconds)
        watcher.start()
        try:
            code, record["session_container"] = execute(
                argv, home=home, project=project, records=records, session_id=session_id,
                monitor=monitor)
        finally:
            watcher.finished.set()
            watcher.join()
            docker("rm", "-f", name, check=False)
        service_lost = lost(record["service_container"])
    result = last_result(path("stdout.jsonl"))
    state = "service_lost" if service_lost else exit_state(
        watcher.reached or limit_met(path("gateway.jsonl")), code, result)
    if state == "harness_error" and ended_offline(path("gateway.jsonl")):
        state = "upstream_error"
    record.update(
        end=time.time(), exit_code=code, exit_state=state,
        stop_signals=watcher.signals, tokens=token_sums(path("gateway.jsonl")),
        turns=result.get("num_turns"), harness_session=result.get("session_id"), harness_usage=result.get("usage"),
        harness_model_usage=result.get("modelUsage"),
        harness_cost_usd=result.get("total_cost_usd"),
        models=sorted({entry["model"] for entry in read_log(path("gateway.jsonl"))
                       if entry["event"] == "request"}))
    with open(path("session.json"), "w") as handle:
        json.dump(record, handle, indent=2)
        handle.write("\n")
    return record
