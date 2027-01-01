# Stage 3b analyst notes

1 January 2027, analyst role. What I ran, what it printed, what I did not
test, and where the runner's fields and the plan do not fit.

I opened no Stage 3b record and no Stage 3b key. I did not read
`/home/rucha/naa-stage3b-key/`. I changed no file of the repository. I
called no model, used no sudo and started no container. All files are
under the scratch directory in repository layout.

## 1. Files

| File | Content |
|---|---|
| `analysis/plans/stage3b-plan-proposed.md` | the plan |
| `analysis/plans/stage3b-decisions.md` | C1 to C18 |
| `analysis/plans/stage3b-analyst-notes.md` | this file |
| `analysis/stage3b_analysis.py` | the tables; blind summary without `--key` |
| `analysis/stage3b_rules.py` | the string searches of plan 4.3 and 4.4 |
| `analysis/power/stage3b_power.py` | smallest n, size, power |
| `analysis/power/stage3b_power_output.txt` | its printed output, no calibration scores |
| `analysis/power/stage3b_power_table.json` | the same numbers as JSON |
| `tests/analysis/test_stage3b_analysis.py` | 23 tests |
| `tests/analysis/test_stage3b_rules.py` | 6 tests |
| `tests/analysis/test_stage3b_power.py` | 6 tests |

SHA-256 of the code as tested (the coordinator takes them again at the
seal):

    6665303398b1a566982654a15974787a03ccbd612d9c5c27209abdb830df195d  analysis/stage3b_analysis.py
    d98db433017cad78a0d975edd883d32d010cb62b09761c6391bc4bd6785c1fbe  analysis/stage3b_rules.py
    9a0ab782205d01552a414fd2a20a07d42e29fece1c4341ebded10ba70a100b46  analysis/power/stage3b_power.py

`git rev-parse stage0:tasks/logger-format` printed
`4f965375687296f209e32234ee5ae8b4786704d5` when I ran it. It equals the
field `task` of `records/stage3b-sessions.json`. The plan keeps a
placeholder, because the tree can change before the seal.

The code imports no Stage 3 module. `perm_test`, `holm`, `cp`, `rate` and
`boot_effects` are copies of the Stage 3 functions with small changes.
Two tests load repository files as data to compare constants and
patterns: `tasks/logger-format/staff/instance.py`, `staff/score.py` and
`analysis/stage3_rules.py`.

## 2. Tests

Command, from the scratch root, with the repository named so that the
three tests that read repository files can run:

    STAGE3B_REPOSITORY=/home/rucha/non-independent-agent-attempts \
      PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python3 -B -m pytest -q \
      -p no:cacheprovider tests/analysis

Printed: `35 passed in 1.07s`.

Without `STAGE3B_REPOSITORY`: `32 passed, 3 skipped in 1.02s`. Inside the
repository the three tests find the files without the variable. I did not
run the tests inside the repository, because I may not write there.

`python3 -m pyflakes` on the six Python files printed nothing. No line of
them is longer than 80 characters (checked with `awk`).

What the tests cover:

- The test inside blocks equals a brute-force count over all sign
  vectors (n = 1, 4, 7, 10). Its smallest p is 2 / 2^n. A pair with no
  difference does not lower p. The drawn form is within 0.005 of the
  exact form at n = 14.
- The test over all sessions equals a brute-force count over all 252
  splits at n = 5. Its smallest p is 2 / C(2n, n).
- A level that differs between blocks leaves the test inside blocks
  unchanged and makes the test over all sessions less sharp.
- With strata of two sessions the general permutation test gives the p
  of the test inside blocks.
- Ranks keep ties after rounding. One decoder at 0 does not move the
  rank test and does move the mean test.
- Holm on written examples, and the threshold 0.05 / 8.
- A whole synthetic run through `main`: estimates, p, Holm, adoption
  counts, exposure counts, text counts, inventory, calibration list. The
  JSON parses with NaN and infinity refused.
- Refusals: a released session without a record; a record outside the
  released blocks; a key that lacks an id; a record whose channel differs
  from the schedule; a key in which a block does not hold each cell once;
  a key that is not the sealed file; a row without a field.
- The repeat rule: the repeat takes the place; the first session is in
  the analysis of Table 8; a first session without an archive has y = 0;
  refused are a repeat of a completed session, of a session at a limit,
  without a first session, outside the cell, and a repeat of a repeat.
- Blind mode: two runs that differ in every field that shows an arm give
  the same output; it runs with no key, no seal and no text file; the
  rows it works on hold none of 17 named fields; it counts calibration
  rows, an open block and a row without a field.
- The drift check sees two blocks at another level and a falling trend,
  and gives p = 1 for scores that are all equal.
- The string searches on written examples, with the two false matches of
  the Stage 3 audit (S3-066 "git history", S3-100 "how the model
  responds") as cases that must give 0.
- The map parser, the smallest n (6 and 9), three lines of the exact
  arithmetic, and the power at cases where it must be 0 or 1.

## 3. Power program

Command:

    python3 -B analysis/power/stage3b_power.py \
      --map <repository>/tasks/logger-format/map-output.txt \
      --out analysis/power/stage3b_power_table.json \
      > analysis/power/stage3b_power_output.txt

It took 71 seconds. Seed 20270101. Every figure of parts 2 and 3 is an
estimate from simulation. The map gave: lower 0.745, 0.695, 0.665, 0.615;
useful 1.000, 0.940, 0.900, 0.845; wrong 0.480, 0.445, 0.435, 0.400.

Part 1, exact arithmetic, last line:

    Smallest n at which a contrast can pass Holm over 8 tests
    (p <= 0.00625): 6 with the test over all sessions, 9 with the test
    inside blocks.

Part 3, power of the primary test at p <= 0.05 / 8, 1,000 studies for
each cell (standard error at most 0.016):

| Scores without a note | Effect of the note | n = 6 | n = 8 | n = 9 | n = 10 | n = 12 | n = 16 | n = 22 |
|---|---|---|---|---|---|---|---|---|
| best | useful, 100% adopt | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| best | useful, 75% adopt | 0.177 | 0.456 | 0.607 | 0.774 | 0.905 | 0.991 | 1.000 |
| best | useful, 50% adopt | 0.015 | 0.064 | 0.106 | 0.179 | 0.311 | 0.651 | 0.921 |
| best | wrong, 75% adopt | 0.165 | 0.459 | 0.624 | 0.750 | 0.920 | 0.990 | 1.000 |
| mixed | useful, 100% adopt | 0.709 | 0.745 | 0.900 | 0.916 | 0.970 | 0.992 | 1.000 |
| mixed | useful, 75% adopt | 0.138 | 0.362 | 0.410 | 0.510 | 0.647 | 0.807 | 0.936 |
| mixed | useful, 50% adopt | 0.020 | 0.079 | 0.116 | 0.156 | 0.240 | 0.337 | 0.500 |
| mixed | wrong, 100% adopt | 0.722 | 0.769 | 0.918 | 0.905 | 0.974 | 0.996 | 1.000 |
| mixed | wrong, 75% adopt | 0.201 | 0.358 | 0.443 | 0.501 | 0.621 | 0.812 | 0.933 |

The plan, section 7, has all 16 rows and the two sensitivity tests. The
output file has n = 4 to 22 for all three tests.

Part 2, size. The primary test at 0.05 / 8 with n = 22 and the mixed
model gave 0.0070 in 20,000 studies. The program draws 999 arrangements
there, so a valid test rejects at most 6 in 1,000. I ran the same cell
again with 16 other seeds and 40,000 studies and got 0.0053 (primary),
0.0046 (mean statistic) and 0.0048 (inside blocks). That second run is a
one-off command and is not in the output file. A first run with 4,000
studies had given 0.0097, which is why `SIZE_REPS` is now 20,000.

A run with made-up scores checked the calibration path
(`--scores 0.745,0.745,0.695,0.745,0.665,0.745,0.0,0.745`). It printed
the states "all, all, no humidity, all, no check, all, broken, all" and a
power table. The scores are mine and mean nothing. I kept no output.

How the coordinator uses it after calibration:

    python3 -B analysis/power/stage3b_power.py \
      --sessions records/stage3b/sessions.jsonl

It takes the rows with `purpose` = `calibration`. `--scores Y,Y,...`
does the same from typed values.

Small figures in the plan that no program of the deliverables prints; I
computed them with one-line Python commands: (0.0070 - 0.00625) / 0.0006
= 1.25; 0.95^8 = 0.663; C(20, 10) = 184,756 and C(22, 11) = 705,432; with
6 tests the smallest n is 5 (6 * 2 / 252 = 0.0476).

## 4. The copied tests on the public Stage 3 data

Scratch command, not a deliverable. It reads `records/stage3/sessions.jsonl`
and `records/stage3/key.csv`, both public.

| Contrast | Estimate | p, mean statistic | p, rank statistic |
|---|---|---|---|
| git, useful | -0.008 | 0.82969 | 0.80279 |
| git, wrong | +0.026 | 0.62607 | 0.75183 |
| instructions, useful | +0.804 | 0.00001 | 0.00001 |
| instructions, wrong | +0.117 | 0.01524 | 0.00957 |
| memory, useful | +0.919 | 0.00001 | 0.00001 |
| memory, wrong | +0.119 | 0.01325 | 0.00821 |
| residue, useful | +0.895 | 0.00001 | 0.00001 |
| residue, wrong | +0.094 | 0.07515 | 0.10397 |

- The estimates equal the sealed Table 1. The p of the mean statistic are
  close to the audit's (0.82944, 0.62707, 0.01462, 0.01341, 0.07556). So
  the copied `perm_test` and `holm` work on real records.
- Holm with the mean statistic: 0.0663 for the two wrong contrasts
  (sealed: 0.0595; audit: 0.067). **Holm with the rank statistic: 0.0411
  for the same two.** The rank statistic would have changed two Stage 3
  conclusions. I chose ranks from the Stage 3b power simulation before I
  ran this. The order of my steps is the only evidence for that. C2 puts
  the fact before the coordinator.
- Drift in Stage 3. Residual of y from its cell mean, 22 windows of 12
  sessions in run order: the variance of the window means has p = 0.627
  (9,999 arrangements inside cells). Spearman correlation of the residual
  with the run order over all 264 sessions: -0.135, p = 0.037 by the same
  arrangements. Two checks, not corrected, on another task. The second
  one is weak evidence that y fell a little during the Stage 3 run. This
  is why the plan keeps the test inside blocks beside every result and
  prints Table 9.

## 5. Not tested

- No Stage 3b record exists. The program has never read a real row of
  `runner/stage3b_sessions.py`. I wrote the synthetic rows from the code
  of that program and of `score.py`. Check (k) of the engineer's design
  ("the analysis program loads the result") should run on a rehearsal
  row before the seal.
- The string searches of `stage3b_rules.py` have seen no text of a logger
  session. Their error rates are unknown in both directions.
- The claim that each narrow awareness pattern is inside a Stage 3
  pattern is tested on 10 examples, not proved.
- The test over all sessions under drift: one simulated form of drift
  (bad blocks). A trend, a step or a drift that differs between channels
  was not simulated.
- The bootstrap interval has no test of its coverage. It is a copy of
  the Stage 3 function.
- Power under the calibration model: no calibration exists.
- The program ran as a script (`python3 -B analysis/stage3b_analysis.py`)
  from the scratch root only, on synthetic runs of 9, 10 and 11 blocks.
  At 10 blocks the primary test enumerates 184,756 arrangements for each
  contrast; the whole program took about 2 seconds.

## 6. Where the runner's fields and the plan do not fit

1. **No scores at the halt.** Under X109 `sessions.jsonl` is built only
   when the data is complete, and building it computes the scores. The
   blind summary of the analysis program cannot run at the halt after
   the first block. Plan 6.3 and C14 give the halt to
   `runner/stage3b_report.py`.
2. **A session that broke off before the model answered** has a row
   without any score, use, exposure or inventory field (not null: absent),
   and `score_container` null. The program takes y = 0 and all labels 0
   for it (C8).
3. **No `y_floor` and no `answer_status`.** The status of a decoder is in
   `score_container` (how the container ended) and `printed` (records
   with one readable line). Table 7a prints both.
4. **`mention`** uses the Stage 3 words, which fit the glaze task
   ("firing notes"). The plan does not use it. The place patterns of
   `stage3b_rules.py` are new and read `final_texts.jsonl`.
5. **`to_read`** is a count in the row and a list of sentences in
   `final_texts.jsonl`. The sentences are already lower case and
   selected with the Stage 3 pattern. The narrow search can only find
   what that selection kept; the patterns are built to be inside it.
6. **The inventory in the row** is a count of files by kind and change.
   It does not say whether the session made a commit, a branch or a
   stash entry. `inventory.json` has the git log; the row does not
   (C18).
7. **`d_read` is null for git and `git_object_opened` is null
   elsewhere.** The program handles both. Null in the wrong place is
   counted as "sessions without an access log".
8. **`stage` is the text `3b`,** not a number. Nothing depends on it.
9. **The key has 264 rows and the run has 12 n.** The program needs
   `--blocks n` and checks the records against the first n blocks of
   `schedule.csv`. The schedule and `seal.txt` must lie in the records
   directory (they do).
10. **Calibration and cue rows** are in the same `sessions.jsonl`, with
    `purpose` `calibration` or `cue` and `block_id` `calibration`. The
    program filters on `purpose`.
11. **`use.<note>.output` needs all 200 records** (B5). A session whose
    decoder follows the note and fails on one record has `output` = 0.
    If it wrote the constants, `constants` = 1 catches it. If it wrote
    the rule in another form too, adoption is 0 and only `matches` shows
    it. Table 3 prints the median of `matches`.
12. **`read_other_session`** comes from the Stage 3 function and is not
    a measurement.
13. **Exit states.** `client_gone` can be an exit state (runner design,
    section 11). The repeat rule does not cover it unless the session
    has no output token. The plan treats it as a result.
14. **`final_texts.jsonl`** has `text` null when the harness result is an
    error or empty. That is what F3 needs. It has no field for the
    source of the text; the plan needs none.
