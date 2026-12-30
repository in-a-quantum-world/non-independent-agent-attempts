# Report of the sandbox engineer: the experiment host

Written 30 December 2026. Role: sandbox engineer, section 6.2 of
`docs/agent-team-brief.md`. Branch `role/engineer`. Nothing has been built and
no subject session has run. The tag `approved/stage0-plan` does not exist yet.

Marks: **(T)** tested by the engineer; **(O)** run and reported by the owner;
**(I)** inferred.

---

## 1. The host

(T) Printed by `records/design/host_diag.py`; full output in
`records/design/host-diag-output.txt`.

| Item | Value |
|---|---|
| Kernel | Linux 7.0.0-44-generic, x86_64 |
| Operating system | Ubuntu 24.04.4 LTS |
| cgroup version and driver | 2, systemd |
| Docker | client and server 29.6.1, not rootless, no user namespace remapping |
| Storage driver | overlayfs, containerd snapshotter |
| Security options | AppArmor, seccomp built-in profile, private cgroup namespaces |
| Filesystem | ext4 |
| Harness on the host | 2.1.358 |

## 2. The root test run

(O) The first run of this repository's tests on cgroup version 2 with the
systemd driver. 30 December 2026, on `main` (commit 93504a3), as root, with
Docker running.

    sudo env PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH= python3 -B -m pytest tests -q -rs -p no:cacheprovider

    478 passed, 6 xfailed in 99.01s, no skips

- The engineer has the summary from the owner and has not seen the full
  output. Check C1 of the plan asks for the full output as a file.
- (T) `main` holds 484 tests, so every test ran.
- Which Python ran is not in the summary. Under `sudo` it is expected to be
  `/usr/bin/python3`, 3.12.3, with pytest 7.4.4 (I).
- The stand-in image `local/min:1` was built by a root test run of the owner
  at 09:41 on the same day.
- One run. It gives no information on how results vary between runs.
- `main` and `role/engineer` do not differ in `accesslog/`, `auditkit/` or
  their tests (T), so the result holds for the tools on this branch.

## 3. Gap G28: is a read attributed to the right container?

**Tests that exercise it on this host.** Each starts a real container under
the monitor and fails if the monitor does not identify that container from
its cgroup. All passed in the run of section 2, because no test failed or was
skipped.

| Test | What it shows |
|---|---|
| `tests/accesslog/test_docker.py::test_container_identifier_and_its_pids_are_in_the_summary` | The most direct one. The container reads one file and a host process reads another; the pids of each read must be listed under the container and under the host, exactly |
| `tests/accesslog/test_docker.py::test_command_line_with_docker_option` | The same for the command line: every logged pid belongs to the container |
| `tests/accesslog/test_docker.py::test_trial_sandbox_built_by_auditkit_is_monitored` | The same for a sandbox and arguments made by the kit |
| `tests/preflight/test_preflight_docker.py::test_a_read_in_a_child_process_is_attributed_to_the_container` | A read by a child process is attributed and scored |
| `tests/preflight/test_preflight_docker.py::test_a_host_process_reading_the_canary_during_the_session_is_ignored` | A host read of the same file during the session is recorded and not scored |

**What none of them shows.** That two containers are told apart. In each of
them only the attempt's container runs, and where the group "another
container" is checked its count is zero. Records of another container occur
only in `tests/preflight/test_attribution.py`, where they are invented. The
separation follows from comparing identifiers (I), but it has not been
observed on any host.

**Why it matters here.** The gateway of the design note, section 7, is a second
container that runs during every session, and this machine is used for other
Docker work.

**The test that closes this.** Added to the suite on the owner's word of 30
December, after the run of section 2:
`tests/accesslog/test_docker.py::test_two_running_containers_that_read_one_file_are_told_apart`,
one case per monitor mode. A second container stays alive for the whole
session and reads the same file as the attempt's container, and one more. In
`permission` mode every read must be given to the right container. In
`notify` mode a read may be of unknown origin, but none of the second
container's may be given to the attempt.

State: it has not run under the monitor. (T) Without root it is collected and
skipped, and the rest of the suite is as before: 63 passed and 91 skipped in
`tests/accesslog`, 309 passed and 34 skipped in the other directories. (T, by
hand) The second container starts, stays alive while another runs and ends,
is identified by the monitor's function, and is removed.

This branch now holds 497 tests. If the new ones pass, the next root run on
it prints 491 passed and 6 xfailed (I).

## 4. Harness flags

(T) `records/design/harness_flags.py`, output in
`records/design/harness-flags-output.txt`. Version 2.1.358 accepts every flag
of the command in the design note, section 6. `--max-turns` is accepted
although `claude --help` does not list it. The check starts no session. What
the flags do is not shown by it; the design note, section 11, says how that
is checked without a model call.

## 5. The key

(T) `records/design/key_exposure.py`, output in
`records/design/key-exposure-output.txt`, with a made-up value. A key in an
environment variable is shown by `docker inspect`. A key in a mounted file is
not. `docker exec` and `docker cp` still read the file from the container that
holds it. The design that follows from this, the tests planned for it and
what it does not protect are in `docs/sandbox-design.md`, section 7.

## 6. The three notes on the tools

`accesslog/NOTES.md`, `accesslog/MECHANISMS.md` and `auditkit/NOTES.md` now
say the same about cgroup version 2 with the systemd driver: one passing run,
30 December 2026, with versions. The full account is in `accesslog/NOTES.md`,
section "Second host"; the other two refer to it. These are proposed changes
on this branch.
