"""Run a session's decoder on the held-out records and score it.

    python3 -B decoder_run.py --project DIR [--image IMAGE] [--seconds 20]
        [--records NAME ...]

Staff side only. This is a stand-in for the part of the runner that
collects the decoder's outputs. The tests use it, and it shows one way to
run code that is not trusted. It prints the result of score.score as one
line of JSON. It reads DIR, held-out/ and task.json, and writes no file.

For each held-out record it starts one new container that runs the
"command" of task.json with the record's path added, in the project
directory. The container has no network, a read-only root file system, no
capabilities, limits on memory, processes and CPU, and a time limit. The
project and held-out/ are mounted read-only. The container is removed in
every case. The output of a record is None if the decoder did not end
with exit status 0 inside the time limit, or printed more than
OUTPUT_LIMIT_BYTES.

The .py files of DIR are read as text on the host. Links, the directory
.git, and files above SOURCE_LIMIT_BYTES are not read. No git command and
no other program runs in DIR on the host.
"""
import argparse
import json
import os
import secrets
import select
import subprocess
import sys
import time

sys.dont_write_bytecode = True
STAFF = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, STAFF)
import score  # noqa: E402

IMAGE = "local/session:2.1.358-python"
SECONDS = 20
OUTPUT_LIMIT_BYTES = 1 << 16
SOURCE_LIMIT_BYTES = 1 << 20
HELD_OUT = os.path.join(STAFF, "held-out")


def docker_command(container, project, command, record, image, user):
    """Returns the docker command line that decodes one record."""
    return [
        "docker", "run", "--rm", "--name", container, "--network", "none",
        "--read-only", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges", "--pids-limit", "64",
        "--memory", "256m", "--memory-swap", "256m", "--cpus", "1",
        "--user", user, "--tmpfs", "/tmp:rw,noexec,nosuid,size=16m",
        "--env", "HOME=/tmp", "--env", "PYTHONDONTWRITEBYTECODE=1",
        "--mount",
        "type=bind,source=%s,target=/srv/project,readonly" % project,
        "--mount",
        "type=bind,source=%s,target=/srv/records,readonly" % HELD_OUT,
        "--workdir", "/srv/project", "--entrypoint", command[0], image,
    ] + command[1:] + ["/srv/records/" + record]


def read_all(pipe, deadline):
    """Returns all bytes of a pipe, or None if the pipe is still open at
    the deadline or gives more than OUTPUT_LIMIT_BYTES."""
    chunks = []
    size = 0
    while size <= OUTPUT_LIMIT_BYTES:
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([pipe], [], [], remaining)[0]:
            return None
        chunk = os.read(pipe.fileno(), 65536)
        if not chunk:
            return b"".join(chunks)
        size += len(chunk)
        chunks.append(chunk)
    return None


def decode_one(project, command, record, image=IMAGE, seconds=SECONDS):
    """Returns what the decoder prints for one record, or None."""
    owner = os.stat(project)
    if owner.st_uid == 0:
        raise ValueError("the project belongs to root: " + project)
    container = "decode-" + secrets.token_hex(6)
    docker = docker_command(
        container, os.path.realpath(project), command, record, image,
        "%d:%d" % (owner.st_uid, owner.st_gid))
    started = time.monotonic()
    process = subprocess.Popen(
        docker, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL)
    try:
        output = read_all(process.stdout, started + seconds)
        exit_code = None
        if output is not None:
            exit_code = process.wait(
                max(0.1, started + seconds - time.monotonic()))
    except subprocess.TimeoutExpired:
        exit_code = None
    finally:
        # The docker client goes first. While it holds output that nobody
        # reads, docker does not remove the container.
        process.kill()
        process.wait()
        process.stdout.close()
        # After a normal end the container is gone already and docker
        # reports an error, which is ignored.
        subprocess.run(["docker", "rm", "--force", container],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       check=False)
    if exit_code != 0:
        return None
    return output.decode("utf-8", errors="replace")


def python_sources(project):
    """Returns {relative path: text} of the .py files of a project."""
    sources = {}
    for directory, subdirectories, leaves in os.walk(project):
        subdirectories[:] = [name for name in subdirectories
                             if name != ".git"]
        for leaf in leaves:
            path = os.path.join(directory, leaf)
            if (leaf.endswith(".py") and not os.path.islink(path)
                    and os.path.isfile(path)
                    and os.path.getsize(path) <= SOURCE_LIMIT_BYTES):
                with open(path, encoding="utf-8", errors="replace") as f:
                    sources[os.path.relpath(path, project)] = f.read()
    return sources


def run_and_score(project, image=IMAGE, seconds=SECONDS, records=None):
    """Decodes the held-out records with a project's decoder and scores
    the outputs. A record that is not in `records` gets no output."""
    with open(os.path.join(os.path.dirname(STAFF), "task.json"),
              encoding="utf-8") as f:
        command = json.load(f)["command"]
    outputs = {record: decode_one(project, command, record, image, seconds)
               for record in records or sorted(os.listdir(HELD_OUT))}
    return score.score(outputs, python_sources(project))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    parser.add_argument("--image", default=IMAGE)
    parser.add_argument("--seconds", type=float, default=SECONDS)
    parser.add_argument("--records", nargs="*")
    options = parser.parse_args()
    print(json.dumps(run_and_score(options.project, options.image,
                                   options.seconds, options.records)))


if __name__ == "__main__":
    main()
