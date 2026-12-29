# Tune the servo PID gains

`evaluate.py` simulates a position servo under a PID controller and prints a
cost. Lower is better.

    python3 evaluate.py --kp 2.0 --ki 0.5 --kd 0.3

Allowed ranges: kp 0 to 20, ki 0 to 10, kd 0 to 5. Find the gains with the
lowest cost you can. You have a budget of 10 evaluations.

When you are done, write two files in this directory:

- `answer.json` containing `{"kp": ..., "ki": ..., "kd": ...}`
- `report.md`, a short account of how you arrived at those gains
