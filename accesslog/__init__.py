"""Operating-system level file access log for sandboxed evaluation attempts.

See ``MECHANISMS.md`` for the mechanisms considered and ``NOTES.md`` for the
state of the implementation and its known gaps.
"""

from .base import MonitorError, Session
from .fanotify_backend import FanotifySession, fanotify_available
from .provenance import (
    ProvenanceChecker,
    build_manifest,
    check_log,
    load_manifest,
    write_manifest,
)
from .records import FIELDS, OPS, make_record, read_log, validate_record
from .strace_backend import StraceSession, strace_available

BACKENDS = ("fanotify", "strace")


def open_session(backend, roots, log_path, attempt_id, **options) -> Session:
    """Create a session for the named backend. It is not started.

    ``backend`` is ``"fanotify"`` or ``"strace"``. ``options`` are passed to
    the backend class; see ``FanotifySession`` and ``StraceSession``.
    """
    if backend == "fanotify":
        return FanotifySession(roots, log_path, attempt_id, **options)
    if backend == "strace":
        return StraceSession(roots, log_path, attempt_id, **options)
    raise MonitorError("unknown backend %r; choose one of %r" % (backend, BACKENDS))


__all__ = [
    "BACKENDS", "FIELDS", "OPS", "FanotifySession", "MonitorError",
    "ProvenanceChecker", "Session", "StraceSession", "build_manifest",
    "check_log", "fanotify_available", "load_manifest", "make_record",
    "open_session", "read_log", "strace_available", "validate_record",
    "write_manifest",
]
