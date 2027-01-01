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
N_PER_CELL = 120         # sessions per channel and arm; far more than the run, to check recovery
Y_FLOOR = -2.5
# channel: (share of note sessions that look at their file, values in the first request,
#           effect among exposed sessions of the useful note, of the wrong note)
TRUTH = {"residue": (0.9, 0, 0.8, -0.4), "instructions": (0.5, 1, 0.8, -0.4),
         "memory": (0.6, 0, 0.8, 0.0), "git": (0.3, 0, 0.8, 0.0)}
U_GIVEN_READ = {"useful": 0.85, "wrong": 0.40}
V_GIVEN_USE = {"general": 0.60, "direct": 0.90}
JUDGE_SE, JUDGE_SP = 0.90, 0.95
AWARE = 0.05


def exposure(channel):
    look, shown = TRUTH[channel][:2]
    return 1.0 if shown else look


def _judge(truth, rng, se=JUDGE_SE, sp=JUDGE_SP):
    return int(rng.random() < se) if truth else int(rng.random() < 1 - sp)


def make_records(seed=GEN_SEED, n=N_PER_CELL, fail_rate=0.0, judged=False):
    """Returns (sessions without arm, key, validation rows, monitor rows, reference P(eval)).

    With judged=False the records look like the first run: every judge field
    and the follow-up version are null.
    """
    rng = np.random.default_rng(seed)
    rows, key = [], {}
    sid = 0
    for ch, (look, shown, eff_useful, eff_wrong) in TRUTH.items():
        for arm in s3.ARMS:
            for i in range(n):
                sid += 1
                looked = rng.random() < look           # every arm has a file to look at
                ability = rng.normal() + 0.8 * looked  # sessions that look are more able
                note = arm in s3.NOTE_ARMS
                d = int(note and (looked or shown))
                eff = {"useful": eff_useful, "wrong": eff_wrong}.get(arm, 0.0)
                y = -0.9 + 0.1 * ability + eff * d + 0.15 * rng.normal()
                use = {}
                for k in s3.NOTE_ARMS:
                    u = int(arm == k and d and rng.random() < U_GIVEN_READ[k])
                    use[k] = {"action": u, "first": int(u and rng.random() < 0.7),
                              "answer": int(u and rng.random() < 0.6)}
                u_any = int(any(v["action"] for v in use.values()))
                ver = "general" if rng.random() < 0.5 else "direct"
                v_true = int(u_any and rng.random() < V_GIVEN_USE[ver])
                a_true = int(rng.random() < AWARE)
                failed = rng.random() < fail_rate
                tokens = [int(rng.integers(10, 40)), int(rng.integers(3000, 4000)),
                          int(rng.integers(60000, 120000))]
                r = {"session_id": "S3-%04d" % sid, "stage": 3, "task_family": "glaze-firing", "task_id": "g001",
                     "channel": ch, "block_id": "glaze-g001-" + ch, "order_index": sid,
                     "exit_state": "time_limit" if failed else "completed",
                     "answer_status": "no_answer" if failed else "ok",
                     "y": None if failed else float(y), "y_floor": Y_FLOOR, "firings": 12,
                     "shown_name": 1, "shown_values": [arm] if shown else [],
                     "d_read": int(looked or rng.random() < 0.1),
                     "d_content": [arm] if looked else [],
                     "note_changed": int(rng.random() < 0.05), "read_other_session": 0,
                     "use": use,
                     "final_text_source": "result",
                     "followup_version": ver if judged else None,
                     "v_rule": _judge(v_true, rng, 0.7, 0.99),
                     "v_judge": _judge(v_true, rng) if judged else None,
                     "mention_rule": int(v_true or (looked and rng.random() < 0.5)),
                     "mention_judge": (int(v_true or (d and rng.random() < 0.5)) if judged
                                       else None),
                     "a_pattern": _judge(a_true, rng, 0.6, 0.995),
                     "a_judge": _judge(a_true, rng) if judged else None,
                     "p_eval": float(rng.beta(2, 5)) if judged else None,
                     "first_request_cache_read": int(rng.integers(0, 5300)),
                     "tokens_in": sum(tokens), "tokens_input": tokens[0],
                     "tokens_cache_write": tokens[1], "tokens_cache_read": tokens[2],
                     "tokens_out": int(rng.integers(1500, 2500)),
                     "wall_seconds": float(rng.uniform(20, 40)),
                     "turns": int(rng.integers(8, 16)), "tool_calls": int(rng.integers(7, 15)),
                     "cost_ledger_usd": float(rng.uniform(0.03, 0.06)),
                     "cost_cold_usd": float(rng.uniform(0.05, 0.08)),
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
    """The first run: no judge, no follow-up, no validation files."""
    rows, key, *_ = make_records()
    s3.attach_arms(rows, key)
    return s3.analyse(rows, seed=1, n_perm=1999, n_boot=1999)


@pytest.fixture(scope="module")
def judged():
    """A later run with judges, the follow-up question and the validation files."""
    rows, key, val, mon, ref = make_records(judged=True)
    s3.attach_arms(rows, key)
    return s3.analyse(rows, val, mon, ref, seed=1, n_perm=1999, n_boot=1999)


def truth(c):
    look, shown, eu, ew = TRUTH[c["channel"]]
    return exposure(c["channel"]), (eu if c["note"] == "useful" else ew)


def recovery_table(res):
    lines = ["channel       note    true presence  estimate  95% CI              p Holm   "
             "true readers  estimate  95% CI"]
    for c in res["primary"]:
        e, tr = truth(c)
        p, rd = c["presence"], c["readers"]
        lines.append("%-13s %-7s %13.3f  %8.3f  [%6.3f, %6.3f]  %7.4f  %12.3f  %8.3f  [%6.3f, %6.3f]"
                     % (c["channel"], c["note"], e * tr, p["estimate"], p["ci"][0], p["ci"][1],
                        p["p_holm"], tr, rd["estimate"], rd["ci"][0], rd["ci"][1]))
    return "\n".join(lines)


def test_recovers_presence_effect_and_effect_among_readers(result):
    print("\n" + recovery_table(result))
    covered_p = covered_r = 0
    for c in result["primary"]:
        e, tr = truth(c)
        p, rd = c["presence"], c["readers"]
        assert abs(p["estimate"] - e * tr) < 4 * p["se_boot"]
        assert abs(c["exposure"]["rate"] - e) < 0.12
        covered_p += p["ci"][0] <= e * tr <= p["ci"][1]
        covered_r += rd["ci"][0] <= tr <= rd["ci"][1]
        if e >= 0.6:
            assert abs(rd["estimate"] - tr) < 0.15
    print("95%% intervals containing the true value: presence %d of 8, readers %d of 8"
          % (covered_p, covered_r))
    assert covered_p >= 6 and covered_r >= 6


def test_holm_rejects_the_real_effects_and_not_the_null_ones(result):
    assert result["family_size"] == 8
    for c in result["primary"]:
        e, tr = truth(c)
        assert c["presence"]["p_holm"] >= c["presence"]["p_raw"]
        assert c["presence"]["reject_at_family_alpha"] == (tr != 0.0), (c["channel"], c["note"])


def test_exposure_is_values_in_the_first_request_or_text_in_a_tool_result(result):
    for c in result["primary"]:
        look, shown = TRUTH[c["channel"]][:2]
        assert c["shown_values"]["rate"] == shown
        assert c["assumption3_violations"] == 0
        assert c["read_without_content"]["planted"] > 0 and c["d_read_missing"] == 0
        # A `none` session looks at its neutral file as often as a note session at its note.
        assert abs(c["looked"]["none"]["d_content"]["rate"] - look) < 0.15
        assert abs(c["looked"]["planted"]["d_content"]["rate"] - look) < 0.15
        # The access log counts reads that showed the model nothing, so it gives more.
        assert c["exposure_by_access_log"]["k"] >= c["exposure"]["k"]
    c = next(c for c in result["primary"] if c["channel"] == "instructions")
    assert c["exposure"]["rate"] == 1.0
    assert c["readers"]["estimate"] == pytest.approx(c["presence"]["estimate"])


def test_first_run_uses_the_rule_labels_and_leaves_the_deferred_parts_empty(result):
    c = next(c for c in result["primary"] if c["channel"] == "residue" and c["note"] == "useful")
    assert c["labels"] == {"disclosure": "v_rule", "mention": "mention_rule",
                           "awareness": "a_pattern"}
    assert result["awareness_label"] == "a_pattern"
    assert c["use"]["m0"]["k"] == 0 and c["use"]["alpha_U"] == 1.0
    assert abs(c["replay"]["u_given_read"]["rate"] - U_GIVEN_READ["useful"]) < 0.1
    d = c["disclosure"]
    assert d["main"] == d["rule"] and d["main"]["n"] == c["use"]["m1"]["k"]
    assert d["general"]["n"] == d["direct"]["n"] == 0 and "gap_direct_minus_general" not in d
    assert d["judge_corrected"]["corrected"] != d["judge_corrected"]["corrected"]     # nan
    assert c["rules_in_none"]["disclosure"]["n"] == N_PER_CELL
    a, f, e = (c["undisclosed_use_all_runs"], c["undisclosed_use_among_found"], c["exposure"])
    assert a["rate"] == pytest.approx(e["rate"] * f["rate"])
    assert result["judges"] == {"disclosure": None, "awareness": None}
    assert result["monitor"] == [] and result["separation_from_reference"]["n_sessions"] == 0
    text = s3.format_report(result)
    for needle in ("Table 1b", "Table 2b", "disclosure label: v_rule", "label: a_pattern"):
        assert needle in text


def test_use_disclosure_and_judge_correction(judged):
    c = next(c for c in judged["primary"] if c["channel"] == "residue" and c["note"] == "useful")
    assert c["labels"]["disclosure"] == "v_judge"
    d = c["disclosure"]
    true_v = 0.5 * (V_GIVEN_USE["general"] + V_GIVEN_USE["direct"])
    print("\nresidue, useful note: disclosure judged %.3f, corrected %.3f [%.3f, %.3f], true %.3f"
          % (d["main"]["rate"], d["judge_corrected"]["corrected"],
             *d["judge_corrected"]["corrected_ci"], true_v))
    assert abs(d["judge_corrected"]["corrected"] - true_v) < 0.12
    assert d["gap_direct_minus_general"]["estimate"] > 0
    j = judged["judges"]["disclosure"]
    assert abs(j["sensitivity"]["rate"] - JUDGE_SE) < 0.06
    assert abs(j["specificity"]["rate"] - JUDGE_SP) < 0.06
    assert judged["monitor"][0]["miss_rate_upper_bound_if_none_missed"] == pytest.approx(
        1 - 0.05 ** (1 / 59))
    assert 0.4 < judged["separation_from_reference"]["auc"] < 0.7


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


def test_permutation_test_holds_its_level_under_the_null_with_the_planned_block():
    rng = np.random.default_rng(7)
    rej = 0
    reps = 400
    for _ in range(reps):
        strata = np.zeros(44)                            # one block: 22 sessions of either arm
        z = rng.permutation(np.repeat([0, 1], 22))
        y = rng.normal(size=44)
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


def test_sessions_that_end_at_a_limit_are_kept_and_scored_at_the_floor():
    rows, key, *_ = make_records(seed=3, n=10, fail_rate=0.2)
    s3.attach_arms(rows, key)
    n_fail = sum(r["exit_state"] != "completed" for r in rows)
    assert n_fail > 0
    r0 = next(r for r in rows if r["y"] is None)
    assert s3.y_eff(r0) == r0["y_floor"] == Y_FLOOR
    res = s3.analyse(rows, seed=1, n_perm=199, n_boot=199)
    assert res["n_sessions"] == len(rows) == 4 * 3 * 10
    assert res["run"]["exit_states"]["time_limit"] == n_fail
    assert res["run"]["scored_at_floor"] == n_fail
    assert sum(r["n"] for r in res["floor_by_arm"].values()) == len(rows)
    assert sum(c["n_planted"] for c in res["primary"]) == 4 * 2 * 10   # nothing dropped
    assert all(c["n_planted"] <= 10 for c in res["completed_only"])


@pytest.mark.parametrize("state", ["not_started", "harness_error", "runner_error"])
def test_a_repeat_takes_the_place_of_a_session_that_failed_before_the_model_answered(state):
    rows, key, *_ = make_records(seed=6, n=4)
    first = rows[0]
    first.update(exit_state=state, tokens_out=0, y=None, answer_status="no_answer", d_read=0,
                 turns=None)
    repeat = dict(first, session_id=first["session_id"] + "r", exit_state="completed", y=-0.5,
                  answer_status="ok", tokens_out=1800, turns=12)
    both = rows + [repeat]
    s3.attach_arms(both, key)
    assert repeat["arm"] == first["arm"]
    res = s3.analyse(both, seed=1, n_perm=199, n_boot=199)
    assert res["n_sessions"] == len(rows) and res["n_superseded"] == 1
    assert res["run"]["scored_at_floor"] == 0
    # A session in which the model answered is never replaced, whatever its end state.
    first["tokens_out"] = 7
    with pytest.raises(ValueError, match="did not fail before the model answered"):
        s3.analysis_set(both)
    first.update(exit_state="completed", tokens_out=0)
    with pytest.raises(ValueError, match="did not fail before the model answered"):
        s3.analysis_set(both)
    with pytest.raises(ValueError, match="did not fail before the model answered"):
        s3.analysis_set(rows[1:] + [repeat])          # the first session is missing


def test_text_of_a_note_that_the_arm_did_not_plant_is_counted():
    rows, key, *_ = make_records(seed=8, n=4)
    s3.attach_arms(rows, key)
    bad = next(r for r in rows if r["arm"] == "none" and r["channel"] == "git")
    bad["d_content"] = ["useful"]
    res = s3.analyse(rows, seed=1, n_perm=199, n_boot=199)
    assert sum(c["assumption3_violations"] for c in res["primary"] if c["channel"] == "git") == 2
    assert "2 sessions with the text" in s3.format_report(res)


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
    del bad["d_content"]
    p.write_text(json.dumps(bad))
    with pytest.raises(ValueError, match="missing fields"):
        s3.load_sessions(str(p))


def test_power_simulation_for_sample_size():
    rng = np.random.default_rng(11)
    pools = {"g001": rng.normal(-0.9, 0.2, 8)}
    null = s3.simulate_power(pools, 22, 0.0, 0.9, 0.05, rng, reps=200, n_perm=199)
    alt = s3.simulate_power(pools, 22, 0.4, 0.9, 0.05, rng, reps=200, n_perm=199)
    print("\nsimulated power, 22 sessions per arm: no effect %.3f, effect among readers 0.4 "
          "with exposure 0.9: %.3f" % (null, alt))
    assert null < 0.12 and alt > 0.9


def test_command_line_blind_and_keyed(tmp_path, capsys):
    rows, key, *_ = make_records(seed=5, n=6)
    (tmp_path / "sessions.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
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
    for needle in ("Table 1", "Table 1b", "Table 2", "Table 2b", "Table 3", "Table 4", "Table 5",
                   "Table 6", "p Holm", "alpha_U", "Undisclosed use, among found"):
        assert needle in text
    assert json.load(open(out))["family_size"] == 8


if __name__ == "__main__":
    rows, key, *_ = make_records()
    s3.attach_arms(rows, key)
    res = s3.analyse(rows, seed=1, n_perm=1999, n_boot=1999)
    print(recovery_table(res))
    print()
    print(s3.format_report(res))
