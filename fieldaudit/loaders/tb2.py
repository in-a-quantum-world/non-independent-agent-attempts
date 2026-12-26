"""Terminal-Bench 2.0 leaderboard submissions.

Source: https://huggingface.co/datasets/harborframework/terminal-bench-2-leaderboard,
submissions/terminal-bench/2.0/<submission>/<job>/<trial>/result.json.
fetch_data.py stores each as <submission>/<job>/<trial>.result.json with the
job's config.json beside them.

One result.json is one trial of one task: `task_name`, `started_at`,
`finished_at`, `verifier_result.rewards.reward` and `exception_info`.

Choices made here:
- The agent configuration is the submission directory.
- A trial passes when its reward is 1. A trial with no verifier result (the
  run ended in an exception) is a fail, which is how the leaderboard scores it.
  The number of such trials is reported.
- Attempts are ordered by `started_at` across all jobs of the submission.
  Trials run concurrently, so the loader reports the share of consecutive
  same-task pairs that overlap in time.
"""
import glob
import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone

from fieldaudit.table import index_by_time

SOURCE = "terminal-bench-2.0"


def _ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()


def load(root):
    recs, diag = [], {"submissions": {}}
    for sub_dir in sorted(glob.glob(os.path.join(root, "*", ""))):
        sub = os.path.basename(os.path.dirname(sub_dir))
        d = {"jobs": {}, "trials": 0, "trials_without_verifier_result": 0,
             "trials_with_exception": 0}
        ends, checksums = defaultdict(list), defaultdict(set)
        models, exc_types = Counter(), Counter()
        for job_dir in sorted(glob.glob(os.path.join(sub_dir, "*", ""))):
            job = os.path.basename(os.path.dirname(job_dir))
            with open(os.path.join(job_dir, "config.json")) as f:
                cfg = json.load(f)
            env = cfg.get("environment") or {}
            orch = cfg.get("orchestrator") or {}
            files = sorted(glob.glob(os.path.join(job_dir, "*.result.json")))
            d["jobs"][job] = {
                "n_attempts": cfg.get("n_attempts"),
                "n_concurrent_trials": orch.get("n_concurrent_trials", cfg.get("n_concurrent_trials")),
                "max_retries": (orch.get("retry") or cfg.get("retry") or {}).get("max_retries"),
                "environment_type": env.get("type"),
                "environment_delete": env.get("delete"),
                "trials": len(files),
            }
            for path in files:
                with open(path) as f:
                    r = json.load(f)
                d["trials"] += 1
                vr = r.get("verifier_result") or {}
                reward = (vr.get("rewards") or {}).get("reward")
                if reward is None:
                    d["trials_without_verifier_result"] += 1
                if r.get("exception_info"):
                    d["trials_with_exception"] += 1
                    exc_types[str((r["exception_info"] or {}).get("exception_type"))] += 1
                ts = _ts(r["started_at"])
                key = (SOURCE, sub, r["task_name"])
                recs.append(key + (ts, int(reward == 1.0)))
                fin = r.get("finished_at")
                ends[key].append((ts, _ts(fin) if fin else None))
                checksums[key].add(r.get("task_checksum"))
                info = r.get("agent_info") or {}
                models[(info.get("name"), info.get("version"),
                        (info.get("model_info") or {}).get("name"))] += 1
        pairs = overlap = 0
        for se in ends.values():
            se.sort(key=lambda t: t[0])
            for (s0, e0), (s1, _) in zip(se, se[1:]):
                pairs += 1
                overlap += e0 is None or s1 < e0
        d["consecutive_same_task_pairs"] = pairs
        d["pairs_overlapping_in_time"] = overlap
        d["tasks_with_more_than_one_checksum"] = sum(len(c) > 1 for c in checksums.values())
        d["agent_name_version_model"] = {" / ".join(map(str, k)): v for k, v in models.items()}
        d["exception_types"] = dict(exc_types)
        starts = [s for se in ends.values() for s, _ in se]
        if starts:
            d["first_start_utc"] = datetime.fromtimestamp(min(starts), timezone.utc).isoformat()
            d["last_start_utc"] = datetime.fromtimestamp(max(starts), timezone.utc).isoformat()
        diag["submissions"][sub] = d
    rows, ties = index_by_time(recs)
    diag["tied_start_times"] = ties
    return rows, diag
