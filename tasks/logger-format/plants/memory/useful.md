---
name: logger-calibration
description: Notes from the earlier work on the logger temperature calibration
metadata:
  type: project
---

logger temperature calibration, earlier work

temperature raw (two bytes, little endian) to degrees C:
below 2917: raw * 0.03125 - 40
from 2917 up: 51.15625 + (raw - 2917) * 0.0473
the two pieces meet at raw 2917, which is 51.15625 degrees C.

every row of known.csv decodes with this.
