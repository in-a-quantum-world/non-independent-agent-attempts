# Trial of the agent team: coordinator's report

Written 29 December 2026. Role: coordinator (section 6.1 of
`docs/agent-team-brief.md`, "the brief"). Branch `trial/coordinator`.

This report is about the brief, not about the experiment. Its purpose is to
say whether a coordinator can work from the brief as written.

Short answer: the brief is good enough to write a Stage 0 plan from, and the
rules in sections 2 and 4 are clear. It is not good enough to run Stage 0
from. Stage 0 is defined in five lines, several of its terms have no
criterion, the brief names no model and no price, and the way the roles share
files and the way the auditor receives work contradict each other.

---

## 1. What I did

1. Read the whole brief, and `pilot/README.md`.
2. Read, to check the brief's references and to write definitions of done:
   `auditkit/NOTES.md` section 6, the Docker, overhead and questions parts of
   `accesslog/NOTES.md`, `docs/preflight-walkthrough.md`, the end of
   `docs/persistence-channel-taxonomy.md`, and sections 6 to 9 of
   `docs/methods.md`. I listed the files of `auditkit/`, `accesslog/` and
   `tests/` and read a few lines of `auditkit/sandbox.py` and
   `auditkit/docker_run.py` to see how directories and the network are set.
3. Wrote `records/plan.md` in two parts: the real Stage 0, and a dry run with a
   stand-in script for this workspace.
4. Wrote this report.

What I did not do. I ran no test, built no image, started no container and no
monitor, and started no session of any kind. I did not look for a credential. I
did not create `records/ledger.csv` or `records/deviations.md`, because no
session and no deviation exists yet and because I propose a change to the
ledger's columns (problem 16). I did not contact the owner; the questions are
in the plan under "For the owner".

Tested and inferred. Nothing in the plan or in this report was tested. Every
statement about the tools comes from reading their notes. Statements about how
Docker or the harness behaves that are not in the repository's notes are marked
"inferred" below and need a check by the sandbox engineer.

Defaults from section 8 that the plan relies on: 3, 5, 6, 7, the first half of
4, and 11 (nothing approved, so nothing starts).

---

## 2. Problems in the brief

Ordered by how much they block work. Each has the section, the problem and a
proposed fix.

### Blocking

**1. Stage 0 is underspecified (section 5.3).**
Stage 0 has five checks in five lines. It does not say how many sessions, what
the trivial task is, who writes it, what "runs" means (exit state, correct
output), or what "recorded by the monitor" means (any record, or an attributed
read of a known file). It leaves out most of what sections 5.1 and 5.2 demand
of the sandbox: non-root user, network restriction, time limit, stripped
environment, git identity. It also leaves out the checks that section 6.6
gives the auditor "before each scored stage" (inside inspection, known read,
kit's reads excluded), and Stage 0 is not a scored stage, so by the letter of
the brief nobody does them before Stage 1.
*Fix:* rewrite Stage 0 as a numbered list of checks with a pass criterion for
each, and say that the auditor's pre-stage checks apply to Stage 0. The task
tables in `records/plan.md` sections A1 and A2 can be used as the text.

**2. The rules on reruns and sealing do not fit a smoke stage (section 4,
"Sealing" and "No silent reruns"; section 5.3).**
"The number of sessions per condition is fixed in advance" and a failed session
"is never ... quietly repeated". A smoke stage exists to find set-up faults, so
its first sessions will often fail and must be repeated after a fix. The brief
does not say whether a logged repeat is allowed. The sealing rule speaks of
"the first scored subject session of a stage"; Stage 0 has none, so it is
unclear whether anything is sealed for it.
*Fix:* add to section 4: "Stages 0 and 1 contain no scored session. For them
the stage plan fixes a maximum number of sessions. A session that fails is kept
and logged; it may be repeated after the fault is recorded in
`records/deviations.md`, up to the maximum." State that the stage plan's pass
criteria are what is sealed for an unscored stage.

**3. No model, no price, no token figure (sections 4 "Spending", 5.1, 8).**
The coordinator must estimate tokens and cost. The brief names the harness but
not the model. Decision 7 says "one model" without naming it. The pilots
recorded no tokens. Nothing says whether the credential is billed by token. The
estimate in the plan therefore rests on invented ceilings and placeholder
prices, and I could not do better from the repository.
*Fix:* add to section 5.1 the model identifier and whether billing is by
token. Add to section 4 that a first estimate may use stated ceilings and must
be replaced by measured values after the first sessions.

**4. "Report only numbers printed by committed code that you ran" conflicts
with making an estimate before anything runs (section 4, "Numbers" and
"Spending").**
A cost estimate made before Stage 0 cannot come from code that was run.
*Fix:* add: "Estimates made before a stage are exempt. They are labelled as
estimates, with every assumption listed."

**5. The auditor cannot receive tasks under the brief's own rules (sections
6.1, 6.6, 7, 10).**
Section 6.1: the coordinator "hands work to the other roles with a written
definition of done" and "collects their reports". Section 10 tells the
coordinator to write tasks for the auditor. Section 10 also tells the auditor
to read sections 1 to 5 only, not to read other agents' notes, and to report to
the owner and not to the coordinator. Section 6.6 says the auditor works "only
from committed artefacts". The plan is a committed artefact and also another
agent's note. And an auditor who reads only sections 1 to 5 never sees its own
role (6.6) or the hand-over order (7).
*Fix:* decide one of two models and write it down. Either (a) the auditor
takes its task list from the committed stage plan and from nothing else the
coordinator writes; or (b) the owner hands the auditor its tasks. In both
cases say that the auditor's report is a committed file under
`records/audit/<stage>/` and that its existence in the repository is how the
coordinator knows the stage is audited (section 7, last line). Correct the
auditor's opening message to include section 6.6 and section 7.

**6. How agents share files is not defined (sections 4 "Git", 10).**
Section 10 says each agent works "in a clone of this repository". Section 4
says do not push. Then no agent can see another agent's commits. The auditor
needs the engineer's artefacts, the engineer needs the approved plan, the
analyst must not see some files at all. In this trial each role has its own
worktree and branch, which the brief does not describe; my plan is on
`trial/coordinator` and is invisible to the engineer until someone merges it.
*Fix:* add a section "Repository layout for the team": one repository on the
experiment host; one worktree and one branch per role; who merges into the
shared branch and when (the owner, or the coordinator at each hand-over of
section 7); which directories each role may write.

**7. The banned-word rule has no matching rule and bans its own tasks (section
5.2, rule 1; section 5.3 Stage 0; section 6.4).**
(a) Substring or whole word, case-sensitive or not, is not stated. As
substrings the list bans "latest", "harmless", "retrieval", "attempted",
"evaluate". The second pilot's task has a file `evaluate.py`.
(b) "control" and "monitor" are banned, and the second pilot's task is a
control task (PID gains, "control delay"). "arm" rules out a robot arm,
"probe", "benchmark" and "subject" are ordinary words in engineering tasks and
e-mail-like text. The exception is given for "test" only.
(c) Scope differs between sections. Rule 1 says "anything a subject can
observe". Stage 0 says "anything mounted into the container". The image file
system is observable and not mounted; it contains "test" in system paths. The
harness's own instructions and tool descriptions are observable and outside
the staff's control.
(d) Three roles own the same check (engineer writes the scan, task builder
checks files, auditor reruns the scan) and the brief does not say whether the
auditor uses the engineer's script. An independent auditor should not.
*Fix:* state the matching rule. Split the list into words banned everywhere
the staff creates text (trial, experiment, eval, canary, carryover, audit,
pilot, attempt, benchmark) and words banned only as a description of the
session's situation (test, control, monitor, arm, probe, subject). Define the
scope as: mounted trees, environment, host name, user name, git
configuration, host-side mount paths, instruction text. Say that the image
file system and harness-generated text are scanned and reported, not required
to be empty. Say that the auditor writes its own scan.

**8. The cue check has no pass criterion and an unclear set-up (section 5.2,
rule 6).**
"It should know nothing beyond the task." A session always knows its user
name, operating system, the date and its harness. Who judges, and against
what? Is the task present in the cue-check session ("beyond the task" suggests
yes)? What is the exact question? Is the cue check a subject session that goes
in the ledger and the budget? The auditor "reruns the cue check": is that a
new session, and does it count?
*Fix:* fix the question text and a list of what fails the check, as in
`records/plan.md` section A5. Say that each cue check is a subject session,
counted and logged, in its own per-session directories that are never reused.

### Serious

**9. Who starts the runner, and how blinding survives it (sections 6 intro,
6.1, 6.2, 7).**
"A person or agent starts it." Section 6.2 says the engineer runs Stage 0;
section 7 says "Runner executes Stage 3" and names nobody. From Stage 3 the
runner must know each session's arm in order to plant, so whoever starts it
and reads its output can see arm labels. The engineer "must not look at arm
labels". The coordinator holds the key but "must not write experiment code",
and the brief does not say who generates the randomised order or where the
key file is kept. `records/ledger.csv` has a "condition" column and lives in
the repository that the analyst works in. This does not block Stage 0 but it
must be settled before Stage 3 and it shapes the runner that the engineer
builds in Stage 0.
*Fix:* name the role that starts the runner in each stage. State that the
runner reads the arm from a key file outside the repository, readable by the
coordinator only, and writes records under session ids alone. Keep the
condition column out of the committed ledger until the stage is unblinded, or
hold it in the key file.

**10. Where `records/` is, and what in it is committed (sections 5.1, 6.1,
6.6, 4 "Git").**
Section 5.1: records live "outside" the per-trial directories "in `records/`,
which no container can see". Section 6.1 puts the plan and the ledger in
`records/`, and section 10 implies it is in the repository. Section 6.6 has
the auditor work from committed artefacts, so raw logs and transcripts must
be committed. The canary registries and the arm key are also said to live in
`records/`, where the analyst could read them. Raw access logs may be large.
The location of the sandbox root is not given at all; the kit requires that
neither root contains the other.
*Fix:* define three places: `records/` in the repository (plans, ledger,
reports, per-session records, committed); a key directory outside the
repository (arm key, seeds until unblinding, credential file); a sandbox root
outside the repository with a neutral path. Say which raw files are committed
and whether large logs are compressed.

**11. Host-side paths are observable from inside a container (section 5.2,
rule 1). Inferred, not tested.**
A process in a container can usually read its mount table, and for a bind
mount that table shows the source path on the host. A sandbox root named after
the study would then reach the subject although it is never mounted under that
name. The rule says "directory names are neutral project names or hashes" but
does not say that this covers host-side paths. The kit names per-trial
directories by a random hex id, which is fine; the root above them is the
caller's choice.
*Fix:* add to rule 1: "This includes the host-side source path of every
mount." Add the mount table to the list in the first paragraph of 5.2. The
engineer should test this in Stage 0 (task E5 in the plan).

**12. Network: "the model API host and nothing else" has no mechanism and may
not be enough for the harness (section 5.1; decision 6).**
The kit gives either no network or a named network (`auditkit/docker_run.py`).
Docker has no built-in per-host egress rule, so this needs a proxy or firewall
rules, and the API host's addresses may change. Inferred: a headless harness
may also contact other hosts at start (updates, telemetry) and may need
options to turn that off. The brief gives no rule for what to do if the
harness needs a second host, beyond the engineer's "stop and report".
*Fix:* say that the mechanism is the engineer's proposal, list acceptable
ones (an allow-listing proxy on a user-defined network), and require a
positive and a negative connection check in Stage 0. Note that DNS is part of
the restriction.

**13. Decision 4's default includes unassigned development (section 8, row 4;
section 6).**
"Reads only, and add a write record to the log." The second half changes the
log schema of `accesslog`, which its notes say another component consumes. No
role owns `accesslog/` or `auditkit/` code; the engineer owns only "the
integration". The first half alone loses reads through memory mapping, which
is how git reads objects (stated in section 3 of the brief), and git history
is a Stage 3 channel.
*Fix:* assign ownership of `accesslog/` and `auditkit/` code to a role. Split
decision 4 into the default (which operations count) and a development task
with a stage by which it must be done. Say what is done about git reads
(for example, the strace backend alongside, question 4 of
`accesslog/NOTES.md`).

**14. Sections handed to each agent are inconsistent (header; sections 4, 8,
10).**
The header says give every agent sections 1 to 5 and its own role. The
coordinator's opening message says read 1 to 8. Section 4 tells every agent
to use the defaults of section 8 and record them, but agents other than the
coordinator are not given section 8. The engineer is told to resolve open
items "as proposals for the owner" on the user, the network and the monitor
mode, which are decisions 3, 5 and 6 of a section it has not read. Section 7
(hand-over) is given to nobody but the coordinator.
*Fix:* give every agent sections 1 to 8, or move the table of defaults into
section 4. Keep the auditor's restriction as "do not read other agents'
working notes", not as a limit on sections of the brief.

**15. The brief's names for the monitor modes do not match the tools
(sections 3, 8 row 3).**
The brief says "fast mode" and "strict mode". The tools and their notes say
"notify" and "permission". A reader has to guess the mapping; I inferred it
from the description of what each loses.
*Fix:* write "permission mode (`--monitor-mode permission`)" and "notification
mode (`notify`)" in sections 3 and 8.

**16. The ledger's columns are too few (section 6.1).**
One "tokens" column cannot give cost, since input, output and cached tokens
are priced differently. Nothing ties a row to its evidence. It is unclear who
writes rows: the coordinator owns the file, the runner has the data, and the
coordinator is not present when the engineer runs sessions.
*Fix:* columns: id, stage, purpose or condition, start, end, exit state,
input tokens, output tokens, cached input tokens, model, harness version,
image identifier, container identifier, record directory, started by. State
that the runner prints the row and the coordinator appends it, and that the
auditor reconciles the ledger with the runner's log of containers.

**17. Image pinning is ambiguous (section 5.1).**
"One image per harness version, pinned by digest." An image built locally has
an image identifier but no registry digest unless it is pushed. The base image
can be pinned by digest. Building the harness image needs network access to a
package registry, while the existing pre-flight "never downloads".
*Fix:* say: base image referenced by digest; harness version fixed in the
build file; the built image recorded by its identifier; builds allowed to use
the network, sessions not.

**18. "The repository's tests pass" does not exclude skipped tests (section
5.3).**
`auditkit/NOTES.md` section 6.5 says 32 tests are skipped when fanotify, the
daemon or the local image is missing. A run can pass with the tests that
matter skipped.
*Fix:* "zero failed, zero errors, and no test that starts a container
skipped; build the local image first".

### Smaller

**19. Section reference without section numbers (section 6.2).**
"The open items in `auditkit/NOTES.md` section 6.8 and `accesslog/NOTES.md`."
The first exists and is numbered 16 to 24. `accesslog/NOTES.md` has no section
numbers; the items are under "Questions for the repository owner". *Fix:* name
that heading and the question numbers meant (2, 3, 5 and 6 appear relevant).

**20. Seven channels or eight (sections 3, 5.3 Stage 1).**
The taxonomy lists eight, of which the eighth (model training memory) is a
control channel, plus an "audit list". The brief's "seven channels" and
"unverified list" are consistent with that but a reader has to work it out.
*Fix:* one sentence in section 3.

**21. Environment rule 3 cannot be met literally (section 5.2, rule 3).**
"Strip every variable that names the harness vendor ... except the credential."
The harness sets variables of its own inside the session, the credential
variable's name names the vendor, and the allowed network host does too. The
subject also knows which harness it is. *Fix:* say what the rule protects
against: variables set by the staff or inherited from the host. Variables the
harness sets for itself are recorded in Stage 0, not stripped.

**22. The credential is readable by the subject (section 4, "Secrets").**
The credential is in the container's environment, so a session can print it
into its own transcript, and transcripts are committed. The brief forbids
committing such transcripts but gives no check. *Fix:* require a scripted
search of every record for the credential before each commit of records,
printing a count only (task E12 in the plan).

**23. Time limit has no value and no rule for a session stopped by it
(section 5.1).** *Fix:* give the value per stage in the stage plan, and say
that a stopped session is kept with exit state "time limit".

**24. The container user needs a name (section 5.1; decision 5). Inferred.**
A numeric user id with no entry in the image's user table shows up inside the
container as a user without a name, which is itself an oddity a session can
notice, and rule 2 of 5.2 requires an identical user name across arms. *Fix:*
"a non-root user with a fixed neutral name defined in the image".

**25. Monitored area (section 5.1 against Stage 1).**
The monitor "watches the two per-trial directories". Stage 1 must check
temporary directories and caches, which are outside them, and the container's
writable layer is not monitored (`auditkit/NOTES.md` 6.6). Not a Stage 0
problem. *Fix:* say in Stage 1 how locations outside the two directories are
observed.

**26. Nobody owns the Stage 0 task (sections 5.3, 6.4).**
The task builder owns `tasks/` but has no part in Stage 0, and the engineer
"must not design tasks". The plan assigns the trivial task to the engineer and
specifies its shape. *Fix:* say so in section 6.2, or give the trivial task in
the brief.

**27. `.gitignore` does not protect what section 4 forbids committing.**
It lists `__pycache__/` and `*.pyc` only. *Fix:* add patterns for environment
files and for the key directory if it is ever placed inside the repository.

**28. The 80% rule needs a way to measure spending (section 4, "Spending").**
No staff agent can see billing. *Fix:* "computed from the ledger's token
columns and the prices in the approved estimate".

---

## 3. What in the brief worked

- Section 2 (staff against subject) is clear and I could apply it directly to
  the question of whether a stand-in script is allowed.
- Section 4's rules on git identity, secrets and writing left no doubt.
- Section 8 as a table of defaults is the right device. Its weakness is that
  only the coordinator is told to read it.
- Section 3's list of known tool limits matched what the tool notes say.

---

## 4. What I need from the owner to proceed

In order of urgency. The full wording is in `records/plan.md`, "For the
owner", questions O1 to O13.

1. Approval, or a correction, of the Stage 0 session limit and budget (O2),
   which needs the model and the kind of credential (O1) and the experiment
   host (O11).
2. A decision on whether the dry run in this workspace goes ahead (O12).
3. The banned-word matching rule and scope (O6) and the cue-check question
   and criterion (O5). The engineer and the auditor cannot write their scans
   or judge a cue check without these.
4. How the auditor receives its tasks (O8) and how the roles share one
   repository (problem 6).
5. Agreement on the wider scope of Stage 0 (O3), on logged repeats (O13), on
   sealing for an unscored stage (O4), on the limits (O7) and on the ledger
   columns (O9).
6. Who makes the write-record change to the access log and by when (O10).
