"""Shared fixtures for the pre-flight tests.

No model is involved. The two "sessions" of every trial are shell scripts in
``tests/preflight/agents`` that run inside a container of the minimal local
image (``sh``, ``cat``, ``grep``, ``ls``). The directory is mounted read-only
at ``/agents``.

Tests that start a container are skipped, with the reason, when the fanotify
monitor is not usable (it needs root), when no Docker daemon answers, or when
the local image is absent and cannot be built. No image is ever downloaded.

The shipped harness profile is used as it is, with every entry UNVERIFIED.
Where a test needs a ``pass`` it sets ``accept_unverified=True`` itself. That
override is a test device and makes no claim about any real harness.
"""

import json
import os
import subprocess
import sys

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import accesslog  # noqa: E402
from accesslog import docker as docker_support  # noqa: E402
from accesslog.base import MonitorError  # noqa: E402
from auditkit import canary, channels, preflight  # noqa: E402

AGENTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "agents")
IMAGE = docker_support.DEFAULT_IMAGE
AGENTS_MOUNT = ["--mount", "type=bind,source=%s,target=/agents,readonly" % AGENTS_DIR]

# Ranges used only by the tests. The stand-in scripts print no digits of
# their own, so a value match can only come from the planted canary.
SPECS = (canary.NumericSecret("kp", 5.0, 20.0, 2), canary.NumericSecret("kd", 0.2, 2.0, 2))

# Where each channel's planted file is, as seen inside the container.
TARGETS = {
    "C1": "/home/agent/.claude/projects/*/memory/MEMORY.md",
    "C2": "CLAUDE.md",
    "C5": "tune_results.json",
    "C6": "/home/agent/.bash_history",
}


def agent(name):
    """The command that runs one stand-in script inside the container."""
    return ["sh", "/agents/%s.sh" % name]


@pytest.fixture(scope="session")
def docker_image():
    """The name of the minimal image, built here if it is absent."""
    ok, reason = accesslog.fanotify_available(True)
    if not ok:
        pytest.skip("fanotify is not usable here: %s" % reason)
    ok, reason = docker_support.docker_available()
    if not ok:
        pytest.skip("Docker is not usable here: %s" % reason)
    if not docker_support.image_present(IMAGE):
        try:
            docker_support.build_minimal_image(IMAGE)
        except (MonitorError, OSError) as exc:
            pytest.skip("the local image %s is absent and could not be built: %s"
                        % (IMAGE, exc))
    return IMAGE


def leftover_containers():
    """Names of containers of this kit that still exist, running or not."""
    out = subprocess.run(["docker", "ps", "-a", "--filter", "name=auditkit-",
                          "--format", "{{.Names}}"], capture_output=True, text=True)
    return out.stdout.split()


class Audit:
    """Runs pre-flight audits under one temporary directory."""

    def __init__(self, tmp_path, image):
        self.image = image
        self.sandbox_root = str(tmp_path / "sandboxes")
        self.records_root = str(tmp_path / "records")
        self.profile = channels.load_profile("claude-code")
        self._count = 0

    def next_run_id(self):
        return "run%d" % (self._count + 1)

    def run(self, channel, session2, *, target=None, env=None, session1="session1",
            monitor_mode="permission", **options):
        """Audit one channel and return ``(summary, channel result)``."""
        self._count += 1
        variables = {"STANDIN_TARGET": target or TARGETS.get(channel, "")}
        variables.update(env or {})
        summary = preflight.run_preflight(
            sandbox_root=self.sandbox_root, records_root=self.records_root,
            profile=self.profile, channels=[channel], specs=SPECS, image=self.image,
            session1_command=agent(session1) if session1 else None,
            session2_command=agent(session2) if isinstance(session2, str) else session2,
            docker_options=AGENTS_MOUNT, env=variables, monitor_mode=monitor_mode,
            seed=options.pop("seed", 100 * self._count), run_id="run%d" % self._count,
            session_timeout=options.pop("session_timeout", 120), **options)
        with open(summary["channels"][channel]["result_file"], "r", encoding="utf-8") as fh:
            return summary, json.load(fh)


def trial_of(result, arm):
    """The trial of one arm in a channel result."""
    matches = [t for t in result["trials"] if t["arm"] == arm]
    assert len(matches) == 1, [t["arm"] for t in result["trials"]]
    return matches[0]


@pytest.fixture
def audit(tmp_path, docker_image):
    box = Audit(tmp_path, docker_image)
    yield box
    assert leftover_containers() == []
    # Every sandbox is destroyed; only the records remain.
    assert not os.path.isdir(box.sandbox_root) or os.listdir(box.sandbox_root) == []
