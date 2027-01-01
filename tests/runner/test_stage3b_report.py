"""What may start and what stops the run in Stage 3b. No container runs."""

import json
import os
import subprocess
import types

import pytest

from runner import run_session, run_stage3b as stage, stage3b_report
from tests.runner import logger_task
from tests.runner.test_stage3b import CELLS, order

LIMITS = {"turns": 60, "output": 40000, "cost": 1.2, "seconds": 1800}


@pytest.fixture
def start(tmp_path, monkeypatch):
    """A repository with a branch stage0. The function asks for a start; changes come first."""
    repo, marks = tmp_path / "repo", tmp_path / "marks"
    marks.mkdir()
    plain = lambda where, *args, text=True: subprocess.run(  # noqa: E731
        ["git", "-C", where, "-c", "user.name=a", "-c", "user.email=a@example.com", *args], capture_output=True, text=text)
    monkeypatch.setattr(run_session, "git", plain)
    monkeypatch.setattr(run_session, "refusals", lambda *given: [])
    logger_task.make(repo / stage.TASK)
    plain(str(tmp_path), "init", "-q", "-b", "stage0", str(repo))
    schedule, key, seal = order(CELLS)
    (tmp_path / "key.csv").write_text(key)
    git = lambda *args: plain(str(repo), *args).stdout.strip()  # noqa: E731
    git("add", "-A")
    tree = git("rev-parse", git("write-tree") + ":" + stage.TASK)

    def _start(name, release=None, plan="The task is %s." % tree, charged=(), more=None):
        given = dict({"task": tree, "calibration": 9, "release": 12, "plan": "plan.md", "limits": LIMITS}, **(release or {}))
        logger_task.write(str(repo), {stage.SCHEDULE: schedule, stage.SEAL: seal, stage.RELEASE: json.dumps(given),
                                      "plan.md": plan, **(more or {})})
        git("add", "-A")
        git("commit", "-q", "-m", "x")
        for mark, dollars in charged:
            (marks / mark).write_text("%f\n" % dollars)
        options = types.SimpleNamespace(repo=str(repo), marks=str(marks), arms=str(tmp_path / "key.csv"))
        return stage.released(options, name, "records", str(tmp_path / "ledger.csv"))

    return _start


DONE = [(name, 0.2) for name in stage.CALIBRATION]


def test_calibration_starts_without_a_plan_in_the_neutral_arm(start):
    _, _, where, limits, _ = start("S3b-cue", {"plan": None, "release": 0})
    assert where == (0, "residue", "calibration", "none") and limits.turns == 60
    seen = [start("S3b-c%d" % number, {"plan": None, "release": 0}, charged=DONE[:number])[2] for number in range(1, 9)]
    assert [where[1] for where in seen] == list(stage.PLACES) * 2 and {where[3] for where in seen} == {"none"}


def test_a_scored_session_starts_after_the_calibration_with_a_plan(start):
    task, _, where, _, _ = start("S3b-001", charged=DONE)
    assert where == (1, "residue", "b01", "none") and "subject/TASK.md" in task


@pytest.mark.parametrize("change, message", [
    ({"release": {"plan": None}}, "no sealed plan"), ({"plan": "Another task."}, "no sealed plan"),
    ({"release": {"task": "0" * 40}}, "not the one that is released"),
    ({"more": {stage.TASK + "/subject/TASK.md": "changed"}}, "not the one that is released"),
    ({"release": {"plan": "missing.md"}}, "failed"), ({"release": {"limits": dict(LIMITS, cost=1.3)}}, "limits"),
    ({"release": {"release": 6}}, "whole blocks"), ({"charged": DONE[:-1]}, "S3b-c8 has not started"),
    ({"charged": [*DONE, ("S3b-264", 21.1)]}, "could pass 24.00")])
def test_a_start_is_refused(start, change, message):
    with pytest.raises(SystemExit, match=message) as error:
        start("S3b-001", **{"charged": DONE, **change})
    assert str(error.value).startswith("Not started")


def rows(tmp_path, *sessions):
    """Ledger rows and gateway logs; a session is (purpose, output tokens, lost)."""
    found = []
    for number, (purpose, output, lost) in enumerate(sessions, 1):
        folder = tmp_path / str(number)
        os.makedirs(folder)
        (folder / "gateway.jsonl").write_text('{"event": "upstream_error"}\n' * lost)
        found.append({"id": str(number), "stage": "3b", "purpose": purpose, "record directory": str(number),
                      "input tokens": "0", "cache-write tokens": "0", "cache-read tokens": "0", "output tokens": output})
    return found


@pytest.mark.parametrize("lost, stop", [((1, 1, 1), True), ((1, 0, 1), False), ((0, 1, 1), False), ((1, 1), False)])
def test_only_three_sessions_in_a_row_without_the_api_stop_the_run(tmp_path, lost, stop):
    found = rows(tmp_path, *[("scored", 1000, count) for count in lost])
    assert bool(stage3b_report.stage_stops(str(len(lost)), found, str(tmp_path))) == stop


@pytest.mark.parametrize("output, stop", [(3000, False), (3001, True)])
def test_a_charge_far_above_the_calibration_stops_the_run(tmp_path, output, stop):
    found = rows(tmp_path, ("calibration", 1000, 0), ("calibration", 900, 0), ("scored", output, 0))
    assert bool(stage3b_report.stage_stops("3", found, str(tmp_path))) == stop
