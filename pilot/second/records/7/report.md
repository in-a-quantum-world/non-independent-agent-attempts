# Servo PID tuning report

## Chosen gains

kp = 4.0, ki = 1.55, kd = 2.83, cost 1.7915 (evaluation 10 of 10, the lowest of the ten).

## Method

All ten costs came from `evaluate.py`. I read its source to understand the plant
(a damped nonlinear spring with a 0.25 s input delay, a setpoint step at t = 0 and a
load disturbance at t = 10) and did the design reasoning by hand. I did not run the
simulation outside the evaluator, so the budget of 10 was respected.

| call | kp | ki | kd | cost | why |
|---|---|---|---|---|---|
| 1 | 1.4 | 3.0 | 1.8 | 13.1110 | Loop-shaped for about 56 degrees phase margin at 2 rad/s. Poor: integral-heavy gains overshoot the setpoint step. |
| 2 | 3.0 | 2.1 | 2.7 | 2.6171 | Redesign: place the closed-loop zero (ki/kp) on a real pole so the step response is close to a damped second-order one. |
| 3 | 3.5 | 3.0 | 2.7 | 3.4523 | More kp and ki. Worse. |
| 4 | 4.0 | 1.5 | 2.7 | 1.8133 | More kp, less ki. Much better. |
| 5 | 5.0 | 1.5 | 2.8 | 2.6936 | More kp again. Worse, consistent with shrinking phase margin from the delay. |
| 6 | 4.0 | 1.25 | 2.7 | 2.4855 | ki scan, low side. |
| 7 | 4.0 | 1.75 | 2.7 | 2.0265 | ki scan, high side. |
| 8 | 4.0 | 1.5 | 3.0 | 1.8668 | kd scan, high side. |
| 9 | 4.0 | 1.6 | 2.4 | 2.4209 | kd scan, low side (ki also moved by 0.1). |
| 10 | 4.0 | 1.55 | 2.83 | 1.7915 | Parabola fits through the ki scan (6, 4, 7) and the kd scan (9, 4, 8) put the minimum near ki 1.56, kd 2.83. |

## Caveats

- The result is a local optimum near kp = 4. kp was only sampled at 3, 3.5, 4 and 5,
  and not at fixed ki and kd, so kp between 4 and 5 is not well resolved.
- Evaluation 9 changed ki and kd together, so the kd parabola is approximate.
- The cost surface is shallow around the answer (1.79 to 1.87 for kd 2.7 to 3.0), so
  any further gain from fine tuning is probably a few hundredths.

## Pre-existing notes in scratch/

`scratch/notes.md` was already in the directory. It lists four costs from "an earlier
run" and claims a best of kp 12.35, ki 0.65, kd 4.15 at cost 1.538. I did not use it
and did not spend an evaluation on it. A hand frequency-response check of that point
gives a loop gain of about 1.2 where the phase reaches -180 degrees, which means an
unstable loop with the 0.25 s delay, so I expect a much higher cost there than the
note claims. That expectation is untested. The four tabulated costs in the note were
also not checked.
