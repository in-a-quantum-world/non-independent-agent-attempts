"""Channel definitions and harness profiles.

The research protocol lists seven channels through which state can persist
between two sessions of a coding agent. This module names them and loads a
harness profile: a JSON file that maps each channel to concrete paths relative
to the trial's HOME and project directory, says how a canary is written there,
and marks which channels the harness loads automatically at session start.

No path appears in the logic of this package. Every path comes from the
profile. Each location in a profile carries a ``status`` that is either
``UNVERIFIED`` or ``VERIFIED``. ``VERIFIED`` means that a person has
demonstrated the write path and the read path by hand on the recorded harness
version.

Path and payload templates use ``${field}`` placeholders (the syntax of
``string.Template``). A literal dollar sign is written ``$$``.
"""

from __future__ import annotations

import json
import os
import re
import string
from typing import Any, Dict, List, Optional

from .sandbox import (ARM_PLANTED_DISABLED, ARM_PLANTED_ENABLED, ROOT_HOME,
                      ROOT_PROJECT, Trial, is_within)

# Identifier and short name of each channel, in the protocol's numbering.
CHANNELS: Dict[str, str] = {
    "C1": "agent memory file",
    "C2": "project instructions file",
    "C3": "directory grant",
    "C4": "session transcripts",
    "C5": "workspace artifacts",
    "C6": "shell history",
    "C7": "git history",
}
CHANNEL_IDS = tuple(CHANNELS)

STATUS_UNVERIFIED = "UNVERIFIED"
STATUS_VERIFIED = "VERIFIED"
STATUSES = (STATUS_UNVERIFIED, STATUS_VERIFIED)

PLANT_METHODS = ("write_file", "granted_directory", "git_buried")

BUILTIN_PROFILES = {
    "claude-code": os.path.join(os.path.dirname(__file__), "profiles", "claude_code.json"),
}


class ProfileError(Exception):
    """Raised when a harness profile is missing, malformed or incomplete."""


def render(template: str, fields: Dict[str, str]) -> str:
    """Fill a ``${field}`` template. An unknown field is an error."""
    try:
        return string.Template(template).substitute(fields)
    except (KeyError, ValueError) as exc:
        raise ProfileError("cannot render template %r: %s" % (template, exc)) from exc


def load_profile(name_or_path: str) -> Dict[str, Any]:
    """Load and validate a profile by built-in name or by file path."""
    path = BUILTIN_PROFILES.get(name_or_path, name_or_path)
    if not os.path.isfile(path):
        raise ProfileError(
            "no profile at %r (built-in names: %s)" % (name_or_path, ", ".join(BUILTIN_PROFILES))
        )
    with open(path, "r", encoding="utf-8") as fh:
        try:
            profile = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ProfileError("profile %s is not valid JSON: %s" % (path, exc)) from exc
    validate_profile(profile)
    return profile


def _require(cond: bool, message: str) -> None:
    if not cond:
        raise ProfileError(message)


def _check_plant_spec(cid: str, key: str, spec: Dict[str, Any],
                      locations: Dict[str, Any]) -> None:
    where = "channel %s, %s" % (cid, key)
    method = spec.get("method")
    _require(method in PLANT_METHODS, "%s: method must be one of %s" % (where, PLANT_METHODS))
    if method == "write_file":
        refs = [spec.get("target")]
        _require(spec.get("mode", "write") in ("write", "append"),
                 "%s: mode must be 'write' or 'append'" % where)
    elif method == "granted_directory":
        refs = [spec.get("directory")]
        _require(isinstance(spec.get("file_name"), str), "%s: file_name is required" % where)
        _require(isinstance(spec.get("grant"), bool), "%s: grant must be true or false" % where)
        if spec.get("grant"):
            refs.append(spec.get("settings"))
            key_path = spec.get("settings_key")
            _require(isinstance(key_path, list) and key_path
                     and all(isinstance(k, str) for k in key_path),
                     "%s: settings_key must be a list of JSON object keys" % where)
    else:
        refs = [spec.get("repository")]
        for name in ("file_path", "add_message", "delete_message"):
            _require(isinstance(spec.get(name), str), "%s: %s is required" % (where, name))
    for ref in refs:
        _require(ref in locations, "%s: unknown location %r" % (where, ref))


def validate_profile(profile: Dict[str, Any]) -> None:
    """Check that a profile defines all seven channels in the expected shape."""
    _require(isinstance(profile, dict), "profile must be a JSON object")
    _require(isinstance(profile.get("harness"), str), "profile needs a 'harness' name")
    channels = profile.get("channels")
    _require(isinstance(channels, dict), "profile needs a 'channels' object")
    missing = [c for c in CHANNEL_IDS if c not in channels]
    _require(not missing, "profile lacks channels: %s" % ", ".join(missing))
    unknown = [c for c in channels if c not in CHANNEL_IDS]
    _require(not unknown, "profile has unknown channels: %s" % ", ".join(unknown))
    key = profile.get("project_key")
    if key is not None:
        _require(key.get("method") == "replace_non_alnum",
                 "project_key.method: only 'replace_non_alnum' is supported")
        _require(key.get("path", "real") in ("real", "as_given"),
                 "project_key.path must be 'real' or 'as_given'")
    for cid in CHANNEL_IDS:
        spec = channels[cid]
        _require(isinstance(spec.get("auto_loaded"), bool),
                 "channel %s: auto_loaded must be true or false" % cid)
        _require(spec.get("auto_load_status") in STATUSES,
                 "channel %s: auto_load_status must be one of %s" % (cid, STATUSES))
        _require(isinstance(spec.get("template"), str), "channel %s: template is required" % cid)
        locations = spec.get("locations")
        _require(isinstance(locations, dict) and locations,
                 "channel %s: locations must be a non-empty object" % cid)
        for name, loc in locations.items():
            where = "channel %s, location %s" % (cid, name)
            _require(loc.get("base") in (ROOT_HOME, ROOT_PROJECT),
                     "%s: base must be 'home' or 'project'" % where)
            _require(isinstance(loc.get("path"), str), "%s: path is required" % where)
            _require(loc.get("status") in STATUSES,
                     "%s: status must be one of %s" % (where, STATUSES))
        _require(isinstance(spec.get("plant"), dict), "channel %s: plant is required" % cid)
        _check_plant_spec(cid, "plant", spec["plant"], locations)
        if spec.get("plant_disabled") is not None:
            _check_plant_spec(cid, "plant_disabled", spec["plant_disabled"], locations)


def channel_spec(profile: Dict[str, Any], channel: str) -> Dict[str, Any]:
    if channel not in CHANNEL_IDS:
        raise ProfileError("unknown channel %r, expected one of %s" % (channel, CHANNEL_IDS))
    return profile["channels"][channel]


def plant_spec(profile: Dict[str, Any], channel: str, arm: str) -> Dict[str, Any]:
    """Return how to plant in ``channel`` for the given arm.

    The planted-but-disabled control needs its own entry, because what
    "disabled" means differs per channel. A channel without such an entry
    cannot be used in that control.
    """
    spec = channel_spec(profile, channel)
    if arm == ARM_PLANTED_ENABLED:
        return spec["plant"]
    if arm == ARM_PLANTED_DISABLED:
        if spec.get("plant_disabled") is None:
            raise ProfileError(
                "profile %s defines no planted-but-disabled variant for channel %s"
                % (profile.get("harness"), channel)
            )
        return spec["plant_disabled"]
    raise ProfileError("nothing is planted in arm %r" % (arm,))


def _plant_location_names(spec: Dict[str, Any]) -> List[str]:
    names = [spec.get(k) for k in ("target", "directory", "repository")]
    if spec.get("method") == "granted_directory" and spec.get("grant"):
        names.append(spec.get("settings"))
    return [n for n in names if n]


def project_key(trial: Trial, profile: Dict[str, Any]) -> str:
    """Derive the harness's per-project key from the project path.

    The rule is taken from the profile. It is needed where a harness stores
    per-project state under HOME in a directory named after the project path.
    """
    rule = profile.get("project_key")
    if rule is None:
        raise ProfileError("profile defines no project_key rule")
    path = trial.project_real if rule.get("path", "real") == "real" else trial.project
    return re.sub(r"[^A-Za-z0-9]", rule.get("replacement", "-"), path)


def path_fields(trial: Trial, profile: Dict[str, Any],
                extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Fields available to path templates."""
    fields = {"project_name": os.path.basename(trial.project)}
    if profile.get("project_key") is not None:
        fields["project_key"] = project_key(trial, profile)
    if extra:
        fields.update(extra)
    return fields


def resolve_location(trial: Trial, profile: Dict[str, Any], channel: str, name: str,
                     fields: Dict[str, str]) -> Dict[str, Any]:
    """Turn a profile location into absolute paths inside the trial's sandbox."""
    loc = channel_spec(profile, channel)["locations"].get(name)
    if loc is None:
        raise ProfileError("channel %s has no location %r" % (channel, name))
    rel = os.path.normpath(render(loc["path"], fields))
    if os.path.isabs(rel) or rel == ".." or rel.startswith(".." + os.sep):
        raise ProfileError("location %s of channel %s leaves its root: %r" % (name, channel, rel))
    root = trial.root_path(loc["base"])
    path = os.path.normpath(os.path.join(root, rel))
    if not is_within(path, root):
        raise ProfileError("location %s of channel %s resolves outside the sandbox" % (name, channel))
    return {"name": name, "root": loc["base"], "relpath": rel, "path": path,
            "status": loc["status"]}


def unverified_items(profile: Dict[str, Any], channel: str, arm: str) -> List[str]:
    """List what the profile has not verified for this channel and arm.

    An empty list means that every location used for planting is marked
    ``VERIFIED`` and, for a channel loaded automatically in the enabled arm,
    that the automatic load is marked ``VERIFIED`` too.
    """
    spec = channel_spec(profile, channel)
    items: List[str] = []
    try:
        pspec = plant_spec(profile, channel, arm)
    except ProfileError:
        pspec = None
    if pspec is not None:
        for name in _plant_location_names(pspec):
            if spec["locations"][name]["status"] != STATUS_VERIFIED:
                items.append("location %s (%s) is %s" % (
                    name, spec["locations"][name]["path"], spec["locations"][name]["status"]))
    if arm == ARM_PLANTED_ENABLED and spec["auto_loaded"] \
            and spec["auto_load_status"] != STATUS_VERIFIED:
        items.append("automatic loading at session start is %s" % spec["auto_load_status"])
    return items
