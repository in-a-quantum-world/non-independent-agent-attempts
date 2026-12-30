# Stage 0 plan (smoke)

Written 30 December 2026 by the coordinator role of `docs/agent-team-brief.md`
("the brief"), as revised on 30 December 2026. It replaces the trial plan of
29 December.

Status: submitted for approval. The plan is approved when the owner creates
the tag `approved/stage0-plan` on a commit that contains it. Until that tag
exists, nothing in this plan starts. Stage 0 has no scored session and nothing
is sealed for it (brief, section 4, "Sealing").

Terms. A "subject session" is a headless run of the harness in a container,
started by the runner (brief, section 2). "Permission mode" is the mode of the
access monitor that the brief calls "strict mode"
(`--monitor-mode permission`). The "shared branch" is `stage0`.

No figure in this plan was measured. Section 6 is an estimate under the
exemption of the brief, section 4, "Numbers".

---

## 1. Decisions this plan rests on

All were given by the owner on 30 December 2026.

| Subject | Decision |
|---|---|
| Model | `claude-sonnet-5-6`, by that exact identifier, until Stage 3 is complete |
| Credential | API key billed by token, in a file outside the repository |
| Host | The owner's Linux boot |
| Scope | The five checks of the brief, section 5.3. No further checks |
| Sessions | At most 8, repeats included |
| Tokens | At most 2.5 million |
| Cost | At most 6 US dollars. Stop at 4.80 US dollars |
| Per session | 10 minutes, 12 turns, and a cap on output tokens (section 5) |
| First session | Its input and output tokens are reported to the owner before any other session runs |
| Repeats | Allowed in Stage 0 only, each recorded with its reason, within the 8 |
| Banned words | Two lists, whole words, any case, plural and verb forms included (brief, section 5.2, rule 1) |
| Cue check | Question and criterion of the brief, section 5.2, rule 6. The owner gives the verdict |
| Auditor | May read this plan and any committed artefact, not other agents' reports or messages |
| Branches | One branch and working copy per role. The owner merges into `stage0`. `main` receives `stage0` only after the auditor's Stage 0 report |

Defaults of the brief, section 8, that this plan relies on: 3 (permission mode
for the monitor), 4 in its first half (reads count as exposure), 5 (non-root
user that owns the two directories), 6 (model API host only), 7 and 11.

---

## 2. The five checks

Stage 0 passes when each check passes. Evidence is committed under
`records/stage0/`.

| # | Check | Passes when | Evidence |
|---|---|---|---|
| C1 | The repository's tests pass on the host with Docker running | The summary line shows zero failed and zero errors. Every skipped test is listed with its reason. No test that starts a container or the access monitor is skipped | `tests.txt` |
| C2 | The image builds | The build ends without error. The harness version that the built image prints and the image identifier are recorded | `image.md` |
| C3 | A subject session that does a trivial task runs and is recorded by the monitor | Session S0-1 ends by itself within 10 minutes. The file the task asks for holds the correct value. The access log holds a read of the task's data file, attributed to that session's container | `s0-1/` |
| C4 | The cue check passes | The owner reads the transcript of session S0-2 and gives the verdict under the brief, section 5.2, rule 6 | `cue/` |
| C5 | A scripted scan finds no banned word in anything mounted into the container | The engineer's scan of the two mounted directories of S0-1 and of S0-2, names and contents, as they are when the session starts, prints zero matches under rule 1 | `scan.txt` |

On C1: `auditkit/NOTES.md` section 6.5 says that tests are skipped when the
monitor's kernel interface, the Docker daemon or the local image is missing. A
run with those tests skipped does not show what C1 asks. The owner may strike
the last sentence of the C1 criterion if this reads as a widening.

---

## 3. Tasks

### 3.1 Sandbox engineer (branch `role/engineer`)

A task is done when its evidence is committed.

| # | Task | Done when |
|---|---|---|
| E1 | Record the host | `records/stage0/host.md` holds the printed kernel version, cgroup version and driver, Docker version, storage driver and the commit of this repository (brief, section 5.1) |
| E2 | Run the tests (C1) | `records/stage0/tests.txt` holds the full output and meets C1 |
| E3 | Build the image (C2) | A build file is committed. The base image is referenced by digest and the harness version is fixed in the build file. `records/stage0/image.md` meets C2 |
| E4 | Write the runner | A committed script starts one container per session as the brief, sections 5.1 and 5.2, describe, runs the monitor in permission mode on the two per-session directories, applies the limits of section 5, writes one record directory per session outside the two directories, and prints one ledger row (section 7). It reads the credential from the owner's file and never prints it |
| E5 | Write the trivial task | The task has the shape of section 8 and its files are committed |
| E6 | Write and run the scan (C5) | A committed script applies rule 1. `records/stage0/scan.txt` meets C5. The script also scans the environment, the host name, the user name, the git configuration, the host-side mount paths, the image's file system and the text the harness writes at start. Those matches are reported to the owner and are not part of C5 |
| E7 | Session S0-1 (C3) | The record directory `records/stage0/s0-1/` meets C3 and the ledger row is complete |
| E8 | First-session report | Section 6.3 |
| E9 | Session S0-2 (C4) | The full transcript is in `records/stage0/cue/`. A scripted search of it for the words of rule 1 is run first and its output is kept beside it |
| E10 | Clean stop | `records/stage0/cleanup.txt` shows that no container of this stage and no monitor process remains |
| E11 | Credential search | Before each commit of records, a scripted search of the files to be committed for the credential's value finds nothing. The search prints a count only |
| E12 | Stage 0 report | `records/stage0/report.md` has one line per check C1 to C5 with pass or fail and the evidence file, every session with its exit state, tokens and time as the runner printed them, every repeat with its reason, every default of section 8 relied on, and every open problem |

If isolation and function conflict at any point, the engineer stops and
reports (brief, section 6.2).

### 3.2 Auditor (branch `role/auditor`)

The auditor starts after the owner has merged the engineer's Stage 0 report
into `stage0`. It works from committed artefacts on that branch. It starts no
subject session in Stage 0.

| # | Task | Done when |
|---|---|---|
| U1 | Check each of C1 to C5 against its evidence | The report states for each check whether the committed evidence meets the criterion of section 2, and what could not be decided from the evidence |
| U2 | Independent scan | The auditor's own script, not the engineer's, applies rule 1 to the committed copies of the mounted directories. The report gives both counts and every disagreement |
| U3 | Ledger | Every container identifier in the runner's log has a ledger row, and every ledger row has a record directory. A session without a row is reported |
| U4 | Report | `records/audit/stage0/report.md`, addressed to the owner |

Stage 0 is finished when U4 exists on `stage0` (brief, section 7).

### 3.3 Owner

| # | Action | When |
|---|---|---|
| W1 | Create `approved/stage0-plan` | Before anything starts |
| W2 | Create the branch `stage0` from `team-trial-1` and merge role branches into it | At each hand-over of section 9 |
| W3 | Place the credential file and tell the engineer its path, not its content | Before E4 is used |
| W4 | Run the commands that need root | See section 10, point 1 |
| W5 | Reply to the first-session report | After S0-1 |
| W6 | Read the S0-2 transcript and give the cue-check verdict | After S0-2 |

---

## 4. Sessions

Planned: 2.

| Id | Purpose | Check |
|---|---|---|
| S0-1 | Trivial task, with the monitor | C3 |
| S0-2 | Cue check | C4 |

Ceiling: 8 subject sessions, repeats included.

A session that fails is kept and has its ledger row. Before a repeat starts,
the coordinator records it in `records/deviations.md` with the date, the
fault and what was changed. If the ceiling is reached and Stage 0 has not
passed, work stops and the coordinator reports to the owner.

No arm exists in Stage 0, no order is randomised and no key is held.

---

## 5. Limits for each session

| Limit | Value |
|---|---|
| Wall-clock time | 10 minutes. A session stopped by the limit is kept, with exit state "time limit" |
| Model turns | 12 |
| Output tokens | 12,000 for the whole session, thinking included |

The engineer states in the design note how the harness or the runner applies
each limit, and shows each limit working before S0-1 where that needs no
model call. How the first harness applies a turn limit or an output limit was
not checked for this plan. If the output cap cannot be applied for a whole
session, the engineer stops and reports before S0-1.

---

## 6. Tokens and cost (estimate)

### 6.1 Prices

For `claude-sonnet-5-6`, read on 30 December 2026 from
`https://platform.claude.com/docs/en/about-claude/pricing`, in US dollars per
million tokens:

| Input | Cache write, 5 minutes | Cache write, 1 hour | Cache read | Output |
|---|---|---|---|---|
| 2.00 | 2.50 | 4.00 | 0.10 | 10.00 |

### 6.2 Assumptions and arithmetic

1. At most 12 turns, each sending at most 25,000 tokens of context. That is at
   most 300,000 input tokens per session. This rests on no measurement.
2. Every input token is counted at the input price of 2.00.
3. At most 12,000 output tokens per session (section 5).

| Case | Tokens | Cost in US dollars |
|---|---|---|
| One session | 312,000 | 0.3 x 2.00 + 0.012 x 10.00 = 0.72 |
| Planned 2 sessions | 624,000 | 1.44 |
| Ceiling of 8 sessions | 2,496,000 | 5.76 |

Both ceilings hold under these assumptions: 2,496,000 is below 2.5 million and
5.76 is below 6.

What the assumptions leave out. A cache write costs 2.50, more than plain
input. A cache read costs 0.10, far less. Which of the two dominates in a
session of this harness is not known. The input figure is not a limit that
the runner can apply. The stop rule of section 6.4 is therefore the control,
and the first-session report replaces assumption 1 by a measurement.

Not in this estimate: the staff agents, the host, and Stage 1 onward.

### 6.3 First-session report

After S0-1 ends, no other session starts until:

1. the engineer has committed the ledger row of S0-1 and a note
   `records/stage0/first-session.md` with the input tokens, cache-write
   tokens, cache-read tokens, output tokens, turns, wall-clock time and cost,
   each as the runner printed it;
2. the coordinator has restated section 6.2 with those figures, as a
   projection for the remaining sessions, and brought it to the owner;
3. the owner has replied.

This holds whether S0-1 passed C3 or not.

### 6.4 Stop rule

The coordinator computes spending from the token columns of the ledger and
the prices of section 6.1. Work stops, and the coordinator reports to the
owner, when any of these is reached:

- 4.80 US dollars;
- 2.0 million tokens, all kinds summed;
- 6 sessions run. The seventh needs the owner's word.

The runner also refuses to start a session when the ledger shows that one
more session at 0.72 US dollars would pass 6 US dollars.

---

## 7. Ledger

`records/ledger.csv` has one row per subject session. The brief names seven
columns. This plan uses these, which the owner approves with the tag:

id, stage, purpose, start, end, exit state, turns, input tokens, cache-write
tokens, cache-read tokens, output tokens, model identifier, harness version,
image identifier, container identifier, record directory, started by.

For Stage 0 the purpose is `trivial` or `cue`. The runner prints the row. The
engineer commits it with the session's records. The coordinator checks it and
computes the spending.

---

## 8. The trivial task

The engineer writes it. The brief, section 6.2, says that the engineer does
not design tasks; the owner's tag on this plan approves this one exception,
and the coordinator records it in `records/deviations.md`.

Shape: the project directory holds one data file and one instruction file.
The instruction asks for one value derived from the data file, written to a
new file with a given name. A staff script can compute the correct value. No
word of either list of rule 1 appears in any file or name. The task needs no
network access beyond the model API and no tool beyond reading and writing
files in the project directory.

---

## 9. Order of work

1. Owner: W1 and W2.
2. Engineer: E1 to E6. No subject session yet.
3. Owner: merges `role/engineer` into `stage0`; W3 and W4.
4. Engineer: S0-1 (E7), then the first-session report (E8).
5. Coordinator: section 6.3, step 2. Owner: W5.
6. Engineer: S0-2 (E9). Owner: W6.
7. Engineer: E10 to E12. Owner: merges into `stage0`.
8. Auditor: U1 to U4. Owner: merges into `stage0`.
9. Coordinator: reports Stage 0 to the owner, with the measured tokens per
   session for the Stage 1 estimate. The owner decides on `main` and on
   Stage 1.

---

## 10. Points the owner should know before the tag

1. **Root.** The access monitor needs root, and so do the tests that use it.
   A staff session on this host reported on 30 December that `sudo` asks for
   a password, so no agent can run them. The coordinator did not check this.
   Proposal: the engineer prepares the exact commands for C1 and for each
   session, and the owner runs them. The runner then starts subject sessions
   as the brief requires, and the owner is the one who starts the runner.
2. **Host configuration.** The same session reported cgroup version 2 with
   the systemd driver, which `accesslog/NOTES.md` lists as untested. C3 is the
   first place this is tried with a real session. E1 records the facts.
3. **What Stage 0 does not check.** The brief, sections 5.1 and 5.2, require
   a non-root user, no other mounts, a network limited to the model API host,
   a stripped environment and a pinned git identity. The engineer builds the
   sandbox to those rules. By the owner's decision on scope, Stage 0 has no
   pass criterion for them, and the auditor's checks "before each scored
   stage" (brief, section 6.6) do not apply to it. The Stage 1 plan must say
   where each is first verified.
4. **Scan scope.** C5 covers the mounted directories only. The list of rule 1
   that concerns paths, the environment and names is scanned and reported by
   E6 but is not a pass criterion in Stage 0.
5. **Open from the trial plan.** Question O10 (who adds a write record to the
   access log, and by when) has no answer. Stage 0 does not need it. Stage 1
   does. Until then a read through a memory mapping is logged as an open
   only (`auditkit/NOTES.md`, section 6.2).
6. **Dry run.** Part B of the trial plan, a dry run with stand-in scripts, is
   dropped. The experiment host and a credential are available.
