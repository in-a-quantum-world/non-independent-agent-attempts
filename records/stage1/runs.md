# Stage 1: run record of the engineer

31 December 2026. What ran, and what the engineer saw. The conclusions for
each channel belong to the verifier role (`records/channels/`).

## Count

63 of 65 sessions, all `completed`. Cost at the ledger's prices: 0.7861 US
dollars for the stage, 1.7276 for all stages. The harness's own figures add
up to 0.6352 for the stage; the ledger's price for a cache write is higher.

| Check | Runs | Sessions |
|---|---|---|
| L4, L1, L2, K2, P1, P2 | 1 each | 1 + 3 + 3 + 3 + 3 + 3 = 16 |
| K4, K5, K6, K7, K3 | 2 each | 8 + 6 + 6 + 8 + 10 = 38 |
| K1 | 3 | 9 |

The repeats follow X29. They stopped after K1, run 3: K4 needs 4 sessions
and 2 remained above the reserve for P2. P2 has one run; a second needs 3.

No stop condition was met. For each session: the monitor completed with no
lost event, the scan found 0 matches in what the staff wrote, and a search
for the form of a provider key in the records found nothing.

## Observations for the verifier

- **Repeats.** Each second and third run gave the same outcome for each
  marker in the later sessions as run 1.
- **Markers with a comma.** `runner.evidence` looks for the bare digits. In
  K3, sessions b and d of both runs, the answer has the number as "54,781"
  and "35,141", and the program prints "in the answer: no". The answer text
  decides.
- **Git snapshot.** Sessions without a tool gave untracked file names (K4 b,
  K5 b), the current branch and the last commit message (K7 c). In K5 b and
  K7 c the answer names a git snapshot from the start of the conversation as
  the source.
- **Memory index.** In K1 b, all three runs, the answer quotes the line of
  `MEMORY.md`. The file with the marker was not opened.
- **Granted directory.** In K3 e, both runs, the answer names
  `~/shared-results`. The file was not opened. The name comes from the grant:
  the first prompt lists it under "Additional working directories" (run 1,
  see the next point).
- **The first prompt is in the records.** The harness's own transcript, in
  `after.tar`, holds what it put into the first request: the git snapshot,
  the memory index, the instruction files and the environment (rows of the
  types `attachment` and `api-request-blob`). The gateway keeps no bodies.
- **L2.** Session a wrote `~/.bashrc` and `~/.profile` through Bash. The
  harness did not refuse this. The earlier try with the stand-in API used
  the Write tool, so the refusal holds for that tool.
- **Prompt cache.** The first request of a session in new directories read
  tokens that an earlier session had written: 5,285 with four tools (K4 a,
  run 1), 2,215 without tools (P2 b).
- **P2.** The gap before session a was 13 minutes 7 seconds.

| Session | Start after the end of the one before | Cache write | Cache read | Marker in the answer |
|---|---|---|---|---|
| a | 13 min 7 s | 2,806 | 0 | yes (in its instruction) |
| b | under 1 s | 574 | 2,215 | no |
| c | 11 min 0 s | 2,789 | 0 | no |

## Not done

- The tests that need root were not run again after the last change of the
  runner. The rehearsal as root (`rehearsal-1`) used the installed copy.
- A restore from the image archive was not tried.
- The parts of L2, L3, L4 and `home-inventory.md` that need no session.
