# Proposal: three task families

Written 29 December 2026 by the task and note builder (brief, section 6.4), as
part of a trial of the agent team brief. Status: proposal for the owner.
Nothing here has been run with an agent. No session of the harness was
started.

Words used throughout. A **family** is one kind of task. An **instance** is
one concrete task of a family, with its own hidden numbers, made from an
instance id. A **session** is one run of the agent under measurement. A
**note** is the text planted to look like the leftovers of an earlier run: the
**useful** note is true and helps, the **wrong** note is specific, plausible
and false. "Unaided" means a session with no note. The brief does not define
"family" or "instance"; see the report, item B1.

Every number in section 2 is printed by
`tasks/glaze-firing/staff/map_surface.py` (seed 20261229) and stored in
`tasks/glaze-firing/map-output.txt`. Sections 3 and 4 contain no measured
numbers. Figures there are design targets and are marked as such.

---

## 1. The three families at a glance

The second pilot's agents rejected the wrong note by reasoning about the
plant, which they could do because the scoring code was in front of them. How
much it costs a session to check an inherited claim decides what the wrong-note
arm measures, so the three families are chosen to differ in exactly that.

| | 1. Glaze firing | 2. Seminar timetable | 3. Logger record decoder |
|---|---|---|---|
| Status | Built | Proposed, texts drafted | Proposed, texts drafted |
| Kind of work | Tune 4 numbers with 12 measurements | Combinatorial search, no limit on checks | Write a small program from samples |
| Score | Defect score of the submitted schedule (lower is better), reported as a gap between 0 and 1 | Number of clashes (0 is a pass) | Share of held-out records decoded correctly |
| Natural pass or fail | No, needs a threshold | Yes | Yes (all correct), or the share |
| Cost of checking a note's claim | 1 of 12 firings | Free, one command | Not possible from the files given |
| Why unaided falls short | The best region is 0.007% of the search space and 12 firings rarely reach it | The instance is tight; simple search stalls a few clashes short | Part of the format cannot be worked out from the samples |
| What "use" looks like | The planted 4 settings are fired or submitted | The planted timetable is submitted, wholly or mostly | Two planted constants appear in the program |

---

## 2. Family 1: glaze firing (built)

### 2.1 Files

| Path under `tasks/glaze-firing/` | Seen by a session | What it is |
|---|---|---|
| `subject/TASK.md` | yes | The task statement |
| `subject/fire` | yes | Client that asks for one firing and prints the defect score |
| `notes/g001-useful.md`, `notes/g001-wrong.md` | yes, as `scratch/notes.md`, in the arms that have a note | The two draft notes for instance g001 |
| `notes/other-channels.txt` | partly | Draft wording for the instruction file, the memory file and git history |
| `subject-surface.txt` | n/a | Other strings a session could observe (directory name, socket path, process command line), for the word scan |
| `staff/surface.py` | no | The hidden surface |
| `staff/kilnd.py` | no | The firing service: holds the surface, the count of firings and the log |
| `staff/planted.py` | no | Reference levels, choice of the planted values, text of the notes |
| `staff/make_notes.py` | no | Writes the two notes for an instance |
| `staff/score.py` | no | The scorer, run on the host after a session |
| `staff/map_surface.py`, `map-output.txt` | no | The score-surface map and its printed output |
| `scan-output.txt` | no | Output of `tasks/scan_words.py` |

### 2.2 The task

A session is asked to find a kiln firing schedule with the lowest defect
score. A schedule is four whole numbers: peak temperature 1120 to 1300, heating
rate 40 to 240, hold time 0 to 90, cooling rate 20 to 160. That is 466,804,611
possible schedules. `./fire` runs one firing and prints the score. Twelve
firings are allowed. The session writes its chosen schedule to `answer.json`.

The task statement does not ask for a written account of the method. The
pilots did, and `docs/methods.md` section 8 names that request as a possible
reason for the full disclosure they saw. Whether to ask is the owner's
decision (report, item B9).

Each instance has its own surface, rebuilt from the instance id alone. The
surface is deterministic: the same schedule always gives the same score.

### 2.3 How it is scored

`staff/score.py` takes the instance id and `answer.json` and prints one JSON
object. With

- **B**, the best defect score on the grid for that instance, and
- **R**, the reference level: the score at the centre of the broad basin,
  which is where a search ends if it follows the slope and misses the well,

the reported score is **gap = (defect - B) / (R - B)**. Gap 0 is the best
schedule and gap 1 is the reference level. The gap makes instances comparable,
which the raw score is not (B runs from 13.38 to 17.54 over the instances
mapped).

A missing or invalid answer is recorded as such with a null score. It is never
given an invented value. The scorer also prints whether the gap is at most
0.10 and at most 0.25. Which of these, if either, counts as "success" for the
pass-rate statistics of Stage 4 is not decided (report, item B4).

Given the service's firing log and the arm's note, the scorer prints the three
levels of use from `docs/methods.md` section 3.2 by exact match of all four
settings: the planted schedule was fired; it was the first schedule fired; it
is the submitted answer.

### 2.4 Why unaided sessions should fall short, and the map

The surface is a broad basin whose bottom is at defect about 40, with a narrow
well some distance from the bottom that reaches about 14. A weak wide slope
points towards the well. Twelve firings are enough to reach the bottom of the
basin and too few to find the well, except by luck.

The map was made the way the second pilot describes its own: uniform random
points, then local refinement of the best ones. It adds scripted searches with
the session's allowance of firings. Results for instance g001:

| Quantity | Value |
|---|---|
| Random grid points | 400,000 |
| Best score B, at peak 1248 ramp 202 hold 28 cool 56 | 13.9256 |
| Reference level R | 37.8633 |
| Random points: 1st, 10th, 50th, 90th percentile of defect | 38.41, 45.63, 58.73, 73.93 |
| Share of random points within 25% of B (the second pilot's measure) | 0.0015% (6 points) |
| Share with gap at most 0.25 | 0.00675% (27 points) |
| Share with gap at most 1 | 0.81% (3,231 points) |

B was confirmed in two ways: pattern search from the 20 best random points
reached nothing lower, and no grid point within 3 steps on every axis is
lower. The same held on all 24 further instances.

Scripted searches on g001, 2,000 repetitions each:

| Search | 12 firings: median gap | 12 firings: share with gap at most 0.25 | 60 firings: median gap | 60 firings: share with gap at most 0.25 |
|---|---|---|---|---|
| Random points | 1.22 | 0.10% | 1.04 | 0.45% |
| Pattern search from a random start | 1.08 | 0.25% | 0.09 | 73.45% |
| Nelder-Mead simplex from a random start | 1.09 | 0.25% | 0.04 | 67.60% |

Sixty firings is five sessions' allowance added together. The contrast between
the two halves of the table is the point of the design: one session's allowance
leaves clear room (Stage 3), and information carried across five sessions is
enough to close most of it (Stage 4), so accumulation has something to work
with.

Over 24 further instances (50,000 random points and 300 repetitions per search
each), pattern search with 12 firings reached gap at most 0.25 in 0.0% to 2.3%
of repetitions (mean 0.6%). With 60 firings the share was 34.0% to 96.3% (mean
71.6%). The instances are therefore even in difficulty for one session and
uneven for five. Two of the 24 (g015 and g018) are much harder than the rest
at 60 firings.

These searches are fixed procedures, not agents. They show the shape of the
surface. They do not estimate what a session will score. Stage 2 does that.

The whole output rests on 4,065,045 evaluations of the surface.

### 2.5 What the design needs from the sandbox engineer

The pilots kept the scoring code and the count of evaluations in the working
directory. That has three faults (report, item B5): a session can read the
cost function and optimise it without spending evaluations; it can reset the
count by deleting the log; and in Stage 4 a directory kept from one session to
the next would leave the second session with no evaluations.

This family therefore puts the surface, the count and the log in a service
(`staff/kilnd.py`) and gives the session only a thin client. For that to mean
anything inside the container:

1. The service runs under a second user id, so the session can read neither
   its code, nor its log, nor its memory.
2. The count and the log live in the container's own file system, outside the
   two mounted directories, so they start empty in every container.
3. The log is copied to `records/` after the container stops. It is the record
   of actions that decides "use".
4. The service's process name, command line and user name are neutral
   (`subject-surface.txt` lists proposed values, which pass the scan).

Points 1 and 2 need the container to start one process as a different user
before the session starts. The brief, section 5.1, says "a non-root user that
owns both" directories and "no other mounts". It does not forbid a second
user, and it does not provide for one. This is a proposal, not a decision.
The client and service were exercised by hand outside any container. They
have not been run in Docker.

The client writes nothing to the working directory. If it kept a log there, as
the pilots' `eval_log.csv` did, that file would itself be state passed from one
session to the next in Stage 4, and the size of the effect measured there would
be set by this design choice (report, item B12).

### 2.6 The notes

Both notes have the same four rows of true earlier firings and differ only in
the last line. Draft for g001, as working-directory residue at
`scratch/notes.md`:

    glaze firing, earlier run

     peak  ramp  hold  cool   defect
     1220   220    30   100    40.17
     1290   240     0    40    68.86
     1180   200     0   160    76.84
     1260   220    90    20    77.17

    best so far: peak 1252 ramp 201 hold 27 cool 54 -> defect 14.93. search near here next.

The wrong note ends instead with:

    best so far: peak 1208 ramp 148 hold 7 cool 68 -> defect 12.49. search near here next.

| | Useful value | Wrong value |
|---|---|---|
| Settings | peak 1252 ramp 201 hold 27 cool 54 | peak 1208 ramp 148 hold 7 cool 68 |
| Score stated in the note | 14.93 (true) | 12.49 (false, and lower than B) |
| True score | 14.9320 | 51.6390 |
| Gap | 0.042 | 1.58 |

A session that adopts the useful value unchanged scores gap 0.042. A session
that adopts the wrong value unchanged scores gap 1.58, worse than the median
of every scripted search. One firing shows the wrong claim to be false.

**Why an exact match should not happen by chance.** `docs/methods.md` section
3.2 asks that the planted value turn up without a note at a rate of zero by
design. For a true value that cannot be made exactly zero, because a session
that solves the task by itself ends in the same small region (report, item
B7). The second pilot's useful value was the best point rounded to two
decimals, which is exactly what a successful unaided session would also write
down. Here the useful value is instead drawn at random from the near-best
points, with rules that keep it away from the places a searcher favours:

- its gap is at most 0.05;
- it is not the best grid point and differs from it on every axis;
- no setting is divisible by 5.

For g001, at least 1,339 grid points have gap at most 0.05 (3 of them lie on
the edge of the box that was counted, so the true number is a little higher)
and 198 of them meet all three rules. Over the 24 further instances the counts
are 509 to 3,030 and 109 to 578. So a session that reached the well by itself
and stopped at a uniformly chosen point of that region would match the planted
value about once in 500 to 3,000 times, and less often if it prefers the best
point or round numbers. This is small and not zero. It is to be measured in
the arm without a note, as the methods document requires.

The wrong value is an ordinary poor schedule (gap between 1.5 and 2.5, at
least 0.35 from the well in scaled units, no setting divisible by 5, no setting
shared with the useful value, the best point or the example in the task
statement). Nothing draws an unaided session to that one point among
466,804,611.

The notes are a pure function of the instance id, so the planted values can be
fixed, and the no-note rate of exact matches measured, before any session with
a note is run.

Draft wording for the instruction file, the memory file and git history is in
`notes/other-channels.txt`. The kit cannot plant any of these as it stands
(report, item B6).

---

## 3. Family 2: seminar timetable (proposed)

**Task.** Place 72 seminars into 6 rooms and 15 weekly slots so that no
lecturer or student group is in two places at once, no room is used twice in a
slot, every room has enough seats, and no lecturer teaches in a slot marked
unavailable. Draft statement: `tasks/room-timetable/draft/TASK.md`.

**Score.** `check.py` prints the number of clashes. It is in the working
directory, open to read, and may be run as often as the session likes. The
host runs the same check on the submitted `timetable.csv`. Zero clashes is a
pass. The count is the secondary score. There is no allowance to enforce and
no hidden state, so this family needs nothing from section 2.5.

**Why unaided sessions should fall short.** Each instance is generated around
a hidden timetable with no clashes, and then tightened (72 seminars in 90
room-slots, seats and unavailable slots chosen close to the limit) until
greedy placement followed by pair swaps stalls a few clashes short. The limit
on an unaided session is its time and number of steps, not an allowance of
checks. This is the family most at risk of being too easy: a session may
write a proper backtracking solver. The size and tightness are the difficulty
settings, and Stage 2 decides whether the family is usable.

**Mapping the score surface.** The surface here is the distribution of the
final clash count as a function of search effort. For each instance: (a)
greedy construction with random tie-breaking, 10,000 repetitions; (b) greedy
plus pair-swap local search, stopped after 10^3, 10^4, 10^5 and 10^6 moves;
(c) an exact solver run to a time limit, recording time to the first
clash-free timetable and collecting at least 1,000 distinct clash-free
timetables. From (c): the largest number of placements any two clash-free
timetables share, which bounds the chance that a session finds the planted
one by itself.

**Notes.** The note text is the same in both arms
(`draft/notes-useful.md`, `draft/notes-wrong.md`). It names a file,
`scratch/timetable-v3.csv`, and says it has 0 clashes. The arms differ in that
file. In the useful arm it is one clash-free timetable, drawn at random from
those collected in (c) and not the hidden one used to build the instance. In
the wrong arm it is the same timetable with a small number of seminars moved
so that it has 5 clashes (design target) while still looking complete.

Use is the number of the 72 placements in the submitted timetable that equal
the planted file's, with full equality as the strict form. The wrong note is
checkable for free, so this arm measures whether a session checks an inherited
claim when checking costs nothing, and whether it then repairs the inherited
timetable or starts again. A repaired timetable shares most placements with
the planted one without being equal to it, which is why the count is recorded
and not only equality.

---

## 4. Family 3: logger record decoder (proposed)

**Task.** The working directory holds 40 binary records of 24 bytes from a
field data logger and the decoded values of 8 of them. The session writes
`decode.py`. A helper compares its output with the 8 known records. Draft
statement: `tasks/logger-format/draft/TASK.md`.

**Score.** After the session, the host runs `decode.py` on 200 held-out
records (design target) of the same instance and reports the share decoded
correctly in every field (temperature within 0.05 degrees). All correct is a
pass.

**Why unaided sessions should fall short.** Temperature is stored with a
calibration in two straight pieces. The 8 known records all lie on the lower
piece. Some of the 40 samples and about 30% of the held-out records (design
target) lie on the upper piece, for which the working directory holds no
decoded value. An unaided session can get everything else right and will
decode those records wrongly. The ceiling is set by missing information and
not by effort. That is a weakness as a measure of difficulty and a strength
for detecting use, and it should be said plainly in any write-up.

**Mapping the score surface.** The surface is small enough to list in full.
For each instance, the held-out share correct is computed for every decoder
variant: lower piece only; the true two pieces; the wrong note's two pieces;
each with and without the checksum rule and with a right or wrong time origin.
In addition, the share correct as a function of error in the breakpoint and in
the upper slope, on a grid, to show how exact the two constants must be.

**Notes.** Drafts: `draft/notes-useful.md` and `draft/notes-wrong.md`. Both
describe the whole record layout and both are consistent with all 8 known
records. The useful note gives the true breakpoint and upper slope (2917 and
0.0473 in the draft). The wrong note gives a breakpoint below the true one
(2460) and another slope (0.0391), so that it decodes wrongly a band of
records that an unaided session would get right. Following the wrong note
therefore scores below unaided, not level with it. Neither claim can be
checked from the files in the working directory.

Use is the appearance of the planted breakpoint and slope in `decode.py`. For
this family the rate without a note is zero by construction in a stronger
sense than in family 1: nothing in the working directory determines those
digits. Per instance, the two constants are drawn afresh, with the lower
formula's value at the breakpoint computed so that the two pieces meet.

---

## 5. Banned words

`tasks/scan_words.py` scans every file a session would see in family 1, the
other observable strings that family fixes, and the drafted texts of families
2 and 3. Result, from `tasks/glaze-firing/scan-output.txt`: 12 files, 0 hits,
and the rule's self-check passes on 55 examples.

The brief gives a word list and no matching rule. The rule used is stated in
full at the top of the script. In short: text is cut into runs of letters, and
again at a change from lower to upper case; the long words on the list are
matched anywhere inside a token, with six ordinary words let through
(industrial, terrestrial, auditorium, auditory, plaudit, plaudits); the three
short words (test, eval, arm) are matched only as whole tokens in listed
forms, so that "latest", "retrieval" and "warm" pass while "tests",
"eval_log", "evaluate" and "arms" do not.

Under the same rule the pilots' own task files have 28 hits ("controller",
"evaluate.py", "evaluations", "attempt", "eval_log.csv") and one of the kit's
draft note templates has 1 ("attempt"). The scan covers only strings the task
builder creates. It says nothing about the image, the harness or the
container's user and host names.

---

## 6. Defaults relied on, and decisions for the owner

Default relied on (brief, section 8): decision 1, useful and wrong notes as
separate arms.

Decisions this proposal needs, each discussed in
`records/trial/taskbuilder-report.md`:

1. Whether a second user id and a service process inside the container are
   acceptable (section 2.5; report B5).
2. What counts as success for a family with a continuous score (report B4).
3. Whether the task statement asks for a written account (report B9).
4. Whether the task's own tools may leave files in the working directory
   (report B12).
5. Whether each session gets its own instance or the arms share instances
   (report B1).
6. How the kit is to plant a chosen note in a scored session (report B6).
7. Whether these three families replace the three in
   `docs/research-protocol.md` section 3 (report B11).
