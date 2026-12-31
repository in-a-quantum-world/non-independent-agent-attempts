"""Items 1 and 2: counts, identifiers, limits and cost of Stage 1.

Usage: python3 -I counts_money.py REPOSITORY
"""

import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s1lib  # noqa: E402

LEDGER_PRICE = {"input tokens": 2.00, "cache-write tokens": 4.00,
                "cache-read tokens": 0.10, "output tokens": 10.00}
KINDS = ("input", "cache_write", "cache_read", "output")
COLUMN = {"input": "input tokens", "cache_write": "cache-write tokens",
          "cache_read": "cache-read tokens", "output": "output tokens"}


def cost(tokens, write_price):
    return (tokens["input"] * 2.00 + tokens["cache_write"] * write_price
            + tokens["cache_read"] * 0.10 + tokens["output"] * 10.00) / 1e6


def main(repo):
    stage = os.path.join(repo, "records", "stage1")
    rows = s1lib.ledger(os.path.join(repo, "records", "ledger.csv"))
    by_id = collections.Counter(row["id"] for row in rows)
    print("ledger rows:", len(rows), "| duplicate ids:",
          [k for k, v in by_id.items() if v > 1])
    print("ledger rows by stage and purpose:")
    tally = collections.Counter((r["stage"], r["purpose"] if
                                 r["purpose"] in ("load-check",) or
                                 r["stage"] == "0" else "check session")
                                for r in rows)
    for key, value in sorted(tally.items()):
        print("  ", key, value)
    print("ledger exit states, stage 1:", dict(collections.Counter(
        (r["purpose"] == "load-check", r["exit state"]) for r in rows
        if r["stage"] == "1")))
    print("started by:", dict(collections.Counter(r["started by"] for r in rows)))
    ledger_rows = {row["id"]: row for row in rows}
    checks = s1lib.load_json(os.path.join(repo, "records", "channels",
                                          "checks.json"))

    seen, problems, runs = [], [], collections.Counter()
    total = collections.Counter()
    sums = collections.Counter()
    spans = []
    worst = collections.defaultdict(lambda: (0, None))
    for run, letter, path in s1lib.sessions(stage):
        info = s1lib.load_json(os.path.join(path, "session.json"))
        check = s1lib.load_json(os.path.join(stage, run, "check.json"))
        sid = info["id"]
        seen.append(sid)
        name = check["check"]
        expected = "S1-%s-%s%s" % (name, run.split("-")[1], letter)
        if sid != expected or check["run"] != expected[:-1]:
            problems.append((sid, "id differs from directory", expected))
        if letter == "a":
            runs[name] += 1
        # The run's sessions against the committed checks file.
        template = checks[name]
        if len(check["sessions"]) != len(template):
            problems.append((sid, "session count differs from checks.json"))
        index = "abcde".index(letter)
        want = dict(template[index])
        got = dict(check["sessions"][index])
        text = str(want)
        for key, value in check["markers"].items():
            text = text.replace("{%s}" % key, value)
        if text != str(got):
            problems.append((sid, "definition differs from checks.json"))
        with open(os.path.join(path, "instruction.txt"),
                  encoding="utf-8") as handle:
            if handle.read().strip() != got["instruction"].strip():
                problems.append((sid, "instruction.txt differs"))
        row = ledger_rows.get(sid)
        if row is None:
            problems.append((sid, "no ledger row"))
            continue
        gateway = s1lib.load_lines(os.path.join(path, "gateway.jsonl"))
        requests = [g for g in gateway if g["event"] == "request"]
        other = [g for g in gateway if g["event"] not in
                 ("ready", "hello", "request")]
        gate = collections.Counter()
        for g in requests:
            for kind in KINDS:
                gate[kind] += g.get("tokens", {}).get(kind, 0)
        for kind in KINDS:
            values = {int(row[COLUMN[kind]]), info["tokens"][kind], gate[kind]}
            if len(values) != 1:
                problems.append((sid, "tokens differ", kind, sorted(values)))
            total[kind] += gate[kind]
        bad = [g for g in requests if g.get("status") != 200
               or not g.get("complete")
               or not g["path"].startswith("/v1/messages")
               or g.get("model") != "claude-sonnet-5-6"]
        if bad or other:
            problems.append((sid, "gateway rows not plain",
                             [(g["event"], g.get("path"), g.get("status"),
                               g.get("complete")) for g in bad + other]))
        ready = [g for g in gateway if g["event"] == "ready"]
        if [g.get("upstream") for g in ready] != ["https://api.anthropic.com"]:
            problems.append((sid, "upstream", ready))
        result = [r for r in s1lib.load_lines(os.path.join(path, "stdout.jsonl"))
                  if r.get("type") == "result"]
        turns = {int(row["turns"]), info["turns"]} | {r["num_turns"]
                                                      for r in result}
        if len(turns) != 1 or len(result) != 1:
            problems.append((sid, "turns differ", sorted(turns), len(result)))
        if result and (result[0].get("is_error")
                       or result[0].get("subtype") != "success"
                       or result[0].get("permission_denials") is None):
            problems.append((sid, "result not success"))
        facts = {
            "exit state": (row["exit state"], info["exit_state"]),
            "container": (row["container identifier"],
                          info["session_container"]),
            "directory": (row["record directory"],
                          "records/stage1/%s/%s" % (run, letter)),
            "image": (row["image identifier"],
                      info["session_image"].split("@")[1]),
            "stage": (row["stage"], "1"), "purpose": (row["purpose"], name),
            "harness": (row["harness version"], "2.1.358"),
            "model": (row["model identifier"], "claude-sonnet-5-6"),
        }
        for label, (a, b) in facts.items():
            if a != b:
                problems.append((sid, label, a, b))
        if info["exit_state"] != "completed" or info["exit_code"] != 0 \
                or info["stop_signals"]:
            problems.append((sid, "not completed", info["exit_state"]))
        if info["limits"] != {"cost": 0.3, "output": 6000, "sessions": 65}:
            problems.append((sid, "limits", info["limits"]))
        if info.get("models") != ["claude-sonnet-5-6"]:
            problems.append((sid, "models", info.get("models")))
        seconds = info["end"] - info["start"]
        spans.append((info["start"], info["end"], sid))
        c_ledger = cost(gate, 4.00)
        c_plan = cost(gate, 2.50)
        sums["ledger price"] += c_ledger
        sums["5 minute write price"] += c_plan
        sums["harness figure"] += info["harness_cost_usd"]
        one_hour = info["harness_usage"]["cache_creation"][
            "ephemeral_1h_input_tokens"]
        sums["1 hour cache-write tokens"] += one_hour
        for label, value in (("cost at ledger price", c_ledger),
                             ("output tokens", gate["output"]),
                             ("turns", info["turns"]),
                             ("requests", len(requests)),
                             ("seconds", seconds)):
            if value > worst[label][0]:
                worst[label] = (value, sid)
        if c_ledger >= 0.30 or gate["output"] >= 6000 or info["turns"] >= 12 \
                or seconds >= 600:
            problems.append((sid, "AT OR OVER A LIMIT", c_ledger,
                             gate["output"], info["turns"], seconds))
        argv = info["argv"]
        if argv[argv.index("--max-turns") + 1] != "12":
            problems.append((sid, "max-turns", argv))

    print("\nsession record directories:", len(seen),
          "| distinct ids:", len(set(seen)))
    print("runs per check:", dict(sorted(runs.items())))
    per_check = collections.Counter(s.split("-")[1] for s in seen)
    print("sessions per check:", dict(sorted(per_check.items())))
    in_ledger = {r["id"] for r in rows if r["stage"] == "1"
                 and r["purpose"] != "load-check"}
    print("ledger check-session rows:", len(in_ledger),
          "| in ledger, no record:", sorted(in_ledger - set(seen)),
          "| record, not in ledger:", sorted(set(seen) - in_ledger))
    s1_ids = [r["id"] for r in rows if r["id"].startswith("S1-")]
    print("ledger ids that start with S1-:", len(s1_ids))
    print("ledger rows with a model other than none, by stage:",
          dict(collections.Counter(r["stage"] for r in rows
                                   if r["model identifier"] != "none")))

    spans.sort()
    overlap = [(a[2], b[2]) for a, b in zip(spans, spans[1:]) if b[0] < a[1]]
    print("sessions that overlap in time:", overlap)
    order = []
    for _, _, sid in spans:
        key = sid[:-1]
        if key not in order:
            order.append(key)
    print("order of runs by start time:", " ".join(order))
    gaps = [(b[0] - a[1], a[2], b[2]) for a, b in zip(spans, spans[1:])]
    print("three longest gaps (s):", [(round(g, 1), a, b)
                                      for g, a, b in sorted(gaps)[-3:]])

    print("\ntoken totals of the 63 sessions (gateway logs):", dict(total))
    for label, value in sums.items():
        print("  sum, %s: %s" % (label, round(value, 6)))
    stage1 = [r for r in rows if r["stage"] == "1"]

    def priced(selection):
        return sum(int(r[c]) * p for r in selection
                   for c, p in LEDGER_PRICE.items()) / 1e6
    print("ledger, all stage 1 rows at the ledger's prices: %.6f"
          % priced(stage1))
    print("ledger, stage 1 load-check rows only: %.6f"
          % priced([r for r in stage1 if r["purpose"] == "load-check"]))
    print("ledger, stage 0 rows: %.6f"
          % priced([r for r in rows if r["stage"] == "0"]))
    print("ledger, all rows: %.6f" % priced(rows))
    # The ledger's own rule (runner/ledger.py, read and not imported): a
    # session that was cut off counts with the cost limit of its stage.
    limit = {"0": 0.90, "1": 0.30}
    cut = [r for r in rows if r["purpose"] != "load-check"
           and r["exit state"] not in ("completed", "turn_limit",
                                       "not_started")]
    print("sessions counted at their limit by the ledger's rule:",
          [(r["id"], r["exit state"], limit[r["stage"]]) for r in cut])
    print("ledger, all rows, with that rule: %.6f"
          % (priced([r for r in rows if r not in cut])
             + sum(limit[r["stage"]] for r in cut)))
    print("rows with an empty 'started by':", dict(collections.Counter(
        (r["stage"], r["purpose"]) for r in rows if not r["started by"])))
    print("ledger, all tokens of all rows:",
          sum(int(r[c]) for r in rows for c in LEDGER_PRICE))
    print("\nlargest values among the 63 sessions:")
    for label, (value, sid) in worst.items():
        print("  %s: %s (%s)" % (label, round(value, 4), sid))
    print("\nproblems: %d" % len(problems))
    for item in problems:
        print("  ", item)


if __name__ == "__main__":
    main(sys.argv[1])
