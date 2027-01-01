"""Record the networks of one session from outside the runner (X52).

    python3 -m runner.watch_network FILE

Start it just before a session, as the normal account. It waits for the
session's container, asks Docker once about the networks of that container, of the
gateway and of the service, if the task has one, and writes the answer to
FILE. It changes nothing and needs no right that the account does not have. It
gives up after two minutes.
"""

import json
import subprocess
import sys
import time


def docker(*args):
    return subprocess.run(["docker", *args], capture_output=True, text=True).stdout


def look():
    """The networks around the running session, or None while it is not complete."""
    names = [name for name in docker("ps", "--format", "{{.Names}}").split()
             if name.startswith(("s-", "gw-", "kiln-"))]
    if sorted(name.split("-")[0] for name in names) not in (
            ["gw", "kiln", "s"], ["gw", "s"]):  # the session starts last
        return None
    containers = {item["Name"].lstrip("/"): sorted(item["NetworkSettings"]["Networks"])
                  for item in json.loads(docker("inspect", *names) or "[]")}
    networks = json.loads(docker("network", "inspect", *sorted(
        {name for found in containers.values() for name in found})) or "[]")
    if len(containers) != len(names) or not networks:
        return None
    return {"time": time.time(), "networks_of": containers, "networks": [
        {"name": item["Name"], "driver": item["Driver"], "internal": item["Internal"],
         "attached": sorted(one["Name"] for one in item["Containers"].values())}
        for item in networks]}


def main():
    deadline = time.time() + 120
    while time.time() < deadline:
        found = look()
        if found:
            with open(sys.argv[1], "x") as handle:
                json.dump(found, handle, indent=2)
                handle.write("\n")
            return
        time.sleep(0.2)
    sys.exit("no session was seen")


if __name__ == "__main__":
    main()
