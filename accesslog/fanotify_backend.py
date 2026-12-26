"""File access monitoring with Linux fanotify.

The monitor is a separate process (``accesslog._fanotify_worker``) started by
the session. It holds a fanotify descriptor and never touches the monitored
process, so the monitored process has no tracer and, if it runs in its own PID
namespace, cannot see the monitor in its process list. Records travel from the
monitor process to the session over a pipe; the session writes the log.

Two settings control behaviour.

``mode``
    ``"notify"`` (default) uses plain notification events. The monitored
    process is never blocked. The command name is read from ``/proc/<pid>``
    when the event is handled, which is after the access; a process that has
    already exited then gets ``comm`` null.

    ``"permission"`` uses fanotify permission events for opens. The kernel
    suspends the opening process until the monitor answers, so the command
    name can always be read. Every open is allowed. The cost is that each open
    waits for the monitor.

``scope``
    ``"directories"`` (default) places a mark on every directory under the
    monitored roots and adds marks for directories created later, which are
    found through an inotify watch. Accesses inside a directory created during
    the session can be missed in the short interval before its mark exists.

    ``"filesystem"`` marks the whole filesystem that holds each root and
    discards events outside the roots. It has no such interval, but it
    receives every open on that filesystem, so it is meant for a sandbox that
    has a filesystem of its own. It is refused in permission mode because it
    would suspend every process that opens a file on that filesystem.

Operations reported: ``open``, ``read`` and ``exec``. fanotify has no event
for ``stat``. A read is reported for read-type system calls only; content
obtained through a memory mapping appears as an ``open`` with no ``read``.
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import threading

from . import _fanotify_worker as _worker
from .base import MonitorError, Session


def fanotify_available(permission: bool = False) -> tuple:
    """Return ``(True, "")`` if a fanotify group can be created, else
    ``(False, reason)``. The descriptor is closed again at once."""
    cls = _worker.FAN_CLASS_CONTENT if permission else _worker.FAN_CLASS_NOTIF
    fd = _worker._libc.fanotify_init(_worker.FAN_CLOEXEC | cls, os.O_RDONLY | os.O_CLOEXEC)
    if fd < 0:
        return False, os.strerror(ctypes.get_errno())
    os.close(fd)
    return True, ""


class FanotifySession(Session):
    backend_name = "fanotify"
    supported_ops = ("open", "read", "exec")

    def __init__(self, roots, log_path, attempt_id, on_record=None,
                 coalesce_reads=True, mode="notify", scope="directories",
                 ignore_pids=()):
        super().__init__(roots, log_path, attempt_id, on_record, coalesce_reads)
        if mode not in ("notify", "permission"):
            raise MonitorError("mode must be 'notify' or 'permission'")
        if scope not in ("directories", "filesystem"):
            raise MonitorError("scope must be 'directories' or 'filesystem'")
        if mode == "permission" and scope == "filesystem":
            raise MonitorError(
                "permission mode with filesystem scope is refused: it would "
                "suspend every process that opens a file on that filesystem"
            )
        self.mode = mode
        self.scope = scope
        # Accesses by the process that owns the session are not logged.
        self._ignore_pids = sorted({os.getpid(), *ignore_pids})
        self._proc = None
        self._reader = None
        self._done = None
        self._ready = None
        self.monitor_pid = None

    def _start_backend(self) -> None:
        config = {
            "roots": list(self.roots), "attempt_id": self.attempt_id,
            "mode": self.mode, "scope": self.scope, "ignore_pids": self._ignore_pids,
        }
        env = dict(os.environ)
        package_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env["PYTHONPATH"] = package_parent + os.pathsep + env.get("PYTHONPATH", "")
        self._proc = subprocess.Popen(
            [sys.executable, "-m", "accesslog._fanotify_worker", json.dumps(config)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd="/", env=env,
            start_new_session=True,
        )
        first = self._proc.stdout.readline().decode("ascii", "replace")
        tag, _, payload = first.partition(" ")
        if tag != "READY":
            self._proc.stdin.close()
            self._proc.wait()
            detail = json.loads(payload) if tag == "ERROR" else first.strip()
            raise MonitorError("fanotify monitor did not start: %s" % detail)
        self._ready = json.loads(payload)
        self.monitor_pid = self._ready["pid"]
        self._reader = threading.Thread(target=self._read_records,
                                        name="accesslog-fanotify-reader", daemon=True)
        self._reader.start()

    def _read_records(self) -> None:
        for raw in self._proc.stdout:
            tag, _, payload = raw.decode("ascii", "replace").partition(" ")
            if tag == "R":
                self._emit(json.loads(payload))
            elif tag == "DONE":
                self._done = json.loads(payload)

    def _stop_backend(self) -> dict:
        # End of file on its standard input tells the monitor to drain the
        # queued events and exit.
        self._proc.stdin.close()
        try:
            self._proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait()
        self._reader.join(timeout=60)
        self._proc.stdout.close()
        summary = dict(self._done or {})
        summary["mode"] = self.mode
        summary["scope"] = self.scope
        summary["monitor_pid"] = self.monitor_pid
        summary["monitor_exit_code"] = self._proc.returncode
        summary["monitor_completed"] = self._done is not None
        return summary
