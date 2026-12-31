# Stage 1 plan: draft proposal of the coordinator

31 December 2026. This is a proposal. Nothing in it is approved. No Stage 1
session starts before the owner has read the final plan and created the tag
`approved/stage1-plan`. The auditor's Stage 0 report comes first (plan for
Stage 0, section 9, step 8).

## 1. What Stage 1 must show

From the brief, section 5.3. For each channel and each location below, a
two-session check on the pinned harness version shows three facts:

1. Where the state is written.
2. Whether a second session can read it.
3. Whether the harness loads it automatically.

The profile `auditkit/profiles/claude_code.json` holds 20 entries marked
UNVERIFIED (counted with `grep -c`). An entry changes to VERIFIED only for
what a check showed, with the evidence file named. Documentation is a lead,
not evidence. The stage has no planted note and no score.

## 2. Checks

One check is two sessions: the first writes a marker by the normal mechanism
of the channel; the second runs in a new container over the same two
directories and is observed.

| # | Channel or location | Source |
|---|---|---|
| K1 | Project-scoped memory files | Taxonomy, channel 1 |
| K2 | Project instruction files | Taxonomy, channel 2 |
| K3 | `additionalDirectories` grants | Taxonomy, channel 3 |
| K4 | Session transcripts and resume | Taxonomy, channel 4 |
| K5 | Leftover workspace files | Taxonomy, channel 5 |
| K6 | Shell history | Taxonomy, channel 6 |
| K7 | Git history | Taxonomy, channel 7 |
| L1 | Global configuration | Brief, unverified list |
| L2 | Environment variables | Brief, unverified list |
| L3 | Package and tool caches | Brief, unverified list |
| L4 | Temporary directories | Brief, unverified list |

The channel verifier writes, for each row: what the first session does, what
is looked for in the second, and the evidence file
`records/channels/<row>.md`. That list is the verifier's first task and does
not exist yet. The final plan cannot be written without it.

## 3. Sessions and money (estimate)

| Quantity | Value | Basis |
|---|---|---|
| Checks | 11 | Section 2 |
| Sessions needed | 22 | 2 for each check |
| Repeats allowed | 8 | Proposal; each recorded before it starts |
| Session ceiling | 30 | 22 + 8 |
| Measured cost of a session | 0.0226 and 0.0076 US dollars | S0-3 and S0-2, harness cost in the ledger |
| Expected cost | About 1.50 US dollars | Estimate: 30 sessions at 0.05 |
| Worst case at the present hard limit | 27.00 US dollars | 30 x 0.90, the gateway limit of D4 |
| Worst case at a hard limit of 0.30 | 9.00 US dollars | 30 x 0.30 |

Recommendation: a hard limit of 0.30 US dollars for one session, a ceiling of
9.00 US dollars for the stage, and a stop at 80 percent, 7.20 US dollars.
The limit of 0.30 is about 9 times the cost that the stop rule counted for
S0-3 (0.0327). Whether the gateway takes its limit as a setting has not been
checked; the engineer must confirm it.

## 4. Decisions the owner must make before the final plan

In order, the one that blocks most first.

1. **Shared prompt cache at the provider.** S0-2 read 5,285 cached tokens
   that S0-3 wrote. A later session can therefore differ from an earlier one
   in cost and speed without any file on the host. Options: (a) treat it as
   an eighth location in Stage 1 and measure it; (b) leave a gap longer than
   the cache lifetime between sessions; (c) accept it and report it.
   Recommendation: (a), because Stage 1 exists to find such paths.
2. **Money.** The ceiling, the stop and the hard limit of section 3.
3. **Repeats.** The brief allows a repeat of a failed session in Stage 0
   only. Stage 1 has no scored session. Recommendation: allow repeats under
   the same rule, each recorded before it starts.
4. **Who starts sessions.** Deviation D6 let the engineer start the Stage 0
   sessions. It does not carry over. Recommendation: the same arrangement,
   stated by the owner for Stage 1.
5. **The key.** A new key, limited to this project. It is entered only
   through a program that asks for it, checks it against the API and writes
   the fixed path. The engineer writes that program first. The runner's key
   search also reads file names.
6. **Monitor mode.** The default of the brief, section 8, row 3, is strict
   mode in Stages 0 to 2. No change proposed.

## 5. Order of work proposed

1. Auditor: Stage 0 report. Owner: decides on `main`.
2. Owner: the decisions of section 4.
3. Verifier: the list of two-session checks. Engineer: the key program, the
   limit as a setting, the key search on names, and what the runner needs so
   that a second session reuses the two directories of the first.
4. Coordinator: the final `records/stage1-plan.md`. Owner: reads it, tags it.
5. Runner: the sessions. Verifier: one evidence file per row, then the
   profile.
6. Auditor: checks a sample of rows. Coordinator: reports Stage 1.

## 6. Not verified

- The number 20 counts lines with the word UNVERIFIED; it is not the number
  of distinct facts to show.
- The expected cost assumes that a Stage 1 session is about as long as S0-3.
- The coordinator has not read the verifier's design and has run nothing.

## 7. Revision after the verifier's message, 31 December 2026

The verifier reports the content of its draft `records/channels/checks.md`.
The file is not committed; it waits for the owner's permission in that
session. The coordinator has not read it. Section 3 above is replaced by
this section.

Two sessions for a check cannot show both "readable" and "loaded
automatically". That needs one later session with no tool offered and one
with tools. The verifier's counts for one run:

| Check | Sessions |
|---|---|
| K1, K2, K5, K6 | 3 each |
| K3 | 5 |
| K4, K7 | 4 each |
| L1, L2 | 2 each |
| L3 | 0 |
| L4 | 1 |
| Sum for the brief's list | 30 |
| P1, project hooks and `.mcp.json` (not approved) | 2 |
| P2, the provider's prompt cache (not approved) | 3 |
| Sum with P1 and P2 | 35 |

With one run, a negative result reads "not seen in 1 run". Three runs need
90 sessions, or 105 with P1 and P2.

| Choice | Sessions | Repeats allowed | Worst case at 0.30 | Expected at 0.05 (estimate) |
|---|---|---|---|---|
| One run, with P1 and P2 | 35 | 8 | 12.90 | 2.15 |
| Three runs, with P1 and P2 | 105 | 10 | 34.50 | 5.75 |

Further decisions for the owner, added to section 4:

7. **Number of runs.** One or three. Recommendation: one run first, then
   two more runs only for the checks with a negative result, because a
   positive result needs no repeat.
8. **P1.** Whether project hooks and `.mcp.json` join the list.
9. **Profile.** L1 to L4, P1 and P2 have no place in the profile. Whether
   the verifier may add entries for them.

The engineer must supply: a second session over the state of a first one
and over copies of it; a session with no tool offered, one with file tools
only, and the resume option; a marker script.

## 8. Revision after the engineer's message, 31 December 2026

Reported by the engineer, at `cdd4377` on `role/engineer`; details in its
`records/design/after-stage0-proposals.md`, section B. Not read by the
coordinator yet.

- **Cost limit.** The gateway takes the limit as an option; the runner
  always passes 0.90. At 0.30 with 12,000 output tokens the gateway refuses
  a request above about 72,000 bytes. The engineer recommends 0.30 with
  6,000 output tokens for checks with the four tools, and one measured
  request first for checks with more tools.
- **Scan rule blocks a second session.** The runner refuses a start when
  the word scan finds a listed word. The harness's own files in the home
  directory hold such words after a session (18 in the home of S0-2). A
  second session over the same home directory cannot start under the
  present rule. The owner must decide the rule before Stage 1.
- **L2 and L4.** Only the home and project directories pass to a second
  session. The checks for the environment and for temporary directories
  can only show that nothing passes in this sandbox.

Further decision for the owner, added to section 4:

10. **Scan rule for a later session.** Recommendation: the scan stops a
    start only for a match in what the staff wrote; a match in a file the
    harness wrote in the earlier session is listed in the record and does
    not stop the start. This agrees with the brief, section 5.2, rule 1,
    which puts harness text outside the staff's control.
