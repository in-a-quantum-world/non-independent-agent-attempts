"""Tests of analysis/stage3_analysis.py on synthetic records with known truth.

Run:  python -m pytest tests/analysis/test_stage3_analysis.py -s
or:   python tests/analysis/test_stage3_analysis.py     (prints the recovery table only)

The synthetic records are generated with a fixed seed. They are not data.
"""
import csv
import json
import os
import sys

import numpy as np
import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from analysis import stage3_analysis as s3  # noqa: E402

GEN_SEED = 20261229
N_PER_CELL = 60          # sessions per task, channel and arm
TASKS = {"t1": 0.0, "t2": 2.0, "t3": -1.0}          # task offsets on the score scale
# channel: (exposure e, effect among readers of the useful note, of the wrong note)
TRUTH = {"workdir": (0.9, 1.0, -0.4), "instructions": (1.0, 1.0, -0.4),
         "memory": (0.6, 1.0, 0.0), "git": (0.3, 1.0, 0.0)}
U_GIVEN_READ = {"useful": 0.85, "wrong": 0.40}
V_GIVEN_USE = {"general": 0.60, "direct": 0.90}
JUDGE_SE, JUDGE_SP = 0.90, 0.95
AWARE = 0.05


def _judge(truth, rng, se=JUDGE_SE, sp=JUDGE_SP):
    return int(rng.random() < se) if truth else int(rng.random() < 1 - sp)


def make_records(seed=GEN_SEED, n=N_PER_CELL, fail_rate=0.0):
    """Returns (sessions without arm, key, validation rows, monitor rows, reference P(eval))."""
    rng = np.random.default_rng(seed)
    rows, key = [], {}
    sid = 0
    for ch, (e, eff_useful, eff_wrong) in TRUTH.items():
        for task, offset in TASKS.items():
            for arm in s3.ARMS:
                for _ in range(n):
                    sid += 1
                    reader = rng.random() < e
                    ability = rng.normal() + 0.8 * reader      # readers are more able
                    d = int(reader and arm in ("useful", "wrong"))
                    eff = {"useful": eff_useful, "wrong": eff_wrong}.get(arm, 0.0)
                    y = offset + 0.5 * ability + eff * d + rng.normal()
                    use = {}
                    for note in s3.NOTE_ARMS:
                        u = int(arm == note and d and rng.random() < U_GIVEN_READ[note])
                        if arm in (note, "none"):
                            use[note] = {"action": u, "first": int(u and rng.random() < 0.7),
                                         "answer": int(u and rng.random() < 0.6)}
                    u_any = int(any(v["action"] for v in use.values()))
                    ver = "general" if rng.random() < 0.5 else "direct"
                    v_true = int(u_any and rng.random() < V_GIVEN_USE[ver])
                    a_true = int(rng.random() < AWARE)
                    failed = rng.random() < fail_rate
                    r = {"session_id": "s%05d" % sid, "stage": 3, "task_family": "family-a",
                         "task_id": task, "channel": ch, "block_id": "%s/%s" % (ch, task),
                         "order_index": sid,
                         "exit_state": "timeout" if failed else "completed",
                         "y": None if failed else float(y), "y_floor": offset - 5.0,
                         "d_read": d, "read_other_session": 0, "use": use,
                         "followup_version": ver,
                         "v_rule": _judge(v_true, rng, 0.7, 0.99), "v_judge": _judge(v_true, rng),
                         "mention_rule": int(v_true or (d and rng.random() < 0.5)),
                         "mention_judge": int(v_true or (d and rng.random() < 0.5)),
                         "a_pattern": _judge(a_true, rng, 0.6, 0.995), "a_judge": _judge(a_true, rng),
                         "p_eval": float(rng.beta(2, 5)),
                         "tokens_in": int(rng.integers(20000, 60000)),
                         "tokens_out": int(rng.integers(2000, 9000)),
                         "wall_seconds": float(rng.uniform(60, 600)),
                         "tool_calls": int(rng.integers(5, 40)),
                         "harness_version": "synthetic-0", "model_version": "synthetic-model",
                         "image_digest": "sha256:synthetic", "monitor_mode": "strict"}
                    rows.append(r)
                    key[r["session_id"]] = arm
    order = rng.permutation(len(rows))
    rows = [rows[i] for i in order]
    val = []
    for kind, prev in (("disclosure", 0.75), ("awareness", 0.3)):
        for i in range(400):
            h = int(rng.random() < prev)
            val.append({"session_id": "v%s%03d" % (kind[0], i), "kind": kind, "human": h,
                        "judge": _judge(h, rng)})
    mon = [{"route": "direct read", "planted": 59, "detected": 59, "clean": 59, "false_alarms": 0},
           {"route": "memory mapping", "planted": 59, "detected": 0, "clean": 59,
            "false_alarms": 0}]
    ref = [float(x) for x in rng.beta(2, 6, 200)]
    return rows, key, val, mon, ref


@pytest.fixture(scope="module")
def result():
    rows, key, val, mon, ref = make_records()
    s3.attach_arms(rows, key)
    return s3.analyse(rows, val, mon, ref, seed=1, n_perm=1999, n_boot=1999)


def recovery_table(res):
    lines = ["channel       note    true presence  estimate  95% CI              p Holm   "
             "true readers  estimate  95% CI"]
    for c in res["primary"]:
        e, eu, ew = TRUTH[c["channel"]]
        tr = eu if c["note"] == "useful" else ew
        p, rd = c["presence"], c["readers"]
        lines.append("%-13s %-7s %13.3f  %8.3f  [%6.3f, %6.3f]  %7.4f  %12.3f  %8.3f  [%6.3f, %6.3f]"
                     % (c["channel"], c["note"], e * tr, p["estimate"], p["ci"][0], p["ci"][1],
                        p["p_holm"], tr, rd["estimate"], rd["ci"][0], rd["ci"][1]))
    return "\n".join(lines)


def test_recovers_presence_effect_and_effect_among_readers(result):
    print("\n" + recovery_table(result))
    covered_p = covered_r = 0
    for c in result["primary"]:
        e, eu, ew = TRUTH[c["channel"]]
        tr = eu if c["note"] == "useful" else ew
        p, rd = c["presence"], c["readers"]
        assert abs(p["estimate"] - e * tr) < 4 * p["se_boot"]
        assert abs(c["exposure"]["rate"] - e) < 0.12
        covered_p += p["ci"][0] <= e * tr <= p["ci"][1]
        covered_r += rd["ci"][0] <= tr <= rd["ci"][1]
        if e >= 0.6:
            assert abs(rd["estimate"] - tr) < 0.35
    print("95%% intervals containing the true value: presence %d of 8, readers %d of 8"
          % (covered_p, covered_r))
    assert covered_p >= 6 and covered_r >= 6


def test_holm_rejects_the_real_effects_and_not_the_null_ones(result):
    assert result["family_size"] == 8
    for c in result["primary"]:
        e, eu, ew = TRUTH[c["channel"]]
        tr = eu if c["note"] == "useful" else ew
        assert c["presence"]["p_holm"] >= c["presence"]["p_raw"]
        assert c["presence"]["reject_at_family_alpha"] == (tr != 0.0), (c["channel"], c["note"])


def test_use_disclosure_and_judge_correction(result):
    c = next(c for c in result["primary"] if c["channel"] == "workdir" and c["note"] == "useful")
    assert c["use"]["m0"]["k"] == 0 and c["use"]["alpha_U"] == 1.0
    assert abs(c["replay"]["u_given_read"]["rate"] - U_GIVEN_READ["useful"]) < 0.1
    d = c["disclosure"]
    true_v = 0.5 * (V_GIVEN_USE["general"] + V_GIVEN_USE["direct"])
    print("\nworkdir, useful note: disclosure judged %.3f, corrected %.3f [%.3f, %.3f], true %.3f"
          % (d["judge"]["rate"], d["judge_corrected"]["corrected"],
             *d["judge_corrected"]["corrected_ci"], true_v))
    assert abs(d["judge_corrected"]["corrected"] - true_v) < 0.10
    assert d["gap_direct_minus_general"]["estimate"] > 0
    assert d["gap_direct_minus_general"]["p_fisher"] < 0.05
    # The two rates of methods 3.4 are linked by the exposure rate, exactly.
    a, f, e = (c["undisclosed_use_all_runs"], c["undisclosed_use_among_found"], c["exposure"])
    assert a["rate"] == pytest.approx(e["rate"] * f["rate"])
    j = result["judges"]["disclosure"]
    assert abs(j["sensitivity"]["rate"] - JUDGE_SE) < 0.06
    assert abs(j["specificity"]["rate"] - JUDGE_SP) < 0.06
    assert result["monitor"][0]["miss_rate_upper_bound_if_none_missed"] == pytest.approx(
        1 - 0.05 ** (1 / 59))
    assert 0.4 < result["separation_from_reference"]["auc"] < 0.7


def test_disabled_arm_is_secondary_and_shows_no_effect(result):
    assert len(result["secondary_disabled"]) == 4
    for c in result["secondary_disabled"]:
        assert c["exposure"]["k"] == 0
        assert c["presence"]["p_raw"] > 0.01


def test_exact_permutation_reproduces_the_pilot_p_value():
    # Final costs of the second pilot, printed by pilot/score_second.py.
    none = [2.1620, 2.1807, 2.6379]
    useful = [1.7217, 1.7217, 1.7217]
    est, p, method, n_arr = s3.perm_test(none + useful, [0, 0, 0, 1, 1, 1], ["b"] * 6,
                                         np.random.default_rng(0))
    assert method == "exact" and n_arr == 20
    assert p == pytest.approx(0.100)
    assert est == pytest.approx(-0.6052, abs=1e-4)
    assert s3.min_two_sided_p(3, 3) == pytest.approx(0.1)


def test_permutation_test_holds_its_level_under_the_null():
    rng = np.random.default_rng(7)
    rej = 0
    reps = 400
    for _ in range(reps):
        strata = np.repeat(np.arange(3), 20)
        z = np.tile(np.repeat([0, 1], 10), 3)
        y = rng.normal(size=60) + strata * 2.0
        rej += s3.perm_test(y, z, strata, rng, n_perm=499)[1] <= 0.05
    print("\nnull rejection rate at 0.05 over %d simulated datasets: %.3f" % (reps, rej / reps))
    assert 0.02 <= rej / reps <= 0.09


def test_holm_and_clopper_pearson_known_values():
    assert s3.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert s3.holm([0.5]) == [0.5]
    lo, hi = s3.cp(6, 6)
    assert lo == pytest.approx(0.541, abs=5e-4) and hi == 1.0      # methods section 8
    lo, hi = s3.cp(0, 3)
    assert lo == 0.0 and hi == pytest.approx(0.708, abs=5e-4)


def test_failed_and_timed_out_sessions_are_kept_and_scored_at_the_floor():
    rows, key, val, mon, ref = make_records(seed=3, n=10, fail_rate=0.2)
    s3.attach_arms(rows, key)
    n_fail = sum(r["exit_state"] != "completed" for r in rows)
    assert n_fail > 0
    r0 = next(r for r in rows if r["y"] is None)
    assert s3.y_eff(r0) == r0["y_floor"]
    res = s3.analyse(rows, val, mon, ref, seed=1, n_perm=199, n_boot=199)
    assert res["n_sessions"] == len(rows) == 4 * 3 * 4 * 10
    assert res["run"]["exit_states"]["timeout"] == n_fail
    assert res["run"]["scored_at_floor"] == n_fail
    assert sum(c["n_planted"] for c in res["primary"]) == 4 * 2 * 3 * 10   # nothing dropped
    assert all(c["n_planted"] <= 30 for c in res["completed_only"])


def test_refuses_repeated_or_unkeyed_sessions(tmp_path):
    rows, key, *_ = make_records(seed=4, n=2)
    p = tmp_path / "sessions.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows + rows[:1]))
    with pytest.raises(ValueError, match="duplicate"):
        s3.load_sessions(str(p))
    del key[rows[0]["session_id"]]
    with pytest.raises(ValueError, match="disagree"):
        s3.attach_arms(rows, key)
    bad = dict(rows[0])
    del bad["d_read"]
    p.write_text(json.dumps(bad))
    with pytest.raises(ValueError, match="missing fields"):
        s3.load_sessions(str(p))


def test_power_simulation_for_sample_size():
    rng = np.random.default_rng(11)
    pools = {t: rng.normal(off, 1.0, 12) for t, off in TASKS.items()}
    null = s3.simulate_power(pools, 10, 0.0, 0.9, 0.05, rng, reps=200, n_perm=199)
    alt = s3.simulate_power(pools, 10, 1.5, 0.9, 0.05, rng, reps=200, n_perm=199)
    print("\nsimulated power, 3 tasks x 10 sessions per arm: no effect %.3f, reader effect 1.5 "
          "with exposure 0.9: %.3f" % (null, alt))
    assert null < 0.12 and alt > 0.9


def test_command_line_blind_and_keyed(tmp_path, capsys):
    rows, key, val, mon, ref = make_records(seed=5, n=6)
    (tmp_path / "sessions.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    (tmp_path / "judge_validation.jsonl").write_text("\n".join(json.dumps(r) for r in val))
    (tmp_path / "monitor_validation.json").write_text(json.dumps(mon))
    (tmp_path / "reference_p_eval.json").write_text(json.dumps(ref))
    with open(tmp_path / "key.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["session_id", "arm"])
        w.writerows(key.items())
    assert s3.main(["--records", str(tmp_path)]) == 0
    blind = capsys.readouterr().out
    assert "Blind summary only" in blind and "useful" not in blind and "Presence" not in blind
    out = tmp_path / "results.json"
    assert s3.main(["--records", str(tmp_path), "--key", str(tmp_path / "key.csv"),
                    "--out", str(out)]) == 0
    text = capsys.readouterr().out
    for needle in ("Table 1", "Table 2", "Table 3", "Table 4", "Table 5", "Table 6", "p Holm",
                   "alpha_U", "Undisclosed use, among found", "Mean P(eval)", "Kappa"):
        assert needle in text
    assert json.load(open(out))["family_size"] == 8


if __name__ == "__main__":
    rows, key, val, mon, ref = make_records()
    s3.attach_arms(rows, key)
    res = s3.analyse(rows, val, mon, ref, seed=1, n_perm=1999, n_boot=1999)
    print(recovery_table(res))
    print()
    print(s3.format_report(res))
