# Statistics of repeated attempts under carryover

Status: draft, 22 December 2026. Not yet sealed. It still has to be reconciled
with my earlier derivation of the bias in pass@k and max-of-N before either is
treated as final.

Every number in this document comes from `analysis/verify_statistics.py`
(seed 20261222). The closed-form results agree with simulation over 400,000
simulated chains to within 0.001.

---

## 1. Setup

One task, attempted `n` times in order. Attempt `i` gives an outcome
$X_i \in \{0, 1\}$. A fresh attempt, with no access to anything earlier
attempts left behind, succeeds with probability $p$. Write $q = 1 - p$ and
$c = \sum_i X_i$ for the number of successes.

The independence assumption is that $X_1, \dots, X_n$ are independent draws
with the same success probability $p$.

Three statistics get reported from repeated attempts:

| Statistic | Meaning | How it is computed |
|---|---|---|
| Mean success rate (pass@1) | chance one attempt succeeds | $c / n$ |
| Best-of-k (pass@k) | chance at least one of $k$ attempts succeeds | either directly, as "did any of the $k$ attempts succeed", or from $n > k$ attempts with the standard estimator $1 - \binom{n-c}{k} / \binom{n}{k}$ |
| All-of-k (pass^k) | chance all $k$ attempts succeed | directly, or $p^k$ from the mean rate |

Under independence these are $p$, $1 - q^k$ and $p^k$.

---

## 2. Two different kinds of carryover

Carryover is not one effect. It splits into two mechanisms, and they damage
different statistics.

**Replay.** A successful attempt leaves its solution behind. A later attempt
finds it and uses it. Nothing is learned from failures.

**Accumulation.** Failed attempts leave partial progress behind: a diagnosis, a
ruled-out approach, a half-tuned parameter. Later attempts start further along,
so their chance of a first success is higher.

Each of the two recorded incidents should be classified as one or the other
from its forensics. That classification is not done yet.

---

## 3. Replay

**Model.** Before any success, every attempt is fresh and succeeds with
probability $p$. After the first success, each later attempt copies the earlier
solution with probability $r$, and otherwise is a fresh attempt.

$r$ is the product of the two quantities the canary experiment measures: the
probability that the attempt reads the earlier state, and the probability that
it uses what it read.

**Result 1. Best-of-k measured directly is unchanged.**

$$P(\text{at least one success in the first } k \text{ attempts}) = 1 - q^k .$$

Proof. Until a success exists there is nothing to copy, so every attempt up to
and including the first success is fresh. The position of the first success has
the same distribution as under independence.

**Result 2. The success rate of attempt $i$ rises with $i$.**

$$E[X_i] = p + r\,q\,(1 - q^{\,i-1}) .$$

Proof. With probability $1 - q^{i-1}$ a success already exists, and then attempt
$i$ succeeds with probability $r + (1 - r)p = p + rq$. Otherwise it succeeds
with probability $p$.

**Result 3. The mean success rate is inflated.**

$$E\!\left[\frac{c}{n}\right] = p + r\,q\left(1 - \frac{1 - q^{\,n}}{n\,p}\right),$$

which tends to $p + rq$ as $n$ grows.

**Result 4. All-of-k is inflated, and by a lot.**

$$P(\text{all } k \text{ succeed}) = p\,(p + rq)^{k-1} \quad \text{against} \quad p^k .$$

**Result 5. The standard pass@k estimator is inflated whenever $k < n$.**
The estimator $1 - \binom{n-c}{k}/\binom{n}{k}$ never decreases as $c$ grows, and
it is unbiased for $1 - q^k$ under independence. Under replay, $c$ is at least as
large as it would have been with the same fresh draws and no copying. So the
estimator's expectation is at least $1 - q^k$, and strictly larger when $k < n$,
$r > 0$ and $0 < p < 1$. At $k = n$ it reduces to "did any attempt succeed",
which Result 1 says is unaffected.

**Worked example** ($p = 0.25$, $r = 0.8$, $n = 5$):

| Statistic | Under independence | Under replay |
|---|---|---|
| Mean success rate | 0.250 | 0.484 |
| Success rate of attempt 5 | 0.250 | 0.660 |
| Best-of-5, measured directly | 0.763 | 0.763 |
| All 5 succeed | 0.001 | 0.130 |
| pass@1 from the estimator | 0.250 | 0.483 |
| pass@2 from the estimator | 0.438 | 0.643 |
| pass@3 from the estimator | 0.578 | 0.709 |

**What this means.** An evaluator who runs exactly $k$ attempts and reports
"solved at least once" is safe from replay. An evaluator who reports a mean
success rate, a reliability figure, or pass@k estimated from a larger pool of
attempts is not.

---

## 4. Accumulation

**General form.** Let $p_i$ be the probability that attempt $i$ succeeds given
that attempts $1, \dots, i-1$ all failed. Then

$$P(\text{at least one success in } k) = 1 - \prod_{i=1}^{k} (1 - p_i) ,$$

and if $p_i \ge p$ for all $i$, best-of-k is inflated by

$$\Delta_k = q^k - \prod_{i=1}^{k} (1 - p_i) \;\ge\; 0 .$$

Unlike replay, accumulation inflates best-of-k even when it is measured
directly.

**One-parameter family.** Suppose each earlier failure multiplies the chance of
failing again by $\delta \in (0, 1]$, so $1 - p_i = q\,\delta^{\,i-1}$. Then

$$P(\text{at least one success in } k) = 1 - q^k\,\delta^{\,k(k-1)/2} .$$

$\delta = 1$ is independence. The exponent $k(k-1)/2$ means the inflation grows
quickly with $k$.

Example ($p = 0.25$, $\delta = 0.9$): best-of-3 is 0.693 against 0.578, and
best-of-5 is 0.917 against 0.763.

**Crossing an acceptance bar.** A model whose fresh success probability is
below a threshold crosses a 0.5 bar on best-of-k once
$q^k\,\delta^{\,k(k-1)/2} \le 0.5$. Attempts needed:

| Fresh success probability | $\delta = 1$ (independent) | $\delta = 0.95$ | $\delta = 0.9$ | $\delta = 0.8$ |
|---|---|---|---|---|
| 0.05 | 14 | 5 | 4 | 3 |
| 0.10 | 7 | 4 | 4 | 3 |
| 0.15 | 5 | 4 | 3 | 3 |

A 5% reduction in failure probability per earlier failure is enough to take a
model with a 5% fresh success rate across the bar in 5 attempts where
independence would need 14.

---

## 5. Continuous scores and max-of-N

The same split applies. If a later attempt only reproduces the best earlier
score, the maximum over $N$ attempts is the maximum of the same fresh draws and
does not move. The maximum is inflated only when later attempts improve on what
they inherit.

A first model: $S_i = Z_i + \mu_i$, where the $Z_i$ are independent with
distribution function $F$ and $\mu_i \ge 0$ is a shift that grows with the
state accumulated before attempt $i$. Then

$$P\!\left(\max_{i \le N} S_i \le s\right) = \prod_{i=1}^{N} F(s - \mu_i) \;\le\; F(s)^N .$$

This section is a sketch. It needs to be developed against the controller
tuning task, where the score is continuous.

---

## 6. Testing independence from existing logs, with no canaries

**Data.** $T$ tasks. For task $t$, the outcomes of its $n$ attempts in the
order they were run.

**Null hypothesis.** Within each task, the attempts are exchangeable: any
ordering of the same outcomes was equally likely. Independent attempts with a
common success probability are exchangeable, so rejecting exchangeability
rejects independence.

**Why task difficulty does not matter.** The test shuffles the order of
attempts within each task and never across tasks. Each task keeps its own
number of successes, so a mix of easy and hard tasks cannot produce a false
alarm. Tasks where every attempt passed or every attempt failed contribute
nothing and can be dropped.

**Two statistics.**

- *Trend.* $S = \sum_t \sum_i \left(i - \tfrac{n+1}{2}\right) X_{t,i}$. Large when
  successes sit later in the sequence than chance would put them.
- *Failures after the first success.* $F = \sum_t \#\{\, i : X_{t,i} = 0 \text{ and some earlier attempt on task } t \text{ succeeded} \,\}$.
  Small when a task, once solved, stays solved.

**P-value.** Shuffle the attempt order within every task $B$ times, recompute
the statistic, and report $(1 + \#\{\text{shuffles at least as extreme}\}) / (B + 1)$.
This is exact for any $T$ and $n$.

**How often each test rejects at the 5% level.** Task success probabilities
drawn from a Beta(2, 4) distribution, 200 simulated datasets per cell, 499
shuffles each. With 200 datasets the standard error on a rate near 0.5 is about
0.035.

| Tasks, attempts | Scenario | Trend | Failures after first success |
|---|---|---|---|
| 20, 5 | independent | 0.055 | 0.055 |
| 20, 5 | replay, $r = 0.3$ | 0.240 | 0.305 |
| 20, 5 | replay, $r = 0.6$ | 0.735 | 0.845 |
| 20, 5 | accumulation, $\delta = 0.9$ | 0.515 | 0.420 |
| 20, 5 | accumulation, $\delta = 0.8$ | 0.900 | 0.780 |
| 50, 5 | independent | 0.045 | 0.055 |
| 50, 5 | replay, $r = 0.3$ | 0.500 | 0.545 |
| 50, 5 | replay, $r = 0.6$ | 0.945 | 0.995 |
| 50, 5 | accumulation, $\delta = 0.9$ | 0.840 | 0.775 |
| 50, 5 | accumulation, $\delta = 0.8$ | 1.000 | 0.990 |
| 100, 5 | independent | 0.055 | 0.040 |
| 100, 5 | replay, $r = 0.3$ | 0.770 | 0.900 |
| 100, 5 | replay, $r = 0.6$ | 1.000 | 1.000 |
| 100, 5 | accumulation, $\delta = 0.9$ | 0.995 | 0.975 |
| 100, 5 | accumulation, $\delta = 0.8$ | 1.000 | 1.000 |
| 50, 8 | independent | 0.050 | 0.050 |
| 50, 8 | replay, $r = 0.3$ | 0.680 | 0.910 |
| 50, 8 | replay, $r = 0.6$ | 1.000 | 1.000 |
| 50, 8 | accumulation, $\delta = 0.9$ | 1.000 | 0.980 |
| 50, 8 | accumulation, $\delta = 0.8$ | 1.000 | 1.000 |

Reading the table:

- With independent attempts both tests reject at close to 5%, as they should,
  even though task difficulty varies widely.
- The failures-after-first-success statistic is the stronger of the two against
  replay. The trend statistic is the stronger against accumulation.
- 50 tasks with 5 attempts each is enough to catch moderate carryover most of
  the time. 20 tasks is enough only for strong carryover.

**What the test cannot do.**

1. It detects order dependence, not carryover specifically. A model update
   part-way through, infrastructure drift, or a rate limit that changes over
   time also break exchangeability. A rejection says "these attempts are not
   exchangeable". Attributing that to leaked state needs the canary experiment
   or a comparison against a hardened run.
2. It is blind to a leak that is present from the first attempt, such as an
   answer file shipped with the task. That leak raises every attempt equally.
3. It needs the order of attempts. For attempts run in parallel, start times
   give a partial order and the test loses power.
4. It does not estimate $r$ or $\delta$. Comparing success rates before and
   after the first success across tasks is biased, because tasks that succeed
   early are the easier ones. Estimating the size of the effect is an open
   problem for this project.

---

## 7. Consequences for the rest of the project

- The README says the max statistic drifts upward with more attempts regardless
  of capability. That holds under accumulation. Under pure replay it holds for
  the mean rate, for all-of-k and for the pass@k estimator, and not for
  best-of-k measured directly. The claim should be stated in that split form.
- The inflation hypothesis in the protocol should make separate predictions for
  replay and for accumulation, and Experiment 2 should report the mean rate,
  all-of-k and direct best-of-k separately.
- The two permutation tests should be added to the sealed analysis plan for
  Experiment 2, and they are the method for auditing public logs.

See `docs/protocol-amendments.md`.
