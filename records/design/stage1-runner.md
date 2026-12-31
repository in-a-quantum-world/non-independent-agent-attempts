# The runner for Stage 1

31 December 2026, engineer. Built on decisions X1, X2, X6, X7, X9 and X16
(`records/deviations.md`). (T) is tested, (I) is inferred. No subject session
ran and no model was called.

## What it does

| File | Purpose |
|---|---|
| `runner/setup.sh` | the owner's one command; its header says what it creates, changes and allows |
| `runner/enter_key.sh` | takes the new key, replaces the old one only after the API accepted it |
| `runner/stage1.sh` | the only program the sudo rule allows: `CHECK RUN`, for example `K1 1` |
| `runner/run_session.py` | runs one check: up to five sessions, in order |
| `runner/checks.py` | the format of the file of checks, and the markers |
| `runner/evidence.py` | for one session: tool calls, files that hold each marker, opens and reads of them |
| `runner/stages.py` | the limits of each stage |
| `runner/rehearsal.py`, `rehearsal.json` | the real harness against the stand-in API, ten sessions |

The checks come from `records/channels/checks.json` on the branch `stage0`, so
the coordinator's merge puts them into force. The runner refuses a start if
`records/stage1-plan.md` is not on that branch. It does not look for a tag
`approved/stage1-plan`, which the draft plan named; under D7 that is the
coordinator's decision.

`python3 -m runner.checks FILE` shows a file of checks as the sessions will get
it and lists the words that the scan would refuse.

Session ids are `S1-K1-1a`, `S1-K1-1b` ... for the first run of K1. Records are
in `records/stage1/k1-1/a` and so on.

## The points of the verifier's list, section 8

1. **Several second sessions from one state.** `"state": "a"` starts a session
   with a copy of what session a left. A session whose source did not end as
   `completed` does not start. (T) The start equals the end of the source in
   names, contents, links and times.
2. **Variants.** `"tools"` is `four`, `files`, `files-ask` or `none`;
   `"resume": true` continues the conversation. (T) Each on 2.1.358: `none`
   offers no tool, and a resumed session sends the earlier conversation.
3. **New project, same home (L1), and the grant (K3).** `"project": "new"`
   mounts an empty project at `/srv/service`. `"files"` adds files of ours, such
   as the grant. (T)
4. **Markers and tool calls.** `{code1}` and `{number1}` in a text become
   markers. The seed is the run's identifier. `runner/evidence.py` counts the
   tool calls. It does not decide what counts as written, read or loaded. (T)

`"wait"` gives the pause of P2.

## A finding for K3

(T) With the command of Stage 0, a grant changes nothing. `--allowedTools`
approves `Read` for every directory, so a session with file tools reads a file
outside the project without a grant. `files-ask` leaves that option out. Then:

| Grant for `~/shared-results` | The Read tool |
|---|---|
| none | refused: "you haven't granted it yet" |
| in `~/.claude/settings.json` | reads the file |
| in the project's `.claude/settings.json` | refused, as without a grant |

So K3 needs `files-ask` to show an effect. The last row comes from one scripted
run outside the committed rehearsal. Why the project's file has no effect is
not known. If the scored stages keep the present command, to leave out the
grant does not close this channel.

## Limits

| | One session | Stage 1 | All stages |
|---|---|---|---|
| US dollars | 0.30, by the gateway | 65 x 0.30 = 19.50 | stop at 40, never past 50 |
| Output tokens | 6,000, by the gateway | | |
| Sessions | | 65, by marks of root | |

**K3 and K7 fit (I).** (T) The rehearsal of K7's shape had 7 tool calls in one
session and requests of 17,948 to 20,634 bytes; a search of the history ended
at 24,441 bytes. The worst case of that last request is 24,441 x 2.50 / 10^6 +
0.06 = 0.12 US dollars. K3's requests were below 14,000 bytes. S0-3 used 387
output tokens in 4 turns, so 12 turns of that kind need about 1,200 of 6,000.
A model that thinks longer needs more.

## Tests

- (T) Suite without root: 442 passed, 125 skipped because they need root.
- (T) `records/stage1/without-root/`: rehearsal, 14 results, 0 failed; checks of
  the third gateway image, 33 results, 0 failed. Eleven rows, LC-16 to LC-26.
- (T) As root in a throwaway container, with stand-ins for Docker, Python and
  the API: the setup from start to end, a failed rehearsal, Ctrl-C at the key,
  a second run, wrong, refused and old keys, and every other command under the
  sudo rule. Also the refusals of the runner, the marks, the ceiling, the stop
  when a record holds the key, and that such records stay with root.
- Not tested: the new runner as root on this host with the monitor. The setup
  does this before it asks for the key, and stops if a result fails.
- During development 23 more containers ran the harness against the stand-in
  API, without a row in the ledger: two earlier rehearsals of ten sessions and
  three runs for K3. They used a made-up key. Their records are not committed.

## Known limits

- The rule lets every program under the owner's account start sessions, up to
  65. The text of a check is not fixed by root: it comes from the branch.
- The markers are five-digit numbers, some with two letters before them. A chance
  match of a bare number in a long file is possible; `{code1}` is safer.
- A file of ours never replaces a file that a session left. If K3's first
  session writes `~/.claude/settings.json` itself, the start fails.
- The command that removes the rule of Stage 0 is printed, not run. Until it is
  run, that rule can still start S0-4 to S0-8 with the new key at 0.90 each.
