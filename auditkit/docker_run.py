"""Arguments of a ``docker run`` command for one trial sandbox.

This module is separate from the rest of the kit. Nothing else in the kit
imports it and it changes no existing behaviour. It starts nothing: it only
builds an argument list, which the caller passes to the access logger
(``accesslog.docker.run_container`` or ``python -m accesslog run --docker``)
or to ``subprocess``.

The command it builds:

- bind-mounts the trial's HOME directory and project directory, by their real
  host paths, at fixed paths inside the container;
- sets ``HOME`` to the container path of the HOME directory and makes the
  container path of the project directory the working directory;
- has no network unless the caller names one (``--network none``);
- removes the container when its process ends (``--rm``).

The real host paths are the ones to give to the access logger as monitored
roots; ``monitored_roots`` returns them.

``create_trial`` makes the HOME directory with mode 0700, owned by the user
that runs the kit. A container process that runs under another uid (the
``user`` option) cannot enter it. This helper does not change ownership or
modes. ``sandbox.set_owner`` and the ``owner`` option of ``create_trial`` give
the trial directories to a numeric user, and the pre-flight command
(``preflight.py``) uses them when its container user option is set.

Two options are refused in ``extra_options`` because they let a process in the
container see or signal the access monitor, which runs on the host:
``--privileged`` in any form, and ``--pid`` with the value ``host``. With the
host's PID namespace a root process in the container finds the monitor in
``/proc`` and may signal it (``accesslog/NOTES.md``, known gap 9 of the
fanotify backend). Other ways to widen a container (added capabilities,
devices, a mounted Docker socket, security options) are not checked here.

Not decided here, and left to the caller: the image, the user the container
process runs as, any further mounts, and resource limits. With ``--network
none`` a harness that calls a model over the network cannot work; the caller
then has to pass a network by name.
"""

from __future__ import annotations

import os
from typing import Dict, Iterable, List, Optional, Sequence

from .sandbox import SandboxError, Trial

CONTAINER_HOME = "/home/agent"
CONTAINER_PROJECT = "/workspace"
NETWORK_NONE = "none"

# Options that would contradict what this helper promises.
_REFUSED_OPTIONS = ("-d", "--detach", "--network", "--net", "--rm", "-w", "--workdir")


def _host_directory(path: str, what: str) -> str:
    real = os.path.realpath(path)
    if not os.path.isdir(real):
        raise SandboxError("the %s directory does not exist: %s" % (what, path))
    if "," in real:
        # The --mount syntax separates its fields with commas.
        raise SandboxError("the %s directory has a comma in its path: %s" % (what, real))
    return real


def _container_path(path: str, what: str) -> str:
    if not isinstance(path, str) or not path.startswith("/") or "," in path:
        raise SandboxError("the container path of the %s directory must be absolute "
                           "and free of commas: %r" % (what, path))
    normal = os.path.normpath(path)
    if normal == "/":
        raise SandboxError("the %s directory cannot be mounted at /" % what)
    return normal


def _nested(first: str, second: str) -> bool:
    return first == second or first.startswith(second + "/") or second.startswith(first + "/")


def check_monitor_isolation(options: Sequence[str]) -> None:
    """Refuse ``docker run`` options that expose the host monitor.

    ``--privileged`` is refused in any form, including ``--privileged=false``,
    so that the check does not depend on how Docker parses the value. ``--pid``
    is refused when its value is ``host``, given as ``--pid=host`` or as two
    arguments.
    """
    options = list(options)
    for index, option in enumerate(options):
        name, sep, value = option.partition("=")
        if name == "--privileged":
            raise SandboxError("the option --privileged is refused for a trial container: "
                               "a privileged container can see and signal the access monitor")
        if name == "--pid":
            if not sep:
                value = options[index + 1] if index + 1 < len(options) else ""
            if value.strip().lower() == "host":
                raise SandboxError("the option --pid=host is refused for a trial container: "
                                   "the access monitor would be visible in the container's "
                                   "process list and could be signalled from inside")


def docker_run_args(
    home: str,
    project: str,
    image: str,
    command: Sequence[str],
    *,
    container_home: str = CONTAINER_HOME,
    container_project: str = CONTAINER_PROJECT,
    network: str = NETWORK_NONE,
    user: Optional[str] = None,
    env: Optional[Dict[str, str]] = None,
    extra_options: Iterable[str] = (),
) -> List[str]:
    """Return the argument list of a ``docker run`` for one sandbox.

    ``home`` and ``project`` are existing host directories. ``command`` is the
    command to run inside the container and must not be empty. ``env`` adds
    environment variables; ``HOME`` is set by this function and cannot be
    given. ``extra_options`` are placed before the image name as they are;
    options that would undo the network setting, the working directory or the
    removal of the container are refused, and so are ``--privileged`` and
    ``--pid=host`` (see ``check_monitor_isolation``).
    """
    home_real = _host_directory(home, "HOME")
    project_real = _host_directory(project, "project")
    if _nested(home_real, project_real):
        raise SandboxError("the HOME and project directories must not contain one another")
    inner_home = _container_path(container_home, "HOME")
    inner_project = _container_path(container_project, "project")
    if _nested(inner_home, inner_project):
        raise SandboxError("the container paths of HOME and project must not contain "
                           "one another")
    if not isinstance(image, str) or not image or image.startswith("-"):
        raise SandboxError("an image name is required")
    command = list(command)
    if not command:
        raise SandboxError("a command to run inside the container is required")
    if not isinstance(network, str) or not network:
        raise SandboxError("network must be a network name; the default is %r" % NETWORK_NONE)
    extra = list(extra_options)
    check_monitor_isolation(extra)
    for option in extra:
        name = option.split("=", 1)[0]
        if name in _REFUSED_OPTIONS:
            raise SandboxError("the option %s is set by this helper and cannot be passed "
                               "in extra_options" % name)
    variables = dict(env or {})
    if "HOME" in variables:
        raise SandboxError("HOME is set by this helper and cannot be passed in env")

    args = ["docker", "run", "--rm", "--network", network,
            "--mount", "type=bind,source=%s,target=%s" % (home_real, inner_home),
            "--mount", "type=bind,source=%s,target=%s" % (project_real, inner_project),
            "--workdir", inner_project,
            "--env", "HOME=%s" % inner_home]
    for key in sorted(variables):
        if not key or "=" in key:
            raise SandboxError("invalid environment variable name: %r" % key)
        args += ["--env", "%s=%s" % (key, variables[key])]
    if user is not None:
        args += ["--user", str(user)]
    args += extra
    args.append(image)
    args += command
    return args


def docker_run_args_for_trial(trial: Trial, image: str, command: Sequence[str],
                              **options) -> List[str]:
    """``docker_run_args`` for the HOME and project directory of ``trial``."""
    if trial.destroyed is not None:
        raise SandboxError("trial %s has been destroyed" % trial.trial_id)
    return docker_run_args(trial.home, trial.project, image, command, **options)


def monitored_roots(trial: Trial) -> List[str]:
    """The host directories of ``trial`` to give to the access logger."""
    return [os.path.realpath(trial.home), os.path.realpath(trial.project)]
