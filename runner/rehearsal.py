"""What the checks share: a stand-in API on its own network, and a probe."""

import os
import secrets
import time
from contextlib import contextmanager

from . import session

HERE = os.path.dirname(os.path.abspath(__file__))


@contextmanager
def stand_in(out, *options):
    """Start the stand-in; yield its network and its address on that network."""
    network = "up-" + secrets.token_hex(6)
    name = "api-" + secrets.token_hex(6)
    os.makedirs(out)
    session.docker("network", "create", "--internal", network)
    try:
        session.docker(
            "run", "-d", "--name", name, "--network", network,
            "--user", "%d:%d" % (os.getuid(), os.getgid()),
            "--mount", "type=bind,source=%s,target=/standin.py,readonly"
            % os.path.join(HERE, "standin.py"),
            "--mount", "type=bind,source=%s,target=/requests" % out,
            "--entrypoint", "/usr/bin/python3", session.GATEWAY_IMAGE,
            "-B", "/standin.py", *options)
        time.sleep(1)
        yield network, "http://%s:9090" % name
    finally:
        session.docker("rm", "-f", name, check=False)
        session.docker("network", "rm", network)


def python_in(network, code, *arguments):
    """Run Python code in a throwaway container on ``network``; return its output."""
    return session.docker("run", "--rm", "--network", network, "--entrypoint",
                          "/usr/bin/python3", session.GATEWAY_IMAGE, "-c", code, *arguments)
