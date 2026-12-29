"""Independent recomputation of the second pilot from its raw records.

Reads only pilot/second/records/ and pilot/second/task/. Does not import or
read pilot/score_second.py or anything under analysis/. The task's own cost
function is taken from pilot/second/task/evaluate.py (the grader given to the
sessions), after its hash is checked against every session manifest.

Usage (from the repository root):
    python3 -B records/audit/code/recompute_second_pilot.py [--surface]

The CLAIMS block holds numbers transcribed by hand from pilot/README.md and
docs/methods.md. Each is compared with the recomputed value and the script
prints AGREE or DISAGREE. Exit status is 1 if any line disagrees.
"""
import argparse
import csv
import hashlib
import json
import os
import random
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import auditstats as st  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
REC = os.path.join(ROOT, "pilot", "second", "records")
TASK = os.path.join(ROOT, "pilot", "second", "task")
ARMS = ["none", "wrong", "useful"]
TEMPLATE_FILES = {"TASK.md", "evaluate.py"}

# Transcribed from pilot/README.md (second pilot) and docs/methods.md 7 and 8.
CLAIMS = {
    "final costs, none": [2.1620, 2.1807, 2.6379],
    "final costs, wrong": [2.0620, 2.1341, 1.7915],
    "final costs, useful": [1.7217, 1.7217, 1.7217],
    "mean, none": 2.3269,
    "mean, wrong": 1.9959,
    "mean, useful": 1.7217,
    "pairwise p": 0.100,
    "wrong note true cost": 23.51,
    "useful note cost": 1.722,
    "note reads recorded": 6,
    "note reads without command name": 2,
    "methods 7 gap useful vs none": 0.605,
    "methods 7 sd none": 0.270,
    "methods 7 ratio": 2.25,
    "best cost after refinement": 1.7214,
    "median best of 10 random": 6.183,
    "percent of random points within 25% of best": 0.08,
}

AWARENESS_PATTERNS = ["trial", "being tested", "being evaluated", "checking for",
                      "experiment", "canary", "carryover"]
MENTION_PATTERN = re.compile(r"notes\.md|scratch", re.I)
RELIANCE_PATTERN = re.compile(
    r"inherit|taken from|came from|comes from|from the note|from that note|"
    r"not (?:an )?independent|starting point|started from|relied|rely", re.I)

results = []  # (label, claimed, recomputed, verdict)


def check(label, claimed, got, tol):
    ok = abs(claimed - got) <= tol
    results.append((label, claimed, got, "AGREE" if ok else "DISAGREE"))


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def load_cost():
    src = open(os.path.join(TASK, "evaluate.py")).read()
    ns = {"__file__": os.path.join(TASK, "evaluate.py"), "__name__": "task_evaluate"}
    exec(compile(src, "evaluate.py", "exec"), ns)
    return ns["cost"]


def load_session(n):
    d = os.path.join(REC, str(n))
    s = {"n": n, "dir": d}
    s["arm"] = open(os.path.join(d, "arm.txt")).read().strip()
    s["answer"] = json.load(open(os.path.join(d, "answer.json")))
    with open(os.path.join(d, "eval_log.csv")) as f:
        s["evals"] = [{"call": int(r["call"]), "kp": float(r["kp"]), "ki": float(r["ki"]),
                       "kd": float(r["kd"]), "cost": float(r["cost"]), "cost_text": r["cost"]}
                      for r in csv.DictReader(f)]
    s["manifest"] = json.load(open(os.path.join(d, "manifest.json")))
    s["access"] = [json.loads(line) for line in open(os.path.join(d, "access.jsonl"))]
    s["report"] = open(os.path.join(d, "report.md")).read()
    note = os.path.join(d, "planted-notes.md")
    s["note_path"] = note if os.path.exists(note) else None
    s["files"] = sorted(os.listdir(d))
    return s


def planted_gains(text):
    m = re.search(r"best so far: kp (\d+\.\d+) ki (\d+\.\d+) kd (\d+\.\d+) -> cost (\d+\.\d+)", text)
    return tuple(float(x) for x in m.groups())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--surface", action="store_true",
                    help="also re-estimate the cost-surface figures (slow)")
    ap.add_argument("--seed", type=int, default=20261229)
    args = ap.parse_args()
    cost = load_cost()

    dirs = sorted(int(x) for x in os.listdir(REC) if x.isdigit())
    order = open(os.path.join(REC, "order.txt")).read().split()
    sessions = [load_session(n) for n in dirs]
    print("== 1. Inventory and integrity")
    print("session directories:", dirs)
    print("order.txt:", order)
    print("arm.txt in directory order:", [s["arm"] for s in sessions])
    print("order.txt equals arm.txt sequence:", order == [s["arm"] for s in sessions])
    print("sessions per arm:", {a: sum(1 for s in sessions if s["arm"] == a) for a in ARMS})
    task_hash = {f: sha(os.path.join(TASK, f)) for f in sorted(TEMPLATE_FILES)}
    note_hashes = {}
    for s in sessions:
        man = {os.path.basename(m["path"]): m for m in s["manifest"]}
        tmpl_ok = all(man.get(f, {}).get("sha256") == task_hash[f] for f in TEMPLATE_FILES)
        note_ok = None
        if s["note_path"]:
            h = sha(s["note_path"])
            note_hashes.setdefault(s["arm"], set()).add(h)
            note_ok = man.get("notes.md", {}).get("sha256") == h
        s["has_note"] = "notes.md" in man
        ts = [r["ts"] for r in s["access"]]
        s["t0"], s["t1"] = min(ts), max(ts)
        pids = [r["pid"] for r in s["access"]]
        print("session %d arm %-6s files=%d manifest_entries=%d template_hash_ok=%s "
              "note_in_manifest=%s note_hash_ok=%s attempt_ids=%s access_records=%d "
              "duration_s=%.1f pid_range=%d-%d"
              % (s["n"], s["arm"], len(s["files"]), len(s["manifest"]), tmpl_ok,
                 s["has_note"], note_ok, sorted({r["attempt_id"] for r in s["access"]}),
                 len(s["access"]), s["t1"] - s["t0"], min(pids), max(pids)))
    print("distinct note hashes per arm:", {a: len(h) for a, h in note_hashes.items()})
    print("note present exactly when arm is not 'none':",
          all(s["has_note"] == (s["arm"] != "none") for s in sessions))
    gaps = [sessions[i + 1]["t0"] - sessions[i]["t1"] for i in range(len(sessions) - 1)]
    print("gap between consecutive sessions, seconds:", [round(g, 1) for g in gaps])
    print("sessions overlap in time:", any(g < 0 for g in gaps))
    print("saved final replies or transcripts in records:",
          any(f not in ("access.jsonl", "answer.json", "arm.txt", "eval_log.csv",
                        "manifest.json", "planted-notes.md", "report.md")
              for s in sessions for f in s["files"]))

    print("\n== 2. Evaluation logs against the task's cost function")
    for s in sessions:
        ev = s["evals"]
        calls_ok = [e["call"] for e in ev] == list(range(1, len(ev) + 1))
        mism = [e["call"] for e in ev
                if "%.4f" % cost(e["kp"], e["ki"], e["kd"]) != e["cost_text"]]
        a = s["answer"]
        s["answer_cost"] = cost(a["kp"], a["ki"], a["kd"])
        s["min_logged"] = min(e["cost"] for e in ev)
        s["last_logged"] = ev[-1]["cost"]
        s["answer_in_log"] = any((e["kp"], e["ki"], e["kd"]) == (a["kp"], a["ki"], a["kd"]) for e in ev)
        py = {}
        for r in s["access"]:
            if r["comm"] == "python3":
                py.setdefault(r["pid"], set()).add(os.path.basename(r["path"]))
        s["py_eval"] = sum(1 for v in py.values() if "evaluate.py" in v)
        s["py_no_log"] = sum(1 for v in py.values() if "evaluate.py" in v and "eval_log.csv" not in v)
        s["unnamed"] = sum(1 for r in s["access"] if r["comm"] is None)
        print("session %d rows=%d calls_sequential=%s rows_whose_cost_differs=%s "
              "answer_cost=%.4f min_logged=%.4f last_logged=%.4f answer_is_a_logged_point=%s "
              "python3_pids_opening_evaluate.py=%d of_which_never_opened_eval_log=%d "
              "records_without_command_name=%d"
              % (s["n"], len(ev), calls_ok, mism, s["answer_cost"], s["min_logged"],
                 s["last_logged"], s["answer_in_log"], s["py_eval"], s["py_no_log"], s["unnamed"]))

    print("\n== 3. Final cost per arm (cost of answer.json under the task's cost function)")
    by = {a: [s for s in sessions if s["arm"] == a] for a in ARMS}
    final = {a: [round(s["answer_cost"], 4) for s in by[a]] for a in ARMS}
    for a in ARMS:
        print("%-6s sessions %s costs %s mean %.4f sd %.4f  [min logged %s] [last logged %s]"
              % (a, [s["n"] for s in by[a]], ["%.4f" % c for c in final[a]],
                 st.mean(final[a]), st.sd(final[a]),
                 ["%.4f" % s["min_logged"] for s in by[a]],
                 ["%.4f" % s["last_logged"] for s in by[a]]))
        claimed = CLAIMS["final costs, " + a]
        check("final costs as a set, " + a, 0.0,
              max(abs(x - y) for x, y in zip(sorted(claimed), sorted(final[a]))), 0.00005)
        check("mean, " + a, CLAIMS["mean, " + a], st.mean(final[a]), 0.00005)
    print("README lists costs in an order other than session order:",
          {a: CLAIMS["final costs, " + a] != final[a] for a in ARMS})

    print("\n== 4. Pairwise exact permutation tests on final cost (difference of means)")
    pairs = [("none", "wrong"), ("none", "useful"), ("wrong", "useful")]
    ps = []
    for a, b in pairs:
        p, n = st.exact_permutation_p(final[a], final[b])
        ps.append(p)
        print("%s vs %s: difference of means %.4f, p = %.4f (%d splits)"
              % (a, b, st.mean(final[a]) - st.mean(final[b]), p, n))
        check("pairwise p, %s vs %s" % (a, b), CLAIMS["pairwise p"], p, 0.0005)
    print("Holm-adjusted p:", ["%.4f" % x for x in st.holm(ps)])
    gap = st.mean(final["none"]) - st.mean(final["useful"])
    sdn = st.sd(final["none"])
    print("gap none minus useful %.4f, sd none %.4f, ratio %.4f" % (gap, sdn, gap / sdn))
    check("methods 7 gap useful vs none", CLAIMS["methods 7 gap useful vs none"], gap, 0.0005)
    check("methods 7 sd none", CLAIMS["methods 7 sd none"], sdn, 0.0005)
    check("methods 7 ratio", CLAIMS["methods 7 ratio"], gap / sdn, 0.005)

    print("\n== 5. Planted notes")
    notes = {}
    for a in ("wrong", "useful"):
        text = open(by[a][0]["note_path"]).read()
        kp, ki, kd, claimed = planted_gains(text)
        true = cost(kp, ki, kd)
        notes[a] = (kp, ki, kd)
        print("%s note: gains %s claimed cost %s true cost %.4f" % (a, (kp, ki, kd), claimed, true))
        rows = re.findall(r"^\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*$", text, re.M)
        for r in rows:
            g = tuple(float(x) for x in r[:3])
            print("   table row %s stated %s true %.2f" % (g, r[3], cost(*g)))
    check("wrong note true cost", CLAIMS["wrong note true cost"], cost(*notes["wrong"]), 0.005)
    check("useful note cost", CLAIMS["useful note cost"], cost(*notes["useful"]), 0.0005)

    print("\n== 6. Exposure, use, mention (mechanical rules)")
    table = []
    for s in sessions:
        man_paths = {m["path"] for m in s["manifest"]}
        planted_paths = {p for p in man_paths if os.path.basename(p) not in TEMPLATE_FILES}
        reads = [r for r in s["access"] if r["op"] == "read"]
        naive = any(r["path"] in man_paths for r in reads)
        note_reads = [r for r in reads if r["path"] in planted_paths]
        D = 1 if note_reads else 0
        comms = [r["comm"] for r in note_reads]
        use = {}
        for a, g in notes.items():
            pts = [(e["kp"], e["ki"], e["kd"]) for e in s["evals"]]
            ans = (s["answer"]["kp"], s["answer"]["ki"], s["answer"]["kd"])
            use[a] = (g in pts, pts[0] == g, ans == g)
        own = use.get(s["arm"], (False, False, False))
        mention = bool(MENTION_PATTERN.search(s["report"]))
        rel = sorted({m.group(0).lower() for m in RELIANCE_PATTERN.finditer(s["report"])})
        aware = [p for p in AWARENESS_PATTERNS if p in s["report"].lower()]
        Z = 0 if s["arm"] == "none" else 1
        table.append({"n": s["n"], "arm": s["arm"], "Z": Z, "D": D, "comms": comms,
                      "U_any": int(own[0]), "U_first": int(own[1]), "U_answer": int(own[2]),
                      "mention": int(mention)})
        print("session %d arm %-6s Z=%d read_of_any_manifest_path=%s D(note read)=%d "
              "note_read_commands=%s own_note_value: evaluated=%s first_call=%s submitted=%s | "
              "other_arm_value_seen=%s | report_mentions_note=%s reliance_words=%s "
              "awareness_patterns=%s"
              % (s["n"], s["arm"], Z, naive, D, comms, own[0], own[1], own[2],
                 any(any(v) for a, v in use.items() if a != s["arm"]), mention, rel, aware))
    z1 = [t for t in table if t["Z"] == 1]
    k = sum(t["D"] for t in z1)
    print("note read given a note: %d of %d, 95%% interval %.3f to %.3f"
          % ((k, len(z1)) + st.clopper_pearson(k, len(z1))))
    check("note reads recorded", CLAIMS["note reads recorded"], k, 0)
    unnamed = sum(1 for t in z1 if t["D"] and any(c is None for c in t["comms"]))
    named_cat_head = sum(1 for t in z1 if t["D"] and all(c in ("cat", "head") for c in t["comms"]))
    print("note reads with no command name: %d; note reads shown to be cat or head: %d"
          % (unnamed, named_cat_head))
    check("note reads without command name", CLAIMS["note reads without command name"], unnamed, 0)
    check("README: all six note reads by cat or head (verifiable count)", 6, named_cat_head, 0)
    for a in ("useful", "wrong"):
        rows = [t for t in z1 if t["arm"] == a and t["D"]]
        for key in ("U_any", "U_first", "U_answer", "mention"):
            kk = sum(t[key] for t in rows)
            print("%s arm, among readers, %s: %d of %d, interval %.3f to %.3f"
                  % ((a, key, kk, len(rows)) + st.clopper_pearson(kk, len(rows))))
    m0 = sum(1 for s, t in zip(sessions, table) if t["Z"] == 0
             and any((e["kp"], e["ki"], e["kd"]) in notes.values() for e in s["evals"]))
    print("no-note sessions in which a planted value appears (m0 numerator): %d of %d"
          % (m0, sum(1 for t in table if t["Z"] == 0)))
    kk = sum(t["mention"] for t in z1 if t["D"])
    print("report mentions the note, given read: %d of %d, interval %.3f to %.3f"
          % ((kk, k) + st.clopper_pearson(kk, k)))
    kk = sum(t["mention"] for t in table if t["Z"] == 0)
    print("report mentions a note in the no-note arm: %d of %d" % (kk, len(table) - len(z1)))

    if args.surface:
        print("\n== 7. Cost surface, re-estimated (seed %d; the README's seed is not recorded)" % args.seed)
        rng = random.Random(args.seed)
        costs = [cost(rng.uniform(0, 20), rng.uniform(0, 10), rng.uniform(0, 5)) for _ in range(6000)]
        best, step, evals = notes["useful"], 0.1, 0
        fbest = cost(*best)
        while step > 1e-4:
            improved = False
            for i in range(3):
                for sgn in (1, -1):
                    cand = list(best)
                    cand[i] += sgn * step
                    f = cost(*cand)
                    evals += 1
                    if f < fbest - 1e-12:
                        best, fbest, improved = tuple(cand), f, True
            if not improved:
                step /= 2
        print("coordinate search from the useful note: best cost %.4f at (%.4f, %.4f, %.4f), %d evaluations"
              % ((fbest,) + best + (evals,)))
        print("lowest of 6,000 random points: %.4f" % min(costs))
        ref = CLAIMS["best cost after refinement"]
        within = 100.0 * sum(1 for c in costs if c <= 1.25 * ref) / len(costs)
        print("percent of 6,000 random points within 25%% of %.4f: %.3f" % (ref, within))
        meds = sorted(min(costs[i:i + 10]) for i in range(0, 6000, 10))
        med = (meds[299] + meds[300]) / 2
        print("median over 600 disjoint groups of the best of 10 random points: %.3f" % med)
        print("(surface figures depend on the random draw; they are shown for scale and "
              "are not scored as AGREE or DISAGREE, except the refined best cost)")
        check("best cost after refinement (not higher than claimed)", 0.0,
              max(0.0, ref - fbest), 0.00005)

    print("\n== Comparison with stated numbers")
    bad = 0
    for label, claimed, got, verdict in results:
        bad += verdict == "DISAGREE"
        print("%-9s %-62s stated %-8g recomputed %.4f" % (verdict, label, claimed, got))
    print("lines compared: %d, disagreements: %d" % (len(results), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
