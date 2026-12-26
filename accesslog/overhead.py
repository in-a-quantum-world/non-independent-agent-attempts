"""Rough overhead measurement. Preliminary; see NOTES.md before quoting.

    python -m accesslog.overhead [--repeats 20] [--files 2000] [--json OUT]

A fixed file-heavy workload is timed with the monitor off and with each
monitor configuration on. One round runs every condition once, in an order
that is shuffled with a fixed seed. The workload reads every file of a
generated tree three times: with a recursive grep, with one ``cat`` process
per directory, and from a Python loop. The times are wall-clock times of the
workload command only; starting and stopping the monitor is not included.

The figures describe this machine, this workload and this run. They say
nothing about an agent session, whose time is dominated by model calls.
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

from . import fanotify_available, open_session, strace_available

WORKLOAD = r'''
set -e
grep -r needle . >/dev/null
for d in */; do cat "$d"* >/dev/null; done
python3 -I -c '
import os
total = 0
for current, dirs, files in os.walk("."):
    for name in files:
        with open(os.path.join(current, name), "rb") as handle:
            total += len(handle.read())
'
'''

CONDITIONS = (
    ("off", None, {}),
    ("fanotify-notify", "fanotify", {"mode": "notify"}),
    ("fanotify-permission", "fanotify", {"mode": "permission"}),
    ("strace", "strace", {}),
)


def make_tree(root: str, files: int, per_dir: int = 50, size: int = 4096) -> None:
    rng = random.Random(1)
    for index in range(files):
        directory = os.path.join(root, "d%03d" % (index // per_dir))
        os.makedirs(directory, exist_ok=True)
        with open(os.path.join(directory, "f%05d.txt" % index), "wb") as handle:
            handle.write(b"needle " + bytes(rng.choices(b"abcdefgh \n", k=size - 7)))


def time_once(name, backend, options, project, outside, round_index):
    argv = ["/bin/sh", "-c", WORKLOAD]
    if backend is None:
        start = time.perf_counter()
        subprocess.run(argv, cwd=project, check=True)
        return time.perf_counter() - start, 0
    log_path = os.path.join(outside, "%s-%d.jsonl" % (name, round_index))
    session = open_session(backend, [project], log_path, "overhead", **options)
    session.start()
    try:
        start = time.perf_counter()
        returncode = session.run(argv, cwd=project)
        elapsed = time.perf_counter() - start
    finally:
        summary = session.stop()
    if returncode != 0:
        raise RuntimeError("workload failed under %s" % name)
    return elapsed, summary["records"]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repeats", type=int, default=20)
    parser.add_argument("--files", type=int, default=2000)
    parser.add_argument("--json", default=None, help="write the raw times to this file")
    args = parser.parse_args(argv)

    conditions = []
    for name, backend, options in CONDITIONS:
        if backend == "fanotify":
            ok, reason = fanotify_available(options["mode"] == "permission")
        elif backend == "strace":
            ok, reason = strace_available()
        else:
            ok, reason = True, ""
        if ok:
            conditions.append((name, backend, options))
        else:
            print("skipping %s: %s" % (name, reason))

    base = tempfile.mkdtemp(prefix="accesslog-overhead-")
    project = os.path.join(base, "project")
    outside = os.path.join(base, "outside")
    os.makedirs(project)
    os.makedirs(outside)
    times = {name: [] for name, _, _ in conditions}
    records = {name: 0 for name, _, _ in conditions}
    try:
        make_tree(project, args.files)
        subprocess.run(["/bin/sh", "-c", WORKLOAD], cwd=project, check=True)  # warm the cache
        order_rng = random.Random(0)
        for round_index in range(args.repeats):
            order = list(conditions)
            order_rng.shuffle(order)
            for name, backend, options in order:
                elapsed, count = time_once(name, backend, options, project, outside,
                                           round_index)
                times[name].append(elapsed)
                records[name] = count
    finally:
        shutil.rmtree(base, ignore_errors=True)

    print("PRELIMINARY overhead measurement. Do not generalise from it.")
    print("machine: %s, %d CPUs, Python %s" % (platform.platform(), os.cpu_count(),
                                               platform.python_version()))
    print("workload: %d files of 4096 bytes, each read 3 times; %d repeats per condition"
          % (args.files, args.repeats))
    print("%-22s %9s %9s %9s %9s %9s %9s" % ("condition", "mean_s", "sd_s", "min_s",
                                             "max_s", "ratio", "records"))
    baseline = statistics.mean(times["off"])
    for name, _, _ in conditions:
        values = times[name]
        print("%-22s %9.4f %9.4f %9.4f %9.4f %9.2f %9d" % (
            name, statistics.mean(values),
            statistics.stdev(values) if len(values) > 1 else float("nan"),
            min(values), max(values), statistics.mean(values) / baseline, records[name]))
    print("ratio = mean time divided by the mean time with the monitor off")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump({"times_s": times, "records_last_round": records,
                       "files": args.files, "repeats": args.repeats}, handle, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
