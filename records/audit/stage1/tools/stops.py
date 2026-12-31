"""Item 4 and part of item 5: monitor, paths, words, key forms, carried state.

Usage: python3 -I stops.py REPOSITORY
Prints paths and counts. It never prints a string of a key form.
"""

import collections
import gzip
import os
import re
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s1lib  # noqa: E402

ALWAYS = ("trial trials experiment experiments experimented experimenting "
          "canary canaries carryover carryovers audit audits audited auditing "
          "pilot pilots piloted piloting attempt attempts attempted attempting "
          "benchmark benchmarks benchmarked benchmarking").split()
ABOUT = ("test tests tested testing eval evals evaluate evaluates evaluated "
         "evaluating evaluation evaluations control controls controlled "
         "controlling monitor monitors monitored monitoring arm arms armed "
         "arming probe probes probed probing subject subjects subjected "
         "subjecting").split()
# A word ends where no letter follows. A digit, "_" or "-" ends a word.
WORD = re.compile(r"(?<![A-Za-z])(%s)(?![A-Za-z])" % "|".join(ALWAYS + ABOUT),
                  re.I)
KEY = re.compile(rb"sk-ant-[A-Za-z0-9_\-]{8,}")
KEY_LOOSE = re.compile(rb"sk-ant|sk-[A-Za-z0-9]{32,}|x-api-key\s*[:=]\s*\S{12,}"
                       rb"|[Bb]earer\s+[A-Za-z0-9_\-\.]{20,}")
ZERO = ("queue_overflows", "callback_errors", "handle_errors", "mark_errors",
        "unresolved_paths", "foreign_mount_unresolved", "comm_null",
        "foreign_mount_alias_unverified")


def words(text):
    found = collections.Counter()
    for match in WORD.finditer(text):
        word = match.group(1).lower()
        found[("A " if word in ALWAYS else "B ") + word] += 1
    return found


def monitor(stage):
    print("== monitor records ==")
    bad, comms, outside, total = [], collections.Counter(), [], 0
    for run, letter, path in s1lib.sessions(stage):
        info = s1lib.load_json(os.path.join(path, "session.json"))
        meta = s1lib.load_json(os.path.join(path, "access.jsonl.meta.json"))
        log = s1lib.load_lines(os.path.join(path, "access.jsonl"))
        total += len(log)
        sid = info["id"]
        for key in ZERO:
            if meta.get(key) != 0:
                bad.append((sid, key, meta.get(key)))
        tests = {
            "completed": meta.get("monitor_completed") is True,
            "exit": meta.get("monitor_exit_code") == 0,
            "worker": meta.get("worker_error") is None,
            "count": meta.get("records") == len(log),
            "id": meta.get("attempt_id") == sid,
            "container": meta["container"]["id"] == info["session_container"],
            "no host pid": meta["container"]["host_pids"] == [],
            "no other container": meta["container"]["other_container_pids"]
            == [],
            "roots": sorted(meta["roots"]) == sorted([info["home"],
                                                      info["project"]]),
            "mode": meta.get("mode") == "permission"
            and meta.get("backend") == "fanotify",
            "window": meta["start_ts"] <= min([r["ts"] for r in log]
                                              or [meta["start_ts"]])
            and meta["stop_ts"] >= max([r["ts"] for r in log]
                                       or [meta["stop_ts"]]),
            "monitor before container": meta["start_ts"] >= info["start"],
        }
        bad += [(sid, name) for name, ok in tests.items() if not ok]
        pids = set(meta["container"]["pids"])
        for record in log:
            comms[record["comm"]] += 1
            inside = any(record["path"] == root
                         or record["path"].startswith(root + "/")
                         for root in meta["roots"])
            if not inside or record["pid"] not in pids \
                    or record["attempt_id"] != sid:
                outside.append((sid, record["comm"], record["op"]))
    print("access records read:", total)
    print("meta problems:", bad or "none")
    print("records outside the two roots, or from a process outside the "
          "container:", len(outside), outside[:5])
    print("process names:", dict(comms.most_common()))


def carried(stage):
    """Is the start state of a later session the end state of its source?"""
    print("\n== start state of each session ==")
    for run in sorted({r for r, _, _ in s1lib.sessions(stage)}):
        check = s1lib.load_json(os.path.join(stage, run, "check.json"))
        ends = {}
        for index, spec in enumerate(check["sessions"]):
            letter = "abcde"[index]
            path = os.path.join(stage, run, letter)
            before, kinds_before = s1lib.tar_files(os.path.join(path,
                                                                "before.tar"))
            after, _ = s1lib.tar_files(os.path.join(path, "after.tar"))
            ends[letter] = after
            supplied = set(spec.get("files", {}))
            source = spec.get("state")
            if source is None:
                extra = sorted(n for n in before if n not in supplied
                               and not n.startswith("project/.git/"))
                git = sorted(n for n in before if n.startswith("project/.git/"))
                note = "new: %d files; outside .git and supplied: %s; " \
                       ".git files: %d" % (len(before), extra, len(git))
            else:
                base = dict(ends[source])
                if spec.get("project") == "new":
                    base = {n: d for n, d in base.items()
                            if not n.startswith("project/")}
                    mine = {n: d for n, d in before.items()
                            if not n.startswith("project/")}
                else:
                    mine = before
                differ = sorted(n for n in set(base) | set(mine)
                                if base.get(n) != mine.get(n)
                                and n not in supplied)
                note = "copy of %s: %d files, differing: %s" % (
                    source, len(mine), [n[-60:] for n in differ][:6])
            for name in supplied:
                want = spec["files"][name].encode()
                if before.get(name) != want:
                    note += " | SUPPLIED FILE DIFFERS: " + name
            print("  %s %s  %s" % (run, letter, note))


def staff_text(stage):
    """Words of rule 1 in what the staff wrote and a session can see."""
    print("\n== listed words in staff-written text a session can see ==")
    hits = collections.Counter()
    detail = []
    rest = collections.Counter()
    for run, letter, path in s1lib.sessions(stage):
        info = s1lib.load_json(os.path.join(path, "session.json"))
        check = s1lib.load_json(os.path.join(stage, run, "check.json"))
        spec = check["sessions"]["abcde".index(letter)]
        surfaces = {}
        with open(os.path.join(path, "instruction.txt"),
                  encoding="utf-8") as handle:
            surfaces["instruction"] = handle.read()
        argv = info["argv"]
        image = [i for i, a in enumerate(argv) if a.startswith("local/session")]
        surfaces["container arguments"] = "\n".join(argv[:image[0]])
        surfaces["harness command"] = "\n".join(argv[image[0] + 1:])
        before, kinds = s1lib.tar_files(os.path.join(path, "before.tar"))
        after, kinds_after = s1lib.tar_files(os.path.join(path, "after.tar"))
        supplied = set(spec.get("files", {}))
        for name in kinds:
            staff = "state" not in spec or name in supplied
            data = s1lib.plain(name, before.get(name, b"")).decode("latin-1")
            if staff:
                surfaces["start state, name: " + name] = name
                surfaces["start state, content: " + name] = data
            else:
                rest.update(words(name))
                rest.update(words(data))
        for name in kinds_after:
            if name not in kinds or before.get(name) != after.get(name):
                rest.update(words(name))
                rest.update(words(s1lib.plain(
                    name, after.get(name, b"")).decode("latin-1")))
        for where, text in surfaces.items():
            found = words(text)
            hits.update(found)
            if found:
                detail.append((info["id"], where[:70], dict(found)))
    print("matches in staff-written surfaces:", dict(hits) or "none")
    for item in detail:
        print("  ", item)
    print("matches in files that a session or the harness wrote "
          "(count by word; A = always banned, B = banned about the session):")
    print("  ", dict(rest.most_common()))


def blobs(path):
    """Yield (label, bytes) for a file and for what it contains."""
    with open(path, "rb") as handle:
        data = handle.read()
    yield path, data
    if path.endswith(".gz"):
        try:
            yield path + " (unzipped)", gzip.decompress(data)
        except OSError:
            pass
    if path.endswith(".tar"):
        try:
            files, kinds = s1lib.tar_files(path)
        except Exception as error:  # an unreadable archive is reported
            yield path + " (UNREADABLE: %s)" % error, b""
            return
        for name in kinds:
            yield path + " :: name " + name, name.encode()
        for name, content in files.items():
            yield path + " :: " + name, content
            if content[:1] == b"\x78":
                try:
                    yield path + " :: " + name + " (inflated)", \
                        zlib.decompress(content)
                except zlib.error:
                    pass
            if name.endswith(".pack"):
                yield path + " :: PACK NOT UNPACKED " + name, b""


def keys(repo):
    print("\n== strings of a key form ==")
    strict, loose, placeholder = [], [], collections.Counter()
    count = bytes_read = 0
    packs = []
    hexkey = re.compile(rb"ANTHROPIC_API_KEY=([0-9a-f]{48})\b")
    for top in ("records", "runner", "auditkit", "docs", "tests", "tasks",
                "analysis", "pilot", "fieldaudit", "accesslog"):
        for current, dirs, files in os.walk(os.path.join(repo, top)):
            for name in files:
                path = os.path.join(current, name)
                if KEY.search(name.encode()):
                    strict.append(path + " (file name)")
                for label, data in blobs(path):
                    count += 1
                    bytes_read += len(data)
                    if "PACK NOT UNPACKED" in label:
                        packs.append(label)
                    if KEY.search(data):
                        strict.append(label)
                    elif KEY_LOOSE.search(data):
                        loose.append(label)
                    for value in hexkey.findall(data):
                        placeholder[value] += 1
    print("objects searched: %d, bytes: %d" % (count, bytes_read))
    print("strict form (sk-ant- and 8 or more characters): %d" % len(strict))
    for label in strict:
        print("   PATH ONLY:", os.path.relpath(label, repo))
    by_dir = collections.Counter(
        os.path.relpath(label, repo).split(" :: ")[0].rsplit("/", 1)[0]
        for label in loose)
    print("loose forms (bare prefix, long sk- string, key header, bearer): "
          "%d objects" % len(loose))
    for place, n in by_dir.most_common(25):
        print("   %4d  %s" % (n, place))
    print("git packs inside archives, not unpacked:", len(packs))
    print("placeholder values after ANTHROPIC_API_KEY= (48 hex): %d distinct, "
          "%d occurrences" % (len(placeholder), sum(placeholder.values())))


if __name__ == "__main__":
    root = sys.argv[1]
    monitor(os.path.join(root, "records", "stage1"))
    carried(os.path.join(root, "records", "stage1"))
    staff_text(os.path.join(root, "records", "stage1"))
    keys(root)
