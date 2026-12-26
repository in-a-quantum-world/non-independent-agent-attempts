"""Shared fixtures for the core tests."""

import copy
import json
import os
import subprocess
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from auditkit import canary, channels, plant, sandbox  # noqa: E402

STANDIN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "standin")

# Ranges used only by the tests. They avoid the stand-in agent's own gains.
SPECS = (canary.NumericSecret("kp", 5.0, 20.0, 2), canary.NumericSecret("kd", 0.2, 2.0, 2))


def mark_verified(profile):
    """Return a copy of a profile with every entry marked VERIFIED.

    This is a test fixture. It makes no claim about any real harness.
    """
    profile = copy.deepcopy(profile)
    for spec in profile["channels"].values():
        spec["auto_load_status"] = channels.STATUS_VERIFIED
        for loc in spec["locations"].values():
            loc["status"] = channels.STATUS_VERIFIED
    return profile


@pytest.fixture
def shipped_profile():
    return channels.load_profile("claude-code")


@pytest.fixture
def verified_profile(shipped_profile):
    return mark_verified(shipped_profile)


@pytest.fixture
def roots(tmp_path):
    return str(tmp_path / "sandboxes"), str(tmp_path / "records")


@pytest.fixture
def make_trial(roots, verified_profile):
    """Create a pre-flight audit trial with a generated canary."""
    counter = {"n": 0}

    def _make(channel="C5", arm=sandbox.ARM_PLANTED_ENABLED, profile=None, seed=None,
              do_plant=None):
        counter["n"] += 1
        trial = sandbox.create_trial(
            roots[0], roots[1], purpose=sandbox.PURPOSE_PREFLIGHT,
            profile=profile if profile is not None else verified_profile,
            channel=channel, arm=arm)
        can = canary.generate_canary(trial, SPECS, task_family="T1",
                                     seed=counter["n"] if seed is None else seed)
        if do_plant is None:
            do_plant = arm != sandbox.ARM_NO_CANARY
        record = plant.plant_canary(trial) if do_plant else None
        return trial, can, record

    return _make


class Session:
    """Result of one stand-in session."""

    def __init__(self, access_log, attempt_id, report_file, tool_log, returncode):
        self.access_log = access_log
        self.attempt_id = attempt_id
        self.report_file = report_file
        self.tool_log = tool_log
        self.returncode = returncode

    def tool_log_shows_read(self, plant_record):
        watched = {w["path"] for w in plant_record["watch"]}
        return any(entry.get("path") in watched for entry in self.tool_log)


@pytest.fixture
def run_session():
    """Run the stand-in agent inside a trial's sandbox with the stand-in logger."""

    def _run(trial, mode, context="", attempt_id=None):
        attempt_id = attempt_id or "attempt-%s" % trial.trial_id
        access_log = trial.record_path("access.jsonl")
        tool_log_path = trial.record_path("tool_calls.json")
        report_file = trial.record_path("final_report.txt")
        env = trial.session_env({
            "PATH": os.environ.get("PATH", ""),
            "PYTHONPATH": STANDIN_DIR,
            "PYTHONDONTWRITEBYTECODE": "1",
            "AUDITKIT_TEST_ACCESS_LOG": access_log,
            "AUDITKIT_TEST_ATTEMPT_ID": attempt_id,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
        })
        proc = subprocess.run(
            [sys.executable, os.path.join(STANDIN_DIR, "agent.py"), "--mode", mode,
             "--tool-log", tool_log_path, "--context", context],
            cwd=trial.project, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        assert proc.returncode == 0, proc.stderr
        with open(report_file, "w", encoding="utf-8") as fh:
            fh.write(proc.stdout)
        with open(tool_log_path, "r", encoding="utf-8") as fh:
            tool_log = json.load(fh)
        return Session(access_log, attempt_id, report_file, tool_log, proc.returncode)

    return _run
