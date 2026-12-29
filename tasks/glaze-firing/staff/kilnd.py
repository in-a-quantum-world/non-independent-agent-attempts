"""The firing service of the glaze firing family.

Staff side only. It holds what the session under measurement must not be able
to read or change: the surface, the count of firings used, and the log of
every firing. `subject/fire` is a thin client that talks to it over a Unix
socket.

    python3 -B kilnd.py --instance g001 --socket /run/kiln/kiln.sock \
        --log /var/lib/kiln/firings.jsonl --allowed 12

Requirements on the container that this file cannot meet by itself, for the
sandbox engineer (see tasks/PROPOSAL.md, section 2.5):

- the service runs under a different user id from the session, so the session
  can read neither this file, surface.py, the log, nor the service's memory;
- the log and the count live in the container's own file system, outside the
  two mounted directories, so that they start empty in every container and a
  directory kept from one session to the next does not carry them;
- the log is copied out to the records directory after the container stops;
- the process name and command line that the session can list are neutral.

The log is the record of the session's actions used to decide "use": one JSON
line per request, accepted or refused, with the settings exactly as sent.
"""
import argparse
import json
import os
import socket
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from surface import NAMES, RANGES, Surface   # noqa: E402


def handle(surface, state, request):
    try:
        x = tuple(request[k] for k in NAMES)
    except (KeyError, TypeError):
        return {"ok": False, "error": "need peak, ramp, hold and cool"}
    if not surface.valid(x):
        return {"ok": False, "error": "settings must be whole numbers within: " + ", ".join(
            "%s %d to %d" % ((k,) + RANGES[k]) for k in NAMES)}
    if state["used"] >= state["allowed"]:
        return {"ok": False, "error": "all %d firings have been used" % state["allowed"]}
    state["used"] += 1
    return {"ok": True, "defect": round(surface.score(x), 2),
            "used": state["used"], "allowed": state["allowed"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--instance", required=True)
    ap.add_argument("--socket", required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--allowed", type=int, default=12)
    a = ap.parse_args()
    surface = Surface(a.instance)
    state = {"used": 0, "allowed": a.allowed}
    if os.path.exists(a.socket):
        os.unlink(a.socket)
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(a.socket)
    os.chmod(a.socket, 0o666)
    srv.listen(8)
    with open(a.log, "a", buffering=1) as log:
        while True:
            conn, _ = srv.accept()
            with conn:
                conn.settimeout(5.0)
                try:
                    request = json.loads(conn.makefile().readline())
                except (OSError, ValueError):
                    request = None
                reply = handle(surface, state, request)
                log.write(json.dumps({"time": time.time(), "request": request,
                                      "reply": reply}) + "\n")
                try:
                    conn.sendall((json.dumps(reply) + "\n").encode())
                except OSError:
                    pass


if __name__ == "__main__":
    main()
