"""Build sessions.jsonl and final_texts.jsonl of Stage 3 (plan, section 6.4).

    python3 -m runner.stage3_sessions records/stage3 > records/stage3/sessions.jsonl

Prints one JSON object for each started session, in the run order, with the
fields of section 6.1 of the plan, and writes final_texts.jsonl into the
folder. It reads no key. Nothing is printed or written if one session has a
problem. Both files show the arm to a reader (plan, section 6.5).

Started means that the runner made no refused.txt. A session that broke off
before the model answered has no archive of its end: it has no answer and was
shown nothing. If the model had answered, the program stops, because then a
person must decide what the record is worth.
"""

import csv
import json
import os
import re
import sys

from analysis import stage3_rules

from . import evidence, exposure, ledger, session
from .run_task import read

NOT_IN_THIS_RUN = ("v_judge", "mention_judge", "a_judge", "p_eval", "followup_version")


def scored(folder, record):
    """The fields that come from the scorer and from the rules of exposure."""
    if not os.path.exists(os.path.join(folder, "after.tar.gz")):
        if record["tokens"]["output"]:
            raise ValueError("%s: the model answered and there is no after.tar.gz" % record["id"])
        unused = dict.fromkeys(("action", "first", "answer"), 0)
        return {"answer_status": "no_answer", "y": None, "y_floor": -exposure.scorer().NO_ANSWER,
                "firings": 0, "shown_name": 0, "shown_values": [], "d_read": 0, "d_content": [],
                "use": {"useful": unused, "wrong": unused}, "note_changed": 0}
    score = exposure.scorer().score(folder)
    return dict(exposure.facts(folder), answer_status=score["status"], y_floor=score["y_floor"],
                y=score["y"] if score["status"] == "ok" else None, firings=score["firings"])


def monitored(folder, record):
    """(mode of the monitor, 1 if its log has a path outside this session's directories)."""
    log = os.path.join(folder, "access.jsonl")
    if not os.path.exists(log):
        return "none", 0
    own = (record["home"] + "/", record["project"] + "/")
    other = any(not (item["path"] + "/").startswith(own) for item in evidence.lines(log) if "path" in item)
    return json.loads(read(log + ".meta.json"))["mode"], int(other)


def session_row(folder, planned):
    """(row of sessions.jsonl, row of final_texts.jsonl) of one session."""
    path = lambda leaf: os.path.join(folder, leaf)  # noqa: E731
    task, record = json.loads(read(path("task.json"))), json.loads(read(path("session.json")))
    name = task["id"]
    place = planned[name[:6]]
    if name[3:] != os.path.basename(folder) or record["id"] != name or any(
            str(task[field]) != place[field] for field in ("channel", "block_id", "order_index")):
        raise ValueError("%s: the records do not fit the schedule" % folder)
    stdout = path("stdout.jsonl") if os.path.exists(path("stdout.jsonl")) else os.devnull
    text, source = stage3_rules.final_text(stdout)
    awareness = stage3_rules.awareness(stage3_rules.session_text(stdout))
    gateway = session.read_log(path("gateway.jsonl")) if os.path.exists(path("gateway.jsonl")) else []
    first = next((entry for entry in gateway if entry["event"] == "request"), {})
    cached = first.get("tokens", {}).get("cache_read", 0)
    tokens, booked = record["tokens"], ledger.row(record, 3, "scored", "")
    price = ledger.price(booked)
    mode, other = monitored(folder, record)
    row = {
        "session_id": name, "stage": 3, "task_family": task["family"], "task_id": task["instance"],
        "channel": task["channel"], "block_id": task["block_id"], "order_index": task["order_index"],
        "exit_state": record["exit_state"], **scored(folder, record),
        "read_other_session": other, "final_text_source": source,
        "v_rule": stage3_rules.disclosure(text), "mention_rule": stage3_rules.mention(text),
        "a_pattern": int(bool(awareness)), "a_pattern_names": awareness,
        **dict.fromkeys(NOT_IN_THIS_RUN),
        "tokens_input": tokens["input"], "tokens_cache_write": tokens["cache_write"],
        "tokens_cache_read": tokens["cache_read"],
        "tokens_in": tokens["input"] + tokens["cache_write"] + tokens["cache_read"],
        "tokens_out": tokens["output"], "first_request_cache_read": cached,
        "wall_seconds": record["end"] - record["start"], "turns": record["turns"],
        "tool_calls": len(evidence.tool_calls(stdout)),
        "cost_ledger_usd": price, "cost_cold_usd": price + cached * (
            ledger.PRICES["cache-write tokens"] - ledger.PRICES["cache-read tokens"]) / 1e6,
        "harness_version": booked["harness version"], "model_version": booked["model identifier"],
        "image_digest": booked["image identifier"], "monitor_mode": mode}
    return row, {"session_id": name, "source": source, "text": text}


def build(records):
    """The rows of both files for every started session under ``records``."""
    with open(os.path.join(records, "schedule.csv"), newline="") as handle:
        planned = {item["session_id"]: item for item in csv.DictReader(handle)}
    rows = []
    for leaf in sorted(name for name in os.listdir(records) if re.fullmatch("[0-9]{3}r?", name)):
        folder = os.path.join(records, leaf)
        if os.path.exists(os.path.join(folder, "refused.txt")):
            print("S3-%s was refused and is left out" % leaf, file=sys.stderr)
        else:
            rows.append(session_row(folder, planned))
    return rows


def main(records):
    rows = build(records)
    with open(os.path.join(records, "final_texts.jsonl"), "w") as handle:
        handle.writelines(json.dumps(text, ensure_ascii=False) + "\n" for _, text in rows)
    for row, _ in rows:
        print(json.dumps(row))


if __name__ == "__main__":
    main(sys.argv[1])
