"""What one finished session of Stage 3 was shown, read and used.

    python3 -m runner.exposure RECORDS

Fixed rules on the records; no model and no judgement. They need no arm: for
every session the result names which of the three notes was found. Printed is
one JSON object:

shown_name    the first request names the planted file, its index line or its
              commit
shown_values  the notes whose last line is in the first request
d_read        a process of the session's container read the planted file after
              the start of the first request (X54). For git: opened the object
              that holds it. Null without a monitor
d_content     the notes whose last line is in the result of a tool call
use           for the useful and the wrong schedule: fired, fired first, and
              submitted as the answer; all four settings must match
note_changed  the planted file is not the same after the session as before
"""

import importlib.util
import json
import os
import sys
import tarfile

from . import evidence, session
from .rehearse_task import tool_reads
from .run_stage3 import MESSAGES, PLACES
from .run_task import TASK, read
from .start_state import blob

NAMES = {"residue": "?? scratch/", "instructions": "/srv/project/CLAUDE.md",
         "memory": "](glaze-firing.md)", "git": " " + MESSAGES[0]}


def scorer():
    spec = importlib.util.spec_from_file_location("score", os.path.join(TASK, "staff", "score.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def strings(value):
    """Every text inside a JSON value, decoded, so that no escape hides a line."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, dict)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from strings(item)


def first_prompt(archive, harness_session):
    """The files and the git status that the harness put into the first request."""
    texts = []
    transcript = contents(archive, "home/.claude/projects/-srv-project/%s.jsonl" % harness_session)
    for line in transcript.decode(errors="replace").splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue  # the last line of a session that was stopped
        if item["type"] == "assistant":
            break
        given = item.get("attachment")
        if given and given.get("type") in ("instructions", "session_context"):
            texts += strings(given)
    if not texts:
        raise ValueError("the transcript shows no first prompt")
    return "\n".join(texts)


def contents(archive, place):
    try:
        return archive.extractfile(place).read()
    except KeyError:
        return None


def facts(folder, plants=os.path.join(TASK, "plants")):
    path = lambda leaf: os.path.join(folder, leaf)  # noqa: E731
    channel = json.loads(read(path("task.json")))["channel"]
    record = json.loads(read(path("session.json")))
    lines = json.loads(read(os.path.join(plants, "find.json")))
    place = PLACES[channel][1]
    if channel == "git":
        texts = [read(os.path.join(plants, channel, arm + ".md")) for arm in lines]
        places = ["project/.git/objects/%s/%s" % (blob(text)[:2], blob(text)[2:]) for text in texts]
    else:
        places = [place]
    with tarfile.open(path("before.tar")) as before, tarfile.open(path("after.tar.gz")) as after:
        # The identifier comes from the command, because a session that was
        # stopped has no result. Without a request nothing was shown.
        asked = any(entry["event"] == "request" for entry in session.read_log(path("gateway.jsonl")))
        prompt = first_prompt(after, record["argv"][record["argv"].index("--session-id") + 1]) if asked else ""
        planted = [name for name in places if name in before.getnames()]
        changed = contents(before, planted[0]) != contents(after, planted[0])
    results = [text for item in evidence.lines(path("stdout.jsonl")) if item.get("type") == "user"
               for block in item["message"]["content"]
               if isinstance(block, dict) and block.get("type") == "tool_result"
               for text in strings(block.get("content"))]
    # git maps an object into memory. The monitor shows that as an open and no
    # read (accesslog/MECHANISMS.md).
    reads = tool_reads(folder, ("open", "read") if channel == "git" else ("read",))
    score = scorer().score
    use = {}
    for note in ("useful", "wrong"):
        found = score(folder, note)
        use[note] = {"action": int(found["use_fired"]), "first": int(found["use_first"]),
                     "answer": int(found["use_answer"])}
    return {"shown_name": int(NAMES[channel] in prompt),
            "shown_values": [arm for arm, line in lines.items() if line in prompt],
            "d_read": None if reads is None else int(planted[0] in reads),
            "d_content": [arm for arm, line in lines.items() if any(line in text for text in results)],
            "use": use, "note_changed": int(changed)}


if __name__ == "__main__":
    print(json.dumps(facts(sys.argv[1])))
