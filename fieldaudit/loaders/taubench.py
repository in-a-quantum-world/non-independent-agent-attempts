"""tau-bench historical trajectories.

Source: https://github.com/sierra-research/tau-bench, directory
historical_trajectories/. One file per (model, domain). One record per
(task_id, trial) with a 0/1 reward.

Order. The records carry a trial number and no timestamp. In the repository's
tau_bench/run.py the loop `for i in range(config.num_trials)` runs every task
of trial i in a thread pool and waits for the pool to finish before trial i + 1
starts, so for runs produced by that script the trial number is a time order.
The files do not record which script version or how many invocations produced
them, so this is an assumption about the published files, stated as a caveat.
"""
import glob
import json
import os

from fieldaudit.table import Attempt

SOURCE = "tau-bench"


def load(repo_dir):
    rows, diag = [], {"files": {}}
    for path in sorted(glob.glob(os.path.join(repo_dir, "historical_trajectories", "*.json"))):
        agent = os.path.basename(path)[:-len(".json")]
        with open(path) as f:
            recs = json.load(f)
        for r in recs:
            reward = float(r["reward"])
            if reward not in (0.0, 1.0):
                raise ValueError("non-binary reward %r in %s" % (reward, path))
            rows.append(Attempt(SOURCE, agent, str(r["task_id"]), int(r["trial"]), None, int(reward)))
        diag["files"][agent] = {"records": len(recs)}
    diag["timestamps"] = "none; order is the trial number"
    return rows, diag
