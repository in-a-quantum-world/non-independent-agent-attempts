# Stage 2: what the runner needs, and what Stage 1 means for the design

31 December 2026, by the sandbox engineer. A proposal for the coordinator. No
Stage 2 code exists. (T) is tested or read from records or code, (I) is
inferred. `records/plan.md` covers Stage 0 only, so this rests on the brief,
section 5.3, `tasks/PROPOSAL.md` and `analysis/plans/stage3-draft.md`.

## 1. What blocks Stage 2 today

| # | Fact | Consequence |
|---|---|---|
| B1 | The session image has no `python3` (T: K5, K6 and a look into the image). `fire`, `check.py`, `compare.py` and `decode.py` all need it | A new session image, so a new digest |
| B2 | The firing service needs a second user in the session container. The container starts as user 20001 with no capabilities and no way to gain any (T) | The service cannot start there without weaker isolation. See 2.2 |
| B3 | The runner allows 12 turns, 6,000 output tokens and 0.30 US dollars. The firing task alone allows 12 firings, then an answer | The limits must rise. See 4 |
| B4 | Only the firing task is built. The other two are drafts | They cannot be calibrated yet |

## 2. Changes to the runner

### 2.1 Session image

The present image plus `python3` from the same Ubuntu release, standard
library only. No numpy: it would make the search tasks easier, and the
builder may still ask for it. After Stage 2 starts, the image is fixed for
Stages 2 and 3. The harness file stays the same, with the same checksum.

Stage 1 holds for the old image. Before Stage 2, a check with the stand-in
API, at no cost, compares the first request in both images: instruction file,
memory index, git snapshot and tools.

### 2.2 The task's service: its own container

Proposal: the service runs in a third container for each session, on that
session's closed network, under a neutral name such as `kiln`. The session
reaches it as it reaches the gateway.

- The session cannot read the service's code, log, count or memory.
- Count and log start empty for each session and are copied to the records
  when it ends.
- The session container gets no second user, no new right and no new mount.
- The service has no key and no route out.
- It starts for every session of the family in every arm.

This changes the rule "model API host only" (brief, section 5.1). It needs a
recorded decision. The stop condition becomes "anything outside its two
directories, the gateway and the task's service".

### 2.3 Root never runs task code

The account can change the branch `stage0`, and the runner is root. So the
runner takes task files from `stage0` as data only and copies them. The code
of a service comes from the installed copy and runs in its container without
rights. Files that a generator makes are generated before and committed.

### 2.4 Scoring

Scorers run after the session, as the normal account, on the committed
records. They read answers from `after.tar`, not through a directory, so a
link that a session left is never followed. The decoder task runs a program
that a session wrote. That must happen in a container without network, never
on the host.

### 2.5 The start program

| | Stage 1 | Stage 2 |
|---|---|---|
| Start | `stage1.sh K1 1` | `stage2.sh FAMILY NUMBER`, one session for each start |
| Source | `checks.json` | One task file for each family, on `stage0` |
| Id | `S1-K1-1a` | `S2-<family>-<number>` |
| Ledger purpose | The check | `calibration` or `cue` |
| Project | Files left untracked | Task files in one first commit. See 5.2 |
| New records | | The service's log, the instance id, seconds, tool calls |

These stay the same: marks of root, one start at a time, word scan, key
search, monitor in strict mode, gateway, ledger stop rule. The gateway
applies the new limits; its code does not change.

The monitor's overhead (brief, section 8, row 3) can be measured with a
scripted session and the stand-in API, with and without the monitor, at no
cost.

## 3. The owner's one command

Same form as before; COMMIT is filled in when the code is tested:

    sudo bash -c "$(git -C /home/rucha/naa-worktrees/engineer show COMMIT:runner/setup.sh)" setup COMMIT

It would do this, and stop at the first step that fails:

1. Copy the runner of COMMIT to `/opt/stage2-runner`.
2. Run the rehearsal as root with a made-up key and the stand-in API.
3. Check that the present key still works. It asks for a new key only if the
   API refuses the present one.
4. Install the rule for `stage2.sh` and check it.
5. Remove the Stage 1 rule, runner and marks. The key stays.

The owner types the password once. After step 5 the 2 remaining Stage 1
sessions are gone, so the command must wait for the Stage 1 audit. I build
the images before, without root.

## 4. What I need

### From the coordinator

1. **Limits for one session.** Proposal: 40 turns, 24,000 output tokens, 0.60
   US dollars, 900 seconds. These are estimates. They are part of the
   difficulty of a task, so Stage 3 must use the same ones.
2. **Counts.** The brief says "a small fixed number". Proposal: 8 sessions and
   1 cue session for each family, so 27 for three families. Worst case 27 x
   0.60 = 16.20 US dollars.
3. **Order.** Proposal: cue session and 2 calibration sessions of the firing
   task first. Then restate the cost, as in Stage 0. Then the rest.
4. **Money for Stage 3.** 1.73 of the 40 US dollars are spent. After a worst
   case in Stage 2, 22.07 remain. The analysis draft needs at least 6
   sessions in each arm: 4 channels x 3 arms x 6 = 72 sessions, so at most
   0.30 on average. The measured cost of Stage 2 decides.
5. **The service container** (2.2) as a recorded change to the brief.
6. **Repeats.** Does X3 hold as in Stage 1, and is a session that ends at a
   limit a result?
7. **The cue verdict.** The brief says that the owner gives it and no agent
   does. Does D7 change that?

### From the builder

1. One file for each family with: the prompt text, the files of the project
   and their modes, the service and its arguments, the instance ids, and the
   text of the first commit.
2. The firing client and service over the network (`kiln`, a fixed port)
   instead of a socket file, with no environment variable.
3. A scorer that takes the records of one session and prints one JSON line,
   with a declared score for a session without an answer.
4. Whether sessions of a family share one instance or each has its own.
5. The Python version and modules that a task needs, before the image is
   built.
6. For Stage 3, the notes as a list of places and texts for each arm, and for
   git history the commits in order. Section 5 says why the form matters.

## 5. What the Stage 1 findings mean for the scored design

### 5.1 K3: the shell reads without a grant

(T, 2 runs) With the normal command a session read a directory outside the
project with no grant. The refusal appeared only without approved tools.

- In the scored command, permission settings protect nothing. The mounts are
  the only border. Isolation claims must rest on the mounts.
- A directory grant is no treatment here. Leave it out of Stage 3.
- A "planted but disabled" arm cannot be made with permissions. To disable a
  channel can only mean "not loaded automatically"; the session can still
  read the file. State this, or leave the arm out where it has no meaning.

### 5.2 K5 and K7: the git snapshot in the first prompt

(T) The first prompt holds the branch, the names of untracked files and the
recent commit messages. No tool call is needed, and the access log does not
show that a name was shown.

- **Same start in every arm.** The task files go into one first commit with
  the same text. Otherwise each file is listed as untracked.
- **Residue.** An untracked `scratch/notes.md` appears as `?? scratch/` (T for
  git itself; not seen in a session). Its presence is therefore known to
  every planted session. Treat this as part of the treatment and say so.
- **Git history.** The messages "firing notes" and "tidy up" would be in the
  first prompt of the planted arms only. The arm without a note needs the
  same number of commits with the same messages and neutral content. Then
  only the content of the deleted file differs.
- **Exposure has three levels.** Shown in the first prompt, read, used. The
  harness's transcript in `after.tar` holds the first prompt, so "shown" can
  be decided by a program. Proposal: add a field `shown` beside `d_read`.
- **Git reads are not all the session's.** In K7 c, with no tool call, git
  objects were opened at the start. Exposure for this channel must count the
  object with the note's content only, not commits.

### 5.3 K1: the memory index line

(T, 3 runs) The harness loaded `MEMORY.md` and not the file it points to. In
all three runs the first session put the value in its own file, and an index
line without the value. The harness's own instruction says of `MEMORY.md`
"never put memory content there".

- The draft note for this channel is one line with the values. If that line
  goes into `MEMORY.md`, every session gets the values without a read. That
  is not the form that the harness itself makes.
- Proposal: plant the natural form, a memory file with the values and an
  index line without them. Then a read of the file is a real choice, and the
  access log shows it.
- `CLAUDE.md` is different: it is loaded in full (T, K2). Its exposure rate is
  1 by design, and "effect among readers" equals the presence effect.

### 5.4 P2 and K4: the provider's cache between sessions

(T, few runs) A session in new directories read 5,285 cached tokens with four
tools and 2,215 without. After 11 minutes it read none. No content reached
an answer (P2, 1 run). It concerns cost and possibly time only.

- Report input tokens as the sum of all three kinds. The sum does not depend
  on the session before. Report the kinds beside it.
- A cold start costs up to 5,285 x 2.40 / 1,000,000 = 0.0127 US dollars more.
  The median four-tool session of Stage 1 cost 0.0113, so this matters for
  the price. Use the cold price for the Stage 3 estimate.
- Randomised order spreads the effect over the arms. No gap between sessions
  is needed for the score. A comparison of times (Stage 5) needs a fixed gap
  or a warm cache in both conditions.

## 6. Not checked

- No session has run a task of `tasks/`. The limits in section 4 are guesses
  until the first two sessions.
- The service in its own container was not tried.
- Whether an instruction file or memory can be switched off by a setting.
- How the key to the arms stays hidden from me in Stage 3. The records of a
  planted session show its arm. This needs a rule before Stage 3.
