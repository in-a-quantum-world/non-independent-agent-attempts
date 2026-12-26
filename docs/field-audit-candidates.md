# Field audit: candidate public sources

Status: search carried out on 26 December 2026 for item 1.2 point 4 of
`docs/protocol-amendments.md`. This is a first pass, not a systematic review.
It covers the sources named in the workstream brief and what a web, GitHub and
Hugging Face search turned up in one session.

## What a source needs

The two tests in `docs/statistics.md` section 6 need, for one agent
configuration:

1. several attempts on the same task,
2. the order in which the attempts were run, from a run index that follows time
   or from start times,
3. every attempt recorded, whatever its outcome. If later attempts were run
   only because earlier ones failed, shuffling the order is not a valid null.

A source is also more informative if attempts on the same task ran one after
another. Two attempts that overlap in time cannot pass state from one to the
other, so on such data the tests can still reject exchangeability but say
little about carryover.

"Verified" below means I read the file, the code or the page in this session.
"Not verified" means the point rests on a description I could not check.

## Summary

| Source | Verdict |
|---|---|
| tau-bench historical trajectories | Usable with caveats. Analysed. |
| METR time horizon run data (`eval-analysis-public`) | Usable with caveats. Analysed. Most same-task runs overlap in time. |
| Terminal-Bench 2.0 leaderboard submissions | Usable with caveats. Seven of 76 submissions analysed. Same-task trials mostly ran one after another. |
| Holistic Agent Leaderboard traces (`agent-evals/hal_traces`) | Not usable in this audit. |
| HAL reliability study (K = 5 runs per task) | Not usable: per-run data not found in public. |
| SWE-bench `experiments` (Lite, Verified, Multimodal) | Not usable: one recorded attempt per task. |
| SWE-bench Pro submissions | Not assessed beyond a search. No per-attempt repeated data found. |
| tau2-bench leaderboard trajectories | Possibly usable. Not fetched. |
| SWE-rebench (leaderboard dataset and OpenHands trajectories) | Not usable as published: no run order. |
| Inspect `.eval` log archives | No open archive with repeated epochs found. |
| Epoch AI Benchmarking Hub download | Not established. Not fetched. |
| Aider polyglot leaderboard | Not usable: two-try design and no per-exercise data found. |

## Detail per source

### 1. tau-bench historical trajectories

- URL: https://github.com/sierra-research/tau-bench, directory
  `historical_trajectories/`. Commit read:
  `59a200c6d575d595120f1cb70fea53cef0632f6b`.
- Licence: MIT (verified, `LICENSE` in the repository).
- A row: one trial of one task. Fields `task_id`, `trial`, `reward` (0 or 1),
  `info`, `traj`.
- Several attempts per task per agent: yes (verified). Four files, one per
  model and domain. GPT-4o: 4 trials on each of 50 airline and 115 retail
  tasks. Claude 3.5 Sonnet (new): 8 trials on each of the same tasks.
- Order: a trial number, no timestamps (verified). In `tau_bench/run.py` at
  that commit, trial `i` runs every task in a thread pool and the pool is
  joined before trial `i + 1` starts. For files produced by that script the
  trial number is therefore a time order, and attempts on one task do not
  overlap. Whether the published files came from one invocation of that script
  is not recorded (not verified).
- Fresh environments: the script builds a new environment object for every
  task run (`isolated_env = get_env(...)`, verified in the code). The
  environments are simulated databases held in memory. The README does not
  state a freshness guarantee in words.
- Size: 4 files, about 52 MB, 1,980 trials.
- Verdict: **usable with caveats.** The caveats are the unverified provenance
  of the trial numbers and the small number of configurations (4).

### 2. METR time horizon run data

- URL: https://github.com/METR/eval-analysis-public, files
  `reports/time-horizon-1-0/data/raw/runs.jsonl` and
  `reports/time-horizon-1-1/data/raw/runs.jsonl`. Commit read:
  `52cb829c7a2efb2d659285c4b1768d191d97f8d2`.
- Licence: none stated. There is no licence file in the repository at that
  commit (verified). The data are used here for analysis only and nothing is
  redistributed.
- A row: one run of one agent on one task. Fields include `alias` (public
  model name), `task_id`, `run_id`, `scaffold`, `score_binarized`,
  `started_at`, `completed_at`, `fatal_error_from`.
- Several attempts per task per agent: yes (verified). 41,629 rows in the 1.0
  file and 24,008 in the 1.1 file, typically 4 to 8 runs per task per model.
  1,707 run ids appear in both files.
- Order: start and completion times in milliseconds (verified). 16,059 rows of
  the 1.0 file and 1,056 rows of the 1.1 file have no start time. Almost all of
  these belong to the SWAA task suite.
- Fresh environments: not stated in the repository README (verified that it is
  not stated). The accompanying paper is the place to check. I did not.
- Size: 24 MB and 15 MB.
- Points that limit the tests (all verified from the files):
  - Same-task runs mostly ran at the same time. Of consecutive same-task pairs,
    14,764 of 21,282 (1.0) and 16,084 of 17,788 (1.1) overlap in time. In the
    1.1 file the median time between the first and last start on a task is
    under one second. Start order is then mostly launch order within a batch.
  - The number of runs per task is unequal within a model, and the files do not
    say why some tasks have more runs.
  - Runs that ended on a usage limit are present and scored (3,816 rows in 1.0).
    Whether runs that failed for infrastructure reasons were removed and
    replaced is not recorded.
- Verdict: **usable with caveats.** The tests can be run and are valid as tests
  of exchangeability on the first fixed number of runs per task. They have
  little power against carryover because of the overlap.

### 3. Terminal-Bench 2.0 leaderboard submissions

- URL: https://huggingface.co/datasets/harborframework/terminal-bench-2-leaderboard,
  directory `submissions/terminal-bench/2.0/`. Revision read:
  `572b2614be2c0cb2527e14f5b1e4026f1072e6c1`.
- Licence: Apache-2.0 (dataset card, verified).
- A row: one trial directory with a `result.json` holding `task_name`,
  `started_at`, `finished_at`, the verifier reward and any exception, plus the
  agent's trajectory and logs.
- Several attempts per task per agent: yes. The dataset card requires at least
  five trials per task (verified on the card, and in the seven submissions
  fetched).
- Order: start and finish times per trial (verified).
- Fresh environments: each job's `config.json` records the environment type and
  whether the sandbox is deleted after a trial. Six of the seven submissions
  fetched record `"delete": true` and one records `"delete": false` (verified).
  This is the submitter's configuration as recorded. It is not an independent
  check of what state survived.
- Size: 76 submission directories, about 122 GB in total, most of it
  trajectories. Only `result.json` and `config.json` files are needed.
- Points that limit the tests:
  - Trials run concurrently (4 to 32 at a time in the seven configurations
    read), but the five trials of one task mostly ran one after another: 45 of
    2,492 consecutive same-task pairs overlap in time (verified). Of the three
    sources this is the one where the tests say most about carryover.
  - Three of the seven configurations record automatic retries after
    exceptions.
  - Submissions are made by the teams that built the agents. The maintainers
    have written about integrity problems in some submissions
    (https://www.tbench.ai/news/leaderboard-integrity-update). Nothing in this
    audit tests for that and no claim is made about any submission.
  - The host limits anonymous clients to a few hundred API requests per five
    minutes, so fetching all 76 submissions takes several hours.
- Scope chosen: the seven submissions that use the benchmark's reference agent
  (directory names starting `Terminus2__`). This was chosen before looking at
  any outcome, because one harness across several models is the cleanest
  subset. The other 69 submissions were not fetched.
- Verdict: **usable with caveats.**

### 4. Holistic Agent Leaderboard traces

- URL: https://huggingface.co/datasets/agent-evals/hal_traces
- Licence: none stated. The dataset has no card (verified).
- A row: one zip archive per run of one agent and model on a whole benchmark.
  381 files, over 100 GB (verified from the file listing).
- Several attempts per task per agent: not by design. Most agent, model and
  benchmark combinations appear once. A few appear twice with different Unix
  timestamps in the file name, with no statement of why the run was repeated.
  A second run made because the first one had a problem is not a replicate.
- Order: a timestamp in each file name. Per-task times inside the archives were
  not checked.
- Fresh environments: not stated on the dataset page.
- Not verified: the content and format of the archives. I did not download any,
  because each is large and the replication structure already rules the source
  out.
- Verdict: **not usable in this audit.** Too few replicates, undocumented
  reason for the repeats, and archives of gigabytes each.

### 5. HAL reliability study

- URL: https://arxiv.org/abs/2602.16666 and the dashboard at
  https://hal.cs.princeton.edu/reliability/
- The paper states that each task is run K = 5 times, on GAIA and on a tau-bench
  airline subset. This is the right shape of data.
- The dashboard offers no per-run download and the part of the paper I read
  names no data repository (verified for the dashboard page and for the first
  100,000 characters of the paper's HTML; the appendices were not read).
- Verdict: **not usable: per-run data not found.** Worth asking the authors.

### 6. SWE-bench `experiments`

- URL: https://github.com/SWE-bench/experiments
- A row: one submission's prediction, log and trajectory for one task instance.
- Several attempts per task per agent: no. The repository's instructions expect
  one prediction per instance. Systems that try several candidates internally
  report the one they selected (verified on the repository's front page; the
  submission directories were not cloned).
- Order: only a date in the submission directory name.
- Licence: not stated on the page read.
- Verdict: **not usable.** One recorded attempt per task. Different submissions
  on the same task are different agents, not repeated attempts.

### 7. SWE-bench Pro

- A web search found the paper (https://arxiv.org/abs/2509.16941) and forks of
  the `experiments` repository, and no public store of repeated per-instance
  attempts. Not examined further.
- Verdict: **not assessed.** Nothing found that fits.

### 8. tau2-bench leaderboard trajectories

- URL: https://github.com/sierra-research/tau2-bench
- The submission guide recommends at least 4 trials per domain and says that
  trajectory files are uploaded by the maintainers to a public S3 bucket
  (`s3://sierra-tau-bench-public/submissions/<submission>/trajectories/`)
  rather than committed to the repository (verified in the guide).
- Not verified: whether the simulation records carry a trial index, a seed or
  timestamps, and whether the bucket can be listed anonymously. I did not try
  the bucket.
- Verdict: **possibly usable, not fetched.** This is the most promising source
  not analysed here. It would add many models on one harness.

### 9. SWE-rebench

- URLs: https://huggingface.co/datasets/nebius/SWE-rebench-leaderboard (CC-BY-4.0)
  and https://huggingface.co/datasets/nebius/SWE-rebench-openhands-trajectories
  (CC-BY-4.0, 67,074 trajectories, about 2 GB).
- The leaderboard dataset holds task definitions, not run results (verified
  from the schema on the card).
- The trajectories dataset has a `resolved` flag and a `trajectory_id` per row.
  Its card lists no run index and no timestamp (verified on the card; the
  parquet file was not downloaded). Whether one instance appears in several
  rows for the same model is not stated.
- Verdict: **not usable as published.** No field orders the attempts.

### 10. Inspect `.eval` log archives

- Inspect logs can hold several epochs per sample with times, so the format
  fits. A search found no open bulk archive of agentic evaluation logs with
  repeated epochs. One Hugging Face dataset of Inspect logs
  (`l2-bench/l2-bench-inspect-ai-logs`) is gated behind a contact-details
  form and was not accessed.
- Verdict: **none found.** The METR 1.1 file above is the nearest thing: most
  of its runs come from Inspect scaffolds, already flattened to one row per run.

### 11. Epoch AI Benchmarking Hub

- URL: https://epoch.ai/benchmarks/use-this-data (CC-BY-4.0 for Epoch's own
  data). A CSV archive is offered for download.
- The page does not say whether the archive holds per-sample outcomes of
  repeated runs or only aggregate scores (verified that it does not say). The
  archive was not downloaded.
- Verdict: **not established.** Worth one look.

### 12. Aider polyglot leaderboard

- URL: https://aider.chat/docs/leaderboards/
- The leaderboard reports a pass rate after a first and after a second try. If
  the second try is made only after a failed first try, which the two reported
  rates suggest but the page read does not state, the design is
  retry-until-success and the tests are invalid for it by construction. No
  per-exercise results were found on the page.
- Verdict: **not usable.**

## What the search shows

Public data with repeated, ordered attempts by one agent configuration exists
but is thin. Three sources could be analysed. In the largest of them the
repeated attempts were mostly run in parallel, which is the natural way to run
a benchmark quickly and also the way that leaves the least room for carryover
between attempts and the least power for these tests. None of the three
sources publishes a statement, checked by someone other than the submitter, of
what was reset between attempts.

Results are in `fieldaudit/RESULTS.md`.
