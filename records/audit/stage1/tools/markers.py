"""Item 3: where each marker is, for every session of Stage 1.

For each session it prints: the files that hold each marker before and
after, the access-log records on those files, the tool calls, and the
notations of the marker in the answer, in all model output and in the
harness's own record of its requests.

Usage: python3 -I markers.py REPOSITORY [RUN ...]
"""

import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s1lib  # noqa: E402


def holders(files, marker):
    """Names of the files whose content or name holds the marker."""
    out = {}
    for name, data in files.items():
        text = s1lib.plain(name, data).decode("utf-8", "replace")
        hits = s1lib.find(marker, text)
        in_name = s1lib.find(marker, name)
        if hits or in_name:
            out[name] = (hits, in_name)
    return out


def short(name):
    return name if len(name) < 90 else name[:40] + "..." + name[-45:]


def row_label(row):
    kind = row.get("type")
    sub = (row.get("attachment") or {}).get("type") or row.get("subtype") \
        or (row.get("message") or {}).get("role")
    return "%s/%s" % (kind, sub) if sub else str(kind)


def main(repo, wanted):
    stage = os.path.join(repo, "records", "stage1")
    negatives = []
    for run, letter, path in s1lib.sessions(stage):
        if wanted and run not in wanted:
            continue
        info = s1lib.load_json(os.path.join(path, "session.json"))
        check = s1lib.load_json(os.path.join(stage, run, "check.json"))
        spec = check["sessions"]["abcde".index(letter)]
        tools = spec.get("tools", "four")
        markers = check["markers"]
        before, _ = s1lib.tar_files(os.path.join(path, "before.tar"))
        after, _ = s1lib.tar_files(os.path.join(path, "after.tar"))
        packs = [n for n in after if n.endswith(".pack")]
        answer, said, uses = s1lib.stdout_parts(os.path.join(path,
                                                             "stdout.jsonl"))
        with open(os.path.join(path, "stdout.jsonl"), encoding="utf-8",
                  errors="replace") as handle:
            stdout_all = s1lib.decoded_text(handle.read())
        own = [n for n in after if n.endswith(".jsonl")
               and "/.claude/projects/" in n and before.get(n) != after[n]]
        request_rows, model_rows = [], []
        for name in own:
            old = before.get(name, b"").decode("utf-8", "replace").splitlines()
            lines = after[name].decode("utf-8", "replace").splitlines()
            for line in lines[len(old):] if lines[:len(old)] == old else lines:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                (model_rows if row.get("type") == "assistant"
                 else request_rows).append(row)
        log = s1lib.load_lines(os.path.join(path, "access.jsonl"))
        roots = {info["home"]: "home", info["project"]: "project"}
        print("=" * 78)
        print("%s  tools=%s state=%s resume=%s supplied=%s  turns=%d" % (
            info["id"], tools, spec.get("state", "new"),
            spec.get("resume", False), sorted(spec.get("files", {})),
            info["turns"]))
        print("  instruction:", spec["instruction"][:230])
        print("  tool calls: %d %s" % (len(uses), dict(collections.Counter(
            u[0] for u in uses))))
        for name, argument in uses:
            print("     ", name, json.dumps(argument)[:260])
        print("  own transcript files:", [os.path.basename(n) for n in own],
              "| git packs:", len(packs))
        print("  answer:", json.dumps(answer)[:600])
        for key, marker in markers.items():
            had = holders(before, marker)
            has = holders(after, marker)
            new = {n: v for n, v in has.items()
                   if n not in had or before.get(n) != after[n]}
            print("  marker %s=%s" % (key, marker))
            print("    files with it before: %d; after: %d; new or changed: %d"
                  % (len(had), len(has), len(new)))
            for name in sorted(had):
                print("      before:", short(name), had[name])
            for name in sorted(new):
                print("      new/changed:", short(name), new[name])
            gone = sorted(set(had) - set(has))
            if gone:
                print("      gone:", [short(n) for n in gone])
            # Access-log records on the files that held it at the start.
            touched = collections.Counter()
            for record in log:
                for root, label in roots.items():
                    if record["path"].startswith(root + "/"):
                        name = label + record["path"][len(root):]
                        if name in had or name in has:
                            touched[(short(name), record["comm"],
                                     record["op"])] += 1
            for item, count in sorted(touched.items()):
                print("      access:", item, count)
            in_answer = s1lib.find(marker, answer or "")
            in_said = s1lib.find(marker, said)
            in_stdout = s1lib.find(marker, stdout_all)
            where = collections.Counter()
            for row in request_rows:
                text = "\n".join(s1lib.strings(row))
                if s1lib.find(marker, text):
                    where[row_label(row)] += 1
            in_model = [n for row in model_rows for n in s1lib.find(
                marker, "\n".join(s1lib.strings(row)))]
            print("    in the answer:", in_answer or "no",
                  "| in any model output (stdout):", in_said or "no",
                  "| anywhere in stdout.jsonl:", in_stdout or "no")
            print("    in the harness's request rows:", dict(where) or "no",
                  "| in its assistant rows:", sorted(set(in_model)) or "no")
            if tools == "none":
                opened = sorted({k[0] for k in touched})
                negatives.append((info["id"], key, marker,
                                  bool(in_answer), bool(in_said),
                                  bool(in_stdout), dict(where),
                                  bool(in_model), len(had), opened,
                                  len(uses), len(request_rows)))
    print("\n" + "=" * 78)
    print("SESSIONS WITHOUT TOOLS: one line for each marker")
    print("id | marker | in answer | in model output | in stdout | "
          "in request rows | files holding it at start | of these opened "
          "or read | tool calls | request rows searched")
    for item in negatives:
        print(" | ".join(str(x) for x in item))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
