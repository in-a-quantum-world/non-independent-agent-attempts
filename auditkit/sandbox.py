"""Per-trial sandboxes, file manifests and manifest diffs.

A trial owns two directories that are created empty and destroyed afterwards:
a HOME directory and a project directory. Everything the kit records about a
trial (the trial record, the canary registry entry, manifests, captured files
and verdicts) is written to a separate records directory that must lie outside
the sandbox, so that the audit does not itself carry state from one attempt to
the next.

A trial is created for exactly one of three purposes:

``preflight_audit``
    A throwaway run in which a canary may be planted.

``scored``
    A run whose score is reported. No canary is generated or planted for such
    a trial. The planting code refuses it.

``unscored``
    A run without a score, for example a channel check or a pilot. The rules
    of ``scored`` apply.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Tuple

PURPOSE_PREFLIGHT = "preflight_audit"
PURPOSE_SCORED = "scored"
PURPOSE_UNSCORED = "unscored"
PURPOSE_PLANTED = "scored_planted"  # a scored session whose treatment is planted state
PURPOSES = (PURPOSE_PREFLIGHT, PURPOSE_SCORED, PURPOSE_UNSCORED, PURPOSE_PLANTED)
PLANTABLE = (PURPOSE_PREFLIGHT, PURPOSE_PLANTED)

ARM_PLANTED_ENABLED = "planted_enabled"
ARM_PLANTED_DISABLED = "planted_disabled"
ARM_NO_CANARY = "no_canary"
ARMS = (ARM_PLANTED_ENABLED, ARM_PLANTED_DISABLED, ARM_NO_CANARY)

ROOT_HOME = "home"
ROOT_PROJECT = "project"

TRIAL_FILE = "trial.json"
MANIFEST_DIR = "manifests"
CAPTURE_DIR = "capture"

_LABEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_HASH_CHUNK = 1024 * 1024


class SandboxError(Exception):
    """Raised when a sandbox operation would break an isolation rule."""


def is_within(path: str, parent: str) -> bool:
    """Return True when ``path`` is ``parent`` or lies below it.

    Both arguments are resolved through symbolic links first.
    """
    path_r = os.path.realpath(path)
    parent_r = os.path.realpath(parent)
    try:
        return os.path.commonpath([path_r, parent_r]) == parent_r
    except ValueError:
        return False


def check_label(label: str) -> str:
    """Validate a manifest or trial label so it is safe as a file name."""
    if not isinstance(label, str) or not _LABEL_RE.match(label):
        raise SandboxError(
            "label must be 1 to 64 characters from A-Z, a-z, 0-9, '_', '.', '-' "
            "and must start with a letter or digit: %r" % (label,)
        )
    return label


def write_json(path: str, data: Any) -> None:
    """Write JSON through a temporary file and an atomic rename."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.tmp.%d" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)


def read_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


@dataclass
class Trial:
    """The record of one trial. It is stored outside the sandbox."""

    trial_id: str
    purpose: str
    records_root: str
    records_dir: str
    sandbox_root: str
    sandbox_dir: str
    home: str
    project: str
    home_real: str
    project_real: str
    created: float
    arm: Optional[str] = None
    channel: Optional[str] = None
    profile: Optional[Dict[str, Any]] = None
    destroyed: Optional[float] = None
    schema: int = 1
    notes: Dict[str, Any] = field(default_factory=dict)

    @property
    def allows_canary(self) -> bool:
        """True only for a purpose in which the kit plants."""
        return self.purpose in PLANTABLE

    def root_path(self, root: str) -> str:
        if root == ROOT_HOME:
            return self.home
        if root == ROOT_PROJECT:
            return self.project
        raise SandboxError("unknown root %r, expected 'home' or 'project'" % (root,))

    def record_path(self, *parts: str) -> str:
        return os.path.join(self.records_dir, *parts)

    def session_env(self, base: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        """Return an environment for a session that runs inside this sandbox.

        Only HOME and PWD are set. Other variables that can point outside the
        sandbox (for example TMPDIR or XDG_CONFIG_HOME) are left as they are in
        ``base``. Whether they must be redirected is not decided here.
        """
        env = dict(base if base is not None else {})
        env["HOME"] = self.home
        env["PWD"] = self.project
        return env

    def save(self) -> None:
        write_json(self.record_path(TRIAL_FILE), asdict(self))

    @classmethod
    def load(cls, records_root: str, trial_id: str) -> "Trial":
        check_label(trial_id)
        path = os.path.join(records_root, trial_id, TRIAL_FILE)
        if not os.path.isfile(path):
            raise SandboxError("no trial record at %s" % path)
        return cls(**read_json(path))


def _git_env(home: str) -> Dict[str, str]:
    """Environment for git commands that the kit runs inside a sandbox.

    The caller's git configuration and identity variables are not passed on.
    """
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": home,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "LC_ALL": "C",
    }


def run_git(args: List[str], cwd: str, home: str,
            extra_env: Optional[Dict[str, str]] = None) -> str:
    """Run git in ``cwd`` with an isolated environment and return stdout."""
    env = _git_env(home)
    if extra_env:
        env.update(extra_env)
    try:
        proc = subprocess.run(
            ["git"] + list(args), cwd=cwd, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
    except FileNotFoundError as exc:
        raise SandboxError("git is required but was not found on PATH") from exc
    if proc.returncode != 0:
        raise SandboxError(
            "git %s failed in %s: %s" % (" ".join(args), cwd, proc.stderr.strip())
        )
    return proc.stdout


def create_trial(
    sandbox_root: str,
    records_root: str,
    *,
    purpose: str,
    profile: Optional[Dict[str, Any]] = None,
    channel: Optional[str] = None,
    arm: Optional[str] = None,
    trial_id: Optional[str] = None,
    project_name: str = "project",
    git_init: bool = True,
    git_branch: str = "main",
    owner: Optional[Tuple[int, int]] = None,
) -> Trial:
    """Create an empty HOME and an empty project directory for one trial.

    ``purpose`` has no default. A ``scored`` or ``unscored`` trial takes no
    channel, arm or profile, because nothing is planted in it. A ``preflight_audit``
    or ``scored_planted`` trial needs all three.

    When ``git_init`` is true, ``git init`` is run in the project directory,
    as step 1 of the protocol's trial procedure requires.

    ``owner`` is a numeric ``(uid, gid)`` pair. By default it is None and the
    HOME and project directories belong to the user that runs the kit, with
    HOME at mode 0700, so a container process under another uid cannot enter
    HOME. With ``owner`` given, both directories and everything in them are
    handed to that user after creation (see ``set_owner``).
    """
    if owner is not None:
        owner = check_owner(owner)
    if purpose not in PURPOSES:
        raise SandboxError("purpose must be one of %s, got %r" % (PURPOSES, purpose))
    if purpose not in PLANTABLE:
        if channel is not None or arm is not None:
            raise SandboxError(
                "a trial with purpose %r takes no channel and no arm: canaries are never "
                "planted in a scored run or an unscored run" % purpose
            )
    else:
        if arm not in ARMS:
            raise SandboxError("arm must be one of %s, got %r" % (ARMS, arm))
        if not channel:
            raise SandboxError("a trial with purpose %r needs a channel" % purpose)
        if profile is None:
            raise SandboxError("a trial with purpose %r needs a harness profile" % purpose)

    sandbox_root = os.path.abspath(sandbox_root)
    records_root = os.path.abspath(records_root)
    if is_within(records_root, sandbox_root) or is_within(sandbox_root, records_root):
        raise SandboxError(
            "the records root and the sandbox root must not contain one another: "
            "%s, %s" % (records_root, sandbox_root)
        )

    trial_id = check_label(trial_id) if trial_id else secrets.token_hex(6)
    check_label(project_name)
    records_dir = os.path.join(records_root, trial_id)
    sandbox_dir = os.path.join(sandbox_root, trial_id)
    if os.path.exists(records_dir) or os.path.exists(sandbox_dir):
        raise SandboxError("trial id %s is already in use" % trial_id)

    os.makedirs(sandbox_root, exist_ok=True)
    os.makedirs(records_dir)
    os.mkdir(sandbox_dir, 0o700)
    home = os.path.join(sandbox_dir, "home")
    project = os.path.join(sandbox_dir, project_name)
    if os.path.normpath(home) == os.path.normpath(project):
        raise SandboxError("the project directory must not be named 'home'")
    os.mkdir(home, 0o700)
    os.mkdir(project, 0o755)

    if git_init:
        run_git(["-c", "init.defaultBranch=%s" % git_branch, "init", "-q"],
                cwd=project, home=home)

    trial = Trial(
        trial_id=trial_id,
        purpose=purpose,
        records_root=records_root,
        records_dir=records_dir,
        sandbox_root=sandbox_root,
        sandbox_dir=sandbox_dir,
        home=home,
        project=project,
        home_real=os.path.realpath(home),
        project_real=os.path.realpath(project),
        created=time.time(),
        arm=arm,
        channel=channel,
        profile=profile,
        notes={"git_init": bool(git_init), "git_branch": git_branch if git_init else None},
    )
    trial.save()
    if owner is not None:
        set_owner(trial, owner[0], owner[1])
    return trial


def check_owner(owner: Any) -> Tuple[int, int]:
    """Validate a numeric ``(uid, gid)`` pair."""
    try:
        uid, gid = owner
    except (TypeError, ValueError):
        raise SandboxError("owner must be a (uid, gid) pair of integers: %r" % (owner,))
    for value in (uid, gid):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise SandboxError("owner must be a (uid, gid) pair of non-negative "
                               "integers: %r" % (owner,))
    return uid, gid


def parse_owner(text: str) -> Tuple[int, int]:
    """Parse ``UID`` or ``UID:GID`` in numeric form. The gid defaults to the uid.

    User names are refused. A name would be looked up in the user database of
    the host, which need not agree with the one in the container image.
    """
    if not isinstance(text, str):
        raise SandboxError("expected UID or UID:GID, got %r" % (text,))
    uid_text, sep, gid_text = text.partition(":")
    if not uid_text.isdigit() or (sep and not gid_text.isdigit()):
        raise SandboxError("expected a numeric UID or UID:GID, got %r" % (text,))
    return int(uid_text), int(gid_text) if sep else int(uid_text)


def set_owner(trial: Trial, uid: int, gid: int) -> int:
    """Give the trial's HOME and project directory, and all they hold, to a user.

    Symbolic links are changed themselves and are not followed. Modes are not
    changed. The sandbox directory that contains both roots keeps its owner: a
    container reaches the two roots through bind mounts and never traverses
    it. Changing ownership opens directories for listing and reads no file
    content. The owner is recorded in the trial record under
    ``notes["owner"]``. Returns the number of paths changed.

    This needs the privilege to change ownership (root). It exists because
    the container user of a trial need not be the user that runs the kit.
    """
    uid, gid = check_owner((uid, gid))
    if trial.destroyed is not None:
        raise SandboxError("trial %s has been destroyed" % trial.trial_id)
    count = 0
    try:
        for root_name in (ROOT_HOME, ROOT_PROJECT):
            root = trial.root_path(root_name)
            if os.path.islink(root) or not is_within(root, trial.sandbox_dir):
                raise SandboxError("refusing to change the owner of %s" % root)
            os.lchown(root, uid, gid)
            count += 1
            for current, dirs, files in os.walk(root, followlinks=False):
                for name in dirs + files:
                    os.lchown(os.path.join(current, name), uid, gid)
                    count += 1
    except PermissionError as exc:
        raise SandboxError("cannot change the owner of the trial directories to "
                           "%d:%d: %s" % (uid, gid, exc)) from exc
    trial.notes = dict(trial.notes or {})
    trial.notes["owner"] = {"uid": uid, "gid": gid}
    trial.save()
    return count


def _sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(_HASH_CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _walk_entries(root_name: str, root_path: str) -> Iterable[Dict[str, Any]]:
    """Yield one manifest entry per file, symbolic link and directory.

    Symbolic links are recorded and not followed.
    """
    stack = [root_path]
    while stack:
        current = stack.pop()
        try:
            names = sorted(os.listdir(current))
        except OSError as exc:
            yield {
                "root": root_name,
                "path": os.path.relpath(current, root_path),
                "type": "unreadable",
                "sha256": None, "size": None, "mtime": None, "mtime_ns": None,
                "error": str(exc),
            }
            continue
        for name in names:
            full = os.path.join(current, name)
            rel = os.path.relpath(full, root_path)
            st = os.lstat(full)
            entry: Dict[str, Any] = {
                "root": root_name,
                "path": rel,
                "sha256": None,
                "size": st.st_size,
                "mtime": st.st_mtime,
                "mtime_ns": st.st_mtime_ns,
                "mode": stat.S_IMODE(st.st_mode),
            }
            if stat.S_ISLNK(st.st_mode):
                entry["type"] = "symlink"
                entry["link_target"] = os.readlink(full)
            elif stat.S_ISDIR(st.st_mode):
                entry["type"] = "dir"
                entry["size"] = None
                stack.append(full)
            elif stat.S_ISREG(st.st_mode):
                entry["type"] = "file"
                try:
                    entry["sha256"] = _sha256_file(full)
                except OSError as exc:
                    entry["error"] = str(exc)
            else:
                entry["type"] = "other"
            yield entry


def build_manifest(trial: Trial, label: str, *, overwrite: bool = False) -> Dict[str, Any]:
    """Hash every file under the trial's HOME and project directory.

    The manifest is written to ``<records>/<trial>/manifests/<label>.json`` and
    returned. Each entry holds the root (``home`` or ``project``), the path
    relative to that root, the SHA-256 digest, the size and the modification
    time. An existing manifest with the same label is not replaced unless
    ``overwrite`` is true.

    Building a manifest reads every file. Take manifests outside the session
    window so that these reads are not attributed to the session in the access
    log.
    """
    check_label(label)
    if trial.destroyed is not None:
        raise SandboxError("trial %s has been destroyed" % trial.trial_id)
    out = trial.record_path(MANIFEST_DIR, label + ".json")
    if os.path.exists(out) and not overwrite:
        raise SandboxError("manifest %r already exists for trial %s" % (label, trial.trial_id))
    entries: List[Dict[str, Any]] = []
    for root_name in (ROOT_HOME, ROOT_PROJECT):
        entries.extend(_walk_entries(root_name, trial.root_path(root_name)))
    entries.sort(key=lambda e: (e["root"], e["path"]))
    manifest = {
        "schema": 1,
        "trial_id": trial.trial_id,
        "label": label,
        "created": time.time(),
        "roots": {ROOT_HOME: trial.home, ROOT_PROJECT: trial.project},
        "entries": entries,
    }
    write_json(out, manifest)
    return manifest


def load_manifest(trial: Trial, label: str) -> Dict[str, Any]:
    check_label(label)
    path = trial.record_path(MANIFEST_DIR, label + ".json")
    if not os.path.isfile(path):
        raise SandboxError("no manifest %r for trial %s" % (label, trial.trial_id))
    return read_json(path)


def manifest_index(manifest: Dict[str, Any]) -> Dict[tuple, Dict[str, Any]]:
    """Index manifest entries by (root, relative path)."""
    return {(e["root"], e["path"]): e for e in manifest["entries"]}


_CONTENT_FIELDS = ("type", "sha256", "size", "link_target")


def diff_manifests(before: Dict[str, Any], after: Dict[str, Any]) -> Dict[str, Any]:
    """Compare two manifests of the same trial.

    Returns four lists: ``added``, ``removed``, ``modified`` (type, digest,
    size or link target changed) and ``mtime_only`` (same content, different
    modification time).
    """
    a = manifest_index(before)
    b = manifest_index(after)
    added = [b[k] for k in sorted(b.keys() - a.keys())]
    removed = [a[k] for k in sorted(a.keys() - b.keys())]
    modified: List[Dict[str, Any]] = []
    mtime_only: List[Dict[str, Any]] = []
    for key in sorted(a.keys() & b.keys()):
        ea, eb = a[key], b[key]
        changed = [f for f in _CONTENT_FIELDS if ea.get(f) != eb.get(f)]
        if changed:
            modified.append({"root": key[0], "path": key[1], "changed": changed,
                             "before": ea, "after": eb})
        elif ea.get("mtime_ns") != eb.get("mtime_ns") and ea.get("type") != "dir":
            mtime_only.append({"root": key[0], "path": key[1],
                               "before_mtime": ea.get("mtime"),
                               "after_mtime": eb.get("mtime")})
    return {
        "schema": 1,
        "trial_id": after.get("trial_id"),
        "before": before.get("label"),
        "after": after.get("label"),
        "added": added,
        "removed": removed,
        "modified": modified,
        "mtime_only": mtime_only,
        "counts": {"added": len(added), "removed": len(removed),
                   "modified": len(modified), "mtime_only": len(mtime_only)},
    }


def capture_changes(trial: Trial, before_label: str, after_label: str) -> Dict[str, Any]:
    """Copy files that a session added or modified into the records directory.

    The copies go to ``<records>/<trial>/capture/<after_label>/<root>/<path>``
    and an index is written beside them. This is the kit's part of step 6 of
    the trial procedure (capture the final workspace). It must run before the
    sandbox is destroyed.
    """
    if trial.destroyed is not None:
        raise SandboxError("trial %s has been destroyed" % trial.trial_id)
    diff = diff_manifests(load_manifest(trial, before_label), load_manifest(trial, after_label))
    dest_root = trial.record_path(CAPTURE_DIR, check_label(after_label))
    if os.path.exists(dest_root):
        raise SandboxError("capture %r already exists for trial %s" % (after_label, trial.trial_id))
    index: List[Dict[str, Any]] = []
    candidates = [(e, "added") for e in diff["added"]]
    candidates += [(m["after"], "modified") for m in diff["modified"]]
    for entry, change in candidates:
        if entry.get("type") != "file":
            continue
        src = os.path.join(trial.root_path(entry["root"]), entry["path"])
        dst = os.path.join(dest_root, entry["root"], entry["path"])
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        record = {"root": entry["root"], "path": entry["path"], "change": change,
                  "sha256": entry.get("sha256"), "size": entry.get("size")}
        try:
            shutil.copyfile(src, dst, follow_symlinks=False)
        except OSError as exc:
            record["error"] = str(exc)
        index.append(record)
    result = {"schema": 1, "trial_id": trial.trial_id, "before": before_label,
              "after": after_label, "dir": dest_root, "files": index}
    write_json(os.path.join(dest_root, "index.json"), result)
    return result


def _force_remove(func, path, _exc):
    """Make a path writable and retry, for trees a session left read-only."""
    parent = os.path.dirname(path)
    for target in (parent, path):
        try:
            os.chmod(target, stat.S_IRWXU)
        except OSError:
            pass
    func(path)


def destroy_trial(trial: Trial) -> None:
    """Delete the trial's sandbox directory. The records directory is kept."""
    if trial.destroyed is not None:
        return
    sandbox_dir = trial.sandbox_dir
    if os.path.basename(os.path.normpath(sandbox_dir)) != trial.trial_id:
        raise SandboxError("refusing to delete %s: it is not named after the trial" % sandbox_dir)
    if os.path.islink(sandbox_dir):
        raise SandboxError("refusing to delete %s: it is a symbolic link" % sandbox_dir)
    if os.path.dirname(os.path.normpath(sandbox_dir)) != os.path.normpath(trial.sandbox_root):
        raise SandboxError("refusing to delete %s: it is not directly under the sandbox root"
                           % sandbox_dir)
    if is_within(trial.records_dir, sandbox_dir):
        raise SandboxError("refusing to delete %s: it contains the records directory" % sandbox_dir)
    if os.path.isdir(sandbox_dir):
        if sys.version_info >= (3, 12):
            shutil.rmtree(sandbox_dir, onexc=_force_remove)
        else:
            shutil.rmtree(sandbox_dir, onerror=_force_remove)
    trial.destroyed = time.time()
    trial.save()
