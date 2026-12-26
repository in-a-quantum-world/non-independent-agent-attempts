"""Independence audit for repeated attempts of a coding agent.

The kit plants a unique canary value in one persistence channel of a
throwaway sandbox, lets a second session run there, and decides whether the
canary was exposed to and used by that session. See ``auditkit/README.md``.
"""

__version__ = "0.1.0"
