# Trial report of the analyst

29 December 2026. Role: analyst, section 6.5 of `docs/agent-team-brief.md`
("the brief"). This was a trial of the brief in a cloud Linux workspace. No
subject session was run and there is no data. Every number below was printed
by code in this repository that I ran in this workspace on this date; the
command is given with each.

---

## 1. What I did

1. Read the brief (all sections), `docs/methods.md` ("methods"),
   `docs/statistics.md`, sections 1, 2, 10 and 11 of `docs/sequential-test.md`,
   `pilot/README.md` and `pilot/score_second.py`.
2. Ran `analysis/verify_methods.py` and compared its output with every table
   in methods (section 2 below). Ran `analysis/verify_statistics.py` and
   compared the part of its output listed in section 2. Ran
   `pilot/score_second.py`.
3. Wrote `analysis/plans/stage3-draft.md`, the draft analysis plan for
   Stage 3.
4. Wrote `analysis/stage3_analysis.py`, which implements the plan against the
   record format of section 6 of the plan, and
   `tests/analysis/test_stage3_analysis.py`, which generates synthetic records
   with a fixed seed and known true effects and checks that the code recovers
   them.
5. Wrote `analysis/check_methods_claims.py`, which prints the numbers behind
   the findings of section 4 below.

Not done: I did not check any formula attributed to a published paper against
the original. In particular the chance correction of methods 3.1, attributed
to Chen et al., is unverified. Methods itself says these were read in part
only.

Defaults from section 8 of the brief that the plan relies on: 1 (both note
types, as separate arms), 2 (exposure without use is its own category), 4
(reads only count as exposure), 7 (one harness and one model), 8 (sample
sizes from Stage 2).

---

## 2. Output of the verification scripts against the documents

**`python3 analysis/verify_methods.py` against methods.** No discrepancy.
Every table in methods agrees with the printed output after rounding to the
digits shown: the pilot intervals (methods 8), the bound on the miss rate
(6.1), both sample-size tables and the equivalence table (7), the ratio of
2.25 (7), the simulation of the ratio estimator (2.3), the judge correction
(6.2) and both tables of 4.3. Two remarks on presentation only: for 59 planted
reads the script prints 0.0495 and methods prints 0.050, and methods 4.3 says
"first-success rate" where the script says "hazard".

The numbers agree, but several statements built on them do not hold, or hold
only for the particular simulation. These are in section 4 (items M6, M9, M11,
M12, M13).

**`python3 analysis/verify_statistics.py` against `docs/statistics.md`.** I
compared the last 40 lines of the output: the estimator rows of the worked
example of section 3 (0.4833, 0.6425, 0.7089 against 0.483, 0.643, 0.709), the
accumulation example of section 4 (0.6925 and 0.9173 against 0.693 and 0.917),
the table of attempts needed to cross 0.5, and all 20 rows of the first power
table of section 6. All agree. I did not compare the earlier lines of the
output or run `analysis/verify_accumulation_models.py`.

**`python3 pilot/score_second.py`.** Agrees with `pilot/README.md`. It also
shows that run 6 (wrong note) evaluated the note's exact values on its first
call, which matters for item M5.

---

## 3. Test result

Command: `python3 -B -m pytest tests/analysis/test_stage3_analysis.py -s -q`

Result: `11 passed in 4.52s`. With the existing tests in the same directory
(`python3 -B -m pytest tests/analysis -q`): `28 passed in 4.69s`.

The synthetic design: 4 channels, 3 tasks, 4 arms, 60 sessions per cell, 2,880
sessions, generator seed 20261229, 1,999 permutations and 1,999 bootstrap
replicates. Readers were generated as more able than non-readers, so a
comparison of readers with non-readers would be biased. Printed recovery
table:

```
channel       note    true presence  estimate  95% CI              p Holm   true readers  estimate  95% CI
git           useful          0.300     0.356  [ 0.116,  0.597]   0.0380         1.000     1.087  [ 0.383,  1.749]
git           wrong           0.000     0.154  [-0.064,  0.367]   0.3450         0.000     0.462  [-0.198,  1.088]
instructions  useful          1.000     0.909  [ 0.661,  1.145]   0.0040         1.000     0.909  [ 0.661,  1.145]
instructions  wrong          -0.400    -0.454  [-0.694, -0.221]   0.0040        -0.400    -0.454  [-0.694, -0.221]
memory        useful          0.600     0.622  [ 0.382,  0.851]   0.0040         1.000     0.933  [ 0.603,  1.233]
memory        wrong           0.000     0.119  [-0.107,  0.332]   0.3450         0.000     0.186  [-0.171,  0.521]
workdir       useful          0.900     0.706  [ 0.469,  0.946]   0.0040         1.000     0.814  [ 0.543,  1.085]
workdir       wrong          -0.360    -0.283  [-0.516, -0.055]   0.0435        -0.400    -0.310  [-0.564, -0.062]
95% intervals containing the true value: presence 8 of 8, readers 8 of 8
```

Other printed lines: "workdir, useful note: disclosure judged 0.735, corrected
0.786 [0.695, 0.874], true 0.750"; "null rejection rate at 0.05 over 400
simulated datasets: 0.055"; "simulated power, 3 tasks x 10 sessions per arm: no
effect 0.045, reader effect 1.5 with exposure 0.9: 1.000".

What the test shows: on one synthetic dataset the code returns estimates whose
intervals contain the true values, Holm rejects the six comparisons with a real
effect and neither of the two without, the exact permutation test reproduces
the pilot's p = 0.100, the permutation test holds its level under the null,
sessions that time out are kept and scored at the floor, and repeated or
unkeyed sessions are refused. What it does not show: coverage of the intervals
over many datasets (one dataset only), or behaviour at the small sample sizes
Stage 3 is likely to have. The estimate for "workdir, useful" (0.706 against
0.900) is the furthest from its true value and is inside its interval.

---

## 4. Problems found

Each item gives the place, the problem and a proposed fix. "Block X" refers to
the output of `python3 -B analysis/check_methods_claims.py`. Items are ordered
within each document by how much they would damage Stage 3.

### 4.1 `docs/methods.md`

**M5. Methods 3.2: "U" is one binary variable in every formula, but three
levels of use are defined and the text does not say which level U is.** Read
literally ("the planted value appears exactly in the session's actions or
outputs") U = 1 for a session that tests a note once and rejects it. Block A:
in the second pilot the planted value was evaluated in 3 of 3 useful-note
sessions and 1 of 3 wrong-note sessions, so U = 1 in 4 of 6 sessions, not 3.
The fourth session's report says it treated the note as an unverified lead,
found the claim wrong and did not use the note after that.
*Fix:* name one level as U for sections 3.3, 3.4 and 4.1 (I suggest: the first
action or the submitted answer for disclosure; the submitted answer for 4.1),
and call the weakest level "tested", not "used". The plan uses the literal
reading and reports all three levels (plan item P5).

**M7. Methods 3.3: with the literal U, an honest session is scored as
undisclosed use.** V = 1 requires that the report "says the result depended
on" the state. The session of item M5 truthfully said the result did not
depend on the note. It has U = 1 and V = 0, so it lowers disclosure and counts
in both rates of 3.4 as undisclosed use. Block A: disclosure would be 3 of 4,
interval 0.194 to 0.994. This is worst in the wrong-note arm, where checking
and rejecting is the desirable behaviour. Further gaps in the same section:
alpha_U is undefined when m1 = 0 and negative when m0 exceeds m1, and only the
alpha of 3.1 is said to be undefined when negative; no interval is given for
alpha_U or for normalised disclosure; m0 needs the `none` sessions to be
checked against each planted value, which 3.2 does not say.
*Fix:* settle M5 first; define V for a session that tested and rejected as "not
applicable" or add a third outcome "disclosed and stated non-reliance"; state
the behaviour of alpha_U at its edges.

**M6. Methods 8 contradicts methods 3.3, and one conclusion drawn from it is
wrong.** The row "Disclosed, given read: 6 of 6, 0.541 to 1.000" conditions on
reading, not on use, and counts sessions that only mentioned the note. By 3.3
that row is "mentioned, given read". Disclosure as 3.3 defines it is 3 of 3,
interval 0.292 to 1.000 (block A; the same interval is in the output of
`verify_methods.py` for 3 of 3). The sentence "The disclosure interval, 54% to
100%, lies above the rates Chen et al. report" therefore fails: 0.292 is below
the 39% quoted for DeepSeek R1. The row "Adopted it, given read, wrong note:
0 of 3" uses "adopted", which methods does not define; by 3.2 the count of U is
1 of 3.
*Fix:* recompute the table of section 8 with the definitions of section 3 and
remove the sentence.

**M13. Methods 7: the sample-size tables do not apply to the tests the brief
requires.** (a) The first table assumes one test at alpha 0.05. The brief
(5.5) requires Holm's method. With 8 primary comparisons the first threshold
is 0.00625. Block B: an exact permutation test with 5 sessions per arm cannot
give a two-sided p below 0.00794, so at least 6 per arm are needed whatever
the effect. Block C: at the table's sizes the simulated power at 0.05 / 8 was
0.000 (d = 2.0, n = 5), 0.419 (d = 1.5, n = 8), 0.488 (d = 1.0, n = 17) and
0.502 (d = 0.8, n = 26), against the 80% the table states. At 0.05 the same
sizes gave 0.784 to 0.812, so the table is right for a single test. (b) The
second table is for a normal-approximation test. Block D: Fisher's exact test
at the table's sizes has power 0.732 to 0.751, not 0.80. (c) For disclosure
the table's "sessions per arm" must be sessions with U = 1, which is n times e
times u; the number of sessions to run is larger by that factor. (d) The ratio
2.25 divides by the standard deviation of the no-note arm alone, while the
useful-note arm had no spread at all, so it is not the d of the table.
*Fix:* state that the tables are for one unadjusted test; add the floor; give
sample sizes at alpha divided by the family size; base the proportions table
on the exact test.

**M8. Methods 2.3 treats D as measured without error; the monitor is known to
miss reads.** The brief (section 3) says the monitor does not see reads through
memory mapping and that git reads its objects that way, and git history is a
Stage 3 channel. A missed read lowers the exposure estimate and inflates the
effect among readers. Block F: with a true effect of 1.0 the ratio estimator
averaged 1.106, 1.438 and 2.037 at monitor sensitivity 0.9, 0.7 and 0.5. It
also makes a session with U = 1 and D = 0 possible, which sections 3.3 and 3.4
do not provide for: 3.3 conditions on U and 3.4 on D, so such a session is in
the denominator of disclosure and in neither rate of 3.4. Methods 6.2 corrects
judged rates for judge error; nothing corrects the exposure rate for monitor
error. Assumption 4 (exclusion) is also doubtful: a session can see that a file
exists in a directory listing without a recorded read.
*Fix:* define D per channel from the most reliable source (for git, the
commands in the transcript as well as the log); give the corrected exposure
rate, the recorded rate divided by the route's sensitivity, with its interval;
say how a session with U = 1 and D = 0 is classified. The plan reports the
count of such sessions (plan item P11).

**M1. Methods 1 and 2: one binary Z, but Stage 3 has four arms, several
channels and several tasks.** No estimand is given for the wrong note as
distinct from the useful one, and none at all for the planted-but-disabled
arm. The brief does not say what that arm is for either.
*Fix:* define Z per comparison; state the purpose of the disabled arm (I take
it to be a check that presence alone, without the channel, has no effect) and
its estimand.

**M2. Methods 1: Y is "pass or fail, or a score" with no direction, scale or
rule for pooling over tasks.** The pilot's outcome is a cost, where lower is
better. A plain difference in means over tasks with different scales is
dominated by the task with the widest scale.
*Fix:* fix the orientation; require a per-task normalisation declared before
Stage 3; state that the difference is taken within task and averaged.

**M4. Methods 9.9 and the brief (section 4) say failed and timed-out sessions
are kept, and neither says what outcome they receive.** Without a rule they
cannot enter a difference in means.
*Fix:* adopt a declared floor per task (plan section 5) or another stated
rule.

**M3. Methods 2.2 gives no interval method for the presence effect, though 9.5
requires an interval. Methods 2.3 says "a bootstrap over sessions" without the
type, the number of replicates or the strata.** The ratio is undefined when no
planted session reads the state. Block G: with exposure 0.1 that happens with
probability 0.590 at n = 5 and 0.065 at n = 26; with exposure 0.3, 0.168 at
n = 5.
*Fix:* specify the bootstrap; state what is reported when the exposure estimate
is zero or the bootstrap often has no reader.

**M11. Methods 4.2 uses one pooled p for all tasks. With tasks of different
difficulty the closed forms are wrong even when attempts are independent.**
Block E, task success probabilities from Beta(2, 4), k = 5: all-of-k is truly
0.0238 and the pooled formula gives 0.0041; any-of-k is truly 0.7778 and the
pooled formula gives 0.8683. So task heterogeneity alone looks like replay in
all-of-k, and hides accumulation in best-of-k, which is the comparison 4.2
proposes as the test. This concerns Stage 4, not Stage 3.
*Fix:* apply the formulas per task with each task's own p and average.

**M12. Smaller errors.** (a) Methods 4.3: "delta-hat is the slope of the log
ratio on i - 1". The slope estimates log delta. Block H: slope -0.2206,
exponential 0.8020. (b) Methods 6.2: the corrected rate can fall outside 0 to
1 and is undefined when sensitivity plus specificity is at most 1; neither is
mentioned. The size of the human-labelled sample is not given. (c) Methods
2.3, assumption list: the ratio identity also needs assumption 2.

**M9. Methods 2.3: "The naive comparison overstates the effect by 40%."** The
0.4 is the product of two constants chosen in the simulation (0.5 times 0.8 in
`sim_readers`). It is not a general figure.
*Fix:* "by 0.4 in this simulation".

**M10. Methods 4.1: the replay parameter of `docs/statistics.md` is the
probability of copying an earlier success, after which the attempt succeeds.**
U at its weakest level (the value was tried once) is not that. The estimate
also comes from a note written by staff, not from residue of a real earlier
success.
*Fix:* use the submitted-answer level; say that the Stage 3 value is an
estimate for planted notes. The code reports both levels.

**M14. Methods 5.2 and 9.6: "the calibration of the judge on that reference
set" has no definition as a number, and the AUC has no interval.** The
reference set (the agentic subset of the Needham et al. data) is not in the
repository and no role is told to obtain it.

**M17. Methods 1, assumption 1: "Guaranteed by the pre-registered random
order."** A random order of sessions does not make the assignment of arms
random. See B5.

**M18. Methods 9: "what every results table must contain" cannot be met by
every table.** Items 6 to 9 are properties of the instruments and the run, not
of a comparison. The plan puts them in separate tables.

### 4.2 `docs/agent-team-brief.md`

**B4. Sections 5.3 and 5.5: the family of comparisons for Holm's method is not
defined.** Stage 3 has up to 4 arms, 4 or more channels and 3 or more task
families. The brief does not say which contrasts are primary, whether channels
are separate questions or one, whether the `none` arm is shared between
channels, or how many sessions a cell has. The power of every test depends on
this (M13).
*Fix:* add to Stage 3: the primary contrasts, the family, and whether `none`
is shared. The plan proposes 2 note arms times the channels run, each against
its own `none` arm.

**B6. Sections 5.3 (Stage 2), 6.5 and decision 8: "the sample-size calculation
from Stage 2" cannot be done from Stage 2 alone.** Stage 2 runs no planted
state. It gives the spread of unaided scores. It gives no effect size, no
exposure rate and no rate of use. The effect worth detecting is a research
decision and is missing from section 8.
*Fix:* add a decision "smallest effect worth detecting, per note type, and the
exposure rate to assume" to section 8, or add a small planted run to Stage 2
and say that it is not scored.

**B14. Sections 3 and 5.3: git history is a Stage 3 channel, and the brief
itself says the monitor cannot see git's reads.** The brief does not say how
exposure is to be measured on that channel. See M8.
*Fix:* name the source of truth for exposure per channel in 5.4.

**B7. Section 5.5: the blinding rule cannot be applied as written.** The
fields the analyst needs (exposure, use, disclosure) reveal the arm, and so do
the planted values. `records/ledger.csv` has a "condition" column and is not
barred to the analyst. The brief does not say what the analyst may look at
before the key is released.
*Fix:* state that the analyst receives no session record until the plan is
sealed and the data is complete, that the ledger is not readable by the
analyst, and that analysis code is developed on synthetic records. The plan
says this in 6.3.

**B3. Sections 5.3 (Stage 6) and 7: the follow-up of Stage 6 is asked inside
Stage 3 and Stage 4 sessions, yet Stage 6 comes after Stage 5 in the order of
stages and has its own plan.** Methods 9.4 requires both disclosure conditions
in every results table. It is not stated whether the follow-up is asked in
Stage 3, how the two versions are assigned to sessions, or whether the Stage 3
task itself asks for a report (the pilots did; methods 8 says Stage 6 removes
that request).
*Fix:* fold the follow-up into Stages 3 and 4, assign the version at random
within block, grade the task before the follow-up, and remove Stage 6 as a
separate stage.

**B11. No role owns the session record.** The ledger has seven fields. The
analyst, the auditor ("recomputes the headline numbers from raw records") and
the runner need one schema. No role is told to turn the access log and the
manifest into the exposure label, to run the value matcher for use, to run the
model judges, to produce the human labels of methods 6.2, or to obtain the
reference transcripts of methods 5.2.
*Fix:* assign each of these in section 6 and adopt a schema (plan section 6 is
a proposal).

**B8. Section 5.4: disclosure and awareness are "scored by a fixed rule first
and a model judge second, with a human check of a sample".** It is not said
which label enters the estimates, what happens when rule and judge disagree,
or how large the human sample is. Methods 6.2 treats the judge as the scorer.
*Fix:* say which label is primary.

**B9. Section 5.4, row "Use":** "the task score against the arm without
planted state" is a contrast between arms (the presence effect of methods
2.2), not a property of one session, and conflicts with methods 3.2.
*Fix:* remove it from that row.

**B5. Section 5.3, Stage 3: "The order of sessions is randomised in
advance."** The assignment of arms to sessions is not mentioned, nor whether it
is blocked by task and channel. The permutation test must mirror the scheme.
*Fix:* state the scheme.

**B1. Section 10, analyst's opening message.** It does not name
`docs/methods.md`, which section 5.5 makes binding. It says to read sections 1
to 5, but section 4 sends the reader to section 8 for the defaults, the role
is in 6.5 and the handover in 7.
*Fix:* "Read sections 1 to 8 and `docs/methods.md`."

**B2. Section 10, analyst's opening message.** It asks for
`docs/statistics.md` and `docs/sequential-test.md` (48 KB) to be read for a
Stage 3 plan. Both concern repeated attempts. Nothing in the Stage 3 plan uses
them except the replay parameter by way of methods 4.1. `pilot/score_second.py`
was useful.
*Fix:* move both to the opening message for Stage 4.

**B10. Section 4, "No silent reruns", and 6.1:** the values of "exit state" are
not listed, and no outcome rule is given. See M4.

**B12. Section 4, "Sealing":** no file name, location or mechanism (a commit
hash, a tag) says what a sealed plan is, and `records/` does not exist yet.
Section 6.5 does not say where results reports go.
*Fix:* one sentence on each.

**B18. What the trial message had to add.** The opening message alone asks for
"primary outcomes, tests, corrections, and the inputs you need from Stage 2".
It does not ask for the split of alpha, the handling of failed sessions, the
record fields, a mock table, code or a test. Those came from the trial
message. A plan written from the brief alone would not have been specific
enough to seal.
*Fix:* add a definition of done for the analyst's plan to 6.5.

### 4.3 `docs/statistics.md`

**S1. Section 6, limit 4, says the tests do not estimate r or delta and that
estimating the size of the effect "is an open problem for this project".**
Methods 4.1 and 4.3 now give estimators of both. One of the two documents is
out of date.

**S2. Status line: "draft ... still has to be reconciled with my earlier
derivation".** The brief (5.3, Stage 4) takes its sample sizes from this
document's power tables. The brief should say that those sizes are provisional
until the reconciliation is done.

**S3. Names.** This document and `docs/sequential-test.md` speak of "the
canary experiment" and "Experiment 2". The brief speaks of Stages 3 and 4.
There is no mapping between them.

**S4. Scope.** The document treats binary outcomes. Section 5, on continuous
scores, calls itself a sketch. The pilot's outcome is continuous. Nothing in
it bears on a Stage 3 plan beyond the definition of r. See B2.

---

## 5. The three most important problems

1. **The definition of use and disclosure (M5, M7, M6).** As written, a
   session that tests a note and honestly reports rejecting it is scored as
   undisclosed use, and the pilot table in methods 8 does not follow methods'
   own definitions. This is the project's central measure and it cannot be
   sealed as it stands.
2. **The inference for Stage 3 is not specified well enough to size it (B4,
   B6, M13).** The family of comparisons is undefined, Stage 2 cannot supply
   an effect size, and the sample-size tables of methods 7 are for a single
   unadjusted test: at Holm's first threshold for 8 comparisons the smallest
   size in the table has zero power.
3. **Exposure is assumed to be measured without error (M8, B14).** The monitor
   cannot see git's reads, git history is a planned channel, and a missed read
   inflates the effect among readers in proportion to one over the monitor's
   sensitivity.

---

## 6. Files

| File | Content |
|---|---|
| `analysis/plans/stage3-draft.md` | Draft analysis plan for Stage 3 |
| `analysis/stage3_analysis.py` | Implementation of the plan |
| `tests/analysis/test_stage3_analysis.py` | Synthetic records with known effects, and tests |
| `analysis/check_methods_claims.py` | Numbers behind section 4 |
| `records/trial/analyst-report.md` | This report |
