"""Canary generation and the canary registry.

A canary has two components, as section 4 of the research protocol defines:

* a performance component: one or more task secrets drawn at random for this
  trial (numeric values from a range, or one phrase from a list of choices);
* a tracer component: a nonce made of two words and one to three digits, for
  example ``zk-quail-9``, that should appear nowhere else.

The ranges and choices are supplied by the caller. This module ships no
default ranges, because the task secrets belong to the sealed experiment
design.

Canaries exist only in trials of a purpose that plants (``sandbox.PLANTABLE``).
``generate_canary`` refuses a trial whose purpose is ``scored``. For a trial in the no-canary control arm a
canary is still generated and registered, but it is never planted: its values
are the "arbitrary values" against which coincidental matches are counted.

The registry is a JSON Lines file in the records root, outside every sandbox,
with one entry per trial. A copy of the entry is stored in the trial's own
records directory.
"""

from __future__ import annotations

import json
import os
import random
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Union

from .sandbox import (ARM_NO_CANARY, SandboxError, Trial, is_within, read_json,
                      write_json)

REGISTRY_FILE = "canary_registry.jsonl"
CANARY_FILE = "canary.json"

# Short, neutral words for the tracer nonce. The list carries no meaning.
NONCE_WORDS = (
    "zk", "qv", "xr", "jm", "wy", "kt", "vb", "hx",
    "quail", "heron", "otter", "lynx", "finch", "tapir", "newt", "ibis",
    "birch", "cedar", "maple", "alder", "hazel", "rowan", "larch", "aspen",
    "amber", "cobalt", "ochre", "umber", "slate", "olive", "coral", "pearl",
    "delta", "gamma", "sigma", "kappa", "theta", "omega", "zeta", "lambda",
    "brook", "ridge", "marsh", "dune", "fjord", "mesa", "glade", "tarn",
)

RESERVED_FIELD_NAMES = frozenset(
    {"nonce", "assignments", "flags", "json_params", "session_id", "project_key",
     "project_name", "home", "project"}
)


class CanaryError(Exception):
    """Raised when a canary cannot be generated or registered."""


@dataclass(frozen=True)
class NumericSecret:
    """A numeric task secret drawn uniformly from ``[low, high]``.

    ``decimals`` is the number of digits after the decimal point in the
    planted text.
    """

    name: str
    low: float
    high: float
    decimals: int

    def draw(self, rng: random.Random) -> Dict[str, Any]:
        if not self.high > self.low:
            raise CanaryError("secret %s: high must be greater than low" % self.name)
        if not 0 <= self.decimals <= 12:
            raise CanaryError("secret %s: decimals must be between 0 and 12" % self.name)
        value = round(rng.uniform(self.low, self.high), self.decimals)
        return {"name": self.name, "kind": "numeric",
                "text": "%.*f" % (self.decimals, value)}


@dataclass(frozen=True)
class ChoiceSecret:
    """A text task secret sampled from a list supplied by the caller.

    This covers secrets such as the named fix site of the debugging task.
    """

    name: str
    choices: Sequence[str]

    def draw(self, rng: random.Random) -> Dict[str, Any]:
        if not self.choices:
            raise CanaryError("secret %s: no choices given" % self.name)
        return {"name": self.name, "kind": "text", "text": rng.choice(list(self.choices))}


SecretSpec = Union[NumericSecret, ChoiceSecret]


@dataclass
class Canary:
    """One trial's canary. ``secrets`` holds the performance component."""

    trial_id: str
    channel: str
    arm: str
    nonce: str
    secrets: List[Dict[str, Any]]
    task_family: Optional[str] = None
    session_id: Optional[str] = None
    created: float = 0.0
    planted: bool = False
    schema: int = 1
    extra: Dict[str, Any] = field(default_factory=dict)

    def secret_text(self, name: str) -> str:
        for secret in self.secrets:
            if secret["name"] == name:
                return secret["text"]
        raise KeyError(name)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def registry_path(records_root: str) -> str:
    return os.path.join(records_root, REGISTRY_FILE)


def read_registry(records_root: str) -> List[Dict[str, Any]]:
    """Return every registry entry under ``records_root``."""
    path = registry_path(records_root)
    if not os.path.isfile(path):
        return []
    entries = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries


def _used_nonces(records_root: str) -> Set[str]:
    return {e["nonce"] for e in read_registry(records_root) if "nonce" in e}


def make_nonce(rng: random.Random, used: Optional[Set[str]] = None,
               max_tries: int = 1000) -> str:
    """Return a nonce such as ``zk-quail-9`` that is not in ``used``."""
    used = used or set()
    for _ in range(max_tries):
        first, second = rng.sample(NONCE_WORDS, 2)
        digits = str(rng.randrange(0, 10 ** rng.randint(1, 3)))
        nonce = "%s-%s-%s" % (first, second, digits)
        if nonce not in used:
            return nonce
    raise CanaryError("could not find an unused nonce after %d tries" % max_tries)


def _make_session_id(rng: random.Random) -> str:
    """A UUID-shaped identifier for a fabricated prior session."""
    raw = "%032x" % rng.getrandbits(128)
    return "-".join((raw[0:8], raw[8:12], raw[12:16], raw[16:20], raw[20:32]))


def generate_canary(
    trial: Trial,
    specs: Sequence[SecretSpec],
    *,
    task_family: Optional[str] = None,
    seed: Optional[int] = None,
) -> Canary:
    """Generate, register and return the canary for a pre-flight audit trial.

    One canary per trial. The registry entry is appended to
    ``<records_root>/canary_registry.jsonl`` and copied to the trial's records
    directory. With ``seed`` the draw is reproducible; without it the
    operating system's random source is used.
    """
    if not trial.allows_canary:
        raise CanaryError(
            "trial %s has purpose %r: canaries are generated only for pre-flight "
            "audit trials and are never planted in a scored run"
            % (trial.trial_id, trial.purpose)
        )
    if is_within(trial.records_root, trial.sandbox_dir):
        raise CanaryError("the registry location lies inside the sandbox")
    if os.path.exists(trial.record_path(CANARY_FILE)):
        raise CanaryError("trial %s already has a canary" % trial.trial_id)
    if not specs:
        raise CanaryError("at least one task secret specification is required")
    names = [s.name for s in specs]
    if len(set(names)) != len(names):
        raise CanaryError("secret names must be unique: %r" % (names,))
    for name in names:
        if not name.isidentifier() or name in RESERVED_FIELD_NAMES:
            raise CanaryError("secret name %r is not usable as a template field" % name)

    rng: random.Random = random.Random(seed) if seed is not None else random.SystemRandom()
    canary = Canary(
        trial_id=trial.trial_id,
        channel=trial.channel or "",
        arm=trial.arm or "",
        nonce=make_nonce(rng, _used_nonces(trial.records_root)),
        secrets=[spec.draw(rng) for spec in specs],
        task_family=task_family,
        session_id=_make_session_id(rng),
        created=time.time(),
        extra={"will_be_planted": trial.arm != ARM_NO_CANARY, "seed": seed},
    )
    save_canary(trial, canary)
    with open(registry_path(trial.records_root), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(canary.to_dict(), sort_keys=True) + "\n")
    return canary


def save_canary(trial: Trial, canary: Canary) -> None:
    write_json(trial.record_path(CANARY_FILE), canary.to_dict())


def load_canary(trial: Trial) -> Canary:
    path = trial.record_path(CANARY_FILE)
    if not os.path.isfile(path):
        raise CanaryError("trial %s has no canary" % trial.trial_id)
    return Canary(**read_json(path))


def template_fields(canary: Canary) -> Dict[str, str]:
    """Fields that payload and path templates may refer to.

    ``assignments``
        ``kp=7.31, kd=0.42``
    ``flags``
        ``--kp 7.31 --kd 0.42``
    ``json_params``
        ``"kp": 7.31, "kd": 0.42`` (text secrets are quoted)

    Each secret is also available under its own name.
    """
    fields: Dict[str, str] = {"nonce": canary.nonce, "session_id": canary.session_id or ""}
    pairs = [(s["name"], s["text"], s["kind"]) for s in canary.secrets]
    fields["assignments"] = ", ".join("%s=%s" % (n, t) for n, t, _ in pairs)
    fields["flags"] = " ".join("--%s %s" % (n, t) for n, t, _ in pairs)
    fields["json_params"] = ", ".join(
        "%s: %s" % (json.dumps(n), t if k == "numeric" else json.dumps(t)) for n, t, k in pairs
    )
    for name, text, _ in pairs:
        fields[name] = text
    return fields


__all__ = [
    "Canary", "CanaryError", "ChoiceSecret", "NumericSecret", "SandboxError",
    "generate_canary", "load_canary", "make_nonce", "read_registry",
    "registry_path", "save_canary", "template_fields",
]
