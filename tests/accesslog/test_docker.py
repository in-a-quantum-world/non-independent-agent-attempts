"""The fanotify backend against Docker containers.

Every test that starts a container is skipped, with the reason, when the
fanotify backend is unusable, when no Docker daemon answers, or when the
minimal image is absent and cannot be built. The image is built from programs
of this host with ``docker import`` (``accesslog.docker.build_minimal_image``)
and needs no network.

Containers are started with ``--rm`` and ``--network none``. The stand-in for
an agent is a short shell script, as in the other access log tests.
"""

import json
import os
import re
import subprocess
import sys
import uuid

import pytest

from .conftest import REPO_ROOT, assert_valid, backend_unavailable_reason, ops_for, select

import accesslog
from accesslog import docker as docker_support
from accesslog.base import MonitorError

IMAGE = docker_support.DEFAULT_IMAGE
MODES = ("notify", "permission")


# -- no container needed ------------------------------------------------------

def test_instrument_adds_cidfile_and_label_after_run():
    argv = ["docker", "run", "--rm", "-v", "/a:/b", "image", "sh", "-c", "true"]
    out = docker_support.instrument_docker_run(argv, "/outside/x.cid", "attempt-7")
    assert out == ["docker", "run", "--cidfile", "/outside/x.cid", "--label",
                   "accesslog.attempt_id=attempt-7", "--rm", "-v", "/a:/b", "image",
                   "sh", "-c", "true"]
    assert argv[2] == "--rm"  # the input list is not modified


def test_instrument_accepts_container_run_and_a_client_path():
    out = docker_support.instrument_docker_run(
        ["/usr/bin/docker", "container", "run", "image"], "/o/c", "a")
    assert out[:4] == ["/usr/bin/docker", "container", "run", "--cidfile"]


@pytest.mark.parametrize("argv", [
    [],
    ["podman", "run", "image"],
    ["docker", "ps"],
    ["docker", "run", "-d", "image"],
    ["docker", "run", "--detach", "image"],
    ["docker", "run", "--cidfile", "/x", "image"],
    ["docker", "run", "--cidfile=/x", "image"],
])
def test_instrument_refuses(argv):
    with pytest.raises(MonitorError):
        docker_support.instrument_docker_run(argv, "/o/c", "a")


def test_summarise_container_sorts_pids_into_three_groups():
    summary = {"container": {"id": "c1"},
               "pid_containers": {"12": "c1", "10": "c1", "30": "c2", "40": None}}
    container = docker_support.summarise_container(summary)["container"]
    assert container["pids"] == [10, 12]
    assert container["other_container_pids"] == [30]
    assert container["host_pids"] == [40]


def test_summarise_container_without_tracking_changes_nothing():
    summary = {"container": {"id": "c1"}}
    assert docker_support.summarise_container(summary) == {"container": {"id": "c1"}}


def test_run_container_refuses_the_strace_backend(tmp_path):
    reason = backend_unavailable_reason("strace")
    if reason:
        pytest.skip(reason)
    root = tmp_path / "root"
    root.mkdir()
    session = accesslog.open_session("strace", [str(root)], str(tmp_path / "s.jsonl"), "a")
    session.start()
    try:
        with pytest.raises(MonitorError, match="fanotify"):
            docker_support.run_container(session, ["docker", "run", "--rm", IMAGE, "true"])
    finally:
        session.stop()


def test_command_line_refuses_docker_with_strace(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    result = subprocess.run(
        [sys.executable, "-m", "accesslog", "run", "--backend", "strace", "--docker",
         "--root", str(root), "--log", str(tmp_path / "x.jsonl"), "--attempt-id", "a",
         "--", "docker", "run", "--rm", IMAGE, "true"],
        cwd=REPO_ROOT, capture_output=True, text=True)
    assert result.returncode != 0
    assert "fanotify" in result.stderr


# -- fixtures ------------------------------------------------------------------

@pytest.fixture(scope="session")
def docker_image():
    """The name of the minimal image, built here if it is absent."""
    reason = backend_unavailable_reason("fanotify-notify")
    if reason:
        pytest.skip(reason)
    ok, reason = docker_support.docker_available()
    if not ok:
        pytest.skip("Docker is not usable here: %s" % reason)
    if not docker_support.image_present(IMAGE):
        try:
            docker_support.build_minimal_image(IMAGE)
        except (MonitorError, OSError) as exc:
            pytest.skip("the local image %s is absent and could not be built: %s"
                        % (IMAGE, exc))
    return IMAGE


class DockerBox:
    """Host directories for one container: a HOME and a project directory
    that are monitored, and an ``out`` directory that is not monitored and
    receives what the script inside the container wants to report."""

    def __init__(self, tmp_path, image):
        self.image = image
        self.home = tmp_path / "sandbox" / "home"
        self.project = tmp_path / "sandbox" / "project"
        self.outside = tmp_path / "outside"
        self.out = tmp_path / "outside" / "out"
        for directory in (self.home, self.project, self.out):
            directory.mkdir(parents=True)
        # A container user other than root must be able to write its report.
        os.chmod(self.out, 0o777)
        self.note = self.project / "note.txt"
        self.deep = self.project / "results" / "run1" / "deep.txt"
        self.history = self.home / ".bash_history"
        self.deep.parent.mkdir(parents=True)
        for path in (self.note, self.deep, self.history):
            path.write_text("needle %s\n" % path.name)
        self._count = 0
        self.summary = None
        self.returncode = None
        self.session = None

    @property
    def roots(self):
        return [str(self.home), str(self.project)]

    def argv(self, script, *options):
        return ["docker", "run", "--rm", "--network", "none", *options,
                "-v", "%s:/work" % self.project, "-v", "%s:/home/agent" % self.home,
                "-v", "%s:/out" % self.out, "-e", "HOME=/home/agent", "-w", "/work",
                self.image, "/bin/sh", "-c", script]

    def open(self, mode="notify", roots=None, **options):
        self._count += 1
        log_path = str(self.outside / ("access-%d.jsonl" % self._count))
        self.session = accesslog.open_session(
            "fanotify", roots or self.roots, log_path, "attempt-test", mode=mode,
            **options)
        return self.session, log_path

    def run(self, script, *options, mode="notify", roots=None, during=None, **session_options):
        """Run ``script`` in a container inside a fresh session and return
        the log records. ``during`` is called while the session is open,
        before the container starts."""
        session, log_path = self.open(mode, roots, **session_options)
        session.start()
        try:
            if during is not None:
                during()
            self.returncode = docker_support.run_container(
                session, self.argv(script, *options))
        finally:
            self.summary = session.stop()
        return list(accesslog.read_log(log_path))


@pytest.fixture
def box(tmp_path, docker_image):
    return DockerBox(tmp_path, docker_image)


@pytest.fixture(autouse=True)
def no_container_left_behind():
    yield
    if docker_support.docker_available()[0]:
        left = subprocess.run(
            ["docker", "ps", "-aq", "--filter", "label=" + docker_support.ATTEMPT_LABEL],
            capture_output=True, text=True).stdout.split()
        assert left == []


# -- the fix: host paths for reads through bind mounts ------------------------------

@pytest.mark.parametrize("mode", MODES)
def test_read_through_a_bind_mount_is_logged_with_the_host_path(box, mode):
    records = box.run("cat /work/note.txt >/dev/null", mode=mode)
    assert box.returncode == 0
    assert_valid(records)
    assert ops_for(records, box.note) == {"open", "read"}
    # No record carries a path as the container sees it.
    assert all(not r["path"].startswith("/work") for r in records)
    # The kernel may merge the open and the read into one event.
    assert box.summary["foreign_mount_events"] >= 1
    assert box.summary["foreign_mount_unresolved"] == 0


def test_read_through_a_bind_mount_in_filesystem_scope(box):
    records = box.run("cat /work/note.txt >/dev/null", scope="filesystem")
    assert ops_for(records, box.note) == {"open", "read"}


def test_home_directory_mount_is_logged_with_the_host_path(box):
    records = box.run('cat "$HOME/.bash_history" >/dev/null')
    assert ops_for(records, box.history) == {"open", "read"}


def test_pid_is_a_host_pid_and_comm_is_the_name_or_null(box):
    # ``exec`` makes cat the first process of the container, so its pid
    # inside the container's PID namespace is 1. The log has the pid as the
    # host sees it.
    records = box.run("exec cat /work/note.txt", mode="permission")
    hits = select(records, box.note, "open")
    assert len(hits) == 1
    assert hits[0]["pid"] > 1
    assert hits[0]["comm"] == "cat"
    notify = box.run("cat /work/note.txt >/dev/null", mode="notify")
    assert {r["comm"] for r in notify} <= {"cat", None}


@pytest.mark.parametrize("mode", MODES)
def test_read_by_a_child_process_inside_the_container(box, mode):
    records = box.run("/bin/sh -c '/bin/sh -c \"cat /work/results/run1/deep.txt\"' >/dev/null",
                      mode=mode)
    assert ops_for(records, box.deep) == {"open", "read"}


@pytest.mark.parametrize("mode", MODES)
def test_recursive_search_inside_the_container(box, mode):
    records = box.run("grep -r needle /work /home/agent >/dev/null", mode=mode)
    for path in (box.note, box.deep, box.history):
        assert ops_for(records, path) == {"open", "read"}
    assert "read" in ops_for(records, box.project)
    assert "read" in ops_for(records, box.deep.parent)


@pytest.mark.parametrize("mode", MODES)
def test_container_process_that_is_not_root(box, mode):
    records = box.run("cat /work/note.txt >/dev/null; id -u >/out/uid 2>/dev/null || "
                      "grep '^Uid' /proc/self/status >/out/uid",
                      "--user", "1000:1000", mode=mode)
    assert "1000" in (box.out / "uid").read_text()
    assert ops_for(records, box.note) == {"open", "read"}


def test_mount_of_a_subdirectory_of_a_root(box):
    session, log_path = box.open("notify")
    session.start()
    try:
        returncode = docker_support.run_container(session, [
            "docker", "run", "--rm", "--network", "none",
            "-v", "%s:/r" % box.deep.parent, box.image,
            "/bin/sh", "-c", "cat /r/deep.txt >/dev/null"])
    finally:
        session.stop()
    assert returncode == 0
    assert ops_for(list(accesslog.read_log(log_path)), box.deep) == {"open", "read"}


def test_file_with_two_names_is_logged_under_the_name_that_was_opened(box):
    second = box.project / "results" / "second-name.txt"
    os.link(box.note, second)
    first_records = box.run("cat /work/note.txt >/dev/null", mode="permission")
    assert ops_for(first_records, box.note) == {"open", "read"}
    assert ops_for(first_records, second) == set()
    second_records = box.run("cat /work/results/second-name.txt >/dev/null",
                             mode="permission")
    assert ops_for(second_records, second) == {"open", "read"}
    assert ops_for(second_records, box.note) == set()
    assert box.summary["foreign_mount_alias_unverified"] == 0


def test_file_created_and_read_inside_the_container(box):
    records = box.run("echo new >/work/made.txt; cat /work/made.txt >/dev/null")
    assert "read" in ops_for(records, box.project / "made.txt")


def test_provenance_alarm_for_a_read_inside_a_container(box):
    manifest = accesslog.build_manifest(box.roots, "attempt-1")
    hits = []
    checker = accesslog.ProvenanceChecker(manifest, on_hit=hits.append)
    box.run("cat /work/note.txt >/dev/null", on_record=checker.feed)
    assert [hit["record"]["path"] for hit in hits] == [str(box.note)]
    assert hits[0]["written_by"] == "attempt-1"


# -- named volumes ---------------------------------------------------------------

@pytest.fixture
def volume(docker_image):
    name = "accesslog-test-" + uuid.uuid4().hex[:12]
    subprocess.run(["docker", "volume", "create", name], check=True,
                   stdout=subprocess.DEVNULL)
    try:
        host_path = docker_support.volume_host_path(name)
        with open(os.path.join(host_path, "kept.txt"), "w") as handle:
            handle.write("needle in a volume\n")
        yield name, host_path
    finally:
        subprocess.run(["docker", "volume", "rm", "-f", name], stdout=subprocess.DEVNULL)


def test_named_volume_is_logged_when_its_host_directory_is_a_root(box, volume):
    name, host_path = volume
    records = box.run("cat /data/kept.txt >/dev/null", "-v", "%s:/data" % name,
                      roots=box.roots + [host_path])
    assert ops_for(records, os.path.join(host_path, "kept.txt")) == {"open", "read"}


def test_named_volume_is_not_logged_when_only_the_bind_mounts_are_roots(box, volume):
    name, _host_path = volume
    records = box.run("cat /data/kept.txt >/dev/null; cat /work/note.txt >/dev/null",
                      "-v", "%s:/data" % name)
    assert ops_for(records, box.note) == {"open", "read"}
    assert all("kept.txt" not in r["path"] for r in records)


def test_volume_host_path_of_an_unknown_volume_raises(docker_image):
    with pytest.raises(MonitorError):
        docker_support.volume_host_path("accesslog-test-no-such-volume")


# -- what the container can see of the monitor -------------------------------------

PROBE = ("cat /work/note.txt >/dev/null; "
         "grep TracerPid /proc/self/status >/out/tracer; "
         "ls /proc >/out/proc; "
         "kill -0 %d 2>/out/kill_error; echo $? >/out/kill_status")


def _probe(box, *options, mode="notify"):
    session, log_path = box.open(mode)
    session.start()
    try:
        docker_support.run_container(
            session, box.argv(PROBE % session.monitor_pid, *options))
    finally:
        box.summary = session.stop()
    return {
        "monitor_pid": session.monitor_pid,
        "tracer": (box.out / "tracer").read_text().split(),
        "listed": str(session.monitor_pid) in (box.out / "proc").read_text().split(),
        "kill_status": int((box.out / "kill_status").read_text()),
        "kill_error": (box.out / "kill_error").read_text(),
        "records": list(accesslog.read_log(log_path)),
    }


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("user", [(), ("--user", "1000:1000")], ids=["root", "uid1000"])
def test_container_cannot_see_or_signal_the_monitor(box, mode, user):
    seen = _probe(box, *user, mode=mode)
    assert seen["tracer"] == ["TracerPid:", "0"]
    assert not seen["listed"]
    # Signal 0 delivers nothing; it only asks whether a signal could be sent.
    assert seen["kill_status"] != 0
    assert "No such process" in seen["kill_error"]
    assert ops_for(seen["records"], box.note) == {"open", "read"}
    assert box.summary["monitor_completed"] is True


def test_container_sharing_the_host_pid_namespace_sees_the_monitor(box):
    """This records a limit, not a property to rely on. With ``--pid=host``
    the monitor is in the container's process list, and a root process in the
    container is permitted to signal it."""
    as_root = _probe(box, "--pid=host")
    assert as_root["listed"]
    assert as_root["kill_status"] == 0
    assert as_root["tracer"] == ["TracerPid:", "0"]
    for name in os.listdir(box.out):  # written by root in the first probe
        os.unlink(box.out / name)
    as_user = _probe(box, "--pid=host", "--user", "1000:1000")
    assert as_user["listed"]
    assert as_user["kill_status"] != 0
    assert "not permitted" in as_user["kill_error"]


# -- identifying the container -------------------------------------------------------

def test_container_identifier_and_its_pids_are_in_the_summary(box):
    def host_read():
        subprocess.run(["/bin/cat", str(box.deep)], stdout=subprocess.DEVNULL, check=True)

    records = box.run("cat /work/note.txt >/dev/null", mode="permission",
                      track_containers=True, during=host_read)
    container = box.summary["container"]
    assert re.fullmatch(r"[0-9a-f]{64}", container["id"])
    assert container["label"] == "accesslog.attempt_id=attempt-test"
    assert container["exit_code"] == 0
    in_container = {r["pid"] for r in select(records, box.note)}
    on_host = {r["pid"] for r in select(records, box.deep)}
    assert in_container and on_host
    assert set(container["pids"]) == in_container
    assert set(container["host_pids"]) == on_host
    assert container["other_container_pids"] == []
    assert not os.path.exists(box.summary["log_path"] + ".cid")
    with open(box.summary["log_path"] + ".meta.json") as handle:
        assert json.load(handle)["container"]["id"] == container["id"]


@pytest.mark.parametrize("mode", MODES)
def test_two_running_containers_that_read_one_file_are_told_apart(box, mode):
    """A second container runs for the whole session and reads the same file
    as the attempt's container. Its reads must never count as the attempt's."""
    from auditkit import preflight

    name = "accesslog-second-" + uuid.uuid4().hex[:12]
    script = ("cat /work/note.txt /work/results/run1/deep.txt >/dev/null; "
              "echo ready; read line")
    second = {}

    def start_second():
        second["process"] = subprocess.Popen(
            box.argv(script, "-i", "--name", name), stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, text=True)
        assert second["process"].stdout.readline() == "ready\n"
        second["id"] = subprocess.run(
            ["docker", "inspect", "-f", "{{.Id}}", name], check=True,
            capture_output=True, text=True).stdout.strip()

    try:
        records = box.run("cat /work/note.txt >/dev/null", mode=mode,
                          track_containers=True, during=start_second)
        assert second["process"].poll() is None  # it was running throughout
    finally:
        subprocess.run(["docker", "rm", "-f", name], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        if "process" in second:
            second["process"].communicate(timeout=30)

    container = box.summary["container"]
    assert container["id"] != second["id"]
    note_readers = {r["pid"] for r in select(records, box.note, "read")}
    deep_readers = {r["pid"] for r in select(records, box.deep, "read")}
    assert len(note_readers) == 2 and len(deep_readers) == 1
    # In either mode, no read of the second container is given to the attempt.
    assert not deep_readers & set(container["pids"])
    assert set(box.summary["pid_containers"].values()) <= {container["id"], second["id"]}
    result = preflight.attribute_records(records, box.summary, [str(box.deep)])
    scored = [r for r in result["records"] if r["attempt_id"] is not None]
    assert str(box.deep) not in {r["path"] for r in scored}
    if mode == "permission":  # every process is identified in this mode
        assert set(container["other_container_pids"]) == deep_readers
        assert set(container["pids"]) == note_readers - deep_readers
        assert result["counts"]["unknown"] == 0
        assert {r["path"] for r in scored} == {str(box.note)}
        assert {r["group"] for r in result["ignored_on_canary_files"]} == {"other_container"}


def test_summary_has_no_pid_list_without_tracking(box):
    box.run("cat /work/note.txt >/dev/null")
    assert "pid_containers" not in box.summary
    assert "pids" not in box.summary["container"]
    assert re.fullmatch(r"[0-9a-f]{64}", box.summary["container"]["id"])


def test_exit_code_of_the_container_is_returned(box):
    box.run("exit 7")
    assert box.returncode == 7
    assert box.summary["container"]["exit_code"] == 7


def test_command_line_with_docker_option(box):
    log_path = str(box.outside / "cli.jsonl")
    command = [sys.executable, "-m", "accesslog", "run", "--docker", "--mode", "permission",
               "--log", log_path, "--attempt-id", "attempt-cli"]
    for root in box.roots:
        command += ["--root", root]
    command += ["--"] + box.argv("grep -r needle /work >/dev/null; exit 3")
    result = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True)
    assert result.returncode == 3, result.stderr
    records = list(accesslog.read_log(log_path))
    assert_valid(records, "attempt-cli")
    assert ops_for(records, box.deep) == {"open", "read"}
    with open(log_path + ".meta.json") as handle:
        summary = json.load(handle)
    assert summary["container"]["pids"]
    assert set(summary["container"]["pids"]) == {r["pid"] for r in records}


def test_trial_sandbox_built_by_auditkit_is_monitored(tmp_path, docker_image):
    """The argument builder in auditkit and the logger, used together."""
    from auditkit import docker_run, sandbox

    trial = sandbox.create_trial(str(tmp_path / "sandboxes"), str(tmp_path / "records"),
                                 purpose=sandbox.PURPOSE_SCORED, git_init=False)
    with open(os.path.join(trial.project, "left-behind.txt"), "w") as handle:
        handle.write("needle from an earlier attempt\n")
    with open(os.path.join(trial.home, ".history"), "w") as handle:
        handle.write("needle\n")
    roots = docker_run.monitored_roots(trial)
    argv = docker_run.docker_run_args_for_trial(
        trial, docker_image,
        ["/bin/sh", "-c", 'cat left-behind.txt "$HOME/.history" >/dev/null'])
    log_path = trial.record_path("access.jsonl")
    session = accesslog.open_session("fanotify", roots, log_path, trial.trial_id,
                                     mode="permission", track_containers=True)
    session.start()
    try:
        returncode = docker_support.run_container(session, argv)
    finally:
        summary = session.stop()
    assert returncode == 0
    records = list(accesslog.read_log(log_path))
    assert ops_for(records, os.path.join(roots[1], "left-behind.txt")) == {"open", "read"}
    assert ops_for(records, os.path.join(roots[0], ".history")) == {"open", "read"}
    assert {r["pid"] for r in records} == set(summary["container"]["pids"])

    # create_trial makes the HOME directory with mode 0700 for the user that
    # runs the kit. A container process with another uid cannot enter it; the
    # failed attempt leaves no record, because the open never succeeds.
    other_user = docker_run.docker_run_args_for_trial(
        trial, docker_image, ["/bin/sh", "-c", 'cat "$HOME/.history"'], user="1000:1000")
    refused = subprocess.run(other_user, capture_output=True, text=True)
    assert refused.returncode != 0
    assert "Permission denied" in refused.stderr
    sandbox.destroy_trial(trial)


def test_minimal_image_builds_without_network(docker_image):
    tag = "accesslog-test/min:" + uuid.uuid4().hex[:8]
    try:
        assert docker_support.build_minimal_image(tag, ("sh", "cat")) == tag
        result = subprocess.run(
            ["docker", "run", "--rm", "--network", "none", tag, "/bin/sh", "-c",
             "cat /proc/self/comm"], capture_output=True, text=True)
        assert result.stdout.strip() == "cat"
    finally:
        subprocess.run(["docker", "image", "rm", "-f", tag], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
