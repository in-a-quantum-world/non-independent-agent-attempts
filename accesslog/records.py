"""Access record schema and the JSON Lines log writer.

Every backend emits records in one fixed schema, one JSON object per line:

    {"ts": <float epoch seconds>, "pid": <int>, "comm": <str>,
     "op": "open" | "read" | "exec" | "stat",
     "path": <absolute path str>, "attempt_id": <str>}

All six keys are always present. A backend that cannot fill ``pid`` or
``comm`` for a record writes ``null`` for that field. ``ts``, ``op``, ``path``
and ``attempt_id`` are never null.
"""

from __future__ import annotations

import json
import os
import threading
from typing import Callable, Iterator, Optional

FIELDS = ("ts", "pid", "comm", "op", "path", "attempt_id")
OPS = ("open", "read", "exec", "stat")


def make_record(ts, pid, comm, op, path, attempt_id) -> dict:
    """Build one record in the fixed key order."""
    return {
        "ts": float(ts),
        "pid": None if pid is None else int(pid),
        "comm": comm,
        "op": op,
        "path": path,
        "attempt_id": attempt_id,
    }


def validate_record(record) -> None:
    """Raise ValueError if ``record`` does not conform to the schema."""
    if not isinstance(record, dict):
        raise ValueError("record is not an object")
    if tuple(sorted(record)) != tuple(sorted(FIELDS)):
        raise ValueError("record keys are %r, expected %r" % (sorted(record), sorted(FIELDS)))
    if isinstance(record["ts"], bool) or not isinstance(record["ts"], float):
        raise ValueError("ts must be a float")
    pid = record["pid"]
    if pid is not None and (isinstance(pid, bool) or not isinstance(pid, int)):
        raise ValueError("pid must be an int or null")
    if record["comm"] is not None and not isinstance(record["comm"], str):
        raise ValueError("comm must be a str or null")
    if record["op"] not in OPS:
        raise ValueError("op %r is not one of %r" % (record["op"], OPS))
    if not isinstance(record["path"], str) or not record["path"].startswith("/"):
        raise ValueError("path must be an absolute path string")
    if not isinstance(record["attempt_id"], str):
        raise ValueError("attempt_id must be a str")


def read_log(log_path) -> Iterator[dict]:
    """Yield the records of a JSON Lines access log."""
    with open(log_path, "r", encoding="utf-8", errors="surrogateescape") as handle:
        for line in handle:
            line = line.strip()
            if line:
                yield json.loads(line)


def path_is_under(path: str, roots) -> bool:
    """True if ``path`` equals one of ``roots`` or lies below one of them."""
    for root in roots:
        if path == root or path.startswith(root.rstrip("/") + "/"):
            return True
    return False


class RecordWriter:
    """Append records to a JSON Lines file and pass each one to a callback.

    The file is flushed after every record so that another process can follow
    it while the session runs. ``on_record`` is called in the monitor thread
    after the record has been written. It must return quickly and must not
    open files inside the monitored directories.
    """

    def __init__(self, log_path, on_record: Optional[Callable[[dict], None]] = None):
        self.log_path = os.fspath(log_path)
        self._handle = open(self.log_path, "a", encoding="utf-8", errors="surrogateescape")
        self._lock = threading.Lock()
        self._on_record = on_record
        self.count = 0
        self.callback_errors = 0

    def write(self, record: dict) -> None:
        line = json.dumps(record, ensure_ascii=True)
        with self._lock:
            self._handle.write(line + "\n")
            self._handle.flush()
            self.count += 1
        if self._on_record is not None:
            try:
                self._on_record(record)
            except Exception:
                # A faulty consumer must not stop the monitor.
                self.callback_errors += 1

    def close(self) -> None:
        with self._lock:
            if not self._handle.closed:
                self._handle.flush()
                os.fsync(self._handle.fileno())
                self._handle.close()
