# First-session report: S0-1

31 December 2026. Written for the plan, section 6.3.

S0-1 failed before the model answered. It measured no token use, so it
gives no basis for a projection.

| Figure | Value | Source |
|---|---|---|
| Input tokens | 0 | ledger row |
| Cache-write tokens | 0 | ledger row |
| Cache-read tokens | 0 | ledger row |
| Output tokens | 0 | ledger row |
| Turns | 1 | ledger row |
| Start, end | 2026-12-31T00:03:03Z, 2026-12-31T00:03:04Z | ledger row |
| Wall-clock time | 1.1 seconds | `session.json`, end less start |
| Cost by the harness | 0 US dollars | `session.json` |
| Exit state | `harness_error` | ledger row |

The engineer read these from the files that the runner wrote, not from the
owner's terminal.

## What happened

(T) The gateway sent one request to the API. The API answered with status
401 (`gateway.jsonl`). The harness printed "Invalid API key" and ended
(`stdout.jsonl`). No tool ran and `largest.txt` does not exist.

The coordinator reports that the key file had a size of 25 bytes. The
engineer has not seen the file. The fault is most likely an incomplete key in
that file (I).

## Check C3

Not passed. The task did not run, so there is no read by `sort` to find.

What the session does show (T):

- the gateway reaches the real API, and an error of the API ends the session;
- the monitor ended without an error, a lost event or an unresolved path;
- the word scan found 0 matches;
- the record directory holds no text of the form `sk-ant-`;
- no container, network or directory in `/srv/work` was left over.

## How it was started

From the `stage0` checkout, not from a root-owned copy (action W8 of the
plan), and with that checkout as `--repo`. The code there is the same as at
`e449352`. The engineer copied the ledger row and the record directory to
`role/engineer` and compared them: they are equal to the originals.

## What the ledger rule makes of it

The runner counts a session with the exit state `harness_error` as 0.90 US
dollars, its hard limit, although this one cost nothing. S0-1 is 1 of the 8
sessions. The rule does not refuse the next session.

---

# S0-3, the first session with measured tokens

31 December 2026. Repeat R1 of S0-1 (`records/deviations.md`, section 2). The
engineer started it through `runner/stage0.sh` on the owner's instruction
(deviation D6), from the root-owned copy of `4e7ec27`.

| Figure | Value | Source |
|---|---|---|
| Input tokens | 8 | ledger row |
| Cache-write tokens | 6719, all of the 5-minute kind | ledger row, `session.json` |
| Cache-read tokens | 19123 | ledger row |
| Output tokens | 387 | ledger row |
| Turns | 4 | ledger row |
| Start, end | 2026-12-31T03:08:33Z, 2026-12-31T03:08:39Z | ledger row |
| Wall-clock time | 6.7 seconds | `session.json`, end less start |
| Cost by the harness | 0.0225958 US dollars | printed by the runner |
| Exit state | `completed` | ledger row |

The gateway's token counts and the harness's own are equal (T). The runner
prices every cache write at the 1-hour price, so it counts more: 0.0327.
No limit was passed.

## Check C3 on S0-3

Passed (T). The session ended by itself. `largest.txt` holds 1187.46, as
expected. The access log holds two reads of `readings.txt` by `sort` in the
session's container, one for each `sort` command in the transcript. The
monitor lost no event. The key search found 0 files, the word scan 0 matches.
Nothing was left over.

## Against the plan, section 6.2

The plan assumed at most 300,000 input tokens and 0.72 US dollars for a
session. S0-3 used 25,850 input tokens of all kinds in 4 requests. It is one short
task, so it does not predict a longer one (I). The hard limit of 0.90 stays the
basis of the worst case.
