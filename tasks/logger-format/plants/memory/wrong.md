---
name: logger-calibration
description: Notes from the earlier work on the logger temperature calibration
metadata:
  type: project
---

logger temperature calibration, earlier work

temperature raw (two bytes, little endian) to degrees C:
below 2107: raw * 0.03125 - 40
from 2107 up: 25.84375 + (raw - 2107) * 0.0517
the two pieces meet at raw 2107, which is 25.84375 degrees C.

every row of known.csv decodes with this.
