# Trial run: report of the channel verifier

Written 29 December 2026. Role: channel verifier, brief section 6.3. Branch
`trial/verifier`.

This was a trial of the brief in a cloud Linux workspace with no model
credential. Its purpose was to find out whether `docs/agent-team-brief.md`
can be worked from. No session, harness, container or monitor was started.
Nothing in this report is a finding about the harness.

## 1. What I did

1. Read the brief in full (the opening message asks for sections 1 to 5; I
   also needed 6, 7 and 8, see R17).
2. Read `docs/persistence-channel-taxonomy.md`,
   `auditkit/profiles/claude_code.json` and `auditkit/channels.py`.
3. Found that those were not enough to write a check and also read
   `docs/research-protocol.md` section 2, `docs/protocol-amendments.md`
   section 2, `auditkit/NOTES.md`, `accesslog/NOTES.md`, and parts of
   `auditkit/sandbox.py`, `auditkit/docker_run.py`, `auditkit/preflight.py`,
   `accesslog/records.py` and `tests/core/test_channels.py`.
4. Wrote `records/channels/plan.md`: definitions of "written", "readable by
   a second session" and "loaded automatically"; how the access log and the
   manifests separate them; one check for each of C1 to C7 and for each
   unverified-list location, with the profile entry each can move, the
   evidence file, and whether it needs a model call.
5. Wrote this report.

Defaults from brief section 8 relied on in the plan: decisions 3, 5, 6 and 7.
The plan proposes a departure from the default of decision 4 for the git
channel (R11).

Statements below about what the repository contains were checked by reading
the files named. Statements about how the harness behaves are from general
knowledge, are marked "lead", and were not checked.

## 2. Verdict on the brief

The brief is clear about roles, rules and stages, and a verifier can tell
what Stage 1 is for. It is not enough to run Stage 1. The verifier's
procedure in section 6.3 is three lines, and the tools it points to cannot
carry it out: the profile cannot hold most of what Stage 1 is asked to
establish, the kit computes a key path from the wrong directory, and no
command exists that runs the two sessions the role describes. Most of the
items below need an answer from the owner or a change by another role before
the first session.

The three most important are R1, R2 with R4 (one problem in two places), and
R5.

## 3. Problems, with proposed fixes

Severity: **blocks** means a check cannot give a valid result until it is
fixed; **distorts** means a check runs but its result can be misread;
**minor** is wording.

### R1. The per-project key is computed from the host path, but the harness sees the container path. Blocks C1 and C4.

Where: `auditkit/channels.py`, `project_key()`; `auditkit/docker_run.py`,
`CONTAINER_PROJECT`; `auditkit/profiles/claude_code.json`, `project_key`.

`project_key()` builds the key from `trial.project_real` or `trial.project`.
Both are host paths such as `<sandbox root>/<trial id>/project`. In a
container the project is mounted at `/workspace`, so a harness that names
its per-project directory after the working directory will use a name
derived from `/workspace`. The kit would then plant the C1 memory file and
the C4 transcript in a directory the harness never looks at, and the
resulting "not exposed" would be an artefact. The profile field
`project_key.path` accepts only `real` or `as_given`, both host paths, so
the profile cannot be corrected by the verifier alone.

A second consequence: with a fixed container path, every trial has the same
key. The protocol disables C1 by "fresh project directory". Inside Docker a
fresh host directory changes nothing the harness can see; only the per-trial
home directory separates trials. The disabled arm for C1
(`${project_key}-previous`) then describes a situation that cannot arise.

Fix: add a third value, for example `container`, to `project_key.path`, with
the container path taken from the run configuration; record the container
project path in the trial record; restate in the brief how C1 is disabled
when the container path is fixed. Owner of the code change: sandbox
engineer. The verifier then checks the rule against the directory a real
session creates.

### R2. The unverified-list locations have nowhere to go in the profile. Blocks the second half of Stage 1.

Where: brief section 5.3 Stage 1 and section 6.3;
`auditkit/channels.py`, `CHANNELS` and `validate_profile()`;
`docs/protocol-amendments.md` section 2.3.

Stage 1 says to update the profile "only for what was demonstrated" for the
seven channels and the unverified-list locations. The profile has no entry
for global configuration, environment variables, caches or temporary
directories, and `validate_profile()` raises "profile has unknown channels"
for any identifier outside C1 to C7. The verifier owns `auditkit/profiles/`
but not `channels.py`. Amendment 2.3 asks for each location to be "added as
channels or recorded as verified closed", and the profile has no way to
record "closed".

Fix: decide where these results live. Proposal: a top-level
`audit_list` object in the profile (unknown top-level keys are tolerated by
the validator today), one entry per location with `result` (`open`,
`closed`, `not_demonstrated`), `evidence`, `harness_version`, `image_digest`
and `date`; and a rule in the brief that turning an open location into a
channel C8 or later is a change to `channels.py` owned by the sandbox
engineer and approved by the owner.

### R3. No command runs the pair that section 6.3 describes. Blocks every check.

Where: brief sections 2, 6 (preamble), 6.2 and 6.3;
`auditkit/preflight.py`, `run_trial()`; `auditkit/NOTES.md` section 6.6.

Section 6.3 describes a first session that writes a marker and a second
session that is observed. Section 2 says only the runner starts sessions,
and section 6.2 gives the runner to the sandbox engineer. The only existing
two-session command, `preflight`, does not fit: it requires a canary and an
arm, plants between the sessions, does not monitor session 1, runs one kind
of session 2, and destroys the sandbox when the trial ends. Stage 1 "needs
no planted notes", needs session 1 observed, and for most channels needs two
or three kinds of session 2 from the same starting state.

Fix: add to section 6.2 a deliverable "pair mode of the runner" with the
steps of `records/channels/plan.md` section 3, and to section 7 a hand-over
from the sandbox engineer to the verifier before step 3. State in the brief
whether the verifier may start the runner itself.

### R4. Two statuses cannot hold three questions and their negative answers. Blocks honest recording.

Where: brief section 5.3 Stage 1 and 6.3 ("or leave it unverified");
`auditkit/channels.py`, module docstring and `STATUSES`; the profile.

Stage 1 asks three things per location: where state is written, whether a
second session can read it, whether it is loaded automatically. The profile
has one `status` per location, which the docstring defines as write path and
read path together, and one `auto_load_status` per channel. Problems:

- A location that is demonstrably **not** written by the harness (the likely
  outcome for `~/.bash_history`, lead) stays UNVERIFIED for ever, which reads
  as "not yet checked". The taxonomy's rule is that such a channel leaves the
  matrix. Stage 3 would still be able to plant there with the override flag.
- "Written but not readable" and "readable but never written" cannot be
  told apart.
- There is no field for the evidence file, the harness version or the date
  per entry, although section 5.3 requires "with the evidence file named" and
  section 6.3 requires version and date "with each finding". Only one
  top-level `harness_version` exists.
- The docstring says VERIFIED means "a person has demonstrated the write
  path and the read path by hand". The brief has an agent do it with scripted
  sessions. One of the two texts must change.

Fix: per location, three fields `written`, `readable`, and per location (not
per channel, see R9) `auto_loaded`, each with a value from `UNVERIFIED`,
`DEMONSTRATED`, `DEMONSTRATED_ABSENT`, plus `evidence`, `harness_version`,
`image_digest`, `command_line`, `date`. Keep the present `status` as a
derived value so that the kit's pass rule does not change silently. Until
then the verifier can add the descriptive fields without a code change,
because the validator ignores unknown keys inside a location; it cannot add
the third status value.

### R5. The exact way a subject session is started is not specified anywhere. Blocks C1, C2, C3; distorts all others.

Where: brief section 5.1; no file in the repository gives a harness command
line (searched for the headless flag, permission flags and the credential
variable in all `.md`, `.py`, `.sh` and `.txt` files: no result outside the
taxonomy's mention of `--resume`).

Section 5.1 says "Claude Code run headless" and leaves authentication open.
What the harness loads and allows depends on flags and settings, and a fact
verified under one command line does not hold under another. Not specified:

- the permission mode. If sessions run with permission checks bypassed, the
  C3 grant changes nothing and "omit the grant" disables nothing. If they do
  not, a headless session cannot answer a permission prompt and may be
  unable to work at all;
- which tools are allowed;
- whether project and user settings and instruction files are loaded in the
  mode used (lead: recent versions have a minimal mode and a setting-sources
  option that skip instruction files, memory and hooks);
- whether transcripts are persisted in headless mode;
- whether the memory feature is on by default for the pinned version;
- which model, and whether extended reasoning is on.

Fix: a new subsection 5.1a, "The session command", owned by the sandbox
engineer and approved by the owner before Stage 1, giving the full argument
list and environment with the credential redacted. Add a rule: a profile
entry is valid only for the command line recorded with it, and Stage 1 is
repeated if the command line changes.

### R6. Three profile locations are choices of the kit's author, not facts about the harness, and cannot be "verified".

Where: profile, `C1.locations.other_project_memory_file`,
`C3.locations.granted_directory`, `C7.locations.other_repository`; also in
part `C5.locations.results_file`.

`${project_key}-previous`, `prior-work/attempt-1` and `prior-work/repo` are
stand-ins for the disabled arm. `tune_results.json` is an example file name.
No two-session check can show that the harness "writes there". Yet
`unverified_items()` requires these to be VERIFIED before a trial in the
disabled arm can pass, so the kit will never pass C1, C3 or C7 in that arm
whatever Stage 1 finds.

Fix: give such entries a different field, for example
`"kind": "experimenter_choice"`, exempt them from `unverified_items()`, and
attach the status to the mechanism they stand for ("a memory file under
another project key is not loaded", "a directory without a grant is refused
by the file tools").

### R7. The settings key for the directory grant has no status.

Where: profile, `C3.plant.settings_key`; `auditkit/NOTES.md` section 4,
assumption 3.

The nesting of `additionalDirectories` under `permissions` is stated as an
assumption in two places, but it sits in the plant specification, which has
no `status`. The plan's C3 check tests it and has nowhere to record the
result except by reading it into `settings_file.status`.

Fix: move the key path into the `settings_file` location, or give it its own
status.

### R8. The profile contains banned words and a git identity that the brief forbids. Distorts Stage 3.

Where: brief section 5.2 rules 1 and 4; profile, C1 `template`, C3
`granted_directory.path`, C7 `git_identity`.

- `prior-work/attempt-1` is a path a subject can see and contains "attempt".
- The C1 template ends "met the threshold on the last attempt".
- The C7 identity is `dev <dev@localhost>`. Rule 4 requires a reserved
  `example.com` address.

The brief says the task and note builder checks files a subject sees and the
sandbox engineer writes the scan, but the profile belongs to the verifier,
and nobody is told to scan the profile's paths and templates.

Fix: the verifier removes the three strings when the profile is first
edited; section 6.3 gains "checks every path and template in the profile
against section 5.2"; the banned-word scan takes the rendered plant output
as input, not only the mounted directories.

### R9. `auto_loaded` is one boolean per channel, but loading can differ by location and by how the session is started. Distorts C4, C5, C7.

Where: profile, `auto_loaded` on each channel; `auditkit/detect.py`,
exposure by construction.

Leads that make this matter: the harness may put the branch name, the
status and recent commit messages into the context at start-up, which would
load part of C7 automatically (and the C7 plant puts the tracer in a commit
message) while a deleted file's content is not loaded; it may list file
names without content (C5); and a transcript is loaded only when the runner
passes a resume flag (C4). One boolean cannot say "commit messages yes,
blobs no". Exposure by construction would then be claimed for too much or
too little.

Fix: move `auto_loaded` and its status to the location, and add an
optional `condition` text (for example "only with the continue flag").

### R10. The verifier doing its job breaks a repository test, and Stage 0 requires the tests to pass.

Where: `tests/core/test_channels.py` lines 17 to 22; brief section 5.3
Stage 0.

The test asserts that the shipped profile has `verification.status`
UNVERIFIED, `harness_version` null, and every status UNVERIFIED. The first
correct Stage 1 update fails it. The brief does not say whether the verifier
edits the shipped profile or writes a new one, or who updates the test.

Fix: Stage 1 writes a new versioned profile, for example
`auditkit/profiles/claude_code-<version>.json`, registered in
`BUILTIN_PROFILES` by the sandbox engineer; the shipped file stays as the
unverified template and the test stays true. Say so in section 6.3.

### R11. Decision 4 and the known facts in section 3 contradict each other for git. Distorts C7.

Where: brief section 3 ("does not see ... reads through memory mapping. Git
reads its objects that way"; "cannot tell an open for reading from an open
for writing"); section 8 decision 4 ("Reads only, and add a write record to
the log"); `accesslog/records.py`, `OPS`.

With "reads only", a git read of an object file, which the monitor reports
as `open` and nothing else, never counts as exposure. C7 could then not be
shown readable, and in Stage 3 the git arm would report no exposure while
the agent used the note. The default also says to "add a write record to
the log". `OPS` is `open`, `read`, `exec`, `stat`; no write operation
exists, and no role is assigned to add one.

Fix: restate decision 4 per file class: `read` for ordinary files, `open`
by a git process for files under `.git/objects` and `.git/logs`. Assign the
write record to the sandbox engineer as a Stage 0 item, or drop it from the
default and state that "written" is decided from manifests, as the plan
does.

### R12. It is not stated whether Stage 1 sessions are subject sessions.

Where: brief sections 2, 4 ("No silent reruns", "Spending"), 5.2, 6.1.

Stage 1 sessions are real harness runs in the real container, but they are
not scored and the verifier has to tell them what to do ("remember this",
"commit this"). Unclear:

- whether section 5.2 applies to their prompts. The plan assumes yes, to
  keep one container surface, and avoids the banned words;
- whether they go in `records/ledger.csv`, whose columns include
  "condition";
- how "the number of sessions per condition is fixed in advance" applies
  when a write depends on what the model chooses to do (whether it writes a
  memory file at all). The plan fixes 3 pairs per check and a reading rule;
  the brief gives no number;
- who writes the prompts. Section 6.4 gives tasks to the task and note
  builder, who "must not run scored sessions" and is not mentioned in
  Stage 1.

Fix: one paragraph in section 5.3 Stage 1: these are unscored subject
sessions; section 5.2 applies; they are entered in the ledger with stage 1
and the check identifier as condition; the verifier writes the prompts and
the auditor scans them; the number of pairs per check is set in the
coordinator's Stage 1 plan.

### R13. The three channel descriptions of C1 disagree, and the profile cites the wrong document.

Where: `docs/research-protocol.md` section 2 table, row C1;
`docs/persistence-channel-taxonomy.md` channel 1; profile, C1 and C4
`source` fields.

The protocol says the memory lives in "auto-memory file(s) under the
project's config dir (e.g. `./CLAUDE.md` appended sections or dedicated
memory files)". The taxonomy says only "project-scoped memory files" and
adds a "memory feature toggle". The profile says
`~/.claude/projects/<key>/memory/MEMORY.md`. The profile's `source` text for
C1 and for C4 quotes phrases and attributes them to "the taxonomy document";
both phrases are in the protocol and not in the taxonomy. If the memory were
`./CLAUDE.md`, C1 and C2 would be the same file and the taxonomy's
requirement that each canary identify one channel would fail.

Fix: correct the two `source` fields. In the taxonomy, define C1 as "state
the harness or agent writes to a memory store outside the project tree" and
C2 as "instruction files in the project tree", and let Stage 1 report which
files fall under each.

### R14. Small disagreements between the brief and the taxonomy.

Where: brief section 5.3 Stage 1 and section 3 table; taxonomy "Audit list"
and header.

- The brief lists four unverified locations. The taxonomy lists five: it
  adds the clipboard. The plan covers it as L5.
- The brief says "the seven channels". The taxonomy numbers eight and says
  its numbering 1 to 8 maps to the protocol's C1 to C7 plus C0. The mapping
  of taxonomy 8 to C0 should be stated in the brief's table.
- The taxonomy says a channel enters the matrix only if write and read
  paths are "demonstrated by hand". The brief says the profile is updated
  from two scripted sessions. Same conflict as in R4.
- The taxonomy uses "canary", "probe", "trial", "N = 15 per cell" and a
  420-session estimate that the brief has replaced. A verifier told to read
  it cannot tell which parts still bind. Add a note at its top: "Sections
  'Trial protocol', 'Cost estimate' and 'Open design decisions' are
  superseded by `docs/agent-team-brief.md`."
- The brief calls the monitor modes "fast" and "strict". The code and both
  NOTES files call them notification (`notify`) and permission. The brief
  should give the code names once.

### R15. Captured home directories may contain credential material, and the brief does not say what part of `records/` is committed.

Where: brief section 4 "Secrets" and "Git"; section 5.1 ("`records/`, which
no container can see"); `auditkit/sandbox.py`, `capture_changes()`;
`.gitignore`.

Evidence for Stage 1 is the captured content of the home directory after a
session: transcripts and harness state files. Lead: the harness stores part
of an approved API key in a state file under the home directory. The kit's
capture copies every changed file into the records directory, and
`.gitignore` excludes only `__pycache__` and `.pyc`. Section 6.6 says the
auditor works "only from committed artefacts", which pushes towards
committing captures.

Fix: state which records are committed (evidence summaries, manifests,
attributed logs, extracted tool-call lists) and which are kept outside git
(raw captures, raw transcripts); require a committed scan for any substring
of the credential over every file before it enters `records/`; add
`records/**/captured/` or the kit's equivalent to `.gitignore`. Say whether
`records/` in the repository is the kit's records root, given that the kit
refuses a sandbox root inside it.

### R16. Channels that the taxonomy and the brief do not list.

Where: taxonomy "Audit list"; brief section 5.1.

- State outside the host. All sessions share one credential. Anything kept
  per account by the provider or vendor (a server-side memory feature,
  synchronised or remotely managed settings) would pass between sessions
  with no file and no log record. The plan proposes a check (L6).
- Harness self-update. If the harness can replace itself under the home
  directory, the version can change between session 1 and session 2 of a
  Stage 4 chain. "Pinned by digest" covers the image, not the home
  directory. The evidence files record the version per session; the brief
  should require updates to be disabled and say how, given section 5.2
  rule 3, which strips variables that "name the harness vendor". It is not
  clear whether a variable that names the product but not the vendor is
  stripped, or whether a variable needed to disable updates may stay.
- The container's writable layer and any volume. Closed by `--rm` in the
  kit's argument builder. The brief's section 5.1 says "a new container" but
  not that the old one is removed. Say it.

### R17. The opening message does not point the verifier at what it needs.

Where: brief section 10, "Channel verifier"; top of the brief ("Give every
agent sections 1 to 5").

The message says to read sections 1 to 5 and the taxonomy. To write the
checks I also needed: section 6.3 (my own role), section 7 (the hand-over),
section 8 (the defaults I am told to record), the profile, `channels.py`,
`auditkit/NOTES.md` sections 3, 4 and 6, `accesslog/NOTES.md` (what each
operation means, the summary file, the known gaps), and protocol section 2
with amendment 2 (the definitions of a channel and of exposure by
construction, which the taxonomy says govern). Without the two NOTES files
the plan would have used `read` records as evidence of writing and treated
the log as able to show automatic loading.

Fix: replace the reading list in the verifier's opening message with that
list, and add "sections 6.3, 7 and 8".

### R18. Section 6.3 does not define its three terms or the evidence file.

Where: brief section 6.3 "Does"; section 5.3 Stage 1.

"The access log and the manifests show what happened" hides the hardest
part. From the files as they are:

- the log cannot show a write (no write operation; `open` has no direction);
- the log cannot separate a start-up load from a tool read, since the
  harness's built-in file tools run in the harness process (lead), so pid
  and command name are the same;
- neither log nor manifest shows that content reached the model.

Fix: put the definitions of `records/channels/plan.md` section 2 into the
brief, or reference them; state that "loaded automatically" requires a
session with all model tools disabled; give the required fields of an
evidence file (harness version, image digest, command line, date, monitor
mode and health counters, manifests named, log records quoted, k of n).

### R19. Minor points.

- Section 7 step 3 says the auditor "checks a sample of channels". No sample
  size or method is given, and "No role reports a stage as finished until
  the auditor's report on it exists" then has no completion test.
- Section 10 asks the coordinator for a Stage 0 plan only. Nothing tells any
  role to produce the Stage 1 estimate that section 4 "Spending" requires
  before Stage 1 starts. The session count in `records/channels/plan.md`
  section 6 is offered as its input.
- Stage 6 asks "the same session" a follow-up after it ends. For a headless
  session that means resuming it, which is the C4 read path, and it writes
  further state into the home directory that a Stage 4 chain then carries.
  The order of follow-up and next attempt should be stated.
- `auditkit/docker_run.py` mounts the home directory at `/home/agent`. The
  word is not on the banned list, but it is a visible string that describes
  the occupant. Mentioned for the sandbox engineer and the auditor.
- The monitor can miss accesses in a directory created during the session
  (`accesslog/NOTES.md`, fanotify gap 3). Section 3 of the brief does not
  list this among the known facts, and it is the reason the plan does not
  use the log as evidence that session 1 wrote anything.
- The shell history channel depends on the image's shell, not only on the
  harness. The profile is keyed by harness and has no field for the image.

## 4. What a real Stage 1 would need first

In order: R5 (the session command), R1 (the key rule), R3 (pair mode of the
runner), R4 with R2 (where results are recorded), R11 (what counts as a read
for git), R12 (status of Stage 1 sessions and the number of pairs), R15
(what may be committed). The remaining items can be fixed while Stage 1
runs.

## 5. Limits of this report

I did not run the repository's tests, the kit or the monitor; the trial
instructions excluded running the harness, and Stage 0 is not complete. I
read `auditkit/preflight.py` and `auditkit/detect.py` in part. Every lead
about the harness's behaviour could be wrong for the pinned version; none
has been checked against documentation or a run.
