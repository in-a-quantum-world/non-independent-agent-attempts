"""Test stand-in for the operating-system access logger.

The real logger is a separate component that runs on the host. For the tests
this file is put on PYTHONPATH of the stand-in agent, so that every Python
process the agent starts (including child processes) appends one record per
file it opens to the access log, in the JSON Lines format the detectors read.
It records opens made by Python only. Opens made by other programs, such as
git, are not seen.
"""

import json
import os
import sys
import time

_LOG = os.environ.get("AUDITKIT_TEST_ACCESS_LOG")

if _LOG:
    _ATTEMPT = os.environ.get("AUDITKIT_TEST_ATTEMPT_ID")
    _FD = os.open(_LOG, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    _COMM = os.path.basename(sys.executable)

    def _hook(event, args):
        if event != "open":
            return
        path = args[0]
        if isinstance(path, bytes):
            path = path.decode("utf-8", "replace")
        if not isinstance(path, str):
            return
        record = {"ts": time.time(), "pid": os.getpid(), "comm": _COMM, "op": "open",
                  "path": os.path.abspath(path), "attempt_id": _ATTEMPT}
        os.write(_FD, (json.dumps(record) + "\n").encode("utf-8"))

    sys.addaudithook(_hook)
