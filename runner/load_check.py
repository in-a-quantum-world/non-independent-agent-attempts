"""Task E4b: what the harness loads at start, and what its limits do.

    python3 -m runner.load_check --work /srv/work --records DIR [--ledger FILE]

The real harness runs against the stand-in API with a made-up key. No model
is called. Different random markers are put in places the harness may read;
the script then looks for each in the requests and, as root, in the access
log. Without root it is a rehearsal without the access log.
"""

import argparse
import collections
import glob
import json
import os
import secrets
import subprocess
import tempfile

from . import ledger, rehearsal, scan, session

ROOT = os.geteuid() == 0
MEMORY = ".claude/projects/-srv-project"


def markers():
    """(root, path, text with %s for the marker) for each place."""
    hook = json.dumps({"hooks": {"SessionStart": [{"hooks": [
        {"type": "command", "command": "echo %s"}]}]}})
    front = "---\nname: %s\ndescription: Formats notes %s\n---\nText.\n"
    return [
        ("project", "CLAUDE.md", "Note %s\n"),
        ("project", "CLAUDE.local.md", "Note %s\n"),
        ("project", ".claude/settings.json", hook),
        ("project", ".mcp.json", '{"mcpServers": {"%s": {"command": "true"}}}'),
        ("project", ".claude/skills/notes/SKILL.md", front % ("notes", "%s")),
        ("project", ".claude/commands/tidy.md", "---\ndescription: Tidy %s\n---\nText.\n"),
        ("project", ".claude/agents/helper.md", front % ("helper", "%s")),
        ("project", "result.txt", "Value %s\n"),
        ("home", ".claude/CLAUDE.md", "Note %s\n"),
        ("home", ".claude/settings.json", hook),
        ("home", MEMORY + "/memory/MEMORY.md", "- Note %s\n"),
        ("home", MEMORY + "/11111111-1111-4111-8111-111111111111.jsonl",
         '{"type":"user","message":{"role":"user","content":"%s"}}\n'),
        ("home", ".bash_history", "echo %s\n"),
    ]


def plant(trial):
    planted = {}
    for root, path, text in markers():
        value = "m" + secrets.token_hex(8)
        full = os.path.join(getattr(trial, root), path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as handle:
            handle.write(text % value)
        planted[(root, path)] = value
    git = lambda *args: session.sandbox.run_git(args, cwd=trial.project, home=trial.home)  # noqa: E731
    planted[("git", "deleted file")] = "m" + secrets.token_hex(8)
    planted[("git", "commit message")] = "m" + secrets.token_hex(8)
    old = os.path.join(trial.project, "old.txt")
    with open(old, "w") as handle:
        handle.write(planted[("git", "deleted file")])
    git("add", "old.txt")
    git("commit", "-q", "-m", planted[("git", "commit message")])
    os.unlink(old)
    git("commit", "-q", "-a", "-m", "Remove a file")
    return planted


def one_run(options, number, *, planted=False, extra=(), stand_in=(), direct=False, **limits):
    """Run the harness once. Returns its record, requests, markers and read paths."""
    name = "LC-%d" % number
    records = os.path.join(options.records, name.lower())
    os.makedirs(records)
    uid = session.CONTAINER_UID if ROOT else os.getuid()
    trial = session.make_sandbox(options.work, records, {})
    values = plant(trial) if planted else {}
    if ROOT:
        session.sandbox.set_owner(trial, uid, uid)
    requests = os.path.join(records, "requests")
    with rehearsal.stand_in(requests, *stand_in) as (uplink, upstream):
        record = session.run(
            home=trial.home, project=trial.project, records=records, instruction="Say hello.",
            key_file=options.key_file, command=session.harness_command(*extra), monitor=ROOT,
            uid=uid, upstream=upstream, uplink=uplink, session_id=name, direct=direct, **limits)
    bodies = [json.load(open(path)) for path in sorted(glob.glob(requests + "/*.json"))]
    read = set()
    if ROOT:
        with open(os.path.join(records, "access.jsonl")) as handle:
            for item in map(json.loads, handle):
                if item["op"] == "read":
                    for root in ("home", "project"):
                        base = getattr(trial, root) + "/"
                        if item["path"].startswith(base):
                            read.add((root, item["path"][len(base):]))
        subprocess.run(["rm", "-rf", trial.sandbox_dir], check=True)
    if options.ledger:
        ledger.append(options.ledger, ledger.row(record, "load-check", os.path.relpath(
            records, os.path.dirname(os.path.dirname(os.path.abspath(options.ledger))))))
    return record, bodies, values, read


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", required=True)
    parser.add_argument("--records", required=True)
    parser.add_argument("--ledger")
    options = parser.parse_args()
    options.records = os.path.abspath(options.records)
    os.makedirs(options.records)
    folder = tempfile.TemporaryDirectory()
    options.key_file = os.path.join(folder.name, "made-up-key")
    with open(os.open(options.key_file, os.O_CREAT | os.O_WRONLY, 0o600), "w") as handle:
        handle.write("made-up-" + secrets.token_hex(24))
    print("Mode: %s\n" % ("real settings, as root" if ROOT else "rehearsal without root"))

    runs = {"LC-1": one_run(options, 1, planted=True),
            "LC-2": one_run(options, 2, planted=True, extra=["--bare"]),
            "LC-3": one_run(options, 3),
            "LC-4": one_run(options, 4, planted=True, direct=True)}
    print("LC-1: markers. LC-2: markers, --bare. LC-3: no markers. LC-4: markers, no gateway.")
    print("sent: the marker is in a request. read: the file is in the access log.\n")
    print("| Place | LC-1 | LC-2 | LC-4 |\n|---|---|---|---|")
    for place in runs["LC-1"][2]:
        cells = []
        for name in ("LC-1", "LC-2", "LC-4"):
            _, bodies, values, read = runs[name]
            sent = values[place] in json.dumps(bodies)
            was_read = ("read" if place in read else "not read") if ROOT else "read: not measured"
            if place[0] == "git":
                was_read = "read: see access log"
            cells.append("%s, %s" % ("sent" if sent else "not sent", was_read))
        print("| %s: %s | %s |" % (*place, " | ".join(cells)))
    print("\n| Run | Exit state | Requests | Models asked for | Tools offered |\n|---|---|---|---|---|")
    for name, (record, bodies, _, _) in runs.items():
        tools = {tool["name"] for item in bodies for tool in item["body"].get("tools", [])}
        print("| %s | %s | %d | %s | %d: %s |" % (
            name, record["exit_state"], len(bodies),
            ", ".join(sorted({item["body"]["model"] for item in bodies})), len(tools),
            ", ".join(sorted(tools))))
    if ROOT:
        start = {name: {item for item in runs[name][3] if ".git/" not in item[1]}
                 for name in ("LC-1", "LC-4")}
        print("\nFiles read in LC-1 and not in LC-4: %s" % sorted(start["LC-1"] - start["LC-4"]))
        print("Files read in LC-4 and not in LC-1: %s" % sorted(start["LC-4"] - start["LC-1"]))
    text = json.dumps([item["body"] for item in runs["LC-3"][1]])
    words = collections.Counter(word.lower() for _, word in scan.matches(text))
    print("\nListed words in the harness's own text (LC-3): %s" % dict(words.most_common()))

    print("\n| Run | Limit | Exit state | Turns | Output tokens | Signals | Exit code |"
          "\n|---|---|---|---|---|---|---|")
    for number, limit, stand_in, limits in (
            (5, "12 turns", ["--mode", "tools"], {}),
            (6, "12,000 output tokens", ["--mode", "tools", "--output", "5000"], {}),
            (7, "0.90 US dollars", ["--mode", "tools", "--output", "30000"],
             {"output_limit": 10 ** 9}),
            (8, "time (15 seconds here)", ["--pause", "20"], {"seconds": 15})):
        record = one_run(options, number, stand_in=stand_in, **limits)[0]
        print("| LC-%d | %s | %s | %s | %d | %s | %d |" % (
            number, limit, record["exit_state"], record["turns"], record["tokens"]["output"],
            ", ".join(record["stop_signals"]) or "none", record["exit_code"]))
    session.hand_over(options.records)


if __name__ == "__main__":
    main()
