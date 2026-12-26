"""The common table that every loader produces.

One row is one attempt. Rows with the same (source, agent, task) are the
repeated attempts of one agent configuration on one task. `attempt_index`
orders them: 0 is the attempt that ran first.
"""
from collections import defaultdict
from typing import NamedTuple, Optional

import numpy as np


class Attempt(NamedTuple):
    source: str                 # name of the public source
    agent: str                  # agent configuration or submission id
    task: str                   # task id within the source
    attempt_index: int          # position in run order within (source, agent, task)
    timestamp: Optional[float]  # start time, seconds since the epoch, if the source has one
    passed: int                 # 1 for pass, 0 for fail


def index_by_time(records):
    """Build rows from (source, agent, task, timestamp, passed) records by
    sorting each task's attempts on their start time. Returns the rows and the
    number of tied start times within a task (tied attempts keep input order).
    """
    groups = defaultdict(list)
    for rec in records:
        groups[rec[:3]].append(rec)
    rows, ties = [], 0
    for key in sorted(groups):
        recs = sorted(groups[key], key=lambda r: r[3])
        ties += sum(a[3] == b[3] for a, b in zip(recs, recs[1:]))
        for i, (source, agent, task, ts, passed) in enumerate(recs):
            rows.append(Attempt(source, agent, task, i, float(ts), int(passed)))
    return rows, ties


def sequences(rows):
    """Group rows into {(source, agent): {task: 0/1 array in attempt order}}."""
    groups = defaultdict(lambda: defaultdict(list))
    for r in rows:
        groups[(r.source, r.agent)][r.task].append((r.attempt_index, r.passed))
    out = {}
    for key, tasks in groups.items():
        out[key] = {}
        for task, pairs in tasks.items():
            pairs.sort()
            idx = [i for i, _ in pairs]
            if len(set(idx)) != len(idx):
                raise ValueError("duplicate attempt index for %r task %r" % (key, task))
            out[key][task] = np.array([p for _, p in pairs], dtype=np.int8)
    return out
