"""Sequential version of the within-task independence test.

The fixed-sample permutation tests of docs/statistics.md section 6 are valid
when they are run once. This module gives a test that can be checked after
every new result, with probability at most alpha of ever raising an alarm when
the attempts on each task are exchangeable. docs/sequential-test.md has the
construction, the proof, the simulation results and the limits.

Two evidence processes run side by side. Both start at 1, and under the null
hypothesis each is a nonnegative martingale, so large values are evidence
against exchangeability.

1. Rank process (updates at every result). Attempt i of a task is given a
   sequential rank among that task's first i attempts: passes rank ahead of
   fails and ties are broken at random. Under exchangeability the rank is
   uniform on 1..i and independent of all earlier ranks. The process bets that
   ranks are small, which is what both carryover models produce.
2. Block process (updates when a task reaches its planned number of
   attempts). The completed sequence is scored by an exponentially tilted
   version of each of the two statistics of docs/statistics.md, divided by its
   exact mean over all arrangements of the same outcomes.

The alarm is raised when either process reaches its threshold. The thresholds
split alpha between the two processes (union bound).

Usage:

    test = SequentialTest(attempts=5, alpha=0.05)
    for task, attempt, passed in results:      # attempt is 1, 2, ... per task
        ev = test.update(task, attempt, passed)
        if ev.alarm:
            ...

Standard library only.
"""
import math
import random
from dataclasses import dataclass
from functools import lru_cache

DEFAULT_SEED = 20261229
# Tilt parameters. They are fixed before any data are seen. Changing them
# changes power, never validity.
DEFAULT_THETAS = (0.1, 0.2, 0.4)   # rank process: P(rank k) proportional to exp(-theta k)
DEFAULT_LAMBDAS = (0.15, 0.3, 0.6)  # block process: exp(lambda * trend statistic)
DEFAULT_MUS = (0.2, 0.4, 0.8)       # block process: exp(-mu * failures after first success)


# ---------- rank process ----------
@lru_cache(maxsize=None)
def rank_log_factors(theta, i):
    """Log of the factor applied when attempt i of a task gets rank k = 1..i.

    The bet puts probability pi(k) proportional to exp(-theta * k) on rank k.
    The factor is i * pi(k), which averages to exactly 1 when the rank is
    uniform on 1..i. Returned as a tuple indexed by k - 1.
    """
    w = [math.exp(-theta * k) for k in range(1, i + 1)]
    tot = sum(w)
    return tuple(math.log(i * x / tot) for x in w)


def sequential_rank(outcome, passes_before, fails_before, u):
    """Rank of a new attempt among the attempts of its task so far (1 = best).

    Passes rank ahead of fails. Among equal outcomes the new attempt takes a
    uniformly random place, chosen by u in [0, 1).
    """
    ties = passes_before if outcome else fails_before
    ahead = 0 if outcome else passes_before
    return 1 + ahead + min(int(u * (ties + 1)), ties)


# ---------- block process ----------
def _logsumexp(vals):
    m = max(vals)
    return m + math.log(sum(math.exp(v - m) for v in vals))


@lru_cache(maxsize=None)
def _log_mean_trend_tilt(n, s, lam):
    """log of the mean of exp(lam * S) over all arrangements of s passes in n
    attempts, S = sum over passes of (position - (n + 1) / 2)."""
    # log elementary symmetric polynomial e_s of exp(lam * w_i), by the usual recursion
    neg = float("-inf")
    e = [0.0] + [neg] * s
    for i in range(n):
        a = lam * (i - (n - 1) / 2)
        for j in range(min(i + 1, s), 0, -1):
            if e[j - 1] != neg:
                e[j] = _logsumexp([e[j], e[j - 1] + a]) if e[j] != neg else e[j - 1] + a
    return e[s] - math.log(math.comb(n, s))


@lru_cache(maxsize=None)
def _log_mean_after_first_tilt(n, s, mu):
    """log of the mean of exp(-mu * F) over all arrangements of s passes in n
    attempts, F = number of fails after the first pass. With the first pass at
    position j there are n - s - (j - 1) such fails and C(n - j, s - 1)
    arrangements."""
    if s == 0:
        return 0.0
    terms = [math.log(math.comb(n - j, s - 1)) - mu * (n - s - (j - 1))
             for j in range(1, n - s + 2)]
    return _logsumexp(terms) - math.log(math.comb(n, s))


def block_log_evalue(x, kind, param):
    """Log e-value of one completed task.

    x: sequence of 0/1 outcomes in attempt order.
    kind "trend": exp(param * S) / mean over arrangements, S as in docs/statistics.md.
    kind "after_first": exp(-param * F) / mean over arrangements.
    The mean over the arrangements of the same outcomes is exactly 1.
    """
    n, s = len(x), sum(x)
    if kind == "trend":
        S = sum((i - (n - 1) / 2) for i, v in enumerate(x) if v)
        return param * S - _log_mean_trend_tilt(n, s, param)
    if kind == "after_first":
        seen, F = False, 0
        for v in x:
            if v:
                seen = True
            elif seen:
                F += 1
        return -param * F - _log_mean_after_first_tilt(n, s, param)
    raise ValueError("unknown kind %r" % (kind,))


@dataclass(frozen=True)
class Evidence:
    """State of the test after a result.

    e_rank, e_block: current values of the two processes (1 = no evidence).
    max_e_rank, max_e_block: their running maxima.
    p_value: anytime-valid p-value. The probability that it ever falls to a or
        below is at most a, for every a, under the null hypothesis.
    alarm: True once p_value <= alpha has happened. It stays True.
    alarm_at: number of results used when the alarm was first raised, else None.
    alarm_source: "rank" or "block", else None.
    n_results: results used so far. n_ignored: results beyond a task's planned
        number of attempts, which are not used.
    """
    n_results: int
    n_ignored: int
    e_rank: float
    e_block: float
    max_e_rank: float
    max_e_block: float
    p_value: float
    alarm: bool
    alarm_at: object
    alarm_source: object


class SequentialTest:
    """Anytime-valid test of within-task exchangeability of pass/fail attempts.

    attempts: planned number of attempts per task, fixed before the run. An
        int, or a dict from task to int. Results beyond the planned number are
        ignored, because extra attempts scheduled in the light of earlier
        outcomes invalidate the test (fieldaudit/RESULTS.md section 5).
    alpha: bound on the probability of ever raising an alarm under the null.
    seed: seed of the random tie-breaking. Fix it before the run. Re-running
        with other seeds and keeping the most convenient answer is not valid.
    rank_share: share of alpha given to the rank process, between 0 and 1. The
        rest goes to the block process. With 1 only the rank process can raise
        the alarm, with 0 only the block process.

    Results must be given in an order that was not chosen in the light of the
    outcomes. Within a task the order must be the order in which the attempts
    were started. See docs/sequential-test.md, sections 4 and 6.
    """

    def __init__(self, attempts, alpha=0.05, seed=DEFAULT_SEED, rank_share=0.5,
                 thetas=DEFAULT_THETAS, lambdas=DEFAULT_LAMBDAS, mus=DEFAULT_MUS):
        if not 0 < alpha < 1:
            raise ValueError("alpha must be strictly between 0 and 1")
        if not 0 <= rank_share <= 1:
            raise ValueError("rank_share must be between 0 and 1")
        if not thetas or not (lambdas or mus):
            raise ValueError("need at least one tilt parameter for each process")
        self.alpha = alpha
        self.rank_share = rank_share
        self._attempts = attempts
        self._rng = random.Random(seed)
        self._thetas = tuple(thetas)
        self._block = [("trend", v) for v in lambdas] + [("after_first", v) for v in mus]
        self._log_rank = [0.0] * len(self._thetas)   # one log wealth per theta
        self._log_block = [0.0] * len(self._block)   # one log wealth per tilt
        self._seqs = {}
        self._n_results = 0
        self._n_ignored = 0
        self._max_rank = 1.0
        self._max_block = 1.0
        self._alarm_at = None
        self._alarm_source = None

    def planned(self, task):
        """Planned number of attempts of a task."""
        if isinstance(self._attempts, int):
            return self._attempts
        return self._attempts[task]

    def update(self, task, attempt, outcome, u=None):
        """Add one result and return the Evidence after it.

        task: any hashable identifier.
        attempt: 1-based index of the attempt within its task, in start order.
            It must be the next index for that task. A gap or a repeat raises
            ValueError, so that results cannot silently be fed in an order
            that depends on when they finished.
        outcome: truthy for a pass.
        u: number in [0, 1) used for tie-breaking in place of the internal
            generator. For tests and for reproducing a run.
        """
        seq = self._seqs.setdefault(task, [])
        n = self.planned(task)
        if attempt != len(seq) + 1 and not (attempt > n and len(seq) == n):
            raise ValueError("task %r: expected attempt %d, got %d" % (task, len(seq) + 1, attempt))
        if attempt > n:
            self._n_ignored += 1
            return self.state()
        x = 1 if outcome else 0
        if u is None:
            u = self._rng.random()
        passes = sum(seq)
        k = sequential_rank(x, passes, len(seq) - passes, u)
        seq.append(x)
        self._n_results += 1
        i = len(seq)
        if i > 1:
            for g, th in enumerate(self._thetas):
                self._log_rank[g] += rank_log_factors(th, i)[k - 1]
        if i == n:
            for g, (kind, v) in enumerate(self._block):
                self._log_block[g] += block_log_evalue(tuple(seq), kind, v)
        e_rank, e_block = self._values()
        self._max_rank = max(self._max_rank, e_rank)
        self._max_block = max(self._max_block, e_block)
        if self._alarm_at is None and self._p_value() <= self.alpha:
            self._alarm_at = self._n_results
            a = self.rank_share * self._max_rank
            b = (1 - self.rank_share) * self._max_block
            self._alarm_source = "rank" if a >= b else "block"
        return self.state()

    def _values(self):
        e_rank = math.exp(_logsumexp(self._log_rank) - math.log(len(self._log_rank)))
        e_block = math.exp(_logsumexp(self._log_block) - math.log(len(self._log_block)))
        return e_rank, e_block

    def _p_value(self):
        best = max(self.rank_share * self._max_rank, (1 - self.rank_share) * self._max_block)
        return min(1.0, 1.0 / best) if best > 0 else 1.0

    def state(self):
        """Evidence so far, without adding a result."""
        e_rank, e_block = self._values()
        return Evidence(
            n_results=self._n_results,
            n_ignored=self._n_ignored,
            e_rank=e_rank,
            e_block=e_block,
            max_e_rank=self._max_rank,
            max_e_block=self._max_block,
            p_value=self._p_value(),
            alarm=self._alarm_at is not None,
            alarm_at=self._alarm_at,
            alarm_source=self._alarm_source,
        )


class RoundRobinBuffer:
    """Feeds results to a SequentialTest in a fixed order, whatever order they
    arrive in.

    The order is: attempt 1 of every task in the given task order, then
    attempt 2 of every task that has a second planned attempt, and so on. A
    result is held back until every result before it in that order has
    arrived. Use it when results arrive in an order that may depend on the
    outcomes, for example when passes finish sooner than fails. The price is
    delay: one slow attempt holds back everything after it.
    """

    def __init__(self, test, tasks):
        self.test = test
        tasks = list(tasks)
        rounds = max((test.planned(t) for t in tasks), default=0)
        self._order = [(t, i) for i in range(1, rounds + 1) for t in tasks if test.planned(t) >= i]
        self._pos = 0
        self._waiting = set(self._order)
        self._held = {}

    def add(self, task, attempt, outcome):
        """Store one result, release what can be released, return the Evidence."""
        if (task, attempt) not in self._waiting:
            raise ValueError("unexpected or repeated result %r attempt %r" % (task, attempt))
        self._waiting.discard((task, attempt))
        self._held[(task, attempt)] = outcome
        while self._pos < len(self._order) and self._order[self._pos] in self._held:
            t, i = self._order[self._pos]
            self.test.update(t, i, self._held.pop((t, i)))
            self._pos += 1
        return self.test.state()

    @property
    def n_held(self):
        """Number of results received but not yet released to the test."""
        return len(self._held)
