# Mechanisms for recording file access from outside a sandbox

This file surveys ways to record which files a process tree or a container
opens and reads, as seen from outside that sandbox. It supports amendment 2.2
in `docs/protocol-amendments.md`: the record of file access must not depend on
the agent's own tool-call log.

Statements are in two groups and are kept apart throughout:

- **Tested here** means I ran it on the machine described below and saw the
  result. The date of the runs is 26 December 2026.
- **From documentation, not tested here** means the statement comes from
  manual pages and kernel documentation as I know them. It was not verified on
  this machine and should be checked before it is relied on.

## Test machine

| Item | Value |
|---|---|
| Kernel | Linux 6.18.44, x86_64, a virtual machine |
| User | root, in the initial user namespace; `CapEff` is `000001fffeffffff`, which is every capability except `CAP_SYS_RESOURCE` |
| Filesystem | one ext4 filesystem holds `/`, `/home` and `/tmp` |
| Python | 3.13.18 |
| strace | 6.8 |
| Docker | client 29.10.1 is installed; no daemon is running and `/var/run/docker.sock` does not exist |
| Kernel options seen in `/proc/config.gz` | `FANOTIFY`, `FANOTIFY_ACCESS_PERMISSIONS`, `INOTIFY_USER`, `AUDIT`, `AUDITSYSCALL`, `BPF_SYSCALL`, `BPF_EVENTS`, `BPF_LSM`, `FTRACE_SYSCALLS`, `DEBUG_INFO_BTF` are set; `KPROBES` is not set |
| tracefs, debugfs, securityfs | not mounted |

I did not start the Docker daemon. Starting it changes network and mount state
of the whole machine, which the task rules exclude. No container was therefore
run, and every statement about containers below is untested. A PID and mount
namespace made with `unshare --pid --mount --fork --mount-proc` was used as a
stand-in for the process-list isolation of a container.

## Summary

| Mechanism | Works here | Privilege | Gives pid and command name | Sees subprocesses | Monitored process can detect it | Monitored process can switch it off | Reports |
|---|---|---|---|---|---|---|---|
| fanotify | yes (tested) | `CAP_SYS_ADMIN` | pid yes; command name by lookup in `/proc`, see below | yes (tested) | not through `TracerPid` or the process list of a PID namespace (tested); timing not examined | not without killing the monitor process | open, read, exec; no stat; no read through `mmap` (tested) |
| strace -f | yes (tested) | same user as the target, or `CAP_SYS_PTRACE` | yes; command name needed a correction, see below | yes (tested) | yes (tested) | yes if it can signal strace | open, read, exec, stat, `mmap` |
| inotify | yes (tested by hand) | none | no | not applicable: it watches directories, not processes | no direct sign | no | open, read on direct children of a watched directory; no pid |
| Linux audit | status query only (tested); rules not tested | `CAP_AUDIT_CONTROL` | yes (from documentation) | yes (from documentation) | not directly (from documentation) | no, without `CAP_AUDIT_CONTROL` (from documentation) | system calls on watched paths, including stat (from documentation) |
| eBPF | no (tested: refused) | `CAP_BPF` and `CAP_PERFMON`, or `CAP_SYS_ADMIN` (from documentation) | yes (from documentation) | yes (from documentation) | not directly (from documentation) | no, without those capabilities (from documentation) | whatever is hooked (from documentation) |

The package implements fanotify as the primary backend and strace as the
second.

## fanotify

### Tested here

- `fanotify_init` succeeds for the notification class and for the content
  class (which allows permission events), and also with
  `FAN_REPORT_FID | FAN_REPORT_DFID_NAME`.
- A mark on a directory with `FAN_EVENT_ON_CHILD` delivers `FAN_OPEN`,
  `FAN_ACCESS` and `FAN_OPEN_EXEC` for the directory and its direct children.
  It is not recursive. The backend marks every directory under the monitored
  roots and uses an inotify watch to learn of new directories.
- `FAN_MARK_FILESYSTEM` works on the ext4 filesystem and delivers events for
  every path on it; the backend discards those outside the roots.
- Each event carries the pid of the process that made the access. This is the
  pid in the monitor's namespace. A process in its own PID and mount namespace
  was reported with its host pid and with the path as the host sees it (test
  `test_fanotify_monitor_is_invisible_from_a_pid_namespace`).
- The event does not carry a command name. The backend reads
  `/proc/<pid>/comm` when it handles the event. In notification mode this is
  after the access, and a short process may already be gone: in 40 runs of
  `cat` on one small file, 24 of the 80 records had no command name. In
  permission mode the opening process is suspended until the monitor answers,
  and no record in the test suite lacked a command name.
- Subprocesses are seen without any extra step: a child, a grandchild in a
  shell pipeline, `grep -r`, a script, and `cp` (which copied without a
  `read` call) were all recorded.
- A process that is not a descendant of anything the monitor started is also
  recorded. The backend is directory-based, not process-based.
- An open without a read is recorded as `open` only.
- Content read through a memory mapping produces `open` and no `read`. `git
  show` of a file that exists only in the object store opened the loose object
  files and produced no read event for them, because git maps them. For a packed
  repository the pack file produced one read event and its index file none;
  I did not establish how much of the pack content that read call covered. This matters for the git history channel.
- `stat` produces no event.
- The monitored process is not traced: `TracerPid` in its `/proc/self/status`
  is 0. Inside a PID namespace its process list did not contain the monitor.
  Outside a PID namespace the monitor process is listed like any other.
- A directory created during the session is covered only once its mark is
  placed. A shell that ran `mkdir`, wrote a file and then started `cat` on it
  was recorded in 40 of 40 runs in each mode. One Python process that created
  the directory, wrote the file and read it back at once was recorded in 1 of
  40 runs in notification mode and 3 of 40 in permission mode. Filesystem
  scope does not have this gap (test `test_fanotify_filesystem_scope`).
- Two failures met during development, both fixed, are recorded because they
  bear on deployment. A monitor that opens a directory it has already marked
  in permission mode suspends itself. A monitor that is a thread inside a
  Python program suspends the whole program when that program starts a
  command, because the interpreter lock is held across `vfork`. The monitor is
  therefore a separate process that lists a tree completely before marking it.
  While such a monitor was stuck, every process that opened a file in the
  marked directory was stuck with it until the monitor was killed.

### From documentation, not tested here

- fanotify marks and their events are not visible to other processes. A
  process can inspect only its own descriptors through `/proc/<pid>/fdinfo`.
- Closing the fanotify descriptor, or the death of the monitor, removes all
  marks and allows all pending permission events.
- Unprivileged fanotify exists since Linux 5.13 but reports no pid for other
  processes and cannot use permission events or filesystem marks.
- With `FAN_UNLIMITED_QUEUE` the kernel does not drop events; without it,
  `FAN_Q_OVERFLOW` signals a loss. The backend uses the unlimited queue and
  counts overflow events in the summary file. No overflow was seen.
- Whether a mark on a host directory sees accesses made through a container's
  bind mount or overlay filesystem depends on the mark type. Inode and
  filesystem marks are expected to see them; mount marks are expected not to,
  because the container uses a different mount. How the path of such an event
  is reported to a monitor outside the container's mount namespace needs a
  test with the container runtime that the trials will use.
- Reads through `io_uring`, `sendfile` and `splice` are expected to raise
  `FAN_ACCESS`. Only `cp` was tested.

### Overhead

See the table in `NOTES.md`. On the one workload measured, notification mode
was the cheapest monitor and permission mode cost about as much as strace.

## strace -f

### Tested here

- `strace -f -y -Y -ttt --seccomp-bpf -e trace=<list>` follows children,
  grandchildren and threads and prints, for each call, the pid, a time stamp,
  and the path behind every file descriptor.
- All four operations of the log schema can be derived, including `stat`, and
  a file mapping is visible as an `mmap` call. For the same `git show` case
  the strace backend recorded reads of the loose object files.
- The command name printed by `-Y` was wrong in one case: for a child created
  with `vfork`, strace 6.8 kept printing the parent's name after the child's
  `execve`. The backend therefore tracks command names from the `execve` calls
  it sees.
- A traced process can tell that it is traced: `TracerPid` is not zero and the
  tracer's pid is in its process list
  (`test_strace_is_detectable_by_the_traced_process`).
- When the traced command was placed in its own PID namespace, with strace
  outside, `TracerPid` read 0 inside the namespace and strace was not in the
  process list. This was checked by hand once and is not in the test suite.
- strace sees only the process tree it started
  (`test_strace_does_not_see_a_process_not_started_through_run`).

### From documentation, not tested here

- A process can also detect tracing because a second `ptrace` attach fails,
  and through timing.
- A traced process that runs as the same user as strace and can see it may
  send it a signal. If strace is killed, tracing ends; the traced processes
  continue unless `--kill-on-exit` is given (strace 6.3 or later).
- Programs with set-user-ID bits run without their extra privilege while
  traced.
- `ptrace` is blocked in many container configurations and by Yama
  `ptrace_scope` settings. On this machine the Yama file does not exist.
- Reads submitted through `io_uring` do not appear as `read` calls.

### Overhead

See `NOTES.md`. strace stops the traced process at each traced system call;
with `--seccomp-bpf` only the listed calls cause a stop.

## inotify

### Tested here

- A watch on a directory reported `IN_OPEN`, `IN_ACCESS` and
  `IN_CLOSE_NOWRITE` for a file read in that directory, with the file name.
- It reported nothing for a file in a subdirectory, so it is not recursive.
- The event has no pid field.
- No privilege was needed beyond read access to the directory.

### Assessment

inotify cannot say which process made an access, so it cannot fill `pid` or
`comm`. It is not offered as a backend. The fanotify backend uses it for one
purpose, to learn that a directory was created.

### From documentation, not tested here

- Watches are limited by `fs.inotify.max_user_watches`.
- Like fanotify, it raises no event for `stat` or for reads through `mmap`.

## Linux audit subsystem

### Tested here

- A status query over the audit netlink socket succeeded. It reported
  `enabled = 0` and `pid = 0`: auditing is off and no audit daemon is
  registered.
- `auditctl` and `auditd` are not installed.

I did not enable auditing or add a rule. Both are settings of the whole
machine, which the task rules exclude. Everything else in this section is
untested.

### From documentation, not tested here

- Rules such as `auditctl -w <dir> -p r` or system call rules with a `dir=`
  filter record the calls that touch a path, with pid, command name,
  executable, user and the audit session. `stat` and `open` are covered.
  Individual `read` calls are normally not; a rule on `read` would be very
  noisy.
- It follows all processes on the machine, so subprocesses are covered.
- Adding rules needs `CAP_AUDIT_CONTROL`. A process without it cannot change
  the rules. With `auditctl -e 2` the rules are locked until reboot.
- The rules are global to the machine. There is one audit daemon per machine,
  and inside containers audit is in general not available separately.
- Records are multi-line and need joining by event id.
- Overhead is said to be low per event but applies to every process on the
  machine that matches a rule.

## eBPF

### Tested here

- A direct `bpf(BPF_MAP_CREATE)` call as root returned "Operation not
  permitted".
- `bpftrace` 0.20.2 was installed from the Ubuntu archive for this test and is
  still installed. It printed "couldn't set RLIMIT_MEMLOCK", "tracepoint not
  found: syscalls:sys_enter_openat" and "failed to create map: Operation not
  permitted", and attached nothing.
- The kernel options for eBPF tracing are present (see the table above), but
  tracefs is not mounted and kprobes are not built.

The reason for the refusal was not established. The process lacks
`CAP_SYS_RESOURCE`, and the machine may restrict `bpf` in another way. No eBPF
program ran here, so nothing below is tested.

### From documentation, not tested here

- Programs attached to system call tracepoints, or to LSM hooks such as
  `file_open`, `mmap_file` and `inode_getattr`, can report pid, thread id,
  command name, cgroup and path for each access, for every process on the
  machine or filtered by cgroup. This is how tools such as Tracee, Tetragon
  and Falco work.
- An LSM hook on `mmap_file` would report file mappings and one on
  `inode_getattr` would report `stat`, the two things fanotify cannot report.
- Loading programs needs `CAP_BPF` and `CAP_PERFMON`, or `CAP_SYS_ADMIN`. A
  container without them cannot load, list or detach programs.
- The process is not stopped at each event, so overhead is expected to be
  lower than strace. No figure is given here because none was measured.
- It depends on the kernel build and on what the host allows. This machine is
  an example of a host where it is not available.

## Other mechanisms, not examined

Named for completeness; none was tested. A seccomp user notification filter
can pass each `open` to a supervisor, but it must be installed in the
sandboxed process tree by its launcher. An `LD_PRELOAD` library lives inside
the sandbox and misses static binaries and direct system calls. A FUSE or
overlay layer in front of the sandbox directories sees every operation
including `stat`, at the cost of a different filesystem under the agent.

## Choice made

fanotify is the primary backend because it works here, needs no change to the
sandboxed process, is not a tracer, records subprocesses without following
them, and gives a pid for each access. Its gaps are `stat`, reads through
`mmap`, the command name in notification mode, and new directories in
directory scope.

strace is the second backend. It closes the `stat` and `mmap` gaps and gives
an independent record to compare against, but the monitored process can detect
it, and it only sees what it started.
