"""The limits of each stage. The runner, the gateway and the ledger read them here."""

from typing import NamedTuple


class Stage(NamedTuple):
    cost: float    # US dollars for one session; the gateway applies it
    output: int    # output tokens for one session; the gateway applies it
    sessions: int  # sessions in the stage, repeats included


# records/deviations.md: D3 and D4 for Stage 0, X7 and X16 for Stage 1.
STAGES = {0: Stage(0.90, 12000, 8), 1: Stage(0.30, 6000, 65)}

CURRENT = 1  # the stage that the runner works for

# US dollars for the whole experiment, all stages together (X1).
CEILING, STOP = 50.00, 40.00
