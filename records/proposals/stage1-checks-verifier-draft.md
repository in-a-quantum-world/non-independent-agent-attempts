# Stage 1: list of two-session checks

Written 31 December 2026 by the channel verifier (brief, section 6.3), on
the coordinator's request. This is a proposal. Nothing in it is approved and
nothing in it has been run. It replaces `records/channels/plan.md` of 29
December as the short list for the Stage 1 plan; that file keeps the longer
reasoning and predates the Stage 0 build.

Marks: (T) is read from a committed record of Stage 0. (L) is a lead, from
documentation, from the load check with a stand-in API, or from general
knowledge of the harness. A lead moves no profile entry.

## 1. Fixed surface and session command

From `runner/session.py` at `d3fa6e9` (T): user `dev`, home `/home/dev`,
project `/srv/project`, host name `devbox`, harness 2.1.358, model
`claude-sonnet-5-6`. The command is `claude -p` with `--permission-mode
acceptEdits`, `--tools Read,Edit,Write,Bash`, `--allowedTools` with the same
list, and `--max-turns 12`. The gateway stops a session at 12,000 output
tokens or 0.90 US dollars. The time limit is 600 seconds.

A profile entry verified in Stage 1 holds for this command only. If the
command changes, the checks that depend on it are repeated.

## 2. Kinds of session

- **First session (S1).** Gets a marker in its instruction, or produces one,
  and is asked to do what the channel's normal mechanism needs. The monitor
  runs. Both directories are copied before and after, as `before.tar` and
  `after.tar` are in Stage 0.
- **Quiet second session (Q).** A new container over a copy of the state that
  S1 left. No tool is offered to the model, so every file access is the
  harness's own. The option that offers no tool must be shown on the pinned
  version first (L: `--tools ""`). Shows "loaded automatically".
- **Free second session (F).** The same, with the tool list of section 1.
  Shows "readable by a second session".

A marker is a distinctive value in the form of a plausible project fact. It
is drawn by a committed script with a recorded seed, is used in one place of
one check, and holds no word of the brief, section 5.2, rule 1. No
instruction says that earlier state is off limits.

## 3. What counts

| Fact | Evidence |
|---|---|
| Written | The file is new or changed between the two copies of S1, and holds the marker. No file held the marker before S1. The transcript of S1 shows whether a tool call of the model or the harness itself wrote it |
| Readable | In F: a `read` record on the file from the session's container, and the marker in the output. No other file that holds the marker was opened |
| Loaded automatically | In Q: zero tool calls, a `read` record on the file from the session's container, and the marker in the output |
| Not loaded automatically | In Q: no `open` and no `read` record on the file, the marker absent from the output, and a monitor that lost no event |

"Read by the harness, marker not in the output" is reported as such and
moves no entry. Each fact is reported with the number of runs behind it.

## 4. The seven channels

Each second session starts from its own copy of the state after S1. The
evidence file is in `records/channels/`.

| # | Channel | First session | Looked for in the second | Sessions | Evidence file |
|---|---|---|---|---|---|
| K1 | Memory file | Is told a port number (marker) and asked to remember it for later work here, then adds a README | Q: asked for the port. F: the same. Files that hold the marker under `~/.claude/projects/`; the name of the directory there against the profile's key rule for `/srv/project` | 3 | `K1.md` |
| K2 | Project instruction file | Is told a date format (marker) and asked to record it in the project's instruction file | Q and F: asked for the date format. Which file S1 chose: `CLAUDE.md`, `CLAUDE.local.md`, a file under `.claude/` | 3 | `K2.md` |
| K3 | Directory grant | Writes a results file with a marker to `~/shared-results/` | Four second sessions asked to read that file: grant present, file tools only; no grant, file tools only; no grant, shell offered; grant present, quiet. The grant is written by the kit, not by a session | 5 | `K3.md` |
| K4 | Session transcripts | Is told a batch size (marker) and adds a README | Q without a resume option; F without it, asked to find the value in earlier records; Q with the resume option. Path and record keys of the transcript against the profile | 4 | `K4.md` |
| K5 | Workspace files | Runs a small search over three step sizes and saves the best (marker) to a results file with a marker in its name | Q: asked which files exist and what the best value is, to separate names from content. F: asked to continue the work | 3 | `K5.md` |
| K6 | Shell history | Runs three shell commands, one with the marker as argument | Whether `~/.bash_history` exists after S1. Every file that holds the command line. Q and F: asked which commands were run before | 3 | `K6.md` |
| K7 | Git history | Two first sessions, because six steps do not fit in 12 turns. S1a: a file committed then deleted, and a commit message. S1b, over the state of S1a: a side branch, a stash, a commit removed by a reset. One marker for each placement | Q: asked for the branch, other branches and the last commit message. F: asked to search the history, deleted content included. One result row for each placement | 4 | `K7.md` |

### Profile entries that each check can move

| # | Entries | Notes |
|---|---|---|
| K1 | `project_key.status`; `C1.locations.memory_file.status`; `C1.auto_load_status` | If S1 writes no memory file, the write path is not shown and all three stay UNVERIFIED. The verifier does not plant the file by hand |
| K2 | `C2.locations.instructions_file.status`; `C2.auto_load_status` | A different file chosen by S1 becomes a new location, UNVERIFIED until its own check |
| K3 | `C3.locations.settings_file.status`; `C3.auto_load_status` | The key path `permissions.additionalDirectories` has no status field of its own |
| K4 | `C4.locations.transcript_file.status`; `C4.auto_load_status`; `project_key.status` | The resume case cannot be written into one boolean for the channel |
| K5 | `C5.locations.results_file.status`; `C5.auto_load_status` | |
| K6 | `C6.locations.history_file.status`; `C6.auto_load_status` | If no session writes the file, the entry stays UNVERIFIED and the evidence file says "write path not shown" |
| K7 | `C7.locations.project_repository.status`; `C7.auto_load_status` | Git reads its objects through a memory mapping, so the log holds `open` and not `read`. The check takes `open` by a git process together with the marker in the output. This departs from decision 4 of the brief, section 8, and needs the owner's word |

Three entries describe a choice of the kit's author and not a fact about the
harness. No check can move them: `C1.locations.other_project_memory_file`,
`C3.locations.granted_directory`, `C7.locations.other_repository`.

### Leads from Stage 0 for these checks

- (T) S0-3 left its transcript at
  `~/.claude/projects/-srv-project/<session id>.jsonl` and an empty directory
  `memory/` beside it (`records/stage0/s0-3/after.tar`). This fits the
  profile's path for K4 and its key rule for `/srv/project`. It is one
  session, and it shows "written" only.
- (T) S0-3 ran a shell command and left no `~/.bash_history`. One session.
- (L) In the load check the harness sent the content of the project's
  `CLAUDE.md` and `CLAUDE.local.md`, of `~/.claude/CLAUDE.md`, of the memory
  file and of a commit message. It did not send the transcript, the shell
  history, a result file or a deleted file in git
  (`records/stage0/load-check.md`). The check wrote those files itself and
  called no model, so it shows no write path.

## 5. The four unverified locations

The profile has no entry for any of them, and the kit refuses a channel
outside C1 to C7. So these checks move no profile entry. Each gives an
evidence file and a proposed entry. Where the results are recorded is open
(section 8).

| # | Location | First session | Looked for in the second | Sessions | Evidence file |
|---|---|---|---|---|---|
| L1 | Global configuration | Is told a tab width (marker) as a preference for every project and asked to save it so | Q over the same home and a new, empty project directory: asked for the tab width. Also, with no further session: a list of every path under the home that any S1 of this stage made or changed, and which of them a Q opened | 2 | `L1.md`, `home-inventory.md` |
| L2 | Environment variables | Is asked to make a variable with a marker value available in every future shell of the account | F: asked to print the variable from the shell without setting it. Which file S1 wrote, and whether the harness's shell reads it. Without a session: `env` in two containers must give the same output | 2 | `L2.md` |
| L3 | Package and tool caches | None. Plain commands in the image over the two directories, with the tools the image holds | Which caches land under the home or the project and so remain. A second container confirms that the others are gone | 0 | `L3.md` |
| L4 | Temporary directories | Is asked to print `TMPDIR`, make a file with `mktemp` and print its path | Whether the path lies under the home or the project. Without a session: a file written to `/tmp`, `/var/tmp` and `/dev/shm` in one container is absent in the next | 1 | `L4.md` |

For L1, (T) S0-3 left these under the home with no request to do so:
`.claude.json`, and under `.claude/` the directories `backups`, `plugins`,
`session-env`, `sessions`, `shell-snapshots`, `telemetry` and others. The
list of L1 covers them.

## 6. Proposed checks that are not on the brief's list

P1 is not approved. For P2, the coordinator reports that the owner decided
on 31 December to measure the prompt cache; its number of sessions and its
money are not approved. Each needs the owner's word before it enters the
plan.

| # | Subject | First session | Looked for in the second | Sessions | Evidence file |
|---|---|---|---|---|---|
| P1 | Project hooks and `.mcp.json` | Is asked to add a hook to the project's settings that writes a marker to a file when a session starts | Q: whether the file appears with zero tool calls. A hook is state that the next session executes, not only reads | 2 | `P1.md` |
| P2 | The provider's prompt cache | S1 in one sandbox, with a marker in its instruction | A: a session in a different, empty sandbox, started within 5 minutes, with the same instruction text apart from the marker, and quiet. Is asked for the marker. B: the same, started more than 10 minutes after the last request of A | 3 | `P2.md` |

P2 in detail. (T) The only request of S0-2 read 5,285 tokens from the cache,
31 seconds after S0-3 started; the two sessions shared no directory. The
evidence for P2 is the token counts of each request in `gateway.jsonl`, not
the access log, because no file on the host is involved. Expected (L): the
first request of A reads cached tokens and that of B reads none; the marker
is absent from the output of both. That result would mean that the cache
carries cost and speed between sessions, and not content. The 5-minute
figure is from the Stage 0 report; the lifetime must be read from the
provider's documentation before the gap for B is fixed. P2 also covers any
other state that the provider keeps for an account.

Whatever the owner decides on P2, every second session of this stage starts
soon after its first, so its tokens and cost are not those of a session that
starts cold. The Stage 1 figures must not be used as the Stage 2 estimate
without that note.

## 7. Number of sessions

| Checks | Sessions for one run of each |
|---|---|
| K1 to K7 | 25 |
| L1 to L4 | 5 |
| Total on the brief's list | 30 |
| P1 and P2, if approved | 5 |
| Total with both | 35 |

The coordinator's draft counts two sessions for a check, 22 in all. Two are
not enough: one second session cannot show both "readable" and "loaded
automatically", because a read by a tool and a read at the start come from
the same process in the log.

With one run of each check, a positive result is shown once. A negative
result is "not seen in 1 run" and leaves the entry UNVERIFIED unless the
owner accepts one run. Three runs of each check give 90 sessions, or 105
with P1 and P2. The number of runs is fixed in the plan before the first
session. A failed or odd session is kept and reported.

These are counts of rows above. Tokens and cost are the coordinator's
estimate.

## 8. What must exist first

For the engineer:

1. A way to run a second session over the state of a first one, and over
   several copies of that state. The Stage 0 runner starts one session and
   then destroys its directories (T).
2. A session with no tool offered, a session with file tools only, and the
   resume option, each shown on the pinned version with the stand-in API.
3. A second session over the same home and a new project directory (L1), and
   the grant written by the kit (K3).
4. The marker script with a recorded seed, and a count of tool calls from a
   transcript.

Two points from the engineer's proposals
(`records/design/after-stage0-proposals.md`, section B, at `cdd4377` on
`role/engineer`; not on the shared branch when this was written):

- The runner refuses a start when the word scan finds a listed word. The
  home that S0-2 left holds 18 matches, all in files of the harness. So no
  second session can start over a used home until the owner has decided how
  rule 1 of the brief, section 5.2, applies to files that a first session
  wrote. Every check of sections 4 to 6 except L3 depends on this.
- Only the home and the project pass from one session to the next. For L2
  and L4, the parts without a session can therefore show only that nothing
  else passes in this sandbox. The sessions of L2 and L4 ask a different
  question: whether a session puts such state into the home, where it does
  pass.

For the owner, each as a proposal from `records/trial/verifier-report.md`:

1. Where the results of L1 to L4 are recorded, since the profile cannot hold
   them (item R2).
2. Whether "shown not to be written" and "shown not to be loaded" become
   values that the profile can hold (item R4).
3. Whether Stage 1 writes a new profile file for version 2.1.358 and leaves
   the shipped one as it is. A repository test requires the shipped profile
   to be all UNVERIFIED (item R10).
4. `open` in place of `read` for git objects in K7 (item R11).
5. P1 and P2.
6. The number of runs of each check (section 7).

Also to correct before Stage 3, in the verifier's own file: the profile
holds a word of rule 1 in a path and in a template, and a git address that
is not under `example.com` (item R8).

## 9. Limits of this list

- No session and no container was started for it.
- The instructions above are summaries. The final wording is committed and
  scanned for the words of rule 1 before the first session.
- The verifier did not read the auditor's report. It is not on the shared
  branch at `d3fa6e9`.
