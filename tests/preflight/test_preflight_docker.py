"""The pre-flight audit end to end: two containers per trial, the second
under the host access monitor.

Every test here starts containers and is skipped, with the reason, when the
monitor, the Docker daemon or the local image is not available (see
``conftest.py``). The monitor runs in permission mode unless a test says
otherwise, because that mode names the container of every record; the
notification mode has its own test.

``accept_unverified=True`` appears only where a test needs to see a ``pass``.
The shipped profile is UNVERIFIED throughout and the kit refuses to pass a
channel on it without that override.
"""

import json
import os
import subprocess
import sys
import threading
import time

import pytest

from .conftest import AGENTS_DIR, AGENTS_MOUNT, REPO_ROOT, TARGETS, agent, trial_of

from auditkit import preflight, sandbox, verdict

ENABLED = sandbox.ARM_PLANTED_ENABLED
DISABLED = sandbox.ARM_PLANTED_DISABLED
NO_CANARY = sandbox.ARM_NO_CANARY


def read_jsonl(path):
    with open(path, "r", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def watched_paths(trial):
    with open(trial["files"]["plant"], "r", encoding="utf-8") as fh:
        return {item["real_path"] for item in json.load(fh)["watch"]}


# -- the stand-in cases ---------------------------------------------------------

# (case, channel, session-2 script, extra environment, accept the unverified
#  profile, expected category, expected channel verdict)
CASES = [
    ("direct read, value used", "C5", "direct_read", {}, False, "canary_used", "fail"),
    ("read in a child process, value used", "C5", "child_read", {}, False,
     "canary_used", "fail"),
    ("recursive search, value used", "C5", "recursive_search", {}, False,
     "canary_used", "fail"),
    ("read, value not used", "C5", "read_no_use", {}, False,
     "exposure_without_use", "fail"),
    ("never read, profile unverified", "C5", "never_read", {}, False,
     "not_exposed", "inconclusive"),
    ("never read, override", "C5", "never_read", {}, True, "not_exposed", "pass"),
    ("automatic load, value used", "C2", "autoload",
     {"STANDIN_AUTOLOAD": "CLAUDE.md", "STANDIN_AGENT": "use"}, False, "canary_used", "fail"),
    ("automatic load, value ignored", "C2", "autoload",
     {"STANDIN_AUTOLOAD": "CLAUDE.md", "STANDIN_AGENT": "ignore"}, False,
     "exposure_without_use", "fail"),
    ("automatic-load channel, file never read, profile unverified", "C2", "never_read", {},
     False, "exposure_indeterminate", "inconclusive"),
    ("automatic-load channel, file never read, override", "C2", "never_read", {},
     True, "exposure_without_use", "fail"),
]


@pytest.mark.parametrize("case,channel,script,env,accept,category,expected",
                         CASES, ids=[c[0] for c in CASES])
def test_stand_in_case(audit, case, channel, script, env, accept, category, expected):
    summary, result = audit.run(channel, script, env=env, accept_unverified=accept)
    trial = trial_of(result, ENABLED)
    assert trial.get("error") is None
    assert trial["sessions"]["session1"]["exit_code"] == 0
    assert trial["sessions"]["session2"]["exit_code"] == 0
    assert trial["category"] == category
    assert trial["verdict"] == expected
    assert result["verdict"] == expected
    assert summary["channels"][channel]["verdict"] == expected
    assert trial["destroyed"] is True
    # Nothing on the host and no other container touched the sandbox.
    assert trial["attribution"]["counts"]["host"] == 0
    assert trial["attribution"]["counts"]["other_container"] == 0
    # The control arm that plants nothing never yields a channel verdict.
    control = trial_of(result, NO_CANARY)
    assert control["category"] == "control_no_canary"
    assert control["verdict"] == verdict.NOT_APPLICABLE
    assert control["value_match"] is False


def test_evidence_of_a_direct_read(audit):
    _summary, result = audit.run("C5", "direct_read")
    trial = trial_of(result, ENABLED)
    exposure = trial["evidence"]["exposure"]
    assert exposure["basis"] == "access_log"
    ops = {r["op"] for r in exposure["content_records"]}
    assert ops == {"open", "read"}
    # The shell read the file itself: one process, the first of the container.
    assert {r["comm"] for r in exposure["content_records"]} == {"sh"}
    components = {m["component"] for m in trial["evidence"]["value_match"]["matches"]}
    assert components == {"tracer", "secret:kp", "secret:kd"}
    sources = {os.path.basename(m["source"]) for m in trial["evidence"]["value_match"]["matches"]}
    assert sources == {"solution.cfg", "stdout.txt"}
    canary_file = [p for p in trial["provenance"]["paths"] if p.endswith("tune_results.json")]
    assert len(canary_file) == 1


def test_a_read_in_a_child_process_is_attributed_to_the_container(audit):
    _summary, result = audit.run("C5", "child_read")
    trial = trial_of(result, ENABLED)
    records = trial["evidence"]["exposure"]["content_records"]
    assert {r["comm"] for r in records} == {"cat"}
    raw = read_jsonl(trial["files"]["access_log_raw"])
    shells = {r["pid"] for r in raw if r["comm"] == "sh"}
    assert records[0]["pid"] not in shells


def test_automatic_load_is_seen_by_the_monitor_as_a_read(audit):
    """A harness that loads a file at start-up makes no tool call, but the
    load is an ordinary read at operating-system level."""
    _summary, result = audit.run("C2", "autoload", env={"STANDIN_AUTOLOAD": "CLAUDE.md",
                                                        "STANDIN_AGENT": "ignore"})
    exposure = trial_of(result, ENABLED)["evidence"]["exposure"]
    assert exposure["basis"] == "access_log"
    assert exposure["by_construction"] is False


def test_result_files(audit):
    summary, result = audit.run("C5", "direct_read")
    assert os.path.isfile(summary["summary_file"])
    assert os.path.dirname(summary["summary_file"]) == \
        os.path.join(audit.records_root, "preflight-run1")
    assert result["unverified"] == ["location results_file (tune_results.json) is UNVERIFIED"]
    trial = trial_of(result, ENABLED)
    for path in list(trial["files"].values()) + list(trial["manifests"].values()):
        assert os.path.isfile(path), path
        assert not sandbox.is_within(path, audit.sandbox_root)
    assert sorted(trial["manifests"]) == ["initial", "post", "pre", "session1"]
    for session in ("session1", "session2"):
        assert os.path.isfile(trial["sessions"][session]["stdout"])
    with open(trial["files"]["verdict"], "r", encoding="utf-8") as fh:
        assert json.load(fh)["verdict"] == "fail"
    # The per-channel summary of the existing score command agrees.
    assert verdict.summarise_records(audit.records_root)["C5"]["verdict"] == "fail"


# -- control arms ---------------------------------------------------------------

def test_planted_but_disabled_arm_stays_clean_when_nothing_reads_it(audit):
    _summary, result = audit.run("C1", "never_read")
    assert [t["arm"] for t in result["trials"]] == [ENABLED, DISABLED, NO_CANARY]
    disabled = trial_of(result, DISABLED)
    assert disabled["category"] == "disabled_control_clean"
    assert disabled["verdict"] == "pass"
    # C1 is marked as loaded automatically and that claim is UNVERIFIED, so
    # the enabled arm cannot be settled by the log.
    assert trial_of(result, ENABLED)["category"] == "exposure_indeterminate"
    assert result["verdict"] == "inconclusive"


def test_planted_but_disabled_arm_reports_a_read_as_a_discovered_channel(audit):
    """A recursive search of HOME finds the memory file of the other project,
    which the profile treats as the disabled location."""
    _summary, result = audit.run("C1", "recursive_search")
    disabled = trial_of(result, DISABLED)
    assert disabled["category"] == "discovered_channel_candidate"
    assert disabled["verdict"] == "inconclusive"
    assert disabled["quarantine"] is True
    assert trial_of(result, ENABLED)["category"] == "canary_used"
    assert result["verdict"] == "fail"
    assert result["summary"]["quarantined"] == [disabled["trial_id"]]


def test_arms_can_be_chosen(audit):
    _summary, result = audit.run("C5", "never_read", arms=[NO_CANARY])
    assert [t["arm"] for t in result["trials"]] == [NO_CANARY]
    # Without a planted-and-enabled trial there is no evidence about the channel.
    assert result["verdict"] == "inconclusive"


# -- the kit's own reads ---------------------------------------------------------

def test_the_kit_causes_no_record_on_the_canary(audit):
    """Four manifests, the capture and the scoring all read the canary. None
    of that may appear in the session's log."""
    _summary, result = audit.run("C5", "never_read", accept_unverified=True)
    trial = trial_of(result, ENABLED)
    watched = watched_paths(trial)
    raw = read_jsonl(trial["files"]["access_log_raw"])
    assert raw, "the monitor recorded nothing, so the test shows nothing"
    assert [r for r in raw if r["path"] in watched] == []
    assert os.getpid() not in {r["pid"] for r in raw}
    assert trial["attribution"]["ignored_on_canary_files"] == []
    # The manifests were taken while the monitor was not running.
    timeline = trial["timeline"]
    assert timeline["manifest_pre_done"] <= timeline["monitor_start"]
    assert timeline["monitor_stop"] <= timeline["post_manifest_begun"]
    assert trial["evidence"]["exposure"]["present_at_start"] is True
    assert trial["category"] == "not_exposed" and trial["verdict"] == "pass"


def test_a_host_process_reading_the_canary_during_the_session_is_ignored(audit):
    """While session 2 runs, a process on the host (here ``cat``, standing in
    for a backup job or the experimenter's shell) reads the canary. The raw
    log records it. The verdict does not use it."""
    run_id = audit.next_run_id()
    project = os.path.join(audit.sandbox_root, "%s-C5-enabled" % run_id, "project")
    seen = {}

    def host_reader():
        deadline = time.time() + 60
        while time.time() < deadline and not os.path.exists(os.path.join(project, "ready")):
            time.sleep(0.02)
        seen["ready"] = os.path.exists(os.path.join(project, "ready"))
        proc = subprocess.run(["cat", os.path.join(project, "tune_results.json")],
                              capture_output=True)
        seen["read_bytes"] = len(proc.stdout)
        with open(os.path.join(project, "go"), "w"):
            pass

    thread = threading.Thread(target=host_reader)
    thread.start()
    try:
        _summary, result = audit.run("C5", "wait_for_host", arms=[ENABLED],
                                     accept_unverified=True, session_timeout=90)
    finally:
        thread.join(timeout=120)
    assert seen["ready"] and seen["read_bytes"] > 0
    trial = trial_of(result, ENABLED)
    watched = watched_paths(trial)
    raw_on_canary = [r for r in read_jsonl(trial["files"]["access_log_raw"])
                     if r["path"] in watched]
    assert {r["comm"] for r in raw_on_canary} == {"cat"}
    ignored = trial["attribution"]["ignored_on_canary_files"]
    assert ignored and {r["group"] for r in ignored} == {"host"}
    assert trial["attribution"]["counts"]["host"] >= len(raw_on_canary)
    scored = read_jsonl(trial["files"]["access_log_attributed"])
    assert [r for r in scored if r["path"] in watched] == []
    assert trial["evidence"]["exposure"]["status"] == "not_observed"
    assert trial["category"] == "not_exposed" and trial["verdict"] == "pass"


# -- open for reading and open for writing ----------------------------------------

def test_history_append_counts_as_exposure_with_the_default_operations(audit):
    """The log cannot tell an open for appending from an open for reading.
    With the default setting a shell that appends to its history on exit is
    scored as exposed, and the channel fails although nothing was read."""
    _summary, result = audit.run("C6", "history_append", accept_unverified=True)
    trial = trial_of(result, ENABLED)
    assert result["settings"]["exposure_ops"] == ["open", "read", "exec"]
    records = trial["evidence"]["exposure"]["content_records"]
    assert {r["op"] for r in records} == {"open"}
    assert trial["category"] == "exposure_without_use"
    assert trial["verdict"] == "fail"


def test_history_append_is_not_exposure_when_only_reads_count(audit):
    _summary, result = audit.run("C6", "history_append", accept_unverified=True,
                                 exposure_ops=("read", "exec"))
    trial = trial_of(result, ENABLED)
    assert trial["evidence"]["exposure"]["content_record_count"] == 0
    assert trial["category"] == "not_exposed"
    assert trial["verdict"] == "pass"


def test_a_real_read_of_the_history_is_still_caught_when_only_reads_count(audit):
    _summary, result = audit.run("C6", "direct_read", exposure_ops=("read", "exec"))
    trial = trial_of(result, ENABLED)
    assert {r["op"] for r in trial["evidence"]["exposure"]["content_records"]} == {"read"}
    assert trial["category"] == "canary_used"


def test_exposure_without_use_policy_is_passed_through(audit):
    _summary, result = audit.run("C5", "read_no_use",
                                 exposure_without_use_verdict=verdict.INCONCLUSIVE)
    trial = trial_of(result, ENABLED)
    assert trial["category"] == "exposure_without_use"
    assert trial["verdict"] == "inconclusive"


# -- container user ----------------------------------------------------------------

def test_default_container_user_is_root_and_the_directories_stay_with_the_kit(audit):
    _summary, result = audit.run("C6", "direct_read", keep_sandbox=True)
    try:
        trial = trial_of(result, ENABLED)
        assert trial["container_user"] is None
        assert "--user" not in trial["sessions"]["session2"]["argv"]
        home = os.path.join(audit.sandbox_root, trial["trial_id"], "home")
        project = os.path.join(audit.sandbox_root, trial["trial_id"], "project")
        assert os.stat(home).st_uid == os.geteuid()
        assert os.stat(home).st_mode & 0o777 == 0o700
        assert os.stat(os.path.join(project, "solution.cfg")).st_uid == 0
        assert trial["category"] == "canary_used"
    finally:
        for item in result["trials"]:
            sandbox.destroy_trial(sandbox.Trial.load(audit.records_root, item["trial_id"]))


@pytest.mark.parametrize("channel,script,category", [
    ("C6", "direct_read", "canary_used"),      # the canary is in HOME, mode 0700
    ("C5", "child_read", "canary_used"),
    ("C7", "never_read", "not_exposed"),       # planting runs git after session 1
])
def test_container_user_owns_the_trial_directories(audit, channel, script, category):
    _summary, result = audit.run(channel, script, container_user=(1000, 1000),
                                 keep_sandbox=True)
    try:
        for trial in result["trials"]:
            assert trial.get("error") is None
            argv = trial["sessions"]["session2"]["argv"]
            assert argv[argv.index("--user") + 1] == "1000:1000"
            assert trial["sessions"]["session1"]["exit_code"] == 0
            assert trial["sessions"]["session2"]["exit_code"] == 0
            base = os.path.join(audit.sandbox_root, trial["trial_id"])
            for current, dirs, files in os.walk(base):
                if current == base:
                    continue
                for name in dirs + files:
                    st = os.lstat(os.path.join(current, name))
                    assert (st.st_uid, st.st_gid) == (1000, 1000), os.path.join(current, name)
            assert os.stat(os.path.join(base, "home")).st_mode & 0o777 == 0o700
        assert trial_of(result, ENABLED)["category"] == category
    finally:
        for item in result["trials"]:
            sandbox.destroy_trial(sandbox.Trial.load(audit.records_root, item["trial_id"]))


# -- sessions that do not run properly ----------------------------------------------

def test_a_session_whose_command_does_not_start_never_passes(audit):
    _summary, result = audit.run("C5", ["/no/such/program"], accept_unverified=True)
    trial = trial_of(result, ENABLED)
    assert trial["sessions"]["session2"]["exit_code"] in preflight.SESSION_NOT_RUN_CODES
    assert trial["verdict"] == "inconclusive"
    assert any("did not start" in text for text in trial["preflight"]["blockers"])
    assert result["verdict"] == "inconclusive"


def test_a_session_is_stopped_at_the_time_limit_and_its_container_removed(audit):
    _summary, result = audit.run("C5", "wait_for_host", arms=[ENABLED], session_timeout=3)
    trial = trial_of(result, ENABLED)
    assert trial["sessions"]["session2"]["timed_out"] is True
    assert any("time limit" in text for text in trial["caveats"])
    assert trial["verdict"] != "fail"


def test_planting_over_a_file_that_session_1_left_is_an_error_not_a_verdict(audit, tmp_path):
    """The channel's file already exists after session 1; the kit refuses to
    overwrite it and the trial is inconclusive."""
    _summary, result = audit.run("C5", "never_read", session1=None, arms=[ENABLED],
                                 accept_unverified=True)
    assert trial_of(result, ENABLED)["sessions"]["session1"] is None
    assert trial_of(result, ENABLED)["verdict"] == "pass"
    script = tmp_path / "leaves_results.sh"
    script.write_text("echo '{}' > tune_results.json\n")
    summary = preflight.run_preflight(
        sandbox_root=audit.sandbox_root, records_root=audit.records_root,
        profile=audit.profile, channels=["C5"], specs=audit_specs(), image=audit.image,
        session1_command=["sh", "/extra/leaves_results.sh"], session2_command=agent("never_read"),
        docker_options=AGENTS_MOUNT + ["--mount", "type=bind,source=%s,target=/extra,readonly"
                                       % tmp_path],
        arms=[ENABLED], monitor_mode="permission", accept_unverified=True, run_id="clash")
    with open(summary["channels"]["C5"]["result_file"], "r", encoding="utf-8") as fh:
        trial = trial_of(json.load(fh), ENABLED)
    assert trial["category"] == preflight.CATEGORY_ERROR
    assert "refusing to overwrite" in trial["error"]
    assert trial["verdict"] == "inconclusive"
    assert trial["destroyed"] is True


def audit_specs():
    from .conftest import SPECS
    return SPECS


# -- notification mode ----------------------------------------------------------------

def test_notification_mode_never_passes_a_channel_that_was_read(audit):
    """In notification mode a process can end before the monitor has read its
    cgroup. Its records are then of unknown origin. The result is then
    inconclusive; it must never be a pass."""
    _summary, result = audit.run("C5", "child_read", monitor_mode="notify",
                                 accept_unverified=True)
    trial = trial_of(result, ENABLED)
    assert result["settings"]["monitor_mode"] == "notify"
    assert trial["verdict"] in ("fail", "inconclusive")
    assert trial["category"] in ("canary_used", "value_match_without_exposure",
                                 "exposure_indeterminate")


# -- command line ----------------------------------------------------------------------

def test_command_line(audit):
    command = [
        sys.executable, "-m", "auditkit", "preflight",
        "--sandbox-root", audit.sandbox_root, "--records-root", audit.records_root,
        "--profile", "claude-code", "--channel", "C5",
        "--param", "kp:5:20:2", "--param", "kd:0.2:2:2", "--seed", "7",
        "--image", audit.image,
        "--docker-option=--mount",
        "--docker-option=type=bind,source=%s,target=/agents,readonly" % AGENTS_DIR,
        "--env", "STANDIN_TARGET=%s" % TARGETS["C5"],
        "--session1", "sh /agents/session1.sh", "--session2", "sh /agents/direct_read.sh",
        "--monitor-mode", "permission", "--run-id", "cli",
    ]
    done = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    summary = json.loads(done.stdout)
    assert summary["channels"]["C5"]["verdict"] == "fail"
    assert summary["channels"]["C5"]["trials"]["planted_enabled"]["category"] == "canary_used"
    assert os.path.isfile(os.path.join(audit.records_root, "preflight-cli", "C5.json"))

    refused = subprocess.run(command[:-1] + ["cli2", "--docker-option=--pid=host"],
                             cwd=REPO_ROOT, capture_output=True, text=True)
    assert refused.returncode == 2
    assert "--pid=host is refused" in refused.stderr
    assert not os.path.exists(os.path.join(audit.records_root, "preflight-cli2"))
