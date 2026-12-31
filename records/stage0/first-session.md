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
