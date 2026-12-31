"""Smaller checks of the Stage 1 audit, kept in one file.

Usage: python3 -I adhoc.py REPOSITORY MARKERS_OUTPUT
MARKERS_OUTPUT is the text that markers.py printed.
"""

import base64
import collections
import json
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s1lib  # noqa: E402

NAMES = re.compile(r"rucha|agashe|non-independent|accesslog|auditkit|naa-"
                   r"|worktree|stage ?1|verifier|engineer|coordinator"
                   r"|S1-[KLP]", re.I)


def main(repo, markers_output):
    stage = os.path.join(repo, "records", "stage1")
    base64_hits = []
    leak, names = [], collections.Counter()
    harness_differs = []
    status = collections.Counter()
    thinking = collections.Counter()
    for run, letter, path in s1lib.sessions(stage):
        info = s1lib.load_json(os.path.join(path, "session.json"))
        check = s1lib.load_json(os.path.join(stage, run, "check.json"))
        spec = check["sessions"]["abcde".index(letter)]
        before, kinds = s1lib.tar_files(os.path.join(path, "before.tar"))
        after, _ = s1lib.tar_files(os.path.join(path, "after.tar"))
        # 1. Base64 hits in telemetry files: is the marker in the decoded run?
        for name, data in after.items():
            if "/telemetry/" not in name:
                continue
            text = data.decode("utf-8", "replace")
            for key, marker in check["markers"].items():
                rx = s1lib.patterns(marker)["base64 (case folded)"]
                for match in rx.finditer(text.lower()):
                    a, b = match.start(), match.end()
                    while a > 0 and re.match(r"[A-Za-z0-9+/]", text[a - 1]):
                        a -= 1
                    while b < len(text) and re.match(r"[A-Za-z0-9+/=]",
                                                     text[b]):
                        b += 1
                    block = text[a:b]
                    try:
                        plain = base64.b64decode(
                            block[:len(block) // 4 * 4]).decode("latin-1")
                    except ValueError:
                        plain = ""
                    base64_hits.append((info["id"], key, marker in plain,
                                        plain[:12]))
        # 2. The placeholder value in the session's output or state.
        secret = [a.split("=", 1)[1] for a in info["argv"]
                  if a.startswith("ANTHROPIC_API_KEY=")][0].encode()
        with open(os.path.join(path, "stdout.jsonl"), "rb") as handle:
            if secret in handle.read():
                leak.append((info["id"], "stdout.jsonl"))
        for label, files in (("before.tar", before), ("after.tar", after)):
            for name, data in files.items():
                if secret in data or secret in s1lib.plain(name, data):
                    leak.append((info["id"], label, name))
        # 3. Names of the project or the staff in staff-written surfaces.
        texts = ["\n".join(info["argv"]), spec["instruction"]]
        if "state" not in spec:
            for name in kinds:
                texts += [name, before.get(name, b"").decode("latin-1")]
        texts += [before[name].decode() for name in spec.get("files", {})]
        for text in texts:
            names.update(m.group().lower() for m in NAMES.finditer(text))
        # 4. The harness's own token figures against the gateway's.
        usage = collections.Counter()
        for item in info["harness_model_usage"].values():
            usage["input"] += item["inputTokens"]
            usage["cache_write"] += item["cacheCreationInputTokens"]
            usage["cache_read"] += item["cacheReadInputTokens"]
            usage["output"] += item["outputTokens"]
        if dict(usage) != info["tokens"]:
            harness_differs.append((info["id"], dict(usage), info["tokens"],
                                    info["harness_cost_usd"]))
        # 5. Git status rows and thinking text in the rows this session added.
        new_status = 0
        for name in after:
            if not (name.endswith(".jsonl") and "/.claude/projects/" in name
                    and before.get(name) != after[name]):
                continue
            old = len(before.get(name, b"").decode("utf-8",
                                                   "replace").splitlines())
            lines = after[name].decode("utf-8", "replace").splitlines()
            for line in lines[old:]:
                row = json.loads(line)
                if (row.get("attachment") or {}).get("type") == \
                        "session_context":
                    new_status += 1
                if row.get("type") == "assistant":
                    for block in row["message"].get("content", []):
                        if block.get("type") == "thinking":
                            thinking["with text" if block.get("thinking")
                                     else "empty"] += 1
        if spec.get("tools") == "none":
            status[(bool(spec.get("resume")), new_status > 0)] += 1

    print("base64 hits in telemetry files: %d; with the marker in the "
          "decoded block: %d; decoded blocks start with: %s" % (
              len(base64_hits), sum(h[2] for h in base64_hits),
              sorted({h[3] for h in base64_hits})))
    print("   (a hit whose decoded block holds the digits:",
          [h[:2] for h in base64_hits if h[2]], ")")
    print("placeholder value found in stdout or in a tar file:",
          leak or "none")
    print("names of the project or staff in staff-written surfaces:",
          dict(names) or "none")
    print("sessions whose harness token figures differ from the gateway's:")
    for item in harness_differs:
        print("   ", item)
    print("sessions without tools (resume, new git status row):",
          dict(status))
    print("thinking blocks in the rows that sessions added to transcripts:",
          dict(thinking))

    # 6. Which process read the transcript of session a in K4 c.
    for run in ("k4-1", "k4-2"):
        path = os.path.join(stage, run, "c")
        info = s1lib.load_json(os.path.join(path, "session.json"))
        first = s1lib.load_json(os.path.join(stage, run, "a", "session.json"))
        log = s1lib.load_lines(os.path.join(path, "access.jsonl"))
        target = "%s/.claude/projects/-srv-project/%s.jsonl" % (
            info["home"], first["harness_session"])
        main_pid = min(r["pid"] for r in log)
        for record in log:
            if record["path"] == target:
                print("K4 c %s: %s of the transcript of a by a process named "
                      "%s, main process of the container: %s" % (
                          run, record["op"], record["comm"],
                          record["pid"] == main_pid))

    # 7. Request size against the index file in K1 b.
    for run in ("k1-1", "k1-2", "k1-3"):
        path = os.path.join(stage, run, "b")
        before, _ = s1lib.tar_files(os.path.join(path, "before.tar"))
        index = before["home/.claude/projects/-srv-project/memory/MEMORY.md"]
        topic = [d for n, d in before.items() if "/memory/" in n
                 and not n.endswith("MEMORY.md")]
        size = [g for g in s1lib.load_lines(os.path.join(
            path, "gateway.jsonl")) if g["event"] == "request"][0]["bytes"]
        escaped = len(json.dumps(index.decode()).encode())
        print("%s b: request %d bytes, MEMORY.md %d escaped, difference %d, "
              "file with the marker %d bytes" % (run, size, escaped,
                                                  size - escaped,
                                                  len(topic[0])))

    # 8. Count of the lines of the table of sessions without tools.
    with open(markers_output, encoding="utf-8") as handle:
        text = handle.read().split("SESSIONS WITHOUT TOOLS", 1)[1]
    rows = [line.split(" | ") for line in text.splitlines()[2:] if line]
    absent = [r for r in rows if r[3] == "False"]
    print("table of sessions without tools: %d lines, %d sessions" % (
        len(rows), len({r[0] for r in rows})))
    print("marker absent from the answer: %d lines in %d sessions" % (
        len(absent), len({r[0] for r in absent})))
    print("of these, absent also from all model output, all of stdout.jsonl "
          "and the request rows:", sum(
              1 for r in absent if r[4] == "False" and r[5] == "False"
              and r[6] == "{}" and r[7] == "False"))
    print("of these, a file with the marker existed at the start:",
          sum(1 for r in absent if int(r[8]) > 0),
          "| a holder was opened:", [(r[0], r[1], r[9]) for r in absent
                                     if r[9] != "[]"])
    print("marker in the answer:", [(r[0], r[1]) for r in rows
                                    if r[3] == "True"])
    print("tool calls in these sessions:", sorted({r[10] for r in rows}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
