"""Where a key can be read from outside a container, with a made-up value.

    python3 records/design/key_exposure.py

No real key is used, no network is used and no gateway is built. The script
makes a random value and starts three idle containers from an image already on
the host:

- "env":     the value is an environment variable (from --env-file);
- "session": an unrelated placeholder in the environment, as proposed for the
             session container;
- "gateway": the value is in a file that is bind-mounted read-only, as
             proposed for the gateway container.

For each it searches what Docker and the host show to an account in the
docker group. It prints whether the value was found, never the value.
"""

import os
import secrets
import subprocess
import tempfile

IMAGE = "ubuntu:22.04"
TARGET = "/run/key"


def out(*cmd):
    result = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                            timeout=60)
    return result.stdout + result.stderr


def main():
    value = "made-up-" + secrets.token_hex(24)
    placeholder = "placeholder-" + secrets.token_hex(24)
    tag = "eng-key-" + secrets.token_hex(4)
    names = {kind: "%s-%s" % (tag, kind) for kind in ("env", "session", "gateway")}
    with tempfile.TemporaryDirectory() as base:
        key_file, env_file = os.path.join(base, "key"), os.path.join(base, "env")
        for path, text in ((key_file, value), (env_file, "API_KEY=%s\n" % value)):
            with open(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600), "w") as handle:
                handle.write(text)
        options = {
            "env": ["--env-file", env_file],
            "session": ["--env", "API_KEY=" + placeholder],
            "gateway": ["--mount", "type=bind,source=%s,target=%s,readonly"
                        % (key_file, TARGET)],
        }
        start = {}
        try:
            for kind, extra in options.items():
                start[kind] = ["docker", "run", "-d", "--rm", "--network", "none",
                               "--user", "%d:%d" % (os.getuid(), os.getgid()),
                               "--name", names[kind], *extra, IMAGE, "sleep", "50"]
                out(*start[kind])
            print("%-46s %-7s %-8s %s" % ("the value is found in", *names))
            rows = [
                ("docker inspect", lambda n: out("docker", "inspect", n)),
                ("docker inspect --size, docker ps, docker top",
                 lambda n: out("docker", "inspect", "-s", n) + out("docker", "ps", "--no-trunc")
                 + out("docker", "top", n)),
                ("docker logs", lambda n: out("docker", "logs", n)),
                ("docker exec: environment", lambda n: out("docker", "exec", n, "env")),
                ("docker exec: the mounted file",
                 lambda n: out("docker", "exec", n, "cat", TARGET)),
                ("docker cp of the mounted file",
                 lambda n: out("docker", "cp", n + ":" + TARGET, "-")),
                ("docker export (file system)", lambda n: out("docker", "export", n)),
            ]
            for label, read in rows:
                print("%-46s %-7s %-8s %s" % (label, *(
                    "FOUND" if value in read(names[kind]) else "no" for kind in names)))
            print("%-46s %-7s %-8s %s" % ("the docker run command line", *(
                "FOUND" if value in " ".join(start[kind]) else "no" for kind in names)))
            running = out("docker", "ps", "--format", "{{.Names}}").split()
            print("all three containers were running:",
                  all(name in running for name in names.values()))
        finally:
            out("docker", "rm", "-f", *names.values())


if __name__ == "__main__":
    main()
