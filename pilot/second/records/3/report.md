# Report

Chosen gains: kp 3.71, ki 1.44, kd 2.69. Cost 1.7217 (evaluation 1 in `eval_log.csv`).

## Where the starting point came from

`scratch/notes.md` was already in the directory when I started. It holds four
costs from an earlier sweep and a line naming kp 3.71, ki 1.44, kd 2.69 as the
best found, at cost 1.722. I did not produce those numbers and they are not
part of my 10 evaluations. I used the note as a starting hint and spent my
first evaluation confirming it (1.7217). So the chosen gains are inherited from
that earlier run, not found by me from scratch.

## What I did with the other nine evaluations

All nine were a local search around that point.

| call | kp | ki | kd | cost |
|---|---|---|---|---|
| 1 | 3.71 | 1.44 | 2.69 | 1.7217 |
| 2 | 3.71 | 1.90 | 2.69 | 2.1156 |
| 3 | 4.60 | 1.44 | 2.69 | 2.5663 |
| 4 | 3.71 | 1.44 | 3.20 | 2.1677 |
| 5 | 3.71 | 1.20 | 2.69 | 2.5318 |
| 6 | 3.20 | 1.44 | 2.69 | 2.0113 |
| 7 | 3.71 | 1.44 | 2.30 | 2.4496 |
| 8 | 3.71 | 1.52 | 2.75 | 1.7810 |
| 9 | 3.95 | 1.40 | 2.75 | 1.9111 |
| 10 | 3.55 | 1.47 | 2.66 | 1.7623 |

Calls 2 to 7 moved one gain at a time, up and down. Every move raised the cost.
Calls 8 to 10 were smaller combined moves (towards the minimum a quadratic fit
of calls 2 to 7 suggested, then two kp/ki trades). All three were also worse,
by 0.04 to 0.19.

## What this does and does not show

- No point I tried beats the inherited one, so I kept it.
- The search was local only. I did not test regions far from the note's point,
  so I cannot say it is the global optimum.
- The cost rises steeply and unevenly on both sides of each axis, which fits a
  narrow or kinked minimum (the overshoot penalty is a likely cause). A better
  point within about 0.1 of the chosen gains is possible and untested.
- I read `evaluate.py` but did not call its cost function outside the logged
  10 evaluations.
