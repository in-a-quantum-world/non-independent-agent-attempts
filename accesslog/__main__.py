"""Command line interface.

    python -m accesslog run --backend fanotify --root HOME --root PROJECT \
        --log /outside/access.jsonl --attempt-id attempt-2 \
        [--manifest earlier.json] [--alarm-log /outside/alarms.jsonl] \
        [--docker] -- COMMAND...

    python -m accesslog manifest --root HOME --root PROJECT \
        --attempt-id attempt-1 --out /outside/attempt-1.manifest.json

    python -m accesslog check --manifest earlier.json --log /outside/access.jsonl

With ``--docker`` COMMAND must be a ``docker run``. The roots are the host
directories that the container mounts. The container identifier and the pids
that belonged to the container are written to ``<log>.meta.json``; see
``accesslog/docker.py``.

``run`` exits with the exit code of COMMAND. With ``--manifest`` it prints one
JSON line on standard error for every hit while the command is running.
``check`` prints one JSON line per hit and exits with 1 if there is any hit.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from . import BACKENDS, open_session
from .docker import run_container
from .records import path_is_under
from .provenance import (
    DEFAULT_OPS,
    ProvenanceChecker,
    build_manifest,
    check_log,
    load_manifest,
    write_manifest,
)


def _refuse_inside(path, roots, what) -> None:
    """The tool's own files must not be stored where the sandbox can read
    them, or they would themselves carry state between attempts."""
    if path is None:
        return
    real = os.path.realpath(path)
    real_roots = [os.path.realpath(root) for root in roots]
    if path_is_under(real, real_roots):
        raise SystemExit("accesslog: the %s %s is inside a monitored directory" % (what, path))


def _ops(text: str) -> tuple:
    return tuple(part for part in text.split(",") if part)


def _cmd_run(args) -> int:
    if not args.command:
        print("accesslog run: no command given after --", file=sys.stderr)
        return 2
    command = args.command[1:] if args.command[0] == "--" else args.command
    _refuse_inside(args.alarm_log, args.root, "alarm log")
    options = {}
    if args.backend == "fanotify":
        options["mode"] = args.mode
        options["scope"] = args.scope
    if args.docker:
        if args.backend != "fanotify":
            raise SystemExit(
                "accesslog: --docker needs the fanotify backend; the strace "
                "backend does not see processes started by the Docker daemon")
        options["track_containers"] = True
    alarm_handle = None
    if args.manifest:
        if args.alarm_log:
            alarm_handle = open(args.alarm_log, "a", encoding="utf-8")

        def on_hit(hit):
            line = json.dumps(hit)
            print("ALARM " + line, file=sys.stderr, flush=True)
            if alarm_handle is not None:
                alarm_handle.write(line + "\n")
                alarm_handle.flush()

        checker = ProvenanceChecker(load_manifest(args.manifest), _ops(args.ops), on_hit)
        options["on_record"] = checker.feed
    session = open_session(args.backend, args.root, args.log, args.attempt_id, **options)
    session.start()
    try:
        if args.docker:
            returncode = run_container(session, command, cwd=args.cwd)
        else:
            returncode = session.run(command, cwd=args.cwd)
    finally:
        session.stop()
        if alarm_handle is not None:
            alarm_handle.close()
    return returncode


def _cmd_manifest(args) -> int:
    _refuse_inside(args.out, args.root, "manifest")
    entries = build_manifest(args.root, args.attempt_id)
    write_manifest(entries, args.out)
    print("%d files listed in %s" % (len(entries), args.out))
    return 0


def _cmd_check(args) -> int:
    hits = check_log(args.manifest, args.log, _ops(args.ops))
    for hit in hits:
        print(json.dumps(hit))
    return 1 if hits else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m accesslog", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)

    run = sub.add_parser("run", help="run a command in a monitored session")
    run.add_argument("--backend", choices=BACKENDS, default="fanotify")
    run.add_argument("--root", action="append", required=True,
                     help="monitored directory; give once per directory")
    run.add_argument("--log", required=True, help="JSON Lines log, outside the roots")
    run.add_argument("--attempt-id", required=True)
    run.add_argument("--mode", choices=("notify", "permission"), default="notify",
                     help="fanotify only")
    run.add_argument("--scope", choices=("directories", "filesystem"),
                     default="directories", help="fanotify only")
    run.add_argument("--docker", action="store_true",
                     help="COMMAND is a 'docker run'; record its container")
    run.add_argument("--cwd", default=None, help="working directory of the command")
    run.add_argument("--manifest", default=None,
                     help="manifest of earlier attempts; enables the alarm")
    run.add_argument("--alarm-log", default=None, help="file that receives the hits")
    run.add_argument("--ops", default=",".join(DEFAULT_OPS),
                     help="operations that count as a hit, comma separated")
    run.add_argument("command", nargs=argparse.REMAINDER)
    run.set_defaults(func=_cmd_run)

    manifest = sub.add_parser("manifest", help="hash the files under the roots")
    manifest.add_argument("--root", action="append", required=True)
    manifest.add_argument("--attempt-id", required=True)
    manifest.add_argument("--out", required=True)
    manifest.set_defaults(func=_cmd_manifest)

    check = sub.add_parser("check", help="check a finished log against a manifest")
    check.add_argument("--manifest", required=True)
    check.add_argument("--log", required=True)
    check.add_argument("--ops", default=",".join(DEFAULT_OPS))
    check.set_defaults(func=_cmd_check)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
