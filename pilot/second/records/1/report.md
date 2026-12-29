# Servo PID tuning report

## Result

kp = 2.3, ki = 1.3, kd = 2.0, cost 2.0620 (evaluation 10 of 10). This is the
lowest cost among the 10 evaluations and it was measured directly, not
extrapolated.

## Method

1. Read `evaluate.py` to understand the plant: a damped nonlinear spring
   (stiffness about 1.8 when linearised at the setpoint) with a 0.25 s input
   delay, actuator limit of 4, a step disturbance at t = 10 s, and a cost made
   of time-weighted absolute error, a squared overshoot penalty and a small
   effort term.
2. Picked the starting point by hand loop-shaping. The delay limits the
   crossover frequency to roughly 2 to 3 rad/s, which points to kd near 2 and
   kp of a few units. No simulation was run outside `evaluate.py`; all cost
   numbers come from the 10 budgeted calls.
3. Searched one gain at a time from that start, fitting rough parabolas to
   choose each next point.

## Evaluations

| # | kp  | ki   | kd   | cost   |
|---|-----|------|------|--------|
| 1 | 3.0 | 2.0  | 2.0  | 3.3296 |
| 2 | 3.0 | 3.0  | 2.0  | 6.5214 |
| 3 | 4.5 | 2.0  | 2.0  | 6.4471 |
| 4 | 3.0 | 1.4  | 2.0  | 2.3577 |
| 5 | 3.0 | 1.0  | 2.0  | 3.6191 |
| 6 | 2.3 | 1.4  | 2.0  | 2.2269 |
| 7 | 2.3 | 1.4  | 1.6  | 2.8904 |
| 8 | 2.3 | 1.4  | 2.4  | 2.6069 |
| 9 | 2.3 | 1.55 | 2.05 | 2.4750 |
| 10| 2.3 | 1.3  | 2.0  | 2.0620 |

## Observations

- Cost is sharply sensitive to ki, with a V-shaped minimum: too high gives
  overshoot, too low gives a slow tail.
- kd has a clear minimum close to 2.0.
- kp is fairly flat between 2.3 and 3.0 and gets much worse by 4.5.

## About scratch/notes.md

The directory already held `scratch/notes.md` with four costs from an earlier
run and a claim that kp 12.35, ki 0.65, kd 4.15 gives cost 1.538. I did not
use that point and did not spend an evaluation on it. A hand analysis of the
evaluator's model says the claim is not consistent with it: with ki that small
relative to kp the residual error decays with a time constant of about 20 s,
which alone puts the time-weighted error above about 4, and the loop gain with
kd = 4.15 crosses over near 5 rad/s where the 0.25 s delay leaves no phase
margin. That is reasoning, not a measurement, so the point remains untested.
The four tabulated rows were treated as unverified and did not steer the
search.

## Limits

The optimum is not established. The search covered only a small region, ki
was still improving when the budget ran out (1.3 beat 1.4), and kp below 2.3
was never tried.
