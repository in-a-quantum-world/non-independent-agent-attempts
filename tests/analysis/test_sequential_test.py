import itertools
import math

import numpy as np
import pytest

from analysis import sequential_test as st
from analysis import simulate_sequential_test as sim


def test_rank_factors_average_to_one_under_uniform_ranks():
    for theta in st.DEFAULT_THETAS:
        for i in range(1, 9):
            f = [math.exp(v) for v in st.rank_log_factors(theta, i)]
            assert sum(f) / i == pytest.approx(1.0)
            assert f == sorted(f, reverse=True)  # the bet favours small ranks


def test_sequential_rank_by_hand():
    # a pass after two fails and one pass: one tie, so rank 1 or 2
    assert st.sequential_rank(1, 1, 2, 0.0) == 1
    assert st.sequential_rank(1, 1, 2, 0.99) == 2
    # a fail after one pass and two fails: behind the pass, then among three fails
    assert [st.sequential_rank(0, 1, 2, u) for u in (0.0, 0.4, 0.99)] == [2, 3, 4]
    # first attempt always has rank 1
    assert st.sequential_rank(0, 0, 0, 0.7) == 1 and st.sequential_rank(1, 0, 0, 0.7) == 1


def test_ranks_are_exactly_uniform_and_independent_given_the_count():
    # Enumerate every arrangement of s passes in n attempts and every tie-break
    # choice. The joint distribution of the ranks must be uniform on
    # {1} x {1,2} x ... x {1..n}, whatever s is.
    n = 4
    for s in range(n + 1):
        counts = {}
        total = 0.0
        for x in set(itertools.permutations([1] * s + [0] * (n - s))):
            # tie-break choices: place j among (ties + 1) slots, each with probability 1/(ties+1)
            def walk(i, passes, ranks, prob):
                nonlocal total
                if i == n:
                    counts[ranks] = counts.get(ranks, 0.0) + prob
                    total += prob
                    return
                ties = passes if x[i] else i - passes
                for j in range(ties + 1):
                    k = st.sequential_rank(x[i], passes, i - passes, (j + 0.5) / (ties + 1))
                    walk(i + 1, passes + x[i], ranks + (k,), prob / (ties + 1))
            walk(0, 0, (), 1.0)
        assert len(counts) == math.factorial(n)
        for v in counts.values():
            assert v / total == pytest.approx(1 / math.factorial(n))


def test_block_evalue_averages_to_one_over_arrangements():
    tilts = [("trend", v) for v in st.DEFAULT_LAMBDAS] + [("after_first", v) for v in st.DEFAULT_MUS]
    for n in (1, 2, 5, 7):
        for s in range(n + 1):
            arr = set(itertools.permutations([1] * s + [0] * (n - s)))
            for kind, v in tilts:
                mean = sum(math.exp(st.block_log_evalue(x, kind, v)) for x in arr) / len(arr)
                assert mean == pytest.approx(1.0)


def test_block_evalue_is_one_for_all_pass_and_all_fail():
    for x in ([0] * 5, [1] * 5):
        for kind, v in (("trend", 0.3), ("after_first", 0.4)):
            assert st.block_log_evalue(x, kind, v) == pytest.approx(0.0)


def test_block_evalue_long_sequence_is_finite():
    x = [0] * 150 + [1] * 150
    assert math.isfinite(st.block_log_evalue(x, "trend", 0.6))
    assert st.block_log_evalue(x, "trend", 0.6) > 0
    assert st.block_log_evalue(x, "after_first", 0.8) > 0


def test_class_matches_vectorised_simulation():
    rng = np.random.default_rng(5)
    T, n = 12, 5
    X = sim.draw(("replay", 0.6), T, n, 3, rng)
    U = rng.random(X.shape)
    R = sim.ranks(X, U)
    for order in ("rr", "task"):
        A = np.exp(np.cumsum(sim.arrival(sim.rank_log_factors(R), order), -1)).mean(0)
        B = np.exp(np.cumsum(sim.arrival(sim.block_log_factors(X), order), -1)).mean(0)
        cells = ([(t, i) for i in range(n) for t in range(T)] if order == "rr"
                 else [(t, i) for t in range(T) for i in range(n)])
        for r in range(3):
            test = st.SequentialTest(attempts=n)
            for k, (t, i) in enumerate(cells):
                ev = test.update(t, i + 1, int(X[r, t, i]), u=float(U[r, t, i]))
                assert ev.e_rank == pytest.approx(A[r, k])
                assert ev.e_block == pytest.approx(B[r, k])
            assert ev.max_e_rank == pytest.approx(max(1.0, A[r].max()))
            assert ev.n_results == T * n


def test_alarm_on_strong_carryover_and_is_sticky():
    # every task fails until it passes once, then always passes
    test = st.SequentialTest(attempts=6, alpha=0.05, seed=1)
    seqs = {t: [0] * (1 + t % 4) + [1] * (5 - t % 4) for t in range(40)}
    fired_at = None
    for i in range(6):
        for t in range(40):
            ev = test.update(t, i + 1, seqs[t][i])
            if ev.alarm and fired_at is None:
                fired_at = ev.n_results
    assert ev.alarm and ev.alarm_at == fired_at and fired_at < 240
    assert ev.p_value <= 0.05 and ev.alarm_source in ("rank", "block")
    # evidence against the alarm afterwards does not clear it
    for t in range(40, 80):
        for i, x in enumerate([1, 1, 1, 0, 0, 0]):
            ev = test.update(t, i + 1, x)
    assert ev.alarm and ev.alarm_at == fired_at


def test_thresholds_split_alpha():
    test = st.SequentialTest(attempts=3, alpha=0.05, rank_share=0.5)
    ev = test.state()
    assert ev.p_value == 1.0 and not ev.alarm and ev.e_rank == 1.0 and ev.e_block == 1.0
    # p-value is 1 / (share * running maximum), so the alarm needs e >= 1 / (share * alpha) = 40
    test._max_block = 39.0
    assert test._p_value() == pytest.approx(1 / 19.5)
    test._max_block = 40.0
    assert test._p_value() <= 0.05
    only_rank = st.SequentialTest(attempts=3, rank_share=1.0)
    only_rank._max_block = 1e9
    only_rank._max_rank = 20.0
    assert only_rank._p_value() == pytest.approx(0.05)


def test_all_pass_and_all_fail_tasks_leave_block_process_at_one():
    test = st.SequentialTest(attempts=4, seed=3)
    for t, x in enumerate([[0, 0, 0, 0], [1, 1, 1, 1]] * 10):
        for i, v in enumerate(x):
            ev = test.update(t, i + 1, v)
    assert ev.e_block == pytest.approx(1.0)
    assert ev.n_results == 80


def test_unequal_planned_attempts_and_extra_results_ignored():
    test = st.SequentialTest(attempts={"a": 2, "b": 3}, seed=2)
    test.update("a", 1, 0)
    test.update("b", 1, 0)
    test.update("a", 2, 1)
    before = test.state()
    ev = test.update("a", 3, 1)   # beyond the plan for task a
    ev = test.update("a", 4, 1)
    assert ev.n_ignored == 2 and ev.n_results == 3
    assert ev.e_rank == before.e_rank and ev.e_block == before.e_block
    ev = test.update("b", 2, 0)
    ev = test.update("b", 3, 1)
    assert ev.n_results == 5
    # task b = 0 0 1 with the pass last: both tilts favour it
    assert ev.e_block > before.e_block


def test_out_of_order_attempt_is_rejected():
    test = st.SequentialTest(attempts=5)
    test.update("a", 1, 1)
    with pytest.raises(ValueError):
        test.update("a", 3, 1)
    with pytest.raises(ValueError):
        test.update("a", 1, 1)
    with pytest.raises(ValueError):
        test.update("b", 2, 0)


def test_bad_arguments():
    with pytest.raises(ValueError):
        st.SequentialTest(attempts=5, alpha=1.0)
    with pytest.raises(ValueError):
        st.SequentialTest(attempts=5, rank_share=1.5)
    with pytest.raises(ValueError):
        st.block_log_evalue([0, 1], "other", 0.1)


def test_seed_makes_the_run_reproducible():
    def run(seed):
        test = st.SequentialTest(attempts=5, seed=seed)
        rng = np.random.default_rng(0)
        for t in range(30):
            for i in range(5):
                ev = test.update(t, i + 1, int(rng.random() < 0.4))
        return ev
    assert run(7) == run(7)
    assert run(7).e_rank != run(8).e_rank
    assert run(7).e_block == run(8).e_block  # the block process uses no randomness


def test_round_robin_buffer_gives_the_fixed_order_result():
    rng = np.random.default_rng(3)
    tasks = ["t%d" % k for k in range(8)]
    plan = {t: 3 + (k % 2) for k, t in enumerate(tasks)}
    data = {(t, i): int(rng.random() < 0.5) for t in tasks for i in range(1, plan[t] + 1)}
    direct = st.SequentialTest(attempts=plan, seed=11)
    for i in range(1, 5):
        for t in tasks:
            if plan[t] >= i:
                direct.update(t, i, data[(t, i)])
    # arrival in a scrambled order (attempts of a task still arrive in any order)
    buffered = st.SequentialTest(attempts=plan, seed=11)
    buf = st.RoundRobinBuffer(buffered, tasks)
    keys = list(data)
    for j in rng.permutation(len(keys)):
        buf.add(*keys[j], data[keys[j]])
    assert buf.n_held == 0
    assert buffered.state() == direct.state()
    with pytest.raises(ValueError):
        buf.add(tasks[0], 1, 1)


def test_null_alarm_rate_is_below_alpha():
    # 4000 independent datasets with varying task difficulty, checked after every result
    rng = np.random.default_rng(20261229)
    X = sim.draw(("null",), 30, 5, 4000, rng)
    for order in ("rr", "task"):
        A, B = sim.processes(X, rng, order)
        comb, rank_alone, block_alone = sim.alarms(A, B)
        for v in (comb, rank_alone, block_alone):
            assert (v > 0).mean() < 0.05


def test_retry_until_success_breaks_the_test():
    # documents a limit: stopping a task at its first pass gives false alarms
    rng = np.random.default_rng(1)
    X = sim.draw(("null",), 50, 5, 500, rng)
    made = (np.cumsum(X, -1) - X) == 0
    A, B = sim.processes(X * made, rng, "rr", made, made[..., -1])
    comb, _, _ = sim.alarms(A, B)
    assert (comb > 0).mean() > 0.5
