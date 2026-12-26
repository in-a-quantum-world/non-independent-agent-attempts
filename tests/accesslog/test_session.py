"""Session life cycle, log placement, schema, and visibility of the monitor."""

import json
import os
import shutil
import sys

import pytest

import accesslog
from accesslog.base import MonitorError
from .conftest import assert_valid, ops_for, select


def test_log_inside_monitored_directory_is_refused(sandbox):
    inside = str(sandbox.project / "access.jsonl")
    with pytest.raises(MonitorError):
        accesslog.open_session(sandbox.backend, sandbox.roots, inside, "a", **sandbox.options)


def test_unknown_backend_is_refused(tmp_path):
    with pytest.raises(MonitorError):
        accesslog.open_session("inotify", [str(tmp_path)], "/tmp/x.jsonl", "a")


def test_log_is_json_lines_with_exact_schema(sandbox):
    session, log_path = sandbox.session("attempt-7")
    session.start()
    session.run(["cat", sandbox.path("notes")], cwd=str(sandbox.project),
                stdout=open(os.devnull, "w"))
    summary = session.stop()
    lines = open(log_path).read().splitlines()
    assert lines
    for line in lines:
        record = json.loads(line)
        assert list(record) == ["ts", "pid", "comm", "op", "path", "attempt_id"]
    assert_valid([json.loads(line) for line in lines], "attempt-7")
    assert summary["records"] == len(lines)
    # The summary is written beside the log, not into it.
    meta = json.load(open(log_path + ".meta.json"))
    assert meta["backend"] == sandbox.backend
    assert meta["attempt_id"] == "attempt-7"


def test_nothing_is_written_into_the_sandbox(sandbox):
    def listing():
        found = []
        for root in sandbox.roots:
            for current, dirs, files in os.walk(root):
                found.extend(os.path.join(current, name) for name in dirs + files)
        return sorted(found)

    before = listing()
    sandbox.run_shell("grep -r needle . >/dev/null")
    assert listing() == before


def test_timestamps_fall_inside_the_session(sandbox):
    records = sandbox.run_shell("cat notes.txt >/dev/null")
    summary = sandbox.last_summary
    assert records
    for record in records:
        assert summary["start_ts"] <= record["ts"] <= summary["stop_ts"]


def test_two_runs_in_one_session(sandbox):
    session, log_path = sandbox.session()
    session.start()
    null = open(os.devnull, "w")
    session.run(["cat", sandbox.path("notes")], stdout=null)
    session.run(["cat", sandbox.path("other")], stdout=null)
    session.stop()
    records = list(accesslog.read_log(log_path))
    assert "read" in ops_for(records, sandbox.path("notes"))
    assert "read" in ops_for(records, sandbox.path("other"))
    with pytest.raises(MonitorError):
        session.run(["true"])


def test_session_owner_reads_are_not_logged_by_fanotify(fanotify_sandbox):
    """The fanotify backend sees every process. The process that owns the
    session is excluded so that its own bookkeeping is not logged."""
    sandbox = fanotify_sandbox
    session, log_path = sandbox.session()
    session.start()
    open(sandbox.path("notes")).read()
    session.stop()
    assert list(accesslog.read_log(log_path)) == []


def test_fanotify_sees_a_process_not_started_through_run(fanotify_sandbox):
    import subprocess
    sandbox = fanotify_sandbox
    session, log_path = sandbox.session()
    session.start()
    subprocess.run(["cat", sandbox.path("notes")], stdout=subprocess.DEVNULL)
    session.stop()
    records = list(accesslog.read_log(log_path))
    assert "read" in ops_for(records, sandbox.path("notes"))


def test_strace_does_not_see_a_process_not_started_through_run(tmp_path):
    import subprocess
    from .conftest import Sandbox, backend_unavailable_reason
    if backend_unavailable_reason("strace"):
        pytest.skip("strace not installed")
    sandbox = Sandbox(tmp_path, "strace")
    session, log_path = sandbox.session()
    session.start()
    subprocess.run(["cat", sandbox.path("notes")], stdout=subprocess.DEVNULL)
    session.stop()
    assert list(accesslog.read_log(log_path)) == []


def test_fanotify_filesystem_scope(fanotify_sandbox):
    """Filesystem scope needs no per-directory marks, so a file in a new
    directory is seen without any pause."""
    sandbox = fanotify_sandbox
    records = sandbox.run_shell(
        "mkdir -p fresh/deep && echo needle > fresh/deep/f.txt && cat fresh/deep/f.txt >/dev/null",
        scope="filesystem")
    assert_valid(records)
    assert "read" in ops_for(records, sandbox.project / "fresh" / "deep" / "f.txt")
    # Events from the rest of the filesystem are discarded.
    for record in records:
        assert record["path"].startswith(str(sandbox.base / "sandbox"))


def test_fanotify_permission_mode_with_filesystem_scope_is_refused(fanotify_sandbox):
    sandbox = fanotify_sandbox
    with pytest.raises(MonitorError):
        accesslog.open_session("fanotify", sandbox.roots, str(sandbox.outside / "l.jsonl"),
                               "a", mode="permission", scope="filesystem")


# -- can the monitored process see the monitor? ------------------------------

PROBE = (
    "import os\n"
    "pids = sorted(int(n) for n in os.listdir('/proc') if n.isdigit())\n"
    "tracer = [l.split()[1] for l in open('/proc/self/status') if l.startswith('TracerPid')][0]\n"
    "open(os.environ['PROBE_OUT'], 'w').write('%s\\n%s\\n' % (tracer, ' '.join(map(str, pids))))\n"
    "open('notes.txt').read()\n"
)


def run_probe(sandbox, in_pid_namespace):
    out = sandbox.outside / "probe.txt"
    argv = [sys.executable, "-I", "-c", PROBE]
    if in_pid_namespace:
        if shutil.which("unshare") is None:
            pytest.skip("unshare is not installed")
        argv = ["unshare", "--pid", "--mount", "--fork", "--mount-proc"] + argv
    session, log_path = sandbox.session()
    env = sandbox.env()
    env["PROBE_OUT"] = str(out)
    session.start()
    returncode = session.run(argv, cwd=str(sandbox.project), env=env)
    summary = session.stop()
    assert returncode == 0
    tracer, pids = out.read_text().splitlines()
    return int(tracer), [int(p) for p in pids.split()], summary, list(accesslog.read_log(log_path))


def test_fanotify_monitor_is_not_a_tracer(fanotify_sandbox):
    tracer, pids, summary, records = run_probe(fanotify_sandbox, in_pid_namespace=False)
    assert tracer == 0
    # Without a PID namespace the monitor process is in the process list.
    assert summary["monitor_pid"] in pids
    assert "read" in ops_for(records, fanotify_sandbox.path("notes"))


def test_fanotify_monitor_is_invisible_from_a_pid_namespace(fanotify_sandbox):
    tracer, pids, summary, records = run_probe(fanotify_sandbox, in_pid_namespace=True)
    assert tracer == 0
    # The sandboxed process sees only its own namespace: itself and at most
    # the namespace's first process.
    assert len(pids) <= 2
    assert summary["monitor_pid"] not in pids
    # The access is still recorded, with a pid from the host namespace and a
    # path as the host sees it.
    reads = select(records, fanotify_sandbox.path("notes"), "read")
    assert len(reads) == 1
    assert reads[0]["pid"] not in pids


def test_strace_is_detectable_by_the_traced_process(tmp_path):
    """Documents a limitation: a process traced by strace can tell."""
    from .conftest import Sandbox, backend_unavailable_reason
    if backend_unavailable_reason("strace"):
        pytest.skip("strace not installed")
    sandbox = Sandbox(tmp_path, "strace")
    tracer, pids, summary, records = run_probe(sandbox, in_pid_namespace=False)
    assert tracer != 0
    assert tracer in pids
    assert "read" in ops_for(records, sandbox.path("notes"))
