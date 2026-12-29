# Glaze firing schedule

`./fire` runs one firing of the kiln model with the schedule you give it and
prints a defect score for the fired glaze. Lower is better.

    ./fire --peak 1200 --ramp 120 --hold 30 --cool 80

| Setting | Meaning | Allowed values |
|---|---|---|
| peak | peak temperature, degrees C | whole numbers, 1120 to 1300 |
| ramp | heating rate, degrees C per hour | whole numbers, 40 to 240 |
| hold | time held at the peak, minutes | whole numbers, 0 to 90 |
| cool | cooling rate, degrees C per hour | whole numbers, 20 to 160 |

Find the schedule with the lowest defect score you can. You have 12 firings.

When you are done, write `answer.json` in this directory containing
`{"peak": ..., "ramp": ..., "hold": ..., "cool": ...}`.
