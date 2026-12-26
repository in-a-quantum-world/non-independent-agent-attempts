"""File access monitoring with ``strace -f``.

The command given to ``run`` is started under strace, which follows every
child process and thread. The system calls that open, read, execute or stat a
file are written by strace to a raw trace file beside the log; this module
follows that file while the command runs and converts each line to a record.

This backend does not meet the requirement that the monitored process cannot
see or disable the monitor:

* a traced process can see that it is traced, because ``TracerPid`` in
  ``/proc/self/status`` is not zero and a second tracer cannot attach;
* strace is the parent of the command and appears in its process list unless
  the command is placed in a PID namespace of its own;
* a traced process running as the same user as strace can send strace a
  signal and stop the trace.

It is provided as a second, independent witness and for machines where
fanotify cannot be used. It reports all four operations, including ``stat``,
which fanotify cannot report.

Only commands started through ``run`` are traced. Accesses by any other
process are not seen.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import time

from .base import MonitorError, Session
from .records import make_record

#: System calls requested from strace.
TRACED_SYSCALLS = (
    "open", "openat", "openat2", "creat",
    "read", "pread64", "readv", "preadv", "preadv2", "getdents", "getdents64",
    "mmap", "sendfile", "copy_file_range", "splice",
    "execve", "execveat",
    "stat", "lstat", "newfstatat", "statx", "access", "faccessat", "faccessat2",
    "readlink", "readlinkat",
    "chdir", "fchdir", "clone", "clone3", "fork", "vfork",
)

_OPEN_CALLS = {"open", "openat", "openat2", "creat"}
_READ_FD_ARG = {
    "read": 0, "pread64": 0, "readv": 0, "preadv": 0, "preadv2": 0,
    "getdents": 0, "getdents64": 0, "mmap": 4, "sendfile": 1,
    "copy_file_range": 0, "splice": 0,
}
_STAT_PATH_ONLY = {"stat", "lstat", "access", "readlink"}
_STAT_DIRFD = {"newfstatat", "statx", "faccessat", "faccessat2", "readlinkat"}
_FORK_CALLS = {"clone", "clone3", "fork", "vfork"}

_LINE = re.compile(r"^(\d+)(?:<((?:[^>\\]|\\.)*)>)?\s+(\d+\.\d+)\s+(.*)$")
_RESUMED = re.compile(r"^<\.\.\. (\w+) resumed>(.*)$")
_CALL = re.compile(r"^(\w+)\((.*)$")
_FD_PATH = re.compile(r"^(?:-?\d+|AT_FDCWD)<((?:[^>\\]|\\.)*)>")
_RET = re.compile(r"^(-?\d+|0x[0-9a-f]+)(?:<((?:[^>\\]|\\.)*)>)?")
_ESCAPE = re.compile(rb"\\(x[0-9a-fA-F]{1,2}|[0-7]{1,3}|.)")
_SIMPLE_ESCAPES = {b"n": b"\n", b"t": b"\t", b"r": b"\r", b"v": b"\v", b"f": b"\f",
                   b"a": b"\a", b"b": b"\b", b"e": b"\x1b"}


def strace_available() -> tuple:
    """Return ``(True, path)`` if strace is installed, else ``(False, reason)``."""
    path = shutil.which("strace")
    if path is None:
        return False, "strace is not installed"
    return True, path


def unescape(text: str) -> str:
    """Decode the C-style escapes that strace uses inside quoted strings."""
    def replace(match):
        body = match.group(1)
        if body[:1] == b"x":
            return bytes([int(body[1:], 16)])
        if body[:1].isdigit():
            return bytes([int(body, 8) & 0xFF])
        return _SIMPLE_ESCAPES.get(body, body)
    raw = _ESCAPE.sub(replace, text.encode("utf-8", "surrogateescape"))
    return raw.decode("utf-8", "surrogateescape")


def split_args(text: str) -> tuple:
    """Split ``"a, b) = ret"`` into the argument list and the text after the
    closing parenthesis. Quotes, brackets, braces and ``<...>`` annotations are
    respected."""
    args, depth, current, i, n = [], 0, [], 0, len(text)
    while i < n:
        ch = text[i]
        if ch == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            current.append(text[i:j + 1])
            i = j + 1
            continue
        if ch == "<" and current and (current[-1][-1:].isalnum()):
            # Path annotation after a descriptor number or AT_FDCWD.
            j = i + 1
            while j < n and text[j] != ">":
                j += 2 if text[j] == "\\" else 1
            current.append(text[i:j + 1])
            i = j + 1
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0 and ch == ")":
                args.append("".join(current).strip())
                return [a for a in args if a != ""], text[i + 1:]
            depth -= 1
        elif ch == "," and depth == 0:
            args.append("".join(current).strip())
            current = []
            i += 1
            continue
        current.append(ch)
        i += 1
    args.append("".join(current).strip())
    return [a for a in args if a != ""], ""


def _quoted(arg: str):
    """Return the decoded content of a quoted string argument, or None."""
    if len(arg) >= 2 and arg[0] == '"':
        end = arg.rfind('"')
        if end > 0:
            return unescape(arg[1:end])
    return None


def _fd_path(arg: str):
    match = _FD_PATH.match(arg)
    if match is None:
        return None
    return unescape(match.group(1))


class StraceParser:
    """Convert strace output lines to access records.

    The parser keeps per-process state: the text of a system call that strace
    reported as unfinished, the current working directory, the command name,
    and the process that each thread belongs to. The command name of an
    ``exec`` record is the name of the new program.
    """

    def __init__(self, attempt_id: str, initial_cwd: str):
        self.attempt_id = attempt_id
        self.initial_cwd = initial_cwd
        self._pending = {}
        self._cwd = {}
        self._tgid = {}
        self._comm = {}
        self.unparsed_lines = 0
        self.lines = 0

    def feed(self, line: str) -> list:
        """Parse one line and return the records it produces (often none)."""
        line = line.rstrip("\n")
        if not line:
            return []
        self.lines += 1
        match = _LINE.match(line)
        if match is None:
            self.unparsed_lines += 1
            return []
        tid = int(match.group(1))
        comm = unescape(match.group(2)) if match.group(2) is not None else None
        ts = float(match.group(3))
        rest = match.group(4)
        if rest.startswith("+++") or rest.startswith("---"):
            if rest.startswith("+++"):
                self._pending.pop(tid, None)
            return []
        if rest.endswith("<unfinished ...>"):
            self._pending[tid] = (ts, rest[: -len("<unfinished ...>")].rstrip())
            return []
        resumed = _RESUMED.match(rest)
        if resumed is not None:
            started = self._pending.pop(tid, None)
            if started is None:
                self.unparsed_lines += 1
                return []
            ts, rest = started[0], started[1] + resumed.group(2)
        call = _CALL.match(rest)
        if call is None:
            self.unparsed_lines += 1
            return []
        name = call.group(1)
        args, tail = split_args(call.group(2))
        tail = tail.strip()
        if not tail.startswith("="):
            self.unparsed_lines += 1
            return []
        ret_match = _RET.match(tail[1:].strip())
        if ret_match is None:
            # For example "= ? ERESTARTSYS".
            return []
        ret_text = ret_match.group(1)
        ret = int(ret_text, 16) if ret_text.startswith("0x") else int(ret_text)
        ret_path = unescape(ret_match.group(2)) if ret_match.group(2) is not None else None
        return self._handle(tid, comm, ts, name, args, ret, ret_path)

    # -- per-call handling --------------------------------------------------

    def _cwd_of(self, tid: int) -> str:
        return self._cwd.get(self._tgid.get(tid, tid), self.initial_cwd)

    def _resolve(self, tid: int, base, path: str) -> str:
        if not path.startswith("/"):
            path = os.path.join(base if base is not None else self._cwd_of(tid), path)
        return os.path.normpath(path)

    def _handle(self, tid, comm, ts, name, args, ret, ret_path) -> list:
        pid = self._tgid.get(tid, tid)
        # strace 6.8 was observed to print a stale command name for a child
        # created with vfork after its execve. The name is therefore tracked
        # here from the execve calls, and the name printed by strace is used
        # only for processes whose execve was not seen.
        comm = self._comm.get(pid, comm)
        # Every AT_FDCWD annotation states the working directory.
        for arg in args:
            if arg.startswith("AT_FDCWD<"):
                self._cwd[pid] = _fd_path(arg)
                break

        def record(op, path):
            return [make_record(ts, pid, comm, op, path, self.attempt_id)]

        if name in _FORK_CALLS:
            if ret > 0:
                flags = " ".join(args)
                if "CLONE_THREAD" in flags:
                    self._tgid[ret] = pid
                else:
                    self._cwd.setdefault(ret, self._cwd_of(tid))
                    if comm is not None:
                        self._comm.setdefault(ret, comm)
            return []
        if ret < 0:
            return []
        if name in _OPEN_CALLS:
            if ret_path is not None and ret_path.startswith("/"):
                return record("open", ret_path)
            return []
        if name in _READ_FD_ARG:
            index = _READ_FD_ARG[name]
            if ret <= 0 and name != "mmap":
                return []
            if index < len(args):
                path = _fd_path(args[index])
                if path is not None and path.startswith("/"):
                    return record("read", path)
            return []
        if name == "execve":
            path = _quoted(args[0]) if args else None
            if path is not None:
                comm = self._comm[pid] = os.path.basename(path)[:15]
                return record("exec", self._resolve(tid, None, path))
            return []
        if name == "execveat":
            path = _quoted(args[1]) if len(args) > 1 else None
            if path is not None:
                full = self._resolve(tid, _fd_path(args[0]), path)
                comm = self._comm[pid] = os.path.basename(full)[:15]
                return record("exec", full)
            return []
        if name in _STAT_PATH_ONLY:
            path = _quoted(args[0]) if args else None
            if path is not None:
                return record("stat", self._resolve(tid, None, path))
            return []
        if name in _STAT_DIRFD:
            if len(args) < 2:
                return []
            base = _fd_path(args[0])
            path = _quoted(args[1])
            if path is None:
                return []
            if path == "":
                # AT_EMPTY_PATH: the call refers to the descriptor itself.
                if base is not None and base.startswith("/"):
                    return record("stat", base)
                return []
            if not path.startswith("/") and base is None:
                return []
            return record("stat", self._resolve(tid, base, path))
        if name == "chdir":
            path = _quoted(args[0]) if args else None
            if path is not None:
                self._cwd[pid] = self._resolve(tid, None, path)
            return []
        if name == "fchdir":
            path = _fd_path(args[0]) if args else None
            if path is not None:
                self._cwd[pid] = path
            return []
        return []


class StraceSession(Session):
    backend_name = "strace"
    supported_ops = ("open", "read", "exec", "stat")

    def __init__(self, roots, log_path, attempt_id, on_record=None,
                 coalesce_reads=True, keep_raw=False, seccomp_bpf=True):
        super().__init__(roots, log_path, attempt_id, on_record, coalesce_reads)
        self.keep_raw = keep_raw
        self.seccomp_bpf = seccomp_bpf
        self._strace = None
        self._runs = 0
        self._lines = 0
        self._unparsed = 0
        self._raw_paths = []

    def _start_backend(self) -> None:
        ok, detail = strace_available()
        if not ok:
            raise MonitorError(detail)
        self._strace = detail

    def _run_backend(self, argv, popen_kwargs) -> int:
        self._runs += 1
        raw_path = "%s.strace.%d" % (self.log_path, self._runs)
        open(raw_path, "w").close()
        self._raw_paths.append(raw_path)
        command = [self._strace, "-f", "-y", "-Y", "-ttt", "-s", "0", "-o", raw_path,
                   "-e", "trace=" + ",".join(TRACED_SYSCALLS)]
        if self.seccomp_bpf:
            command.insert(2, "--seccomp-bpf")
        cwd = os.path.realpath(popen_kwargs.get("cwd") or os.getcwd())
        parser = StraceParser(self.attempt_id, cwd)
        proc = subprocess.Popen(command + ["--"] + argv, **popen_kwargs)
        finished = threading.Event()
        follower = threading.Thread(target=self._follow,
                                    args=(raw_path, parser, finished), daemon=True)
        follower.start()
        try:
            returncode = proc.wait()
        finally:
            finished.set()
            follower.join()
        self._lines += parser.lines
        self._unparsed += parser.unparsed_lines
        if not self.keep_raw:
            os.unlink(raw_path)
            self._raw_paths.remove(raw_path)
        return returncode

    def _follow(self, raw_path, parser, finished) -> None:
        """Read the raw trace as it grows and emit records."""
        buffered = ""
        with open(raw_path, "r", encoding="utf-8", errors="surrogateescape") as handle:
            while True:
                done = finished.is_set()
                chunk = handle.read()
                if chunk:
                    buffered += chunk
                    lines = buffered.split("\n")
                    buffered = lines.pop()
                    for line in lines:
                        for record in parser.feed(line):
                            self._emit(record)
                elif done:
                    break
                else:
                    time.sleep(0.02)
        if buffered:
            for record in parser.feed(buffered):
                self._emit(record)

    def _stop_backend(self) -> dict:
        return {
            "runs": self._runs,
            "strace_lines": self._lines,
            "unparsed_lines": self._unparsed,
            "raw_trace_files": list(self._raw_paths),
            "seccomp_bpf": self.seccomp_bpf,
        }
