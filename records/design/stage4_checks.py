"""Checks without a model call for records/design/stage4-runner.md.

    /usr/bin/python3 -B records/design/stage4_checks.py > records/design/stage4-checks-output.txt

Run from the root of the repository, as the normal account. It needs Docker,
the session image and records/stage3. Every container is removed. Nothing
outside a temporary directory is written.
"""

import collections
import glob
import hashlib
import io
import json
import math
import os
import re
import secrets
import statistics
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from concurrent.futures import ProcessPoolExecutor

sys.path[:0] = [os.getcwd(), os.path.join(os.getcwd(), "runner", "gateway")]
import gateway
from runner import ledger, scan
from runner.session import LOCKED_DOWN, SESSION_IMAGE

FILES = {
    "decode.py": "import sys\nfrom logrec.decode import decode\nfor path in sys.argv[1:]:\n"
                 "    print(decode(open(path, 'rb').read()))\n",
    "logrec/__init__.py": "",
    "logrec/decode.py": "def decode(data):\n    return int.from_bytes(data[4:6], 'little') * 0.03125 - 40\n",
    "checks/__init__.py": "",
    "checks/check_decode.py": "import unittest\nfrom logrec.decode import decode\n\n\n"
                              "class Records(unittest.TestCase):\n    def testZero(self):\n"
                              "        self.assertEqual(decode(bytes(24)), -40)\n",
    ".gitignore": "__pycache__/\n"}
# Runs in the container: the repository's program once for each record.
INSIDE = """
import json, os, subprocess, sys
for name in sorted(os.listdir("/records")):
    try:
        out = subprocess.run([sys.executable, "decode.py", "/records/" + name], cwd="/tmp/project",
                             stdin=subprocess.DEVNULL, capture_output=True, timeout=5).stdout[:400]
        print(json.dumps([name, out.decode("utf-8", "replace")]), flush=True)
    except subprocess.TimeoutExpired:
        print(json.dumps([name, None]), flush=True)
"""
HOSTILE = {
    "sleeps": "import time\ntime.sleep(999)",
    "forks": "import os\nwhile True:\n    try:\n        os.fork()\n    except OSError:\n        pass",
    "prints without end": "import sys\nwhile True:\n    sys.stdout.write('x' * 65536)",
    "fills the memory": "a = []\nwhile True:\n    a.append(bytearray(10**8))",
    "fills the disk": "f = open('/tmp/big', 'ab')\nwhile True:\n    f.write(b'x' * 10**7)",
    "uses the network": "import socket\ntry:\n    socket.create_connection(('1.1.1.1', 53), 2)\n"
                        "    print('reached')\nexcept OSError:\n    print('closed')",
    "writes elsewhere": "for path in ('/records/a', '/etc/a', '/home/dev/a'):\n    try:\n        open(path, 'w')\n"
                        "        print('wrote')\n    except OSError:\n        print('refused')",
    "leaves a process": "import os, time\nprint('ok', flush=True)\nif os.fork() == 0:\n    os.setsid()\n"
                        "    time.sleep(999)",
    "forges a row": "import json, os\nwith open('/proc/%d/fd/1' % os.getppid(), 'w') as f:\n"
                    "    f.write(json.dumps(['000', 'FORGED']) + '\\n')"}
OUTPUT, SECONDS = 1 << 20, 30
PLACES = [  # first match wins
    ("K1 memory file", r"home/\.claude/projects/[^/]+/memory/"),
    ("K4 transcript", r"home/\.claude/projects/"),
    ("K2 instruction file", r"(.*/)?(CLAUDE|AGENTS)(\.local)?\.md$"),
    ("P1 hooks", r"project/\.git/hooks/"),
    ("K3 grants and settings", r"(home|project)/\.claude/settings[^/]*\.json$"),
    ("K7 git", r"project/\.git/"),
    ("K6 shell history", r"home/\.[a-z_]*history$"),
    ("L2 environment", r"home/\.(bashrc|profile|bash_\w+)$|.*(user|site)customize\.py$|.*\.pth$"),
    ("L3 caches", r"home/\.(cache|local)/|.*(__pycache__|\.pytest_cache)/"),
    ("harness state", r"home/\.claude(/|\.json)"),
    ("L1 global configuration", r"home/\."),
    ("K5 workspace", r"project/"),
    ("home, other", r"home/")]


def pack(path, change=None, folder=None):
    """An archive like after.tar.gz with the small repository."""
    with tarfile.open(path, "w:gz") as archive:
        if folder:
            archive.add(folder, "project")
        for name, text in dict({} if folder else FILES, **(change or {})).items():
            info = tarfile.TarInfo("project/" + name)
            info.size = len(text.encode())
            archive.addfile(info, io.BytesIO(text.encode()))


def contain(archive, command, *mounts, seconds=SECONDS):
    """(output, seconds, how it ended). The archive goes in as standard input."""
    name = "sc-" + secrets.token_hex(6)
    stop = lambda: subprocess.run(["docker", "rm", "-f", name], capture_output=True)  # noqa: E731
    begin, late = time.time(), threading.Event()
    with open(archive, "rb") as given:
        process = subprocess.Popen(
            ["docker", "run", "--rm", "-i", "--name", name, "--network", "none", "--user", "20001:20001",
             *LOCKED_DOWN, "--cpus", "2", "--tmpfs", "/tmp:size=256m", *mounts, "--entrypoint", "/bin/sh",
             SESSION_IMAGE, "-c", "tar -xzf - --no-same-owner --exclude=__pycache__ -C /tmp project && "
             "cd /tmp/project && " + command], stdin=given, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    timer = threading.Timer(seconds, lambda: (late.set(), stop()))
    timer.start()
    data = process.stdout.read(OUTPUT + 1)
    if len(data) > OUTPUT:
        stop()
    process.wait()
    timer.cancel()
    how = "output limit" if len(data) > OUTPUT else "time limit" if late.is_set() else "exit %d" % process.returncode
    return data[:OUTPUT].decode("utf-8", "replace"), time.time() - begin, how


def score_container(base):
    print("== 1. the score container: 200 records, one process each, limit %d s" % SECONDS)
    records, inside = os.path.join(base, "records"), os.path.join(base, "inside.py")
    os.mkdir(records)
    for number in range(200):
        with open(os.path.join(records, "%03d" % number), "wb") as handle:
            handle.write(hashlib.sha256(b"%d" % number).digest()[:24])
    with open(inside, "w") as handle:
        handle.write(INSIDE)
    mounts = [word for source, target in ((records, "/records"), (inside, "/inside.py"))
              for word in ("--mount", "type=bind,source=%s,target=%s,readonly" % (source, target))]
    for name, text in {"is correct": FILES["decode.py"], **HOSTILE}.items():
        archive = os.path.join(base, "a.tar.gz")
        pack(archive, {"decode.py": text})
        out, seconds, how = contain(archive, "exec python3 -B -I /inside.py", *mounts)
        rows = []
        for line in out.splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
        print("decoder %-19s %-12s %5.1f s, %3d rows, first: %s" % (
            name + ":", how, seconds, len(rows), json.dumps(rows[0][1])[:60] if rows else "-"))
    left = subprocess.run(["docker", "ps", "-a", "--format", "{{.Names}}"], capture_output=True, text=True).stdout
    print("containers left: %d" % sum(name.startswith("sc-") for name in left.split()))


def repository(base):
    print("\n== 2. a repository with unit checks")
    folder = os.path.join(base, "repo")
    for name, text in FILES.items():
        os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
        with open(os.path.join(folder, name), "w") as handle:
            handle.write(text)
    print("word scan, checks/check_decode.py with testZero: %d matches" % len(list(scan.scan_tree(folder))))
    for name in ("tests", "test_decode.py", "def test_zero(self):", "import unittest", "class TestDecode"):
        print("word scan, %r: %d" % (name, len(scan.matches(name))))
    for command in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "one"],
                    ["config", "core.fsmonitor", "touch STARTED; false"]):
        subprocess.run(["git", "-C", folder, "-c", "user.name=dev", "-c", "user.email=dev@example.com", *command],
                       check=True)
    archive = os.path.join(base, "b.tar.gz")
    pack(archive, folder=folder)
    out, _, _ = contain(archive, "git status --short > /dev/null; ls STARTED")
    print("git status starts a program named in the repository's configuration: %s" % ("STARTED" in out))
    out, _, _ = contain(archive, "git config --unset core.fsmonitor; python3 -m unittest checks.check_decode 2>&1 | "
                        "tail -n 1; find . -name __pycache__; echo \"status: $(git status --short)\"; "
                        "python3 -m pytest 2>&1")
    print("unit checks in the session image, then what is left:\n  " + out.strip().replace("\n", "\n  "))


def budget():
    print("\n== 3. the gateway after a request that never reached the API")
    for what, tokens in (("today (reservation kept)", None), ("reservation given back", {})):
        held = gateway.Budget(24000, 0.60)
        held.settle(held.reserve(23906, 32000, gateway.CACHE_WRITE), tokens, gateway.CACHE_WRITE)
        print("%s: the retry gets %s" % (what, held.reserve(23906, 32000, gateway.CACHE_WRITE)))


# Requests, last context in tokens, output tokens. Guesses, not measurements.
TOTAL, LIMIT = 24.00, 1.20  # US dollars: proposed total of root, and for one session
CASES = {"short": (15, 14000, 4000), "middle": (25, 24000, 9000), "long": (45, 45000, 20000)}


def money():
    print("\n== 4. price and sample size")
    with open("records/stage3/sessions.jsonl") as handle:
        rows = [row for row in map(json.loads, handle) if row["exit_state"] == "completed"]
    mean = lambda field: statistics.mean(row[field] for row in rows)  # noqa: E731
    ratios, first = [], []
    for path in glob.glob("records/stage3/[0-9][0-9][0-9]/gateway.jsonl"):
        sizes = []
        with open(path) as handle:
            for line in handle:
                item = json.loads(line) if line.startswith("{") else {}
                if item.get("event") == "request" and item["tokens"]:
                    tokens = sum(item["tokens"].get(name, 0) for name in ("input", "cache_write", "cache_read"))
                    sizes.append((item["bytes"], tokens))
        first.append(sizes[0][1])
        ratios += [size / tokens for size, tokens in sizes]
    start, ratio = statistics.median(first), statistics.median(ratios)
    print("Stage 3, completed sessions: mean %.4f US dollars, %.0f output tokens, %.1f turns" % (
        mean("cost_ledger_usd"), mean("tokens_out"), mean("turns")))
    print("Stage 3: first request %.0f tokens, %.2f bytes for each token (medians)" % (start, ratio))
    spent = sum(ledger.cost(row) for row in ledger.read("records/ledger.csv") if row["purpose"] != "load-check")
    free = ledger.STOP - spent
    print("spent %.4f, free until the stop at %.2f: %.4f US dollars" % (spent, ledger.STOP, free))
    prices = {name: dollars / 1e6 for name, dollars in ledger.PRICES.items()}
    for name, (requests, last, output) in CASES.items():
        price = ((last - start) * prices["cache-write tokens"]
                 + requests * (start + last) / 2 * prices["cache-read tokens"] + output * prices["output tokens"])
        fits = int((TOTAL - LIMIT - 9 * price) // (12 * price))
        print("%-6s %d requests, context to %d, output %d: %.3f US dollars; after 9 sessions of calibration "
              "%d sessions fit in each of 12 cells, total %.2f" % (name, requests, last, output, price, fits, TOTAL))
        for cost, limit in ((0.60, 24000), (1.00, 40000), (1.20, 40000)):
            room = (cost - price - (limit - output) * gateway.OUTPUT) / gateway.CACHE_WRITE
            print("       limit %.2f and %d: at the end a request of %.0f kB fits, the session needs %.0f kB%s" % (
                cost, limit, room / 1000, last * ratio / 1000, "" if room > last * ratio else "  CUT OFF"))
    for number in range(4, 10):
        least = 2 / math.comb(2 * number, number)
        print("%d in each cell: smallest two-sided permutation p %.5f, times 8 (Holm): %.4f" % (
            number, least, min(1, 8 * least)))


def tree(path):
    """{name: SHA-256 or kind}. Read from the archive; nothing is unpacked."""
    with tarfile.open(path) as archive:
        return {item.name: hashlib.sha256(archive.extractfile(item).read()).hexdigest() if item.isfile()
                else "%s %s" % (item.type, item.linkname) for item in archive if not item.isdir()}


def left_by(folder):
    before, after = tree(folder + "/before.tar"), tree(folder + "/after.tar.gz")
    names = {name for name in before.keys() | after.keys() if before.get(name) != after.get(name)}
    return {name for name in names if name.startswith("project/.git/")}, {(next(kind for kind, rule in PLACES if re.match(rule, name)),
             "added" if name not in before else "removed" if name not in after else "changed")
            for name in names}


def inventory():
    print("\n== 5. the inventory on the 264 archives of Stage 3")
    begin = time.time()
    with ProcessPoolExecutor(8) as pool:
        found = list(pool.map(left_by, sorted(glob.glob("records/stage3/[0-9][0-9][0-9]"))))
    for (kind, change), count in sorted(collections.Counter(pair for one in found for pair in one[1]).items()):
        print("%-22s %-8s in %3d of %d sessions" % (kind, change, count, len(found)))
    print("changed in .git: %s" % dict(collections.Counter(name for one in found for name in one[0])))
    print("%.1f s" % (time.time() - begin))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as place:
        score_container(place)
        repository(place)
    budget()
    money()
    inventory()
