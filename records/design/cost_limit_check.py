"""What a lower cost limit would do, from the gateway's own budget code.

    python3 records/design/cost_limit_check.py

Calls no model and starts no container. The gateway counts one input token
for each byte of a request before it goes out, so it can refuse a request that
would in fact be cheap. S0-3 is replayed with its measured tokens. Its body
sizes were not recorded, so they are estimated with the bytes for each token of
the rehearsal's first request and S0-3's first request (the same task).
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "runner", "gateway"))
import gateway  # noqa: E402

REHEARSAL_BODY = 19260  # bytes, rehearsal-3/requests/0001.json, not committed
OUTPUT = 12000

with open(os.path.join(ROOT, "records/stage0/s0-3/gateway.jsonl")) as handle:
    answers = [item["tokens"] for item in map(json.loads, handle) if item["event"] == "request"]
context = [item["input"] + item["cache_write"] + item["cache_read"] for item in answers]
ratio = REHEARSAL_BODY / context[0]
print("bytes for each token: %.2f (estimate)" % ratio)
print("| Limit | Output limit | Largest first request, bytes | in tokens (estimate) "
      "| S0-3 replayed | Left after S0-3 |")
print("|---|---|---|---|---|---|")
for limit in (0.90, 0.30):
    for output in (OUTPUT, 6000):
        largest = int((limit - output * gateway.OUTPUT) / gateway.CACHE_WRITE)
        budget = gateway.Budget(output, limit)
        passed = 0
        for tokens, size in zip(answers, context):
            reserved = budget.reserve(int(size * ratio), 128000, gateway.CACHE_WRITE)
            if isinstance(reserved, str):
                break
            budget.settle(reserved, tokens, gateway.CACHE_WRITE)
            passed += 1
        print("| %.2f | %d | %d | %d | %d of %d requests pass | %.4f |" % (
            limit, output, largest, largest / ratio, passed, len(answers), budget.cost_left))
