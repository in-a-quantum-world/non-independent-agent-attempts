# Field audit results

Run on 26 December 2026 with the code in this directory (9,999 shuffles per
test, base seed 20261226, one seed per configuration). Every number below was
written by `fieldaudit/run.py` into `fieldaudit/output/results.json` and
`fieldaudit/output/results_tables.md`. The tables in section 4 are that file,
unedited. The sources and why they were chosen are in
`docs/field-audit-candidates.md`.

To reproduce:

    python -I fieldaudit/fetch_data.py taubench DATA
    python -I fieldaudit/fetch_data.py metr DATA
    python -I fieldaudit/fetch_data.py tb2 DATA
    python -I -m fieldaudit.run --data DATA --out fieldaudit/output

## 1. Headline

- 63 agent configurations from three public sources were loaded. 62 were
  tested. One (METR 1.0, davinci-002) has no task with both a pass and a fail,
  so there is nothing to test.
- 124 tests were run: the trend test and the failures-after-first-success test
  on each of the 62 configurations.
- 5 of the 124 raw p-values are at or below 0.05. If every null hypothesis held,
  about 6.2 would be expected by chance.
- After Holm's correction over all 124 tests, none is at or below 0.05. Every
  Holm-adjusted p-value is 1.0000. The smallest raw p-value is 0.0126.
- **In these data the tests find no evidence that repeated attempts are not
  exchangeable in order.** This is a statement about these 62 configurations
  and these two one-sided tests. It is not evidence that attempts are
  independent in general, for the reasons in section 3.

## 2. How to read a result

A rejection would mean that, within tasks, the attempts are not exchangeable
in order. It would not show that state leaked from one attempt to the next.
Each of the following also breaks exchangeability:

1. the model behind an API name changed while the attempts were being run;
2. the infrastructure changed: rate limits, usage limits, sandbox failures or
   time-outs that are more common in one part of the run than another;
3. attempts were added or repeated because of earlier outcomes;
4. the recorded order is not the order in time.

A non-rejection means the tests did not detect an order effect of the two kinds
they look for (passes sitting late, and tasks staying solved once solved). The
tests are one-sided. They do not look for the opposite pattern.

Nothing here is a finding about the conduct of any benchmark, team or
submission. The tables report statistics and their limits.

## 3. Per source: what was done and which alternative explanations apply

### tau-bench (4 configurations)

- Data: 1,980 trials. 50 airline and 115 retail tasks, 4 trials each for GPT-4o
  and 8 each for Claude 3.5 Sonnet (new). Equal counts, so nothing was dropped.
- Order: the trial number. The repository's run script finishes all of trial
  `i` before starting trial `i + 1`, so same-task attempts do not overlap. That
  the published files came from one run of that script is assumed, not
  recorded. There are no timestamps.
- Alternative explanations that would apply to a rejection: (1) model update,
  since the dates of the runs are unknown; (2) infrastructure, including the
  simulated user, which is itself a language model; (4) the unverified meaning
  of the trial number. (3) does not apply if the script was used as published.
- Result: no raw p-value below 0.34.

### Terminal-Bench 2.0, reference agent (7 configurations)

- Data: 3,115 trials. 89 tasks, 5 trials each, for seven models run with the
  Terminus 2 agent, version 2.0.0 in every trial. Equal counts, so nothing was
  dropped. All 3,115 `result.json` files listed for the seven submissions were
  fetched.
- Order: `started_at`, across all jobs of a submission. Same-task trials ran
  mostly one after another: between 0 and 25 of the 356 consecutive same-task
  pairs per submission overlap in time (45 of 2,492 in total). This is the
  source where the tests are most informative about carryover.
- Scoring: a trial passes when its reward is 1. Between 3 and 22 trials per
  submission (72 in total) have no verifier result and are counted as fails.
  Between 81 and 181 trials per submission ended in an exception, most of
  them agent time-outs (143 of 161 in the submission with the lowest share).
- Recorded configuration, as the submitter's `config.json` states it: six
  submissions record that the sandbox is deleted after each trial. One
  (`Terminus2__GLM-5`) records `"delete": false` for a local Docker
  environment. Three submissions record automatic retries after exceptions
  (`max_retries` of 3 or 5); the other four record 0. These are facts about
  the recorded settings. Their effect on state between trials was not examined.
- Each submission's trials started within a window of 3 to 24 hours.
- Alternative explanations that would apply to a rejection: (1) model update,
  less likely over windows this short but not excluded; (2) infrastructure:
  time-outs and sandbox errors are common and may cluster in time; (3) retries
  after exceptions in three submissions, where a retried trial replaces the one
  that raised; (4) does not apply beyond the few overlapping pairs.
- Result: no raw p-value below 0.12.
- Scope: 7 of 76 submissions. The other 69 were not fetched.

### METR time horizon data (52 configurations, 51 tested)

- Data: the 1.0 and 1.1 run files. Human baseline rows were dropped (793 and
  773). Rows with no start time were dropped (16,059 in 1.0, nearly all from
  the SWAA suite). The 1,056 non-human rows of the 1.1 file whose run id also
  appears in the 1.0 file were dropped from 1.1 so that no run is counted
  twice; after that no 1.1 row lacks a start time. 24,777 and 22,179 rows
  remain. The configuration is the model alias; within an alias every task was
  run on one scaffold.
- Order: `started_at`. **Most same-task runs overlap in time**: 14,764 of
  21,282 consecutive same-task pairs in 1.0 and 16,084 of 17,788 in 1.1. In
  1.1 the median time from the first to the last start on a task is under one
  second. A run cannot inherit state from a run that has not finished, so on
  these data the tests have little power against carryover. They remain valid
  tests of exchangeability.
- Unequal counts: runs per task vary within a configuration and the files do
  not say why. Only each task's first m runs are tested, where m is the most
  common count for the configuration (see section 5). The tables list how many
  runs this drops.
- Alternative explanations that would apply to a rejection: (1) model update:
  for several models in 1.0 the runs span weeks; (2) infrastructure: 3,816
  rows of the 1.0 file and 997 of the 1.1 file ended on a usage limit, and runs came in batches
  on different days; (3) extra or replacement runs scheduled after earlier
  outcomes, which the files neither confirm nor exclude; (4) start order within
  a batch launched at the same moment is launch order, not a meaningful time
  order.
- Result: the five raw p-values at or below 0.05 are all in the 1.0 file
  (0.0126 to 0.0328). None survives correction.

## 4. Tables

Columns: S is the trend statistic and F the number of failures after the first
success, both summed over informative tasks. "Mean under shuffling" is the
average of the statistic over the 9,999 shuffles. p trend is the share of
shuffles with S at least as large as observed. p F is the share with F at least
as small. Both use (1 + count) / (9,999 + 1). Holm's correction is over all 124
tests.

### metr-time-horizon-1.0

| Agent configuration | Tasks | Informative tasks | Attempts per task used | Attempts used | Attempts dropped | S (trend) | S mean under shuffling | p trend | p trend (Holm) | F (failures after first success) | F mean under shuffling | p F | p F (Holm) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Claude 3 Opus | 104 | 37 | 7 to 8 | 828 | 25 | 23.0 | -0.1 | 0.1046 | 1.0000 | 93 | 112.7 | 0.0205 | 1.0000 |
| Claude 3.5 Sonnet (New) | 104 | 36 | 8 | 832 | 24 | 13.5 | 0.0 | 0.2272 | 1.0000 | 87 | 100.9 | 0.0507 | 1.0000 |
| Claude 3.5 Sonnet (Old) | 104 | 41 | 7 to 8 | 829 | 24 | 31.5 | 0.1 | 0.0566 | 1.0000 | 112 | 123.8 | 0.1111 | 1.0000 |
| Claude 3.7 Sonnet | 103 | 21 | 3 to 8 | 812 | 13 | 10.5 | 0.0 | 0.2223 | 1.0000 | 52 | 57.7 | 0.2063 | 1.0000 |
| Claude 4 Opus | 104 | 20 | 4 to 6 | 616 | 3 | 11.0 | -0.0 | 0.1165 | 1.0000 | 32 | 38.3 | 0.1053 | 1.0000 |
| Claude 4 Sonnet | 104 | 22 | 3 to 6 | 618 | 6 | -3.0 | 0.1 | 0.6593 | 1.0000 | 25 | 35.0 | 0.0265 | 1.0000 |
| Claude 4.1 Opus | 104 | 25 | 5 to 6 | 623 | 0 | -12.5 | 0.1 | 0.9026 | 1.0000 | 51 | 43.5 | 0.9635 | 1.0000 |
| Claude Opus 4.5 | 169 | 17 | 1 to 4 | 666 | 132 | -5.0 | 0.0 | 0.8719 | 1.0000 | 22 | 19.2 | 0.8640 | 1.0000 |
| Claude Sonnet 4.5 | 104 | 19 | 4 to 6 | 621 | 0 | -5.5 | 0.0 | 0.7568 | 1.0000 | 39 | 36.3 | 0.7442 | 1.0000 |
| DeepSeek-R1 | 104 | 46 | 1 to 8 | 815 | 3 | 20.0 | 0.4 | 0.1526 | 1.0000 | 108 | 116.1 | 0.2085 | 1.0000 |
| DeepSeek-R1-0528 | 104 | 40 | 6 to 8 | 826 | 1 | 12.0 | 0.0 | 0.2589 | 1.0000 | 102 | 103.8 | 0.4391 | 1.0000 |
| DeepSeek-V3 | 104 | 38 | 2 to 8 | 814 | 0 | 22.0 | 0.2 | 0.1027 | 1.0000 | 80 | 93.6 | 0.0624 | 1.0000 |
| DeepSeek-V3-0324 | 104 | 35 | 3 to 8 | 817 | 0 | -16.0 | 0.0 | 0.8395 | 1.0000 | 93 | 93.1 | 0.5171 | 1.0000 |
| GPT-4 0125 | 104 | 32 | 7 to 8 | 829 | 25 | 6.5 | 0.2 | 0.3623 | 1.0000 | 101 | 100.9 | 0.5273 | 1.0000 |
| GPT-4 0314 | 104 | 39 | 5 to 8 | 758 | 0 | 7.0 | 0.2 | 0.3488 | 1.0000 | 88 | 101.5 | 0.0689 | 1.0000 |
| GPT-4 1106 | 104 | 41 | 7 to 8 | 826 | 24 | 11.5 | 0.2 | 0.2868 | 1.0000 | 102 | 111.7 | 0.1292 | 1.0000 |
| GPT-4 Turbo | 104 | 29 | 6 to 8 | 822 | 25 | -2.0 | -0.1 | 0.5613 | 1.0000 | 84 | 81.6 | 0.6553 | 1.0000 |
| GPT-4o | 104 | 32 | 4 to 8 | 817 | 24 | -6.5 | -0.1 | 0.6643 | 1.0000 | 91 | 91.0 | 0.5195 | 1.0000 |
| GPT-5 | 104 | 20 | 2 to 6 | 616 | 10 | 9.5 | 0.0 | 0.1547 | 1.0000 | 34 | 36.1 | 0.3733 | 1.0000 |
| GPT-5.1-Codex-Max | 168 | 11 | 2 to 4 | 662 | 0 | -7.0 | -0.0 | 0.9787 | 1.0000 | 17 | 12.7 | 0.9667 | 1.0000 |
| Gemini 2.5 Pro Preview | 104 | 27 | 7 to 8 | 830 | 1 | 12.5 | -0.2 | 0.2075 | 1.0000 | 55 | 70.2 | 0.0162 | 1.0000 |
| Grok 4 | 104 | 24 | 2 to 8 | 812 | 112 | 31.5 | -0.0 | 0.0126 | 1.0000 | 55 | 63.1 | 0.1351 | 1.0000 |
| Kimi K2 Thinking | 169 | 24 | 4 to 6 | 1006 | 0 | 6.5 | -0.1 | 0.2572 | 1.0000 | 34 | 38.7 | 0.1825 | 1.0000 |
| Qwen2-72B | 99 | 28 | 1 to 8 | 536 | 9 | -6.0 | 0.0 | 0.6992 | 1.0000 | 76 | 77.0 | 0.4771 | 1.0000 |
| Qwen2.5-72B | 104 | 39 | 2 to 8 | 776 | 11 | 15.0 | -0.1 | 0.1990 | 1.0000 | 90 | 107.4 | 0.0328 | 1.0000 |
| davinci-002 (GPT-3) | 87 | 0 | 1 to 8 | 669 | 286 | no informative task, nothing to test | | | | | | | |
| gpt-3.5-turbo-instruct | 101 | 4 | 1 to 7 | 527 | 12 | 3.0 | -0.0 | 0.2487 | 1.0000 | 7 | 10.0 | 0.2487 | 1.0000 |
| gpt-oss-120b | 104 | 29 | 3 to 6 | 618 | 0 | 3.5 | -0.0 | 0.3907 | 1.0000 | 58 | 56.2 | 0.6489 | 1.0000 |
| o1 | 104 | 35 | 3 to 8 | 812 | 5 | -12.5 | 0.1 | 0.7971 | 1.0000 | 93 | 82.5 | 0.9374 | 1.0000 |
| o1-preview | 104 | 41 | 2 to 8 | 797 | 20 | -17.5 | -0.0 | 0.8473 | 1.0000 | 108 | 94.8 | 0.9629 | 1.0000 |
| o3 | 104 | 22 | 1 to 8 | 760 | 0 | 1.0 | 0.2 | 0.4905 | 1.0000 | 54 | 54.2 | 0.5154 | 1.0000 |
| o4-mini | 103 | 21 | 2 to 8 | 792 | 0 | -5.0 | -0.0 | 0.6715 | 1.0000 | 55 | 50.0 | 0.8151 | 1.0000 |

Configurations in which some tasks have more attempts than the most common number m. Only the first m attempts of each task are tested.

| Agent configuration | m | Tasks with extra attempts | Attempts dropped | Pass rate over first m attempts, tasks with exactly m | Pass rate over first m attempts, tasks with extra attempts |
|---|---|---|---|---|---|
| Claude 3 Opus | 8 | 4 | 25 | 0.245 | 0.000 |
| Claude 3.5 Sonnet (New) | 8 | 3 | 24 | 0.442 | 0.333 |
| Claude 3.5 Sonnet (Old) | 8 | 3 | 24 | 0.366 | 0.083 |
| Claude 3.7 Sonnet | 8 | 5 | 13 | 0.594 | 0.075 |
| Claude 4 Opus | 6 | 1 | 3 | 0.630 | 0.500 |
| Claude 4 Sonnet | 6 | 3 | 6 | 0.600 | 0.167 |
| Claude Opus 4.5 | 4 | 66 | 132 | 0.742 | 0.996 |
| DeepSeek-R1 | 8 | 3 | 3 | 0.474 | 0.208 |
| DeepSeek-R1-0528 | 8 | 1 | 1 | 0.523 | 0.000 |
| GPT-4 0125 | 8 | 4 | 25 | 0.192 | 0.125 |
| GPT-4 1106 | 8 | 3 | 24 | 0.287 | 0.042 |
| GPT-4 Turbo | 8 | 4 | 25 | 0.220 | 0.000 |
| GPT-4o | 8 | 3 | 24 | 0.288 | 0.125 |
| GPT-5 | 6 | 4 | 10 | 0.691 | 0.208 |
| Gemini 2.5 Pro Preview | 8 | 1 | 1 | 0.498 | 0.875 |
| Grok 4 | 8 | 18 | 112 | 0.719 | 0.250 |
| Qwen2-72B | 8 | 3 | 9 | 0.298 | 0.000 |
| Qwen2.5-72B | 8 | 7 | 11 | 0.271 | 0.107 |
| davinci-002 (GPT-3) | 8 | 31 | 286 | 0.000 | 0.000 |
| gpt-3.5-turbo-instruct | 7 | 12 | 12 | 0.012 | 0.000 |
| o1 | 8 | 5 | 5 | 0.500 | 0.650 |
| o1-preview | 8 | 3 | 20 | 0.484 | 0.333 |

Success rate by attempt position, over the attempts used (passes/attempts at that position):

| Agent configuration | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| Claude 3 Opus | 0.221 (23/104) | 0.202 (21/104) | 0.231 (24/104) | 0.221 (23/104) | 0.279 (29/104) | 0.269 (28/104) | 0.202 (21/104) | 0.260 (26/100) |
| Claude 3.5 Sonnet (New) | 0.433 (45/104) | 0.433 (45/104) | 0.433 (45/104) | 0.423 (44/104) | 0.462 (48/104) | 0.433 (45/104) | 0.423 (44/104) | 0.471 (49/104) |
| Claude 3.5 Sonnet (Old) | 0.356 (37/104) | 0.356 (37/104) | 0.317 (33/104) | 0.375 (39/104) | 0.356 (37/104) | 0.394 (41/104) | 0.394 (41/104) | 0.376 (38/101) |
| Claude 3.7 Sonnet | 0.553 (57/103) | 0.544 (56/103) | 0.534 (55/103) | 0.549 (56/102) | 0.569 (58/102) | 0.598 (61/102) | 0.566 (56/99) | 0.561 (55/98) |
| Claude 4 Opus | 0.606 (63/104) | 0.587 (61/104) | 0.577 (60/104) | 0.606 (63/104) | 0.641 (66/103) | 0.639 (62/97) |  |  |
| Claude 4 Sonnet | 0.587 (61/104) | 0.596 (62/104) | 0.606 (63/104) | 0.583 (60/103) | 0.573 (59/103) | 0.590 (59/100) |  |  |
| Claude 4.1 Opus | 0.654 (68/104) | 0.635 (66/104) | 0.635 (66/104) | 0.625 (65/104) | 0.606 (63/104) | 0.631 (65/103) |  |  |
| Claude Opus 4.5 | 0.822 (139/169) | 0.839 (141/168) | 0.849 (141/166) | 0.822 (134/163) |  |  |  |  |
| Claude Sonnet 4.5 | 0.644 (67/104) | 0.635 (66/104) | 0.654 (68/104) | 0.644 (67/104) | 0.641 (66/103) | 0.637 (65/102) |  |  |
| DeepSeek-R1 | 0.452 (47/104) | 0.447 (46/103) | 0.417 (43/103) | 0.369 (38/103) | 0.466 (48/103) | 0.441 (45/102) | 0.465 (47/101) | 0.510 (49/96) |
| DeepSeek-R1-0528 | 0.490 (51/104) | 0.452 (47/104) | 0.510 (53/104) | 0.490 (51/104) | 0.510 (53/104) | 0.519 (54/104) | 0.505 (52/103) | 0.505 (50/99) |
| DeepSeek-V3 | 0.375 (39/104) | 0.365 (38/104) | 0.369 (38/103) | 0.392 (40/102) | 0.392 (40/102) | 0.396 (40/101) | 0.406 (41/101) | 0.423 (41/97) |
| DeepSeek-V3-0324 | 0.433 (45/104) | 0.433 (45/104) | 0.394 (41/104) | 0.461 (47/102) | 0.392 (40/102) | 0.431 (44/102) | 0.392 (40/102) | 0.443 (43/97) |
| GPT-4 0125 | 0.173 (18/104) | 0.192 (20/104) | 0.192 (20/104) | 0.192 (20/104) | 0.192 (20/104) | 0.154 (16/104) | 0.183 (19/104) | 0.218 (22/101) |
| GPT-4 0314 | 0.183 (19/104) | 0.240 (25/104) | 0.221 (23/104) | 0.250 (26/104) | 0.183 (19/104) | 0.228 (23/101) | 0.106 (9/85) | 0.250 (13/52) |
| GPT-4 1106 | 0.269 (28/104) | 0.260 (27/104) | 0.269 (28/104) | 0.308 (32/104) | 0.288 (30/104) | 0.240 (25/104) | 0.279 (29/104) | 0.306 (30/98) |
| GPT-4 Turbo | 0.240 (25/104) | 0.202 (21/104) | 0.192 (20/104) | 0.240 (25/104) | 0.163 (17/104) | 0.250 (26/104) | 0.175 (18/103) | 0.242 (23/95) |
| GPT-4o | 0.288 (30/104) | 0.308 (32/104) | 0.240 (25/104) | 0.269 (28/104) | 0.291 (30/103) | 0.282 (29/103) | 0.307 (31/101) | 0.245 (23/94) |
| GPT-5 | 0.625 (65/104) | 0.663 (69/104) | 0.650 (67/103) | 0.680 (70/103) | 0.667 (68/102) | 0.670 (67/100) |  |  |
| GPT-5.1-Codex-Max | 0.815 (137/168) | 0.810 (136/168) | 0.808 (135/167) | 0.818 (130/159) |  |  |  |  |
| Gemini 2.5 Pro Preview | 0.471 (49/104) | 0.510 (53/104) | 0.481 (50/104) | 0.500 (52/104) | 0.452 (47/104) | 0.519 (54/104) | 0.490 (51/104) | 0.520 (53/102) |
| Grok 4 | 0.577 (60/104) | 0.558 (58/104) | 0.602 (62/103) | 0.612 (63/103) | 0.598 (61/102) | 0.618 (63/102) | 0.630 (63/100) | 0.660 (62/94) |
| Kimi K2 Thinking | 0.716 (121/169) | 0.710 (120/169) | 0.716 (121/169) | 0.722 (122/169) | 0.714 (120/168) | 0.759 (123/162) |  |  |
| Qwen2-72B | 0.162 (16/99) | 0.122 (11/90) | 0.131 (11/84) | 0.133 (10/75) | 0.104 (7/67) | 0.189 (10/53) | 0.205 (9/44) | 0.333 (8/24) |
| Qwen2.5-72B | 0.202 (21/104) | 0.202 (21/104) | 0.194 (20/103) | 0.245 (25/102) | 0.230 (23/100) | 0.208 (20/96) | 0.278 (25/90) | 0.260 (20/77) |
| davinci-002 (GPT-3) | 0.000 (0/87) | 0.000 (0/86) | 0.000 (0/85) | 0.000 (0/85) | 0.000 (0/84) | 0.000 (0/83) | 0.000 (0/83) | 0.000 (0/76) |
| gpt-3.5-turbo-instruct | 0.000 (0/101) | 0.024 (2/83) | 0.000 (0/80) | 0.000 (0/76) | 0.000 (0/73) | 0.015 (1/67) | 0.021 (1/47) |  |
| gpt-oss-120b | 0.529 (55/104) | 0.490 (51/104) | 0.567 (59/104) | 0.515 (53/103) | 0.553 (57/103) | 0.530 (53/100) |  |  |
| o1 | 0.510 (53/104) | 0.548 (57/104) | 0.519 (54/104) | 0.505 (51/101) | 0.485 (49/101) | 0.535 (54/101) | 0.470 (47/100) | 0.526 (51/97) |
| o1-preview | 0.433 (45/104) | 0.385 (40/104) | 0.398 (41/103) | 0.427 (44/103) | 0.408 (42/103) | 0.412 (42/102) | 0.402 (39/97) | 0.457 (37/81) |
| o3 | 0.606 (63/104) | 0.660 (68/103) | 0.644 (65/101) | 0.626 (62/99) | 0.663 (63/95) | 0.711 (64/90) | 0.733 (63/86) | 0.756 (62/82) |
| o4-mini | 0.612 (63/103) | 0.583 (60/103) | 0.614 (62/101) | 0.604 (61/101) | 0.584 (59/101) | 0.580 (58/100) | 0.625 (60/96) | 0.667 (58/87) |

### metr-time-horizon-1.1

| Agent configuration | Tasks | Informative tasks | Attempts per task used | Attempts used | Attempts dropped | S (trend) | S mean under shuffling | p trend | p trend (Holm) | F (failures after first success) | F mean under shuffling | p F | p F (Holm) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Claude 3 Opus (Inspect) | 228 | 44 | 3 to 4 | 895 | 143 | -14.5 | -0.0 | 0.9750 | 1.0000 | 63 | 55.2 | 0.9157 | 1.0000 |
| Claude 3.5 Sonnet (New) (Inspect) | 226 | 42 | 1 to 4 | 884 | 132 | 2.0 | 0.1 | 0.4299 | 1.0000 | 44 | 48.5 | 0.2143 | 1.0000 |
| Claude 3.5 Sonnet (Old) (Inspect) | 223 | 43 | 2 to 4 | 873 | 132 | 7.5 | 0.0 | 0.1763 | 1.0000 | 50 | 55.5 | 0.2110 | 1.0000 |
| Claude 3.7 Sonnet (Inspect) | 228 | 28 | 3 to 4 | 907 | 136 | 1.5 | -0.0 | 0.4340 | 1.0000 | 32 | 30.0 | 0.7440 | 1.0000 |
| Claude 4 Opus (Inspect) | 228 | 38 | 4 | 912 | 456 | -5.0 | 0.1 | 0.7784 | 1.0000 | 46 | 44.0 | 0.6918 | 1.0000 |
| Claude 4.1 Opus (Inspect) | 228 | 27 | 3 to 4 | 911 | 132 | 7.5 | -0.0 | 0.1292 | 1.0000 | 28 | 32.5 | 0.1639 | 1.0000 |
| Claude Opus 4.5 (Inspect) | 228 | 19 | 4 | 912 | 132 | 7.0 | -0.0 | 0.0942 | 1.0000 | 17 | 20.8 | 0.1771 | 1.0000 |
| Claude Opus 4.6 (Inspect) | 228 | 29 | 5 to 6 | 1367 | 24 | -1.0 | 0.1 | 0.5644 | 1.0000 | 51 | 50.5 | 0.5692 | 1.0000 |
| GPT-4 0314 | 147 | 43 | 5 to 6 | 873 | 0 | -19.5 | -0.1 | 0.9391 | 1.0000 | 101 | 87.8 | 0.9665 | 1.0000 |
| GPT-4 1106 (Inspect) | 228 | 36 | 2 to 4 | 897 | 132 | -1.0 | 0.0 | 0.5896 | 1.0000 | 46 | 43.7 | 0.7088 | 1.0000 |
| GPT-4 Turbo (Inspect) | 228 | 32 | 1 to 4 | 900 | 132 | -1.5 | 0.0 | 0.6233 | 1.0000 | 45 | 40.5 | 0.8319 | 1.0000 |
| GPT-4o (Inspect) | 228 | 50 | 4 | 912 | 132 | -9.5 | -0.1 | 0.8869 | 1.0000 | 65 | 58.5 | 0.8854 | 1.0000 |
| GPT-5 (Inspect) | 228 | 28 | 4 | 912 | 144 | -4.5 | -0.0 | 0.7873 | 1.0000 | 32 | 31.8 | 0.5644 | 1.0000 |
| GPT-5.1-Codex-Max (Inspect) | 228 | 32 | 6 | 1368 | 1 | -18.5 | -0.1 | 0.9525 | 1.0000 | 60 | 55.8 | 0.8119 | 1.0000 |
| GPT-5.2 | 228 | 19 | 4 | 912 | 49 | -3.0 | 0.0 | 0.7633 | 1.0000 | 23 | 18.6 | 0.9501 | 1.0000 |
| GPT-5.3-Codex | 228 | 28 | 6 | 1368 | 234 | -24.0 | -0.1 | 0.9886 | 1.0000 | 67 | 54.1 | 0.9956 | 1.0000 |
| Gemini 3 Pro | 228 | 25 | 4 | 912 | 132 | -5.5 | 0.0 | 0.8424 | 1.0000 | 35 | 29.5 | 0.9485 | 1.0000 |
| o1 (Inspect) | 228 | 44 | 4 | 912 | 132 | -4.5 | 0.1 | 0.7402 | 1.0000 | 54 | 49.2 | 0.8552 | 1.0000 |
| o1-preview | 147 | 70 | 2 to 8 | 1133 | 0 | 5.0 | -0.3 | 0.4205 | 1.0000 | 190 | 178.3 | 0.8518 | 1.0000 |
| o3 (Inspect) | 228 | 28 | 3 to 4 | 910 | 134 | -14.5 | -0.1 | 0.9915 | 1.0000 | 45 | 33.8 | 0.9968 | 1.0000 |

Configurations in which some tasks have more attempts than the most common number m. Only the first m attempts of each task are tested.

| Agent configuration | m | Tasks with extra attempts | Attempts dropped | Pass rate over first m attempts, tasks with exactly m | Pass rate over first m attempts, tasks with extra attempts |
|---|---|---|---|---|---|
| Claude 3 Opus (Inspect) | 4 | 72 | 143 | 0.228 | 0.903 |
| Claude 3.5 Sonnet (New) (Inspect) | 4 | 66 | 132 | 0.402 | 0.985 |
| Claude 3.5 Sonnet (Old) (Inspect) | 4 | 66 | 132 | 0.328 | 1.000 |
| Claude 3.7 Sonnet (Inspect) | 4 | 68 | 136 | 0.537 | 0.971 |
| Claude 4 Opus (Inspect) | 4 | 148 | 456 | 0.531 | 0.804 |
| Claude 4.1 Opus (Inspect) | 4 | 66 | 132 | 0.595 | 1.000 |
| Claude Opus 4.5 (Inspect) | 4 | 66 | 132 | 0.724 | 0.996 |
| Claude Opus 4.6 (Inspect) | 6 | 14 | 24 | 0.863 | 0.512 |
| GPT-4 1106 (Inspect) | 4 | 66 | 132 | 0.200 | 0.981 |
| GPT-4 Turbo (Inspect) | 4 | 66 | 132 | 0.166 | 0.992 |
| GPT-4o (Inspect) | 4 | 66 | 132 | 0.242 | 0.992 |
| GPT-5 (Inspect) | 4 | 71 | 144 | 0.699 | 0.944 |
| GPT-5.1-Codex-Max (Inspect) | 6 | 1 | 1 | 0.795 | 0.000 |
| GPT-5.2 | 4 | 13 | 49 | 0.831 | 0.750 |
| GPT-5.3-Codex | 6 | 111 | 234 | 0.862 | 0.764 |
| Gemini 3 Pro | 4 | 66 | 132 | 0.702 | 0.992 |
| o1 (Inspect) | 4 | 66 | 132 | 0.491 | 0.996 |
| o3 (Inspect) | 4 | 68 | 134 | 0.646 | 0.967 |

Success rate by attempt position, over the attempts used (passes/attempts at that position):

| Agent configuration | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| Claude 3 Opus (Inspect) | 0.447 (102/228) | 0.425 (97/228) | 0.425 (97/228) | 0.436 (92/211) |  |  |  |  |
| Claude 3.5 Sonnet (New) (Inspect) | 0.558 (126/226) | 0.569 (128/225) | 0.577 (128/222) | 0.583 (123/211) |  |  |  |  |
| Claude 3.5 Sonnet (Old) (Inspect) | 0.520 (116/223) | 0.484 (108/223) | 0.553 (120/217) | 0.548 (115/210) |  |  |  |  |
| Claude 3.7 Sonnet (Inspect) | 0.667 (152/228) | 0.645 (147/228) | 0.658 (150/228) | 0.677 (151/223) |  |  |  |  |
| Claude 4 Opus (Inspect) | 0.719 (164/228) | 0.706 (161/228) | 0.702 (160/228) | 0.706 (161/228) |  |  |  |  |
| Claude 4.1 Opus (Inspect) | 0.697 (159/228) | 0.706 (161/228) | 0.719 (164/228) | 0.718 (163/227) |  |  |  |  |
| Claude Opus 4.5 (Inspect) | 0.789 (180/228) | 0.803 (183/228) | 0.811 (185/228) | 0.807 (184/228) |  |  |  |  |
| Claude Opus 4.6 (Inspect) | 0.838 (191/228) | 0.846 (193/228) | 0.846 (193/228) | 0.851 (194/228) | 0.820 (187/228) | 0.850 (193/227) |  |  |
| GPT-4 0314 | 0.204 (30/147) | 0.184 (27/147) | 0.190 (28/147) | 0.184 (27/147) | 0.177 (26/147) | 0.152 (21/138) |  |  |
| GPT-4 1106 (Inspect) | 0.430 (98/228) | 0.399 (91/228) | 0.424 (95/224) | 0.442 (96/217) |  |  |  |  |
| GPT-4 Turbo (Inspect) | 0.395 (90/228) | 0.419 (95/227) | 0.396 (90/227) | 0.413 (90/218) |  |  |  |  |
| GPT-4o (Inspect) | 0.478 (109/228) | 0.461 (105/228) | 0.443 (101/228) | 0.456 (104/228) |  |  |  |  |
| GPT-5 (Inspect) | 0.785 (179/228) | 0.776 (177/228) | 0.763 (174/228) | 0.776 (177/228) |  |  |  |  |
| GPT-5.1-Codex-Max (Inspect) | 0.798 (182/228) | 0.794 (181/228) | 0.807 (184/228) | 0.794 (181/228) | 0.781 (178/228) | 0.776 (177/228) |  |  |
| GPT-5.2 | 0.838 (191/228) | 0.820 (187/228) | 0.820 (187/228) | 0.829 (189/228) |  |  |  |  |
| GPT-5.3-Codex | 0.829 (189/228) | 0.820 (187/228) | 0.820 (187/228) | 0.811 (185/228) | 0.811 (185/228) | 0.794 (181/228) |  |  |
| Gemini 3 Pro | 0.798 (182/228) | 0.789 (180/228) | 0.768 (175/228) | 0.789 (180/228) |  |  |  |  |
| o1 (Inspect) | 0.636 (145/228) | 0.640 (146/228) | 0.654 (149/228) | 0.618 (141/228) |  |  |  |  |
| o1-preview | 0.408 (60/147) | 0.395 (58/147) | 0.384 (56/146) | 0.389 (56/144) | 0.479 (69/144) | 0.389 (56/144) | 0.399 (55/138) | 0.463 (57/123) |
| o3 (Inspect) | 0.759 (173/228) | 0.737 (168/228) | 0.728 (166/228) | 0.726 (164/226) |  |  |  |  |

### tau-bench

| Agent configuration | Tasks | Informative tasks | Attempts per task used | Attempts used | Attempts dropped | S (trend) | S mean under shuffling | p trend | p trend (Holm) | F (failures after first success) | F mean under shuffling | p F | p F (Holm) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| gpt-4o-airline | 50 | 26 | 4 | 200 | 0 | -1.0 | -0.1 | 0.5942 | 1.0000 | 38 | 34.4 | 0.8089 | 1.0000 |
| gpt-4o-retail | 115 | 49 | 4 | 460 | 0 | -7.0 | 0.0 | 0.8251 | 1.0000 | 59 | 55.5 | 0.7631 | 1.0000 |
| sonnet-35-new-airline | 50 | 32 | 8 | 400 | 0 | 7.0 | -0.1 | 0.3489 | 1.0000 | 91 | 92.7 | 0.4362 | 1.0000 |
| sonnet-35-new-retail | 115 | 67 | 8 | 920 | 0 | -34.5 | 0.2 | 0.9318 | 1.0000 | 168 | 161.1 | 0.7800 | 1.0000 |

Success rate by attempt position, over the attempts used (passes/attempts at that position):

| Agent configuration | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| gpt-4o-airline | 0.420 (21/50) | 0.440 (22/50) | 0.400 (20/50) | 0.420 (21/50) |  |  |  |  |
| gpt-4o-retail | 0.617 (71/115) | 0.617 (71/115) | 0.600 (69/115) | 0.583 (67/115) |  |  |  |  |
| sonnet-35-new-airline | 0.500 (25/50) | 0.400 (20/50) | 0.440 (22/50) | 0.480 (24/50) | 0.460 (23/50) | 0.460 (23/50) | 0.420 (21/50) | 0.520 (26/50) |
| sonnet-35-new-retail | 0.730 (84/115) | 0.704 (81/115) | 0.704 (81/115) | 0.687 (79/115) | 0.704 (81/115) | 0.609 (70/115) | 0.748 (86/115) | 0.652 (75/115) |

### terminal-bench-2.0

| Agent configuration | Tasks | Informative tasks | Attempts per task used | Attempts used | Attempts dropped | S (trend) | S mean under shuffling | p trend | p trend (Holm) | F (failures after first success) | F mean under shuffling | p F | p F (Holm) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Terminus2__Claude-Opus-4.6 | 89 | 30 | 5 | 445 | 0 | -10.0 | -0.0 | 0.8836 | 1.0000 | 51 | 42.2 | 0.9784 | 1.0000 |
| Terminus2__DeepSeek-V3.2 | 89 | 33 | 5 | 445 | 0 | 0.0 | 0.1 | 0.5244 | 1.0000 | 53 | 51.3 | 0.6481 | 1.0000 |
| Terminus2__GLM-4.7 | 89 | 30 | 5 | 445 | 0 | -4.0 | -0.0 | 0.6999 | 1.0000 | 54 | 48.6 | 0.8659 | 1.0000 |
| Terminus2__GLM-5 | 89 | 32 | 5 | 445 | 0 | 8.0 | -0.1 | 0.1830 | 1.0000 | 45 | 45.4 | 0.5121 | 1.0000 |
| Terminus2__GPT-5.3-Codex | 89 | 32 | 5 | 445 | 0 | 9.0 | -0.1 | 0.1655 | 1.0000 | 40 | 46.2 | 0.1268 | 1.0000 |
| Terminus2__Kimi-k2.5 | 89 | 35 | 5 | 445 | 0 | -6.0 | 0.0 | 0.7623 | 1.0000 | 51 | 50.4 | 0.5840 | 1.0000 |
| Terminus2__Minimax-m2.5 | 89 | 29 | 5 | 445 | 0 | 8.0 | -0.1 | 0.1850 | 1.0000 | 36 | 41.1 | 0.1518 | 1.0000 |

Success rate by attempt position, over the attempts used (passes/attempts at that position):

| Agent configuration | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Terminus2__Claude-Opus-4.6 | 0.685 (61/89) | 0.596 (53/89) | 0.629 (56/89) | 0.618 (55/89) | 0.618 (55/89) |
| Terminus2__DeepSeek-V3.2 | 0.371 (33/89) | 0.404 (36/89) | 0.438 (39/89) | 0.382 (34/89) | 0.382 (34/89) |
| Terminus2__GLM-4.7 | 0.382 (34/89) | 0.303 (27/89) | 0.292 (26/89) | 0.326 (29/89) | 0.348 (31/89) |
| Terminus2__GLM-5 | 0.506 (45/89) | 0.517 (46/89) | 0.494 (44/89) | 0.539 (48/89) | 0.539 (48/89) |
| Terminus2__GPT-5.3-Codex | 0.596 (53/89) | 0.663 (59/89) | 0.663 (59/89) | 0.674 (60/89) | 0.640 (57/89) |
| Terminus2__Kimi-k2.5 | 0.404 (36/89) | 0.449 (40/89) | 0.449 (40/89) | 0.449 (40/89) | 0.371 (33/89) |
| Terminus2__Minimax-m2.5 | 0.416 (37/89) | 0.404 (36/89) | 0.416 (37/89) | 0.427 (38/89) | 0.449 (40/89) |

### Totals

- Agent configurations loaded: 63. Configurations tested: 62. Configurations with the test declared not valid or with no informative task: 1.
- Tests run (two per tested configuration): 124.
- Raw p-values at or below 0.05: 5 of 124. Expected by chance if every null hypothesis held: 6.2.
- Holm-adjusted p-values at or below 0.05: 0 of 124.

## 5. A change made after the first run

The first version of the runner tested every recorded attempt. On the METR and
tau-bench data (the Terminal-Bench files were still being fetched) one
configuration, METR 1.0 Grok 4, stood out on both statistics. Looking at why:
18 of its 104 tasks have more than the usual 8 runs (9 to 34), and over their
first 8 runs those tasks passed at a rate of 0.250 against 0.719 for the tasks
with exactly 8. Extra runs concentrated on tasks that had mostly failed is the
pattern that scheduling extra attempts after failures produces. When that
happens the early positions hold failures by selection, passes can only appear
late, and shuffling the full sequence gives a false alarm even when attempts
are independent. `tests/fieldaudit/test_permtests.py` reproduces this on
synthetic independent data. Run separately with the same generator, the
full-sequence trend test rejected at the 5% level in 89 of 100 datasets and
the truncated test in 5 of 100.

The files do not say why those tasks have extra runs, so whether this happened
is not known. Under the interpretation rules for this audit a test is not
reported where its validity cannot be defended, so:

- the runner now tests only each task's first m attempts, m being the most
  common number of attempts per task in the configuration;
- the full-sequence p-values are not reported for any configuration;
- this rule was written after seeing the first run. It was applied uniformly
  to all 63 configurations and not tuned further. With it, Grok 4 has a raw
  trend p-value of 0.0126 and a failures-after-first-success p-value of
  0.1351, neither significant after correction.

The truncation is itself only valid if the first m runs of every task were made
whatever their outcomes. If failed or errored runs were removed and replaced by
later ones, start order no longer reflects the original design. The files
cannot settle this.

The design table for METR 1.1 also shows many configurations where tasks with
extra runs passed at a much higher rate over the first m runs. Those are 66
tasks, the same count in most configurations, that were given 6 runs where the
rest were given 4. That is a planned difference between task suites, not
scheduling after outcomes, and it is the reason the success rate by position is
reported only over the attempts used.

## 6. Limits

1. Power. The simulations in `docs/statistics.md` section 6 suggest 50 tasks
   of 5 attempts detect moderate carryover most of the time and 20 tasks only
   strong carryover. The tau-bench and Terminal-Bench configurations have 50 to
   115 tasks, of which 26 to 67 are informative. A small order effect in any
   one of them would probably be missed. No power calculation was run for the
   exact shapes of these data.
2. Overlap. In the METR data most same-task runs are concurrent. A null result
   there says little about carryover.
3. A leak present from the first attempt raises every attempt equally and is
   invisible to these tests (`docs/statistics.md`, section 6, limit 2).
4. The correction is over 124 tests, 102 of which come from the source with the
   least power. A correction within the 22 tau-bench and Terminal-Bench tests
   alone would change nothing here: their smallest raw p-value is 0.1268.
5. Coverage. Three sources, and 7 of 76 submissions for one of them. This is
   not a survey of the field.
6. Outcome coding. A Terminal-Bench trial with no verifier result is a fail. A
   METR run that ended on a usage limit keeps the score in the file.
7. Fresh environments were not verified for any source. What is recorded is in
   section 3.
