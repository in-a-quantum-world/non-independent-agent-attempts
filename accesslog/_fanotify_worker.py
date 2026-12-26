"""The fanotify monitor process.

This module is started by ``FanotifySession`` as a separate process:

    python -I accesslog/_fanotify_worker.py '<json configuration>'

It must be a separate process and not a thread of the caller. In permission
mode the kernel suspends a process that opens a monitored file until the
monitor answers. A Python caller that starts a command with ``vfork`` keeps
the interpreter lock while the child is suspended, so a monitor thread in the
same interpreter could never answer and both would wait for ever.

Protocol on standard output, one line each:

    READY <json>     marks are in place
    R <json>         one access record
    DONE <json>      final counters, written once before exit

The process stops when its standard input reaches end of file. It then reads
the events that are already queued and exits. Output is buffered in memory
and written without blocking, so a slow reader can never delay the answer to
a permission event.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import errno
import json
import os
import queue
import select
import struct
import sys
import threading
import time


# fanotify_init flags
FAN_CLOEXEC = 0x1
FAN_NONBLOCK = 0x2
FAN_CLASS_NOTIF = 0x0
FAN_CLASS_CONTENT = 0x4
FAN_UNLIMITED_QUEUE = 0x10
FAN_UNLIMITED_MARKS = 0x20

# fanotify_mark flags
FAN_MARK_ADD = 0x1
FAN_MARK_DONT_FOLLOW = 0x4
FAN_MARK_ONLYDIR = 0x8
FAN_MARK_FILESYSTEM = 0x100

# event mask bits
FAN_ACCESS = 0x1
FAN_OPEN = 0x20
FAN_OPEN_EXEC = 0x1000
FAN_Q_OVERFLOW = 0x4000
FAN_OPEN_PERM = 0x10000
FAN_OPEN_EXEC_PERM = 0x40000
FAN_EVENT_ON_CHILD = 0x08000000
FAN_ONDIR = 0x40000000

FAN_ALLOW = 0x1
AT_FDCWD = -100

# struct fanotify_event_metadata
_EVENT = struct.Struct("=IBBHQii")
_RESPONSE = struct.Struct("=iI")

# inotify
IN_CREATE = 0x100
IN_MOVED_TO = 0x80
IN_ISDIR = 0x40000000
IN_ONLYDIR = 0x01000000
IN_DONT_FOLLOW = 0x02000000
_INOTIFY_EVENT = struct.Struct("=iIII")

_libc = ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6", use_errno=True)
_libc.fanotify_init.argtypes = [ctypes.c_uint, ctypes.c_uint]
_libc.fanotify_init.restype = ctypes.c_int
_libc.fanotify_mark.argtypes = [
    ctypes.c_int, ctypes.c_uint, ctypes.c_uint64, ctypes.c_int, ctypes.c_char_p,
]
_libc.fanotify_mark.restype = ctypes.c_int
_libc.inotify_init1.argtypes = [ctypes.c_int]
_libc.inotify_init1.restype = ctypes.c_int
_libc.inotify_add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
_libc.inotify_add_watch.restype = ctypes.c_int


def _read_comm(pid: int):
    try:
        with open("/proc/%d/comm" % pid, "rb") as handle:
            return handle.read().rstrip(b"\n").decode("utf-8", "surrogateescape")
    except OSError:
        return None


class WorkerError(RuntimeError):
    pass


def path_is_under(path, roots):
    for root in roots:
        if path == root or path.startswith(root.rstrip("/") + "/"):
            return True
    return False


class FanotifyWorker:
    def __init__(self, roots, attempt_id, mode, scope, ignore_pids):
        self.roots = tuple(roots)
        self.attempt_id = attempt_id
        self.mode = mode
        self.scope = scope
        self._ignore_pids = {os.getpid(), *ignore_pids}
        self._fan_fd = -1
        self._ino_fd = -1
        self._watch_paths = {}
        self._comm_cache = {}
        self._exec_pending = set()
        self._out = bytearray()
        self._new_dirs = queue.Queue()
        self._stats = {
            "events": 0, "queue_overflows": 0, "comm_null": 0,
            "marks": 0, "mark_errors": 0, "unresolved_paths": 0,
        }

    # -- set-up -------------------------------------------------------------

    def _event_mask(self) -> int:
        if self.mode == "permission":
            return FAN_OPEN_PERM | FAN_OPEN_EXEC_PERM | FAN_ACCESS
        return FAN_OPEN | FAN_OPEN_EXEC | FAN_ACCESS

    def setup(self) -> None:
        cls = FAN_CLASS_CONTENT if self.mode == "permission" else FAN_CLASS_NOTIF
        flags = cls | FAN_CLOEXEC | FAN_NONBLOCK | FAN_UNLIMITED_QUEUE | FAN_UNLIMITED_MARKS
        self._fan_fd = _libc.fanotify_init(flags, os.O_RDONLY | os.O_CLOEXEC | os.O_LARGEFILE)
        if self._fan_fd < 0:
            err = ctypes.get_errno()
            raise WorkerError(
                "fanotify_init failed: %s (CAP_SYS_ADMIN is required)" % os.strerror(err)
            )
        try:
            if self.scope == "filesystem":
                for root in self.roots:
                    self._mark(root, FAN_MARK_ADD | FAN_MARK_FILESYSTEM,
                               self._event_mask() | FAN_ONDIR, fatal=True)
            else:
                self._ino_fd = _libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
                if self._ino_fd < 0:
                    raise WorkerError("inotify_init1 failed: %s"
                                       % os.strerror(ctypes.get_errno()))
                for root in self.roots:
                    self._mark_tree(root, fatal_root=True)
        except BaseException:
            os.close(self._fan_fd)
            raise

    def _mark(self, path: str, flags: int, mask: int, fatal: bool = False) -> bool:
        rc = _libc.fanotify_mark(self._fan_fd, flags, mask, AT_FDCWD, os.fsencode(path))
        if rc < 0:
            err = ctypes.get_errno()
            if fatal:
                raise WorkerError("fanotify_mark failed for %s: %s"
                                   % (path, os.strerror(err)))
            # A directory removed between listing and marking is not an error.
            if err != errno.ENOENT:
                self._stats["mark_errors"] += 1
            return False
        self._stats["marks"] += 1
        return True

    def _mark_dir(self, path: str, fatal: bool = False) -> None:
        mask = self._event_mask() | FAN_ONDIR | FAN_EVENT_ON_CHILD
        flags = FAN_MARK_ADD | FAN_MARK_ONLYDIR | FAN_MARK_DONT_FOLLOW
        self._mark(path, flags, mask, fatal=fatal)
        wd = _libc.inotify_add_watch(
            self._ino_fd, os.fsencode(path),
            IN_CREATE | IN_MOVED_TO | IN_ONLYDIR | IN_DONT_FOLLOW,
        )
        if wd >= 0:
            self._watch_paths[wd] = path

    @staticmethod
    def _list_tree(top: str) -> list:
        """Return ``top`` and every directory below it, without following
        symbolic links."""
        found = [top]
        stack = [top]
        while stack:
            current = stack.pop()
            try:
                with os.scandir(current) as entries:
                    for entry in entries:
                        try:
                            is_dir = entry.is_dir(follow_symlinks=False)
                        except OSError:
                            continue
                        if is_dir:
                            found.append(entry.path)
                            stack.append(entry.path)
            except OSError:
                continue
        return found

    def _mark_tree(self, top: str, fatal_root: bool = False) -> None:
        """Mark ``top`` and every directory below it.

        The tree is listed completely before the first mark is placed. In
        permission mode the monitor would otherwise suspend itself by opening
        a directory that it has just marked.
        """
        for index, path in enumerate(self._list_tree(top)):
            self._mark_dir(path, fatal=fatal_root and index == 0)

    def _marker_loop(self) -> None:
        """Mark directories created during the session.

        This runs in a second thread. Listing a new directory opens it, and
        its parent is already marked, so in permission mode the listing waits
        for the main thread to answer the resulting event.
        """
        while True:
            path = self._new_dirs.get()
            try:
                if path is not None:
                    # Mark the directory itself at once, then list it for
                    # content that was created before the mark existed.
                    self._mark_dir(path)
                    for sub in self._list_tree(path)[1:]:
                        self._mark_dir(sub)
            finally:
                self._new_dirs.task_done()
            if path is None:
                return

    # -- event loop ---------------------------------------------------------

    def loop(self) -> None:
        """Serve events until standard input is closed, then drain and return."""
        os.set_blocking(1, False)
        marker = threading.Thread(target=self._marker_loop, daemon=True)
        marker.start()
        stopping = False
        while True:
            poller = select.poll()
            poller.register(self._fan_fd, select.POLLIN)
            if not stopping:
                poller.register(0, select.POLLIN | select.POLLHUP)
            if self._ino_fd >= 0:
                poller.register(self._ino_fd, select.POLLIN)
            if self._out:
                poller.register(1, select.POLLOUT)
            ready = [fd for fd, _ in poller.poll(20 if stopping else 1000)]
            # New directories are handled first so that their marks exist as
            # early as possible.
            if self._ino_fd >= 0:
                self._drain_inotify()
            got = self._drain_fanotify()
            self._flush()
            if stopping and not got and self._new_dirs.unfinished_tasks == 0:
                self._new_dirs.put(None)
                return
            if 0 in ready:
                try:
                    if not os.read(0, 4096):
                        stopping = True
                except OSError:
                    stopping = True

    def _flush(self, block: bool = False) -> None:
        while self._out:
            try:
                written = os.write(1, self._out[:65536])
            except BlockingIOError:
                if not block:
                    return
                select.select([], [1], [])
                continue
            except BrokenPipeError:
                self._out.clear()
                return
            del self._out[:written]

    def send(self, tag: str, payload) -> None:
        self._out += (tag + " " + json.dumps(payload) + "\n").encode("ascii")

    def _drain_inotify(self) -> None:
        while True:
            try:
                data = os.read(self._ino_fd, 65536)
            except BlockingIOError:
                return
            offset = 0
            while offset + _INOTIFY_EVENT.size <= len(data):
                wd, mask, _cookie, name_len = _INOTIFY_EVENT.unpack_from(data, offset)
                start = offset + _INOTIFY_EVENT.size
                name = data[start:start + name_len].split(b"\0", 1)[0]
                offset = start + name_len
                parent = self._watch_paths.get(wd)
                if parent is None or not (mask & IN_ISDIR):
                    continue
                self._new_dirs.put(os.path.join(parent, os.fsdecode(name)))

    def _drain_fanotify(self) -> bool:
        got = False
        while True:
            try:
                data = os.read(self._fan_fd, 65536)
            except BlockingIOError:
                return got
            if not data:
                return got
            got = True
            now = time.time()
            offset = 0
            while offset + _EVENT.size <= len(data):
                event_len, _vers, _res, _meta_len, mask, fd, pid = \
                    _EVENT.unpack_from(data, offset)
                offset += event_len
                self._handle_event(now, mask, fd, pid)

    def _handle_event(self, now: float, mask: int, fd: int, pid: int) -> None:
        self._stats["events"] += 1
        if mask & FAN_Q_OVERFLOW:
            self._stats["queue_overflows"] += 1
        if fd < 0:
            return
        try:
            comm = None
            if pid > 0:
                comm = _read_comm(pid)
                if comm is None:
                    comm = self._comm_cache.get(pid)
                else:
                    self._comm_cache[pid] = comm
            if mask & (FAN_OPEN_PERM | FAN_OPEN_EXEC_PERM):
                # Answer before doing anything else; the opener is waiting.
                os.write(self._fan_fd, _RESPONSE.pack(fd, FAN_ALLOW))
            try:
                path = os.readlink("/proc/self/fd/%d" % fd)
            except OSError:
                self._stats["unresolved_paths"] += 1
                return
        finally:
            os.close(fd)
        if path.endswith(" (deleted)") and not os.path.lexists(path):
            path = path[: -len(" (deleted)")]
        if not path.startswith("/") or not path_is_under(path, self.roots):
            return
        if pid in self._ignore_pids:
            return
        pid_value = pid if pid > 0 else None
        ops = []
        if mask & (FAN_OPEN_EXEC | FAN_OPEN_EXEC_PERM):
            ops.append("exec")
            if mask & FAN_OPEN_EXEC_PERM and not mask & FAN_OPEN_PERM:
                # The kernel sends a separate open permission event for the
                # same open; it is not logged a second time.
                self._exec_pending.add((pid, path))
        elif mask & (FAN_OPEN | FAN_OPEN_PERM):
            if (pid, path) in self._exec_pending:
                self._exec_pending.discard((pid, path))
            else:
                ops.append("open")
        if mask & FAN_ACCESS:
            ops.append("read")
        for op in ops:
            if comm is None:
                self._stats["comm_null"] += 1
            self.send("R", {"ts": now, "pid": pid_value, "comm": comm, "op": op,
                            "path": path, "attempt_id": self.attempt_id})

    def close(self) -> dict:
        # Closing the descriptor removes all marks. The kernel allows any
        # permission event that is still unanswered.
        for fd in (self._fan_fd, self._ino_fd):
            if fd >= 0:
                os.close(fd)
        return dict(self._stats)


def main(argv) -> int:
    config = json.loads(argv[1])
    worker = FanotifyWorker(config["roots"], config["attempt_id"], config["mode"],
                            config["scope"], config.get("ignore_pids", ()))
    try:
        worker.setup()
    except WorkerError as exc:
        sys.stdout.write("ERROR " + json.dumps(str(exc)) + "\n")
        sys.stdout.flush()
        return 2
    worker.send("READY", {"pid": os.getpid(), "marks": worker._stats["marks"]})
    worker._flush(block=True)
    error = None
    try:
        worker.loop()
    except BaseException as exc:
        error = repr(exc)
    stats = worker.close()
    stats["worker_error"] = error
    worker.send("DONE", stats)
    worker._flush(block=True)
    return 0 if error is None else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
