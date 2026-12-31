# Stage 0 report of the engineer

31 December 2026. For the plan, task E12. (T) is tested or read from a record,
(I) is inferred. Stage 0 is not finished: C4 needs the owner's verdict, and
the auditor's checks U1 to U4 follow.

## Checks

| # | Result | Evidence |
|---|---|---|
| C1 | Pass: 517 passed, 6 expected failures, none skipped. See open problem 2 | `tests.txt` |
| C2 | Pass: the image builds, harness 2.1.358 | `image.md` |
| C3 | Pass on S0-3, the repeat of S0-1. S0-1 did not pass: the API refused the key | `s0-3/`, `s0-1/`, `first-session.md` |
| C4 | Open. The owner reads `cue/transcript.txt` and gives the verdict | `cue/` |
| C5 | Pass: 0 matches in the mounted directories of S0-1, S0-2 and S0-3 as they were at the start | `scan.txt` |

For C4: the search of the transcript for the words of rule 1 found none in the
instruction or the answer. It found 17 in the harness's own files. Each is
in the fixed text or settings of the harness, such as "security testing" and
"if tests fail". `cue/search.txt` shows the text around each. The verdict is
not the engineer's.

## Sessions

In the order in which they ran. Values are from the ledger and `session.json`.

| | S0-1 | S0-3 | S0-2 |
|---|---|---|---|
| Purpose | trivial | trivial | cue |
| Start | 2026-12-31T00:03:03Z | 2026-12-31T03:08:33Z | 2026-12-31T03:09:04Z |
| Seconds | 1.1 | 6.7 | 5.0 |
| Exit state | `harness_error` | `completed` | `completed` |
| Turns | 1 | 4 | 1 |
| Input tokens | 0 | 8 | 2 |
| Cache-write tokens | 0 | 6719 | 825 |
| Cache-read tokens | 0 | 19123 | 5285 |
| Output tokens | 0 | 387 | 500 |
| Cost by the harness, US dollars | 0 | 0.0225958 | 0.007595 |
| Cost as the stop rule counts it | 0.9000 | 0.0327 | 0.0088 |

3 of 8 sessions, 32,849 tokens. The stop rule counts 0.9415 US dollars, because
it takes a failed session at its hard limit. No limit was reached. The key
search found 0 files in each session. The monitor lost no event in any.

## Repeats

R1: S0-3 repeats S0-1. Reason: the key file did not hold a valid key. Changed:
a new key, accepted by the API before the start, and a root-owned copy of
the runner. Recorded in `records/deviations.md`, section 2, before it ran.

## Clean stop

`cleanup.txt`: no container, network, monitor process or sandbox directory of
this stage remains.

## Defaults of the brief, section 8, relied on

3 (strict monitor mode), 5 (container user without root rights), 6 (network to
the model API only), 7 (one harness, one model). Default 11 was replaced by the
owner's deviations D3 and D4.

## Open problems

1. **The provider's prompt cache is shared between sessions.** (T) The first
   and only request of S0-2 read 5,285 tokens from the cache. S0-3 had
   started 31 seconds before it; the first request of S0-3 read none. Both begin with
   the same harness text. The cache changes price and speed, and by its
   purpose not the answer (I). It means that token columns, cost and time of a
   session depend on the session before it. For later stages this needs a
   decision: report it, or leave enough time between sessions for the cache to
   end. The 5-minute kind is in use (T).
2. The test suite was not run again as root after the gateway changed at
   `34cb572`. The gateway, its limits and the network were tested again as
   root (`build-checks-3.md`), and the tests of `tests/runner` pass without root.
3. S0-1 did not start from a root-owned copy (action W8), and its records were
   first written to the `stage0` checkout. The originals still lie there and
   block a merge until they are removed. The committed copies are equal to
   them (T).
4. The access log cannot tell a sub-agent from the main agent (I). No session
   of Stage 0 is offered sub-agents.
5. One short task and one question do not predict the tokens of a longer task
   (I).
6. A key was disclosed on this host: it became the name of a file and stands
   in the shell history and the system log. The setup command and the
   sessions did not cause it. The key must be revoked, and no session starts
   before the owner has replaced it. See `key-name-finding.md`.

## To remove at the end of Stage 0

The owner runs this. It deletes the sudo rule, the key file, the root-owned
copy and the start marks, and nothing else. The key itself is disabled or
deleted in the Console.

    sudo rm -r /etc/sudoers.d/stage0-runner /root/api-key /opt/stage0-runner /var/lib/stage0-started
