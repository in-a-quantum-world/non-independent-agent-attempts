# A sequential version of the independence test

Status: draft, 29 December 2026. Not sealed.

This document answers item 5.3 of `docs/protocol-amendments.md`: a version of
the independence test of `docs/statistics.md` section 6 that can be checked
after every new result without raising false alarms from looking many times.

The code is `analysis/sequential_test.py`. Every number in section 8 comes from
`analysis/simulate_sequential_test.py` (seed 20261229). The tests are in
`tests/analysis/`.

---

## 1. Summary

- The test keeps two running evidence values, both starting at 1. One is
  updated at every result and is built from the rank of each attempt among the
  earlier attempts on the same task. The other is updated each time a task
  reaches its planned number of attempts and is built from the two statistics
  of `docs/statistics.md`. An alarm is raised the first time either value
  reaches its threshold. With $\alpha = 0.05$ and the default equal split, both
  thresholds are 40.
- Guarantee (proved in section 5): if the attempts on each task are
  exchangeable, the planned numbers of attempts were fixed in advance, and the
  order in which results are given to the test does not depend on the
  outcomes, then the probability that an alarm is ever raised is at most
  $\alpha$, however long monitoring continues and whatever the task
  difficulties are.
- In simulation the probability of ever alarming under the null was between
  0.011 and 0.029 for the combined test. Re-running the fixed-sample
  permutation tests after every result with no correction gave 0.17 to 0.40.
- The price is power. With 50 tasks of 5 attempts the sequential test detected
  replay with $r = 0.3$ in 29% of datasets, where the fixed-sample tests
  detect it in 50% to 60%. In these simulations the sequential test needed
  about twice as many tasks as the fixed-sample test for similar power.
- Early stopping depends on how results arrive. In the cells where power was
  above 0.9, the median alarm came after 16% to 44% of the results when tasks
  finish one after another, and after 51% to 87% of the results when results
  arrive round-robin (attempt 1 of every task, then attempt 2 of every task).
- For a finished log, use the fixed-sample test. Use the sequential test only
  when the decision to look, stop or intervene will be taken while results
  are still arriving.

---

## 2. Routes considered

**Group-sequential designs with alpha spending.** The classical approach fixes
a function that says how much of $\alpha$ may be spent by each look and
computes a rejection boundary for each look from it (Lan and DeMets 1983). The
boundaries in that paper are computed from the joint distribution of the
statistic at the successive looks, which is taken to be that of a Brownian
motion. Here that joint distribution is not available. The permutation
distribution at a look is conditional on each task's pass count so far. With
one new result per task between looks, the results up to the previous look and
the pass counts at the current look determine the new outcomes completely, so
there is nothing left to permute:
the joint null distribution of successive looks depends on the unknown task
difficulties. What remains valid is a union bound: run the exact permutation
test at $K$ pre-specified looks, each at level $\alpha / K$. That works for a
few planned looks, and I include it in the simulation as a comparison. It does
not allow a look after every result for an open-ended run, because $\alpha / K$
shrinks to nothing.

**An e-process in the data filtration.** Ramdas, Ruf, Larsson and Koolen (2021)
show that for binary sequences every nonnegative supermartingale under
exchangeability, with respect to the filtration of the data, is nonincreasing.
Betting on the next outcome given the task's counts so far can therefore never
accumulate evidence, whatever the strategy. They give instead an e-process: a
mixture likelihood under a Markov alternative divided by the maximised
Bernoulli likelihood. It is designed for one long sequence, and its null is
infinite exchangeable sequences. In this project each task is a separate short
sequence with its own unknown difficulty. Dividing by the maximised likelihood
charges each task for its own nuisance parameter, and five attempts do not
carry enough information to pay for it. I checked this by simulation
(section 8.5): the product over 50 tasks never reached the threshold, under
any scenario.

**Test martingales in a smaller filtration.** Vovk (2020) feeds conformal
p-values, with random tie-breaking, into a betting strategy. Under
exchangeability the p-values are independent and uniform (his Proposition 3.1,
and Remark 3.2 for a finite exchangeable sequence), so the product of betting
factors is a martingale in the filtration of the p-values, and Ville's
inequality bounds the probability of ever reaching $1/\alpha$ by $\alpha$. The
bettor sees the p-values and not the raw outcomes, which is how this route
avoids the impossibility result above. For pass/fail data the conformal
p-value of attempt $i$ is, up to rescaling, its rank among the first $i$
attempts with ties broken at random. Fedorova, Gammerman, Nouretdinov and Vovk
(2012) estimate the betting function from the earlier p-values. Ramdas,
Grünwald, Vovk and Shafer (2022) survey both routes and note that in the binary
case the conformal route is less powerful than the e-process for a single long
sequence. Saha and Ramdas (2023) use another smaller filtration, in which
observations are revealed in pairs and the bet is on the order within a pair.
I have read only the abstract of that paper.

**Choice.** I use the smaller-filtration idea twice, at two granularities.

1. Revealing only the ranks gives a process that moves at every result. It is
   the conformal test martingale for pass/fail data. The bettor does not know
   how many passes a task has, so it bets blindly on tasks that turn out to be
   all-pass or all-fail, and this costs power.
2. Revealing a task only when it is complete (the idea of Saha and Ramdas
   taken from pairs to whole tasks) allows a bet on the arrangement of the
   outcomes given the pass count. This is the permutation test of
   `docs/statistics.md` in multiplicative form. It uses all the information
   in the task, but it says nothing until a task is complete.

The betting strategies are fixed mixtures over a few tilt parameters, aimed at
the two alternatives of `docs/statistics.md`. I chose fixed mixtures over
plug-in estimates because a run has only 100 to 500 results and I expected the
cost of learning a betting function from so few to be large next to the
threshold $\log 40 \approx 3.7$. I did not test a plug-in strategy.

---

## 3. The null hypothesis and the assumptions

**Data.** Tasks $t = 1, 2, \dots$. Task $t$ has a planned number of attempts
$n_t$, fixed before the run. $X_{t,i} \in \{0, 1\}$ is the outcome of attempt
$i$ on task $t$, where $i$ is the order in which the attempts were started.

**Null hypothesis $H_0$.** The joint distribution of all outcomes does not
change when the attempts of each task are reordered, separately for each task.
This is the null of the permutation test in `docs/statistics.md`. It contains:

- independent attempts with a task-specific success probability, with the
  probabilities fixed or random and arbitrarily dependent across tasks;
- attempts that are dependent in a symmetric way, for example through a hidden
  task-level variable that affects all of them alike.

**What $H_0$ is not.** It is not independence. An answer file shipped with the
task, or any leak that is present from the first attempt, affects every
attempt alike and is inside $H_0$. Rejecting $H_0$ rejects independence, but
not rejecting it does not establish independence. $H_0$ is also not specific
to carryover: any change in the success probability with attempt position
violates it (section 7).

**Assumption A1 (plan).** The numbers $n_t$ do not depend on the outcomes.

**Assumption A2 (order of processing).** The order in which results are given
to the test is independent of the outcomes and of the tie-breaking variables,
and within a task it is the attempt order $1, 2, \dots$. A fixed order is the
simplest case. Any interleaving of tasks is allowed.

**Assumption A3 (tie-breaking).** The tie-breaking variables are independent
uniform random numbers, independent of the outcomes, drawn once.

---

## 4. Construction

### 4.1 Sequential ranks

When attempt $i$ of a task arrives, with outcome $x_i$ after $s_{i-1}$ passes
in the first $i - 1$ attempts, its rank among the first $i$ attempts is

$$R_i = 1 + (1 - x_i)\, s_{i-1} + J_i ,$$

where $J_i$ is uniform on $\{0, \dots, m_i\}$ and $m_i$ is the number of
earlier attempts on the task with the same outcome as $x_i$. Passes rank ahead
of fails. A pass after several fails gets rank 1. A fail after several passes
gets a rank near $i$. Both carryover models make later attempts more likely to
pass than earlier ones on the same task, so both push ranks down.

### 4.2 Rank process (every result)

For a tilt $\theta > 0$ let $\pi_{\theta,i}(k) \propto e^{-\theta k}$ on
$k = 1, \dots, i$. Each result multiplies the wealth of bettor $\theta$ by
$i\,\pi_{\theta,i}(R_i)$. The rank process is the average over a fixed set
$\Theta$:

$$A_k = \frac{1}{\lvert \Theta \rvert} \sum_{\theta \in \Theta} \; \prod_{j \le k} i_j \, \pi_{\theta, i_j}\!\left(R_{t_j, i_j}\right),$$

where $(t_j, i_j)$ is the $j$-th result processed. The first attempt of a task
always has rank 1 and factor 1. Default $\Theta = \{0.1, 0.2, 0.4\}$.

### 4.3 Block process (every completed task)

For a completed task with outcomes $x = (x_1, \dots, x_n)$ and $c$ passes, let
$S(x) = \sum_i \left(i - \tfrac{n+1}{2}\right) x_i$ and $F(x)$ be the number of
fails after the first pass, as in `docs/statistics.md`. Define

$$e_\lambda(x) = \frac{e^{\lambda S(x)}}{\operatorname{mean}_{y} e^{\lambda S(y)}}, \qquad
e'_\mu(x) = \frac{e^{-\mu F(x)}}{\operatorname{mean}_{y} e^{-\mu F(y)}},$$

where the means run over all $\binom{n}{c}$ arrangements $y$ of $c$ passes in
$n$ attempts. The means are computed exactly: the first is an elementary
symmetric polynomial, and the second is a sum over the position of the first
pass. A task with all passes or all fails has only one arrangement, so its
factor is exactly 1. The block process is

$$B_k = \frac{1}{\lvert \Lambda \rvert + \lvert M \rvert} \left( \sum_{\lambda \in \Lambda} \prod_{t \in C_k} e_\lambda(X_t) + \sum_{\mu \in M} \prod_{t \in C_k} e'_\mu(X_t) \right),$$

where $C_k$ is the set of tasks that have reached $n_t$ results among the
first $k$ results. Defaults $\Lambda = \{0.15, 0.3, 0.6\}$ and
$M = \{0.2, 0.4, 0.8\}$.

### 4.4 Alarm rule and p-value

Choose a share $w \in [0, 1]$ for the rank process (default $1/2$). The alarm
is raised at the first $k$ with

$$A_k \ge \frac{1}{w\,\alpha} \quad \text{or} \quad B_k \ge \frac{1}{(1 - w)\,\alpha} .$$

Equivalently, with $p_k = \min\left(1,\; 1 / \max\left(w \max_{j \le k} A_j,\; (1 - w) \max_{j \le k} B_j\right)\right)$,
the alarm is raised when $p_k \le \alpha$. The value $p_k$ is reported as an
anytime-valid p-value.

### 4.5 How the tilts were chosen

I looked at the distribution of ranks under the two models of
`docs/statistics.md` in one exploratory run with a different seed. Under both,
the probability of rank $k$ at a given position falls roughly geometrically in
$k$, with a rate between 0.1 and 0.3 per rank. That gave the family and the
grid for $\Theta$. The grids for $\Lambda$ and $M$ were set once, before the
exploratory run, and none of the grids was changed afterwards. These choices
affect power only. Section 5 holds for any grids fixed before the data.

---

## 5. The guarantee

**Theorem.** Under $H_0$, A1, A2 and A3,

$$P\left(\text{the alarm is ever raised}\right) \le \alpha .$$

More generally $P(\exists k : p_k \le a) \le a$ for every $a \in (0, 1)$. The
number of tasks and the length of monitoring need not be fixed in advance.

**Lemma 1.** Under $H_0$, conditionally on the pass counts
$c = (c_t)_t$ of all tasks, the arrangements of the tasks are independent, and
the arrangement of task $t$ is uniform over the $\binom{n_t}{c_t}$
arrangements of $c_t$ passes in $n_t$ attempts.

Proof. The within-task reorderings form a finite group acting on the array of
outcomes (for finitely many tasks; for infinitely many, apply the argument to
each finite subset). Its orbits are the sets of arrays with a given vector of
pass counts. A distribution that is invariant under the group gives the same
probability to every point of an orbit, so conditionally on the orbit it is
uniform on the orbit. The orbit is a product over tasks of the sets of
arrangements, and a uniform distribution on a product set is a product of
uniform distributions.

**Lemma 2.** Under $H_0$ and A3, the ranks $R_{t,i}$ of all tasks and all
positions are mutually independent, $R_{t,i}$ is uniform on $\{1, \dots, i\}$,
and the ranks are jointly independent of the pass counts.

Proof. Fix a task with $n$ attempts and condition on its pass count $c$. A
pair (arrangement $x$, tie-break choices $J_1, \dots, J_n$) has probability
$\binom{n}{c}^{-1} \cdot \left(c!\,(n - c)!\right)^{-1} = 1/n!$, because by
Lemma 1 the arrangement is uniform, and for every arrangement the numbers of
possible values of the $J_i$ multiply to $c!\,(n - c)!$ (the passes contribute
$1 \cdot 2 \cdots c$ and the fails $1 \cdot 2 \cdots (n - c)$). The map from
such a pair to $(R_1, \dots, R_n)$ is one-to-one: the last attempt is a pass
exactly when $R_n \le c$, which gives $x_n$ and then $J_n$, and the same
argument applied to the first $n - 1$ attempts with $c - x_n$ passes gives the
rest. The target set $\{1\} \times \{1, 2\} \times \cdots \times \{1, \dots, n\}$
also has $n!$ elements. So conditionally on $c$ the vector of ranks is uniform
on that product set, which means the ranks are independent and uniform. This
conditional distribution does not depend on $c$, so the ranks are independent
of the count. Across tasks, the arrangements are conditionally independent by
Lemma 1 and the tie-break variables are independent, so the rank vectors of
different tasks are conditionally independent given all counts, with a
distribution that does not depend on the counts. Hence all ranks are mutually
independent and independent of the counts. `tests/analysis` checks the
one-task statement by complete enumeration for $n = 4$.

**Lemma 3.** Under $H_0$ and A1 to A3, $A_k$ is a nonnegative martingale with
$A_0 = 1$, with respect to the filtration generated by the processing order
and the ranks of the first $k$ results.

Proof. Condition on the processing order, which by A2 is independent of the
ranks. For each $\theta$ the factors $i\,\pi_{\theta,i}(R)$ are then
independent across results by Lemma 2, nonnegative, and have mean
$\sum_{r=1}^{i} \tfrac{1}{i} \cdot i\,\pi_{\theta,i}(r) = 1$. A product of
independent mean-one factors is a martingale, and an average of martingales
with respect to the same filtration is a martingale.

**Lemma 4.** Under $H_0$, A1 and A2, $B_k$ is a nonnegative martingale with
$B_0 = 1$, with respect to the filtration generated by the processing order,
the pass counts of all tasks, and the arrangements of the tasks completed
among the first $k$ results.

Proof. Condition on the processing order. $B$ changes only when a task
completes. By Lemma 1 the arrangement of that task, given all pass counts and
the arrangements of the other tasks, is uniform over the arrangements with
its pass count, and each of $e_\lambda$ and $e'_\mu$ has mean exactly 1 over
those arrangements by construction. So each term of the average is a
martingale.

**Proof of the theorem.** Ville's inequality says that a nonnegative
martingale that starts at 1 ever reaches $u \ge 1$ with probability at most
$1/u$ (stated in Vovk 2020, section 3, and in Ramdas et al. 2022,
section 2.5). Applied to $A$ with $u = 1/(wa)$ and to $B$ with
$u = 1/((1 - w)a)$, and added, the probability that either threshold is ever
reached is at most $wa + (1 - w)a = a$.

**Remarks.**

1. *Any stopping rule.* The bound is on the event that a threshold is ever
   reached. So the probability of a false alarm by the time monitoring stops
   is at most $\alpha$ whatever rule decides when to stop, including rules
   that look at the raw outcomes.
2. *Evidence values.* For a fixed $k$, $A_k$ and $B_k$ each have mean 1 under
   the null. The stronger statement that the mean is at most 1 at a
   data-dependent time holds for times determined by the process's own
   filtration. For $A$ that is the ranks, not the raw outcomes.
3. *The two processes are not averaged.* They are martingales with respect to
   different filtrations, and I have no proof that their average stays below
   $1/\alpha$ with probability $1 - \alpha$. The union bound needs no such
   proof. It costs a factor of 2 in each threshold.
4. *A weaker order condition for the block process.* Lemma 4 only needs the
   order in which tasks complete to be conditionally independent of the
   arrangements given the pass counts. That holds, for example, when the
   attempts of a task run one after another, the duration of an attempt may
   depend on its outcome, and the (outcome, duration) pairs of a task are
   exchangeable: the time at which the task completes is then a symmetric
   function of the pairs.
5. *No such result for the rank process.* If the processing order depends on
   the outcomes, the ranks need not be uniform given the past, and I have no
   proof. An order chosen by someone who sees the outcomes can raise the false
   alarm rate, by processing favourable results first. In the one realistic
   case I simulated (results fed in finishing order, with durations that
   depend on the outcome) the rate did not rise (section 8.4, rows b).
   `RoundRobinBuffer` in the module restores A2 by releasing results in a
   fixed order.

---

## 6. Practical cases

**Interleaved arrival.** Allowed. A2 asks only that the interleaving is not
chosen in the light of the outcomes.

**Unequal numbers of attempts.** Allowed. Pass a dictionary of planned
numbers. Nothing in section 5 uses equal $n_t$.

**Tasks with all passes or all fails so far.** The block process multiplies by
exactly 1 for a completed task of this kind. The rank process cannot tell that
a task is uninformative: its ranks there are pure tie-breaking noise with mean
factor 1. This keeps the test valid and costs power. With difficulties from
Beta(2, 4) and 5 attempts, the probability that a task fails all 5 is
$B(2, 9)/B(2, 4) = 2/9$ under independence.

**Attempts run in parallel on the same task.** Number the attempts by start
time, or by an index assigned before they start. Under $H_0$ any numbering
that does not depend on the outcomes is valid. Attempts that overlap in time
cannot inherit from each other, so the test loses power, as limit 3 in
`docs/statistics.md` says. Do not number attempts by finishing time. If fails
finish sooner than passes, that numbering puts fails first and the test
raises an alarm with no carryover at all (section 8.4, rows c).

**Results beyond the plan.** `SequentialTest.update` ignores results beyond
$n_t$ and counts them. This is the truncation rule of `fieldaudit/RESULTS.md`
section 5.

**Random tie-breaking.** The rank process depends on the seed. Fix the seed
before the run. Running several seeds and reporting the one that alarms is
not valid. The block process uses no randomness.

---

## 7. What breaks validity

| Situation | Effect | Evidence |
|---|---|---|
| Attempts stop at the first pass (retry until success) | Invalid. The last attempt of a stopped task is a pass by construction, which is the pattern the test looks for. Truncating to a planned number does not help, because the sequences are cut short of it. | Section 8.4 row a: alarm rate 0.62 with independent attempts |
| Extra attempts scheduled after failures | Invalid if the extra attempts are used. Valid if only the first $n_t$ planned attempts are used and those were run whatever their outcomes. | `fieldaudit/RESULTS.md` section 5. The class ignores results beyond the plan. |
| Failed or errored attempts removed and replaced | Invalid. The recorded order is no longer the order of the design. | Same mechanism as row a. Not simulated. |
| Attempt numbers assigned by finishing time, with duration related to outcome | Invalid in one direction (fails finish sooner), conservative in the other. | Section 8.4 rows c: 0.70 and 0.0008 |
| Attempt numbers that carry no time order and are unrelated to outcomes | Valid. No power: a real carryover effect is not detected. | Section 8.4 row f: 0.019 under replay with $r = 0.6$ |
| Results given to the test in an order that depends on outcomes | Block process: valid under remark 4. Rank process: not proved. | Section 8.4 rows b: no increase seen. Use `RoundRobinBuffer` to be safe. |
| A change over time that is not carryover and falls inside tasks (model update, infrastructure drift, rate limits) | The test stays valid as a test of exchangeability and it does reject. The rejection loses its interpretation: it is not evidence of carryover. | Section 8.4 row d: 0.58 |
| The same kind of change falling between tasks, with each task's attempts on one side | Valid. The attempts within each task are still exchangeable and the test does not react. | Section 8.4 row e: 0.020 |
| A leak present from the first attempt | Inside the null. Not detected. | `docs/statistics.md` section 6, limit 2 |
| Performance that gets worse with attempts | Outside the null, but the test is one-sided and does not detect it. | Not simulated |
| Choosing tilts, share or seed after seeing results, or restarting the monitor | Invalid. | By the argument of section 5: the guarantee is for one process fixed in advance. |
| Running the fixed-sample test at level $\alpha$ at the end in addition | The total false alarm probability can reach $2\alpha$. Split $\alpha$ between the two in advance. | Union bound |

---

## 8. Simulation

Settings as in `analysis/verify_statistics.py`: task success probabilities
from Beta(2, 4); replay with $r = 0.3$ and $0.6$; accumulation with
$\delta = 0.9$ and $0.8$; 20, 50 and 100 tasks with 5 attempts, and 50 tasks
with 8 attempts. $\alpha = 0.05$ throughout. Standard errors are in
parentheses.

Two arrival orders: *round-robin* (attempt 1 of every task, then attempt 2 of
every task, and so on) and *task by task* (all attempts of one task, then all
attempts of the next).

"Combined" is the test as shipped: both processes, threshold 40 each. "Rank
alone" and "block alone" give all of $\alpha$ to one process, threshold 20.

### 8.1 Probability of ever raising an alarm under the null

Checked after every result. Sequential test: 100,000 datasets per cell.
Naive: the two fixed-sample permutation tests of `docs/statistics.md` re-run
after every result on the data so far, rejecting the first time a p-value is
at or below 0.05; 2,000 datasets per cell, 499 shuffles per look.

| Tasks, attempts | Arrival | Sequential, combined | Rank process alone | Block process alone | Naive: trend | Naive: after first success | Naive: either |
|---|---|---|---|---|---|---|---|
| 20, 5 | round-robin | 0.0118 (0.0003) | 0.0178 (0.0004) | 0.0126 (0.0004) | 0.200 (0.009) | 0.173 (0.008) | 0.221 (0.009) |
| 20, 5 | task by task | 0.0114 (0.0003) | 0.0179 (0.0004) | 0.0125 (0.0004) | 0.180 (0.009) | 0.172 (0.008) | 0.214 (0.009) |
| 50, 5 | round-robin | 0.0210 (0.0005) | 0.0271 (0.0005) | 0.0214 (0.0005) | 0.276 (0.010) | 0.240 (0.010) | 0.297 (0.010) |
| 50, 5 | task by task | 0.0199 (0.0004) | 0.0275 (0.0005) | 0.0213 (0.0005) | 0.239 (0.010) | 0.238 (0.010) | 0.295 (0.010) |
| 100, 5 | round-robin | 0.0276 (0.0005) | 0.0340 (0.0006) | 0.0276 (0.0005) | 0.331 (0.011) | 0.299 (0.010) | 0.365 (0.011) |
| 100, 5 | task by task | 0.0257 (0.0005) | 0.0343 (0.0006) | 0.0280 (0.0005) | 0.288 (0.010) | 0.275 (0.010) | 0.351 (0.011) |
| 50, 8 | round-robin | 0.0294 (0.0005) | 0.0392 (0.0006) | 0.0254 (0.0005) | 0.361 (0.011) | 0.300 (0.010) | 0.397 (0.011) |
| 50, 8 | task by task | 0.0259 (0.0005) | 0.0364 (0.0006) | 0.0252 (0.0005) | 0.303 (0.010) | 0.293 (0.010) | 0.385 (0.011) |

All sequential rates are below 0.05, as the theorem requires. They are well
below it mainly because these runs are finite, while the bound covers
monitoring without end. The naive procedure raises a false alarm in 17% to 40% of
runs, and more often the longer the run.

### 8.2 Power by the end of the data

Sequential test: 20,000 datasets per cell, alarm raised at any point up to the
last result. Fixed-sample tests: the column "docs" repeats the table in
`docs/statistics.md` (200 datasets per cell, standard error up to 0.035). The
column "rerun" is the same test on 2,000 new datasets per cell with 499
shuffles. "Either at $\alpha/2$" rejects if either statistic has a p-value at
or below 0.025. It is the fair comparison for the combined sequential test,
which is one test at level 0.05 that uses both statistics, whereas the two
fixed-sample columns are two separate tests at 0.05 each.

| Tasks, attempts | Scenario | Fixed, docs: trend | Fixed, docs: after first | Fixed, rerun: trend | Fixed, rerun: after first | Fixed, rerun: either at $\alpha/2$ | Sequential, round-robin | Sequential, task by task |
|---|---|---|---|---|---|---|---|---|
| 20, 5 | independent | 0.055 | 0.055 | 0.041 (0.004) | 0.036 (0.004) | 0.025 (0.003) | 0.0117 (0.0008) | 0.0112 (0.0007) |
| 20, 5 | replay, $r = 0.3$ | 0.240 | 0.305 | 0.244 (0.010) | 0.303 (0.010) | 0.230 (0.009) | 0.0943 (0.0021) | 0.0874 (0.0020) |
| 20, 5 | replay, $r = 0.6$ | 0.735 | 0.845 | 0.725 (0.010) | 0.819 (0.009) | 0.755 (0.010) | 0.4267 (0.0035) | 0.4184 (0.0035) |
| 20, 5 | accumulation, $\delta = 0.9$ | 0.515 | 0.420 | 0.471 (0.011) | 0.402 (0.011) | 0.390 (0.011) | 0.1900 (0.0028) | 0.1860 (0.0028) |
| 20, 5 | accumulation, $\delta = 0.8$ | 0.900 | 0.780 | 0.885 (0.007) | 0.793 (0.009) | 0.837 (0.008) | 0.5843 (0.0035) | 0.5800 (0.0035) |
| 50, 5 | independent | 0.045 | 0.055 | 0.044 (0.005) | 0.041 (0.004) | 0.030 (0.004) | 0.0199 (0.0010) | 0.0199 (0.0010) |
| 50, 5 | replay, $r = 0.3$ | 0.500 | 0.545 | 0.498 (0.011) | 0.600 (0.011) | 0.519 (0.011) | 0.2861 (0.0032) | 0.2723 (0.0031) |
| 50, 5 | replay, $r = 0.6$ | 0.945 | 0.995 | 0.964 (0.004) | 0.999 (0.001) | 0.992 (0.002) | 0.9262 (0.0018) | 0.9213 (0.0019) |
| 50, 5 | accumulation, $\delta = 0.9$ | 0.840 | 0.775 | 0.842 (0.008) | 0.772 (0.009) | 0.784 (0.009) | 0.5412 (0.0035) | 0.5292 (0.0035) |
| 50, 5 | accumulation, $\delta = 0.8$ | 1.000 | 0.990 | 0.998 (0.001) | 0.994 (0.002) | 0.997 (0.001) | 0.9695 (0.0012) | 0.9682 (0.0012) |
| 100, 5 | independent | 0.055 | 0.040 | 0.049 (0.005) | 0.043 (0.005) | 0.036 (0.004) | 0.0279 (0.0012) | 0.0244 (0.0011) |
| 100, 5 | replay, $r = 0.3$ | 0.770 | 0.900 | 0.734 (0.010) | 0.862 (0.008) | 0.812 (0.009) | 0.5838 (0.0035) | 0.5669 (0.0035) |
| 100, 5 | replay, $r = 0.6$ | 1.000 | 1.000 | 1.000 (0.000) | 1.000 (0.000) | 1.000 (0.000) | 0.9990 (0.0002) | 0.9989 (0.0002) |
| 100, 5 | accumulation, $\delta = 0.9$ | 0.995 | 0.975 | 0.985 (0.003) | 0.968 (0.004) | 0.976 (0.003) | 0.8803 (0.0023) | 0.8687 (0.0024) |
| 100, 5 | accumulation, $\delta = 0.8$ | 1.000 | 1.000 | 1.000 (0.000) | 1.000 (0.000) | 1.000 (0.000) | 0.9999 (0.0001) | 0.9999 (0.0001) |
| 50, 8 | independent | 0.050 | 0.050 | 0.051 (0.005) | 0.047 (0.005) | 0.041 (0.004) | 0.0285 (0.0012) | 0.0248 (0.0011) |
| 50, 8 | replay, $r = 0.3$ | 0.680 | 0.910 | 0.689 (0.010) | 0.894 (0.007) | 0.830 (0.008) | 0.5960 (0.0035) | 0.5745 (0.0035) |
| 50, 8 | replay, $r = 0.6$ | 1.000 | 1.000 | 0.996 (0.001) | 1.000 (0.000) | 1.000 (0.000) | 0.9983 (0.0003) | 0.9980 (0.0003) |
| 50, 8 | accumulation, $\delta = 0.9$ | 1.000 | 0.980 | 0.999 (0.001) | 0.982 (0.003) | 0.999 (0.001) | 0.9747 (0.0011) | 0.9738 (0.0011) |
| 50, 8 | accumulation, $\delta = 0.8$ | 1.000 | 1.000 | 1.000 (0.000) | 1.000 (0.000) | 1.000 (0.000) | 1.0000 (0.0000) | 1.0000 (0.0000) |

The two processes separately, and a group-sequential comparison. The
group-sequential test runs each permutation test at the end of rounds
$2, \dots, n$ under round-robin arrival, each look at level
$0.05 / (n - 1)$; 2,000 datasets per cell, 499 shuffles. Its two columns are
two separate tests at 0.05 each.

| Tasks, attempts | Scenario | Rank alone, round-robin | Rank alone, task by task | Block alone, round-robin | Block alone, task by task | Group-sequential: trend | Group-sequential: after first |
|---|---|---|---|---|---|---|---|
| 20, 5 | independent | 0.0192 (0.0010) | 0.0182 (0.0009) | 0.0132 (0.0008) | 0.0133 (0.0008) | 0.021 (0.003) | 0.020 (0.003) |
| 20, 5 | replay, $r = 0.3$ | 0.0741 (0.0019) | 0.0718 (0.0018) | 0.1241 (0.0023) | 0.1212 (0.0023) | 0.162 (0.008) | 0.175 (0.009) |
| 20, 5 | replay, $r = 0.6$ | 0.2235 (0.0029) | 0.2126 (0.0029) | 0.5221 (0.0035) | 0.5262 (0.0035) | 0.582 (0.011) | 0.672 (0.010) |
| 20, 5 | accumulation, $\delta = 0.9$ | 0.1489 (0.0025) | 0.1475 (0.0025) | 0.2354 (0.0030) | 0.2363 (0.0030) | 0.300 (0.010) | 0.241 (0.010) |
| 20, 5 | accumulation, $\delta = 0.8$ | 0.4308 (0.0035) | 0.4194 (0.0035) | 0.6593 (0.0034) | 0.6524 (0.0034) | 0.756 (0.010) | 0.621 (0.011) |
| 50, 5 | independent | 0.0271 (0.0011) | 0.0291 (0.0012) | 0.0217 (0.0010) | 0.0205 (0.0010) | 0.030 (0.004) | 0.030 (0.004) |
| 50, 5 | replay, $r = 0.3$ | 0.1709 (0.0027) | 0.1484 (0.0025) | 0.3462 (0.0034) | 0.3444 (0.0034) | 0.359 (0.011) | 0.426 (0.011) |
| 50, 5 | replay, $r = 0.6$ | 0.5292 (0.0035) | 0.4930 (0.0035) | 0.9517 (0.0015) | 0.9519 (0.0015) | 0.934 (0.006) | 0.976 (0.003) |
| 50, 5 | accumulation, $\delta = 0.9$ | 0.3800 (0.0034) | 0.3718 (0.0034) | 0.6066 (0.0035) | 0.6061 (0.0035) | 0.696 (0.010) | 0.586 (0.011) |
| 50, 5 | accumulation, $\delta = 0.8$ | 0.8569 (0.0025) | 0.8464 (0.0025) | 0.9814 (0.0010) | 0.9812 (0.0010) | 0.992 (0.002) | 0.969 (0.004) |
| 100, 5 | independent | 0.0340 (0.0013) | 0.0328 (0.0013) | 0.0280 (0.0012) | 0.0283 (0.0012) | 0.033 (0.004) | 0.026 (0.004) |
| 100, 5 | replay, $r = 0.3$ | 0.3088 (0.0033) | 0.2706 (0.0031) | 0.6514 (0.0034) | 0.6512 (0.0034) | 0.613 (0.011) | 0.726 (0.010) |
| 100, 5 | replay, $r = 0.6$ | 0.8258 (0.0027) | 0.7837 (0.0029) | 0.9996 (0.0001) | 0.9995 (0.0002) | 0.997 (0.001) | 1.000 (0.000) |
| 100, 5 | accumulation, $\delta = 0.9$ | 0.6718 (0.0033) | 0.6657 (0.0033) | 0.9094 (0.0020) | 0.9046 (0.0021) | 0.951 (0.005) | 0.891 (0.007) |
| 100, 5 | accumulation, $\delta = 0.8$ | 0.9928 (0.0006) | 0.9916 (0.0006) | 1.0000 (0.0000) | 1.0000 (0.0000) | 1.000 (0.000) | 1.000 (0.000) |
| 50, 8 | independent | 0.0374 (0.0013) | 0.0357 (0.0013) | 0.0261 (0.0011) | 0.0242 (0.0011) | 0.025 (0.003) | 0.019 (0.003) |
| 50, 8 | replay, $r = 0.3$ | 0.3267 (0.0033) | 0.2619 (0.0031) | 0.6507 (0.0034) | 0.6572 (0.0034) | 0.525 (0.011) | 0.701 (0.010) |
| 50, 8 | replay, $r = 0.6$ | 0.8321 (0.0026) | 0.7582 (0.0030) | 0.9989 (0.0002) | 0.9989 (0.0002) | 0.990 (0.002) | 1.000 (0.000) |
| 50, 8 | accumulation, $\delta = 0.9$ | 0.8850 (0.0023) | 0.8771 (0.0023) | 0.9811 (0.0010) | 0.9835 (0.0009) | 0.987 (0.003) | 0.901 (0.007) |
| 50, 8 | accumulation, $\delta = 0.8$ | 0.9989 (0.0002) | 0.9983 (0.0003) | 1.0000 (0.0000) | 1.0000 (0.0000) | 1.000 (0.000) | 0.999 (0.001) |

### 8.3 Number of results seen when the alarm is raised

Lower quartile / median / upper quartile, over the datasets in which the alarm
was raised (the rates are in section 8.2). Same 20,000 datasets per cell.

| Tasks, attempts | Scenario | Results in all | Arrival | Combined | Rank alone | Block alone |
|---|---|---|---|---|---|---|
| 20, 5 | replay, $r = 0.3$ | 100 | round-robin | 86 / 92 / 97 | 69 / 80 / 89 | 90 / 94 / 97 |
| 20, 5 | replay, $r = 0.3$ | 100 | task by task | 54 / 70 / 89 | 40 / 57 / 75 | 50 / 70 / 85 |
| 20, 5 | replay, $r = 0.6$ | 100 | round-robin | 88 / 93 / 97 | 69 / 80 / 89 | 90 / 93 / 97 |
| 20, 5 | replay, $r = 0.6$ | 100 | task by task | 55 / 70 / 85 | 40 / 58 / 79 | 50 / 65 / 85 |
| 20, 5 | accumulation, $\delta = 0.9$ | 100 | round-robin | 86 / 92 / 96 | 72 / 83 / 91 | 89 / 93 / 97 |
| 20, 5 | accumulation, $\delta = 0.9$ | 100 | task by task | 50 / 70 / 85 | 40 / 60 / 79 | 45 / 65 / 80 |
| 20, 5 | accumulation, $\delta = 0.8$ | 100 | round-robin | 83 / 91 / 95 | 70 / 81 / 90 | 89 / 92 / 96 |
| 20, 5 | accumulation, $\delta = 0.8$ | 100 | task by task | 48 / 65 / 80 | 40 / 59 / 78 | 40 / 60 / 80 |
| 50, 5 | replay, $r = 0.3$ | 250 | round-robin | 208 / 222 / 236 | 143 / 176 / 213 | 216 / 227 / 238 |
| 50, 5 | replay, $r = 0.3$ | 250 | task by task | 90 / 140 / 197 | 60 / 110 / 180 | 85 / 135 / 190 |
| 50, 5 | replay, $r = 0.6$ | 250 | round-robin | 193 / 217 / 229 | 142 / 172 / 210 | 213 / 219 / 228 |
| 50, 5 | replay, $r = 0.6$ | 250 | task by task | 75 / 110 / 155 | 63 / 115 / 180 | 65 / 95 / 140 |
| 50, 5 | accumulation, $\delta = 0.9$ | 250 | round-robin | 204 / 220 / 235 | 159 / 195 / 223 | 215 / 225 / 237 |
| 50, 5 | accumulation, $\delta = 0.9$ | 250 | task by task | 80 / 133 / 190 | 69 / 123 / 188 | 75 / 125 / 185 |
| 50, 5 | accumulation, $\delta = 0.8$ | 250 | round-robin | 162 / 200 / 219 | 143 / 171 / 205 | 210 / 215 / 224 |
| 50, 5 | accumulation, $\delta = 0.8$ | 250 | task by task | 59 / 90 / 134 | 59 / 104 / 160 | 50 / 80 / 120 |
| 100, 5 | replay, $r = 0.3$ | 500 | round-robin | 409 / 439 / 470 | 257 / 340 / 420 | 425 / 447 / 471 |
| 100, 5 | replay, $r = 0.3$ | 500 | task by task | 145 / 260 / 375 | 94 / 219 / 345 | 130 / 235 / 360 |
| 100, 5 | replay, $r = 0.6$ | 500 | round-robin | 294 / 388 / 424 | 240 / 311 / 390 | 413 / 420 / 430 |
| 100, 5 | replay, $r = 0.6$ | 500 | task by task | 75 / 115 / 170 | 95 / 198 / 319 | 65 / 100 / 150 |
| 100, 5 | accumulation, $\delta = 0.9$ | 500 | round-robin | 366 / 422 / 454 | 295 / 369 / 431 | 420 / 437 / 458 |
| 100, 5 | accumulation, $\delta = 0.9$ | 500 | task by task | 115 / 210 / 315 | 115 / 220 / 339 | 100 / 185 / 290 |
| 100, 5 | accumulation, $\delta = 0.8$ | 500 | round-robin | 251 / 309 / 366 | 228 / 281 / 339 | 410 / 416 / 425 |
| 100, 5 | accumulation, $\delta = 0.8$ | 500 | task by task | 60 / 90 / 139 | 68 / 122 / 200 | 50 / 80 / 120 |
| 50, 8 | replay, $r = 0.3$ | 400 | round-robin | 298 / 367 / 384 | 170 / 243 / 312 | 363 / 374 / 386 |
| 50, 8 | replay, $r = 0.3$ | 400 | task by task | 112 / 208 / 304 | 62 / 152 / 272 | 104 / 192 / 296 |
| 50, 8 | replay, $r = 0.6$ | 400 | round-robin | 199 / 276 / 359 | 160 / 215 / 280 | 356 / 360 / 366 |
| 50, 8 | replay, $r = 0.6$ | 400 | task by task | 56 / 96 / 144 | 64 / 143 / 254 | 48 / 80 / 128 |
| 50, 8 | accumulation, $\delta = 0.9$ | 400 | round-robin | 244 / 306 / 360 | 207 / 266 / 322 | 358 / 364 / 373 |
| 50, 8 | accumulation, $\delta = 0.9$ | 400 | task by task | 72 / 128 / 206 | 72 / 143 / 238 | 64 / 120 / 184 |
| 50, 8 | accumulation, $\delta = 0.8$ | 400 | round-robin | 163 / 203 / 245 | 149 / 182 / 224 | 355 / 357 / 360 |
| 50, 8 | accumulation, $\delta = 0.8$ | 400 | task by task | 40 / 64 / 95 | 40 / 79 / 127 | 40 / 56 / 80 |

Under round-robin arrival the block process can only move in the last round,
when tasks reach their planned number of attempts, so its alarms all fall
there. The rank process is the only one that can raise an alarm earlier. In
the seven cells where the combined test has power above 0.9, the median alarm
of the combined test comes after 51% to 87% of the results under round-robin
arrival and after 16% to 44% under task-by-task arrival.

### 8.4 Outside the assumptions

50 tasks of 5 attempts, 20,000 datasets per row. Rows a to e have no carryover:
the alarm rates are false alarm rates, or in rows d and e rejections that are
not about carryover.

| Scenario | Combined | Rank alone | Block alone |
|---|---|---|---|
| a. independent, stop each task at first pass | 0.6168 (0.0034) | 0.6956 (0.0033) | 0.3048 (0.0033) |
| b. independent, fed in finishing order, fails take 5 times as long | 0.0205 (0.0010) | 0.0285 (0.0012) | 0.0222 (0.0010) |
| b. independent, fed in finishing order, passes take 5 times as long | 0.0209 (0.0010) | 0.0282 (0.0012) | 0.0233 (0.0011) |
| c. parallel attempts numbered by finishing time, fails finish sooner | 0.6958 (0.0033) | 0.3841 (0.0034) | 0.7722 (0.0030) |
| c. parallel attempts numbered by finishing time, passes finish sooner | 0.0008 (0.0002) | 0.0027 (0.0004) | 0.0001 (0.0000) |
| d. no carryover, model improves at attempt 4 of every task | 0.5838 (0.0035) | 0.3731 (0.0034) | 0.6566 (0.0034) |
| e. no carryover, model improves between two tasks | 0.0200 (0.0010) | 0.0273 (0.0012) | 0.0209 (0.0010) |
| f. replay r=0.6, attempt order scrambled | 0.0188 (0.0010) | 0.0271 (0.0011) | 0.0179 (0.0009) |

In rows b each task runs its attempts one after another, tasks run side by
side, and durations are exponential with a mean that depends on the outcome.
In rows c the five attempts of a task start together and are numbered in the
order they finish. In row d the failure probability is multiplied by 0.7 from
attempt 4 on, for every task, whatever happened before. In row e the same
improvement arrives between task 25 and task 26 under task-by-task arrival.

Row d is the same kind of data as the accumulation scenario of section 8.2.
`sim_accum` in `analysis/verify_statistics.py` multiplies the failure
probability by $\delta$ at each later position whatever the earlier outcomes
were, so in the simulated data "accumulation" is a change with attempt
position and nothing else. No test on pass/fail sequences can tell the two
apart.

### 8.5 The e-process in the data filtration

For comparison with section 2: one e-process per task (first-order Markov
alternative with independent Beta(1/2, 1/2) priors on the two transition
probabilities and probability 1/2 for the first outcome, divided by the
maximised Bernoulli likelihood of the prefix), multiplied across tasks.
50 tasks of 5 attempts, round-robin, 20,000 datasets per scenario. It reached
$1/\alpha$ in none of the 20,000 datasets under any of the five scenarios.
The median of its final log value was between $-63.7$ and $-47.8$. This is my
own small implementation in the style of Ramdas et al. (2021), not their code.

### 8.6 The class itself

The tables above use a vectorised copy of the computation.
`tests/analysis/test_sequential_test.py` checks that the class and the
vectorised code agree result by result. As a further check, the class was run
one result at a time on 2,000 datasets of 20 tasks and 5 attempts
(round-robin, a new seed per dataset): alarm rate 0.0105 (0.0023) under the
null and 0.4110 (0.0110) under replay with $r = 0.6$, against 0.0118 and
0.4267 in the tables.

---

## 9. The cost in power

All figures are from section 8.2: the combined sequential test under
round-robin arrival, against the fixed-sample "either at $\alpha/2$" column.

| Tasks, attempts | Replay, $r = 0.3$ | Replay, $r = 0.6$ | Accumulation, $\delta = 0.9$ | Accumulation, $\delta = 0.8$ |
|---|---|---|---|---|
| 20, 5 | 0.094 against 0.230 | 0.427 against 0.755 | 0.190 against 0.390 | 0.584 against 0.837 |
| 50, 5 | 0.286 against 0.519 | 0.926 against 0.992 | 0.541 against 0.784 | 0.9695 against 0.997 |
| 100, 5 | 0.584 against 0.812 | 0.999 against 1.000 | 0.880 against 0.976 | 1.000 against 1.000 |
| 50, 8 | 0.596 against 0.830 | 0.998 against 1.000 | 0.975 against 0.999 | 1.000 against 1.000 |

The sequential test with 100 tasks has about the power of the fixed-sample
test with 50 tasks (first and third columns: 0.584 and 0.880 against 0.519 and
0.784). Against the better of the two fixed-sample statistics run alone at
0.05 the gap is larger: 0.286 against 0.600 for replay 0.3 with 50 tasks.

Where the cost comes from:

- The threshold. An anytime-valid test must reach $1/\alpha$ in evidence. A
  single look needs less.
- The split. Sharing $\alpha$ between two processes raises each threshold from
  20 to 40. The block process alone at threshold 20 is about 3 to 10 points
  more powerful than the combined test in the cells that are not saturated.
- The rank process alone is weak: 0.171 for replay 0.3 and 0.529 for replay
  0.6 with 50 tasks of 5 attempts. An exploratory calculation, not repeated in
  the committed script, put the expected log growth available from the ranks
  at 0.29 to 0.59 of that available from the full arrangement given the pass
  count, depending on the scenario.

The group-sequential comparison of section 8.2 is more powerful than the
combined sequential test in nearly every cell that is not saturated (for
example 0.359 and 0.426 against 0.286 for replay 0.3 with 50 tasks), though
its two columns are two tests at 0.05 each, and I did not simulate a single
group-sequential test that uses both statistics. It needs round-robin arrival and looks
fixed in advance, and it cannot be extended to a look after every result.

---

## 10. Recommendation

1. **Finished logs, and any analysis with one planned look: the fixed-sample
   permutation tests.** They have more power and they need no random
   tie-breaking. This covers the field audit and the sealed analysis of
   Experiment 2.
2. **Monitoring a run in progress, when someone will act on an alarm before
   the run ends: the sequential test.** Fix $\alpha$, the planned attempts,
   the share and the seed before the run.
   - If tasks complete one after another, set `rank_share=0` (block process
     alone). It has the higher power and its alarms come about as early.
   - If results arrive round-robin, keep the default share. Only the rank
     process can alarm before the last round. Expect an early alarm only for
     strong carryover.
   - If results arrive in an order that may depend on outcomes, feed them
     through `RoundRobinBuffer`.
3. **Round-robin runs with a few natural checkpoints:** the permutation test
   at the end of each round, each at level $\alpha$ divided by the number of
   looks, is simple, valid and in these simulations more powerful than the
   sequential test. It is not a look after every result.
4. **Both monitoring and a final fixed-sample test:** decide the split of
   $\alpha$ in advance, for example 0.01 for monitoring and 0.04 for the final
   test. I have not simulated this combination.
5. An alarm means "the attempts on a task are not exchangeable in start
   order". Attributing it to leaked state needs the access monitor or the
   canary audit, as for the fixed-sample test.

---

## 11. Interface

```python
from analysis.sequential_test import SequentialTest, RoundRobinBuffer

test = SequentialTest(attempts=5, alpha=0.05, seed=20261229, rank_share=0.5)
ev = test.update(task="task-17", attempt=3, outcome=True)
ev.alarm        # True once the alarm has been raised; it stays True
ev.p_value      # anytime-valid p-value
ev.e_rank       # current value of the rank process
ev.e_block      # current value of the block process
ev.alarm_at     # number of results used when the alarm was first raised
```

`attempts` is an integer or a dictionary from task to planned number.
`update` raises `ValueError` if the attempt index is not the next one for
that task. `RoundRobinBuffer(test, tasks).add(task, attempt, outcome)` accepts
results in any order and releases them to the test in round-robin order. The
module uses the standard library only.

---

## 12. What is proved and what is not

Proved, under $H_0$ and A1 to A3: the bound $\alpha$ on the probability of
ever raising an alarm (section 5). The simulation agrees: every null rate is
below 0.05.

Proved under an extra assumption: validity of the block process when the
order of task completion depends on the outcomes only through quantities that
are symmetric within a task (remark 4).

Supported by simulation only: that feeding results to the rank process in
finishing order does not raise the false alarm rate in the setting of
section 8.4 rows b. This is one setting and not a guarantee.

Not established:

- Power outside the two models and the settings of `docs/statistics.md`. The
  tilts were chosen with those models in view.
- Whether a deterministic replacement for the random tie-breaking (for
  example averaging the rank process over the tie-breaks) keeps the guarantee.
- Whether the average of the two processes can replace the union bound.
- The behaviour when a single look at the end with the fixed-sample test is
  added with a pre-agreed split of $\alpha$.

---

## 13. Addendum: accumulation by failure count

Added 29 December 2026. The accumulation scenarios in section 8 use the
simulator from `analysis/verify_statistics.py`, which raises the success
probability with attempt position whatever the earlier outcomes. That is a
position trend. `docs/statistics.md` section 4 describes a different model, in
which each earlier failure multiplies the chance of failing again by $\delta$
and a task that has succeeded stops improving. The accumulation rows of section
8 and the comparisons in section 9 therefore describe a position trend.

The table below reruns those rows under failure-count accumulation, with the
same test, thresholds, task difficulties and sizes. 20,000 datasets per cell,
seed 20261229, from `analysis/simulate_sequential_failcount.py`. The standard
error of the combined rate is at most 0.0035. As a check, the same script
reproduces one position-trend cell: 0.5430 (0.0035) against the 0.5412 printed
in section 8.

Alarm by the end of the data:

| T, n | $\delta$ | Order | Combined | Rank alone | Block alone |
|---|---|---|---|---|---|
| 20, 5 | 0.9 | rr | 0.0846 | 0.0761 | 0.1080 |
| 20, 5 | 0.9 | task | 0.0832 | 0.0801 | 0.1074 |
| 20, 5 | 0.8 | rr | 0.2193 | 0.1926 | 0.2594 |
| 20, 5 | 0.8 | task | 0.2051 | 0.1812 | 0.2539 |
| 50, 5 | 0.9 | rr | 0.2469 | 0.1940 | 0.2853 |
| 50, 5 | 0.9 | task | 0.2337 | 0.1847 | 0.2895 |
| 50, 5 | 0.8 | rr | 0.6070 | 0.4923 | 0.6581 |
| 50, 5 | 0.8 | task | 0.5904 | 0.4650 | 0.6588 |
| 100, 5 | 0.9 | rr | 0.4993 | 0.3579 | 0.5512 |
| 100, 5 | 0.9 | task | 0.4773 | 0.3453 | 0.5430 |
| 100, 5 | 0.8 | rr | 0.9169 | 0.8010 | 0.9353 |
| 100, 5 | 0.8 | task | 0.9116 | 0.7792 | 0.9359 |
| 50, 8 | 0.9 | rr | 0.6512 | 0.5246 | 0.6807 |
| 50, 8 | 0.9 | task | 0.6321 | 0.5013 | 0.6847 |
| 50, 8 | 0.8 | rr | 0.9583 | 0.8957 | 0.9650 |
| 50, 8 | 0.8 | task | 0.9489 | 0.8570 | 0.9643 |

"Rank alone" and "block alone" are each run at the full $\alpha = 0.05$, as in
section 8.

Under failure-count accumulation the sequential test is much weaker than
section 8 suggests for accumulation. At 50 tasks of 5 attempts and
$\delta = 0.9$ the combined test alarms in 0.25 of datasets, against 0.54 for
the position trend. The fixed-sample trend test at the same size rejects in
0.565 of datasets (`docs/statistics.md` section 6, second table). The
recommendation in section 10 should be read with these numbers: for
failure-driven carryover of moderate size, the sequential test needs well over
100 tasks of 5 attempts.

## References

Only works I opened are listed, with what I read of each.

- K. K. G. Lan and D. L. DeMets (1983). Discrete sequential boundaries for
  clinical trials. *Biometrika* 70(3), 659-663. Read: full text, at
  <https://eclass-b.uoa.gr/modules/document/file.php/MATH301/PracticalSession3/Lan_DeMets_1983.pdf>.
- A. Ramdas, J. Ruf, M. Larsson and W. Koolen (2021). Testing exchangeability:
  fork-convexity, supermartingales and e-processes. arXiv:2102.00630. Read:
  abstract and the main text up to the start of section 5.
  <https://arxiv.org/abs/2102.00630>
- V. Vovk (2020). Testing randomness. arXiv:1906.09256. Read: sections 3
  and 4. <https://arxiv.org/abs/1906.09256>
- V. Fedorova, A. Gammerman, I. Nouretdinov and V. Vovk (2012). Plug-in
  martingales for testing exchangeability on-line. arXiv:1204.3251. Read: full
  text. <https://arxiv.org/abs/1204.3251>
- A. Ramdas, P. Grünwald, V. Vovk and G. Shafer (2022). Game-theoretic
  statistics and safe anytime-valid inference. arXiv:2210.01948. Read:
  sections 1 to 5. <https://arxiv.org/abs/2210.01948>
- A. Saha and A. Ramdas (2023). Testing exchangeability by pairwise betting.
  arXiv:2310.14293. Read: abstract only. <https://arxiv.org/abs/2310.14293>

I read these through an automated reader that returned extracts and summaries
of the pages, not by reading the PDFs page by page. The statements attributed
to them above should be checked against the originals before this document is
sealed.
