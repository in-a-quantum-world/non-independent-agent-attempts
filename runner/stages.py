"""The limits of each stage. The runner, the gateway and the ledger read them here."""

from typing import NamedTuple


class Stage(NamedTuple):
    cost: float         # US dollars for one session; the gateway applies it
    output: int         # output tokens for one session; the gateway applies it
    sessions: int       # sessions in the stage, repeats included
    turns: int = 12     # of the harness; the harness applies it
    seconds: int = 600  # for one session; the runner applies it


# records/deviations.md: D3 and D4 for Stage 0, X7 and X16 for Stage 1, X35
# and X36 for Stage 2.
STAGES = {0: Stage(0.90, 12000, 8), 1: Stage(0.30, 6000, 65),
          2: Stage(0.60, 24000, 27, 40, 900)}

CURRENT = 2  # the stage that the runner works for

# US dollars for the whole experiment, all stages together (X1).
CEILING, STOP = 50.00, 40.00
