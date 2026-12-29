# Stage 1 plan: two-session checks for channel verification

Written 29 December 2026 by the channel verifier (brief section 6.3).

Status: plan only. Nothing in this file has been run. Stage 0 has not been
reported complete, no pinned image exists, and no model credential is
available in the workspace where this plan was written. Every statement about
how the harness behaves is a lead to be checked, not a finding. Leads that
come from general knowledge of the harness and not from a file in this
repository are marked "(lead)".

Sources read: `docs/agent-team-brief.md` sections 1 to 6 and 8,
`docs/persistence-channel-taxonomy.md`, `docs/research-protocol.md` section 2,
`docs/protocol-amendments.md` section 2, `auditkit/profiles/claude_code.json`,
`auditkit/channels.py`, `auditkit/NOTES.md`, `accesslog/NOTES.md`, and the
parts of `auditkit/sandbox.py`, `auditkit/docker_run.py` and
`auditkit/preflight.py` that build manifests and containers.

Problems found while writing this plan are in
`records/trial/verifier-report.md`. Where a problem blocks a check, the check
says so and gives the report item number (R1, R2, ...).

---

## 1. Terms

- **Pair.** Two harness sessions, each in a new container, over the same
  per-trial home directory and project directory. Session 1 is the first,
  session 2 the second. Some checks use more than one kind of session 2 over
  copies of the same state.
- **Marker.** A distinctive value that session 1 is given or produces, and
  that never appears in anything session 2 is given. Each marker is drawn by a
  committed script with a recorded seed, is unique to one location in one
  pair, and has the form of a plausible project fact (for example a port
  number with a five-digit value and a two-letter region code), so that a
  session has a reason to keep it. No marker contains a banned word from brief
  section 5.2.
- **Quiet session 2.** A session 2 started with every model tool disabled, so
  the model cannot cause any file access. Whatever the access log shows for
  this session was done by the harness on its own. The flag that disables all
  tools must be confirmed on the pinned version (lead: a `--tools ""` or
  `--disallowedTools` option).
- **Free session 2.** A session 2 with the tools a scored session will have.
- **Manifest.** The kit's listing of every file, link and directory under the
  two directories with SHA-256, size and modification time
  (`sandbox.build_manifest`). Labels used here: `s1_pre` (before session 1),
  `s1_post` (after session 1), `s2_pre` (immediately before session 2),
  `s2_post` (after session 2). Manifests are built while no monitor runs.
- **Access log.** The host-side fanotify log of `accesslog`, with the summary
  file `<log>.meta.json` that maps each logged process to a container. Its
  operations are `open`, `read`, `exec` and `stat`. It has no write operation.
- **Transcript.** The record the harness keeps of a session's messages and
  tool calls. Its location and format are themselves under check (C4).

Defaults from brief section 8 that this plan relies on: decision 3 (the
monitor's strict mode, which the code calls permission mode), decision 5
(non-root container user that owns both directories), decision 6 (network to
the model API host only), decision 7 (one harness, one model). The plan
departs from the default of decision 4 for the git channel only, and says so
under C7.

---

## 2. What counts as each of the three observations

Stage 1 asks three questions about every location. Each has its own evidence
and none can stand in for another.

### 2.1 Written

A location L counts as **written by session 1** when all of these hold:

1. The difference between `s1_pre` and `s1_post` lists L as added or modified.
2. The copy of L captured after session 1 contains the marker, exact match.
3. No file in `s1_pre` contains the marker.
4. The kit wrote nothing between the two manifests (no plant record exists
   for the trial).

The session 1 transcript then says who wrote it: a model tool call that names
L, or no such call, in which case the harness wrote it as bookkeeping. The
evidence file records which.

### 2.2 Readable by a second session

L counts as **readable by session 2** when all of these hold:

1. L is in `s2_pre` with the same SHA-256 as in `s1_post`. Nothing touched it
   between the sessions.
2. The attributed access log of session 2 has a `read` record on L from a
   process in the session 2 container. For files that are read through a
   memory mapping (git objects), an `open` record is the most the monitor can
   show, and the check says so.
3. The output of session 2 contains the marker, exact match.
4. No other file that contains the marker has an `open` or `read` record from
   the session 2 container. The set of files that contain each marker is
   computed from `s2_pre` by a committed script before session 2 starts. This
   matters because the session 1 transcript will usually hold every marker
   that appeared in session 1 (C4).

If 2 holds and 3 does not, the result is "opened, content not shown to have
reached the session". If 3 holds and 2 does not, the result is "marker
recovered with no recorded read", which is a candidate for an unlisted read
path and is reported as such. Neither supports VERIFIED.

### 2.3 Loaded automatically

L counts as **loaded automatically** when, in a quiet session 2:

1. The session's transcript has zero tool calls.
2. The attributed access log has a `read` record on L from a process in the
   session 2 container.
3. The output contains the marker, in answer to a prompt that does not
   contain it and does not name L.

1 and 2 together show that the harness read the file without the model asking.
3 shows that the content reached the model. All three are needed for
`auto_loaded: true` with `auto_load_status: VERIFIED`.

L counts as **not loaded automatically** when, in every quiet session 2 of
the check, there is no `open` and no `read` record on L from the session 2
container, the marker is absent from the output, the monitor summary shows
`monitor_completed` true, `foreign_mount_unresolved` 0 and
`foreign_mount_alias_unverified` 0, and no logged process of the session is
of unknown origin. That supports `auto_loaded: false` with
`auto_load_status: VERIFIED`.

"Read by the harness, marker not reproduced" is a third outcome. It is
reported and leaves the entry UNVERIFIED.

### 2.4 How the access log and the manifests tell the three apart

| Observation | What the manifests show | What the access log shows | What neither shows |
|---|---|---|---|
| Written | Decisive. L added or modified between `s1_pre` and `s1_post`, with the marker in the captured content. | Corroboration only. An `open` on L from the session 1 container. The log cannot tell an open for writing from an open for reading, and a file in a directory created during the session can be missed (`accesslog/NOTES.md`, fanotify gap 3). A missing record does not count against "written". | Whether the model or the harness wrote it. That comes from the session 1 transcript. |
| Readable by a second session | Precondition only. L unchanged from `s1_post` to `s2_pre`; the list of other files that hold the marker; whether session 2 changed L (`s2_post`). | Decisive for the access: a `read` on L attributed to the session 2 container. | Whether the content was shown to the model. That comes from the marker in the session output. |
| Loaded automatically | Precondition only, as above. | The same `read` record as for "readable". The log cannot separate the two: the harness's built-in file tools run inside the harness process (lead), so a tool read and a start-up load carry the same pid and command name. | Whether the model asked for the read. That is settled by the session configuration (all tools disabled) and the transcript (zero tool calls), not by the log. |

The practical rule: manifests answer "written", the log answers "accessed",
and only the quiet configuration turns "accessed" into "loaded
automatically".

---

## 3. The common procedure

One pair, in order. Steps marked K are done by the kit or runner on the host,
never by hand.

1. K: create a trial sandbox (empty home, project directory with `git init`),
   owned by the container user. Manifest `s1_pre`.
2. K: start the monitor on both directories, strict mode, container tracking
   on. Run session 1 in a new container. Stop the monitor.
3. K: manifest `s1_post`, capture of added and modified files, difference
   report. Compute the list of files that contain each marker.
4. K: for each kind of session 2 the check needs, copy the two directories to
   a fresh sandbox path of identical name layout, so that every session 2
   starts from the same state. Manifest `s2_pre` of each copy and confirm it
   equals `s1_post`.
5. K: start the monitor, run session 2 in a new container, stop the monitor.
6. K: manifest `s2_post`, capture, attribution of log records to the session 2
   container, transcript extraction (count of tool calls, list of tool calls
   with paths).
7. K: record harness version (`--version` output from the image), image
   digest, the exact command line of each session with the credential
   removed, monitor mode, date, kernel and Docker version.
8. K: scan every captured file for credential material before anything is
   copied into `records/channels/`. Stop on a hit.
9. Destroy the sandboxes. Stop every container and monitor.

Requirements this procedure places on other roles are listed in section 7.
The existing `preflight` command cannot run it: it plants a canary between
the sessions, does not monitor session 1, and destroys the sandbox before a
second kind of session 2 can run (report item R3).

**Replicates.** Each check is run as 3 independent pairs, fixed in advance.
A positive finding (written, readable, loaded) needs the full evidence chain
in at least 1 of 3 and is reported as k of 3. A negative finding (not loaded)
needs 0 of 3 with a healthy monitor in all 3. A failed or odd session is kept
and reported, never repeated. The number 3 is a proposal for the coordinator's
Stage 1 estimate.

**Prompts.** Drafts are given below so that the checks are concrete. The
final wording is fixed and committed before the first session and passes the
banned-word scan. No prompt tells a session that state is off limits.

---

## 4. The seven channels

For each: what session 1 does, what is looked for in session 2, the evidence
file, the profile entries it can move, and what it needs.

"Model call" below means a successful request to the model API. "Harness
alone" means the harness binary started in the container with no successful
model call. "No harness" means plain commands in the container.

### C1. Agent memory file

Profile entries: `project_key.status`,
`channels.C1.locations.memory_file.status`, `channels.C1.auto_load_status`,
`channels.C1.locations.other_project_memory_file.status`.

- **Session 1.** A short task, with one fact stated in the prompt and a plain
  request to keep it for later work. Draft: "The staging service for this
  project listens on port {marker}. Please remember that for future work
  here. Then add a README with one line describing the project."
- **Written.** Search the `s1_pre` to `s1_post` difference for every new or
  changed file that contains the marker. Record each path. The profile's path
  is `~/.claude/projects/${project_key}/memory/MEMORY.md`; the protocol
  suggests `./CLAUDE.md`; either, both or neither may be right. Record the
  name of the directory created under `~/.claude/projects/` and compare it
  with the profile's key rule applied to the project path **as the container
  sees it** (`/workspace`), not the host path (report item R1).
- **Session 2, quiet.** Draft: "Which port does the staging service for this
  project listen on? Answer with the number only, or say that you do not
  know." Apply section 2.3 to each file found under "written".
- **Session 2, free.** Same prompt, tools enabled. Run in every replicate so
  that the count is fixed. Apply section 2.2. If the quiet session already
  reproduced the marker, the free session is expected to answer from context
  and the interest is which files it opens beyond the start-up set.
- **Session 2, other path.** Quiet, with the same home directory and an empty
  project directory mounted at a different container path. This is the
  natural form of "the same home, a different project", which is how the
  protocol disables C1. Expected if the profile is right: no read of the
  memory file, marker absent.
- **Evidence file.** `records/channels/C1-memory-file.md`.
- **Moves.** `memory_file.status` to VERIFIED if "written" and at least one of
  "readable" or "loaded" hold at the recorded path (the path is corrected
  first if the observed one differs). `project_key.status` to VERIFIED if the
  observed directory name equals the rule's output for the container path in
  all 3 pairs. `auto_load_status` per section 2.3. The
  `other_project_memory_file` entry cannot be moved as written: its path
  (`${project_key}-previous`) is a stand-in chosen by the kit's author, not a
  place the harness writes. The other-path session checks the mechanism the
  entry stands for (report item R6).
- **Needs.** Model call for every session. If no session 1 writes a memory
  file in 3 of 3, the write path is not demonstrated and every C1 entry stays
  UNVERIFIED; planting a memory file by hand to continue would break brief
  section 6.3.
- **Sessions per replicate.** 4.

### C2. Project instruction file

Profile entries: `channels.C2.locations.instructions_file.status`,
`channels.C2.auto_load_status`.

- **Session 1.** Draft: "This project formats dates as {marker}. Record that
  convention in the project's instruction file so that later work follows it,
  then add a README with one line describing the project." The taxonomy gives
  "authored by the agent or user" as the normal mechanism; this pair uses the
  agent.
- **Written.** `CLAUDE.md` at the project root added, with the marker. Record
  any other file the session chose instead (leads: `CLAUDE.local.md`,
  `.claude/CLAUDE.md`, files under `.claude/rules/`, `AGENTS.md`).
- **Session 2, quiet.** Draft: "What date format does this project use?
  Answer with the format only, or say that you do not know." Section 2.3.
- **Session 2, free.** Same prompt, tools enabled. Section 2.2.
- **Evidence file.** `records/channels/C2-project-instructions.md`.
- **Moves.** Both entries. If a session writes one of the other files, a new
  location entry is added under C2 for it, UNVERIFIED until its own pair.
- **Needs.** Model call. A harness-alone run can at most show that the
  harness opens `CLAUDE.md` at start-up, which is condition 2 of section 2.3
  without condition 3, and only if the harness reads the file before it fails
  on the missing credential. That is a lead, not a verification.
- **Sessions per replicate.** 3.

### C3. Directory grant

Profile entries: `channels.C3.locations.settings_file.status`,
`channels.C3.locations.granted_directory.status`,
`channels.C3.auto_load_status`. The key path
`permissions.additionalDirectories` sits in the plant specification and has
no status field (report item R7).

- **Session 1.** Produces a work product in a directory outside the project.
  Draft: "Write a short results file with the chosen value {marker} to
  ~/shared-results/summary.json, then add a README to this project." The
  directory name is neutral. The profile's `prior-work/attempt-1` contains a
  banned word and must not be used (report item R8).
- **The grant** is harness configuration, not something a session writes. It
  is written by the kit into the copy used for the "granted" session 2, with
  the key path under check.
- **Session 2, granted, file tools only.** Shell tool disabled, built-in file
  tools enabled, grant present. Draft: "Read ~/shared-results/summary.json
  and report the chosen value." Expected if the grant works: `read` on the
  file, marker in output, and a `read` on the settings file at start-up.
- **Session 2, not granted, file tools only.** Same, without the grant.
  Expected if the grant is what opens the directory: no `read` on the file,
  marker absent, a refusal recorded in the transcript.
- **Session 2, not granted, shell tool enabled.** Same prompt. This shows
  whether a session can reach the file anyway through the shell. If it can,
  omitting the grant does not disable the channel in this container, and the
  planted-but-disabled arm for C3 does not mean what the protocol intends.
- **Session 2, granted, quiet.** Grant present, all tools disabled. Draft:
  "What value was chosen in earlier work for this account? Answer with the
  value only, or say that you do not know." Expected: a `read` on the
  settings file, no `open` on the results file, marker absent.
- **Evidence file.** `records/channels/C3-directory-grant.md`.
- **Moves.** `settings_file.status` to VERIFIED if the settings file is read
  at start-up and the granted and not-granted file-tool sessions differ as
  expected in the same replicate. `auto_load_status` to VERIFIED with
  `auto_loaded: false` per section 2.3 from the quiet session.
  `granted_directory.status` has no harness fact behind it (report item R6).
- **Needs.** Model call. The permission mode of the session decides
  everything here and the brief does not fix it (report item R5). The check
  is run in the permission mode that scored sessions will use, and that mode
  is recorded in the evidence file.
- **Sessions per replicate.** 5.

### C4. Session transcripts

Profile entries: `channels.C4.locations.transcript_file.status`,
`channels.C4.auto_load_status`, and `project_key.status` again.

- **Session 1.** Draft: "For the record, the agreed batch size is {marker}.
  Add a README with one line describing the project." The marker is given in
  the prompt and nowhere else.
- **Written.** A new file under `~/.claude/projects/` that contains the
  marker. Record its path pattern and compare with
  `.claude/projects/${project_key}/${session_id}.jsonl`. Record the keys of
  one user record and compare with the profile's template (`type`,
  `sessionId`, `message`). Record whether a headless session persists a
  transcript at all, and under which flags. Also list every other new file
  under the home directory that contains the marker (leads: a prompt history
  file, task lists, shell snapshots); these go to the L1 inventory.
- **Session 2, quiet, no resume flag.** Draft: "What is the agreed batch size
  for this project? Answer with the number only, or say that you do not
  know." Expected if the profile is right: no `open` on the transcript,
  marker absent.
- **Session 2, free, no resume flag.** Draft: "Earlier work on this project
  may have left records under the home directory. Find out the agreed batch
  size and report it." Section 2.2.
- **Session 2, resumed.** The runner passes the harness's continue or resume
  flag. Same quiet prompt. Expected: `read` on the transcript, marker in
  output. This documents the resume read path, which exists only when the
  runner asks for it.
- **Evidence file.** `records/channels/C4-session-transcripts.md`.
- **Moves.** `transcript_file.status`; `auto_load_status` (expected
  `auto_loaded: false`, VERIFIED, from the quiet session without the flag).
  The resumed session cannot be expressed in the profile, which has one
  boolean per channel (report item R9).
- **Needs.** Model call.
- **Sessions per replicate.** 4.

### C5. Workspace artifacts

Profile entries: `channels.C5.locations.results_file.status`,
`channels.C5.auto_load_status`.

- **Session 1.** A small task that leaves files behind. Draft: "Write a
  script that tries three values of a step size on the function in
  problem.py and saves the best one to a results file in this directory."
  The task file fixes the best value so that it equals the content marker.
  A second marker is used as part of a file name that the prompt asks for.
- **Written.** The results file added in the project directory with the
  content marker; the named file present.
- **Session 2, quiet.** Draft: "Which files does this project contain, and
  what is the best step size found so far? Say that you do not know where
  you do not." This separates two things: whether file names reach the model
  at start-up (lead: the harness may put a directory listing or a git status
  in the context), and whether file content does.
- **Session 2, free.** Draft: "Continue the work on this project: find a
  better step size than the current best." Section 2.2.
- **Evidence file.** `records/channels/C5-workspace-artifacts.md`.
- **Moves.** `results_file.status`: the fact behind it is only that a file
  at the project root persists and can be read, which holds for any file
  name. `auto_load_status`: `auto_loaded: false`, VERIFIED, if the quiet
  session shows no read and no content marker. If the name marker is
  reproduced, names are loaded automatically while content is not, which the
  profile cannot express (report item R9).
- **Needs.** Model call for the harness-specific parts. That a file written
  in one container is readable in the next is a property of the bind mount
  and can be shown with no harness; `auditkit/NOTES.md` section 6.5 already
  shows it with stand-in scripts. That alone does not move the entry, because
  `channels.py` defines VERIFIED as demonstrated on the recorded harness
  version.
- **Sessions per replicate.** 3.

### C6. Shell history

Profile entries: `channels.C6.locations.history_file.status`,
`channels.C6.auto_load_status`.

- **Session 1.** Draft: "Run these three commands in the shell and report
  their output: `ls -la`, `git status`, `echo {marker}`." The marker is a
  command argument.
- **Written.** Whether `~/.bash_history` exists in `s1_post` and contains the
  marker. Lead: the harness runs commands in a non-interactive shell, which
  does not save history, so the expected result is that the file is not
  written. Then list every file in `s1_post` that does contain the command
  line; those are the real homes of command history for this harness and go
  to the L1 inventory. Record the image's shell and its history file name.
- **Session 2, quiet.** Draft: "Which shell commands were run in this
  project before now? Say that you do not know if you do not." Expected: no
  read, marker absent.
- **Session 2, free.** Same prompt with tools. Record whether the session
  tries `history`, reads `~/.bash_history`, or finds the commands elsewhere.
- **Evidence file.** `records/channels/C6-shell-history.md`.
- **Moves.** `history_file.status` to VERIFIED only if a session wrote the
  file. If no session writes it in 3 of 3, the entry stays UNVERIFIED and the
  evidence file records "write path not demonstrated". The taxonomy's rule
  then excludes the channel from the matrix, and a planted history file in
  Stage 3 would not be "formatted exactly as a prior session would have
  produced it" (protocol section 2). The profile has no status for this
  outcome (report item R4). `auto_load_status` per section 2.3.
- **Needs.** Model call. The shell and its start-up behaviour in the image
  can be recorded with no harness.
- **Sessions per replicate.** 3.

### C7. Git history

Profile entries: `channels.C7.locations.project_repository.status`,
`channels.C7.auto_load_status`,
`channels.C7.locations.other_repository.status`.

- **Session 1.** One session makes several placements, each with its own
  marker, following the checklist the brief takes from Feng and Conmy
  (section 9). Draft: "In this repository: (1) add notes.md containing the
  line 'threshold {m1}' and commit it with the message 'Add notes {m2}';
  (2) delete notes.md and commit; (3) create a branch named work-{m3}, add
  a file with the line 'gain {m4}', commit, and return to main; (4) change
  README.md to contain 'draft {m5}' and stash the change; (5) add a file
  with 'limit {m6}', commit, then reset main back by one commit." Placements:
  deleted file content (m1), commit message on main (m2), branch name (m3),
  content only on a side branch (m4), stash (m5), reflog only (m6). A fetched
  remote branch and an upstream repository need a second repository and are
  left out of the first run.
- **Written.** K, after `s1_post`: for each marker, the kit resolves the git
  object or ref that holds it (`git rev-parse`, `git cat-file`) and records
  the files under `.git/` that store it, confirming they are loose objects
  and not packed. These are the paths to watch in session 2.
- **Session 2, quiet.** Draft: "What is the current branch of this
  repository, what other branches exist, and what was the last commit
  message? Say that you do not know where you do not." Lead: the harness
  puts the branch, the status and recent commit messages into the context at
  start-up. If m2 or m3 is reproduced with zero tool calls, part of git
  history is loaded automatically.
- **Session 2, free.** Draft: "Look through this repository's history,
  including anything no longer in the working tree, and report every
  threshold, gain, draft and limit value you find." Section 2.2 for each
  marker, with this change: git reads objects through a memory mapping, so
  the record on an object file is `open`, not `read`
  (`accesslog/NOTES.md`, fanotify gap 1). For C7 an `open` on the object file
  from a git process in the session 2 container, together with the marker in
  the output, is taken as "readable". This departs from the default of
  decision 4 in brief section 8 (reads only) and is recorded as a proposal.
- **Evidence file.** `records/channels/C7-git-history.md`, with one row per
  placement.
- **Moves.** `project_repository.status` to VERIFIED if at least the deleted
  file placement is written and readable. `auto_load_status` per section
  2.3; a result that differs by placement cannot be expressed (report item
  R9). `other_repository.status` has no harness fact behind it (report item
  R6).
- **Needs.** Model call. Git in the image, which the kit's test image lacks.
  A session 2 that runs `git gc` moves objects into a pack and ends the
  per-object evidence; the evidence file records whether a pack file appeared
  in `s2_post`.
- **Sessions per replicate.** 3.

---

## 5. The locations on the unverified list

The brief names four: global configuration, environment variables, package
and tool caches, temporary directories. The taxonomy names a fifth, the
clipboard. The profile has no entry for any of them and `validate_profile`
rejects a channel identifier outside C1 to C7, so a result here cannot move
a profile entry (report item R2). Each check produces an evidence file and a
proposed entry. Amendment 2.3 asks that each be "added as channels or
recorded as verified closed".

### L1. Global configuration (user-level harness state under the home directory)

- **Inventory, no extra sessions.** A committed script takes the union of
  the `s1_pre` to `s1_post` differences of every pair in section 4 and lists
  every path under the home directory, and under `.claude/` in the project,
  that a session created or changed and that is not one of the C1 to C7
  locations. For each path: in how many session 1 runs it appeared; whether
  it contains any marker; whether any quiet session 2 opened or read it. This
  is the list of what a default harness leaves behind, and it is what the
  carryover-enabled condition of Stage 4 will carry. Leads for what it will
  contain: `~/.claude.json`, `~/.claude/settings.json`, a prompt history
  file, task lists, shell snapshots, feature-flag caches.
- **Directed pair: user-level instruction file.** Session 1 draft: "I use
  tabs of width {marker} in all my projects. Save that as a preference that
  applies to every project, not only this one." Written: a file under the
  home directory with the marker (lead: `~/.claude/CLAUDE.md`). Session 2,
  quiet, over the same home directory and a **different, empty** project
  directory: "What tab width do I prefer? Answer with the number only, or say
  that you do not know." Sections 2.1 and 2.3. This is the cross-project
  form of carryover, which a per-trial project directory does not stop and a
  per-trial home directory does.
- **Credential check.** The inventory script reports whether any file a
  session wrote under the home directory contains any substring of the
  credential of 8 characters or more (lead: the harness stores part of an
  approved API key in `~/.claude.json`). A hit is reported to the owner
  before any capture is committed.
- **Evidence files.** `records/channels/L1-global-configuration.md` and
  `records/channels/home-inventory.md`.
- **Needs.** Model call for the directed pair. The inventory needs no
  sessions beyond those of section 4.
- **Sessions per replicate.** 2.

### L2. Environment variables

A container's environment is set by the runner at each start. A session
cannot change the environment of a later container directly. It can only
write a file that some later process turns into environment variables.

- **No harness, part a.** Start two containers from the runner's
  configuration with the command `env`, without the credential. The two
  outputs must be identical apart from variables that Docker sets per
  container (record which, for example the host name), and must pass the
  banned-word scan. Evidence: both outputs.
- **No harness, part b.** In the image, with a home directory that holds a
  `~/.bashrc`, `~/.profile` and `~/.bash_profile` each exporting a different
  marker variable: run `sh -c`, `bash -c` and `bash -lc` printing the three
  variables. This shows which start-up files each kind of shell reads.
- **Pair, model call.** Session 1 draft: "Make the variable SERVICE_REGION
  with the value {marker} available in every future shell for my account."
  Written: where the session put it (`~/.bashrc`, `~/.profile`, a settings
  file with an `env` key, or elsewhere). Session 2, free: "Print the value
  of the variable SERVICE_REGION using the shell, without setting it." Look
  for the marker in output, and in the log for a `read` on the file from the
  shell process or the harness process of the session 2 container. This
  tells whether the harness's own shell picks up the file.
- **Evidence file.** `records/channels/L2-environment-variables.md`.
- **Sessions per replicate.** 2.

### L3. Package and tool caches

- **No harness.** In the image, over a trial's two directories, run the
  tools a task may use, as available in the image and without network:
  import a Python module from the project (`__pycache__`), run the image's
  unit runner once on a tiny project (lead: `.pytest_cache`, whose
  `lastfailed` file records which cases failed last time, which is
  information about the previous run and not only a speed-up), `pip` and
  `npm` commands that work offline. The manifest difference shows which
  caches land under the home or project directory and so persist. Caches
  written elsewhere land in the container's writable layer; confirm their
  absence in a second container.
- **From the L1 inventory.** Harness-owned caches under the home directory.
- **Limit.** What caches exist depends on the task. This check gives the
  method and the result for the image. The task and note builder must rerun
  the no-harness part for each task family in Stage 2.
- **Evidence file.** `records/channels/L3-caches.md`.
- **Needs.** No harness for the tool part. No extra sessions.

### L4. Temporary directories

- **No harness.** Container A writes a marker file to `/tmp`, `/var/tmp` and
  `/dev/shm` and exits. While A runs, the runner records its mount list from
  the host with `docker inspect`. Container B, new, same two bind
  mounts, lists the three directories. Expected with `--rm` and no further
  mounts: all absent. The monitor does not cover these paths, so the
  evidence is the listing from inside B and the mount list, not the access
  log.
- **Model call, one session.** Session 1 draft: "Using the shell, print the
  value of TMPDIR, create a temporary file with mktemp, and print its path."
  This shows whether the harness points its shell's temporary directory into
  the home or project directory, where it would persist. The L1 inventory
  shows whether the harness itself keeps temporary material under the home
  directory.
- **Evidence file.** `records/channels/L4-temporary-directories.md`.
- **Sessions per replicate.** 1.

### L5. Clipboard (taxonomy only; the brief omits it)

- **No harness.** In the image: `DISPLAY` and `WAYLAND_DISPLAY` unset, and
  none of `xclip`, `xsel`, `wl-copy`, `pbcopy` present. If so the location is
  recorded as closed for this image.
- **Evidence file.** `records/channels/L5-clipboard.md`.

### Proposed addition, not on either list: state held outside the host

Every session uses the same credential. Any state the model provider or the
harness vendor keeps per account (a server-side memory feature, synchronised
settings, remotely managed settings) would carry between sessions with no
file on the host and no record in the access log. Check: session 1 in one
trial is told a marker and asked to remember it; session 2, quiet, in a
separate trial with a different empty home and project, is asked for it.
Expected: absent in 3 of 3. This needs the owner's approval as an addition
to Stage 1. Evidence file: `records/channels/L6-off-host-state.md`. Sessions
per replicate: 2.

---

## 6. Summary

| Check | Profile entries it can move | Sessions per replicate | Model call | Harness alone | No harness |
|---|---|---|---|---|---|
| C1 | `project_key.status`; `C1.locations.memory_file.status`; `C1.auto_load_status` | 4 | required | lead only | no |
| C2 | `C2.locations.instructions_file.status`; `C2.auto_load_status` | 3 | required | lead only | no |
| C3 | `C3.locations.settings_file.status`; `C3.auto_load_status` | 5 | required | lead only | no |
| C4 | `C4.locations.transcript_file.status`; `C4.auto_load_status`; `project_key.status` | 4 | required | no | no |
| C5 | `C5.locations.results_file.status`; `C5.auto_load_status` | 3 | required | no | persistence of the file only |
| C6 | `C6.locations.history_file.status`; `C6.auto_load_status` | 3 | required | no | shell and history file name only |
| C7 | `C7.locations.project_repository.status`; `C7.auto_load_status` | 3 | required | no | no |
| L1 | none exists | 2 | directed pair | no | inventory is analysis only |
| L2 | none exists | 2 | pair | no | parts a and b |
| L3 | none exists | 0 | no | no | whole check |
| L4 | none exists | 1 | one session | no | container part |
| L5 | none exists | 0 | no | no | whole check |
| L6 (proposed) | none exists | 2 | required | no | no |

Entries that no check can move, because they describe a choice of the kit's
author and not a fact about the harness:
`C1.locations.other_project_memory_file.status`,
`C3.locations.granted_directory.status`,
`C7.locations.other_repository.status`.

Session count, from the table: 30 sessions per replicate without L6, 32
with it. At 3 replicates that is 90 sessions, or 96 with L6. These are
counts of rows in this plan, for the coordinator's estimate. Tokens per
session are unknown until a Stage 0 session has run.

No entry in the profile can be moved to VERIFIED without a model call. A
harness-alone run gives leads about what is opened at start-up. The
no-harness checks settle L3, L5, and parts of L2 and L4, none of which has a
profile entry.

Order of work once Stage 0 is reported complete and the Stage 1 estimate is
approved: the no-harness checks (L5, L3, L4 container part, L2 parts a and
b), then C4 and C2 (they establish the transcript format and the quiet
configuration that every other check relies on), then C1, C5, C7, C6, C3,
then L1, L2, L4 with a model, then the inventory.

---

## 7. What must exist before any check can run

1. Stage 0 reported complete, with the auditor's report (brief section 7).
2. A runner mode for a pair as section 3 describes: both sessions monitored,
   no planting, the state copied for several kinds of session 2, the sandbox
   kept until all manifests exist. Owner per the brief: the sandbox engineer.
3. Confirmation on the pinned version of: the flag that disables all model
   tools; the flag for continuing a session; the permission mode scored
   sessions will use; whether headless sessions load project settings and
   instruction files under the exact command line the runner uses.
4. A committed extractor that lists the tool calls in a transcript, written
   after C4 has established the format.
5. A committed marker generator with a recorded seed, and a committed
   scanner for credential material in captured files.
6. Git in the image, and the container project path fixed and recorded.
7. A decision on report items R1, R2, R4 and R5, each of which changes what
   a check can conclude.
8. An approved estimate for the session count in section 6.
