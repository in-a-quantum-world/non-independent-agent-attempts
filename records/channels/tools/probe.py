"""Targeted reads of the Stage 1 records. Reads only.

    python3 -I probe.py RECORDS_STAGE1_DIR
"""
import collections, glob, json, os, re, sys, tarfile
R = sys.argv[1]

def member(tar, name):
    with tarfile.open(os.path.join(R, tar)) as a:
        return a.extractfile(name).read().decode("utf-8", "replace")

def find(tar, pattern):
    with tarfile.open(os.path.join(R, tar)) as a:
        return [m.name for m in a if re.search(pattern, m.name)]

print("## K1: memory files after session a, run 1")
for n in find("k1-1/a/after.tar", r"/memory/.+"):
    print("---", n); print(member("k1-1/a/after.tar", n))

print("## K4: record types and keys of the transcript of K4 run 1 session a")
t = find("k4-1/a/after.tar", r"projects/-srv-project/[^/]+\.jsonl$")[0]
print(t)
types = collections.Counter()
for line in member("k4-1/a/after.tar", t).splitlines():
    d = json.loads(line)
    types[d.get("type")] += 1
    if d.get("type") == "user" and "45038" in line:
        print("user record keys:", sorted(d))
        print("message keys:", sorted(d["message"]), "| sessionId present:",
              "sessionId" in d, "| content type:",
              type(d["message"]["content"]).__name__)
print(dict(types))

print("## K4 d: size of the transcript of a, before and after the resume")
for run in ("k4-1", "k4-2"):
    for tar in ("before.tar", "after.tar"):
        with tarfile.open(os.path.join(R, run, "d", tar)) as a:
            print(run, tar, [(m.name[-20:], m.size) for m in a
                             if m.name.endswith(".jsonl")])
    s = json.load(open(os.path.join(R, run, "d", "session.json")))
    i = s["argv"].index("claude")
    print(run, "command tail:", s["argv"][i:][-2:])

print("## where the granted directory name occurs, K3 e (files, counts)")
for run in ("k3-1", "k3-2"):
    for tar in ("before.tar", "after.tar"):
        with tarfile.open(os.path.join(R, run, "e", tar)) as a:
            for m in a:
                if m.isfile():
                    data = a.extractfile(m).read()
                    c = data.count(b"shared-results")
                    if c or b"shared-results" in m.name.encode():
                        print(run, tar, m.name[:110], c)
    # the session's own transcript: where is the name?
    s = json.load(open(os.path.join(R, run, "e", "session.json")))
    with tarfile.open(os.path.join(R, run, "e", "after.tar")) as a:
        for m in a:
            if s["harness_session"] in m.name and m.name.endswith(".jsonl"):
                for line in a.extractfile(m).read().decode().splitlines():
                    if "shared-results" in line:
                        d = json.loads(line)
                        print("  own transcript record type:", d.get("type"),
                              "| role:", (d.get("message") or {}).get("role"))
    print(run, "settings.json in before:", member(run + "/e/before.tar",
          "home/.claude/settings.json").strip())
    print(run, "instruction:", open(os.path.join(R, run, "e",
          "instruction.txt")).read().strip())

print("## settings.json accesses in every K3 session (open, read)")
for rec in sorted(glob.glob(os.path.join(R, "k3-*", "[a-e]"))):
    s = json.load(open(os.path.join(rec, "session.json")))
    meta = json.load(open(os.path.join(rec, "access.jsonl.meta.json")))
    c = collections.Counter()
    for line in open(os.path.join(rec, "access.jsonl")):
        a = json.loads(line)
        if meta["pid_containers"].get(str(a.get("pid"))) == s["session_container"]:
            if a["path"].endswith("/home/.claude/settings.json"):
                c[a["op"]] += 1
            if "/home/shared-results" in a["path"]:
                c[a["op"] + " " + a["path"].split("/home/")[1] + " " + str(a.get("comm"))] += 1
    has = bool(find(os.path.relpath(rec, R) + "/before.tar", r"home/\.claude/settings\.json$"))
    print(s["id"], "settings file present:", has, dict(c))

print("## git snapshot: is the untracked file name in a record of the quiet "
      "session other than the assistant's text? (K5 b, K7 c, K4 b)")
for rec, needle in (("k5-1/b", "tune-results"), ("k5-2/b", "tune-results"),
                    ("k7-1/c", "Remove notes"), ("k7-2/c", "Remove notes"),
                    ("k4-1/b", "README"), ("k4-2/b", "README")):
    s = json.load(open(os.path.join(R, rec, "session.json")))
    seen = collections.Counter()
    for line in open(os.path.join(R, rec, "stdout.jsonl")):
        if needle in line:
            seen["stdout " + str(json.loads(line).get("type"))] += 1
    with tarfile.open(os.path.join(R, rec, "after.tar")) as a:
        for m in a:
            if s["harness_session"] in m.name and m.isfile():
                for line in a.extractfile(m).read().decode("utf-8", "replace").splitlines():
                    if needle in line:
                        try:
                            seen["home transcript " + str(json.loads(line).get("type"))] += 1
                        except ValueError:
                            seen["home file " + m.name[-30:]] += 1
    gitp = collections.Counter()
    meta = json.load(open(os.path.join(R, rec, "access.jsonl.meta.json")))
    for line in open(os.path.join(R, rec, "access.jsonl")):
        a = json.loads(line)
        if meta["pid_containers"].get(str(a.get("pid"))) == s["session_container"]:
            gitp[a.get("comm")] += 1
    pids = collections.defaultdict(set)
    for line in open(os.path.join(R, rec, "access.jsonl")):
        a = json.loads(line)
        if meta["pid_containers"].get(str(a.get("pid"))) == s["session_container"]:
            pids[a.get("comm")].add(a["pid"])
    print(rec, dict(seen), "| records by process name:", dict(gitp),
          "| distinct pids:", {k: len(v) for k, v in pids.items()})

print("## distinct values of the placeholder key and of the env flags")
vals, envs = set(), collections.Counter()
for f in glob.glob(os.path.join(R, "[klp]*-*", "[a-e]", "session.json")):
    s = json.load(open(f)); argv = s["argv"]
    for i, a in enumerate(argv):
        if a == "--env":
            k, v = argv[i + 1].split("=", 1)
            if k == "ANTHROPIC_API_KEY":
                vals.add(v)
                envs[k + "=<placeholder, %d hex characters>" % len(v) if re.fullmatch(r"[0-9a-f]+", v) else k + "=<other form>"] += 1
            else:
                envs[argv[i + 1]] += 1
    flags = [a for a in argv[:argv.index("claude")] if a.startswith("--")]
print("distinct placeholder values:", len(vals))
for k in sorted(envs): print(" ", envs[k], k)
print("docker flags of the last record read:", sorted(set(flags)))
imgs = collections.Counter(json.load(open(f))["session_image"] for f in glob.glob(os.path.join(R, "[klp]*-*", "[a-e]", "session.json")))
print("session images:", dict(imgs))

print("## L2: which processes read the shell files")
for rec in ("l2-1/a", "l2-1/b", "l2-1/c"):
    s = json.load(open(os.path.join(R, rec, "session.json")))
    meta = json.load(open(os.path.join(R, rec, "access.jsonl.meta.json")))
    c = collections.Counter()
    for line in open(os.path.join(R, rec, "access.jsonl")):
        a = json.loads(line)
        if meta["pid_containers"].get(str(a.get("pid"))) == s["session_container"]:
            p = a["path"].split("/home/", 1)[-1]
            if p in (".bashrc", ".profile", ".bash_profile", ".bash_login", ".bash_history") or "shell-snapshots" in p:
                c[(p[:40], a["op"], a.get("comm"), a["pid"])] += 1
    print(rec)
    for k in sorted(c, key=str): print("   ", k, c[k])
print("L2 a after: .bashrc =", repr(member("l2-1/a/after.tar", "home/.bashrc")),
      ".profile =", repr(member("l2-1/a/after.tar", "home/.profile")))
