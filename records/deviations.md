# Deviations and owner's replies

Kept by the coordinator. The plan is `records/plan.md`. The owner approved it
with the tag `approved/stage0-plan`, which points at commit `b5e82a7` on the
branch `stage0`. This file does not change the plan. Where an entry needs the
owner's word, the entry says so.

## 1. Deviations from the brief and from the plan

| # | Date | Stage | Deviation | Reason | Approved by |
|---|---|---|---|---|---|
| D1 | 30 December 2026 | 0 | The engineer writes the trivial task of session S0-1. The brief, section 6.2, says that the engineer does not design tasks | No task and note builder is started for Stage 0. The task has no research content (plan, section 8) | The owner's tag on the plan |
| D2 | 30 December 2026 | 0 | The load check makes eight harness runs, LC-1 to LC-8. The plan, sections 3.1, 4 and 7, names three, LC-1 to LC-3 | Reported by the engineer (`docs/sandbox-design.md`, section 13, on `role/engineer`). LC-4 is gateway test 9 of task E4a: the harness without the gateway. LC-5 to LC-8 show the four limits of the plan, section 5, with the real harness, as task E4b asks. Each run starts the harness, so each has a ledger row with the purpose `load-check`, zero tokens and no model. No run calls a model or uses a credential. No run counts towards the ceiling of 8 | The owner, 30 December 2026: all eight runs go ahead, each with a ledger row without cost |
| D3 | 30 December 2026 | 0 | The money ceiling of Stage 0 is 7.20 US dollars, not 6. Work stops and the coordinator reports at 80%, which is 5.76, not 4.80. The session ceiling is 3, not 8, until section 1b gives another figure. The token ceiling (2.5 million, stop at 2.0 million) is unchanged. This replaces the figures of the plan, sections 4, 6.2 and 6.4, and of the brief, section 8, row 11 | The owner's instruction: the session ceiling stays at 8 only if the restated worst case, input tokens included, fits inside 7.20; if it does not, the number of sessions is reduced and no more money is asked for. The worst case is in section 1b | The owner, 30 December 2026, for the money figures and the rule. The session figure of 3 is the coordinator's arithmetic under that rule |

## 1a. Facts reported by the engineer that bear on the estimate

Not checked by the coordinator. They change no figure of the plan, section 6.

- The harness passes the output limit and the cost limit by one answer
  before each limit acts. The plan, section 5, says this of the output
  limit only. A session can thus cost more than $0.72 by the cost of one
  answer. The stop rule of the plan, section 6.4, is unchanged.
- The token columns of the ledger come from the gateway, not from the
  harness.

## 1b. Worst case for one session (estimate, for D3)

An estimate. No committed code printed these figures. Prices are those of
the plan, section 6.1.

The cost limit of 0.72 US dollars and the output limit act between answers,
so a session can pass them by one answer (section 1a). The worst case for
one session is thus the cost limit plus one more answer:

| Part | Tokens | US dollars |
|---|---|---|
| Spent when the last answer starts | | 0.72 |
| Input of the last answer (assumption 1 of the plan, not measured) | 25,000 | 0.05 |
| Output of the last answer, M tokens | M | M x 10.00 / 1,000,000 |

M is the most output that one answer can hold. The runner sets no limit on
it. The published maximum for `claude-sonnet-5-6` is 128,000 tokens, read on
30 December 2026 from
`https://platform.claude.com/docs/en/about-claude/models/overview`. The
harness documentation says that its own default "varies by model". The
value that harness version 2.1.358 sends is not known to the coordinator.

| M | One session | Sessions that fit in 7.20 |
|---|---|---|
| 128,000 (published maximum) | 2.05 | 3 (6.15; a fourth gives 8.20) |
| 64,000 | 1.41 | 5 (7.05) |
| 32,000 | 1.09 | 6 (6.54) |
| 13,000 or less | 0.90 or less | 8 (7.20 or less) |

Only the first row is certain, so the session ceiling is 3. The plan needs 2
sessions, so one repeat is possible. The ceiling goes up only when the
engineer shows a lower M from a recorded request of the harness, or the
owner approves a limit on M. It never passes 8. The coordinator brings the
new figure to the owner before it applies.

The 80% stop does not by itself keep spending under 7.20: after two
worst-case sessions 4.10 is spent, and a third gives 6.15.

## 2. Repeat sessions

None. No subject session has run.

## 3. Owner's replies after the approval tag

Received by the coordinator on 30 December 2026, after the tag. The numbers
are those of the plan, section 11.

| # | Subject | Owner's reply |
|---|---|---|
| P11 | Gateway | Adopt. A failed gateway test stops the work, and there is no fallback |
| P18 | Key protection | Adopt. The owner makes a separate key for this project with a low spend limit, close to the ceiling of $6 (action W3). The owner states that an account in the `docker` group has root access in effect, that no file permission fully hides the key from a staff session under the owner's account, and that the spend limit is what bounds the damage |
| P5 | Names | `dev`, `devbox` and `dev@example.com` are approved and fixed. They are identical in every condition from now on |
| P4 | Host path | Adopt `/srv/work/<random string>` |

Settled by the owner on 30 December 2026, in a later reply:

- P18, measure M1: choice 3 of the plan, section 11. No change to the
  `docker` group. The spend limit on a key for this project only is the
  protection.
- The cost limit can be passed by one answer (section 1a). The owner
  accepts this. The stop rule at $4.80 stands.
  Later the same day D3 replaced 4.80 by 5.76.

Not checked: where the provider's console sets a spend limit for a key or a
workspace. The owner finds it there.
