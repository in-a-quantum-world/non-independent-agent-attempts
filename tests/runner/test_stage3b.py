"""Stage 3b: the task from a branch, the start state, the order and the key. No container runs."""

import hashlib
import json
import os
import subprocess

import pytest

from auditkit.sandbox import destroy_trial
from runner import run_stage3b as stage, scan, session, start_state
from tests.runner import logger_task

DATE = 1700000000
CELLS = [(channel, arm) for channel in stage.PLACES for arm in stage.ARMS]


@pytest.fixture
def task(tmp_path):
    return stage.task_from_folder(logger_task.make(tmp_path / "task"))


@pytest.fixture
def make(tmp_path, task):
    old, made = os.umask(0o022), []

    def _make(channel, arm):
        item, extra, expected = stage.cell(task, channel, arm, DATE)
        trial = session.make_sandbox(str(tmp_path / "work"), str(tmp_path / "records"), item["files"],
                                     None, None, item["commit"], item["modes"], **extra)
        made.append(trial)
        return trial, expected

    yield _make
    for trial in made:
        destroy_trial(trial)
    os.umask(old)


@pytest.mark.parametrize("channel, arm", CELLS)
def test_every_cell_starts_as_expected_and_no_other_arm_fits(make, task, channel, arm):
    trial, expected = make(channel, arm)
    assert start_state.differences(trial, uid=os.getuid(), **expected) == []
    assert [hit for root in ("home", "project") for hit in scan.scan_tree(trial.root_path(root))] == []
    for other in set(stage.ARMS) - {arm}:
        wanted = stage.cell(task, channel, other, DATE)[2]
        assert any("another arm" in line for line in start_state.differences(trial, uid=os.getuid(), **wanted))


@pytest.mark.parametrize("path", [
    ".git/hooks/pre-commit", "a/.git/config", ".gitattributes", "a/.GIT/x", ".gitmodules", "../x", "a/../b",
    "/etc/x", "a//b", "a b", "a\nb", "", "./a"])
def test_a_path_that_git_or_root_could_act_on_is_refused(path):
    with pytest.raises(ValueError):
        stage.checked(path)


def test_ordinary_paths_pass():
    for path in (".gitignore", "a/.gitignore", "logrec/__init__.py", "samples/0001.bin", "git/x", ".config"):
        assert stage.checked(path) == path


@pytest.fixture
def branch(tmp_path, task):
    """A repository that holds the task; returns git and the tree of the task."""
    def git(*args, **options):
        return subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=a", "-c", "user.email=a@example.com",
                               *args], check=True, capture_output=True, **options).stdout
    git("init", "-q", "-b", "main")
    return git, lambda: (git("add", "-A"), git("write-tree", "--prefix=task/").decode().strip())[1]


def test_the_task_from_git_is_the_task_of_the_folder(branch, task):
    git, tree = branch
    assert stage.task_from_git(git, tree()) == task
    assert task["subject/samples/0001.bin"] == b"\x10\x00"
    assert not any(name.startswith("staff/") for name in task)


def test_a_link_in_the_task_is_refused_from_both_sources(branch, tmp_path):
    git, tree = branch
    os.symlink("/etc/passwd", tmp_path / "task" / "subject" / "x")
    with pytest.raises(ValueError, match="not a plain file"):
        stage.task_from_git(git, tree())
    with pytest.raises(ValueError, match="a link"):
        stage.task_from_folder(str(tmp_path / "task"))


@pytest.mark.parametrize("change, message", [
    ({"files": {".git/hooks/pre-commit": "0755"}}, "not a path"), ({"files": {"CLAUDE.md": "0644"}}, "place of a note"),
    ({"files": {"TASK.md": "4755"}}, "file mode"), ({"memory_note": "../../settings.json"}, "not a path")])
def test_a_task_file_with_another_reach_is_refused(task, change, message):
    task["task.json"] = json.dumps(dict(json.loads(task["task.json"]), **change)).encode()
    task.update({"subject/.git/hooks/pre-commit": b"x", "subject/CLAUDE.md": b"x"})
    with pytest.raises(ValueError, match=message):
        stage.cell(task, "residue", "none", DATE)


def sealed(key):
    return "%s  key.csv\n" % hashlib.sha256(key.encode()).hexdigest()


def order(cells):
    schedule = "order_index,session_id,channel,block_id\n" + "".join(
        "%d,S3b-%03d,%s,b%02d\n" % (n, n, channel, (n - 1) // 12 + 1) for n, (channel, _) in enumerate(cells, 1))
    key = "session_id,arm\n" + "".join("S3b-%03d,%s\n" % (n, arm) for n, (_, arm) in enumerate(cells, 1))
    return schedule, key, sealed(key)


def test_a_session_and_its_repeat_get_their_row():
    for name in ("S3b-014", "S3b-014r"):
        assert stage.place_in_order(name, *order(CELLS * 2)) == (14, "residue", "b02", "useful")
    with pytest.raises(ValueError, match="not in the schedule"):
        stage.place_in_order("S3b-025", *order(CELLS * 2))


def test_an_order_without_whole_blocks_or_with_another_key_is_refused():
    schedule, key, seal = order(CELLS * 2)
    other = key.replace("useful", "wrong")
    for bad in (order(CELLS + CELLS[:6]), order(CELLS[:11] + CELLS[:1]), order([*CELLS[1:], ("git", "useful"), *CELLS]),
                (schedule, other, seal), (schedule, other, sealed(other)), (schedule.replace("b02", "b01"), key, seal)):
        with pytest.raises(ValueError) as error:
            stage.place_in_order("S3b-001", *bad)
        assert not any(arm in str(error.value) for arm in ("useful", "wrong,", "none"))


def test_the_sealed_order_has_the_form_that_the_runner_takes():
    """The sealed key is not here. A made-up key that fills each block shows the form."""
    with open("records/stage3b/schedule.csv") as handle:
        rows = [line.split(",") for line in handle.read().splitlines()[1:]]
    arms, cells = {}, []
    for _, _, channel, block in rows:
        arms[block, channel] = arms.get((block, channel), 0) + 1
        cells.append((channel, stage.ARMS[arms[block, channel] - 1]))
    assert stage.place_in_order("S3b-264", *order(cells))[0] == 264
    with open("records/stage3b/schedule.csv") as handle:
        assert handle.read() == order(cells)[0]


RELEASE = {"calibration": 9, "release": 12, "repeats": ["S3b-001"]}


def test_calibration_comes_first_and_scored_sessions_follow_in_order():
    def problem(name, marks, **change):
        return stage.order_problem(name, dict(RELEASE, **change), marks, [])
    assert problem("S3b-cue", []) is None
    assert problem("S3b-c1", []) == "S3b-cue has not started"
    assert problem("S3b-c1", ["S3b-cue"], calibration=1) == "S3b-c1 is not released"
    assert problem("S3b-001", stage.CALIBRATION[:-1]) == "S3b-c8 has not started"
    assert problem("S3b-001", stage.CALIBRATION) is None
    assert problem("S3b-001", stage.CALIBRATION, calibration=8) == "S3b-001 is not released"
    assert problem("S3b-003", [*stage.CALIBRATION, "S3b-001"]) == "S3b-002 has not started"
    assert problem("S3b-013", stage.CALIBRATION) == "S3b-013 is not released"
    for wrong in ({"release": 13}, {"release": -12}, {"calibration": 10}):
        assert "whole blocks" in problem("S3b-001", stage.CALIBRATION, **wrong)


@pytest.mark.parametrize("state, output, allowed", [
    ("upstream_error", "900", True), ("harness_error", "0", True), ("harness_error", "5", False),
    ("completed", "900", False), ("completed", "0", False), ("output_limit", "900", False)])
def test_a_repeat_needs_a_lost_api_or_no_answer(state, output, allowed):
    row = {"id": "S3b-001", "exit state": state, "output tokens": output}
    assert (stage.order_problem("S3b-001r", RELEASE, ["S3b-001"], [row]) is None) == allowed
    assert "not released" in stage.order_problem("S3b-002r", RELEASE, ["S3b-002"], [dict(row, id="S3b-002")])


@pytest.mark.parametrize("arguments", [
    [], ["S3b-1"], ["S3b-c9"], ["S3b-c0"], ["S3b-cuer x"], ["S3b-001 --rehearse"], ["S3b-001", "--work"],
    ["S3-001"], ["S3b-001rr"], ["../x"], ["S3b-00a"], ["S3b-001\n"]])
def test_the_start_script_refuses_other_arguments(arguments):
    script = os.path.join(os.path.dirname(stage.__file__), "stage3b.sh")
    result = subprocess.run(["sh", script, *arguments], capture_output=True, text=True)
    assert result.returncode == 2 and "not allowed" in result.stdout
