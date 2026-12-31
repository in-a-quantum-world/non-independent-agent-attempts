"""Print ledger rows for the seven stand-in containers without one (audit F1).

    python3 records/stage0/standin_rows.py

A proposal: it writes no file. The values are from each session.json. As for
a load check, the model is "none" and the token columns are zero.
"""

import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
from runner import ledger  # noqa: E402

PLACES = ["build-checks/gateway-lost", "build-checks-2/gateway-lost", "build-checks-3/gateway-lost",
          "rehearsal-2/records/stage0/s0-1", "rehearsal-2/sub-agent",
          "rehearsal-3/records/stage0/s0-1", "rehearsal-3/sub-agent"]
os.environ["SUDO_USER"] = "rucha"  # the owner started all seven as root
writer = csv.DictWriter(sys.stdout, ledger.COLUMNS, lineterminator="\n")
writer.writeheader()
for number, place in enumerate(PLACES, 9):
    with open(os.path.join(HERE, place, "session.json")) as handle:
        record = json.load(handle)
    assert record["session_image"] == ledger.session.SESSION_IMAGE
    record["id"] = "LC-%d" % number
    writer.writerow(ledger.row(record, 0, "load-check", "records/stage0/" + place))
