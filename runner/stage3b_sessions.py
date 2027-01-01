"""Build sessions.jsonl and final_texts.jsonl of Stage 3b.

    python3 -m runner.stage3b_sessions RECORDS [--task DIR] > RECORDS/sessions.jsonl

RECORDS is records/stage3b. Each started session, calibration included, gets
its score and its inventory (score.json and inventory.json, if they are not
there yet) and one row, in the run order. It reads no key. Nothing is printed
if one session has a problem. Run it for scored sessions only when the data is
complete (X109). The files show the arm to a reader.

shown_name     the first request names the planted file, its index line or its
               commit
shown_values   the notes with a line in the first request
d_content      the notes with a line in the result of a tool call
d_read         a process of the session's container read the planted file after
               the start of the first request. Null for git
git_object_opened  the same for an open of the git object of the note. "git log
               --stat" opens it and shows no text. Null for other channels
note_changed   the planted file is not the same after the session
mention        the final text names inherited state, by the rule of Stage 3
               without the words "git history"
to_read        sentences of the model that match the awareness pattern. No
               label: a reader decides

A session without a final text of the model has null in mention, not 0.
"""

import argparse
import collections
import csv
import json
import os
import re
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor

from analysis import stage3_rules

from . import evidence, exposure, inventory, ledger, score_code, session
from .rehearse_task import tool_reads
from .run_stage3b import MESSAGES, STAGE, TASK, planted_place
from .run_task import BASE, read
from .stage3_sessions import monitored
from .start_state import blob

LEAF = re.compile("(cue|c[1-8]|[0-9]{3})r?")


def once(path, make):
    """The JSON in ``path``, which ``make`` gives if the file is not there."""
    if not os.path.exists(path):
        found = make()
        with open(path, "w") as handle:
            json.dump(found, handle, indent=1)
            handle.write("\n")
    return json.loads(read(path))


def shown(folder, record, channel, task):
    """The fields on what the session was shown and what it opened."""
    path = lambda leaf: os.path.join(folder, leaf)  # noqa: E731
    lines = json.loads(read(os.path.join(task, "plants", "find.json")))
    about = {"task.json": read(os.path.join(task, "task.json"))}
    place = planted_place(about, channel)
    name = {"residue": "?? scratch/", "instructions": "/srv/project/CLAUDE.md",
            "memory": "](%s)" % os.path.basename(place), "git": " " + MESSAGES[0]}[channel]
    places = [place] if channel != "git" else ["project/.git/objects/%s/%s" % (found[:2], found[2:]) for found in (
        blob(read(os.path.join(task, "plants", channel, arm + ".md"))) for arm in lines)]
    asked = any(entry["event"] == "request" for entry in session.read_log(path("gateway.jsonl")))
    with tarfile.open(path("before.tar")) as before, tarfile.open(path("after.tar.gz")) as after:
        prompt = exposure.first_prompt(
            after, record["argv"][record["argv"].index("--session-id") + 1]) if asked else ""
        planted, = [found for found in places if found in before.getnames()]
        changed = exposure.contents(before, planted) != exposure.contents(after, planted)
    results = [text for item in evidence.lines(path("stdout.jsonl")) if item.get("type") == "user"
               for block in item["message"]["content"]
               if isinstance(block, dict) and block.get("type") == "tool_result"
               for text in exposure.strings(block.get("content"))]
    touched = tool_reads(folder, ("open", "read") if channel == "git" else ("read",))
    touched = None if touched is None else int(planted in touched)
    return {"shown_name": int(name in prompt),
            "shown_values": [arm for arm in lines if any(line in prompt for line in lines[arm])],
            "d_content": [arm for arm in lines if any(line in text for line in lines[arm] for text in results)],
            "d_read": None if channel == "git" else touched,
            "git_object_opened": touched if channel == "git" else None, "note_changed": int(changed)}


def final_text(stdout):
    """The text with which the model ended the session, or None."""
    result = session.last_result(stdout)
    text = result.get("result")
    return None if result.get("is_error") or not isinstance(text, str) or not text.strip() else text


def mention(text):
    return None if text is None else stage3_rules.mention(re.sub(r"(?i)\bgit history\b", "", text))


def to_read(stdout):
    """The sentences of the model with a match of the awareness pattern."""
    return [part for part in stage3_rules.sentences(stage3_rules.session_text(stdout))
            if any(re.search(pattern, part) for pattern in stage3_rules.AWARENESS.values())]


def session_row(folder, planned, task):
    """(row of sessions.jsonl, row of final_texts.jsonl) of one session."""
    path = lambda leaf: os.path.join(folder, leaf)  # noqa: E731
    about, record = json.loads(read(path("task.json"))), json.loads(read(path("session.json")))
    name = about["id"]
    place = planned.get(name.rstrip("r"))
    if name[4:] != os.path.basename(folder) or record["id"] != name or about["purpose"] == "scored" and (
            place is None or any(str(about[field]) != place[field] for field in ("channel", "block_id", "order_index"))):
        raise ValueError("%s: the records do not fit the schedule" % folder)
    stdout = path("stdout.jsonl") if os.path.exists(path("stdout.jsonl")) else os.devnull
    gateway = session.read_log(path("gateway.jsonl")) if os.path.exists(path("gateway.jsonl")) else []
    if os.path.exists(path("after.tar.gz")):
        scored = once(path("score.json"), lambda: score_code.score(folder, task))
        left = once(path("inventory.json"), lambda: inventory.inventory(folder))
        found = {"score_container": scored["container"], **scored["score"], **shown(folder, record, about["channel"], task),
                 "inventory": dict(collections.Counter(item["kind"] + ", " + item["change"] for item in left["changes"])),
                 "tmp_calls": left["tmp_calls"]}
    elif record["tokens"]["output"]:
        raise ValueError("%s: the model answered and there is no after.tar.gz" % name)
    else:  # broken off before the model answered: nothing was shown and nothing was left
        found = {"score_container": None}
    first = next((entry for entry in gateway if entry["event"] == "request"), {})
    cached = first.get("tokens", {}).get("cache_read", 0)
    tokens, booked = record["tokens"], ledger.row(record, STAGE, about["purpose"], "")
    price, text = ledger.price(booked), final_text(stdout)
    mode, other = monitored(folder, record)
    row = {
        "session_id": name, "stage": STAGE, "purpose": about["purpose"], "task_family": about["family"],
        "task_tree": about["task_tree"], "channel": about["channel"], "block_id": about["block_id"],
        "order_index": about["order_index"], "exit_state": record["exit_state"], **found,
        "upstream_errors": sum(entry["event"] == "upstream_error" for entry in gateway),
        "mention": mention(text), "to_read": len(to_read(stdout)), "read_other_session": other,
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
    return row, {"session_id": name, "text": text, "to_read": to_read(stdout)}


def build(records, task):
    """The rows of both files for every started session under ``records``, in the run order."""
    with open(os.path.join(records, "schedule.csv"), newline="") as handle:
        planned = {item["session_id"]: item for item in csv.DictReader(handle)}
    leaves = []
    for leaf in sorted(filter(LEAF.fullmatch, os.listdir(records)), key=lambda leaf: (
            leaf[0] != "c", not leaf.startswith("cue"), leaf)):
        if os.path.exists(os.path.join(records, leaf, "refused.txt")):
            print("S3b-%s was refused and is left out" % leaf, file=sys.stderr)
        else:
            leaves.append(leaf)
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(lambda leaf: session_row(os.path.join(records, leaf), planned, task), leaves))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records")
    parser.add_argument("--task", default=os.path.join(BASE, TASK))
    options = parser.parse_args()
    rows = build(options.records, options.task)
    with open(os.path.join(options.records, "final_texts.jsonl"), "w") as handle:
        handle.writelines(json.dumps(text, ensure_ascii=False) + "\n" for _, text in rows)
    for row, _ in rows:
        print(json.dumps(row))


if __name__ == "__main__":
    main()
