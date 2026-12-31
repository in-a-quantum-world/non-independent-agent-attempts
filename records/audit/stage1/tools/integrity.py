"""Items 1, 2 and 8: gateway logs outside the ledger, run commits, thinking.

Usage: python3 -I integrity.py REPOSITORY
"""

import collections
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s1lib  # noqa: E402


def main(repo):
    records = os.path.join(repo, "records")
    rows = s1lib.ledger(os.path.join(records, "ledger.csv"))
    listed = {row["record directory"]: row for row in rows}
    print("== every gateway log under records/ ==")
    tally = collections.Counter()
    unlisted = []
    for current, dirs, files in os.walk(records):
        for name in files:
            if not name.endswith("gateway.jsonl"):
                continue
            path = os.path.join(current, name)
            lines = s1lib.load_lines(path)
            upstream = [g.get("upstream") for g in lines
                        if g.get("event") == "ready"]
            tokens = sum(sum(g.get("tokens", {}).values()) for g in lines
                         if g.get("event") == "request")
            real = any(u and "anthropic.com" in u for u in upstream)
            place = os.path.relpath(current, repo)
            row = listed.get(place)
            tally[(real, row is not None, tokens > 0)] += 1
            if real and (row is None or row["model identifier"] == "none"):
                unlisted.append((place, tokens, name))
    print("(upstream is the provider, has a ledger row, has tokens): count")
    for key, value in sorted(tally.items()):
        print("  ", key, value)
    print("logs with the provider as upstream and no ledger row with a model:",
          unlisted or "none")

    print("\n== run definitions ==")
    stage = os.path.join(records, "stage1")
    commits = collections.Counter()
    for run in sorted(os.listdir(stage)):
        path = os.path.join(stage, run, "check.json")
        if s1lib.SESSION_DIR.match(run):
            commits[s1lib.load_json(path)["commit"]] += 1
    print("commit named in check.json:", dict(commits))
    with open(os.path.join(records, "channels", "checks.json"), "rb") as handle:
        print("SHA-256 of checks.json now:",
              hashlib.sha256(handle.read()).hexdigest())

    print("\n== telemetry that the harness could not send ==")
    with_file = events = 0
    for run, letter, path in s1lib.sessions(stage):
        after, _ = s1lib.tar_files(os.path.join(path, "after.tar"))
        info = s1lib.load_json(os.path.join(path, "session.json"))
        mine = [n for n in after if "/telemetry/1p_failed_events." in n
                and info["harness_session"] in n]
        with_file += bool(mine)
        paths = set()
        for g in s1lib.load_lines(os.path.join(path, "gateway.jsonl")):
            if g.get("event") not in ("ready",):
                paths.add((g.get("method"), g.get("path"), g.get("status")))
        events += len(paths - {("HEAD", "/api/hello", 200),
                               ("POST", "/v1/messages?beta=true", 200)})
    print("sessions that left a file of failed events of their own:",
          with_file, "of 63")
    print("gateway rows other than HEAD /api/hello and POST /v1/messages:",
          events)

    print("\n== thinking blocks in stdout.jsonl ==")
    kinds = collections.Counter()
    for run, letter, path in s1lib.sessions(stage):
        for row in s1lib.load_lines(os.path.join(path, "stdout.jsonl")):
            if row.get("type") != "assistant":
                continue
            for block in row["message"].get("content", []):
                if block.get("type") == "thinking":
                    kinds[("thinking", "text present" if block.get(
                        "thinking") else "text empty")] += 1
                else:
                    kinds[(block.get("type"), "")] += 1
    print(dict(kinds))


if __name__ == "__main__":
    main(sys.argv[1])
