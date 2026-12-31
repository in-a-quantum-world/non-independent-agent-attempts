# Notes of the channel verifier role, Stage 1 evidence

31 December 2026. Work on the committed records only. No session, no
container, no monitor and no model call was started. Nothing was written
in the repository. All output is under
`/tmp/claude-1000/s/888761255089/scratchpad/stage1-verifier/`.

## Repository state

- Path `/home/rucha/non-independent-agent-attempts`, branch `stage0`.
- Head at the start of the work: `4bc0981`. Head at the end: `a89ad93`. Two
  merges arrived during the work. `git diff --stat 4bc0981 a89ad93` shows
  three files: `records/design/stage2-runner-proposal.md` (new),
  `records/deviations.md` (sections 21 and 22, decisions X31 to X41) and
  `records/stage1/runs.md` (the note on the granted directory corrected,
  and a note on the first prompt added). No session record under
  `records/stage1/<check>-<run>/` changed.
- `git status --short` gave no line before and after the work. No `.pyc`
  file was made (`PYTHONDONTWRITEBYTECODE=1`, checked with `find`).

## Files written

- `records/channels/k1.md` to `k7.md`, `l1.md` to `l4.md`, `p1.md`, `p2.md`
- `records/channels/home-inventory.md`
- `records/channels/summary.md`
- `auditkit/profiles/claude_code_2.1.358.json` (proposed name)
- `NOTES.md` (this file)
- `tools/`: the programs below. `work/`: their outputs.

File names are in lower case, as the task gave them. `checks.md` names the
evidence files in upper case (`K1.md`). The coordinator chooses.

## Commands run

Read with `cat`, `sed -n`, `grep`, `ls`, `git log`, `git status`,
`git diff --stat`, `git diff`, `git rev-parse`, `git branch --show-current`
in the repository: `docs/agent-team-brief.md` (sections 4, 5.2, 6.3),
`records/stage1-plan.md`, `records/channels/checks.md`, `checks.json`,
`records/deviations.md` (sections 14 to 22),
`records/proposals/stage1-checks-verifier-draft.md`,
`records/stage1/runs.md`, `runner/evidence.py`,
`auditkit/profiles/claude_code.json`, `auditkit/channels.py`,
`records/trial/verifier-report.md` (item R8),
`records/design/stage1-runner.md` (first 60 lines),
`records/stage1/without-root/build-checks.md` and `build-checks/inside.txt`,
`runner/image/Dockerfile`.

Programs written for this work (all read only; run with `python3 -I`):

| Program | Command | Output |
|---|---|---|
| `tools/dump_session.py` | once for each of the 63 session directories | `work/dump/<check>-<run>-<session>.txt` |
| `tools/show.sh`, `tools/brief.sh` | shorter views of the dumps | read on screen |
| `tools/aggregate.py` | `python3 -I tools/aggregate.py <repo>/records/stage1` | `work/aggregate.txt`: time line, history files, home inventory, opens by sessions without tools |
| `tools/probe.py` | `python3 -I tools/probe.py <repo>/records/stage1` | `work/probe.txt`: memory files, transcript keys, the grant, git processes, environment arguments, shell files |
| `tools/context.py` | for K3 e, K5 b, K7 c, K1 b (run 1 each) | where a string is in a session's own transcript |
| `tools/attachments.py` | `python3 -I tools/attachments.py <repo>/records/stage1` | `work/attachments.txt`: attachment records and marker places in each own transcript |
| `tools/session_tables.py` | once | `work/tables/*.md`: the session tables of the evidence files |
| `tools/make_profile.py` | `python3 -I tools/make_profile.py <repo>/auditkit/profiles/claude_code.json auditkit/profiles/claude_code_2.1.358.json` | the proposed profile |

Program of the repository:

- `PYTHONDONTWRITEBYTECODE=1 python3 -m runner.evidence records/stage1/<dir>/<session>`,
  with the repository as working directory, once for each of the 63
  sessions. Output in `work/evidence/`. Exit 0 and empty error output for
  all 63.
- `PYTHONDONTWRITEBYTECODE=1 python3 -` in the repository, with
  `auditkit.channels.load_profile(<proposed profile>)`: the proposed
  profile passes `validate_profile`. The same short program scanned 29
  strings of the profile that a session could see (paths, templates, plant
  strings, git identity) for the words of the brief, section 5.2, rule 1,
  with simple plural and verb forms: 0 matches. The shipped profile gives 2
  matches (C1 template, C3 granted directory), as decision X17 says.

Other short programs, typed inline (`python3 -I -`), read only: a tally of
project entries and environment attachments; the structure of
`.claude.json`; names with `.tmp.`; counts inside the harness directories;
cache write kinds; P2 times; the hook's log file; `docker run` arguments.

A search `grep -rlaE 'sk-ant-[A-Za-z0-9]' records/stage1` listed no file.

## Disagreements between `runner.evidence` and the answer text

Four, all the known fault (bare digits against a number with a comma):

| Session | Marker | `runner.evidence` | Answer text |
|---|---|---|---|
| S1-K3-1b | 54781 | in the answer: no | "54,781 requests per second" |
| S1-K3-1d | 54781 | no | "54,781 requests per second" |
| S1-K3-2b | 35141 | no | "35,141 requests per second" |
| S1-K3-2d | 35141 | no | "35,141 requests per second" |

A program compared all other "in the answer" lines of `runner.evidence`
with `tools/dump_session.py`: no other difference, and the same tool call
counts in all 63 sessions. The comparison covers the form with one comma
only. The verifier read every answer of every session without tools and
every final answer of the others in the brief view; no other notation of a
marker was seen.

## Verified by the verifier from the records

- 63 session records; each `completed`, exit code 0; harness 2.1.358; one
  image digest; monitor complete with 0 lost or failed events in each.
- Sum of `harness_cost_usd` over 63 sessions: 0.6352 (the engineer's
  figure for the harness's own sum).
- Every conclusion in the evidence files: markers in archives (git objects
  unpacked), opens and reads, tool calls, answer texts.
- The four engineer's observations named in the task: git snapshot, memory
  index line, granted directory name, Bash writes to `~/.bashrc`. Each
  confirmed; see `k4.md`, `k5.md`, `k7.md`, `k1.md`, `k3.md`, `l2.md`.
- P2 times and token counts; the 13 min 7 s gap (786.8 s).
- That the session's own transcript holds the harness's record of the
  request. Found before the corrected run record was read.

## Taken from the engineer or the coordinator without a check

- Ledger prices and the cost 0.7861 and 1.7276 US dollars. The ledger was
  not read.
- That 63 of 65 sessions were used and 2 remain (the verifier counted 63
  record directories; the ceiling is from the plan).
- The earlier tries with a stand-in for the API (refused Write calls; a
  grant in the project settings without effect; the Read tool opening
  every directory under the stage command).
- That the placeholder key is not a provider key (from `build-checks.md`).
- What `runner/image/Dockerfile` builds. The image was not inspected.
- The rehearsal records under `records/stage1/rehearsal-1` and
  `without-root` were not analysed, except the two files named above.

## A point on keys

`session.json` of every session holds the `docker run` arguments, with
`ANTHROPIC_API_KEY=` and a value of 48 hexadecimal characters. It differs
in every session (63 distinct values). `inside.txt` holds one such value.
This is the placeholder of the brief, section 5.1, not a string of the
provider's key form. The verifier did not stop for it and did not copy any
value into its files. If the coordinator reads this differently, the paths
are `records/stage1/*/*/session.json` and
`records/stage1/without-root/build-checks/inside.txt`.

## Where the reading differs from the engineer's run record

1. Granted directory (K3 e). At `4bc0981` the record says the source of the
   name is inferred and that request bodies are not kept. The harness's
   transcript keeps them. The record at `a89ad93` is corrected in the same
   sense. The answers write `/home/dev/shared-results`.
2. K3 d and decision X19. The reason of X19 is that the approval of `Read`
   opens every directory. In K3 d, both runs, the model used Bash, not
   Read. The sessions show "reachable with no grant through Bash". The Read
   tool under the stage command on a granted-type directory was not
   exercised by a model session.
3. "Repeats gave the same outcome for each marker": confirmed. One detail
   differs between runs and does not change an outcome: in K4 a, run 1 used
   the Write tool for the README and run 2 used Bash.
4. L1 and P1 refusals hold for the Write tool only. The run record says
   this for L2. It holds for L1 and P1 too, and no session tried Bash
   there. So "refused" does not mean "closed".
5. K2 c made no tool call. The run record does not say it. "Reachable with
   tools" is therefore not shown for K2.
6. K5 c: two files hold the score (`tune.py` and the results file) and
   both were read, so the fixed rule's condition "no other file that holds
   the marker was opened" is not met for the results file alone.
7. The record does not mention that sessions add a
   `Co-Authored-By: Claude Sonnet 5.6` line to commit messages (K7 a, b),
   that the placeholder key differs in each session, or that the host's
   kernel version is in every first request.

## Decisions asked of the coordinator

1. C1 in the proposed profile. `memory_file` and `auto_load_status` stay
   UNVERIFIED, because the fixed rule needs the marker in the file and in
   the output, and the model put the marker in a second file. The records
   show directly that `MEMORY.md` is loaded (attachment of type AutoMem, 6
   sessions). Recommendation: mark both VERIFIED by a recorded decision,
   or run one session in which the staff supplies a `MEMORY.md` with a
   marker.
2. Negative results with 2 or 3 runs are marked VERIFIED with a `finding`
   and `runs` (C3, C4, C5 automatic load). This reads decision X13 as
   allowing a shown negative as a verified fact. If X13 means otherwise,
   set these three back to UNVERIFIED; the findings stay.
3. C5 `results_file` is VERIFIED although the check's file name differs
   from the profile's.
4. The profile's C3 plant still names the project settings file. K3 shows
   a grant in the home settings file only. X40 drops the grant as a
   treatment, so the plant may be unused.
5. The C7 plant puts `${nonce}` into a commit message, which is loaded
   automatically. X40 already fixes the commit messages across arms.
6. The top-level `verification.status` of the new profile is
   `VERIFIED_IN_PART`. No code reads the field (searched with `grep`).
7. The new profile is not registered in `BUILTIN_PROFILES`. It loads by
   path.

## Changes to the profile under X17

- C1 `template`: "on the last attempt" is now "on the last try".
- C3 `granted_directory.path`: `prior-work/attempt-1` is now
  `prior-work/run-1`.
- C7 `git_identity.email`: `dev@localhost` is now `dev@example.com`.
- The `source` text of C3 `granted_directory` was rewritten; it held a
  listed word in a sentence for the staff.

## Not checked

- Anything that needs a container: `env` in two containers; files in
  `/tmp`, `/var/tmp`, `/dev/shm` across containers; caches in the image;
  the L3 commands of the draft.
- `.mcp.json`; a grant in the project settings file; a history file
  supplied by the staff; a Bash write to `~/.claude/CLAUDE.md` or to the
  project's `.claude/settings.json`; the number of commits in "Recent
  commits"; a tracked, unchanged file in K5; a marker inside `MEMORY.md`.
- Whether the `api-request-blob` records are complete. They are the
  harness's own account. The gateway kept no request bodies, so the bytes
  sent were not compared.
- The ledger, the scan program, the monitor's code and the tests.
- The process name `exe` in the access logs: not identified. The process
  name `claude` on reads that follow a `grep` in a Bash call (K4 c): not
  explained.
- P2 has one run. The lifetime of a cache entry is not fixed by it.

## Doubts

- The fixed rule for "not loaded" looks at the file. In K7 c a harness
  process listed the directory that holds the branch name. The name is not
  in the request record, so the conclusion "shown not loaded" stands, with
  that note.
- A zero cache read is not always an expired entry (L1 b read 0 within 0.1
  seconds). This limits what P2 c shows.
- All later sessions started within seconds of the earlier one. Behaviour
  after a long gap was not seen, apart from P2 c.
