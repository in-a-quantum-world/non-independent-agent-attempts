import itertools

import numpy as np
import pytest

from fieldaudit import permtests, validity
from fieldaudit.run import analyse
from fieldaudit.table import Attempt, index_by_time, sequences


def replay(p, r, n, rng):
    """Replay model of docs/statistics.md section 3, one task."""
    x, seen = [], False
    for _ in range(n):
        ok = rng.random() < p or (seen and rng.random() < r)
        x.append(int(ok))
        seen = seen or ok
    return x


def synthetic(T, n, r, seed):
    rng = np.random.default_rng(seed)
    return [replay(p, r, n, rng) for p in rng.beta(2, 4, size=T)]


def test_statistics_by_hand():
    # one task, 0 1 0 1: weights -1.5 -0.5 0.5 1.5 give S = 1.0; one fail after the first pass
    S, F = permtests.observed([[0, 1, 0, 1]])
    assert S == pytest.approx(1.0) and F == 1
    # a second task 1 0 0 adds S = -1 and F = 2
    S, F = permtests.observed([[0, 1, 0, 1], [1, 0, 0]])
    assert S == pytest.approx(0.0) and F == 3


def test_matches_reference_statistics():
    # same numbers as stats() in analysis/verify_statistics.py on a rectangular array
    rng = np.random.default_rng(1)
    X = (rng.random((30, 6)) < 0.4).astype(np.int64)
    w = np.arange(6) - 2.5
    S_ref = (X * w).sum()
    F_ref = (np.maximum.accumulate(X, axis=-1) - X).sum()
    S, F = permtests.observed(list(X))
    assert S == pytest.approx(S_ref) and F == F_ref


def test_p_values_close_to_exact_enumeration():
    seqs = [[0, 0, 1, 1], [0, 1, 1], [1, 0, 1, 0, 1]]
    S0, F0 = permtests.observed(seqs)
    perms = [set(itertools.permutations(s)) for s in seqs]
    # every distinct arrangement of a task's outcomes is equally likely under shuffling
    ge = le = tot = 0
    for combo in itertools.product(*perms):
        S, F = permtests.observed(combo)
        ge += S >= S0 - 1e-9
        le += F <= F0
        tot += 1
    res = permtests.perm_test(seqs, B=19999, seed=3)
    assert res["p_trend"] == pytest.approx(ge / tot, abs=0.02)
    assert res["p_after_first"] == pytest.approx(le / tot, abs=0.02)


def test_known_carryover_is_detected():
    res = permtests.perm_test(synthetic(T=120, n=6, r=0.8, seed=11), B=9999, seed=5)
    assert res["p_trend"] < 0.01
    assert res["p_after_first"] < 0.01
    assert res["F"] < res["F_null_mean"] and res["S"] > res["S_null_mean"]


def test_no_carryover_is_not_rejected_too_often():
    # 200 independent datasets with widely varying task difficulty: rejection rate near 5%
    rej = np.zeros(2)
    for k in range(200):
        res = permtests.perm_test(synthetic(T=40, n=5, r=0.0, seed=1000 + k), B=499, seed=k)
        rej += (res["p_trend"] <= 0.05, res["p_after_first"] <= 0.05)
    rate = rej / 200
    assert (rate < 0.11).all(), rate


def test_deterministic_and_uninformative_tasks_ignored():
    seqs = synthetic(T=30, n=5, r=0.3, seed=4)
    a = permtests.perm_test(seqs, B=999, seed=9)
    b = permtests.perm_test(seqs + [[1, 1, 1], [0, 0, 0, 0]], B=999, seed=9)
    assert a["p_trend"] == b["p_trend"] and a["p_after_first"] == b["p_after_first"]
    assert b["n_tasks"] == a["n_tasks"] + 2 and b["n_informative"] == a["n_informative"]


def test_no_informative_task_gives_no_p_value():
    res = permtests.perm_test([[1, 1], [0, 0, 0]])
    assert res["p_trend"] is None and res["p_after_first"] is None and res["n_informative"] == 0


def test_holm():
    assert permtests.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert permtests.holm([0.5, 0.9]) == pytest.approx([1.0, 1.0])
    assert permtests.holm([]) == []


def test_rate_by_position_ragged():
    assert permtests.rate_by_position([[1, 0], [1, 1, 0]]) == [(2, 2, 1.0), (1, 2, 0.5), (0, 1, 0.0)]


def test_retry_until_success_is_declared_invalid():
    seqs = [[0, 0, 1], [1], [0, 1], [0, 0, 0, 0], [0, 0, 0, 1]]
    check = validity.order_checks(seqs)
    assert check["retry_until_success_signature"] and not check["valid"]
    rows = [Attempt("s", "a", str(t), i, None, v) for t, s in enumerate(seqs) for i, v in enumerate(s)]
    results, n_tests = analyse(rows, B=99)
    assert n_tests == 0 and results[0]["p_trend"] is None and results[0]["p_after_first"] is None


def test_fixed_length_design_is_valid():
    assert validity.order_checks(synthetic(T=40, n=5, r=0.0, seed=8))["valid"]
    assert not validity.order_checks([[1], [0], [1]])["valid"]


def test_table_ordering_and_runner_holm():
    recs = [("s", "a", "t1", 30.0, 1), ("s", "a", "t1", 10.0, 0), ("s", "a", "t1", 20.0, 0),
            ("s", "a", "t2", 5.0, 1), ("s", "a", "t2", 5.0, 0)]
    rows, ties = index_by_time(recs)
    assert ties == 1
    seqs = sequences(rows)[("s", "a")]
    assert seqs["t1"].tolist() == [0, 0, 1] and seqs["t2"].tolist() == [1, 0]
    rows = []
    for agent, r in (("carry", 0.8), ("clean", 0.0)):
        for t, s in enumerate(synthetic(T=100, n=6, r=r, seed=21)):
            rows += [Attempt("s", agent, str(t), i, None, v) for i, v in enumerate(s)]
    results, n_tests = analyse(rows, B=9999)
    by = {r["agent"]: r for r in results}
    assert n_tests == 4
    assert by["carry"]["p_trend_holm"] < 0.05 and by["carry"]["p_after_first_holm"] < 0.05
    assert by["clean"]["p_trend_holm"] > 0.05 and by["clean"]["p_after_first_holm"] > 0.05
    for r in results:
        assert r["p_trend_holm"] >= r["p_trend"]


def test_duplicate_attempt_index_rejected():
    with pytest.raises(ValueError):
        sequences([Attempt("s", "a", "t", 0, None, 1), Attempt("s", "a", "t", 0, None, 0)])


def adaptive(T, m, extra, seed):
    """Independent attempts, but a task whose first m attempts all failed gets
    `extra` more. No carryover anywhere."""
    rng = np.random.default_rng(seed)
    out = []
    for p in rng.beta(2, 4, size=T):
        x = (rng.random(m) < p).astype(int).tolist()
        if not any(x):
            x += (rng.random(extra) < p).astype(int).tolist()
        out.append(x)
    return out


def test_truncate_to_mode():
    seqs, d = validity.truncate_to_mode([[0, 0, 1, 1], [1, 0], [0, 1], [1]])
    assert [x.tolist() for x in seqs] == [[0, 0], [1, 0], [0, 1], [1]]
    assert d["modal_attempts"] == 2 and d["tasks_with_extra_attempts"] == 1
    assert d["attempts_dropped"] == 2 and d["tasks_with_fewer_attempts"] == 1
    assert d["first_m_pass_rate_tasks_with_extra"] == 0.0
    assert d["first_m_pass_rate_tasks_with_exactly_m"] == 0.5


def test_extra_attempts_after_failure_mislead_the_full_test_but_not_the_truncated_one():
    full = np.zeros(2)
    cut = np.zeros(2)
    for k in range(100):
        seqs = adaptive(T=60, m=4, extra=6, seed=500 + k)
        a = permtests.perm_test(seqs, B=299, seed=k)
        b = permtests.perm_test(validity.truncate_to_mode(seqs)[0], B=299, seed=k)
        full += (a["p_trend"] <= 0.05, a["p_after_first"] <= 0.05)
        cut += (b["p_trend"] <= 0.05, b["p_after_first"] <= 0.05)
    assert full[0] / 100 > 0.5, full   # the trend test on full sequences rejects without any carryover
    assert (cut / 100 < 0.12).all(), cut
