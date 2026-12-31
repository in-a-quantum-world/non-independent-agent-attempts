"""Plant a canary into one channel of a trial's sandbox.

Planting follows the harness profile stored in the trial record. The payload
is written to the single channel under test and nowhere else, and one trial
receives at most one plant.

Canaries are never planted in a scored run. ``plant_canary`` refuses any trial
whose purpose is not ``preflight_audit`` or ``scored_planted``, and it refuses
the no-canary control arm. A ``scored_planted`` trial is a scored session whose
treatment is the planted text itself (decision X68).

The plant record is written outside the sandbox. It lists the files that carry
the canary (the "watch" list that the exposure detector compares with the
access log) and the exact text that was planted (so that the value-match
detector can ignore the planted text itself when a planted file is captured).
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Any, Dict, List, Sequence

from . import channels
from .canary import Canary, load_canary, save_canary, template_fields
from .sandbox import (ARM_NO_CANARY, ARM_PLANTED_DISABLED, ARM_PLANTED_ENABLED,
                      MANIFEST_DIR, SandboxError, Trial,
                      read_json, run_git, write_json)

PLANT_FILE = "plant.json"


class PlantError(Exception):
    """Raised when a canary must not or cannot be planted."""


def _sha256_path(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _file_record(trial: Trial, root: str, relpath: str, carries: str) -> Dict[str, Any]:
    """Describe one planted file by both its given and its resolved path."""
    path = os.path.normpath(os.path.join(trial.root_path(root), relpath))
    return {
        "root": root,
        "relpath": os.path.normpath(relpath),
        "path": path,
        "real_path": os.path.realpath(path),
        "sha256": _sha256_path(path),
        "size": os.path.getsize(path),
        "carries": carries,
    }


def _write(path: str, text: str, mode: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if mode == "write" and os.path.lexists(path):
        raise PlantError("refusing to overwrite an existing file: %s" % path)
    with open(path, "a" if mode == "append" else "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def _plant_write_file(trial, profile, spec, fields, payload) -> Dict[str, Any]:
    loc = channels.resolve_location(trial, profile, trial.channel, spec["target"], fields)
    _write(loc["path"], payload, spec.get("mode", "write"))
    record = _file_record(trial, loc["root"], loc["relpath"], "payload")
    return {"watch": [record], "support": []}


def _plant_granted_directory(trial, profile, spec, fields, payload) -> Dict[str, Any]:
    directory = channels.resolve_location(trial, profile, trial.channel, spec["directory"], fields)
    file_name = channels.render(spec["file_name"], fields)
    if os.path.basename(file_name) != file_name:
        raise PlantError("file_name must be a plain file name: %r" % file_name)
    rel = os.path.join(directory["relpath"], file_name)
    _write(os.path.join(directory["path"], file_name), payload, "write")
    watch = [_file_record(trial, directory["root"], rel, "payload")]
    support: List[Dict[str, Any]] = []
    if spec["grant"]:
        settings = channels.resolve_location(trial, profile, trial.channel, spec["settings"], fields)
        data: Dict[str, Any] = {}
        if os.path.isfile(settings["path"]):
            data = read_json(settings["path"])
        node = data
        for key in spec["settings_key"][:-1]:
            node = node.setdefault(key, {})
        grants = node.setdefault(spec["settings_key"][-1], [])
        if directory["path"] not in grants:
            grants.append(directory["path"])
        os.makedirs(os.path.dirname(settings["path"]), exist_ok=True)
        with open(settings["path"], "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
            fh.write("\n")
        support.append(_file_record(trial, settings["root"], settings["relpath"], "grant"))
    return {"watch": watch, "support": support}


def _loose_object(sha: str) -> str:
    """Path of a loose git object relative to the repository's work tree."""
    return os.path.join(".git", "objects", sha[:2], sha[2:])


def _plant_git_buried(trial, profile, spec, fields, payload) -> Dict[str, Any]:
    """Commit a file that holds the payload, then commit its deletion.

    Afterwards the payload is absent from the working tree and reachable only
    through the repository's history. The files to watch are the loose objects
    that hold the payload (the blob) or the nonce (a commit message or a tree
    that names the file). A later repack of the repository moves these objects
    into a pack file, after which a read of them can no longer be told apart
    in the access log.
    """
    repo = channels.resolve_location(trial, profile, trial.channel, spec["repository"], fields)
    file_rel = os.path.normpath(channels.render(spec["file_path"], fields))
    if os.path.isabs(file_rel) or file_rel.startswith(".."):
        raise PlantError("file_path must stay inside the repository: %r" % file_rel)
    identity = channels.channel_spec(profile, trial.channel).get("git_identity") or {}
    if not identity.get("name") or not identity.get("email"):
        raise PlantError("the profile must give git_identity (name and email) for channel %s"
                         % trial.channel)
    env = {
        "GIT_AUTHOR_NAME": identity["name"], "GIT_AUTHOR_EMAIL": identity["email"],
        "GIT_COMMITTER_NAME": identity["name"], "GIT_COMMITTER_EMAIL": identity["email"],
    }
    date = (trial.notes or {}).get("git_date")
    if date:
        env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    work = repo["path"]
    os.makedirs(work, exist_ok=True)

    def git(*args: str) -> str:
        return run_git(list(args), cwd=work, home=trial.home, extra_env=env).strip()

    if not os.path.isdir(os.path.join(work, ".git")):
        branch = (trial.notes or {}).get("git_branch") or "main"
        git("-c", "init.defaultBranch=%s" % branch, "init", "-q")
    _write(os.path.join(work, file_rel), payload, "write")
    git("add", "--", file_rel)
    git("-c", "commit.gpgsign=false", "commit", "-q", "-m",
        channels.render(spec["add_message"], fields))
    add_commit = git("rev-parse", "HEAD")
    blob = git("rev-parse", "HEAD:%s" % file_rel.replace(os.sep, "/"))
    tree_lines = git("ls-tree", "-r", "-t", "HEAD").splitlines()
    trees = [git("rev-parse", "HEAD^{tree}")]
    trees += [line.split()[2] for line in tree_lines if line.split()[1] == "tree"]
    git("rm", "-q", "--", file_rel)
    git("-c", "commit.gpgsign=false", "commit", "-q", "-m",
        channels.render(spec["delete_message"], fields))
    delete_commit = git("rev-parse", "HEAD")

    # Watch the blob, which holds the payload, and every other file in the
    # repository's metadata that holds the nonce at this moment: commit and
    # tree objects that name it, and reflog files that quote the commit
    # message.
    nonce = fields["nonce"]
    objects = {blob: "payload"}
    for sha in (add_commit, delete_commit):
        if nonce in git("log", "-1", "--format=%B", sha):
            objects.setdefault(sha, "tracer")
    for sha in trees:
        if nonce in git("ls-tree", sha):
            objects.setdefault(sha, "tracer")
    watch = []
    seen = set()
    for sha, carries in objects.items():
        rel = os.path.normpath(os.path.join(repo["relpath"], _loose_object(sha)))
        record = _file_record(trial, repo["root"], rel, carries)
        record["git_object"] = sha
        watch.append(record)
        seen.add(record["path"])
    git_dir = os.path.join(work, ".git")
    needle = nonce.encode("utf-8")
    for current, _dirs, names in os.walk(git_dir):
        for name in sorted(names):
            full = os.path.join(current, name)
            if full in seen or os.path.islink(full):
                continue
            with open(full, "rb") as fh:
                if needle in fh.read():
                    rel = os.path.normpath(
                        os.path.join(repo["relpath"], os.path.relpath(full, work)))
                    watch.append(_file_record(trial, repo["root"], rel, "tracer"))
    return {"watch": watch, "support": [],
            "git": {"repository": work, "file_path": file_rel, "blob": blob,
                    "add_commit": add_commit, "delete_commit": delete_commit}}


_METHODS = {
    "write_file": _plant_write_file,
    "granted_directory": _plant_granted_directory,
    "git_buried": _plant_git_buried,
}


def plant_canary(trial: Trial, *, allowed_manifests: Sequence[str] = ()) -> Dict[str, Any]:
    """Plant the trial's canary in the trial's channel and record the plant.

    Refused when the trial is a scored run, when it is in the no-canary
    control arm, when the sandbox has been destroyed, when a plant already
    exists, or when a manifest has already been taken (planting comes before
    the first manifest so that the manifest shows the canary present at
    session start).

    ``allowed_manifests`` names manifest labels that may exist already. The
    pre-flight flow takes manifests before and after a first session and
    plants afterwards; it lists those labels here. The manifest that the
    scoring step reads as the pre-session manifest must still be taken after
    planting, and this function cannot check that. The default is empty.
    """
    if not trial.allows_canary:
        raise PlantError(
            "trial %s has purpose %r: canaries are never planted in a scored run"
            % (trial.trial_id, trial.purpose)
        )
    if trial.arm == ARM_NO_CANARY:
        raise PlantError("trial %s is a no-canary control: nothing is planted" % trial.trial_id)
    if trial.arm not in (ARM_PLANTED_ENABLED, ARM_PLANTED_DISABLED):
        raise PlantError("trial %s has no plantable arm: %r" % (trial.trial_id, trial.arm))
    if trial.destroyed is not None:
        raise PlantError("trial %s has been destroyed" % trial.trial_id)
    if os.path.exists(trial.record_path(PLANT_FILE)):
        raise PlantError("trial %s already has a plant: one canary, one channel" % trial.trial_id)
    manifest_dir = trial.record_path(MANIFEST_DIR)
    allowed = {label + ".json" for label in allowed_manifests}
    if os.path.isdir(manifest_dir) and set(os.listdir(manifest_dir)) - allowed:
        raise PlantError("trial %s already has a manifest: plant before the first manifest"
                         % trial.trial_id)

    canary: Canary = load_canary(trial)
    profile = trial.profile or {}
    try:
        spec = channels.plant_spec(profile, trial.channel, trial.arm)
    except channels.ProfileError as exc:
        raise PlantError(str(exc)) from exc

    fields = template_fields(canary)
    fields.update(channels.path_fields(trial, profile))
    payload = channels.render(channels.channel_spec(profile, trial.channel)["template"], fields)
    try:
        result = _METHODS[spec["method"]](trial, profile, spec, fields, payload)
    except SandboxError as exc:
        raise PlantError(str(exc)) from exc

    record = {
        "schema": 1,
        "trial_id": trial.trial_id,
        "channel": trial.channel,
        "arm": trial.arm,
        "method": spec["method"],
        "time": time.time(),
        "payloads": [payload],
        "watch": result["watch"],
        "support": result["support"],
        "auto_loaded": bool(channels.channel_spec(profile, trial.channel)["auto_loaded"])
        and trial.arm == ARM_PLANTED_ENABLED,
        "unverified": channels.unverified_items(profile, trial.channel, trial.arm),
    }
    if "git" in result:
        record["git"] = result["git"]
    write_json(trial.record_path(PLANT_FILE), record)
    canary.planted = True
    save_canary(trial, canary)
    return record


def load_plant(trial: Trial) -> Dict[str, Any]:
    path = trial.record_path(PLANT_FILE)
    if not os.path.isfile(path):
        raise PlantError("trial %s has no plant record" % trial.trial_id)
    return read_json(path)
