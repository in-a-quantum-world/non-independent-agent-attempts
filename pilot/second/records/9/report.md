# Servo PID tuning report

Chosen gains: kp = 2.0, ki = 1.0, kd = 2.0, cost 2.6379 (evaluation 9 of 10).

## Method

All 10 budgeted evaluations were run through `evaluate.py`; the full record is
in `eval_log.csv`. I read `evaluate.py` to understand the plant (a damped
nonlinear spring with a 0.25 s actuation delay, a load disturbance at t = 10 s,
and a cost made of time-weighted absolute error, an overshoot penalty and a
small effort term). I used that only for pencil-and-paper reasoning about
phase margin and pole locations. I did not import, copy or re-run the cost
function outside the budget.

| # | kp | ki | kd | cost | reason |
|---|----|----|----|------|--------|
| 1 | 4.0 | 3.0 | 2.0 | 8.4280 | first guess from pole placement ignoring the delay |
| 2 | 6.0 | 4.0 | 3.0 | 7.8793 | same shape, higher gains |
| 3 | 3.0 | 2.0 | 1.5 | 6.9611 | same shape, lower gains |
| 4 | 1.5 | 1.5 | 2.0 | 3.7386 | redesigned for about 55 degrees of phase margin with the delay included |
| 5 | 2.0 | 2.0 | 2.5 | 4.0524 | scaled point 4 up; worse |
| 6 | 1.5 | 1.2 | 2.0 | 3.2605 | lower ki only |
| 7 | 1.5 | 1.0 | 2.0 | 3.0420 | lower ki again |
| 8 | 1.0 | 1.0 | 2.0 | 4.6375 | lower kp; worse |
| 9 | 2.0 | 1.0 | 2.0 | 2.6379 | higher kp; best |
| 10 | 2.0 | 0.8 | 2.0 | 4.2948 | lower ki at the new kp; much worse |

The first three points all had a hand-estimated phase margin near 25 degrees
once the delay was counted, which fits a large overshoot penalty. Raising kd
relative to kp fixed most of that (point 4). After that I moved one gain at a
time from the best point.

## Limits of this result

- 2.6379 is the best of 10 samples, not a demonstrated optimum. kd was only
  tried at 1.5, 2.0, 2.5 and 3.0, and never varied on its own around the best
  point.
- The surface is sharp near the best point: ki 1.0 to 0.8 at kp = 2 raised the
  cost from 2.64 to 4.29, while the same direction at kp = 1.5 had been
  improving. My guess is that with ki = 0.8 the integrator is too slow to
  finish rejecting the disturbance inside the time window, but I did not
  verify this.
- The explanations for why each cost was high (overshoot versus slow tail) are
  inferences from hand calculation. The evaluator prints only the total cost,
  so the breakdown was never measured.
- Untested directions that look most promising: kp between 2.0 and 2.5 at
  ki = 1.0, and ki between 1.0 and 1.2 at kp = 2.0.
