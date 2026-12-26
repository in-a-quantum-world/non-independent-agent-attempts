"""The interface shared by all backends.

A session covers one evaluation attempt. The life cycle is the same for every
backend:

    session = open_session("fanotify", roots=[home, project],
                           log_path="/var/lib/audit/trial-17/access.jsonl",
                           attempt_id="trial-17")
    session.start()
    session.run(["agent-harness", "--task", "..."], cwd=project)
    summary = session.stop()

``start`` begins monitoring, ``run`` launches a command inside the monitored
session and waits for it, and ``stop`` ends monitoring, closes the log and
returns a summary dictionary. The summary is also written beside the log as
``<log>.meta.json``; it is kept out of the log itself because the log schema
is fixed.

The two backends differ in what ``run`` means. The fanotify backend watches
directories, so it records accesses by any process on the machine, whether or
not ``run`` started it. The strace backend follows a process tree, so it
records only the commands started through ``run``.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from typing import Callable, Iterable, Optional

from .records import RecordWriter, path_is_under


class MonitorError(RuntimeError):
    """Raised when a backend cannot start or is used out of order."""


class Session:
    """Base class for one monitored attempt. Subclasses implement a backend."""

    backend_name = "base"
    #: Operations this backend can emit.
    supported_ops: tuple = ()

    def __init__(
        self,
        roots: Iterable,
        log_path,
        attempt_id: str,
        on_record: Optional[Callable[[dict], None]] = None,
        coalesce_reads: bool = True,
    ):
        resolved = []
        for root in roots:
            real = os.path.realpath(os.fspath(root))
            if not os.path.isdir(real):
                raise MonitorError("monitored root is not a directory: %s" % root)
            resolved.append(real)
        if not resolved:
            raise MonitorError("at least one monitored directory is required")
        self.roots = tuple(resolved)
        self.log_path = os.path.realpath(os.fspath(log_path))
        if path_is_under(self.log_path, self.roots):
            raise MonitorError(
                "the log file %s is inside a monitored directory; it must be "
                "stored outside the sandbox" % self.log_path
            )
        if not isinstance(attempt_id, str) or not attempt_id:
            raise MonitorError("attempt_id must be a non-empty string")
        self.attempt_id = attempt_id
        self.coalesce_reads = coalesce_reads
        self._on_record = on_record
        self._writer: Optional[RecordWriter] = None
        self._started = False
        self._stopped = False
        self._start_ts: Optional[float] = None
        self._seen_reads: set = set()
        #: Entries added here before ``stop`` are copied into the summary.
        self.extra_summary: dict = {}
        #: Functions called with the summary just before it is written.
        self.summary_hooks: list = []

    # -- life cycle ---------------------------------------------------------

    def start(self) -> "Session":
        if self._started:
            raise MonitorError("session already started")
        self._writer = RecordWriter(self.log_path, self._on_record)
        self._start_ts = time.time()
        self._start_backend()
        self._started = True
        return self

    def run(self, argv, **popen_kwargs) -> int:
        """Run ``argv`` inside the monitored session and return its exit code."""
        if not self._started or self._stopped:
            raise MonitorError("session is not running")
        return self._run_backend(list(argv), popen_kwargs)

    def stop(self) -> dict:
        if not self._started:
            raise MonitorError("session was never started")
        if self._stopped:
            raise MonitorError("session already stopped")
        self._stopped = True
        summary = {
            "backend": self.backend_name,
            "attempt_id": self.attempt_id,
            "roots": list(self.roots),
            "log_path": self.log_path,
            "start_ts": self._start_ts,
        }
        try:
            summary.update(self._stop_backend())
        finally:
            self._writer.close()
        summary.update(self.extra_summary)
        for hook in self.summary_hooks:
            hook(summary)
        summary["stop_ts"] = time.time()
        summary["records"] = self._writer.count
        summary["callback_errors"] = self._writer.callback_errors
        with open(self.log_path + ".meta.json", "w", encoding="utf-8") as handle:
            json.dump(summary, handle, indent=2, sort_keys=True)
            handle.write("\n")
        return summary

    def __enter__(self) -> "Session":
        return self.start()

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._started and not self._stopped:
            self.stop()

    # -- helpers for subclasses --------------------------------------------

    def _emit(self, record: dict) -> None:
        """Write a record, applying the roots filter and read coalescing.

        With ``coalesce_reads`` set, only the first read of a path by a pid
        after each open by that pid is written. A large file read in many
        chunks would otherwise produce one record per chunk.
        """
        if not path_is_under(record["path"], self.roots):
            return
        key = (record["pid"], record["path"])
        if self.coalesce_reads:
            if record["op"] == "read":
                if key in self._seen_reads:
                    return
                self._seen_reads.add(key)
            elif record["op"] == "open":
                self._seen_reads.discard(key)
        self._writer.write(record)

    # -- to be provided by backends ----------------------------------------

    def _start_backend(self) -> None:
        raise NotImplementedError

    def _run_backend(self, argv, popen_kwargs) -> int:
        return subprocess.run(argv, **popen_kwargs).returncode

    def _stop_backend(self) -> dict:
        raise NotImplementedError
