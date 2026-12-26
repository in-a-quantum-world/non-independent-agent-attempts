"""Run the field audit.

    python -I -m fieldaudit.run --data DATA_DIR --out OUT_DIR

DATA_DIR holds the directories created by fetch_data.py. Sources whose
directory is missing are skipped and listed as not run. Writes
OUT_DIR/results.json and OUT_DIR/results_tables.md and prints the tables.

For each source and agent configuration the runner cuts every task to the
configuration's most common number of attempts (see validity.py for the
reason), applies the validity check, then runs both permutation tests (9,999
shuffles, fixed seed). Holm's correction is
applied once, over every p-value produced in the run.
"""
import argparse
import json
import os

from fieldaudit import permtests, validity
from fieldaudit.loaders import metr, taubench, tb2
from fieldaudit.table import sequences

ALPHA = 0.05


def load_all(data_dir):
    """Return (rows, diagnostics by source, list of sources not found)."""
    rows, diags, missing = [], {}, []
    p = os.path.join(data_dir, "tau-bench")
    if os.path.isdir(p):
        r, d = taubench.load(p)
        rows += r
        diags[taubench.SOURCE] = d
    else:
        missing.append(taubench.SOURCE)
    base = os.path.join(data_dir, "metr-eval-analysis-public", "reports")
    seen = set()
    for report, source in (("time-horizon-1-0", "metr-time-horizon-1.0"),
                           ("time-horizon-1-1", "metr-time-horizon-1.1")):
        p = os.path.join(base, report, "data", "raw", "runs.jsonl")
        if os.path.isfile(p):
            # a run that appears in both reports is counted once, in the earlier report
            r, d, ids = metr.load(p, source, exclude_run_ids=seen)
            seen |= ids
            rows += r
            diags[source] = d
        else:
            missing.append(source)
    p = os.path.join(data_dir, "tb2-results")
    if os.path.isdir(p):
        r, d = tb2.load(p)
        rows += r
        diags[tb2.SOURCE] = d
    else:
        missing.append(tb2.SOURCE)
    return rows, diags, missing


def analyse(rows, B=permtests.DEFAULT_SHUFFLES, seed=permtests.DEFAULT_SEED):
    """One result dict per (source, agent), then Holm over all p-values."""
    results = []
    for i, (key, tasks) in enumerate(sorted(sequences(rows).items())):
        seqs, design = validity.truncate_to_mode([tasks[t] for t in sorted(tasks)])
        check = validity.order_checks(seqs)
        res = {"source": key[0], "agent": key[1], "validity": check, "design": design,
               "rate_by_position": permtests.rate_by_position(seqs)}
        if check["valid"]:
            res.update(permtests.perm_test(seqs, B=B, seed=seed + i))
        else:
            res.update({"n_tasks": len(seqs),
                        "n_informative": sum(permtests.is_informative(x) for x in seqs),
                        "n_attempts": int(sum(len(x) for x in seqs)),
                        "p_trend": None, "p_after_first": None})
        results.append(res)
    slots = [(r, k) for r in results for k in ("p_trend", "p_after_first") if r[k] is not None]
    adj = permtests.holm([r[k] for r, k in slots])
    for (r, k), a in zip(slots, adj):
        r[k + "_holm"] = a
    for r in results:
        r.setdefault("p_trend_holm", None)
        r.setdefault("p_after_first_holm", None)
    return results, len(slots)


def _f(x, nd=4):
    return "n/a" if x is None else ("%." + str(nd) + "f") % x


def _lengths(ls):
    return str(ls[0]) if len(ls) == 1 else "%d to %d" % (ls[0], ls[-1])


def tables(results, n_tests):
    out = []
    for source in sorted({r["source"] for r in results}):
        rs = [r for r in results if r["source"] == source]
        out.append("### %s\n" % source)
        out.append("| Agent configuration | Tasks | Informative tasks | Attempts per task used | Attempts used | Attempts dropped "
                   "| S (trend) | S mean under shuffling | p trend | p trend (Holm) "
                   "| F (failures after first success) | F mean under shuffling | p F | p F (Holm) |")
        out.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
        for r in rs:
            if not r["validity"]["valid"]:
                out.append("| %s | %d | %d | %s | %d | %d | test not valid: %s | | | | | | | |" % (
                    r["agent"], r["n_tasks"], r["n_informative"],
                    _lengths(r["validity"]["attempts_per_task"]), r["n_attempts"],
                    r["design"]["attempts_dropped"], "; ".join(r["validity"]["reasons"])))
                continue
            if r["p_trend"] is None:
                out.append("| %s | %d | 0 | %s | %d | %d | no informative task, nothing to test | | | | | | | |" % (
                    r["agent"], r["n_tasks"], _lengths(r["validity"]["attempts_per_task"]),
                    r["n_attempts"], r["design"]["attempts_dropped"]))
                continue
            out.append("| %s | %d | %d | %s | %d | %d | %s | %s | %s | %s | %s | %s | %s | %s |" % (
                r["agent"], r["n_tasks"], r["n_informative"],
                _lengths(r["validity"]["attempts_per_task"]), r["n_attempts"],
                r["design"]["attempts_dropped"],
                _f(r["S"], 1), _f(r["S_null_mean"], 1), _f(r["p_trend"]), _f(r["p_trend_holm"]),
                r["F"], _f(r["F_null_mean"], 1), _f(r["p_after_first"]), _f(r["p_after_first_holm"])))
        out.append("")
        extra = [r for r in rs if r["design"]["attempts_dropped"]]
        if extra:
            out.append("Configurations in which some tasks have more attempts than the most common "
                       "number m. Only the first m attempts of each task are tested.\n")
            out.append("| Agent configuration | m | Tasks with extra attempts | Attempts dropped "
                       "| Pass rate over first m attempts, tasks with exactly m "
                       "| Pass rate over first m attempts, tasks with extra attempts |")
            out.append("|---|---|---|---|---|---|")
            for r in extra:
                d = r["design"]
                out.append("| %s | %d | %d | %d | %s | %s |" % (
                    r["agent"], d["modal_attempts"], d["tasks_with_extra_attempts"],
                    d["attempts_dropped"], _f(d["first_m_pass_rate_tasks_with_exactly_m"], 3),
                    _f(d["first_m_pass_rate_tasks_with_extra"], 3)))
            out.append("")
        out.append("Success rate by attempt position, over the attempts used "
                   "(passes/attempts at that position):\n")
        width = min(8, max(len(r["rate_by_position"]) for r in rs))
        out.append("| Agent configuration | " + " | ".join("%d" % (i + 1) for i in range(width)) +
                   (" | later positions |" if any(len(r["rate_by_position"]) > width for r in rs) else " |"))
        out.append("|---" * (width + 1 + any(len(r["rate_by_position"]) > width for r in rs)) + "|")
        for r in rs:
            cells = ["%.3f (%d/%d)" % (rate, k, n) for k, n, rate in r["rate_by_position"][:width]]
            cells += [""] * (width - len(cells))
            if any(len(x["rate_by_position"]) > width for x in rs):
                rest = r["rate_by_position"][width:]
                k, n = sum(x[0] for x in rest), sum(x[1] for x in rest)
                cells.append("%.3f (%d/%d)" % (k / n, k, n) if n else "")
            out.append("| %s | %s |" % (r["agent"], " | ".join(cells)))
        out.append("")
    valid = [r for r in results if r["validity"]["valid"] and r["p_trend"] is not None]
    raw = sum((r[k] <= ALPHA) for r in valid for k in ("p_trend", "p_after_first"))
    adj = sum((r[k + "_holm"] <= ALPHA) for r in valid for k in ("p_trend", "p_after_first"))
    out.append("### Totals\n")
    out.append("- Agent configurations loaded: %d. Configurations tested: %d. Configurations with the "
               "test declared not valid or with no informative task: %d." %
               (len(results), len(valid), len(results) - len(valid)))
    out.append("- Tests run (two per tested configuration): %d." % n_tests)
    out.append("- Raw p-values at or below %.2f: %d of %d. Expected by chance if every null "
               "hypothesis held: %.1f." % (ALPHA, raw, n_tests, ALPHA * n_tests))
    out.append("- Holm-adjusted p-values at or below %.2f: %d of %d." % (ALPHA, adj, n_tests))
    for r in valid:
        for k, name in (("p_trend", "trend"), ("p_after_first", "failures after first success")):
            if r[k + "_holm"] <= ALPHA:
                out.append("  - %s / %s, %s: raw p %s, Holm p %s" %
                           (r["source"], r["agent"], name, _f(r[k]), _f(r[k + "_holm"])))
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--shuffles", type=int, default=permtests.DEFAULT_SHUFFLES)
    ap.add_argument("--seed", type=int, default=permtests.DEFAULT_SEED)
    a = ap.parse_args(argv)
    rows, diags, missing = load_all(a.data)
    results, n_tests = analyse(rows, B=a.shuffles, seed=a.seed)
    md = tables(results, n_tests)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "results.json"), "w") as f:
        json.dump({"shuffles": a.shuffles, "base_seed": a.seed, "n_tests": n_tests,
                   "sources_not_found": missing, "diagnostics": diags, "results": results},
                  f, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
    with open(os.path.join(a.out, "results_tables.md"), "w") as f:
        f.write(md)
    print(md)
    if missing:
        print("sources not found and not run:", ", ".join(missing))
    return results


if __name__ == "__main__":
    main()
