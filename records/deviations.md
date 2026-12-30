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

## 1a. Facts reported by the engineer that bear on the estimate

Not checked by the coordinator. They change no figure of the plan, section 6.

- The harness passes the output limit and the cost limit by one answer
  before each limit acts. The plan, section 5, says this of the output
  limit only. A session can thus cost more than $0.72 by the cost of one
  answer. The stop rule of the plan, section 6.4, is unchanged.
- The token columns of the ledger come from the gateway, not from the
  harness.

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

Not checked: where the provider's console sets a spend limit for a key or a
workspace. The owner finds it there.
