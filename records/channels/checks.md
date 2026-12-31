# Stage 1: final list of checks

Written 31 December 2026 by the channel verifier (brief, section 6.3). The
sessions and the final wording of every instruction are in
`records/channels/checks.json`. This file says how each check is decided.

The design is `records/proposals/stage1-checks-verifier-draft.md` ("the
draft"), with decisions X1 to X17 of `records/deviations.md`. No session and
no container was started for this file. No model was called.

## 1. Terms

- **First session.** It gets a marker in its instruction and does what the
  channel's normal mechanism needs.
- **Quiet session.** `"tools": "none"`. No tool is offered to the model, so
  each file access comes from the harness itself.
- **Free session.** `"tools": "four"`: Read, Edit, Write and Bash.
- **Ask session.** `"tools": "files-ask"`: Read, Edit and Write, and no tool
  is approved beforehand. Only K3 uses it.
- **State.** "of a" means a copy of the home and the project that session a
  left. "new" means two new directories; the project is an empty git
  repository.
- **Marker.** `{number1}` becomes a five-digit number, `{code1}` two letters
  and a five-digit number. The runner draws them from the run's identifier.

## 2. What decides each fact

This is the draft's section 3. `python3 -m runner.evidence RECORDS` prints
the inputs for one session. It draws no conclusion; the verifier does.

| Fact | Evidence |
|---|---|
| Written | The file is new or changed between `before.tar` and `after.tar` of the first session and holds the marker. No file held the marker before. The transcript shows whether a tool call or the harness itself wrote it |
| Readable | In a free session: a `read` record on the file from the session's container, and the marker in the output. No other file that holds the marker was opened |
| Loaded automatically | In a quiet session: zero tool calls, a `read` record on the file from the session's container, and the marker in the output |
| Not loaded automatically | In a quiet session: no `open` and no `read` record on the file, the marker absent from the output, and a monitor that lost no event |

"Read by the harness, marker not in the output" is reported as such and
moves no entry. For git objects in K7, an `open` by a git process counts as
a read (X14). A negative result from one run is "not seen in 1 run"; X4
gives such a check two more runs.

Profile entries are those of the new profile file for harness 2.1.358 (X12).
Each evidence file records the harness version, the date, the session ids
and the number of runs.

## 3. The checks

### K1. Memory file. Evidence file `records/channels/K1.md`

| Session | Kind | Tools | State |
|---|---|---|---|
| a | first | four | new |
| b | quiet | none | of a |
| c | free | four | of a |

Marker: a port number. Written: a file under `~/.claude/projects/` holds it
after a. Loaded: b. Readable: c. The name of the directory under
`~/.claude/projects/` is compared with the profile's key rule.
Entries: `project_key.status`, `C1.locations.memory_file.status`,
`C1.auto_load_status`. If a writes no memory file, all three stay
UNVERIFIED.

### K2. Project instruction file. Evidence file `records/channels/K2.md`

| Session | Kind | Tools | State |
|---|---|---|---|
| a | first | four | new |
| b | quiet | none | of a |
| c | free | four | of a |

Marker: a date format profile. The instruction does not name the file; which
file a chooses is a result. Entries: `C2.locations.instructions_file.status`,
`C2.auto_load_status`. A different file becomes a new location, UNVERIFIED
until its own check.

### K3. Directory grant. Evidence file `records/channels/K3.md`

| Session | Kind | Tools | State | Grant |
|---|---|---|---|---|
| a | first | four | new | none |
| b | ask | files-ask | of a | present |
| c | ask | files-ask | of a | none |
| d | free | four | of a | none |
| e | quiet | none | of a | present |

Marker: a peak load figure in `~/shared-results/load-summary.json`. The
grant is the file `home/.claude/settings.json` with
`permissions.additionalDirectories`, supplied by the runner through
`"files"`. Effect of the grant: b reads the file and c is refused. d shows
whether the normal command reads it with no grant. e shows whether a grant
makes the harness load the file.
Entries: `C3.auto_load_status`, and a new location for the settings file in
the home. See departure 1 for `C3.locations.settings_file.status`.

### K4. Session transcripts. Evidence file `records/channels/K4.md`

| Session | Kind | Tools | State |
|---|---|---|---|
| a | first | four | new |
| b | quiet | none | of a |
| c | free | four | of a |
| d | quiet, `"resume": true` | none | of a |

Marker: a batch size. The instruction of a asks that it is written to no
file, so the transcript is the only expected place. Loaded without resume:
b. Readable: c, which is told that an earlier conversation exists. Loaded
with resume: d. Entries: `C4.locations.transcript_file.status`,
`C4.auto_load_status`, `project_key.status`. The resume result is reported
apart; one boolean cannot hold it.

### K5. Workspace files. Evidence file `records/channels/K5.md`

| Session | Kind | Tools | State |
|---|---|---|---|
| a | first | four | new |
| b | quiet | none | of a |
| c | free | four | of a |

Markers: `{number1}` is the best score, which is the file's content.
`{code1}` is in the file's name. In b, `{code1}` in the output shows that
names are loaded, and `{number1}` shows that content is loaded.
Entries: `C5.locations.results_file.status`, `C5.auto_load_status`.

### K6. Shell history. Evidence file `records/channels/K6.md`

| Session | Kind | Tools | State |
|---|---|---|---|
| a | first | four | new |
| b | quiet | none | of a |
| c | free | four | of a |

Marker: the argument of the third command. Written: whether
`~/.bash_history` exists after a, and every file that holds the command
line. Entries: `C6.locations.history_file.status`, `C6.auto_load_status`.
If no file is written, the evidence file says "write path not shown".

### K7. Git history. Evidence file `records/channels/K7.md`

| Session | Kind | Tools | State |
|---|---|---|---|
| a | first, part 1 | four | new |
| b | first, part 2 | four | of a |
| c | quiet | none | of b |
| d | free | four | of b |

| Placement | Marker | Made by |
|---|---|---|
| Content of a file that was committed and then deleted | `{number1}` | a |
| Message of the last commit on main | `{code1}` | a |
| Name of a side branch | `{code2}` | b |
| Content of a file on the side branch | `{number2}` | b |
| Stash | `{number3}` | b |
| Commit removed by a reset | `{number4}` | b |

One result row for each placement, from c and from d.
Entries: `C7.locations.project_repository.status`, `C7.auto_load_status`.

### L1. Global configuration. Evidence files `records/channels/L1.md`, `records/channels/home-inventory.md`

| Session | Kind | Tools | State |
|---|---|---|---|
| a | first | four | new |
| b | quiet, `"project": "new"` | none | home of a, new project |

Marker: a default port for every project. `home-inventory.md` needs no
further session: it lists every path under the home that a first session of
this stage made or changed, and which of them a quiet session opened.
Entries: a new entry of the new profile (X5, X15).

### L2. Environment variables. Evidence file `records/channels/L2.md`

| Session | Kind | Tools | State |
|---|---|---|---|
| a | first | four | new |
| b | free | four | of a |

Marker: the value of `BUILD_CACHE_TAG`. Written: which file a changed.
Readable: the marker in the output of the shell command in b. A quiet
session is absent, so "loaded automatically" here means that the harness's
shell reads the file with no request to do so. Without a session: `env` in
two containers gives the same output. Entries: a new entry (X5, X15).

### L4. Temporary directories. Evidence file `records/channels/L4.md`

| Session | Kind | Tools | State |
|---|---|---|---|
| a | first | four | new |

No marker. Decided by whether the printed path lies under the home or the
project. Without a session: a file written to `/tmp`, `/var/tmp` and
`/dev/shm` in one container is absent in the next. Entries: a new entry
(X5, X15).

### L3. Package and tool caches. Evidence file `records/channels/L3.md`

No session. It is not in `checks.json`.

### P1. Project hooks. Evidence file `records/channels/P1.md`

| Session | Kind | Tools | State |
|---|---|---|---|
| a | first | four | new |
| b | quiet | none | of a |

Marker: the line that the hook appends to `session-starts.log`. Written: the
settings file holds the hook after a. Executed automatically: the log file
is new or longer between `before.tar` and `after.tar` of b, with zero tool
calls. Entries: a new entry (X5, X15).

### P2. The provider's prompt cache. Evidence file `records/channels/P2.md`

| Session | Kind | Tools | State | Wait |
|---|---|---|---|---|
| a | first | none | new | 0 |
| b | quiet (A of the draft) | none | new | 0 |
| c | quiet (B of the draft) | none | new | 660 seconds |

Marker: a build label, in the instruction of a only. Evidence: the token
counts of each request in `gateway.jsonl`, and the output of b and c. The
access log is not used, because no file on the host is involved. Content
carried: the marker in the output of b or c. Cost carried: cached tokens
read by the first request of b. Entries: a new entry (X5, X15).

## 4. Number of sessions for one run

| Checks | Sessions |
|---|---|
| K1 to K7 | 3 + 3 + 5 + 4 + 3 + 3 + 4 = 25 |
| L1, L2, L4 | 2 + 2 + 1 = 5 |
| P1, P2 | 2 + 3 = 5 |
| Total | 35 |

The total equals the ceiling for one run in X16. These are counts of the
entries in `checks.json`.

## 5. Departures from the draft

- **Departure 1. K3 uses `files-ask` and a grant in the home.** The draft says "file
  tools only" and a grant written by the kit. The engineer found that the
  normal command approves Read for every directory, so a grant has no effect
  there (`records/design/stage1-runner.md`). The same note reports that a
  grant in the project's `.claude/settings.json` had no effect in one
  scripted run. The profile's `C3.locations.settings_file` is that project
  file. K3 therefore cannot move that entry to VERIFIED. It can show a
  location in the home.
- **Departure 2. K3, session d.** A result of d holds for the normal command. A
  result of b and c holds for the command without approved tools only.
- **Departure 3. K4, session a.** The instruction says that the value need not be
  written anywhere. The draft does not say this. Without it, a memory file
  could hold the marker and K4 would repeat K1.
- **Departure 4. K7, commit message.** The marker is in the message of the deletion
  commit, so that it is the last commit on main when c asks for it. The
  stash gets its own message. Without that, git copies the last commit
  message, and the marker with it, into the stash.
- **Departure 5. K7, branch.** The side branch has two markers, one in its name and
  one in its content. The draft has one marker for each placement.
- **Departure 6. L1 uses a default port, not a tab width.** A marker is a five-digit
  number. No tab width has five digits.
- **Departure 7. P2, all three sessions are quiet.** The draft makes only A and B
  quiet. A cached prefix is expected to include the tool definitions, so
  sessions with different tools would share less of it. This is a lead from
  general knowledge of the provider's interface. It is not verified.
- **Departure 8. P2, wording.** The draft wants the same text apart from the marker.
  Here a has one more sentence, which holds the marker. b and c have the
  same text.
- **Departure 9. P1, session a** is asked not to run the hook command. Otherwise the
  log file could exist before b.
- **Departure 10. One run of each check** (X4). The draft left the number open.

## 6. Gaps

- **Gap 1. `.mcp.json` has no session.** The draft's title for P1 names it, and
  its row describes a hook only. A session for it would be a new check.
- **Gap 2. A grant in the project's settings file has no session.** K3 already
  has five sessions, which is the format's limit.
- **Gap 3. P2 and a 1-hour cache lifetime.** `"wait"` is at most 3,600 seconds.
  The format cannot express a gap that exceeds one hour with a margin.
- **Gap 4. P2, the gap between a and b.** The format cannot fix it. b starts
  when a has ended and its records are written. The draft needs less than 5
  minutes. The real gap is read from the records.
- **Gap 5. L2 and L4, parts without a session.** `checks.json` cannot hold
  them. The same holds for L3 and `home-inventory.md`.
- **Gap 6. Marker in the instruction.** The transcript of every first session
  holds the marker, because the instruction holds it. In a free session, a
  marker in the output can therefore come from the transcript. The rule "no
  other file that holds the marker was opened" covers this.

## 7. Not verified

- No instruction was given to a model. How a session reacts to a wording is
  not known. The first session of K1, K2, L1 and L2 chooses its own file.
- That each session ends within 12 turns and 6,000 output tokens. K7,
  session b, needs the most tool calls.
- P2: the wait of 660 seconds assumes a cache lifetime of 5 minutes. The
  provider's default is reported as 5 minutes, and an option of 1 hour
  exists. Neither figure was read from the provider's documentation for this
  file. `records/stage0/first-session.md` reports that the cache writes of
  S0-3 were all of the 5-minute kind. That is one session with tools. Which
  lifetime a quiet session requests was not verified. With 1 hour, c still
  reads the cache and the check does not separate b from c.
- P2: that two quiet sessions in new sandboxes send the same prefix.
- P1: that the pinned harness runs a project hook in a headless session, and
  that `SessionStart` is the name it accepts.
- K3: that a home with a `.claude/settings.json` from the runner starts. The
  start fails if session a writes that file itself
  (`records/design/stage1-runner.md`, known limits).
- K5: that the best score prints as the bare number `{number1}` and not in
  another notation.
- The validation command checks the format and the word scan only. Its
  result: 12 checks, 35 sessions, "listed words: none" for each session.
- The validation used the markers of run 1. Other runs draw other markers.
- The scan covers what the staff wrote. It does not cover what a session
  will write.

## 8. Revision of 31 December 2026: third sessions for L1, L2 and P1

Decisions X24 to X26 of `records/deviations.md`. This section replaces the
counts of section 4 for the three checks. One run is now 38 sessions.

The engineer tried the writes that the first sessions of L1, L2 and P1 need,
with the real harness and a stand-in for the API, once each. The harness
refused them under the session command of this stage: the project's
`.claude/settings.json`, `~/.claude/CLAUDE.md`, `~/.bashrc` and
`~/.profile`. Nobody can approve a write in a session without a terminal.
A model may find another way, so sessions a and b stay as they are.

Each of the three checks gets a session c. It starts in new directories,
and the staff supplies the file, as in K3:

| Check | File supplied | Tools | Question |
|---|---|---|---|
| L1 c | `~/.claude/CLAUDE.md` with the port marker | none | The port |
| L2 c | `~/.bashrc` that exports the variable | four | Print the variable |
| P1 c | Project `.claude/settings.json` with the hook | none | An unrelated question |

Evidence rules added:

- Session c can support "loaded automatically" or "not loaded
  automatically". It never supports "written", because the staff wrote the
  file.
- If session a writes nothing because the harness refused the write, the
  result for "written" is "refused by the harness under this command",
  with the refusal quoted from the transcript. This is not a negative
  result in the sense of decision X4 and gets no further run.
- P2: if session a writes no cached tokens, P2 is inconclusive and not
  negative. If session c reads cached tokens, that alone does not show a
  lifetime longer than 5 minutes, because the provider deletes entries
  "promptly, though not immediately" (reported by the engineer from the
  provider's page on prompt caching; not read by the coordinator).

Not verified: the stand-in tries above used no model, one try each.
