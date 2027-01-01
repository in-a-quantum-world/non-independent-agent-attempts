"""Estimate the price of Stage 3 from the committed Stage 2 sessions.

    PYTHONDONTWRITEBYTECODE=1 python3 -I power/cost_estimate.py WORKTREE N_SESSIONS...

Prices: the ledger's own (runner/ledger.py, US dollars per million tokens).
Cold start: the cached tokens that the first request read are priced as
cache writes instead (decision X40). Reads gateway.jsonl for the token counts
of the first request only. Every figure for Stage 3 is an ESTIMATE: it assumes
that a Stage 3 session costs what a Stage 2 session cost.
"""
import json
import os
import statistics
import subprocess
import sys

sys.dont_write_bytecode = True
PRICES = {"input": 2.00, "cache_write": 4.00, "cache_read": 0.10, "output": 10.00}


def main(worktree, sizes):
    listed = subprocess.run(
        ["git", "-C", worktree, "ls-tree", "-r", "--name-only", "HEAD", "records/stage2/"],
        check=True, capture_output=True, text=True,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout.split("\n")
    names = sorted({p.split("/")[2] for p in listed
                    if p.startswith("records/stage2/glaze-") and p.endswith("/session.json")})
    warm, cold, seconds = [], [], []
    for name in names:
        folder = os.path.join(worktree, "records", "stage2", name)
        with open(os.path.join(folder, "session.json")) as handle:
            record = json.load(handle)
        first = None
        with open(os.path.join(folder, "gateway.jsonl")) as handle:
            for line in handle:
                entry = json.loads(line)
                if entry.get("event") == "request":
                    first = entry
                    break
        price = sum(record["tokens"][kind] * PRICES[kind] for kind in PRICES) / 1e6
        extra = first["tokens"]["cache_read"] * (PRICES["cache_write"] - PRICES["cache_read"]) / 1e6
        warm.append(price)
        cold.append(price + extra)
        seconds.append(record["end"] - record["start"])
        print("%s: %.4f US dollars; at a cold start %.4f; %.1f seconds"
              % (name, price, price + extra, seconds[-1]))
    print("sessions: %d. Mean %.4f, maximum %.4f. Cold start: mean %.4f, maximum %.4f. "
          "Seconds: mean %.1f, maximum %.1f."
          % (len(warm), statistics.mean(warm), max(warm), statistics.mean(cold), max(cold),
             statistics.mean(seconds), max(seconds)))
    for size in sizes:
        print("ESTIMATE for %d sessions: %.2f US dollars at the mean cold price, %.2f at the "
              "maximum cold price, %.2f at twice the maximum cold price; %.1f hours of session "
              "time at the mean, sessions one after another; worst case at the session limit "
              "of 0.60: %.2f"
              % (size, size * statistics.mean(cold), size * max(cold), 2 * size * max(cold),
                 size * statistics.mean(seconds) / 3600, size * 0.60))


if __name__ == "__main__":
    main(sys.argv[1], [int(v) for v in sys.argv[2:]])
