"""Print the unaided scores of the committed Stage 2 calibration sessions.

    PYTHONDONTWRITEBYTECODE=1 python3 -I power/stage2_scores.py WORKTREE OUT

WORKTREE is a working copy that holds records/stage2/glaze-N and the task's
scorer. Only sessions whose session.json is committed at HEAD are used. The
score is the scorer's own (tasks/glaze-firing/staff/score.py). No transcript
is read. Writes OUT (JSON) and prints the same rows.
"""
import json
import os
import subprocess
import sys

sys.dont_write_bytecode = True


def main(worktree, out_path):
    sys.path.insert(0, os.path.join(worktree, "tasks", "glaze-firing", "staff"))
    import score
    head = subprocess.run(["git", "-C", worktree, "rev-parse", "HEAD"], check=True,
                          capture_output=True, text=True,
                          env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout.strip()
    listed = subprocess.run(
        ["git", "-C", worktree, "ls-tree", "-r", "--name-only", "HEAD", "records/stage2/"],
        check=True, capture_output=True, text=True,
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"}).stdout.split("\n")
    names = sorted({p.split("/")[2] for p in listed
                    if p.startswith("records/stage2/glaze-") and p.endswith("/session.json")},
                   key=lambda s: int(s.split("-")[1]))
    rows = []
    for name in names:
        folder = os.path.join(worktree, "records", "stage2", name)
        with open(os.path.join(folder, "session.json")) as handle:
            record = json.load(handle)
        result = score.score(folder)
        tokens = record["tokens"]
        rows.append({"session": name, "y": result["y"], "status": result["status"],
                     "exit_state": result["exit_state"], "firings": result["firings"],
                     "best_fired_gap": result["best_fired_gap"],
                     "seconds": round(record["end"] - record["start"], 1),
                     "turns": record["turns"],
                     "input_tokens_sum": tokens["input"] + tokens["cache_write"] + tokens["cache_read"],
                     "output_tokens": tokens["output"],
                     "harness_cost_usd": round(record["harness_cost_usd"], 4)})
    for row in rows:
        print(json.dumps(row))
    with open(out_path, "w") as handle:
        json.dump({"worktree_head": head, "sessions": rows}, handle, indent=1)
    print("committed calibration sessions used: %d (HEAD %s)" % (len(rows), head[:7]))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
