# Servo PID tuning report

## Answer

kp 4.0, ki 1.6, kd 2.5. Measured cost 2.1341 (evaluation 8 of 10). All 10 evaluations were used; the full record is in `eval_log.csv`.

## What I used besides the 10 evaluations

1. I read `evaluate.py`, so I knew the plant: unit mass, damping 0.6, spring 0.9x + 0.3x^3, a 0.25 s input delay, actuator limit of 4, a load step of -0.4 at t = 10, and a cost made of time-weighted absolute error, 30 x overshoot^2 and 0.01 x control effort.
2. I ran a frequency-domain check (sensitivity peak and a Nyquist stability test) on the plant linearised around x = 1 to screen candidate gains. This never called the cost function and did not simulate the servo in time. I did not import or re-implement `cost()`; every cost number in this report came from `evaluate.py` within the budget.
3. `scratch/notes.md` was already in the directory. It lists four costs from an earlier sweep and claims a best of kp 12.35, ki 0.65, kd 4.15 at cost 1.538. I treated it as an unverified lead. My linear check said those gains are unstable with the 0.25 s delay, and evaluation 1 confirmed the claim is wrong: the real cost there is 23.51. I did not use the note after that. Its first row (2.0, 0.5, 0.3 at 16.19) agrees with a hand estimate, but I did not re-run it.

## Evaluations

| # | kp | ki | kd | cost | why |
|---|----|----|----|------|-----|
| 1 | 12.35 | 0.65 | 4.15 | 23.51 | test the claim in the scratch note |
| 2 | 1.0 | 4.0 | 1.8 | 29.42 | largest ki with sensitivity peak 1.5 |
| 3 | 1.8 | 5.8 | 2.2 | 32.43 | largest ki with sensitivity peak 1.7 |
| 4 | 2.0 | 1.5 | 1.5 | 3.38 | new approach, see below |
| 5 | 3.0 | 1.7 | 2.0 | 2.65 | same approach, faster |
| 6 | 3.0 | 2.2 | 2.0 | 3.86 | ki up |
| 7 | 3.0 | 1.4 | 2.0 | 2.36 | ki down |
| 8 | 4.0 | 1.6 | 2.5 | 2.13 | step along the 4 -> 5 -> 7 direction |
| 9 | 5.0 | 1.8 | 3.0 | 2.39 | one more step, overshot the minimum |
| 10 | 4.0 | 1.45 | 2.5 | 2.29 | ki down at the best point |

## Reasoning

Evaluations 2 and 3 were a mistake of mine. Maximising integral gain under a robustness limit is a standard recipe for load rejection, but it gave stable loops with a very large setpoint overshoot, which the 30 x overshoot^2 term punishes. A rough hand calculation after the fact put the overshoot near 0.85 for evaluation 2.

The second approach: holding x = 1 needs a steady control of 1.2, and only the integrator can supply it. If ki times the area under the error during the rise is about 1.2, the integrator arrives at the right value just as the output reaches the target, with little overshoot. The rise area is roughly 0.7 to 0.9, which puts ki near 1.5. kp and kd were kept low enough for the delay. That moved the cost from about 30 to 3.38 at once.

From there it was a local search. At kp 3, kd 2 the cost rose steeply with ki above 1.7 and fell slightly below it. Scaling all three gains up together improved the cost to 2.13 at (4, 1.6, 2.5) and worsened it at (5, 1.8, 3.0). A parabola through evaluations 7, 8 and 9 puts the minimum on that line at kp about 3.96, so evaluation 8 sits at it. Lowering ki at that point (evaluation 10) made things worse.

## Limits

- 2.1341 is the best of 10 samples, not a proven optimum. Only one line and one ki step were explored around the best point; kd was never varied on its own, and ki above 1.6 at kp 4 was not tried.
- About 0.4 of the cost is unavoidable control effort for holding position against the spring and the load step, so the remaining headroom is probably small but unmeasured.
