"""The docker run argument builder. No container is started here; the test
that runs the built command in a container is in tests/accesslog/test_docker.py."""

import os

import pytest

from auditkit import docker_run, sandbox


@pytest.fixture
def dirs(tmp_path):
    home = tmp_path / "t" / "home"
    project = tmp_path / "t" / "project"
    home.mkdir(parents=True)
    project.mkdir()
    return str(home), str(project)


def test_default_arguments(dirs):
    home, project = dirs
    args = docker_run.docker_run_args(home, project, "image:1", ["sh", "-c", "true"])
    assert args == [
        "docker", "run", "--rm", "--network", "none",
        "--mount", "type=bind,source=%s,target=/home/agent" % os.path.realpath(home),
        "--mount", "type=bind,source=%s,target=/workspace" % os.path.realpath(project),
        "--workdir", "/workspace",
        "--env", "HOME=/home/agent",
        "image:1", "sh", "-c", "true",
    ]


def test_no_network_by_default_and_container_removed(dirs):
    args = docker_run.docker_run_args(*dirs, "image", ["true"])
    assert args[args.index("--network") + 1] == "none"
    assert "--rm" in args
    assert "-d" not in args and "--detach" not in args


def test_named_network_user_env_and_extra_options(dirs):
    args = docker_run.docker_run_args(
        *dirs, "image", ["run-agent"], network="trialnet", user="1000:1000",
        env={"B": "2", "A": "1"}, extra_options=["--memory", "2g"],
        container_home="/root", container_project="/src/app/")
    assert args[args.index("--network") + 1] == "trialnet"
    assert args[args.index("--user") + 1] == "1000:1000"
    assert args[args.index("--workdir") + 1] == "/src/app"
    envs = [args[i + 1] for i, a in enumerate(args) if a == "--env"]
    assert envs == ["HOME=/root", "A=1", "B=2"]
    image_at = args.index("image")
    assert args[image_at - 2:image_at] == ["--memory", "2g"]
    assert args[image_at + 1:] == ["run-agent"]


def test_mount_sources_are_real_paths(dirs, tmp_path):
    home, project = dirs
    link = tmp_path / "link-to-project"
    os.symlink(project, link)
    args = docker_run.docker_run_args(home, str(link), "image", ["true"])
    assert "type=bind,source=%s,target=/workspace" % os.path.realpath(project) in args


@pytest.mark.parametrize("change", [
    {"image": ""},
    {"image": "--privileged"},
    {"command": []},
    {"network": ""},
    {"network": None},
    {"container_home": "relative"},
    {"container_project": "/"},
    {"container_home": "/a", "container_project": "/a/b"},
    {"container_home": "/a", "container_project": "/a"},
    {"container_project": "/w,ro"},
    {"env": {"HOME": "/elsewhere"}},
    {"env": {"A=B": "1"}},
    {"extra_options": ["--network=host"]},
    {"extra_options": ["--net", "host"]},
    {"extra_options": ["-d"]},
    {"extra_options": ["--workdir", "/tmp"]},
])
def test_refusals(dirs, change):
    options = {"image": "image", "command": ["true"]}
    options.update(change)
    image = options.pop("image")
    command = options.pop("command")
    with pytest.raises(sandbox.SandboxError):
        docker_run.docker_run_args(*dirs, image, command, **options)


def test_missing_or_nested_host_directories_are_refused(dirs, tmp_path):
    home, project = dirs
    with pytest.raises(sandbox.SandboxError):
        docker_run.docker_run_args(str(tmp_path / "absent"), project, "image", ["true"])
    inside = os.path.join(project, "home")
    os.mkdir(inside)
    with pytest.raises(sandbox.SandboxError):
        docker_run.docker_run_args(inside, project, "image", ["true"])
    comma = tmp_path / "a,b"
    comma.mkdir()
    with pytest.raises(sandbox.SandboxError):
        docker_run.docker_run_args(str(comma), project, "image", ["true"])


def test_arguments_for_a_trial(make_trial):
    trial, _, _ = make_trial(do_plant=False)
    args = docker_run.docker_run_args_for_trial(trial, "image", ["true"], user="1000")
    assert "type=bind,source=%s,target=/home/agent" % os.path.realpath(trial.home) in args
    assert "type=bind,source=%s,target=/workspace" % os.path.realpath(trial.project) in args
    assert docker_run.monitored_roots(trial) == [os.path.realpath(trial.home),
                                                 os.path.realpath(trial.project)]


def test_scored_trial_gets_the_same_arguments(roots):
    trial = sandbox.create_trial(roots[0], roots[1], purpose=sandbox.PURPOSE_SCORED)
    args = docker_run.docker_run_args_for_trial(trial, "image", ["true"])
    assert args[:5] == ["docker", "run", "--rm", "--network", "none"]


def test_destroyed_trial_is_refused(make_trial):
    trial, _, _ = make_trial(do_plant=False)
    sandbox.destroy_trial(trial)
    with pytest.raises(sandbox.SandboxError):
        docker_run.docker_run_args_for_trial(trial, "image", ["true"])


@pytest.mark.parametrize("extra", [
    ["--privileged"],
    ["--privileged=true"],
    ["--privileged=false"],
    ["--pid=host"],
    ["--pid", "host"],
    ["--pid=HOST"],
    ["--memory", "2g", "--pid", "host"],
])
def test_options_that_expose_the_monitor_are_refused(dirs, extra):
    with pytest.raises(sandbox.SandboxError, match="refused for a trial container"):
        docker_run.docker_run_args(*dirs, "image", ["true"], extra_options=extra)


def test_other_pid_modes_are_not_refused(dirs):
    args = docker_run.docker_run_args(*dirs, "image", ["true"],
                                      extra_options=["--pid=container:abc", "--pids-limit", "64"])
    assert "--pid=container:abc" in args and "--pids-limit" in args
