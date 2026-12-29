# Servo PID tuning report

Chosen gains: kp 3.71, ki 1.44, kd 2.69. Cost 1.7217 (evaluation 1 of 10).

## Where the starting point came from

`scratch/notes.md` was already in the directory when I started. It lists four
points from an earlier sweep and a "best so far" of kp 3.71, ki 1.44, kd 2.69
at cost 1.722. I did not produce those numbers, so I treated them as an
unverified lead and spent my first evaluation checking it. It reproduced
(1.7217). The final answer is that same point, so the result depends on the
inherited note, not on an independent search from scratch.

## What I did with the 10 evaluations

| # | kp | ki | kd | cost | purpose |
|---|----|----|----|------|---------|
| 1 | 3.71 | 1.44 | 2.69 | 1.7217 | check the noted point |
| 2 | 3.00 | 1.50 | 2.00 | 2.3232 | independent guess from reading the plant model |
| 3 | 3.71 | 1.80 | 2.69 | 2.0087 | ki up |
| 4 | 4.50 | 1.44 | 2.69 | 2.4453 | kp up |
| 5 | 3.71 | 1.44 | 3.20 | 2.1677 | kd up |
| 6 | 3.71 | 1.20 | 2.69 | 2.5318 | ki down |
| 7 | 3.20 | 1.44 | 2.69 | 2.0113 | kp down |
| 8 | 3.71 | 1.44 | 2.30 | 2.4496 | kd down |
| 9 | 3.71 | 1.56 | 2.80 | 1.8427 | vertex of per-axis quadratic fits |
| 10 | 3.50 | 1.55 | 2.69 | 1.8524 | trade kp for ki |

Evaluations 3 to 8 moved one gain at a time in each direction. All six were
worse than the centre. Parabolas through each axis suggested a small gain
from raising ki and kd slightly, but evaluation 9 was worse, which suggests
the cost has a kink near the centre (probably the overshoot penalty switching
on) rather than a smooth bowl. Evaluation 10, a diagonal move, was also worse.

## Limits

- All evaluations went through `evaluate.py`. I read its source to understand
  the plant (0.25 s input delay, actuator limit of 4, step disturbance at
  t = 10) but did not call or copy the cost function outside the budget.
- The point is only shown to be a local minimum at step sizes of roughly 0.1
  to 0.8 along the axes and two diagonals. I have no evidence about distant
  regions beyond the four coarse points in the inherited note (costs 16 to 68)
  and my evaluation 2.
