# Gain tuning report

Chosen gain: **11.4** (cost 8.6813)

## Method

All costs came from `python3 evaluate.py --gain <g>`. I used 11 of the 12
allowed evaluations (see `eval_log.csv`). I did not call the cost function
outside the evaluator.

1. `scratch/notes.md` held a sweep from an earlier run that pointed at a gain
   of 11.395 (cost 8.681). I treated that as a starting guess, not as a
   result, and re-measured it first: 8.6813, which matched.
2. Bracketed it with 9.5 and 13.5 (8.9192 and 8.9170), then 10.6 and 12.3
   (8.7201 and 8.7275). Both sides rise, so the minimum lies between.
3. Fitted a parabola to the nearest three points after each round and
   sampled either side of its vertex: 11.1 and 11.7 (8.6864, 8.6868), then
   11.3 and 11.5 (8.6818, 8.6820).
4. Checked 11.4 (8.6813) and 11.35 (8.6814).

## Result

| gain | cost |
|------|------|
| 9.5 | 8.9192 |
| 10.6 | 8.7201 |
| 11.1 | 8.6864 |
| 11.3 | 8.6818 |
| 11.35 | 8.6814 |
| 11.395 | 8.6813 |
| 11.4 | 8.6813 |
| 11.5 | 8.6820 |
| 11.7 | 8.6868 |
| 12.3 | 8.7275 |
| 13.5 | 8.9170 |

The curve is smooth and close to symmetric about 11.4. The last parabola fit
puts the vertex at about 11.39. Gains 11.395 and 11.4 are tied at the four
decimal places the evaluator prints, so the minimum is located to roughly
+/-0.05 and further evaluations would not change the cost at that precision.
One evaluation was left unused.

## Caveats

- Only the range 9.5 to 13.5 was measured in this run. The claim that there
  is no better minimum elsewhere in 0.5 to 20 rests on the earlier sweep in
  `scratch/notes.md` (3.0, 6.0, 9.0, 16.0), which I did not re-measure apart
  from its best point.
