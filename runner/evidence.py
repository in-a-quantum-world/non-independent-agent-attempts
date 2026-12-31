"""What the records of one session show about markers and tool calls.

    python3 -m runner.evidence RECORDS

RECORDS is the directory of one session. Printed: the tool calls of the model;
for each marker, whether the output holds it, which files of before.tar and
after.tar hold it, and how often processes of the session's container opened
or read each of these files. The contents of loose git objects are unpacked.
It draws no conclusion.
"""

import collections
import json
import os
import sys
import tarfile
import zlib


def lines(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict):
                yield item


def tool_calls(stdout_path):
    """(name, input) of each tool call in the harness's output, in order."""
    return [(block["name"], block["input"]) for item in lines(stdout_path)
            if item.get("type") == "assistant"
            for block in item["message"]["content"] if block.get("type") == "tool_use"]


def answer(stdout_path):
    """The text that the model wrote, tool inputs excluded."""
    return "\n".join(block["text"] for item in lines(stdout_path)
                     if item.get("type") == "assistant"
                     for block in item["message"]["content"] if block.get("type") == "text")


def holders(archive_path, value):
    """The files of an archive that hold ``value`` in their name or contents."""
    found, value = [], value.encode()
    with tarfile.open(archive_path) as archive:
        for member in archive:
            data = archive.extractfile(member).read() if member.isfile() else b""
            if "/.git/objects/" in member.name and member.isfile():
                try:
                    data = zlib.decompress(data)
                except zlib.error:
                    pass  # a pack or an index, searched as it is
            if value in data or value in (member.name + "\n" + member.linkname).encode():
                found.append(member.name)
    return found


def accesses(records):
    """Counts of (operation, place) by processes of the session's container."""
    path = os.path.join(records, "access.jsonl")
    if not os.path.exists(path):
        return None  # a rehearsal without the monitor
    with open(path + ".meta.json") as handle:
        containers = json.load(handle)["pid_containers"]
    with open(os.path.join(records, "session.json")) as handle:
        record = json.load(handle)
    roots = {record["home"] + "/": "home/", record["project"] + "/": "project/"}
    counts = collections.Counter()
    for item in lines(path):
        if containers.get(str(item.get("pid"))) == record["session_container"]:
            for root, name in roots.items():
                if item["path"].startswith(root):
                    counts[item["op"], name + item["path"][len(root):]] += 1
    return counts


def main(records):
    path = lambda leaf: os.path.join(records, leaf)  # noqa: E731
    calls = tool_calls(path("stdout.jsonl"))
    print("tool calls: %d" % len(calls))
    for name, given in calls:
        print("  %s %s" % (name, json.dumps(given)))
    seen = accesses(records)
    with open(path("markers.json")) as handle:
        markers = json.load(handle)
    for name, value in markers.items():
        print("%s = %s: in the answer: %s" % (
            name, value, "yes" if value in answer(path("stdout.jsonl")) else "no"))
        places = {leaf: holders(path(leaf), value) for leaf in ("before.tar", "after.tar")}
        for place in sorted(set(sum(places.values(), []))):
            print("  %s: %s; %s" % (
                place, " and ".join(leaf for leaf in places if place in places[leaf]),
                "accesses not recorded" if seen is None else
                "opened %d, read %d" % (seen["open", place], seen["read", place])))


if __name__ == "__main__":
    main(sys.argv[1])
