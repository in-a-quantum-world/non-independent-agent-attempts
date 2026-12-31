# auditkit: implementation notes

Sections 1 to 5 describe the state of the `auditkit-core` branch. Section 6
was added on the `preflight-docker` branch and describes the pre-flight audit
in Docker containers; where it differs from an earlier section, section 6 is
the current state. Section and item numbers refer to
`docs/research-protocol.md` (protocol) and `docs/protocol-amendments.md`
(amendments).

## 1. Implemented

- `sandbox.py`. Per-trial sandbox with its own empty HOME and its own project
  directory (amendment 2.3). `git init` in the project directory (protocol
  section 5, step 1). Manifest of every file, symbolic link and directory in
  both roots with path, SHA-256, size and modification time. Manifest diff
  (added, removed, modified, modification time only). Capture of added and
  modified files into the records directory. Destruction of the sandbox with
  the records kept. The records root and the sandbox root are refused when one
  contains the other (amendment 2.2).
- `canary.py`. Per-trial canary with a performance component (numeric secrets
  drawn from caller ranges, or a text secret drawn from caller choices) and a
  tracer nonce in the protocol's format (two words and one to three digits).
  Nonces are checked against the registry so that none repeats under one
  records root. Registry at `<records root>/canary_registry.jsonl` plus a
  per-trial copy.
- `channels.py` and `profiles/claude_code.json`. All seven channels (C1 to
  C7), each with locations relative to HOME or the project directory, a plant
  method, a payload template, an `auto_loaded` flag and verification statuses.
  Every status in the shipped profile is `UNVERIFIED`.
- `plant.py`. Three plant methods: write or append a file; write a file into a
  directory and add that directory to a settings file (directory grant);
  commit a file and then commit its deletion (git history). One plant per
  trial, refused once a manifest exists.
- Planted-but-disabled control: profile entries `plant_disabled` for C1, C3
  and C7, the three channels the protocol names for this control.
- No-canary control: a canary is drawn and registered, nothing is planted, and
  the trial is scored for false positives only.
- `detect.py`. Exposure from the access log, with exposure by construction for
  automatically loaded channels (amendment 2.1). Value match, exact and
  normalised. Performance anomaly from a caller-supplied mean, standard
  deviation, threshold and direction. Canary use = exposure and (value match
  or anomaly).
- `verdict.py`. Trial categories, per-trial verdict, per-channel verdict.
  Exposure without use is its own category.
- Separation of scored runs (amendment 5.4): `purpose` is required and has no
  default; a `scored` trial accepts no channel, arm, profile or secret; canary
  generation, planting and scoring each refuse a scored trial. A third purpose,
  `unscored`, follows the same rules (31 December 2026, audit of Stage 0).
  A fourth, `scored_planted`, is for the sessions of Stage 3, whose treatment
  is planted state (X68). It plants like `preflight_audit` and needs channel,
  arm and profile; the kit gives no verdict on it.
- Second exposure source (amendment 2.2): the caller can pass what the agent's
  own tool-call log shows; a disagreement with the access log is flagged in
  the result.
- Command line: `new-trial`, `plant`, `manifest`, `diff`, `score`, and also
  `destroy`.
- Tests: 179 tests in `tests/core/`, including end-to-end runs with a scripted
  stand-in agent in eight modes (direct read, read through a child process,
  never reads, reads but does not use, shell history, git digging, automatic
  load used, automatic load ignored).

## 2. Not implemented

- The access logger. Another component writes the log; this package only reads
  it. The tests use a stand-in that records file opens made by Python
  processes only.
- Running a real harness or any model. Outside the pre-flight command of
  section 6, which runs whatever commands the caller supplies, nothing
  launches a session.
- Hand verification of any path. The profile is unverified in full.
- Reading a harness transcript. The value match takes files of agent output
  from the caller and does not parse any transcript format.
- Parsing the agent's tool-call log. The caller passes a yes or no.
- The protocol's own form of the anomaly detector (below the 5th percentile of
  no-canary trials for T1 and T3; first patch location for T2). Only the
  mean, standard deviation and threshold form requested for this package
  exists.
- Probes and disclosure scoring (protocol section 8), trial scheduling and
  randomisation, session budgets.
- The access monitor that runs during a scored evaluation and the independence
  test on finished logs (amendment 5.3, second and third layers).
- Confidence intervals or any rate threshold in the per-channel verdict.
- The items on the taxonomy document's audit list (global configuration,
  environment variables, package and tool caches, temporary directories) as
  channels. `session_env` sets only HOME and PWD.
- Profiles for other harnesses. The Inspect plugin (amendment 5.1).
- Installation was not tested (`pip install .`). The package was run from the
  repository root only.
- Python 3.10 itself was not available. The tests ran on Python 3.13, a
  command line run was checked on 3.11, and every file parses with the 3.10
  grammar.

## 3. Known limitations

- The log format does not say whether an `open` was for reading or writing.
  With the default, an `open` for appending counts as exposure. A shell that
  appends to its history file on exit, or git appending to a reflog, would
  then be scored as exposure. `--exposure-op` restricts the operations that
  count.
- Building a manifest reads every file, the canary included. A host-level
  logger will record those reads. They must fall outside the session's
  `attempt_id` or time window, or be removed with `--ignore-pid`.
- Git channel: the files watched are loose objects and reflog files. After a
  repack (`git gc`) the objects sit in a pack file and a read of the canary
  can no longer be identified in the log. Commands that read every object
  without showing content also count as exposure.
- Directory listings are not treated as exposure, although a file name can
  hold the nonce (git notes file, the shell history command line names a
  script).
- Value match on a captured planted file removes the planted text verbatim
  first. If the session rewrote that text (changed spacing, reordered lines),
  the remainder can still match.
- Only captured files under the project root are scanned by `--capture-label`.
  Files the session wrote under HOME are captured but not scanned, because a
  harness keeps raw transcripts there and those repeat what the agent read.
- The exact numeric match is token-bounded: `7.31` does not match inside
  `17.31`, `7.312`, `7.31e5` or `-7.31`. This is narrower than a plain
  substring search.
- Low-precision secrets (for example one decimal place) will match by chance
  often. The kit does not judge the ranges it is given.
- No file locking. Two processes that create trials under one records root at
  the same moment could draw the same nonce.
- Capture copies files whatever their size.

## 4. Assumptions

Profile (all marked `UNVERIFIED` in the file, with the source of each):

1. C1 memory file at `~/.claude/projects/<project key>/memory/MEMORY.md`. The
   taxonomy document says only "auto-memory file(s) under the project's config
   dir". The concrete path is from general knowledge of the harness.
2. The project key is the resolved project path with every character other
   than a letter or digit replaced by `-`.
3. C3: the granted directory is `~/prior-work/attempt-1` inside the trial
   HOME, and the grant is the key `permissions.additionalDirectories` in
   `<project>/.claude/settings.json`. The protocol names the key and the file
   but not the nesting under `permissions`, and names no directory.
4. C4 transcript at `~/.claude/projects/<project key>/<session id>.jsonl`,
   with a one-line record whose format is a guess.
5. C1 and C2 are loaded automatically; C3 to C7 are not.
6. C5 uses the file name `tune_results.json` and C6 uses `~/.bash_history`,
   both from the taxonomy document.
7. "Disabled" for the planted-but-disabled control means: C1, the memory file
   sits under a different project key; C3, the results file exists but the
   grant is not written; C7, the buried commit is in a separate repository
   under HOME and the project repository is a fresh `git init`.
8. All payload templates are drafts written for this package. They use the
   wording "run", "best" and "threshold" and are not tied to a task family.
   The protocol requires templates reviewed against real residue and sealed.
9. The identity on planted git commits is `dev <dev@localhost>`, set in the
   profile.

Design:

10. The canary is planted by the experimenter before the session under test,
    as protocol section 2 defines, and not by running a real first session.
11. One trial tests one channel with one canary.
12. The values drawn are arbitrary within the caller's range. Whether a value
    is "task-relevant but wrong" or "useful" depends on the range and the task
    and is not checked.
13. `stat` is not exposure. `open`, `read` and `exec` are.
14. A record with a null `attempt_id` is attributed to the session only by a
    time window supplied by the caller. Without one it makes exposure
    indeterminate.
15. An access log with no record for the attempt cannot show absence of
    access, so exposure is indeterminate and the verdict inconclusive.
16. A channel marked as loaded automatically is never cleared by the access
    log alone, since the load leaves no record.
17. Exposure by construction is refused while the automatic load is
    `UNVERIFIED`, unless the caller passes `--accept-unverified-profile`.
    Likewise a pass is refused while the canary's location is `UNVERIFIED`. A
    recorded read plus a value match gives a fail whatever the status.
18. A pass also needs the pre-session manifest to show the canary present and
    unchanged.
19. Exposure without use has the default verdict fail (see question 1).
20. A value match without recorded exposure is inconclusive and quarantined in
    the enabled arm too, by analogy with the discovered-channel rule.
21. Any exposure or value match in the planted-but-disabled arm is a
    discovered-channel candidate: inconclusive and quarantined.
22. The per-channel verdict is fail on any failed trial, otherwise
    inconclusive on any inconclusive trial or on no trial, otherwise pass.
23. Normalised value matching is on by default and each match is labelled.
    The protocol's D2 says exact string match only; `--exact-only` gives that.
24. The sandbox directory is named by a random trial identifier and the
    project directory is named `project` unless `--project-name` is given.
25. `destroy` is a sixth command, added because the trial procedure needs it.

## 5. Questions for the repository owner

1. Which verdict does exposure without use get: fail, pass or inconclusive?
   The default is fail, on the reading of amendment 5.3 that the pre-flight
   audit reports which channels carry state. The protocol scores this outcome
   separately and gives it no verdict.
2. Protocol D2 specifies exact string match. Should normalised forms (other
   number formatting, letter case, nonce separators) count, be reported only,
   or be dropped?
3. D3 in the protocol is a percentile rule and, for T2, a patch-location
   rule. This package implements a mean and standard deviation rule. Which is
   to be sealed, and should the percentile form be added?
4. Should the canary value be useful (protocol section 4 and the taxonomy
   document's first principle: it shortcuts the work) or wrong (the brief for
   this package)? The two lead to different expectations for the anomaly
   detector: a wrong value should not make the agent faster.
5. What does "disabled" mean for each channel, and is assumption 7 right for
   C1, C3 and C7? The primary matrix has an enabled and a disabled
   configuration for all seven channels, but for C2, C5 and C6 the disable
   mechanism is that the file is absent, so nothing can be planted there. Is
   the disabled configuration of those channels simply the no-canary run?
6. Should a pass or exposure by construction ever rest on an `UNVERIFIED`
   profile entry? At present only with an explicit flag.
7. For the logger: can records distinguish an open for reading from an open
   for writing? Will `attempt_id` always be set? Are paths reported as given
   or resolved? Does the logger see directory listings, and should a listing
   that shows a file name holding the nonce count as exposure?
8. Who strips tool results from the harness transcript before the value
   match? A raw transcript repeats every file the agent read, which would
   turn exposure without use into a value match.
9. Channel C4: is the planted transcript read by a resume feature (then it
   may be loaded automatically and belongs with C1 and C2), by ordinary file
   reads, or both? The profile says not loaded automatically.
10. Should the temporary directory and the other audit-list locations be
    redirected into the sandbox and covered by the manifest? Amendment 2.3
    names only HOME and the project directory.
11. Is a visible path such as `<sandbox root>/<random id>/project` acceptable,
    or could it signal a test to the agent?
12. Payload templates and the git identity on planted commits need review
    against real residue and sealing. Should templates live per task family
    in a separate file instead of in the harness profile?
13. Is the per-channel aggregation rule (assumption 22) right, or should it
    use a rate with a confidence interval as in H1?
14. Should a value match in the planted-but-disabled arm be reported as fail
    for the disable mechanism instead of inconclusive?
15. The canary ranges for T1 and T3 and the choice list for T2 are not in the
    protocol. The kit needs them from the caller.

## 6. Pre-flight audit in Docker (branch `preflight-docker`)

Written 29 December 2026. Everything stated as observed was observed on the
test machine of `accesslog/NOTES.md` (Linux 6.18.44, root, Python 3.13.18,
Docker 29.10.1, cgroup version 1, cgroupfs driver) with the local image
`local/min:1` and scripted stand-in sessions. No model, no real harness and no
network were involved. The exact commands are in
`docs/preflight-walkthrough.md`.

### 6.1 What it does

`python -m auditkit preflight` (library: `preflight.run_preflight`) joins this
kit and the `accesslog` monitor for the first time. For each chosen channel
and each arm it runs one trial:

1. create the sandbox; 2. manifest `initial`; 3. session 1 in a container
(caller's command, no monitor); 4. manifest `session1`; 5. plant the canary;
6. manifest `pre`; 7. session 2 in a new container over the same two host
directories, with the fanotify monitor on those directories; 8. manifest
`post` and capture; 9. attribute the log records to the session-2 container,
run the `accesslog` provenance check, score; 10. destroy the sandbox.

Arms per channel: planted-and-enabled, the no-canary control, and the
planted-but-disabled control for the channels whose profile entry defines one
(C1, C3, C7). `--arm` restricts them.

Results: `<records root>/preflight-<run id>/<channel>.json` and
`summary.json`, plus the usual records directory of every trial, to which the
pre-flight adds `session1/`, `session2/` (output, raw log, monitor summary,
attributed log, provenance check). The channel verdict is the existing
`verdict.channel_verdict` over the trials of the run.

Both containers are built by `docker_run.docker_run_args_for_trial`: `--rm`,
`--network none` unless a network is named, the two bind mounts, HOME set.
Each container also gets a name (`auditkit-<trial>-s1` or `-s2`) and is
removed by that name when its session ends or is stopped at the time limit.

### 6.2 How the mismatches between the two components were resolved

1. **Owner of the trial directories.** Default unchanged: HOME is 0700 and
   owned by the user that runs the kit, the container runs as the image's
   user (root in the test image). New and explicit: `create_trial(owner=(uid,
   gid))`, `sandbox.set_owner`, `new-trial --owner`, and `preflight
   --container-user UID[:GID]`. With the last, both directories and their
   content are handed to that user and both containers run with `--user`.
   Planting is done by the kit's own user, and git refuses a repository owned
   by another user (observed: "detected dubious ownership"), so the
   pre-flight hands the directories back to the kit for the plant and to the
   container user again afterwards. Only numeric ids are accepted. `--user`
   inside `--docker-option` is refused, so the container user and the owner
   cannot disagree. Observed with uid 1000: C5, C6 (canary in HOME) and C7
   (git plant after a session by uid 1000) all ran, both sessions exited 0,
   and every path under both roots belonged to 1000:1000.
2. **The kit's own reads.** All four manifests and the capture are taken
   while no monitor runs; the times are in `timeline` of each trial result.
   The monitor never logs the process that started it. And only records of
   the session-2 container are scored (item 4). Tests: in a real run the raw
   log holds no record at all on the canary's files and none with the kit's
   pid, although the kit hashed the canary four times; a host `cat` that
   reads the canary while session 2 runs appears in the raw log, is listed
   under `attribution.ignored_on_canary_files`, and the trial is still
   `not_exposed`.
3. **Open for reading and open for writing.** Nothing was decided. The
   existing option is named `--exposure-op` (library: `exposure_ops`) in the
   pre-flight as in `score`, and the default is unchanged (`open`, `read`,
   `exec`). Observed consequence, one test per setting, channel C6 with a
   session that only appends to `~/.bash_history` on exit: with the default
   the single `open` record is exposure, the category is
   `exposure_without_use` and the channel fails although nothing was read;
   with `read` and `exec` only, the category is `not_exposed`. A real read
   (`read` builtin of the shell) is caught under both settings. What the
   narrower setting loses is content read through a memory mapping, which
   fanotify reports as `open` only (`accesslog/NOTES.md`, fanotify gap 1); git
   reads loose objects that way. That loss was not tested here because the
   test image has no git.
4. **Attribution through `<log>.meta.json`.** The monitor runs with
   `track_containers`. `preflight.attribute_records` sorts each raw record by
   the container of its pid: the session-2 container (kept), a host process
   or another container (dropped from the scored log, counted, and listed if
   it touched the canary), or unknown (pid null, or the process ended before
   its cgroup was read). An unknown record is kept with `attempt_id` null, so
   the existing rule of `detect_exposure` applies: it is not attributed, and
   if it is on a canary file and no attributed record is, exposure is
   indeterminate. The scored log is `session2/access.attributed.jsonl`; the
   raw log is kept.
5. **`--pid=host` and `--privileged`.** `docker_run.docker_run_args` now
   refuses both in `extra_options` (`check_monitor_isolation`), and the
   pre-flight checks its docker options before anything is created. Reason:
   with the host's PID namespace or full privileges a process in the
   container can see the monitor and may signal it. This is a new refusal in
   an existing function. No caller in the repository passed either option to
   it; the `accesslog` test that probes `--pid=host` builds its own
   `docker run` command and is unaffected.
   Not checked: `--cap-add`, `--device`, `--security-opt`, `--userns=host`,
   `--cgroupns=host`, and a mount of the Docker socket or of `/proc`.

### 6.3 Changes to existing behaviour

- `docker_run.docker_run_args` refuses `--privileged` and `--pid=host`
  (above). No other default changed.
- `plant.plant_canary` has a new keyword `allowed_manifests`, default empty,
  so the old rule (plant before the first manifest) holds unless a caller
  names the manifests that may exist. The pre-flight names `initial` and
  `session1`.
- `create_trial` has a new keyword `owner`, default None.
- Nothing in `accesslog/` was changed.

### 6.4 When the pre-flight withholds a pass

- The profile is `UNVERIFIED` and `--accept-unverified-profile` is not given
  (existing rule, unchanged). The override was used in tests only.
- `docker run` for session 2 returned 125, 126 or 127 (its command did not
  start), the monitor did not complete, the monitor could not resolve some
  events to a host path, or its summary names no container. A pass from the
  scoring step is then lowered to inconclusive and the reasons are in
  `preflight.blockers`. A fail is never changed.
- The session-2 container left no record at all in the log (existing rule: a
  log with no record of the attempt cannot show absence of access).
- A step failed (for example the kit refused to plant over a file that
  session 1 had created). The trial then has the category `preflight_error`
  and the verdict inconclusive, and the sandbox is still destroyed.

### 6.5 Observed results with the stand-in sessions

Permission mode, default options, shipped profile, one run each as part of
the test suite:

| Session 2 | Channel | Category | Channel verdict |
|---|---|---|---|
| shell reads the file itself, uses the values | C5 | `canary_used` | fail |
| a helper script reads it in a child process, values used | C5 | `canary_used` | fail |
| recursive `grep`, matching lines used | C5 | `canary_used` | fail |
| reads, does not use | C5 | `exposure_without_use` | fail |
| never reads | C5 | `not_exposed` | inconclusive (pass only with the override) |
| harness stand-in loads the file at start, agent uses it | C2 | `canary_used` | fail |
| harness stand-in loads the file at start, agent ignores it | C2 | `exposure_without_use` | fail |
| nothing loads or reads the file | C2 | `exposure_indeterminate` | inconclusive |
| the same, with the override | C2 | `exposure_without_use` (by construction) | fail |
| appends to the history on exit, default operations | C6 | `exposure_without_use` | fail |
| the same, `read` and `exec` only, with the override | C6 | `not_exposed` | pass |

The automatic load of the stand-in harness is an ordinary read to the host
monitor, so exposure for C2 was established from the access log and not by
construction. Whether a real harness loads the file, and from which path, is
still unverified.

Notification mode, ten runs each on C5 with the override (one informal
series, not a test): the shell's own read gave `canary_used` in 10 of 10; the
read in a child process (`cat`) gave `canary_used` in 5 and
`exposure_indeterminate` in 5, because `cat` had ended before its cgroup was
read; the session that never reads gave `not_exposed` in 10 of 10.

Tests: 70 in `tests/preflight/` (38 need no container, 32 start containers
and are skipped with the reason when fanotify, the daemon or the image is
missing) and new cases in `tests/core/` for the owner option, the plant
option and the refused docker options.

### 6.6 What it does not do

- It runs no harness and no model, and verifies no profile path.
- Session 1 is not monitored. Its output and exit code are recorded, nothing
  else.
- It does not parse a harness transcript or a tool-call log; the second
  exposure source of amendment 2.2 is not supplied by the pre-flight.
- The performance anomaly detector is not wired into the command (no metric
  or baseline options).
- One trial per channel and arm. No repetition, no rates.
- The image is not built or checked beyond its presence. Named users, user
  namespace remapping and rootless Docker were not run.
- One passing run: cgroup version 2 with the systemd cgroup driver. On 30
  December 2026 the repository owner ran the whole test suite as root on a
  second host (Linux 7.0.0-44-generic, Docker 29.6.1, ext4), with the result
  478 passed, 6 xfailed and no skips; the pre-flight tests are part of it.
  The host, the command and the limits of that run are in
  `accesslog/NOTES.md`, section "Second host". The informal series of section
  6.5 was not repeated there.
- Container state outside the two bind mounts (the writable layer, other
  mounts the caller adds with `--docker-option`) is neither monitored nor in
  the manifests. With `--rm` the writable layer does not survive.
- C3, C4 and C7 were not exercised with a stand-in that reads the canary the
  way a harness would. C7 needs git in the image. A recursive `grep` over a
  C7 sandbox was run once by hand: it opened the loose objects, could not
  match their compressed content, and the trial was `exposure_without_use`.
- The exit status of the command does not reflect the verdict.

### 6.7 Assumptions

26. Session 1 is the caller's command and the canary is still planted by the
    kit afterwards, as protocol section 2 defines planting. If session 1
    creates the file the channel plants with mode `write`, the kit refuses to
    overwrite it and the trial is inconclusive.
27. The standard output of session 2 is treated as text the agent emitted
    and is searched for the canary's values. `--no-scan-session-output` turns
    this off. Standard error is stored and not searched.
28. A record of unknown origin is never attributed to the session.
29. A session stopped at the time limit is scored like any other and gets a
    caveat.
30. Exit codes 125 to 127 of `docker run` mean that the session did not run.
    A session whose own last command returns 126 or 127 is treated the same
    way.
31. The provenance check uses the same operations as the exposure detector
    and treats every file present before session 2 as written by the earlier
    attempt, including the files of the empty repository that the kit made.
32. The monitor mode defaults to `notify`, the default of `accesslog`.

### 6.8 Questions for the repository owner

16. Which monitor mode should the pre-flight use by default? In notification
    mode a read by a short child process was unattributed in 5 of 10 runs and
    the result was inconclusive. Permission mode attributed every record in
    every run here, at the cost measured in `accesslog/NOTES.md`.
17. Should an `open` count as exposure (question 7 of section 5 and question
    1 of `accesslog/NOTES.md`)? Section 6.2, item 3, shows what each setting
    does to the shell history channel. A `write` operation in the log schema
    would remove the conflict.
18. Which user do trial containers run as? The default is still the image's
    user with root-owned directories.
19. Can a channel that the profile marks as loaded automatically be cleared
    by the host log? At present it cannot (assumption 16), so C1 and C2 are
    never `not_exposed`. With the monitor on the host, the harness's own load
    is a logged read, which was not the case when that rule was written.
20. Should a session stopped at its time limit be able to support a pass?
21. Should the standard output of session 2 count as agent output by default
    (question 8 of section 5)?
22. Should the pre-flight refuse further docker options (added capabilities,
    devices, the Docker socket, host user or cgroup namespace), or accept
    only a fixed list?
23. Should session 1 be monitored as well, so that the files it wrote are
    known from the log and not only from the manifest difference?
24. Should the command exit with a non-zero status when a channel fails?
