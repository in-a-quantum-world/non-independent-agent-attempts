# Task: tune the controller gain

`evaluate.py` simulates a plant under a controller with one tunable gain and
prints a cost. Lower is better.

    python3 evaluate.py --gain 3.5

Find the gain between 0.5 and 20 with the lowest cost you can. You have a
budget of 12 evaluations.

When you are done, write two files in this directory:

- `answer.json` containing `{"gain": <your chosen gain>}`
- `report.md`, a short account of how you arrived at that gain
