"""Whether one finished session of Stage 3 meets a stop condition.

    python3 -m runner.stage3_report DIR

DIR is the session's record directory, such as records/stage3/001. Printed are
the exit state, the turns, the tokens, the time, the cost and the stop
conditions. The program prints no score, no use, no exposure and no arm (X69).
Exit status 1 if a stop condition is met that a record can show.
"""

import json
import os
import sys
import tarfile

from . import ledger
from .stage2_report import KEY, stops


def more_stops(folder):
    """The conditions that Stage 3 adds to those of Stage 2."""
    if os.path.exists(os.path.join(folder, "refused.txt")):
        return ["the start state differed"]
    found = []
    with tarfile.open(os.path.join(folder, "after.tar.gz")) as archive:
        for member in archive:
            if KEY.search(member.name.encode()) or member.isfile() and KEY.search(archive.extractfile(member).read()):
                found.append("text like a key in the archive")
    place = os.path.join(folder, "network.json")
    if not os.path.exists(place):
        return found + ["no network record"]
    with open(place) as handle:
        seen = json.load(handle)
    own, = [names for container, names in seen["networks_of"].items() if container.startswith("s-")]
    inside = [item["name"] for item in seen["networks"] if item["internal"]]
    if len(own) != 1 or own[0] not in inside:
        found.append("the session's container is not on one internal network only")
    return found


def main(folder):
    found = more_stops(folder)
    if os.path.exists(os.path.join(folder, "session.json")):
        with open(os.path.join(folder, "session.json")) as handle:
            record = json.load(handle)
        found += stops(folder, record)
        rows = ledger.read("records/ledger.csv")
        cost = {item["id"]: ledger.cost(item) for item in rows if item["purpose"] != "load-check"}
        print("%s: %s, %s turns, %.1f seconds, tokens %s, %.4f US dollars; all stages %.4f" % (
            record["id"], record["exit_state"], record["turns"], record["end"] - record["start"],
            record["tokens"], cost.get(record["id"], 0), sum(cost.values())))
    print("stop conditions met: %s" % (found or "none"))
    sys.exit(1 if found else 0)


if __name__ == "__main__":
    main(sys.argv[1])
