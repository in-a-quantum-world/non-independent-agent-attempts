"""Checks that decide whether the tests may be applied to a set of sequences.

The tests assume that every attempt in a task's sequence would have been run
whatever the earlier outcomes were. If attempts stop at the first pass
(retry until success), the position of the pass is fixed by the design: every
recorded pass is the last attempt of its task and no attempt ever follows a
pass. Shuffling such sequences says nothing about independence, so no p-value
is reported for them.
"""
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
