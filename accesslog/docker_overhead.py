"""Rough overhead measurement for a workload inside a container. Preliminary;
see NOTES.md before quoting.

    python -m accesslog.docker_overhead [--repeats 20] [--files 2000] [--json OUT]

The counterpart of ``overhead.py`` for the Docker case. A generated tree on
the host is bind-mounted into a container, and a shell script inside the
container reads every file three times: with a recursive grep, with one
``cat`` process per directory, and with a second recursive grep that lists
matching files. One round runs every condition once, each in a new container,
in an order that is shuffled with a fixed seed.

Two times are reported per condition:

``inner``
    The time between two calls of ``date`` inside the container, before and
    after the workload. It excludes starting and removing the container.

``run``
    The wall-clock time of the whole ``docker run`` command as seen from the
    host. It includes starting and removing the container, which here takes
    longer than the workload.

The monitor conditions use ``track_containers``, as ``run --docker`` does.
The strace backend is not a condition, because it does not see the processes
of a container.

The image is built from programs of this host with ``docker import`` and is
removed afterwards unless ``--keep-image`` is given. The figures describe this
machine, this workload and this run. They say nothing about an agent session,
whose time is dominated by model calls.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

from . import fanotify_available, open_session
from .docker import (
    DEFAULT_PROGRAMS,
    build_minimal_image,
    docker_available,
    image_present,
    run_container,
)
from .overhead import make_tree

IMAGE = "local/accesslog-overhead:1"

WORKLOAD = r'''
set -e
cd /work
date +%s.%N
grep -r needle . >/dev/null
for d in */; do cat "$d"* >/dev/null; done
grep -rl needle . >/dev/null
date +%s.%N
'''

CONDITIONS = (
    ("off", None),
    ("fanotify-notify", "notify"),
    ("fanotify-permission", "permission"),
)


def time_once(name, mode, project, outside, round_index):
    """Return ``(inner seconds, run seconds, records)`` for one container."""
    argv = ["docker", "run", "--rm", "--network", "none", "-v", "%s:/work" % project,
            IMAGE, "/bin/sh", "-c", WORKLOAD]
    stamp_path = os.path.join(outside, "%s-%d.stamps" % (name, round_index))
    records = 0
    with open(stamp_path, "w+", encoding="ascii") as stamps:
        if mode is None:
            start = time.perf_counter()
            returncode = subprocess.run(argv, stdout=stamps).returncode
            elapsed = time.perf_counter() - start
        else:
            log_path = os.path.join(outside, "%s-%d.jsonl" % (name, round_index))
            session = open_session("fanotify", [project], log_path, "overhead",
                                   mode=mode, track_containers=True)
            session.start()
            try:
                start = time.perf_counter()
                returncode = run_container(session, argv, stdout=stamps)
                elapsed = time.perf_counter() - start
            finally:
                records = session.stop()["records"]
        stamps.seek(0)
        values = [float(line) for line in stamps.read().split()]
    if returncode != 0 or len(values) != 2:
        raise RuntimeError("workload failed under %s" % name)
    return values[1] - values[0], elapsed, records


def _row(label, values, baseline, records):
    mean = statistics.mean(values)
    spread = statistics.stdev(values) if len(values) > 1 else float("nan")
    return "%-22s %-6s %9.4f %9.4f %9.4f %9.4f %9.2f %9s" % (
        label[0], label[1], mean, spread, min(values), max(values), mean / baseline, records)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repeats", type=int, default=20)
    parser.add_argument("--files", type=int, default=2000)
    parser.add_argument("--json", default=None, help="write the raw times to this file")
    parser.add_argument("--keep-image", action="store_true")
    args = parser.parse_args(argv)

    ok, reason = docker_available()
    if not ok:
        print("cannot measure: %s" % reason)
        return 1
    conditions = []
    for name, mode in CONDITIONS:
        if mode is None:
            conditions.append((name, mode))
            continue
        ok, reason = fanotify_available(mode == "permission")
        if ok:
            conditions.append((name, mode))
        else:
            print("skipping %s: %s" % (name, reason))

    built = False
    if not image_present(IMAGE):
        build_minimal_image(IMAGE, DEFAULT_PROGRAMS + ("date",))
        built = True
    base = tempfile.mkdtemp(prefix="accesslog-docker-overhead-")
    project = os.path.join(base, "project")
    outside = os.path.join(base, "outside")
    os.makedirs(project)
    os.makedirs(outside)
    inner = {name: [] for name, _ in conditions}
    whole = {name: [] for name, _ in conditions}
    records = {name: 0 for name, _ in conditions}
    try:
        make_tree(project, args.files)
        time_once("warm", None, project, outside, -1)  # warm the cache
        order_rng = random.Random(0)
        for round_index in range(args.repeats):
            order = list(conditions)
            order_rng.shuffle(order)
            for name, mode in order:
                inner_s, run_s, count = time_once(name, mode, project, outside, round_index)
                inner[name].append(inner_s)
                whole[name].append(run_s)
                records[name] = count
    finally:
        shutil.rmtree(base, ignore_errors=True)
        if built and not args.keep_image:
            subprocess.run(["docker", "image", "rm", "-f", IMAGE],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    print("PRELIMINARY overhead measurement in a container. Do not generalise from it.")
    print("machine: %s, %d CPUs, Python %s" % (platform.platform(), os.cpu_count(),
                                               platform.python_version()))
    version = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"],
                             capture_output=True, text=True).stdout.strip()
    print("docker: server %s; one new container per measurement, --network none, "
          "one bind mount" % version)
    print("workload: %d files of 4096 bytes, each read 3 times; %d repeats per condition"
          % (args.files, args.repeats))
    print("%-22s %-6s %9s %9s %9s %9s %9s %9s" % ("condition", "time", "mean_s", "sd_s",
                                                  "min_s", "max_s", "ratio", "records"))
    for name, _ in conditions:
        print(_row((name, "inner"), inner[name], statistics.mean(inner["off"]),
                   records[name]))
    for name, _ in conditions:
        print(_row((name, "run"), whole[name], statistics.mean(whole["off"]), ""))
    print("inner = between two calls of date inside the container; "
          "run = the whole docker run command")
    print("ratio = mean time divided by the mean time of the same kind with the monitor off")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump({"inner_s": inner, "run_s": whole, "records_last_round": records,
                       "files": args.files, "repeats": args.repeats}, handle, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
