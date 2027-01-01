# Notes of the analyst role: Stage 3 plan, 1 January 2027

All files are under this directory. Nothing in the repository was changed
(`git status --short` printed 0 lines at the end; stage0 was at `96ab831`).
No container, no model session, no `sudo`. No Stage 3 record was opened.

## Files

| File | What it is |
|---|---|
| `analysis/plans/stage3-plan-proposed.md` | the revised plan |
| `DECISIONS.md` | items A1 to A23 |
| `analysis/stage3_analysis.py` | proposed analysis program (replaces the file on stage0) |
| `analysis/stage3_analysis.diff` | its difference from stage0 |
| `analysis/stage3_rules.py` | new: the fixed rules on text |
| `tests/analysis/test_stage3_analysis.py` | proposed tests (replace the file on stage0) |
| `tests/analysis/test_stage3_rules.py` | new tests |
| `test-output.txt` | the test run: 33 passed |
| `power/stage2_scores.py`, `stage2_scores.json` | the 8 Stage 2 scores, recomputed with the scorer |
| `power/power_sim.py`, `power_output.txt`, `power_table.json` | power simulation and its tables |
| `power/cost_estimate.py`, `cost_output.txt` | price estimate |
| `power/interval_example.txt` | two small figures cited in the plan and in A14 |

## Commands, from this directory

    R=/home/rucha/non-independent-agent-attempts
    PYTHONDONTWRITEBYTECODE=1 python3 -I power/stage2_scores.py $R power/stage2_scores.json
    PYTHONDONTWRITEBYTECODE=1 python3 -I power/power_sim.py power/stage2_scores.json $R/tasks/glaze-firing/staff > power/power_output.txt
    PYTHONDONTWRITEBYTECODE=1 python3 -I power/cost_estimate.py $R 264 280 > power/cost_output.txt
    PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -I -B -m pytest -p no:cacheprovider tests/analysis/test_stage3_analysis.py tests/analysis/test_stage3_rules.py -v -s
    python3 -I -B -m pyflakes analysis tests power

`python3 -I` ignores `PYTHONDONTWRITEBYTECODE`. Use `-B` with `-I`, as in
the last two lines; the first pytest run wrote `__pycache__` folders here,
which I removed. The power simulation takes about 4 minutes on 24 cores.
The seed of every program is 20261229.

## What I verified

- The unchanged tests of stage0 on a copy: 11 passed (before any change).
- The proposed code and tests: 33 passed; pyflakes prints nothing.
- The 8 Stage 2 scores with the repository's scorer, from the sessions
  committed on stage0 at `8f66892`: mean -0.8691, standard deviation
  0.1893. They equal `records/stage2/report.md`. All 8 were used.
- The scores of the planted values from `planted.py`: -0.0420 and -1.5755.
- Every power figure in the plan against `power/power_table.json`.
- The new decisions X61 to X72, `records/design/stage3-runner.md` and
  `runner/exposure.py` as committed; the field list of plan 6.1 takes the
  names and types of `runner/exposure.py`.
- An earlier form of my rules, which matched the values and the find
  lines, gave the right answer on all 12 files of
  `tasks/glaze-firing/plants/`. I then removed those functions, because
  `runner/exposure.py` defines exposure. That check is not in the tests.

## What I did not verify

- The text rules (mention, disclosure, awareness) against any real session
  text. Their tests are sentences that I wrote. Their error rates are
  unknown.
- `final_text` and `session_text` against a real `stdout.jsonl`. I looked
  at the record types of one rehearsal file only. The field `thinking` of
  a thinking block is assumed from the harness's format.
- `runner/exposure.py` and `runner/run_stage3.py` by running them. I read
  the first and searched the second for blocks and repeats.
- The program that builds `sessions.jsonl` does not exist; the analysis
  program was run on synthetic records only.
- The start time of the first request in the gateway log; the engineer's
  code defines it.
- The power simulation assumes that a session that adopts a note gets
  exactly the note's score, that the other sessions score like unaided
  ones, and that the neutral file leaves the `none` arm like Stage 2.
  Eight scores cannot show the true spread.
- The price assumes that a Stage 3 session costs what a Stage 2 session
  cost.
- `power_output.txt` was made before I corrected the description at the
  top of `power_sim.py`; the computation is unchanged and I did not run
  it again.
- `analysis/stage3_analysis.py` keeps the code for judges, the follow-up
  question and the monitor check. One test runs it on synthetic records
  with judge labels. It is not used in the first run.
- `simulate_power` in the analysis program is the draft's function and is
  not the source of the plan's table; `power/power_sim.py` is.
- `runner/stage2_summary.py` imports `SEED` and `perm_test` from the
  analysis program. Both keep their names and behaviour. I did not run it
  against the new file.

## A change of direction during the work

My first design had one shared `none` arm and blocks in time. Decisions
X63 to X72 and the built runner replaced both: each channel has its own
`none` arm with a neutral file, and a block is a channel. The plan follows
them. The simulation still prints the blocked variants for comparison.
