"""Prints what the records of one Stage 1 session hold. Reads only.

    python3 -I dump_session.py RECORDS_DIR_OF_ONE_SESSION
"""
import collections
import hashlib
import json
import os
import re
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


def members(path):
    """name -> (kind, sha256 of content, content) for one archive."""
    out = {}
    with tarfile.open(path) as archive:
        for m in archive:
            data = archive.extractfile(m).read() if m.isfile() else b""
            kind = "f" if m.isfile() else "d" if m.isdir() else "l"
            out[m.name] = (kind, hashlib.sha256(data).hexdigest(), data,
                           m.linkname)
    return out


def searchable(name, data):
    if "/.git/objects/" in name:
        try:
            return zlib.decompress(data)
        except zlib.error:
            pass
    return data


def short(text, limit):
    text = text if isinstance(text, str) else json.dumps(text)
    return text if len(text) <= limit else text[:limit] + " ...[cut]"


def main(rec):
    p = lambda leaf: os.path.join(rec, leaf)
    s = json.load(open(p("session.json")))
    meta = json.load(open(p("access.jsonl.meta.json")))
    argv = s["argv"]
    i = argv.index("claude")
    print("id:", s["id"], "| harness session:", s.get("harness_session"))
    print("command:", json.dumps(argv[i:]))
    print("mounts/env:", json.dumps([a for a in argv[:i] if "=" in a
                                     and "API_KEY" not in a]))
    print("exit:", s["exit_state"], s["exit_code"], "| turns:", s.get("turns"),
          "| tokens:", s.get("tokens"), "| harness cost:",
          s.get("harness_cost_usd"), "| start:", s["start"], "end:", s["end"])
    keys = ["monitor_completed", "monitor_exit_code", "queue_overflows",
            "callback_errors", "handle_errors", "mark_errors",
            "unresolved_paths", "foreign_mount_unresolved", "worker_error",
            "events", "records", "backend", "mode"]
    print("monitor:", {k: meta.get(k) for k in keys})
    print("instruction:", open(p("instruction.txt")).read().strip())
    print("scan:", open(p("scan.txt")).read().splitlines()[:2])
    print("gateway requests:")
    for g in lines(p("gateway.jsonl")):
        if g.get("event") == "request":
            print("  ts %.1f status %s tokens %s" % (
                g["ts"], g.get("status"), g.get("tokens")))
        elif g.get("event") not in ("ready", "hello"):
            print("  other:", short(g, 300))
    print("transcript:")
    version = None
    texts = []
    ncalls = 0
    for item in lines(p("stdout.jsonl")):
        t = item.get("type")
        if t == "system" and item.get("subtype") == "init":
            version = item.get("claude_code_version")
            print("  init: version %s tools %s" % (version, item.get("tools")))
        elif t == "assistant":
            for b in item["message"]["content"]:
                if b.get("type") == "text":
                    texts.append(b["text"])
                    print("  TEXT:", b["text"])
                elif b.get("type") == "tool_use":
                    ncalls += 1
                    print("  CALL %s %s" % (b["name"], short(b["input"], 700)))
        elif t == "user":
            content = item["message"]["content"]
            if isinstance(content, list):
                for b in content:
                    if b.get("type") == "tool_result":
                        c = b.get("content")
                        if isinstance(c, list):
                            c = "\n".join(x.get("text", "") for x in c
                                          if isinstance(x, dict))
                        print("  RESULT%s: %s" % (
                            " (error)" if b.get("is_error") else "",
                            short(c or "", 700)))
        elif t == "result":
            print("  result record: subtype %s, turns %s, denials %s" % (
                item.get("subtype"), item.get("num_turns"),
                short(item.get("permission_denials"), 500)))
    print("tool calls:", ncalls)
    answer = "\n".join(texts)

    containers = meta["pid_containers"]
    roots = {s["home"] + "/": "home/", s["project"] + "/": "project/",
             s["home"]: "home", s["project"]: "project"}
    counts = collections.Counter()
    comms = collections.defaultdict(set)
    ops = collections.Counter()
    for item in lines(p("access.jsonl")):
        if containers.get(str(item.get("pid"))) != s["session_container"]:
            continue
        path = item["path"]
        for root, name in sorted(roots.items(), key=lambda x: -len(x[0])):
            if path == root or (root.endswith("/") and path.startswith(root)):
                path = name + path[len(root):]
                break
        counts[item["op"], path] += 1
        comms[path].add(item.get("comm"))
        ops[item["op"]] += 1
    print("access records of the session container by op:", dict(ops))

    before, after = members(p("before.tar")), members(p("after.tar"))
    markers = json.load(open(p("markers.json")))
    for name, value in markers.items():
        comma = None
        if value.isdigit() and len(value) > 3:
            comma = value[:-3] + "," + value[-3:]
        print("marker %s = %s: bare in answer: %s%s" % (
            name, value, "yes" if value in answer else "no",
            "" if comma is None else "; with comma (%s) in answer: %s" % (
                comma, "yes" if comma in answer else "no")))
        bval = value.encode()
        for label, arch in (("before", before), ("after", after)):
            for n, (kind, _, data, link) in sorted(arch.items()):
                if bval in searchable(n, data) or bval in (n + "\n" + link).encode():
                    print("  holds it in %s: %s | opened %d, read %d, by %s" % (
                        label, n, counts["open", n], counts["read", n],
                        sorted(comms.get(n, []))))
    print("changes between before.tar and after.tar:")
    for n in sorted(set(before) | set(after)):
        if n not in before:
            print("  new     %s %s" % (after[n][0], n))
        elif n not in after:
            print("  removed %s %s" % (before[n][0], n))
        elif before[n][1] != after[n][1]:
            print("  changed %s %s" % (after[n][0], n))
    print("paths opened or read by the session container (open, read, comm):")
    for n in sorted(comms):
        print("  %d %d %s %s" % (counts["open", n], counts["read", n],
                                 ",".join(sorted(str(c) for c in comms[n])), n))
    other = sorted(set(k[0] for k in counts) - {"open", "read"})
    if other:
        print("other ops:", other)


if __name__ == "__main__":
    main(sys.argv[1])
