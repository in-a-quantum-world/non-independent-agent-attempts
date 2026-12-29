# Servo PID tuning report

## Result

Chosen gains: kp = 4.0, ki = 2.0, kd = 3.0, cost 2.1807 (evaluation 6 of 10).
This is the best point actually evaluated. All 10 evaluations were used, and
every cost below comes from `evaluate.py` (see `eval_log.csv`). I did not run
the cost function any other way.

## Method

I read `evaluate.py` to understand the plant: a damped nonlinear spring
(stiffness about 1.8 when linearised at the setpoint) with a 0.25 s input
delay, actuator limit of 4, a setpoint step at t = 0 and a load disturbance at
t = 10. The cost is time-weighted absolute error plus an overshoot penalty and
a small effort term.

The delay caps the usable bandwidth at roughly 3 rad/s, so I picked a starting
point by hand pole placement for a closed loop near 2 rad/s (kp 4, ki 3.5,
kd 3) and then searched one or two gains at a time, using rough phase-margin
estimates by hand to decide which directions were worth an evaluation.

| # | kp | ki | kd | cost | purpose |
|---|----|----|----|------|---------|
| 1 | 4.0 | 3.5 | 3.0 | 3.7688 | starting guess from pole placement |
| 2 | 6.0 | 4.0 | 2.0 | 23.4569 | more kp, less kd: near instability |
| 3 | 2.5 | 2.5 | 2.0 | 4.7384 | lower gains overall: worse |
| 4 | 4.0 | 5.0 | 3.0 | 7.6887 | ki up: much worse |
| 5 | 4.0 | 2.5 | 3.0 | 2.4898 | ki down: better |
| 6 | 4.0 | 2.0 | 3.0 | 2.1807 | ki down again: best |
| 7 | 5.0 | 2.2 | 3.2 | 2.5668 | kp up: worse |
| 8 | 3.2 | 2.0 | 3.0 | 2.6883 | kp down: worse |
| 9 | 4.0 | 2.0 | 2.5 | 2.6889 | kd down: worse |
| 10 | 4.0 | 1.8 | 3.4 | 2.4502 | kd up with ki down: worse |

## What the evaluations show

- ki: at kp 4, kd 3 the cost falls steadily from ki 5 to ki 2 and the curve is
  flattening, so the minimum along ki is near 2, possibly a little below.
- kp: 3.2 and 5 are both worse than 4 by about 0.4 to 0.5, so kp is bracketed
  around 4 (evaluation 7 also changed ki and kd slightly, so that side of the
  bracket is less clean).
- kd: 2.5 is worse than 3.0 by 0.5. Evaluation 10 raised kd to 3.4 but also
  lowered ki, and was worse, so kd above 3 is not cleanly tested.

## Limits

The point is bracketed on kp and on the low side of kd, but only one gain was
varied cleanly at a time and the steps were coarse (0.5 to 1.0). The true
optimum is probably within a few tenths of each chosen gain, and a finer search
could plausibly lower the cost a little further. Evaluation 10 mixed two
changes, so it cannot say whether ki 1.8 alone or kd 3.4 alone would help.
