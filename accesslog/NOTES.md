# accesslog: state of the implementation

Written 26 December 2026. Everything stated as observed was observed on the
test machine described in `MECHANISMS.md` (Linux 6.18.44, root, Python
3.13.18, strace 6.8, Docker 29.10.1). Nothing here was run with a real agent
harness. The parts about Docker were added later on the same day, after the
owner decided that each trial runs in a Docker container; they were run
against containers built from a minimal local image and are collected in the
section "Docker" below.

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
| Host paths for accesses made from a container through bind mounts and volumes | `_fanotify_worker.py` | works here |
| Session for a `docker run` command, container identifier and container pids in the summary, `run --docker` | `docker.py`, `__main__.py` | works here |
| Builder for a minimal local image, no network | `docker.py` (`python -m accesslog.docker build-image`) | works here |
| Overhead measurement in a container | `docker_overhead.py` | done, preliminary |
| Builder for the `docker run` arguments of a trial sandbox | `auditkit/docker_run.py` | done; starts nothing itself |
| Survey of mechanisms | `MECHANISMS.md` | done; section "Docker" added |
| Tests | `tests/accesslog/` | 146 passed, 6 expected failures, of which `test_docker.py` is 42 |
| Tests of the argument builder | `tests/core/test_docker_run.py` | 24 passed |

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

## Docker

The cause of the defect, the fix and every container experiment are written up
in the section "Docker" of `MECHANISMS.md`. In short: fanotify did deliver
the events for reads made in a container, with the host pid, but the path of
the event descriptor was the path inside the container, and the worker
dropped it. The worker now obtains the host path through a file handle.

Use from Python, for a trial made with auditkit:

    from accesslog import open_session, docker
    from auditkit import docker_run

    roots = docker_run.monitored_roots(trial)
    argv = docker_run.docker_run_args_for_trial(trial, image, ["harness", "..."])
    session = open_session("fanotify", roots, log_path, "attempt-2",
                           track_containers=True)
    session.start()
    try:
        exit_code = docker.run_container(session, argv)
    finally:
        summary = session.stop()

From the command line, `python -m accesslog run --docker ... -- docker run
...`. The roots are always host directories.

How the attempt's container is identified. The log schema is fixed at six
keys, so nothing about the container is in the records. It is in the summary
file `<log>.meta.json`:

| Key | Content |
|---|---|
| `container.id` | the full container identifier, read from a `--cidfile` that `run_container` adds to the command and deletes afterwards |
| `container.label` | `accesslog.attempt_id=<attempt_id>`, set on the container with `--label` |
| `container.exit_code` | exit code of the `docker run` command |
| `pid_containers` | with `track_containers`: for each logged host pid, the container identifier found in `/proc/<pid>/cgroup`, or null for a process in no Docker cgroup |
| `container.pids`, `container.other_container_pids`, `container.host_pids` | the same pids sorted into this container, another container, and no container |

A pid that had exited before its cgroup could be read is in none of the lists.
In permission mode this was not observed, because the process is suspended
while the monitor reads the file. In notification mode it is common for short
processes, for the same reason that `comm` is null there.

New counters in the summary: `foreign_mount_events` (events whose mount was
not one of the monitor's own), `foreign_mount_unresolved` (of those, events
for which no host path could be found; they are not logged),
`foreign_mount_alias_unverified` (a file with several hard links whose
opened name could not be confirmed; the logged path is then some name of the
same file), and `handle_errors` (events for which the filesystem gave no file
handle). A session whose `foreign_mount_unresolved` or
`foreign_mount_alias_unverified` is not 0 should be looked at before its log
is used as ground truth.

### Second host: cgroup version 2, systemd driver

State: one passing run of the test suite, on 30 December 2026. The repository
owner ran it as root, on `main` at commit 93504a3, with Docker running:

    sudo env PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH= python3 -B -m pytest tests -q -rs -p no:cacheprovider

Result: 478 passed, 6 xfailed in 99.01s, no skips. That is the whole suite of
that commit, and the same counts as on the first machine.

| Item | Value |
|---|---|
| Kernel | Linux 7.0.0-44-generic, x86_64, Ubuntu 24.04.4 LTS |
| Docker | client and server 29.6.1; overlayfs (containerd snapshotter); AppArmor and seccomp profiles on; private cgroup namespaces |
| cgroup | version 2, systemd driver |
| Filesystem | ext4 |
| strace | 6.8 |

With this driver the cgroup file of a container process reads
`0::/system.slice/docker-<container id>.scope`. The pattern for that form had
been written from documentation. The tests that need it to be right are named
in `records/design/engineer-report.md`, section 3.

What one passing run does not show: how often a result varies between runs on
this host; the overhead here, since the tables below come from the first
machine; and the separation of two containers that run at the same time. A
test for that, `test_two_running_containers_that_read_one_file_are_told_apart`
in `tests/accesslog/test_docker.py`, was added after this run and has not yet
run on any host. All containers were built from the minimal image, and no
harness was run.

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

- No strace option for containers. Attaching strace from the host to a
  running container worked when tried by hand, but it misses everything
  before the attach, prints container paths, and the backend has no attach
  mode. The reasons are in `MECHANISMS.md`, section "strace and containers".
  `run --docker` refuses the strace backend.
- Nothing for the container's own writable layer, `tmpfs` mounts inside the
  container, or volumes whose host directory is not given as a root. Only
  host directories under the monitored roots are covered.
- No start of a container by this package other than through the `docker run`
  command the caller supplies. There is no image for a real harness; the
  local image holds `sh`, `cat`, `grep` and `ls` only.
- `run_container` handles `docker run` only: no `docker compose`, no detached
  containers, no `docker create` followed by `docker start`.
- Not tested: user namespace remapping, rootless Docker, other container
  runtimes, an overlay or network filesystem as the monitored root.
- One passing run: cgroup version 2 with the systemd cgroup driver. See the
  section "Second host" above.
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
   kill the monitor process. Tested for Docker up to the permission check: a
   root process in a container started with `--pid=host` saw the monitor in
   `/proc` and `kill -0` on its pid succeeded. No real signal was sent. In a
   default container the monitor's pid does not exist. The session summary
   after a killed monitor is expected to have `monitor_completed: false`.
   That part is not tested.
10. **Permission mode can stall the sandbox.** If the monitor process hangs,
    every open in the monitored directories waits until the monitor is killed.
    This happened twice during development (both causes are fixed and
    described in `MECHANISMS.md`).
11. **Overlay and network filesystems, io_uring.** Untested. Docker bind
    mounts and named volumes on ext4 are tested.
12. **Pids are host pids.** A tool-call log written inside a PID namespace
    uses different numbers. Tested with a container: the process that was
    pid 1 inside was logged with its host pid.
13. **Container state that is not a host directory under a root.** A named
    volume is recorded only if its host directory is a root (tested). The
    container's writable layer and `tmpfs` mounts are not covered. With
    `--rm` the writable layer is deleted with the container, so it cannot
    carry state to the next attempt; a container that is kept and restarted
    could. Not tested.
14. **Files with several hard links, read from a container.** The opened name
    is rebuilt and checked against the inode. If that fails, the logged path
    is another name of the same file and `foreign_mount_alias_unverified`
    counts it. Not observed after the last change, in 6 runs by hand and in
    the test.
15. **A file deleted before the monitor handles the event, read from a
    container.** The handle can no longer be opened; the event is dropped and
    counted in `foreign_mount_unresolved`. Inferred from how handles work,
    not tested.
16. **Reused mount identifiers.** See `MECHANISMS.md`, section "The fix". Not
    observed.
17. **Other containers and host processes that read the roots** are logged
    like the attempt's own container. With `track_containers` the summary
    separates them by pid, subject to the limit on short processes in
    notification mode.
18. **Docker's own set-up.** In the test runs the daemon and the runtime
    produced no records under the roots when they set up the bind mounts. If
    they did open a file there, it would be logged with `comm` such as
    `runc` and would be in `container.host_pids`.
19. **Doubled `open` record for a directory in permission mode.** `grep -r`
    on a monitored root gave two `open` records for the root directory, on
    the host and in a container alike. This was present before the Docker
    work and is not corrected.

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

The same command was run again after the Docker fix, which adds a
`name_to_handle_at` call per event and, in permission mode, resolves the path
before answering. Output as printed:

    PRELIMINARY overhead measurement. Do not generalise from it.
    machine: Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39, 2 CPUs, Python 3.13.18
    workload: 2000 files of 4096 bytes, each read 3 times; 20 repeats per condition
    condition                 mean_s      sd_s     min_s     max_s     ratio   records
    off                       0.0789    0.0065    0.0735    0.0987      1.00         0
    fanotify-notify           0.1094    0.0105    0.0925    0.1304      1.39     12246
    fanotify-permission       0.4548    0.0443    0.3797    0.5443      5.76     12247
    strace                    0.3859    0.0570    0.3110    0.5506      4.89     12369
    ratio = mean time divided by the mean time with the monitor off

Directly afterwards the code from before the fix was run once more for
comparison and printed ratios of 1.36 (notification), 4.81 (permission) and
4.98 (strace), with a permission-mode mean of 0.4227 s against 0.4548 s
above. The strace backend did not change and moved by a similar amount
between runs, so these single runs do not establish how much the fix costs
on the host. Notification mode shows no clear change.

### In a container (preliminary)

One run of `python -m accesslog.docker_overhead --repeats 20`. Each
measurement starts a new container from a local image that also holds
`date`; the script builds the image and removes it afterwards. The workload
is a shell script inside the container (recursive grep, one `cat` per
directory, a second recursive grep); it has no Python part, so it is not the
same workload as the host table and the two tables must not be compared row
by row. Output as printed:

    PRELIMINARY overhead measurement in a container. Do not generalise from it.
    machine: Linux-6.18.44-fc-v5705-x86_64-with-glibc2.39, 2 CPUs, Python 3.13.18
    docker: server 29.10.1; one new container per measurement, --network none, one bind mount
    workload: 2000 files of 4096 bytes, each read 3 times; 20 repeats per condition
    condition              time      mean_s      sd_s     min_s     max_s     ratio   records
    off                    inner     0.0590    0.0037    0.0550    0.0729      1.00         0
    fanotify-notify        inner     0.0897    0.0069    0.0795    0.1029      1.52     12246
    fanotify-permission    inner     0.5142    0.0428    0.4477    0.6011      8.71     12248
    off                    run       0.2099    0.0080    0.1987    0.2226      1.00          
    fanotify-notify        run       0.2551    0.0136    0.2288    0.2845      1.22          
    fanotify-permission    run       0.6696    0.0437    0.5964    0.7614      3.19          
    inner = between two calls of date inside the container; run = the whole docker run command
    ratio = mean time divided by the mean time of the same kind with the monitor off

The monitor conditions ran with `track_containers`. Every event from the
container takes the longer path through the file handle, and in permission
mode the opener waits for it; that is the likely reason permission mode is
further from the baseline here than on the host, but the two workloads
differ, so this is not established. The limits listed below apply here too.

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
3. **The sandbox is a Docker container (decided).** Bind mounts and named
   volumes on ext4 are now tested. Still open: if each trial can have a
   filesystem of its own, filesystem scope removes the new-directory gap.
   Answered on 30 December 2026: the trial host has cgroup version 2 with the
   systemd driver, no user namespace remapping, and Docker is not rootless.
   See the section "Second host".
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
13. **Network for the container.** `auditkit/docker_run.py` uses `--network
    none` unless a network is named. A harness that calls a model over the
    network cannot run that way. Which network do the trials use, and should
    it be restricted to the model endpoint?
14. **User inside the container.** `create_trial` makes HOME with mode 0700
    for the user that runs the kit (root here). A container process with
    `--user 1000:1000` could not read it (tested). Should trials run as root
    in the container, or should the trial directories be owned by the
    container user? Files that a root process in the container creates are
    owned by root on the host.
15. **Default mode for Docker trials.** Permission mode gave a command name
    and a container for every record but was 8.71 times the unmonitored
    workload time inside the container on the test workload. Notification
    mode was 1.52 times and leaves `comm` and the container null for
    processes that exit quickly. The default is still notification mode.
16. **Container state outside the two mounts.** Should named volumes be
    forbidden in trials, or should their host directories be added as roots
    automatically? At present the caller has to add them.
17. **Is a strace option for containers wanted?** It would add `stat` and
    `mmap` for the container's processes at the price of an entry point that
    waits for the tracer, which changes the sandbox. See `MECHANISMS.md`.
18. **Should the container identifier be in every record?** That needs a
    seventh key in the log schema, which another component reads. At present
    it is in the summary file only.
19. **`--pid=host` and `--privileged`** should be excluded for trials; with
    the first, a root process in the container may signal the monitor. Should
    `auditkit/docker_run.py` refuse them in `extra_options`? It does not at
    present.
20. **The Docker daemon is running on the test machine** (started with
    `dockerd`), with the local image `local/min:1`. No container or volume
    from this work is left. `auditkit/README.md` and `auditkit/NOTES.md` do
    not mention `docker_run.py`, because this work was limited to adding the
    module and its tests.
