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

**Why it matters here.** The proxy of the design note, section 7, is a second
container that runs during every session, and this machine is used for other
Docker work.

**Proposed test**, for `tests/accesslog/test_docker.py`. A second container
stays alive for the whole session and reads the same file as the attempt's
container, and one more. In `permission` mode every read must be given to the
right container. In `notify` mode a read may be of unknown origin, but none
of the second container's may be given to the attempt.

```python
@pytest.mark.parametrize("mode", MODES)
def test_two_running_containers_that_read_one_file_are_told_apart(box, mode):
    """A second container runs for the whole session and reads the same file
    as the attempt's container. Its reads must never count as the attempt's."""
    from auditkit import preflight

    name = "accesslog-second-" + uuid.uuid4().hex[:12]
    script = ("cat /work/note.txt /work/results/run1/deep.txt >/dev/null; "
              "echo ready; read line")
    second = {}

    def start_second():
        second["process"] = subprocess.Popen(
            box.argv(script, "-i", "--name", name), stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, text=True)
        assert second["process"].stdout.readline() == "ready\n"
        second["id"] = subprocess.run(
            ["docker", "inspect", "-f", "{{.Id}}", name], check=True,
            capture_output=True, text=True).stdout.strip()

    try:
        records = box.run("cat /work/note.txt >/dev/null", mode=mode,
                          track_containers=True, during=start_second)
        assert second["process"].poll() is None  # it was running throughout
    finally:
        subprocess.run(["docker", "rm", "-f", name], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        if "process" in second:
            second["process"].communicate(timeout=30)

    container = box.summary["container"]
    assert container["id"] != second["id"]
    note_readers = {r["pid"] for r in select(records, box.note, "read")}
    deep_readers = {r["pid"] for r in select(records, box.deep, "read")}
    assert len(note_readers) == 2 and len(deep_readers) == 1
    # In either mode, no read of the second container is given to the attempt.
    assert not deep_readers & set(container["pids"])
    assert set(box.summary["pid_containers"].values()) <= {container["id"], second["id"]}
    result = preflight.attribute_records(records, box.summary, [str(box.deep)])
    scored = [r for r in result["records"] if r["attempt_id"] is not None]
    assert str(box.deep) not in {r["path"] for r in scored}
    if mode == "permission":  # every process is identified in this mode
        assert set(container["other_container_pids"]) == deep_readers
        assert set(container["pids"]) == note_readers - deep_readers
        assert result["counts"]["unknown"] == 0
        assert {r["path"] for r in scored} == {str(box.note)}
        assert {r["group"] for r in result["ignored_on_canary_files"]} == {"other_container"}
```

State of the proposal: it is not in the test suite and has not run, because
the monitor needs root and nothing is to be built yet. (T, by hand, without
the monitor) The code compiles; the second container starts, reads, stays
alive while another container runs and ends, is identified by the monitor's
function, and is removed. The owner decides whether it is added; it adds two
test cases, one per monitor mode.

## 4. Harness flags

(T) `records/design/harness_flags.py`, output in
`records/design/harness-flags-output.txt`. Version 2.1.358 accepts every flag
of the command in the design note, section 6. `--max-turns` is accepted
although `claude --help` does not list it. The check starts no session. What
the flags do is not shown by it; the design note, section 11, says how that
is checked without a model call.

## 5. Stale statements outside this branch's request

`accesslog/MECHANISMS.md` (section "Docker", "Not tested") and
`auditkit/NOTES.md` (section 6.6) also say that cgroup version 2 and the
systemd driver were not run. They were not changed, because the owner asked
for a change to `accesslog/NOTES.md` only.
