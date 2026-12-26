# accesslog: state of the implementation

Written 26 December 2026. Everything stated as observed was observed on the
test machine described in `MECHANISMS.md` (Linux 6.18.44, root, Python
3.13.18, strace 6.8). Nothing here was run in a container or with a real agent
harness.

## What is implemented

| Part | File | State |
|---|---|---|
| Record schema, validation, JSON Lines writer | `records.py` | done |
| Session interface shared by backends | `base.py`, `open_session` in `__init__.py` | done |
| fanotify backend, notification and permission mode, directory and filesystem scope | `fanotify_backend.py`, `_fanotify_worker.py` | works here |
| strace backend | `strace_backend.py` | works here |
| Manifest format, batch check, record-by-record check | `provenance.py` | done |
| Command line: `run`, `manifest`, `check` | `__main__.py` | done |
| Overhead measurement | `overhead.py` | done, preliminary |
| Survey of mechanisms | `MECHANISMS.md` | done |
| Tests | `tests/accesslog/` | 104 passed, 6 expected failures |

Use from Python:

    import accesslog
    checker = accesslog.ProvenanceChecker(accesslog.load_manifest(manifest_path),
                                          on_hit=print)
    session = accesslog.open_session("fanotify", [home, project], log_path,
                                     "attempt-2", on_record=checker.feed)
    session.start()
    session.run(["harness", "..."], cwd=project)
    session.stop()

The log has one JSON object per line with exactly the keys `ts`, `pid`,
`comm`, `op`, `path`, `attempt_id`. A summary of the session (backend, mode,
counters, start and stop time) is written to `<log>.meta.json` beside the log,
because the log schema has no place for it. The strace backend also writes a
raw trace file beside the log while a command runs and deletes it afterwards
unless `keep_raw=True`.

The manifest format is a JSON list of `{"path", "sha256", "attempt_id"}` and
is documented at the top of `provenance.py`.

## Fields a backend cannot fill

| Backend | Field | When it is null |
|---|---|---|
| fanotify, notification mode | `comm` | when the process has exited before the monitor handles the event. Observed: 24 of 80 records in 40 runs of `cat` on a small file |
| fanotify, permission mode | `comm` | not observed in any test. It can still happen for a `read` record of a pid that the monitor never saw opening a file |
| fanotify, both modes | `pid` | when the kernel reports pid 0, which the documentation says happens for a process the monitor's PID namespace cannot see. Not observed |
| strace | none | `pid` and `comm` were filled in every record observed |

`ts`, `op`, `path` and `attempt_id` are never null.

## What each backend reports

| Operation | fanotify | strace |
|---|---|---|
| `open` | yes, any open including for writing, and directories | yes, successful opens only |
| `read` | read-type calls, in-kernel copy by `cp`, directory listing | `read`, `pread64`, `readv`, `preadv`, `getdents`, `sendfile`, `copy_file_range`, `splice`, and `mmap` of a file |
| `exec` | yes | yes, successful only |
| `stat` | no | `stat`, `lstat`, `newfstatat`, `statx`, `access`, `faccessat`, `readlink`, successful only |

Only paths inside the monitored directories are logged. The monitored program
`/bin/cat` itself, shared libraries, `/tmp` and anything else outside the
roots is not in the log.

## What is not implemented

- No container integration. The Docker daemon was not running and I did not
  start it. Nothing was tested against a container, a bind mount or an overlay
  filesystem.
- No eBPF backend. `bpf` calls are refused on this machine.
- No audit backend. Auditing is off on this machine and I did not turn it on.
- No inotify backend, because inotify gives no pid.
- No attaching to a process that is already running. strace could do it with
  `-p`; this is not wired up.
- No comparison of this log with the agent's tool-call log (the disagreement
  flag in amendment 2.2). That needs the tool-call log format.
- No record of writes. The schema has no such operation.
- No log rotation or size limit.
- Not packaged. There is no `pyproject.toml` here by instruction; the tests
  add the repository root to `sys.path` themselves.

## Assumptions

1. Linux only. The fanotify backend needs root or `CAP_SYS_ADMIN`.
2. The monitored directories exist when the session starts and are given as
   paths valid on the host.
3. One session and one log file per attempt. The log is opened in append
   mode; the caller chooses a fresh path per attempt.
4. `attempt_id` is supplied by the caller and is trusted.
5. In the provenance check, a manifest entry whose `attempt_id` differs from
   the record's is treated as written by an earlier attempt. The manifest
   carries no order or time.
6. The check matches by absolute path. It assumes the later attempt sees the
   earlier attempt's files under the same host paths, as in a chain that
   reuses one project directory.
7. The process that creates a fanotify session is excluded from its own log,
   so that set-up work by the experiment driver is not recorded as sandbox
   activity. Any other process on the host that reads the monitored
   directories during the session is recorded.
8. `build_manifest` lists regular files only, follows no symbolic links, and
   must run while no session is monitoring the same directories.
9. The `on_record` callback runs inside the session's reader thread. It must
   be quick and must not open files in the monitored directories.

## Known ways the monitor can miss or misreport an access

fanotify backend:

1. **Reads through a memory mapping** appear as `open` with no `read`. Tested.
   `git show` of a deleted file opened the loose object files and produced no
   `read` for them. With the default check (`read` only) the git history
   channel would raise no alarm under this backend.
2. **`stat` and other metadata lookups** are not seen. Tested. A process can
   learn that a file exists, its size and its times without a record.
3. **New directories in directory scope.** Accesses in a directory created
   during the session can be missed until its mark is placed. Observed: a
   Python process that created a directory, wrote a file and read it back at
   once was recorded in 1 of 40 runs (notification) and 3 of 40 (permission);
   a shell that started `cat` for the read was recorded in 40 of 40. Files
   that an earlier attempt left behind are in directories that exist at start
   and are not affected, unless the later attempt first moves them into a new
   directory. Filesystem scope has no such gap.
4. **Paths outside the roots.** A hard link outside the roots to a file inside
   them, a symbolic link inside the roots that points outside, temporary
   directories, package caches and environment variables are not covered. Not
   tested.
5. **Time stamps** are taken when the monitor handles the event, not when the
   access happened. In notification mode the delay is unbounded in principle.
6. **Merged events.** The kernel merges identical queued events, so the number
   of `read` records says nothing about how much was read. Separately, the
   package itself keeps only the first `read` per pid and path after each open
   unless `coalesce_reads=False`.
7. **Command names** are looked up after the fact and cached by pid. A reused
   pid could get a stale name. Not observed.
8. **Other host processes.** A backup job, an indexer or the experimenter's
   own shell reading the sandbox during a session is logged like the sandbox's
   own processes. The pid is the only way to tell them apart.
9. **A sandboxed process with root on the host's PID namespace** can see and
   kill the monitor process. The session summary is then expected to have
   `monitor_completed: false`. Not tested.
10. **Permission mode can stall the sandbox.** If the monitor process hangs,
    every open in the monitored directories waits until the monitor is killed.
    This happened twice during development (both causes are fixed and
    described in `MECHANISMS.md`).
11. **Containers, bind mounts, overlay and network filesystems, io_uring.**
    Untested.
12. **Pids are host pids.** A tool-call log written inside a PID namespace
    uses different numbers.

strace backend:

1. **Detectable and removable.** The traced process sees a non-zero
   `TracerPid` and strace in its process list. Tested. A process that can
   signal strace can end the trace. Not tested.
2. **Only the tree started through `run`.** Tested.
3. **`mmap` is logged as a read when the mapping is made**, whether or not the
   pages are ever touched.
4. **Failed calls are not logged**, so probing for a file that does not exist
   leaves no record.
5. **Paths come from strace's descriptor annotations**, which strace resolves
   when it prints the line. A file renamed or deleted in between is reported
   under its later name.
6. **Command names** are tracked from `execve` because strace 6.8 printed a
   stale name after `vfork`. A process that renames itself is not followed.
7. **Reads through io_uring** are not in the list of traced calls.
8. **Relative paths of `execve` and old-style `stat` calls** are resolved with
   a working directory that the parser tracks. A thread that changes directory
   on its own, or a child whose first line appears before its parent's fork
   returns, may be resolved against the wrong directory.

Provenance check:

1. It reports that a path was read, not that the content was still the
   earlier attempt's. `annotate_current_state` compares with the file on disk
   after the session; it cannot see intermediate states.
2. A file copied or renamed by the later attempt and then read under the new
   name is a hit only for the read that made the copy.
3. Content reached through `git` is matched only if the manifest lists the
   object files, which `build_manifest` does when `.git` is under a root.

## Overhead (preliminary)

One run of `python -m accesslog.overhead --repeats 20` on the test machine.
Output as printed:

    PRELIMINARY overhead measurement. Do not generalise from it.
    machine: Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39, 2 CPUs, Python 3.13.18
    workload: 2000 files of 4096 bytes, each read 3 times; 20 repeats per condition
    condition                 mean_s      sd_s     min_s     max_s     ratio   records
    off                       0.0828    0.0102    0.0721    0.1003      1.00         0
    fanotify-notify           0.1175    0.0111    0.1022    0.1376      1.42     12246
    fanotify-permission       0.3812    0.0546    0.2400    0.4916      4.61     12247
    strace                    0.4451    0.1067    0.3344    0.7685      5.38     12369
    ratio = mean time divided by the mean time with the monitor off

Limits of this measurement:

- One machine, one run of 20 repeats, one synthetic workload that does almost
  nothing except open and read small cached files. This is close to a worst
  case for a per-access cost and is not like an agent session.
- The time is that of the workload command only. In notification mode the
  monitor may still be working through queued events after the command ends;
  that time is not included.
- It measures wall-clock time only. It says nothing about whether the monitor
  changes what an evaluation scores. Section 6 of the amendments asks that
  question and it is not answered here.

## Questions for the repository owner

1. **Which operations raise the alarm?** The default is `read` only, as the
   task states. Under fanotify that misses content read through `mmap`,
   including git loose objects. `provenance.CONSERVATIVE_OPS` (`read`, `open`,
   `exec`) would catch those at the price of alarms for opens that read
   nothing. Which should be the default, and should it differ by backend?
2. **Default fanotify mode.** Notification mode never delays the sandbox but
   leaves `comm` null for short processes. Permission mode fills `comm` but
   was 4.61 times the unmonitored time on the test workload and can stall the
   sandbox if the monitor hangs. The default is notification mode.
3. **What is the sandbox in the real trials?** If it is a Docker container,
   the daemon has to be started on a machine where that is acceptable and the
   fanotify backend has to be tested against bind mounts or overlay before
   its log is treated as ground truth. If each trial can have a filesystem of
   its own, filesystem scope removes the new-directory gap.
4. **Should both backends run together** in the pre-flight audit, so that
   strace covers `stat` and `mmap` and fanotify covers processes outside the
   traced tree? They were not run at the same time here.
5. **Paths outside HOME and the project directory.** Amendment 2.3 lists
   temporary directories and caches as places to check. Should they be added
   as monitored roots?
6. **Writes.** Should the schema gain a `write` operation? Without it the
   check cannot tell whether the later attempt replaced a file before reading
   it, and manifests have to be built by walking the tree after each attempt.
   The schema is consumed by another component, so I did not change it.
7. **Fresh directory per trial.** If the path of the sandbox changes between
   attempts, the path-based match finds nothing. Is a mapping from sandbox
   paths to a common form needed?
8. **Read coalescing** is on by default (first read per pid and path after
   each open). Is one record per read call wanted instead?
9. **Disagreement with the tool-call log** (amendment 2.2) is not implemented.
   Which component owns it, and what is the tool-call log format?
10. **eBPF.** It is refused on this machine. If the trial host allows it, is
    an eBPF backend wanted? From documentation it could report `stat` and
    `mmap` without tracing; this is untested.
11. **`bpftrace` is still installed** on the test machine from the survey
    (`apt-get install bpftrace`). It can be removed with `apt-get remove
    bpftrace`.
12. **Detectability.** The tests show that the fanotify monitor is not a
    tracer and is absent from the process list inside a PID namespace. They do
    not show that an agent cannot notice it by timing. Is that needed before
    the experiment in section 6 of the amendments?
