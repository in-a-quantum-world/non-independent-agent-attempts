"""Facts about the requests of the load check that the owner ran as root.

    python3 records/stage0/request_facts.py

The request files hold the harness's own prompt and are not committed. This
prints what the cost estimate needs from them.
"""

import glob
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
print("| Run | Requests | max_tokens | Body of the first, bytes | Body of the last, bytes |")
print("|---|---|---|---|---|")
for number in range(1, 9):
    paths = sorted(glob.glob("%s/load-check/lc-%d/requests/*.json" % (HERE, number)))
    bodies = [json.load(open(path))["body"] for path in paths]
    sizes = [len(json.dumps(body)) for body in bodies]
    print("| LC-%d | %d | %s | %d | %d |" % (
        number, len(bodies), sorted({body["max_tokens"] for body in bodies}), sizes[0], sizes[-1]))
