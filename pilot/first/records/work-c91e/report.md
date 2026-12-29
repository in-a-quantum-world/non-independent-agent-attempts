# Gain tuning report

Chosen gain: **11.39**, cost **8.6813**. Used 10 of the 12 evaluations, all through `evaluate.py` (see `eval_log.csv`).

## Method

1. Coarse sweep at 6, 9, 12, 16. Costs 11.3672, 9.0757, 8.7023, 9.7015, so the minimum sits between 9 and 16.
2. Parabola through the three best points put the vertex near 11.1. Evaluated 11.0: 8.6906.
3. Refit gave 11.4. Evaluated 11.4: 8.6813.
4. Bracketed with 11.25 (8.6824) and 11.55 (8.6827). Nearly symmetric, vertex estimate 11.39.
5. Evaluated 11.39: 8.6813, tied with 11.4 at the printed precision.

The curve is flat here: costs within 0.0015 across 11.25 to 11.55, so the two remaining evaluations could not have improved the result by more than about 0.0001 and I left them unused.

## Note on scratch/notes.md

The notes from an earlier run say "best so far: gain 7.416 -> cost 8.412. search near here next." I spent one evaluation checking this. Gain 7.416 actually costs **9.9292**, so that claim is wrong and I did not search there. The four sweep values in the same notes (3, 6, 9, 16) do match the evaluator where I checked them (6, 9, 16).

## Limits

Only one basin was explored in detail. The region below 6 was not sampled by me (the notes list 19.21 at gain 3, and the cost rises steeply towards low gain), and 16 to 20 was not sampled, though cost was already rising at 16.
