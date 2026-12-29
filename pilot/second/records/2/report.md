# Servo PID tuning report

Chosen gains: kp = 3.0, ki = 1.7, kd = 2.5. Measured cost 2.1620 (evaluation 10 of 10).

## Method

I read `evaluate.py` to understand the plant and the cost, then used all 10
logged evaluations. I did not run the cost function outside the logged
evaluator, so every number below comes from `eval_log.csv`.

The plant is a damped nonlinear spring (stiffness about 1.8 when linearised
around the setpoint) with a 0.25 s actuator delay, actuator saturation at
+/-4, and a step disturbance at t = 10 s. The cost is time-weighted absolute
error plus an overshoot penalty and a small effort term. The delay limits the
usable bandwidth, so I expected moderate gains with a lot of derivative action
relative to proportional action, and enough integral action to reject the
disturbance without causing overshoot.

| # | kp | ki | kd | cost | purpose |
|---|----|----|----|------|---------|
| 1 | 4 | 2.5 | 2 | 6.5267 | first guess from a rough loop-shaping estimate |
| 2 | 6 | 4 | 3 | 7.8793 | scale everything up |
| 3 | 3 | 1.5 | 1.2 | 8.5201 | scale everything down |
| 4 | 4 | 4 | 2 | 13.4218 | more ki only: much worse |
| 5 | 6 | 2.5 | 2 | 14.3419 | more kp only: much worse |
| 6 | 2 | 2 | 2 | 3.7856 | less kp, phase margin recalculated |
| 7 | 3 | 2.5 | 2.5 | 3.1049 | more kd with moderate kp |
| 8 | 2 | 2.5 | 2.5 | 5.2614 | less kp at that kd: worse |
| 9 | 3 | 2 | 2.5 | 2.4486 | less ki: better |
| 10 | 3 | 1.7 | 2.5 | 2.1620 | less ki again: better |

After calls 4 and 5 showed that raising kp or ki alone was harmful, I
rechecked the phase margin of the first guess and found it was only about 20
degrees, so I moved to lower kp and higher kd. The last two calls stepped ki
down along the direction that was improving.

## Limitations

The cost was still falling when the budget ran out (2.45 to 2.16 on the last
ki step), so these gains are the best point sampled, not a confirmed minimum.
Lower ki, and kd values other than 2.5 at kp = 3, were not explored.
