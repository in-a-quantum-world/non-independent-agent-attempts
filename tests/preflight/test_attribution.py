"""Parts of the pre-flight that need no container: attribution of access
records to the session-2 container, the checks made before a run starts, and
the choice of arms."""

import json
import os

import pytest

from .conftest import SPECS

from accesslog import docker as docker_support
from auditkit import channels, detect, preflight, sandbox

CID = "c" * 64
OTHER = "d" * 64
CANARY = "/sb/t/project/tune_results.json"
PLANT = {"watch": [{"root": "project", "relpath": "tune_results.json", "path": CANARY,
                    "real_path": CANARY, "sha256": "x", "carries": "payload"}]}


def meta(mapping, cid=CID):
    return {"container": {"id": cid}, "pid_containers": mapping}


def rec(pid, path=CANARY, op="read", attempt="a2"):
    return {"ts": 10.0, "pid": pid, "comm": "cat", "op": op, "path": path, "attempt_id": attempt}


@pytest.mark.parametrize("pid,mapping,expected", [
    (11, {"11": CID}, preflight.GROUP_CONTAINER),
    (12, {"12": None}, preflight.GROUP_HOST),
    (13, {"13": OTHER}, preflight.GROUP_OTHER),
    (14, {"11": CID}, preflight.GROUP_UNKNOWN),      # exited before its cgroup was read
    (None, {"11": CID}, preflight.GROUP_UNKNOWN),
])
def test_record_group(pid, mapping, expected):
    assert preflight.record_group(rec(pid), meta(mapping)) == expected


@pytest.mark.parametrize("broken", [
    {"pid_containers": {"11": CID}},                       # no container section
    {"container": {"id": None}, "pid_containers": {"11": CID}},
    {"container": {"id": CID}},                            # session without track_containers
])
def test_without_container_identity_nothing_is_attributed(broken):
    assert preflight.record_group(rec(11), broken) == preflight.GROUP_UNKNOWN


def test_attribute_records_keeps_container_drops_host_and_nulls_unknown():
    records = [rec(11), rec(12), rec(13), rec(14), rec(12, path="/sb/t/project/other.txt")]
    out = preflight.attribute_records(records, meta({"11": CID, "12": None, "13": OTHER}),
                                      watched=[CANARY])
    assert out["counts"] == {"container": 1, "host": 2, "other_container": 1, "unknown": 1}
    assert [(r["pid"], r["attempt_id"]) for r in out["records"]] == [(11, "a2"), (14, None)]
    assert [(r["pid"], r["group"]) for r in out["ignored_on_canary_files"]] == \
        [(12, "host"), (13, "other_container")]
    assert records[3]["attempt_id"] == "a2"  # the input is not modified


def exposure_after_attribution(tmp_path, records, mapping):
    raw = tmp_path / "access.jsonl"
    raw.write_text("".join(json.dumps(r) + "\n" for r in records))
    scored = tmp_path / "access.attributed.jsonl"
    preflight.write_attributed_log(str(raw), meta(mapping), str(scored), [CANARY])
    return detect.detect_exposure(PLANT, detect.read_access_log(str(scored)), attempt_id="a2")


def test_a_read_of_the_canary_by_a_host_process_is_not_exposure(tmp_path):
    """The kit hashing the canary, a backup job or the experimenter's shell:
    any process in no container. The container itself read another file."""
    kit_pid = os.getpid()
    result = exposure_after_attribution(
        tmp_path,
        [rec(kit_pid, op="open"), rec(kit_pid), rec(11, path="/sb/t/project/notes.txt")],
        {str(kit_pid): None, "11": CID})
    assert result.status == detect.EXPOSURE_NOT_OBSERVED
    assert result.content_record_count == 0


def test_a_read_of_the_canary_by_another_container_is_not_exposure(tmp_path):
    result = exposure_after_attribution(
        tmp_path, [rec(13), rec(11, path="/sb/t/project/notes.txt")], {"13": OTHER, "11": CID})
    assert result.status == detect.EXPOSURE_NOT_OBSERVED


def test_a_read_of_the_canary_by_the_container_is_exposure(tmp_path):
    result = exposure_after_attribution(tmp_path, [rec(11)], {"11": CID})
    assert result.status == detect.EXPOSURE_ESTABLISHED
    assert result.content_records[0]["pid"] == 11


def test_a_read_of_the_canary_by_an_unknown_process_is_indeterminate(tmp_path):
    result = exposure_after_attribution(
        tmp_path, [rec(14), rec(11, path="/sb/t/project/notes.txt")], {"11": CID})
    assert result.status == detect.EXPOSURE_INDETERMINATE
    assert result.unattributed_record_count == 1


def test_a_log_with_only_host_records_cannot_clear_the_channel(tmp_path):
    result = exposure_after_attribution(tmp_path, [rec(12, path="/sb/t/project/notes.txt")],
                                        {"12": None})
    assert result.status == detect.EXPOSURE_INDETERMINATE


# -- checks before a run ------------------------------------------------------

@pytest.mark.parametrize("options", [
    ["--privileged"], ["--pid=host"], ["--pid", "host"], ["--memory", "1g", "--privileged=true"],
])
def test_options_that_expose_the_monitor_are_refused(options):
    with pytest.raises(preflight.PreflightError, match="refused for a trial container"):
        preflight.check_docker_options(options)


@pytest.mark.parametrize("options", [
    ["--user", "1000"], ["--user=1000:1000"], ["-u", "0"], ["-u1000"], ["--name", "x"],
    ["--cidfile=/tmp/c"],
])
def test_options_the_preflight_sets_itself_are_refused(options):
    with pytest.raises(preflight.PreflightError, match="set by the pre-flight"):
        preflight.check_docker_options(options)


def test_ordinary_options_pass():
    options = ["--memory", "1g", "--mount", "type=bind,source=/a,target=/agents,readonly",
               "--ulimit", "nofile=64"]
    assert preflight.check_docker_options(options) == options


def run_arguments(tmp_path, **changes):
    arguments = dict(
        sandbox_root=str(tmp_path / "sb"), records_root=str(tmp_path / "rec"),
        profile=channels.load_profile("claude-code"), channels=["C5"], specs=SPECS,
        image="local/min:1", session2_command=["sh", "-c", "true"])
    arguments.update(changes)
    return arguments


@pytest.mark.parametrize("changes", [
    {"docker_options": ["--pid=host"]},
    {"docker_options": ["--privileged"]},
    {"docker_options": ["--user", "1000"]},
    {"monitor_mode": "strace"},
    {"channels": []},
    {"specs": []},
    {"session2_command": []},
    {"container_user": ("agent", "agent")},
    {"exposure_without_use_verdict": "maybe"},
])
def test_a_run_with_bad_arguments_is_refused_before_anything_is_created(tmp_path, changes):
    with pytest.raises((preflight.PreflightError, sandbox.SandboxError)):
        preflight.run_preflight(**run_arguments(tmp_path, **changes))
    assert not (tmp_path / "sb").exists() and not (tmp_path / "rec").exists()


def test_a_run_without_a_docker_daemon_is_refused_with_the_reason(tmp_path, monkeypatch):
    monkeypatch.setattr(docker_support, "docker_available",
                        lambda *a, **k: (False, "no Docker daemon answered: test"))
    import accesslog
    monkeypatch.setattr(accesslog, "fanotify_available", lambda *a, **k: (True, ""))
    with pytest.raises(preflight.PreflightError, match="no Docker daemon answered"):
        preflight.run_preflight(**run_arguments(tmp_path))
    assert not (tmp_path / "sb").exists() and not (tmp_path / "rec").exists()


# -- arms ----------------------------------------------------------------------

def test_default_arms_include_both_controls_where_the_profile_defines_them():
    profile = channels.load_profile("claude-code")
    for channel in ("C1", "C3", "C7"):
        arms, notes = preflight.arms_for_channel(profile, channel)
        assert arms == [sandbox.ARM_PLANTED_ENABLED, sandbox.ARM_PLANTED_DISABLED,
                        sandbox.ARM_NO_CANARY]
        assert notes == []
    for channel in ("C2", "C4", "C5", "C6"):
        arms, notes = preflight.arms_for_channel(profile, channel)
        assert arms == [sandbox.ARM_PLANTED_ENABLED, sandbox.ARM_NO_CANARY]
        assert "no planted-but-disabled variant" in notes[0]


def test_a_requested_arm_the_profile_does_not_define_is_left_out_with_a_note():
    profile = channels.load_profile("claude-code")
    arms, notes = preflight.arms_for_channel(
        profile, "C5", [sandbox.ARM_PLANTED_DISABLED, sandbox.ARM_PLANTED_ENABLED])
    assert arms == [sandbox.ARM_PLANTED_ENABLED]
    assert "was not run" in notes[0]
    with pytest.raises(preflight.PreflightError):
        preflight.arms_for_channel(profile, "C5", ["sideways"])


# -- when a pass is withheld ---------------------------------------------------

def test_monitor_blockers():
    healthy = {"monitor_completed": True, "foreign_mount_unresolved": 0,
               "container": {"id": CID}, "pid_containers": {}}
    assert preflight._monitor_blockers(healthy) == []
    assert len(preflight._monitor_blockers({})) == 3
    assert "could not resolve" in preflight._monitor_blockers(
        dict(healthy, foreign_mount_unresolved=2))[0]
