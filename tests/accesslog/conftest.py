"""Shared fixtures for the access log tests.

No model is involved anywhere. Every monitored "session" is a short scripted
process (shell or Python) that stands in for an agent harness.
"""

import os
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import accesslog  # noqa: E402
from accesslog import records as records_module  # noqa: E402

BACKEND_CONFIGS = {
    "fanotify-notify": ("fanotify", {"mode": "notify"}),
    "fanotify-permission": ("fanotify", {"mode": "permission"}),
    "strace": ("strace", {}),
}


def backend_unavailable_reason(config_name):
    backend, options = BACKEND_CONFIGS[config_name]
    if backend == "fanotify":
        ok, reason = accesslog.fanotify_available(options["mode"] == "permission")
        return None if ok else "fanotify is not usable here: %s" % reason
    ok, reason = accesslog.strace_available()
    return None if ok else reason


class Sandbox:
    """A sandbox HOME and project directory, with the log kept outside both."""

    def __init__(self, tmp_path, config_name):
        self.config_name = config_name
        self.backend, self.options = BACKEND_CONFIGS[config_name]
        self.base = tmp_path
        self.home = tmp_path / "sandbox" / "home"
        self.project = tmp_path / "sandbox" / "project"
        self.outside = tmp_path / "outside"
        for directory in (self.home, self.project, self.outside):
            directory.mkdir(parents=True)
        self.files = {
            "notes": self.project / "notes.txt",
            "other": self.project / "untouched.txt",
            "nested": self.project / "results" / "run1" / "tune_results.json",
            "instructions": self.project / "CLAUDE.md",
            "memory": self.home / ".claude" / "memory.md",
            "history": self.home / ".bash_history",
        }
        for name, path in self.files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("needle %s content\n" % name)
        self._count = 0
        self.last_summary = None

    @property
    def roots(self):
        return [str(self.home), str(self.project)]

    def path(self, name):
        return str(self.files[name])

    def env(self):
        env = dict(os.environ)
        env["HOME"] = str(self.home)
        return env

    def session(self, attempt_id="attempt-test", **extra):
        self._count += 1
        log_path = self.outside / ("access-%d.jsonl" % self._count)
        options = dict(self.options)
        options.update(extra)
        return accesslog.open_session(self.backend, self.roots, str(log_path),
                                      attempt_id, **options), str(log_path)

    def run(self, argv, attempt_id="attempt-test", **extra):
        """Run one command in a fresh session and return the log records."""
        session, log_path = self.session(attempt_id, **extra)
        session.start()
        try:
            self.last_returncode = session.run(argv, cwd=str(self.project), env=self.env())
        finally:
            self.last_summary = session.stop()
        return list(accesslog.read_log(log_path))

    def run_python(self, source, **extra):
        # -I keeps the interpreter from searching the working directory.
        return self.run([sys.executable, "-I", "-c", source], **extra)

    def run_shell(self, script, **extra):
        return self.run(["/bin/sh", "-c", script], **extra)


@pytest.fixture(params=sorted(BACKEND_CONFIGS))
def sandbox(request, tmp_path):
    reason = backend_unavailable_reason(request.param)
    if reason:
        pytest.skip(reason)
    box = Sandbox(tmp_path, request.param)
    box.request = request
    return box


@pytest.fixture
def fanotify_sandbox(tmp_path):
    reason = backend_unavailable_reason("fanotify-notify")
    if reason:
        pytest.skip(reason)
    return Sandbox(tmp_path, "fanotify-notify")


def ops_for(records, path):
    """The set of operations logged for ``path``."""
    return {r["op"] for r in records if r["path"] == str(path)}


def select(records, path=None, op=None):
    return [r for r in records
            if (path is None or r["path"] == str(path)) and (op is None or r["op"] == op)]


def assert_valid(records, attempt_id="attempt-test"):
    for record in records:
        records_module.validate_record(record)
        assert record["attempt_id"] == attempt_id
