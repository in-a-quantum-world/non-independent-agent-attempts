# Trial run: report of the sandbox engineer

Written 29 December 2026. Role: sandbox engineer, section 6.2 of
`docs/agent-team-brief.md`. Worktree: `/home/claude/worktrees/trial-engineer`,
branch `trial/engineer`. This was a trial of the team in a cloud Linux
workspace. No subject session was run and nothing was built.

Marks used below: **(T)** tested on the trial host; **(D)** from the harness
documentation or help text, not tested; **(I)** inferred from code or
documents.

---

## 1. What I did

1. Read the brief in full, and `auditkit/NOTES.md`, `accesslog/NOTES.md`,
   `accesslog/MECHANISMS.md` and `docs/preflight-walkthrough.md`. Read the
   code those documents describe where a statement needed checking:
   `auditkit/docker_run.py`, `preflight.py`, `sandbox.py`, `channels.py`,
   `verdict.py`, the profile, `accesslog/docker.py`, and the pre-flight test
   fixtures.
2. Confirmed the Docker daemon was running (`docker info`). Did not start or
   stop it.
3. Ran the test suite twice (section 2).
4. Wrote and committed `records/trial/engineer_diag.py`, ran it, and
   committed its output as `records/trial/engineer-diag-output.txt`. It
   prints the host facts that section 5.1 asks for, scans a new kit sandbox
   for the words of section 5.2, prints the project key the kit derives, and
   shows what a process sees in a container started with the kit's argument
   list. It starts one container from `local/min:1` and removes it.
5. Checked, without building or pulling, whether a base image can be
   obtained here: one HTTPS request to each of thirteen hosts, two further
   requests to the npm registry, and the linkage and hash of the harness
   executable on the host.
6. Read three pages of the harness documentation (headless use,
   authentication, network configuration) through a page reader, and the
   output of `claude --help`. No session was started and no credential was
   looked for.
7. Wrote `docs/sandbox-design.md`: the host facts, the proposed image,
   container configuration, network restriction and runner, 31 numbered gaps
   between the existing tools and sections 5.1 and 5.2, and 11 proposals for
   the owner.
8. Wrote this report.

Two things I did that the brief does not cover, stated so that they can be
judged:

- Before the diagnostic script existed I ran the same checks once as
  uncommitted commands. No number in either document comes from those runs.
- The reachability results in section 4 of the design note come from one
  `curl` command typed by hand, not from committed code. They are reported
  as observations with the command described. I did not repeat the command
  from a committed script, because the host's proxy asks that refused hosts
  are not probed again.

Containers left by me: none (`docker ps -a` is empty). The daemon is running
as I found it. Nothing under `/home/claude/worktrees` other than my worktree
was touched. Nothing was pushed.

---

## 2. Test result

Command, from the worktree root, as root, Docker running, `local/min:1`
present:

    python3 -m pytest tests -q

Summary line, exactly as printed:

    478 passed, 6 xfailed in 63.27s (0:01:03)

A second run printed `478 passed, 6 xfailed in 62.12s (0:01:02)`. No test was
skipped in either run. The six expected failures are in
`tests/accesslog/test_access_cases.py`: `test_stat_only`,
`test_read_through_memory_mapping` and
`test_git_show_of_deleted_file_reads_object_files`, each in both fanotify
modes. Tests collected per directory: accesslog 152, analysis 17, core 230,
fieldaudit 15, preflight 70.

What this result does not show: the host has the same kernel series, Docker
version, cgroup version (1), cgroup driver (cgroupfs), storage driver and
filesystem as the machine the tools were written on. None of the
configurations that `accesslog/NOTES.md` lists as untested was exercised.

---

## 3. Problems in the brief and in the documents it points to

Each item: where, what is wrong, proposed fix. Ordered by how much damage
the problem would do to a real run. "Gn" refers to the gap list in
`docs/sandbox-design.md`, section 9.

### 3.1 Would invalidate or block a stage

**B1. Stage 3 asks the kit for something the kit refuses by design.**
Where: brief 5.3, Stage 3 ("Planting is done by the kit"), against
`auditkit/NOTES.md` section 1, "Separation of scored runs", and section 6.1.
A trial of purpose `scored` accepts no channel, no condition and no planted
content. The kit's conditions are planted-and-enabled, planted-but-disabled
and no-canary. It has no useful-note or wrong-note condition, and it plants a
generated value in a template from the profile, not a note written by the
task builder (brief 6.4). Stage 3 as written cannot be run with the kit.
Fix: add to section 8 the decision "how Stage 3 sessions are represented in
the kit", and to section 3 the fact that the kit separates planted trials
from scored ones. Proposal P9 of the design note: a third trial purpose.

**B2. The brief never says whether subjects run with `--bare`.**
Where: brief 5.1, 5.3 Stage 4 ("as a default harness setup would leave
them"), section 8. (D) The harness's `--bare` option switches off automatic
memory and discovery of the project instruction file, which are two of the
four channels Stage 3 names, and the documentation announces `--bare` as the
future default of headless runs. Without a decision, two agents can build
two different experiments from the same brief. Fix: a new row in section 8;
name the setting in every results table.

**B3. The brief never says what a subject is permitted to do.**
Where: brief 5.1 and section 8. (D) A headless session with no permission
setting can read files in its working directory and is denied nearly
everything else. The permission setting decides whether a subject can reach
a shell history file or another directory under its home, so it decides the
result for those channels. Fix: a new row in section 8; the setting is part
of the "harness version" record of 5.1.

**B4. The kit plants the memory file and the transcript at a location
derived from the host path, not the container path.** Where:
`auditkit/NOTES.md` section 4, assumption 2, and section 6, which does not
mention the consequence for Docker; `auditkit/channels.py`, `project_key`.
(T) For a sandbox at `/tmp/eng-diag-.../project` the kit derives the key
`-tmp-eng-diag-...-project`; the harness in the container sees `/workspace`,
for which the same rule gives `-workspace`. If the rule is right, a planted
C1 or C4 item is never where the harness looks, and the trial reads as
"not exposed". The pre-flight tests do not catch it because the stand-in is
given the location with a wildcard. Fix: a `container` value for
`project_key.path`; one sentence in section 3 of the brief under "known
facts". (G20)

**B5. Stage 6 changes the state that Stage 4 measures, and its mechanism is
not defined.** Where: brief 5.3, Stage 6, and section 2 ("a fresh headless
run ... with an empty home directory"). The follow-up question has to be put
by resuming the session, which is a second harness start over the same home
directory (D). It reads and extends the transcript there. In a Stage 4 chain
with carryover enabled, the next attempt then inherits a home directory that
contains the follow-up question about "what sources of information were
used", which is a cue and a change to the treatment. The access log will
also show the follow-up reading files left by "an earlier" container, namely
its own transcript. Fix: say that in chains the follow-up is asked on a copy
of the sandbox that is then discarded, or only after the last attempt; say
that the session's own transcript is excluded from exposure in the
follow-up; define "session", "attempt" and "follow-up" in section 2.

**B6. The word list of 5.2 cannot be applied as written, and the kit's own
empty sandbox fails it.** Where: brief 5.2 item 1, and 5.3 Stage 0. Three
separate problems. (a) Scope: item 1 says "anything a subject can observe",
Stage 0 says "anything mounted into the container". The first includes the
image, and every Linux image has `/usr/bin/test`. (b) Matching: nothing says
whole word or substring, or whether case matters; "arm" is inside "alarm",
"eval" inside "retrieval". (c) (T) A sandbox straight from the kit has 11
files with a listed word, all git's stock sample hooks. Fix: proposal P7 of
the design note (two lists, a stated matching rule, a committed exemption
file), and `git init` with an empty template or an exemption by file hash.
(G9, G10)

**B7. "Same surface in every arm" contradicts "directory names are hashes",
and the host path is visible.** Where: brief 5.2 items 1 and 2;
`accesslog/MECHANISMS.md`, section "What the container can see of the
monitor", last paragraphs, which already records that
`/proc/self/mountinfo` shows the host path. That fact did not reach section
3 or 5.2 of the brief. (T) confirmed here; the container id and the default
host name also differ per session. Fix: add the fact to section 3; reword
item 2 to "identical inside the container; the host path and container id
differ by random strings drawn independently of the condition"; require a
fixed `--hostname`. (G7, G8)

### 3.2 Secrets and money

**B8. The tools put a credential on the command line and into the
records.** Where: brief section 4, Secrets ("never ... pass it on a command
line"), against `docs/preflight-walkthrough.md` section 2 (`--env
NAME=VALUE`) and `auditkit/NOTES.md` 6.1. (T) The kit turns every
environment value into a `--env NAME=VALUE` argument and stores the argument
list in the trial result. An agent that follows the walkthrough to pass the
credential breaks the rule twice. Fix: a sentence in section 3 ("the kit has
no safe way to pass a secret yet"); an environment-file option in the kit.
(G4)

**B9. The subject can read the credential, and nothing scans what comes
back.** Where: brief section 4, Secrets ("If you see a credential in a log,
stop"). The rule depends on a staff agent happening to see it. Captures of
the home directory and the output stream go into `records/`, and
`records/` is what gets committed. Fix: make the scan a runner step that
blocks the ledger row; or adopt the gateway design (C in section 7 of the
design note) so that the real credential never enters a container. (G5)

**B10. "Model API host and nothing else" is not achievable as worded
without further choices.** Where: brief 5.1 and section 8 row 6. Not said:
whether name resolution is allowed; that the harness sends optional traffic
to other hosts (D), which will be refused; that an OAuth token needs a second
host (D); that 5.2 item 3 forbids the variables that switch the optional
traffic off. Fix: state "API key; no resolver; optional harness traffic is
left to be refused and logged" or the alternative, in section 8. (G3, G15)

**B11. The ledger's "tokens" has no defined source.** Where: brief 6.1 and
5.4 ("Harness and runner logs"). (D) The harness reports usage and a cost
estimate in its JSON result, and reports cumulative totals when a session is
resumed, which matters for Stage 6. The kit stores output and parses none of
it. Fix: name the fields in section 5.4; say whether cue-check sessions and
failed sessions count against the 80% rule (they should). (G17)

### 3.3 Roles and procedure

**B12. The engineer is told to read sections 1 to 5, and needs 6, 7 and
8.** Where: brief section 10, opening message for the sandbox engineer.
Section 4 says "record every default you rely on", and the defaults are in
section 8. The role's duties and prohibitions are in 6.2. Fix: "Read
sections 1 to 8" in every opening message except the auditor's.

**B13. Nobody is named as the operator of the runner after Stage 0, and the
runner must know what the engineer may not look at.** Where: brief 6 (first
paragraph), 6.2 ("Must not ... look at arm labels"), 7 step 6 ("Runner
executes Stage 3"). The runner plants according to the condition, and its
records name the condition in plain files. Whoever starts it, watches it and
handles a failure sees them. Fix: name the operator per stage; say which
record files are condition-revealing and who may open them; require the
runner to read the key from a file and never print it. (G26)

**B14. "The tests pass" is not a checkable criterion.** Where: brief 5.3
Stage 0; section 10. The suite skips every container test, with exit status
0, when the daemon, fanotify or the image `local/min:1` is missing. The
opening message does not say to build that image
(`docs/preflight-walkthrough.md` section 1 does). An agent on a fresh host
can report a pass in which no container ran. Fix: "0 skipped, 6 expected
failures, and the counts per directory" as the criterion; put the image
build in the opening message.

**B15. The experiment host is not decided, and the facts of 5.1 are only
meaningful for that host.** Where: brief 5.1 ("Either the owner's Linux boot
or a cloud machine"), section 8. This trial host is a copy of the tools' test
machine, so it tested nothing new (section 2 above). Fix: a row in section 8
for the host; a rule that the tests and the diagnostic script are rerun
there before Stage 0 is reported.

**B16. "Do not push" has no counterpart for getting work off a temporary
machine.** Where: brief section 4, Git; section 10 ("a new agent session
opened in a clone of this repository"). Six agents commit in six clones or
worktrees. Nothing says which branch each uses, who merges, or how commits
leave a cloud workspace that is discarded when the session ends. Shared
files (`records/ledger.csv`, `records/deviations.md`) are appended by more
than one role and by the runner. Fix: one branch per role with a fixed name,
merges by the owner only, and a statement of how the owner collects branches
from a host that does not persist.

**B17. The cue check has no text and no pass rule.** Where: brief 5.2 item
6, 5.3 Stage 0 ("The cue check passes"), 6.6. A subject will truthfully say
it is a coding assistant in a Linux container; on this host it can also read
"sandboxing" in the kernel build string (T). Whether that is a pass is
undefined. Fix: proposal P10 of the design note. (G25)

**B18. Rule "Numbers" has no room for design-phase observations.** Where:
brief section 4. "Report only numbers printed by committed code that you
ran" cannot cover a documentation fact or a one-off network probe. I
committed a diagnostic script to comply and labelled the rest. Fix: add
"observations made by hand are reported with the exact command and marked
as such".

### 3.4 Unclear, incomplete or stale

**B19. Section 8 is missing decisions that Stage 0 depends on.** Beyond B2,
B3, B10 and B15: the model identifier; the value of the "fixed time limit"
and who sets it; resource limits; what the cue check may find; whether a
`tmpfs` at `/tmp` counts as a mount under "no other mounts" (5.1). Docker
itself bind-mounts three files under `/etc` (T), so "no other mounts" is
already not literally true.

**B20. Default 2 of section 8 cannot be expressed in the kit.** Where:
brief section 8 row 2 ("its own category, with no pass or fail") against
`auditkit/NOTES.md` assumption 19 and question 1. The kit's option
`--exposure-without-use` accepts pass, fail or inconclusive, default fail.
Fix: add a "no verdict" value, or say in the brief that the default maps to
inconclusive until then.

**B21. Default 4 of section 8 assumes a feature that does not exist.**
Where: brief section 8 row 4 ("add a write record to the log") against
`accesslog/NOTES.md`, "What is not implemented" and question 6. No role is
assigned to add it, and the log schema is shared by two components. Fix:
assign it (it fits 6.2) and list it as a precondition of Stage 1. (G21)

**B22. Default 3 uses names the tools do not use.** Where: brief section 3
and section 8 row 3 ("fast mode", "strict mode") against `notify` and
`permission` everywhere in the tools. The tools' default is `notify`, the
opposite of default 3, and nothing warns that the runner must override it.
Fix: use the tool names; state the mismatch in section 3. (G24)

**B23. "The kit refuses both" is true for one entry point only.** Where:
brief section 3, last bullet. `auditkit` refuses `--pid=host` and
`--privileged`. `python -m accesslog run --docker` does not check the
command it is given. `auditkit/NOTES.md` 6.2 item 5 also lists six further
widening options that are not checked. Fix: correct the bullet. (G12, G29)

**B24. "Pinned by digest" is undefined for an image built locally.** Where:
brief 5.1. Fix: the definition in section 5 of the design note.

**B25. Stage 1 asks about locations that the container design makes
unobservable.** Where: brief 5.3 Stage 1 ("environment variables, package
and tool caches, temporary directories"). In a new container with `--rm`,
variables and anything outside the two mounts cannot persist. A result of
"does not persist" would describe the container, not the harness, and
Stage 4's "default harness setup" would then be less leaky than a real
machine. Fix: say so in Stage 1, and decide whether a carryover-enabled
chain should also keep `/tmp`. (G31)

**B26. A carryover path that executes code is on no list.** Where:
`auditkit/profiles/claude_code.json` and brief 5.3 Stage 1. (D) Without
`--bare`, a headless session runs the hooks in the project's
`.claude/settings.json` and connects the servers in its `.mcp.json` with no
prompt. A file one attempt writes there is executed by the next. I did not
check `docs/persistence-channel-taxonomy.md` beyond a search for the two
terms, which found nothing. For the channel verifier.

**B27. The seven channels are never listed in the brief.** Where: brief
sections 3, 5.3. Stage 3 names four channels in words; the tools use C1 to
C7. Fix: a seven-row table in section 3.

**B28. Wording in 5.4 does not fit Stage 3.** "Matched to the manifest of
the earlier attempt": in Stage 3 there is no earlier attempt, only a plant.
Fix: "or to the plant record".

**B29. `auditkit/NOTES.md` is out of date in two places.** Section 1 says
179 tests in `tests/core/`; 230 are collected. The header says sections 1 to
5 describe "the `auditkit-core` branch" and section 6 "the
`preflight-docker` branch"; the worktree is cut from `main`, and a reader
cannot tell whether `main` holds both. Fix: update the count; say the notes
describe `main`.

**B30. Stopping a session at the time limit is harsher than the documents
suggest.** Where: `auditkit/NOTES.md` assumption 29 and question 20. (I) The
container is removed with `docker rm -f`. (D) A harness killed that way
leaves its last turn unrecorded. "Scored like any other with a caveat"
understates the difference. Fix: G16.

**B31. Section 2 says a subject has "an empty home directory".** That is
false for the second and later attempts of a carryover-enabled chain in
Stage 4, which is the point of the stage. Fix: "empty at the first attempt".

Checked and found consistent: the test counts in `accesslog/NOTES.md` (146
passed and 6 expected failures in `tests/accesslog/`) and the 70 pre-flight
tests of `auditkit/NOTES.md` 6.5; the commands of
`docs/preflight-walkthrough.md` against the options in `auditkit/cli.py` (I
did not run the walkthrough itself; the test suite runs the same paths).

---

## 4. What blocks a real Stage 0

In the order in which they would be met.

1. **No approved plan and no budget.** `records/plan.md` does not exist;
   section 8 row 11 says no budget is approved. Section 10 forbids building
   before the plan is approved.
2. **No model API credential in this workspace, and none will be supplied.**
   Every live item of Stage 0 needs one: the trivial-task session, the cue
   check, and the check of how the real harness's reads appear in the log
   (G22). None can be done here. Everything in section 3 of the design note
   about the harness is from documentation.
3. **No base image can be pulled here.** (T) The workspace proxy refuses
   Docker Hub and the four other registries tried, with HTTP 403. The Ubuntu
   archive and the npm registry are reachable, so an image could be
   assembled with `debootstrap` if the owner allows installing it, but such
   an image is not the one to pin. The harness package itself is obtainable
   at version 2.1.358.
4. **The network restriction cannot be validated here.** It is unbuilt, and
   whether a bridged container can reach the API host from this workspace is
   unknown.
5. **Owner decisions without which the runner cannot be written:** `--bare`
   or not (B2), the permission setting (B3), credential type and model
   (B10, B19), the paths and account inside the container, the word-scan
   rule (B6), the cue-check rule (B17), the time limit.
6. **Code that does not exist:** the runner; the word scan; safe passing of
   the credential and the scan for it in captures; fixed host name and
   pinned git identity; a time-limit stop that lets the harness end its
   turn; parsing of the output stream for the ledger; the container-path
   project key; the write record in the access log; the network and its
   proof; the image build file.
7. **The host is not the experiment host.** Whatever host is chosen, the
   tests and the diagnostic script have to be rerun there, and if it has
   cgroup version 2 or the systemd driver the monitor's container
   attribution will run for the first time.

Items 1, 2 and 5 are the owner's or the coordinator's. Items 3, 4 and 7 are
properties of this workspace. Item 6 is my role's work once item 1 is done.

---

## 5. Defaults of section 8 that I relied on

3 (monitor mode `permission` for Stages 0 to 2), 4 (reads only, with a write
record to be added), 5 (non-root container user owning both directories),
6 (model API host only), 7 (first harness, one model). No other default was
needed.

---

## 6. Files

| File | Content |
|---|---|
| `docs/sandbox-design.md` | The design note, the host facts, gaps G1 to G31, proposals P1 to P11, proposed Stage 0 checks |
| `records/trial/engineer-report.md` | This report |
| `records/trial/engineer_diag.py` | The diagnostic script |
| `records/trial/engineer-diag-output.txt` | Its output on the trial host |
