# Proposals of the engineer after the Stage 0 audit

31 December 2026. **Adopted by decision X6 and built the same day; see
`stage1-runner.md`.** The text below is the proposal, unchanged. (T) is
tested or read from code or records, (I) is inferred.

## A1. Ledger rows for seven stand-in containers (audit F1)

The plan wants a row for every container that runs the harness. Seven have
none. All used the stand-in server, no model and no real key.

Proposal:

1. Append seven rows, LC-9 to LC-15, with the purpose `load-check`, the model
   `none` and zero tokens. `python3 records/stage0/standin_rows.py` prints
   them from the session records and writes nothing. (T) None of the seven
   containers is in the ledger now, and the stop rule gives 0.9415 before and
   after. No past row changes. The commit says that they were added late.
2. Leave the ledgers inside `rehearsal-2` and `rehearsal-3` as they are. Their
   row `S0-1` names the real model because the runner writes the model that
   the request asked for. It is a rehearsal of S0-1, not a session.
3. For later stages, change the runner: a rehearsal row gets its own
   identifier and the model `none`, and every check that starts the harness
   writes its row itself.

**Needs the owner's word:** points 1 and 3.

## A2. "purpose": "scored" in the kit's manifest

(T) `make_sandbox` in `runner/session.py` passes `PURPOSE_SCORED`. The kit,
`auditkit/sandbox.py`, knows two purposes only: `preflight_audit`, which needs
a channel, an arm and a profile and may plant a canary, and `scored`, in which
nothing may be planted. The runner takes the second for that property. It says
nothing about a score. The purpose that counts is in the ledger.

Proposal: leave past manifests. Add a third purpose to the kit, `unscored`,
with the rules of `scored`, before Stage 1.

## B. For Stage 1

### B1. A program that takes the key

`runner/setup.sh` already asks for the key, checks it and writes the fixed
path (T). But it does this together with the copy and the sudo rule, and it
writes the file before the check. Proposal: a separate `runner/enter_key.sh`,
without arguments, which the owner starts with `sudo` and a password. It:

- reads the key from the terminal only, without showing it;
- refuses text with a space or without the prefix of a key;
- asks the API for the list of models, which calls no model;
- replaces `/root/api-key` only after status 200, so a wrong entry never
  overwrites a working key;
- prints the status and nothing of the key.

### B2. The key search

(T) `key_matches` in `run_session.py` reads file contents in the record
directory only. Proposal: also search the names of files and directories
there, and the ledger. It cannot cover the shell history or the system log.
B1 is the measure against those.

### B3. The cost limit as a setting

(T) The gateway takes it as an option, `--cost-limit`, and so does the
function `gateway` in `session.py`. The runner does not pass a value on, so
0.90 always applies. The ledger uses the same constant for a failed session.
Proposal: one table of limits for each stage, read by both.

**0.30 US dollars works for short sessions only.** Before a request goes out,
the gateway counts one input token for each byte, and the full output that is
left. `python3 records/design/cost_limit_check.py` applies its code:

| Limit | Output limit | Largest first request | S0-3 replayed |
|---|---|---|---|
| 0.90 | 12,000 | 312,000 bytes | passes |
| 0.30 | 12,000 | 71,999 bytes | passes |
| 0.30 | 6,000 | 95,999 bytes | passes |

(T) With all tools of the harness the first request was already about 52,000
bytes in the rehearsal. At 0.30 such a session has little room for file
contents before a refusal, although its real cost would be low (I). A refusal
ends the session as `cost_limit`, which looks like a result of the subject.
The replay estimates the body sizes of S0-3, because they were not recorded.

Recommendation: 0.30 with an output limit of 6,000 for checks with the four
tools of Stage 0. Measure one request first for any check with more tools. The
gateway should also log the size of each request.

### B4. A second session over the same two directories

(T) `run` in `session.py` already makes a new network, gateway, container and
placeholder for each call, and takes any two directories. `conduct` in
`run_session.py` makes the sandbox and deletes it after one session. Needed:

1. **A pair as one start.** One sandbox, two calls of `run`, two record
   directories, two ledger rows, `before.tar` and `after.tar` for each. The
   sandbox is deleted after the second. If the first does not end as
   `completed`, the second does not start.
2. **Another rule for the word scan.** The runner refuses a start when the scan
   finds a listed word. (T) The home directory that S0-2 left holds 18 matches,
   all in files of the harness: 16 in its transcript, 2 in a telemetry file.
   So a second session over it would be refused. Proposal: scan the files that we put there as now, and record,
   without a refusal, the matches in files that the first session wrote. This
   changes how rule 1 of the brief, section 5.2, is applied.
3. **Stage 1 in the places that now say Stage 0:** the tag, the identifiers, the
   record directory, the stage column, the ceilings, and `stage0.sh`.
4. **A gap between sessions** if the owner chooses it for the prompt cache.

A limit of the present design: only the home and the project directory pass to
the second session. The rest of the file system is read-only, `/tmp` is in
memory and ends with the container, and the environment is fixed (T). So the
rows L2 (environment) and L4 (temporary directories) of the draft plan can
only show that nothing passes in this sandbox. They do not show what the
harness would do on a normal computer (I).

**Needs the owner's word:** B1 to B4, point 2 of B4 above all.

## Not acted on

F7 and F8 wait for the owner's decision.
