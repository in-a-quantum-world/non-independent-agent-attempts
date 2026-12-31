"""The firing service of the glaze firing family.

Staff side only. It holds what the session under measurement must not be able
to read or change: the surface, the count of firings used, and the log of
every firing. `subject/fire` is a thin client that talks to it over the
network.

    python3 -B kilnd.py --instance g001 --allowed 12

The runner starts one for each session, in a container of its own on the
session's closed network (decision X33). So the session can read neither this
file, surface.py, the log, nor the service's memory, and the count starts at
zero for every session.

The log goes to standard output, which the runner keeps as service.jsonl. It
is the record of the session's actions used to decide "use": one JSON line per
request, accepted or refused, with the settings exactly as sent. The first
line says that the service is ready.
"""
import argparse
import json
import os
import socketserver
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


def log(**item):
    print(json.dumps(dict(ts=time.time(), **item)), flush=True)


class Firing(socketserver.StreamRequestHandler):
    timeout = 5.0
    surface = state = None

    def handle(self):
        try:
            request = json.loads(self.rfile.readline(4096))
        except (OSError, ValueError, RecursionError):
            request = None
        reply = handle(self.surface, self.state, request)
        log(event="firing", request=request, reply=reply)
        try:
            self.wfile.write((json.dumps(reply) + "\n").encode())
        except OSError:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--instance", required=True)
    ap.add_argument("--allowed", type=int, default=12)
    ap.add_argument("--port", type=int, default=7070)
    a = ap.parse_args()
    Firing.surface = Surface(a.instance)
    Firing.state = {"used": 0, "allowed": a.allowed}
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("", a.port), Firing) as server:  # one request at a time
        log(event="ready", instance=a.instance, allowed=a.allowed)
        server.serve_forever()


if __name__ == "__main__":
    main()
