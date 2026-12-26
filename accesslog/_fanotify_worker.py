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
    P <json>         the container of a pid, once per pid, only when the
                     configuration sets ``track_containers``
    DONE <json>      final counters, written once before exit

The process stops when its standard input reaches end of file. It then reads
the events that are already queued and exits. Output is buffered in memory
and written without blocking, so a slow reader can never delay the answer to
a permission event.

Paths of accesses made through another mount namespace. The kernel hands the
monitor an open descriptor for each event. The descriptor refers to the mount
through which the access was made. For a process in a container that mount
exists only in the container's mount namespace, and the ``/proc/self/fd``
link of the descriptor then reads as the path inside the container (for
example ``/work/note.txt``), not as the host path. The worker therefore asks
the kernel for the file handle of the descriptor, which also yields the mount
identifier. When that mount is not one of the monitor's own, the handle is
opened again relative to a descriptor that the monitor holds on the monitored
root, and the link of that second descriptor is the host path. See the Docker
section of ``MECHANISMS.md``.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import errno
import json
import os
import queue
import re
import select
import stat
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

# File handles (name_to_handle_at, open_by_handle_at).
AT_EMPTY_PATH = 0x1000
_MAX_HANDLE = 128


class _FileHandle(ctypes.Structure):
    _fields_ = [("handle_bytes", ctypes.c_uint), ("handle_type", ctypes.c_int),
                ("f_handle", ctypes.c_ubyte * _MAX_HANDLE)]


_libc.name_to_handle_at.argtypes = [
    ctypes.c_int, ctypes.c_char_p, ctypes.POINTER(_FileHandle),
    ctypes.POINTER(ctypes.c_int), ctypes.c_int,
]
_libc.name_to_handle_at.restype = ctypes.c_int
_libc.open_by_handle_at.argtypes = [ctypes.c_int, ctypes.POINTER(_FileHandle), ctypes.c_int]
_libc.open_by_handle_at.restype = ctypes.c_int

# A Docker container identifier as it appears in a cgroup path, with the
# cgroupfs driver ("/docker/<id>") or the systemd driver ("docker-<id>.scope").
_CONTAINER_ID = re.compile(r"(?:/docker/|docker-)([0-9a-f]{64})")
_HOST_MOUNTS_MAX_AGE = 1.0


def _read_container_id(pid: int):
    """Return ``(known, container_id)`` for a pid from its cgroup file.

    ``known`` is False when the file could not be read, which happens when the
    process has already exited. ``container_id`` is None for a process that is
    in no Docker cgroup.
    """
    try:
        with open("/proc/%d/cgroup" % pid, "rb") as handle:
            text = handle.read().decode("ascii", "replace")
    except OSError:
        return False, None
    match = _CONTAINER_ID.search(text)
    return True, (match.group(1) if match else None)


def _own_mount_ids() -> set:
    """Identifiers of the mounts in the monitor's own mount namespace."""
    ids = set()
    try:
        with open("/proc/self/mountinfo", "rb") as handle:
            for line in handle:
                try:
                    ids.add(int(line.split(None, 1)[0]))
                except (ValueError, IndexError):
                    continue
    except OSError:
        pass
    return ids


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
    def __init__(self, roots, attempt_id, mode, scope, ignore_pids,
                 track_containers=False):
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
        self._track_containers = track_containers
        self._container_of = {}
        self._container_sent = set()
        # One descriptor per monitored root, opened before any mark exists.
        # Each serves as the anchor for open_by_handle_at.
        self._anchors = []
        self._own_mounts = set()
        self._own_mounts_read = 0.0
        self._foreign_mounts = set()
        # mount identifier -> (path prefix inside that mount namespace,
        # matching host path prefix); used only for files with several names.
        self._prefix_of_mount = {}
        self._stats = {
            "events": 0, "queue_overflows": 0, "comm_null": 0,
            "marks": 0, "mark_errors": 0, "unresolved_paths": 0,
            "foreign_mount_events": 0, "foreign_mount_unresolved": 0,
            "foreign_mount_alias_unverified": 0, "handle_errors": 0,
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
            # The anchors must be opened before the marks are placed. In
            # permission mode an open of a marked directory by the monitor
            # itself would never be answered.
            for root in self.roots:
                anchor = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
                self._anchors.append((os.fstat(anchor).st_dev, anchor))
            self._refresh_own_mounts(time.monotonic())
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
        # In permission mode the opener is suspended until the answer is
        # written. Everything that needs the opener to be alive (its command
        # name, its cgroup, its root directory) is read first. These are a
        # few system calls on procfs and on descriptors the monitor holds;
        # none of them opens a file in a monitored directory. The answer is
        # written in every case.
        path = None
        comm = None
        try:
            if pid > 0:
                comm = _read_comm(pid)
                if comm is None:
                    comm = self._comm_cache.get(pid)
                else:
                    self._comm_cache[pid] = comm
                if self._track_containers and pid not in self._container_of:
                    known, container_id = _read_container_id(pid)
                    if known:
                        self._container_of[pid] = container_id
            try:
                path = os.readlink("/proc/self/fd/%d" % fd)
            except OSError:
                self._stats["unresolved_paths"] += 1
            if path is not None:
                handle, mount_id = self._file_handle(fd)
                if handle is not None and not self._is_own_mount(mount_id):
                    # The access was made through a mount of another mount
                    # namespace, so ``path`` is not a host path.
                    self._stats["foreign_mount_events"] += 1
                    path = self._host_path(fd, handle, mount_id, path, pid)
                    if path is None:
                        self._stats["foreign_mount_unresolved"] += 1
        finally:
            try:
                if mask & (FAN_OPEN_PERM | FAN_OPEN_EXEC_PERM):
                    os.write(self._fan_fd, _RESPONSE.pack(fd, FAN_ALLOW))
            finally:
                os.close(fd)
        if path is None:
            return
        if path.endswith(" (deleted)") and not os.path.lexists(path):
            path = path[: -len(" (deleted)")]
        if not path.startswith("/") or not path_is_under(path, self.roots):
            return
        if pid in self._ignore_pids:
            return
        if pid in self._container_of and pid not in self._container_sent:
            self._container_sent.add(pid)
            self.send("P", {"pid": pid, "container_id": self._container_of[pid]})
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

    # -- host paths for accesses through another mount namespace -------------

    def _refresh_own_mounts(self, now: float) -> None:
        self._own_mounts = _own_mount_ids()
        self._own_mounts_read = now
        self._foreign_mounts.clear()

    def _is_own_mount(self, mount_id: int) -> bool:
        """True if ``mount_id`` names a mount of the monitor's own namespace.

        The kernel reuses mount identifiers, so the list is read again when it
        is older than one second and an identifier is to be classified.
        """
        now = time.monotonic()
        if now - self._own_mounts_read > _HOST_MOUNTS_MAX_AGE:
            self._refresh_own_mounts(now)
        if mount_id in self._own_mounts:
            return True
        if mount_id in self._foreign_mounts:
            return False
        self._refresh_own_mounts(now)
        if mount_id in self._own_mounts:
            return True
        self._foreign_mounts.add(mount_id)
        return False

    def _file_handle(self, fd: int):
        """Return ``(handle, mount_id)`` for an open descriptor, or
        ``(None, None)`` when the filesystem gives no handle."""
        handle = _FileHandle()
        handle.handle_bytes = _MAX_HANDLE
        mount_id = ctypes.c_int()
        if _libc.name_to_handle_at(fd, b"", ctypes.byref(handle),
                                   ctypes.byref(mount_id), AT_EMPTY_PATH) < 0:
            self._stats["handle_errors"] += 1
            return None, None
        return handle, mount_id.value

    def _host_path(self, fd: int, handle, mount_id: int, inner_path: str, pid: int):
        """Return the host path of the file behind ``fd``, or None.

        ``inner_path`` is the path as the accessing process sees it. The
        handle is opened relative to each anchor on the same device. The open
        uses ``O_PATH``, which raises no fanotify event.
        """
        try:
            info = os.fstat(fd)
        except OSError:
            return None
        host = self._open_handle(handle, info.st_dev)
        if host is None:
            return None
        if inner_path.endswith(" (deleted)"):
            return host
        if stat.S_ISDIR(info.st_mode) or info.st_nlink <= 1:
            self._learn_prefix(mount_id, inner_path, host)
            return host
        # A file with several names. The handle leads to one of its names,
        # not necessarily the one that was opened. The name that was opened
        # is rebuilt from the path inside the other namespace and accepted
        # only if it is the same file.
        prefix = self._prefix_of_mount.get(mount_id)
        if prefix is not None:
            inner_prefix, host_prefix = prefix
            if inner_path == inner_prefix or inner_path.startswith(
                    inner_prefix.rstrip("/") + "/"):
                candidate = host_prefix.rstrip("/") + inner_path[len(inner_prefix.rstrip("/")):]
                try:
                    seen = os.lstat(candidate)
                except OSError:
                    seen = None
                if seen is not None and (seen.st_dev, seen.st_ino) == (info.st_dev, info.st_ino):
                    return candidate
        # No usable prefix yet. While the accessing process is alive, the
        # directory that holds the opened name can be reached through the
        # root directory of that process and translated in the same way.
        if pid > 0:
            inner_dir, _, name = inner_path.rpartition("/")
            parent = _FileHandle()
            parent.handle_bytes = _MAX_HANDLE
            unused = ctypes.c_int()
            through_root = os.fsencode("/proc/%d/root%s" % (pid, inner_dir or "/"))
            if _libc.name_to_handle_at(AT_FDCWD, through_root, ctypes.byref(parent),
                                       ctypes.byref(unused), 0) == 0:
                host_dir = self._open_handle(parent, info.st_dev)
                if host_dir is not None:
                    candidate = host_dir.rstrip("/") + "/" + name
                    try:
                        seen = os.lstat(candidate)
                    except OSError:
                        seen = None
                    if seen is not None and (seen.st_dev, seen.st_ino) == \
                            (info.st_dev, info.st_ino):
                        self._learn_prefix(mount_id, inner_path, candidate)
                        return candidate
        # The process is gone. If the foreign mount shows a monitored root
        # itself, the opened name is that root followed by some tail of the
        # inner path. Longer tails are tried first.
        parts = inner_path.split("/")[1:]
        for start in range(len(parts)):
            tail = "/".join(parts[start:])
            for root in self.roots:
                candidate = root.rstrip("/") + "/" + tail
                try:
                    seen = os.lstat(candidate)
                except OSError:
                    continue
                if (seen.st_dev, seen.st_ino) == (info.st_dev, info.st_ino):
                    self._learn_prefix(mount_id, inner_path, candidate)
                    return candidate
        self._stats["foreign_mount_alias_unverified"] += 1
        return host

    def _open_handle(self, handle, device: int):
        """Open a file handle relative to an anchor on ``device`` and return
        the path of the result as the monitor sees it, or None."""
        for anchor_device, anchor in self._anchors:
            if anchor_device != device:
                continue
            found = _libc.open_by_handle_at(anchor, ctypes.byref(handle), os.O_PATH)
            if found < 0:
                continue
            try:
                host = os.readlink("/proc/self/fd/%d" % found)
            except OSError:
                host = None
            finally:
                os.close(found)
            if host is not None and host.startswith("/"):
                return host
        return None

    def _learn_prefix(self, mount_id: int, inner_path: str, host_path: str) -> None:
        """Remember how paths of one foreign mount map to host paths, by
        removing the path components that both forms have in common."""
        inner = inner_path.split("/")
        host = host_path.split("/")
        while len(inner) > 1 and len(host) > 1 and inner[-1] == host[-1]:
            inner.pop()
            host.pop()
        self._prefix_of_mount[mount_id] = ("/".join(inner) or "/", "/".join(host) or "/")

    def close(self) -> dict:
        # Closing the descriptor removes all marks. The kernel allows any
        # permission event that is still unanswered.
        for fd in (self._fan_fd, self._ino_fd):
            if fd >= 0:
                os.close(fd)
        for _device, anchor in self._anchors:
            os.close(anchor)
        return dict(self._stats)


def main(argv) -> int:
    config = json.loads(argv[1])
    worker = FanotifyWorker(config["roots"], config["attempt_id"], config["mode"],
                            config["scope"], config.get("ignore_pids", ()),
                            config.get("track_containers", False))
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
