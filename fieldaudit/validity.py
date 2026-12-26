"""Checks that decide whether the tests may be applied to a set of sequences.

The tests assume that every attempt in a task's sequence would have been run
whatever the earlier outcomes were. If attempts stop at the first pass
(retry until success), the position of the pass is fixed by the design: every
recorded pass is the last attempt of its task and no attempt ever follows a
pass. Shuffling such sequences says nothing about independence, so no p-value
is reported for them.

A weaker form of the same problem is a design in which every task gets a fixed
number of attempts and some tasks then get extra ones. The sources do not say
why. If the extra attempts were scheduled because the earlier ones failed, the
early positions of those tasks hold failures by selection, and passes can only
appear late. Shuffling the full sequences then gives false alarms even when
attempts are independent (tests/fieldaudit shows this on synthetic data). The
tests are therefore run on each task's first m attempts, where m is the most
common number of attempts per task in the configuration. This is valid if the
first m attempts were run whatever their outcomes were.
"""
from collections import Counter

import numpy as np

MIN_PASSING_TASKS = 3


def order_checks(seqs):
    """Return a dict of diagnostics and a verdict for a list of 0/1 sequences.

    valid is False when the data carry the retry-until-success signature: at
    least MIN_PASSING_TASKS tasks have a pass, at least one of them has more
    than one attempt, and in no task does any attempt follow a pass.
    """
    seqs = [np.asarray(x) for x in seqs]
    lengths = sorted({len(x) for x in seqs})
    passing = [x for x in seqs if x.any()]
    after = sum(int(len(x) - 1 - int(np.argmax(x))) for x in passing)
    multi = any(len(x) > 1 for x in passing)
    retry = len(passing) >= MIN_PASSING_TASKS and multi and after == 0
    single = bool(seqs) and max(lengths) < 2
    reasons = []
    if retry:
        reasons.append("no attempt follows a pass in any task (retry-until-success signature)")
    if single:
        reasons.append("no task has more than one attempt")
    return {
        "attempts_per_task": lengths,
        "tasks_with_a_pass": len(passing),
        "attempts_after_first_pass": after,
        "retry_until_success_signature": retry,
        "valid": not (retry or single),
        "reasons": reasons,
    }


def truncate_to_mode(seqs):
    """Cut every sequence to the most common length m (the smaller on a tie).

    Returns (truncated sequences, diagnostics). The diagnostics compare, over
    the first m attempts, the pass rate of tasks that have extra attempts with
    the pass rate of tasks that have exactly m. A much lower rate in the tasks
    with extra attempts is what scheduling extra attempts after failures
    would produce. It does not prove that this happened.
    """
    seqs = [np.asarray(x) for x in seqs]
    counts = Counter(len(x) for x in seqs)
    m = min(n for n, c in counts.items() if c == max(counts.values()))
    extra = [x for x in seqs if len(x) > m]
    exact = [x for x in seqs if len(x) == m]

    def rate(xs):
        cells = sum(len(x[:m]) for x in xs)
        return (sum(int(x[:m].sum()) for x in xs) / cells) if cells else None

    diag = {
        "modal_attempts": m,
        "tasks_with_fewer_attempts": sum(len(x) < m for x in seqs),
        "tasks_with_extra_attempts": len(extra),
        "attempts_dropped": int(sum(len(x) - m for x in extra)),
        "first_m_pass_rate_tasks_with_exactly_m": rate(exact),
        "first_m_pass_rate_tasks_with_extra": rate(extra),
    }
    return [x[:m] for x in seqs], diag
