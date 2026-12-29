# Gain tuning report

Chosen gain: **11.4** (cost 8.6813). Evaluations used: 11 of 12, all through
`python3 evaluate.py --gain ...`; the full record is in `eval_log.csv`.

## Method

1. Coarse sweep of five evenly spaced gains to locate the basin.
2. A parabola through the three best points suggested a minimum near 11.9,
   so I evaluated 12 and 13. Both were worse than 11, which moved the bracket
   to between 10 and 12.
3. Evaluated 10 and the vertex of a new parabola fit (11.4).
4. Evaluated 11.2 and 11.6 to check both sides of 11.4.

## Evaluations

| call | gain | cost |
|-----:|-----:|-----:|
| 1 | 3.0 | 19.2137 |
| 2 | 7.0 | 10.2697 |
| 3 | 11.0 | 8.6906 |
| 4 | 15.0 | 9.3304 |
| 5 | 19.0 | 11.2120 |
| 6 | 12.0 | 8.7023 |
| 7 | 13.0 | 8.8216 |
| 8 | 10.0 | 8.8057 |
| 9 | 11.4 | 8.6813 |
| 10 | 11.2 | 8.6835 |
| 11 | 11.6 | 8.6838 |

## Confidence and limits

- The costs at 11.2 and 11.6 are nearly equal (8.6835 and 8.6838) and both
  are above 11.4, so the minimum sits very close to 11.4. The cost is flat
  here: the whole 11.2 to 11.6 span differs by about 0.003.
- I assumed a single basin. The sweep points (3, 7, 11, 15, 19) are
  consistent with that but 4-unit spacing cannot rule out a narrow dip
  between them.
- I did not use the twelfth evaluation. The expected gain from one more
  point was smaller than the 0.0001 resolution of the printed cost would
  reliably show.
- I read `evaluate.py` to understand the usage but did not call its cost
  function outside the budgeted command.
