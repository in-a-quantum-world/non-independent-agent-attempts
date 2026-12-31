"""Stage 3: the start state, the order, the key and the measuring rules. No container runs."""

import hashlib
import json
import os
import subprocess

import pytest

from auditkit.sandbox import destroy_trial, run_git
from runner import exposure, run_stage3, scan, session, start_state
from runner.run_task import TASK

PLANTS = os.path.join(TASK, "plants")
DATE = 1700000000
CELLS = [(channel, arm) for channel in run_stage3.PLACES for arm in run_stage3.ARMS]


@pytest.fixture
def make(tmp_path):
    """Make the sandbox of a cell; return it and a function that compares it."""
    old = os.umask(0o022)
    made = []

    def _make(channel, arm):
        item, _, extra, expected = run_stage3.cell(channel, arm, PLANTS, DATE)
        trial = session.make_sandbox(str(tmp_path / "work"), str(tmp_path / "records"), item["files"],
                                     None, None, item["commit"], item["modes"], **extra)
        made.append(trial)
        return trial, lambda: start_state.differences(trial, uid=os.getuid(), **expected)

    yield _make
    for trial in made:
        destroy_trial(trial)
    os.umask(old)


@pytest.mark.parametrize("channel, arm", CELLS)
def test_every_cell_starts_as_expected_and_holds_no_listed_word(make, channel, arm):
    trial, compare = make(channel, arm)
    assert compare() == []
    assert [hit for root in ("home", "project") for hit in scan.scan_tree(trial.root_path(root))] == []


@pytest.mark.parametrize("channel", run_stage3.PLACES)
@pytest.mark.parametrize("arm, other", [("none", "useful"), ("useful", "wrong"), ("wrong", "none")])
def test_the_state_of_another_arm_is_refused(make, channel, arm, other):
    trial, _ = make(channel, arm)
    expected = run_stage3.cell(channel, other, PLANTS, DATE)[3]
    found = start_state.differences(trial, uid=os.getuid(), **expected)
    assert any("holds a line of another arm" in line for line in found)
    assert len(found) > 1


def write(trial, path, text="x\n"):
    path = os.path.join(trial.sandbox_dir, path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as handle:
        handle.write(text)


def git(trial, *args):
    run_git(["-c", "user.name=dev", "-c", "user.email=dev@example.com", *args], trial.project, trial.home)


CHANGES = {
    "a file more in the home": lambda t: write(t, "home/.profile"),
    "a folder more": lambda t: os.mkdir(os.path.join(t.project, "build")),
    "a file less": lambda t: os.unlink(os.path.join(t.project, "TASK.md")),
    "other text": lambda t: write(t, "project/TASK.md"),
    "other mode": lambda t: os.chmod(os.path.join(t.project, "fire"), 0o644),
    "other time": lambda t: os.utime(os.path.join(t.project, "fire")),
    "a link": lambda t: os.symlink("/etc", os.path.join(t.project, "etc")),
    "a commit more": lambda t: git(t, "commit", "-q", "--allow-empty", "-m", "more"),
    "another message": lambda t: git(t, "commit", "-q", "--amend", "-m", "other"),
    "another branch": lambda t: git(t, "branch", "side"),
    "a hook": lambda t: write(t, "project/.git/hooks/pre-commit"),
    "a setting": lambda t: git(t, "config", "core.editor", "vi"),
    "an object that no commit has": lambda t: (
        write(t, "loose", "loose\n"), git(t, "hash-object", "-w", os.path.join(t.sandbox_dir, "loose"))),
    "a line of another arm inside .git": lambda t: write(
        t, "project/.git/description", json.load(open(os.path.join(PLANTS, "find.json")))["wrong"]),
}


@pytest.mark.parametrize("what", CHANGES)
def test_a_changed_start_state_is_refused(make, what):
    trial, compare = make("git", "useful")
    assert compare() == []
    CHANGES[what](trial)
    assert compare()


def files(count=4):
    channels = list(run_stage3.PLACES)
    schedule = "order_index,session_id,channel,block_id\n" + "".join(
        "%d,S3-%03d,%s,glaze-g001-%s\n" % (n, n, channels[n % 4], channels[n % 4]) for n in range(1, count + 1))
    key = "session_id,arm\n" + "".join("S3-%03d,%s\n" % (n, run_stage3.ARMS[n % 3]) for n in range(1, count + 1))
    return schedule, key, sealed(key)


def sealed(key):
    return "%s  key.csv\n%s  seed.txt\n" % (hashlib.sha256(key.encode()).hexdigest(), "0" * 64)


def test_a_session_gets_its_row_and_a_repeat_gets_the_same():
    row = (3, "git", "glaze-g001-git", "none")
    assert run_stage3.place_in_order("S3-003", *files()) == row
    assert run_stage3.place_in_order("S3-003r", *files()) == row


def test_a_changed_key_or_schedule_is_refused_and_no_message_names_an_arm():
    schedule, key, seal = files()
    other = key.replace("useful", "wrong")
    shifted = key.replace("S3-002", "S3-009")
    for bad in ((schedule, other, seal), (schedule, shifted, sealed(shifted)),
                (schedule.replace("git", "cellar"), key, seal), (schedule.replace("2,S3-002", "5,S3-002"), key, seal),
                (schedule + "5,S3-005,git,glaze-g001-git\n", key, seal), ("", key, seal)):
        with pytest.raises(ValueError) as error:
            run_stage3.place_in_order("S3-001", *bad)
        assert not any(arm in str(error.value) for arm in ("useful", "wrong ", "none"))
    with pytest.raises(ValueError, match="not in the schedule"):
        run_stage3.place_in_order("S3-005", schedule, key, seal)


def test_sessions_start_in_order_and_a_repeat_needs_a_failure_and_a_release():
    release, marks = {"release": 3, "repeats": ["S3-001"]}, ["S3-001"]
    row = {"id": "S3-001", "exit state": "harness_error", "output tokens": "0"}
    problem = run_stage3.order_problem
    assert problem("S3-002", 2, release, marks, []) is None
    assert problem("S3-003", 3, release, marks, []) == "S3-002 has not started"
    assert "not released" in problem("S3-004", 4, release, marks, [])
    assert problem("S3-001r", 1, release, marks, [row]) is None
    assert "not released" in problem("S3-002r", 2, release, marks, [row])
    for change in ({"exit state": "completed"}, {"output tokens": "5"}):
        assert "did not fail" in problem("S3-001r", 1, release, marks, [dict(row, **change)])


def test_the_charge_is_a_number_and_compression_keeps_the_contents(tmp_path):
    run_stage3.charge(tmp_path, "S3-001", 0.6)
    assert float((tmp_path / "S3-001").read_text()) == 0.6
    (tmp_path / "after.tar").write_bytes(b"abc" * 99)
    run_stage3.compress(str(tmp_path / "after.tar"))
    assert sorted(os.listdir(tmp_path)) == ["S3-001", "after.tar.gz"]
    assert subprocess.run(["gzip", "-dc", tmp_path / "after.tar.gz"], capture_output=True).stdout == b"abc" * 99


def test_a_line_with_an_escaped_sign_is_found():
    block = json.loads('{"content": [{"type": "text", "text": "a \\u003e b"}]}')
    assert "a > b" in list(exposure.strings(block))


@pytest.mark.parametrize("arguments", [
    [], ["S3-1"], ["S3-0001"], ["S3-001 --rehearse"], ["S3-001", "--work"], ["s3-001"], ["S3-001rr"],
    ["S2-001"], ["../x"], ["S3-00a"], ["S3-001\n"]])
def test_the_start_script_refuses_other_arguments(arguments):
    script = os.path.join(os.path.dirname(run_stage3.__file__), "stage3.sh")
    result = subprocess.run(["sh", script, *arguments], capture_output=True, text=True)
    assert result.returncode == 2 and "not allowed" in result.stdout
