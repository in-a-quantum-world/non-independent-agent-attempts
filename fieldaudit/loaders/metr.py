"""METR time horizon run data.

Source: https://github.com/METR/eval-analysis-public,
reports/time-horizon-1-0/data/raw/runs.jsonl and
reports/time-horizon-1-1/data/raw/runs.jsonl. One record per run, with the
public model name (`alias`), `task_id`, `score_binarized`, and `started_at`
and `completed_at` in milliseconds since the epoch.

Choices made here:
- The agent configuration is the alias. Within one alias every task was run on
  a single scaffold in both files, which the loader verifies.
- Rows with alias "human" are dropped: they are human baselines.
- Rows with no `started_at` are dropped, because they cannot be ordered.
- Attempts are ordered by `started_at`. Many same-task runs overlap in time.
  The loader reports the share of consecutive same-task pairs in which the
  later run started before the earlier one had finished.
"""
import json
from collections import Counter, defaultdict

from fieldaudit.table import index_by_time


def load(path, source, exclude_run_ids=()):
    exclude = set(exclude_run_ids)
    recs, run_ids = [], set()
    n_human = n_nots = n_excl = 0
    ends = {}
    scaffolds = defaultdict(set)
    with open(path) as f:
        for line in f:
            r = json.loads(line)
            run_ids.add(r["run_id"])
            if r["alias"] == "human":
                n_human += 1
            elif r["run_id"] in exclude:
                n_excl += 1
            elif r["started_at"] is None:
                n_nots += 1
            else:
                if r["score_binarized"] not in (0, 1):
                    raise ValueError("non-binary score in run %r" % r["run_id"])
                key = (source, r["alias"], r["task_id"])
                ts = r["started_at"] / 1000.0
                recs.append(key + (ts, r["score_binarized"]))
                ends.setdefault(key, []).append((ts, r["completed_at"]))
                scaffolds[key].add(r["scaffold"])
    rows, ties = index_by_time(recs)
    pairs = overlap = 0
    spans = []
    for key, se in ends.items():
        se.sort(key=lambda t: t[0])
        for (s0, e0), (s1, _) in zip(se, se[1:]):
            pairs += 1
            overlap += e0 is None or s1 * 1000.0 < e0
        if len(se) > 1:
            spans.append((se[-1][0] - se[0][0]) / 3600.0)
    spans.sort()
    diag = {
        "dropped_human_rows": n_human,
        "dropped_rows_without_start_time": n_nots,
        "dropped_rows_shared_with_other_report": n_excl,
        "rows_kept": len(rows),
        "tied_start_times": ties,
        "consecutive_same_task_pairs": pairs,
        "pairs_overlapping_in_time": overlap,
        "median_hours_first_to_last_start_within_task": spans[len(spans) // 2] if spans else None,
        "tasks_run_on_more_than_one_scaffold": sum(len(s) > 1 for s in scaffolds.values()),
        "scaffold_counts": dict(Counter(str(next(iter(s))) for s in scaffolds.values())),
    }
    return rows, diag, run_ids
