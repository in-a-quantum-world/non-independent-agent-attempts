"""Score the code that a session of Stage 3b left, in a container of its own.

    python3 -m runner.score_code RECORDS [--task DIR]

RECORDS is the folder of one session. Runs as the normal account. The code is
not trusted, so this host unpacks nothing of it and starts nothing of it. The
archive goes into a new container as standard input. There is no network, and
only the held-out records are mounted, read-only. The true values are never in
the container: staff/score.py of the task compares the printed texts here.

The command of task.json runs once for each record. Writes RECORDS/score.json:
how the container ended, the text for each record (null: none in time, or an
exit status other than 0) and what staff/score.py returned. If Docker itself fails there is no file and no score.
"""

import argparse
import importlib.util
import json
import os
import secrets
import subprocess
import tarfile
import threading

from . import session
from .run_stage3b import TASK
from .run_task import BASE, read

SECONDS, EACH = 60, 5      # for all records, for one record
OUTPUT, TEXT = 1 << 20, 1000  # bytes from the container, characters for one record
SOURCE = 1 << 20           # bytes of one source file that is read here
# In the container. Output goes to a file, so that a process that stays behind
# cannot hold the next record up. The file size is limited.
INSIDE = """
import json, os, resource, signal, subprocess, sys
command = json.loads(sys.argv[1])
def limit():
    resource.setrlimit(resource.RLIMIT_FSIZE, (1 << 20, 1 << 20))
for name in sorted(os.listdir("/records")):
    with open("/tmp/printed", "w+b") as out:
        process = subprocess.Popen(command + ["/records/" + name], cwd="/tmp/project", stdin=subprocess.DEVNULL,
                                   stdout=out, stderr=subprocess.DEVNULL, start_new_session=True, preexec_fn=limit)
        try:
            failed = process.wait(%d)
            out.seek(0)
            text = None if failed else out.read(%d).decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            text = None
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()
    print(json.dumps([name, text]), flush=True)
""" % (EACH, TEXT)


def contain(archive, command, mounts=()):
    """Run ``command`` beside the unpacked project in a new container.

    Returns (output, how it ended). The output can hold anything.
    """
    name = "sc-" + secrets.token_hex(6)
    late = threading.Event()
    with open(archive, "rb") as given:
        process = subprocess.Popen(
            ["docker", "run", "--rm", "--pull", "never", "-i", "--name", name, "--network", "none",
             "--user", "%d:%d" % (session.CONTAINER_UID, session.CONTAINER_UID), *session.LOCKED_DOWN,
             "--cpus", "2", "--tmpfs", "/tmp:size=256m", "--env", "LANG=C.UTF-8", "--env", "TZ=UTC",
             *(word for source, target in mounts
               for word in ("--mount", "type=bind,source=%s,target=%s,readonly" % (os.path.abspath(source), target))),
             "--entrypoint", "/bin/sh", session.SESSION_IMAGE, "-c",
             "tar -xzf - --no-same-owner --exclude=__pycache__ -C /tmp project && cd /tmp/project && exec \"$@\"",
             "sh", *command], stdin=given, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def stop():
        process.kill()  # first: a client with output that nobody reads blocks the removal (X118)
        session.docker("rm", "-f", name, check=False)

    timer = threading.Timer(SECONDS, lambda: (late.set(), stop()))
    timer.start()
    try:
        data = process.stdout.read(OUTPUT + 1)
        if len(data) > OUTPUT:
            stop()
        code = process.wait()
    finally:
        timer.cancel()
        timer.join()  # it may be in the middle of the removal
        stop()
    if code == 125:
        raise RuntimeError("Docker could not run the container for %s" % archive)
    how = "output_limit" if len(data) > OUTPUT else "time_limit" if late.is_set() else "exit_%d" % code
    return data[:OUTPUT].decode("utf-8", "replace"), how


def outputs(archive, command, records):
    """({record: printed text or None}, how the container ended)."""
    text, how = contain(archive, ["python3", "-B", "-I", "-c", INSIDE, json.dumps(command)],
                        [(records, "/records")])
    found = dict.fromkeys(sorted(os.listdir(records)))
    for line in text.splitlines():
        try:
            name, printed = json.loads(line)
        except (ValueError, TypeError):
            continue  # a broken line, or one that the session's code wrote
        if isinstance(name, str) and name in found and isinstance(printed, str):
            found[name] = printed[:TEXT]
    return found, how


def sources(archive):
    """{path: text} of the project's Python files, read inside the archive."""
    found = {}
    with tarfile.open(archive) as files:
        for member in files:
            if member.isfile() and member.name.startswith("project/") and member.name.endswith(".py") \
                    and member.size <= SOURCE:
                found[member.name[len("project/"):]] = files.extractfile(member).read().decode("utf-8", "replace")
    return found


def scorer(task):
    spec = importlib.util.spec_from_file_location("logger_score", os.path.join(task, "staff", "score.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def score(folder, task):
    """The contents of score.json."""
    archive = os.path.join(folder, "after.tar.gz")
    command = json.loads(read(os.path.join(task, "task.json")))["command"]
    printed, how = outputs(archive, command, os.path.join(task, "staff", "held-out"))
    return {"container": how, "score": scorer(task).score(printed, sources(archive)), "outputs": printed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records")
    parser.add_argument("--task", default=os.path.join(BASE, TASK))
    options = parser.parse_args()
    found = score(options.records, options.task)
    with open(os.path.join(options.records, "score.json"), "w") as handle:
        json.dump(found, handle, indent=1)
        handle.write("\n")
    print(json.dumps({"container": found["container"], **found["score"]}))


if __name__ == "__main__":
    main()
