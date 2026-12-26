"""Monitored sessions whose command is a ``docker run``.

The fanotify backend watches host directories. A container that reaches
those directories through bind mounts or a named volume is recorded like any
other process, with host pids and host paths (see the Docker section of
``MECHANISMS.md``). This module adds what is specific to Docker:

``run_container``
    Runs a ``docker run`` command inside a session and records which
    container it created. The command is given two extra options,
    ``--cidfile`` and ``--label accesslog.attempt_id=<id>``. The container
    identifier is written to the session summary (``<log>.meta.json``) under
    ``container``. If the session was opened with ``track_containers=True``
    the summary also has ``pid_containers``, and ``container`` then lists the
    pids of the log that belonged to this container.

``volume_host_path``
    The host directory behind a named volume, for use as a monitored root.

``build_minimal_image``
    Builds a small image from programs of this host with ``docker import``.
    It needs no registry and no network.

The log schema is not changed. A record still has exactly the six keys of
``records.py``; the container is identified in the summary file only.

From the command line:

    python -m accesslog run --docker --root HOME --root PROJECT \
        --log /outside/access.jsonl --attempt-id attempt-2 -- \
        docker run --rm --network none -v PROJECT:/work -v HOME:/home/agent IMAGE CMD...

    python -m accesslog.docker build-image --tag local/min:1

Only the fanotify backend is supported. The strace backend follows the
process tree of the command it starts; the processes of a container are
started by the Docker daemon and are not in that tree.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

from .base import MonitorError

DEFAULT_IMAGE = "local/min:1"
DEFAULT_PROGRAMS = ("sh", "cat", "grep", "ls")
ATTEMPT_LABEL = "accesslog.attempt_id"


def docker_available(timeout: float = 20.0):
    """Return ``(ok, reason)``: whether a Docker daemon answers."""
    if shutil.which("docker") is None:
        return False, "the docker client is not installed"
    try:
        result = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"],
                                capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, "the docker client could not be run: %s" % exc
    if result.returncode != 0:
        detail = (result.stderr.strip().splitlines() or ["no detail"])[-1]
        return False, "no Docker daemon answered: %s" % detail
    return True, ""


def image_present(image: str = DEFAULT_IMAGE) -> bool:
    result = subprocess.run(["docker", "image", "inspect", image],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return result.returncode == 0


def _shared_objects(binary: str) -> list:
    """Paths of the shared objects ``binary`` is linked against, from ldd."""
    result = subprocess.run(["ldd", binary], capture_output=True, text=True)
    found = []
    for line in result.stdout.splitlines():
        for token in line.split():
            if token.startswith("/") and os.path.exists(token):
                found.append(token)
    return found


def build_minimal_image(tag: str = DEFAULT_IMAGE, programs=DEFAULT_PROGRAMS) -> str:
    """Build an image that holds ``programs`` and their shared libraries.

    The programs are copied from this host into ``/bin`` of an otherwise
    empty tree, their libraries are copied under the paths ``ldd`` reports,
    and the tree is loaded with ``docker import``. Nothing is downloaded. The
    image has no user database, no package manager and no shell beyond the
    host's ``sh``; it exists for tests and measurements, not for trials.
    """
    tree = tempfile.mkdtemp(prefix="accesslog-image-")
    try:
        for directory in ("bin", "tmp", "proc", "dev", "etc", "work", "home"):
            os.makedirs(os.path.join(tree, directory))
        os.chmod(os.path.join(tree, "tmp"), 0o1777)
        for program in programs:
            source = shutil.which(program)
            if source is None:
                raise MonitorError("program %r was not found on this host" % program)
            source = os.path.realpath(source)
            shutil.copy2(source, os.path.join(tree, "bin", program))
            for library in _shared_objects(source):
                target = os.path.join(tree, library.lstrip("/"))
                if not os.path.exists(target):
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    shutil.copy2(os.path.realpath(library), target)
        archive = subprocess.Popen(["tar", "-C", tree, "-c", "."], stdout=subprocess.PIPE)
        loaded = subprocess.run(["docker", "import", "-", tag], stdin=archive.stdout,
                                capture_output=True, text=True)
        archive.stdout.close()
        if archive.wait() != 0 or loaded.returncode != 0:
            raise MonitorError("docker import failed: %s" % loaded.stderr.strip())
    finally:
        shutil.rmtree(tree, ignore_errors=True)
    return tag


def volume_host_path(name: str) -> str:
    """Return the host directory that holds the named volume ``name``."""
    result = subprocess.run(["docker", "volume", "inspect", "--format",
                             "{{.Mountpoint}}", name], capture_output=True, text=True)
    path = result.stdout.strip()
    if result.returncode != 0 or not path.startswith("/"):
        raise MonitorError("volume %r could not be inspected: %s"
                           % (name, result.stderr.strip()))
    return path


def instrument_docker_run(argv, cidfile: str, attempt_id: str) -> list:
    """Return ``argv`` with ``--cidfile`` and the attempt label added.

    ``argv`` must be a ``docker run`` (or ``docker container run``) command.
    The options are placed directly after the first ``run`` argument. A
    detached container is refused, because the session would end while the
    container is still running. A command that already has ``--cidfile`` is
    refused, because the identifier is read from the file named here.
    """
    argv = list(argv)
    if not argv or os.path.basename(argv[0]) != "docker" or "run" not in argv[1:]:
        raise MonitorError("the command is not a 'docker run': %r" % (argv[:3],))
    position = argv.index("run", 1)
    image_options = argv[position + 1:]
    for option in image_options:
        if option == "--":
            break
        if option in ("-d", "--detach") or option.startswith("--detach="):
            raise MonitorError("a detached container (-d) cannot be monitored "
                               "as one session")
        if option == "--cidfile" or option.startswith("--cidfile="):
            raise MonitorError("the command already has --cidfile")
    extra = ["--cidfile", cidfile, "--label", "%s=%s" % (ATTEMPT_LABEL, attempt_id)]
    return argv[:position + 1] + extra + image_options


def _read_cid(cidfile: str):
    try:
        with open(cidfile, "r", encoding="ascii") as handle:
            value = handle.read().strip()
    except OSError:
        return None
    return value or None


def run_container(session, argv, **popen_kwargs) -> int:
    """Run a ``docker run`` command in ``session`` and return its exit code.

    ``session`` must be started. The identifier of the container is added to
    the session summary. If the call is interrupted, the container is removed
    with ``docker rm -f`` so that none is left running.
    """
    if session.backend_name != "fanotify":
        raise MonitorError(
            "a container can only be monitored with the fanotify backend; the "
            "%s backend follows the process tree of the command it starts, and "
            "the processes of a container are started by the Docker daemon"
            % session.backend_name
        )
    cidfile = session.log_path + ".cid"
    if os.path.exists(cidfile):
        os.unlink(cidfile)
    command = instrument_docker_run(argv, cidfile, session.attempt_id)
    container = {"id": None, "label": "%s=%s" % (ATTEMPT_LABEL, session.attempt_id)}
    session.extra_summary["container"] = container
    if summarise_container not in session.summary_hooks:
        session.summary_hooks.append(summarise_container)
    try:
        returncode = session.run(command, **popen_kwargs)
    except BaseException:
        cid = _read_cid(cidfile)
        if cid:
            subprocess.run(["docker", "rm", "-f", cid], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
        raise
    finally:
        container["id"] = _read_cid(cidfile)
        if os.path.exists(cidfile):
            os.unlink(cidfile)
    container["exit_code"] = returncode
    return returncode


def summarise_container(summary: dict) -> dict:
    """Add to ``summary["container"]`` the logged pids of that container.

    ``run_container`` arranges for this to run when the session stops. It needs
    ``pid_containers``, which exists when the session was opened with
    ``track_containers=True``. ``pids`` are the host pids whose cgroup named
    this container. ``other_container_pids`` belonged to another container
    and ``host_pids`` to none. A pid that had exited before its cgroup could
    be read is in none of the three lists.
    """
    container = summary.get("container")
    mapping = summary.get("pid_containers")
    if container is None or mapping is None:
        return summary
    cid = container.get("id")
    container["pids"] = sorted(int(pid) for pid, value in mapping.items()
                               if value is not None and value == cid)
    container["other_container_pids"] = sorted(
        int(pid) for pid, value in mapping.items() if value is not None and value != cid)
    container["host_pids"] = sorted(int(pid) for pid, value in mapping.items()
                                    if value is None)
    return summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m accesslog.docker", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    build = sub.add_parser("build-image",
                           help="build the minimal local image without network access")
    build.add_argument("--tag", default=DEFAULT_IMAGE)
    build.add_argument("--program", action="append", default=None,
                       help="program to include; default: %s" % " ".join(DEFAULT_PROGRAMS))
    args = parser.parse_args(argv)
    ok, reason = docker_available()
    if not ok:
        print("accesslog.docker: %s" % reason, file=sys.stderr)
        return 1
    tag = build_minimal_image(args.tag, tuple(args.program or DEFAULT_PROGRAMS))
    print("built %s" % tag)
    return 0


if __name__ == "__main__":
    sys.exit(main())
