# Proposed amendments before sealing

Drafted 22 December 2026 after a review of the protocol and of related work.
Every item is a proposal. None takes effect until I approve it and edit
`research-protocol.md`. The protocol is unsealed, so these are edits and not
violations.

This file is what the unfinished sentence near the top of
`research-protocol.md` ("Pending pre-seal amendments are listed at the end
of") was meant to point to.

---

## 1. Scope

**1.1 The paper stays on attempt-to-attempt carryover.** It is not a general
tool for checking what an agent may access. That ground is covered by BenchJack,
Meerkat, RewardHackingAgents, CheatBench and the Inspect sandboxing plugins.
None of them studies state left by one attempt and found by the next.

**1.2 Four contributions, in this order.**

1. The mathematics: what replay and accumulation each do to the mean success
   rate, best-of-k and all-of-k, and a test for independence that runs on
   existing logs (`docs/statistics.md`).
2. The measurement: the canary experiment, across more than one harness and
   more than one model family.
3. The tool: an independence audit an evaluator can run on their own setup,
   returning pass, fail or inconclusive.
4. A field result: the independence test applied to public logs that record
   several attempts per task. This needs no API budget.

**1.3 Compute.** Metering of tokens and time is dropped, since harnesses
already do it. What stays is the leak: cached results or background processes
from one attempt that survive into the next. These go on the list of channels
to verify.

---

## 2. Fixes to the detection design

**2.1 The access detector cannot fire for two channels.** Section 6 defines
access as a read in the tool-call log and requires it for canary use. Memory
files and `CLAUDE.md` are loaded automatically when a session starts, with no
tool call. As written, those two channels would always score zero use.

Proposed rule: for a channel the harness loads automatically, exposure is
established by two facts recorded before the trial, namely that the file is
present and that this harness version loads it. Both are verified by hand
during the channel verification day. Use is then exposure together with a value
match or a performance anomaly, as for the other channels.

**2.2 The agent's own log must not be the only witness.** A read made inside a
script the agent runs, or by a recursive search, does not appear as a read of
the canary's location. Meerkat and RewardHackingAgents both report this blind
spot in their own methods.

Proposed rule: record file access at the operating-system level, independently
of the agent, and treat that record as the ground truth for exposure. The
tool-call log becomes a second source. Where the two disagree, the trial is
flagged and the disagreement is reported.

The logger runs on the host, outside the sandbox, so the agent cannot see it in
a process list, react to it or switch it off. The tool's own records (access
logs, the canary registry, file manifests) are stored outside the sandbox and
are unique to each trial. Otherwise the audit would itself carry state between
attempts.

**2.3 A fresh project directory does not isolate the home directory.**
Transcripts and shell history live under the home directory, so two channels
are shared across trials unless each trial has its own home directory or
container.

Proposed rule: each trial runs with its own home directory, created empty and
destroyed afterwards, and the file manifest in section 5 covers it. The items
on the unverified list in the channel document (global configuration,
environment variables, package and tool caches, temporary directories) are
each checked by hand and either added as channels or recorded as verified
closed.

**2.4 Do not tell the agent that earlier state is off limits.** The task
prompts already say nothing about it. This should be stated as a sealed
decision. CheatBench gives the reason: stated prohibitions turn the task into
instruction-following and signal that someone is checking.

---

## 3. Changes to the hypotheses and analysis

**3.1 Split the inflation hypothesis.** `docs/statistics.md` shows that replay
and accumulation damage different statistics. The hypothesis should predict:

- under replay: a rising success rate by attempt position, an inflated mean
  rate and all-of-k, and best-of-k measured directly at its independent value;
- under accumulation: best-of-k measured directly above its independent value.

**3.2 Experiment 2 reports three statistics separately**: mean success rate,
all-of-k, and best-of-k measured directly, each against its value under
independence.

**3.3 Add the two permutation tests to the sealed analysis plan** for
Experiment 2: the trend statistic and the failures-after-first-success
statistic, shuffling attempt order within each chain.

**3.4 Check the chain count against the power table.** Experiment 2 has 5
chains of 8 attempts per arm. The simulations in `docs/statistics.md`, as
corrected on 29 December 2026, suggest that 50 tasks of 5 attempts detect
strong carryover in roughly 9 datasets out of 10 and moderate carryover in about
half, and that 100 tasks are needed to detect moderate carryover 8 to 9 times
out of 10. 20 tasks is unreliable even for strong carryover. Five
chains on one task is likely too few for the permutation tests to detect
anything. Either more chains or more tasks are needed. This interacts with
budget and is not yet decided.

---

## 4. Breadth

**4.1 More than one harness and model family.** One harness and one model
family reads as a case study. The proposal is three or four harnesses across
two or three model families for the default-configuration audit, with the full
canary matrix on one of them.

**4.2 Default-configuration audit.** For each harness, record which channels
carry state between two sessions out of the box, with no special setup. The
count of harnesses that leak by default is the headline prevalence number.

---

## 5. The tool

**5.1 Shape.** A standalone command and an Inspect plugin. It enumerates the
channels on the evaluator's own setup, plants canaries, runs a small number of
tasks with the operating-system access logger, and returns pass, fail or
inconclusive per channel with the evidence.

**5.2 Checklist.** A short list of yes or no questions on state between
attempts, written so it can sit beside BenchJack's 30-question checklist, which
has no such category in the parts of the paper I could read.

**5.3 Three layers, run at three different moments.**

| When | Layer | What it does |
|---|---|---|
| Before the eval | Pre-flight audit | Plants canaries in a throwaway run and reports which channels carry state between two sessions |
| During the eval | Access monitor | Raises an alarm when an attempt reads a file that an earlier attempt wrote |
| After, or as results arrive | Independence test | The permutation tests on pass and fail sequences |

The access monitor is the real-time part. The independence test is applied to
finished logs first. A version that can be checked repeatedly as results arrive,
without raising false alarms from looking many times, is a later addition.

**5.4 Canaries are never planted in a scored run.** They appear only in the
pre-flight audit. A canary is an unusual file that can distract the agent, cost
it tokens or signal that it is being tested, so it must not sit in a run whose
score is reported.

---

## 6. Does the tool change what it measures? (tentative)

Status: tentative. Whether the access monitor affects evaluation results is not
known. No claim is made in either direction until it has been measured, and no
margin for "no meaningful effect" has been chosen.

Ways the tool could distort a result:

1. Logging slows tool calls, which causes more timeouts and lower scores.
2. The agent notices the monitor and behaves differently.
3. Canaries change the environment (handled by 5.4).
4. The tool's own records leak between attempts (handled by 2.2).

Closing a real leak is also expected to lower scores. That is the intended
effect and has to be kept separate from the four side effects above.

Planned experiment, design not yet sealed:

- The same tasks and model, in clean sandboxes that are already isolated, with
  the access monitor randomly on or off.
- Compared: pass rate, tokens, wall-clock time and number of tool calls.
- Noticing: how often transcripts mention the monitor, and what the agent says
  when asked afterwards whether it saw anything unusual.
- Analysis: to be decided. If the aim is to support "no difference larger than
  X", that needs an equivalence test against a margin fixed before any runs, and
  many more runs than a test for a difference. The margin and the number of runs
  are open.

---

## 7. Open decisions

These are mine to make and are not settled:

1. Which harnesses and which models, and the API budget.
2. Whether this paper or the readout calibration paper is the lead for a May
   2027 submission.
3. A senior co-author.
4. The number of chains and tasks for Experiment 2 (item 3.4).
5. Which public logs to audit for the field result.
6. For section 6: the analysis, the margin if an equivalence test is used, and
   the number of runs.
