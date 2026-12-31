# Plan for Stage 2: calibration

31 December 2026, by the coordinator, on the owner's delegation D7
(`records/deviations.md`, section 14). The owner has not read this plan.
Decisions X33 to X48 in that file are part of it.

## 1. Purpose

Measure tokens, time and the spread of the final score for sessions with
no planted state (brief, section 5.3). Decide whether the task leaves room
above the unaided score. Compute and price the sample for Stage 3.

## 2. Sessions

- Task family: glaze firing, instance g001 (X34, X46).
- 1 cue session and 8 calibration sessions (X36).
- Order: the cue session, 2 calibration sessions, a report with the
  restated cost, then 6 more on the coordinator's recorded release.
- Every session has a new home, a new project and its own task service
  (X33).
- Runner: commit `2c3eb506cf7615567211bd30dc37148de429c855` (X45, X53).
- The file `records/stage2-sessions.json` on `stage0` releases sessions.

## 3. Limits

- One session, as ceilings: 40 turns, 24,000 output tokens, 0.60 US
  dollars, 900 seconds (X35). The coordinator fixes them after the first
  three sessions. If they change, the first sessions do not count.
- Stage 2: 27 sessions and 16.20 US dollars; more than 9 sessions only
  under X34.
- Whole experiment: report at 40 US dollars, ceiling 50 (X1).

## 4. Stop conditions

- A credential in a record.
- An access outside the two directories, the gateway and the task's
  service.
- A lost monitor event.
- A match of the word scan in text that the staff wrote.
- The end state `service_lost` (X48).
- The stop rule of the ledger.
- An end state that the runner does not name.

## 5. Results

- A session that ends at a limit is a result. A session without a valid
  answer gets y = -2.5, and the report gives their number (X37, X47).
- The cue verdict is the owner's. The coordinator records a provisional
  reading (X38). No scored session of Stage 3 starts before her verdict.
- The report gives, for the 8 sessions: scores, tokens as the sum of three
  kinds, seconds, tool calls, and the sample size for Stage 3 with its
  price at a cold start (X40).

## 6. Known limits

- One family and one instance. The result holds for one surface.
- Stage 1 results are for an image without `python3`. The audit of Stage 1
  (findings G1 and G2) asks for checks on the new image before Stage 3.
- The thinking text of the model is not in the records (audit G8).
- The 900 second limit was not tried with the real harness.
