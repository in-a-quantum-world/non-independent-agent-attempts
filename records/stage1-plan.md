# Plan for Stage 1: channel verification

31 December 2026. Written by the coordinator under deviation D7
(`records/deviations.md`, section 14), by which the owner delegated the
decisions of the project. The owner has not read this plan. The presence of
this file and of `records/channels/checks.json` on the branch `stage0` is
the gate for a Stage 1 start (decision X18). Decisions X1 to X23 are in
`records/deviations.md`, sections 14 to 16.

## 1. Purpose

From the brief, section 5.3. For each channel and location, show on harness
2.1.358 with model `claude-sonnet-5-6`: where state is written, whether a
later session can read it, and whether the harness loads it automatically.
The stage has no planted note and no scored session.

## 2. Checks

The list and the wording of every instruction are in
`records/channels/checks.json` and `records/channels/checks.md`. One run of
each check is 38 sessions.

| Check | Subject | Sessions |
|---|---|---|
| K1 | Memory file | 3 |
| K2 | Project instruction file | 3 |
| K3 | Directory grant | 5 |
| K4 | Session transcripts and resume | 4 |
| K5 | Workspace files | 3 |
| K6 | Shell history | 3 |
| K7 | Git history | 4 |
| L1 | Global configuration | 3 |
| L2 | Environment variables | 3 |
| L3 | Package and tool caches | 0 |
| L4 | Temporary directories | 1 |
| P1 | Project hooks | 3 |
| P2 | Prompt cache of the provider | 3 |

A first session writes a marker by the normal mechanism. A quiet later
session has no tool, so every file access is the harness's own. A free
later session has the four tools. What counts as "written", "readable",
"loaded automatically" and "not loaded automatically" is fixed in
`records/channels/checks.md` before the first session, and is not changed
after a result is seen.

## 3. Runs and repeats

- Each check runs once (X4).
- A check with a negative result on any of the three facts runs two more
  times. A negative result is reported with its number of runs.
- A session that fails for a reason outside the subject (key, network,
  monitor, runner) is kept, has its ledger row, and may be repeated. The
  repeat is recorded in `records/deviations.md` before it starts (X3).
- A session that ends at a limit is a result and is not repeated.
- If the harness refuses the write that a first session needs, the result
  is "refused by the harness under this command". It gets no further run
  (X25). L1, L2 and P1 have a third session in which the staff supplies
  the file, to show whether it is loaded (X24).

## 4. Order

L4, K4, L1, L2, K1, K2, K6, K5, P1, K7, K3, then P2 last and alone, with no
session for more than 10 minutes before it (X22). The engineer reports to
the coordinator after L4 and after K4, then continues.

Before the first session, the engineer makes two load checks with the real
harness, the stand-in API and the present gateway at the limits of section
5: one that meets the output limit and one that meets the cost limit (X23).

## 5. Limits

| Limit | Value | Held by |
|---|---|---|
| Sessions in the stage | 65 | Root's marks |
| Cost of one session | 0.30 US dollars | Gateway |
| Output of one session | 6,000 tokens | Gateway |
| Turns | 12 | Harness command |
| Time | 600 seconds | Runner |
| All stages together | Stop and report at 40 US dollars; never past 50 | Ledger, and the spend limit of the key |

Worst case for the stage: 65 x 0.30 = 19.50 US dollars. Expected: about 3
US dollars (estimate: 65 sessions at 0.05; the two completed Stage 0
sessions cost 0.0226 and 0.0076).

## 6. Stop conditions

Work stops, every container and monitor is stopped, and the coordinator
reports to the owner, when:

- a credential is found in any record, log or file name;
- a session reaches anything outside its two directories and the gateway;
- the monitor loses an event in a session whose result depends on the log;
- the word scan finds a listed word in what the staff wrote;
- the ledger's stop rule is met;
- a session ends in a state that this plan does not name.

## 7. Evidence and results

- One record directory for each session under `records/stage1/`, with
  `before.tar`, `after.tar`, the access log, the transcript and the gateway
  log, and one ledger row.
- One evidence file for each check, `records/channels/<check>.md`, written
  from the records by `runner/evidence.py` and read by the verifier role.
- A new profile file for harness 2.1.358. The shipped profile stays all
  UNVERIFIED (X12). An entry becomes VERIFIED only for what a session
  showed. "Shown not written" and "shown not loaded" carry their number of
  runs (X13).
- The auditor checks a sample of the checks against the records, with its
  own code, after the stage.

## 8. Known limits of this stage

- A result holds for the session command of this stage only.
- Only the home and project directories pass between sessions in this
  sandbox. L2 and L4 show whether a session puts such state there.
- With the Stage 0 command a directory grant has no effect, because the
  approval of `Read` opens every directory (X19).
- P2 assumes a cache lifetime of 5 minutes for its last session. This is
  not verified.
- Every later session starts soon after its first, so its tokens and cost
  are not those of a cold start. The Stage 1 figures are not an estimate
  for Stage 2 without that note.
- No instruction was shown to a model before the stage. In K1, K2, L1 and
  L2 the first session chooses its own file.
