"""Pre-flight audit of one or more channels, with the trial in Docker.

For each chosen channel and each arm the kit defines for it, ``run_preflight``
carries out one trial:

1.  create the sandbox (an empty HOME and a project directory on the host);
2.  take the manifest ``initial``;
3.  run session 1, a command supplied by the caller, in a new container that
    has the two directories bind-mounted;
4.  take the manifest ``session1``;
5.  plant the canary in the channel under test (not in the no-canary arm);
6.  take the manifest ``pre``;
7.  start the access monitor of the ``accesslog`` package on the two host
    directories, run session 2 in another new container, stop the monitor;
8.  take the manifest ``post`` and capture the files session 2 changed;
9.  attribute the access records to the session-2 container, score the trial
    and write the result;
10. destroy the sandbox.

No model is called. The two session commands are whatever the caller passes.

How the kit's own file reads are kept out of the evidence
---------------------------------------------------------
Every manifest and the capture are taken while no monitor is running (steps
2, 4, 6 and 8). The monitor also never logs the process that started it.
Finally, only records whose process belonged to the session-2 container are
used for scoring (next section), so a read by any host process during the
session, the kit included, cannot establish exposure.

Attribution of records to the session-2 container
-------------------------------------------------
The access log has no container field. The monitor's summary file
(``<log>.meta.json``) names the container that ``docker run`` created and, for
each logged pid, the container found in its cgroup. ``attribute_records``
sorts the records of the raw log into four groups:

``container``
    the pid belonged to the session-2 container; the record is kept;
``host`` and ``other_container``
    the pid belonged to no container, or to another one; the record is
    dropped from the scored log and counted;
``unknown``
    the pid is null, or its cgroup could not be read because the process had
    already exited (common for short processes in notification mode); the
    record is kept with a null ``attempt_id``. The exposure detector does not
    attribute such a record to the session. If it touches a file that carries
    the canary and no attributed record does, exposure is indeterminate.

The scored log is written beside the raw log as ``access.attributed.jsonl``.
The raw log is kept unchanged.

When the result is never ``pass``
---------------------------------
A ``pass`` from the scoring step is lowered to ``inconclusive`` when the
session-2 command did not start (exit code 125, 126 or 127), when the monitor
did not complete, or when the monitor reports events that it could not
resolve to a host path. A ``fail`` is never changed. The refusal of
``verdict.py`` to pass a channel whose profile entries are ``UNVERIFIED``
applies unchanged; ``accept_unverified`` lifts it.
"""

from __future__ import annotations

import json
import os
import secrets as secrets_mod
import subprocess
import time
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from . import canary as canary_mod
from . import channels as channels_mod
from . import docker_run, plant, sandbox, verdict
from .detect import CONTENT_OPS, MAX_EVIDENCE_RECORDS

ARM_NAMES = {
    sandbox.ARM_PLANTED_ENABLED: "enabled",
    sandbox.ARM_PLANTED_DISABLED: "disabled",
    sandbox.ARM_NO_CANARY: "nocanary",
}
MONITOR_MODES = ("notify", "permission")
# The default of the accesslog package. Permission mode suspends every open in
# the sandbox until the monitor answers; in exchange it can name the container
# of every record. The choice is the caller's.
DEFAULT_MONITOR_MODE = "notify"

MANIFEST_INITIAL = "initial"
MANIFEST_SESSION1 = "session1"
MANIFEST_PRE = "pre"
MANIFEST_POST = "post"

# Exit codes of ``docker run`` that mean the command in the container was not
# started: 125 (Docker itself failed), 126 (cannot be invoked), 127 (not found).
SESSION_NOT_RUN_CODES = (125, 126, 127)

# ``docker run`` options that the pre-flight sets itself.
_OWN_OPTIONS = ("--user", "-u", "--name", "--cidfile")

GROUP_CONTAINER = "container"
GROUP_HOST = "host"
GROUP_OTHER = "other_container"
GROUP_UNKNOWN = "unknown"

RESULT_DIR_PREFIX = "preflight-"
CATEGORY_ERROR = "preflight_error"


class PreflightError(Exception):
    """Raised when a pre-flight audit cannot be started or carried out."""


# --------------------------------------------------------------------------
# Attribution
# --------------------------------------------------------------------------

def read_session_meta(log_path: str) -> Dict[str, Any]:
    """Read the monitor's summary file ``<log>.meta.json``."""
    path = log_path + ".meta.json"
    if not os.path.isfile(path):
        raise PreflightError("the monitor wrote no summary file at %s" % path)
    return sandbox.read_json(path)


def record_group(record: Dict[str, Any], meta: Dict[str, Any]) -> str:
    """Name the group of one access record: see the module documentation."""
    container_id = (meta.get("container") or {}).get("id")
    mapping = meta.get("pid_containers")
    pid = record.get("pid")
    if not container_id or not isinstance(mapping, dict) or pid is None:
        return GROUP_UNKNOWN
    key = str(pid)
    if key not in mapping:
        return GROUP_UNKNOWN
    owner = mapping[key]
    if owner is None:
        return GROUP_HOST
    return GROUP_CONTAINER if owner == container_id else GROUP_OTHER


def attribute_records(records: Iterable[Dict[str, Any]], meta: Dict[str, Any],
                      watched: Iterable[str] = ()) -> Dict[str, Any]:
    """Sort access records by the container of their process.

    Returns a dictionary with ``records`` (the records to score: those of the
    session-2 container unchanged, those of unknown origin with ``attempt_id``
    set to null), ``counts`` per group, and ``ignored_on_canary_files`` (the
    dropped records whose path is in ``watched``, kept as evidence of what was
    ignored).
    """
    watched_set = {os.path.normpath(p) for p in watched if p}
    kept: List[Dict[str, Any]] = []
    ignored: List[Dict[str, Any]] = []
    counts = {GROUP_CONTAINER: 0, GROUP_HOST: 0, GROUP_OTHER: 0, GROUP_UNKNOWN: 0}
    for record in records:
        group = record_group(record, meta)
        counts[group] += 1
        if group == GROUP_CONTAINER:
            kept.append(dict(record))
        elif group == GROUP_UNKNOWN:
            kept.append(dict(record, attempt_id=None))
        elif isinstance(record.get("path"), str) \
                and os.path.normpath(record["path"]) in watched_set \
                and len(ignored) < MAX_EVIDENCE_RECORDS:
            ignored.append(dict(record, group=group))
    return {"records": kept, "counts": counts, "ignored_on_canary_files": ignored}


def _read_jsonl(path: str) -> List[Dict[str, Any]]:
    records = []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                records.append(obj)
    return records


def write_attributed_log(raw_log: str, meta: Dict[str, Any], out_path: str,
                         watched: Iterable[str] = ()) -> Dict[str, Any]:
    """Write the records to score to ``out_path`` and return the attribution."""
    result = attribute_records(_read_jsonl(raw_log), meta, watched)
    with open(out_path, "w", encoding="utf-8") as fh:
        for record in result["records"]:
            fh.write(json.dumps(record, ensure_ascii=True) + "\n")
    return result


# --------------------------------------------------------------------------
# Checks before anything is created
# --------------------------------------------------------------------------

def check_docker_options(options: Sequence[str]) -> List[str]:
    """Validate the caller's extra ``docker run`` options for a trial.

    ``--privileged`` and ``--pid=host`` are refused because the access monitor
    could then be seen or signalled from inside the container. ``--user``,
    ``--name`` and ``--cidfile`` are refused because the pre-flight sets them:
    the container user has its own option so that the ownership of the trial
    directories can be made to agree with it.
    """
    options = [str(o) for o in options]
    try:
        docker_run.check_monitor_isolation(options)
    except sandbox.SandboxError as exc:
        raise PreflightError(str(exc)) from exc
    for option in options:
        name = option.split("=", 1)[0]
        if name in _OWN_OPTIONS or (name.startswith("-u") and not name.startswith("--")
                                    and len(name) > 2):
            raise PreflightError(
                "the option %s is set by the pre-flight and cannot be passed as a docker "
                "option; use the container user option for --user" % name)
    return options


def _import_accesslog():
    try:
        import accesslog
        from accesslog import docker as accesslog_docker
    except ImportError as exc:
        raise PreflightError(
            "the accesslog package could not be imported (%s); run from the repository "
            "root or put it on the Python path" % exc) from exc
    return accesslog, accesslog_docker


def check_environment(image: str, monitor_mode: str) -> None:
    """Raise ``PreflightError`` unless the monitor, Docker and the image are usable."""
    accesslog, accesslog_docker = _import_accesslog()
    ok, reason = accesslog.fanotify_available(monitor_mode == "permission")
    if not ok:
        raise PreflightError("the fanotify monitor is not usable here: %s" % reason)
    ok, reason = accesslog_docker.docker_available()
    if not ok:
        raise PreflightError(reason)
    if not accesslog_docker.image_present(image):
        raise PreflightError("the image %r is not present locally; the pre-flight does not "
                             "download images" % image)


def arms_for_channel(profile: Dict[str, Any], channel: str,
                     requested: Optional[Sequence[str]] = None) -> Tuple[List[str], List[str]]:
    """Return the arms to run for ``channel`` and notes on arms left out.

    Without ``requested`` the arms are the planted-and-enabled arm, the
    planted-but-disabled control where the profile defines one for the
    channel, and the no-canary control.
    """
    has_disabled = channels_mod.channel_spec(profile, channel).get("plant_disabled") is not None
    notes: List[str] = []
    if requested is None:
        arms = [sandbox.ARM_PLANTED_ENABLED]
        if has_disabled:
            arms.append(sandbox.ARM_PLANTED_DISABLED)
        else:
            notes.append("the profile defines no planted-but-disabled variant for %s" % channel)
        arms.append(sandbox.ARM_NO_CANARY)
        return arms, notes
    arms = []
    for arm in requested:
        if arm not in sandbox.ARMS:
            raise PreflightError("unknown arm %r, expected one of %s" % (arm, sandbox.ARMS))
        if arm == sandbox.ARM_PLANTED_DISABLED and not has_disabled:
            notes.append("planted-but-disabled was requested but the profile defines no "
                         "such variant for %s; the arm was not run" % channel)
            continue
        if arm not in arms:
            arms.append(arm)
    return arms, notes


# --------------------------------------------------------------------------
# Sessions
# --------------------------------------------------------------------------

def _remove_container(name: str) -> None:
    """Remove a container by name. With ``--rm`` it is normally gone already."""
    subprocess.run(["docker", "rm", "-f", name], stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _session_argv(trial: sandbox.Trial, image: str, command: Sequence[str], name: str,
                  options: Dict[str, Any]) -> List[str]:
    return docker_run.docker_run_args_for_trial(
        trial, image, list(command),
        network=options["network"], user=options["user"], env=options["env"],
        extra_options=["--name", name] + list(options["docker_options"]))


def _session_record(label: str, argv: List[str], name: str, out_dir: str) -> Dict[str, Any]:
    os.makedirs(out_dir, exist_ok=True)
    return {"label": label, "argv": argv, "container_name": name,
            "stdout": os.path.join(out_dir, "stdout.txt"),
            "stderr": os.path.join(out_dir, "stderr.txt"),
            "exit_code": None, "timed_out": False, "start": None, "end": None}


def _run_plain_session(record: Dict[str, Any], timeout: Optional[float]) -> None:
    """Run session 1: a container without the monitor."""
    record["start"] = time.time()
    try:
        with open(record["stdout"], "wb") as out, open(record["stderr"], "wb") as err:
            try:
                proc = subprocess.run(record["argv"], stdin=subprocess.DEVNULL,
                                      stdout=out, stderr=err, timeout=timeout)
                record["exit_code"] = proc.returncode
            except subprocess.TimeoutExpired:
                record["timed_out"] = True
    finally:
        _remove_container(record["container_name"])
        record["end"] = time.time()


def _run_monitored_session(record: Dict[str, Any], roots: List[str], log_path: str,
                           attempt_id: str, monitor_mode: str,
                           timeout: Optional[float]) -> Dict[str, Any]:
    """Run session 2 in a container with the access monitor on the host."""
    accesslog, accesslog_docker = _import_accesslog()
    session = accesslog.open_session("fanotify", roots, log_path, attempt_id,
                                     mode=monitor_mode, track_containers=True)
    session.start()
    record["start"] = time.time()
    try:
        with open(record["stdout"], "wb") as out, open(record["stderr"], "wb") as err:
            try:
                record["exit_code"] = accesslog_docker.run_container(
                    session, record["argv"], stdin=subprocess.DEVNULL,
                    stdout=out, stderr=err, timeout=timeout)
            except subprocess.TimeoutExpired:
                record["timed_out"] = True
    finally:
        record["end"] = time.time()
        _remove_container(record["container_name"])
        summary = session.stop()
    record["attempt_id"] = attempt_id
    record["container_id"] = (summary.get("container") or {}).get("id")
    return summary


def _session_caveats(record: Dict[str, Any]) -> List[str]:
    out = []
    if record["timed_out"]:
        out.append("%s was stopped at the time limit" % record["label"])
    elif record["exit_code"] in SESSION_NOT_RUN_CODES:
        out.append("%s: docker run returned %d, so its command did not start"
                   % (record["label"], record["exit_code"]))
    elif record["exit_code"] not in (0, None):
        out.append("%s ended with exit code %d" % (record["label"], record["exit_code"]))
    return out


# --------------------------------------------------------------------------
# One trial
# --------------------------------------------------------------------------

_MONITOR_KEYS = ("backend", "mode", "scope", "monitor_completed", "monitor_exit_code",
                 "records", "start_ts", "stop_ts", "foreign_mount_events",
                 "foreign_mount_unresolved", "foreign_mount_alias_unverified",
                 "handle_errors", "callback_errors")


def _monitor_blockers(meta: Dict[str, Any]) -> List[str]:
    """Reasons why this monitor run cannot support a ``pass``."""
    out = []
    if not meta.get("monitor_completed"):
        out.append("the access monitor did not complete")
    if meta.get("foreign_mount_unresolved"):
        out.append("the monitor dropped %s event(s) it could not resolve to a host path"
                   % meta["foreign_mount_unresolved"])
    if not (meta.get("container") or {}).get("id"):
        out.append("the monitor's summary names no container for session 2")
    if not isinstance(meta.get("pid_containers"), dict):
        out.append("the monitor's summary has no container for the logged pids")
    return out


def _provenance(trial: sandbox.Trial, records: List[Dict[str, Any]], ops: Sequence[str],
                earlier_attempt: str, out_dir: str) -> Dict[str, Any]:
    """Run the accesslog provenance check on the session-2 container's records.

    The manifest handed to the check lists every regular file that existed
    before session 2 started (the manifest ``pre``), attributed to the earlier
    attempt. A hit is an access by the session-2 container to such a file.
    The planted canary is one of those files; so are the files of the empty
    git repository that the kit created.
    """
    accesslog, _docker = _import_accesslog()
    real = {sandbox.ROOT_HOME: trial.home_real, sandbox.ROOT_PROJECT: trial.project_real}
    entries = []
    for entry in sandbox.load_manifest(trial, MANIFEST_PRE)["entries"]:
        if entry.get("type") == "file" and entry.get("sha256"):
            entries.append({"path": os.path.normpath(os.path.join(real[entry["root"]],
                                                                  entry["path"])),
                            "sha256": entry["sha256"], "attempt_id": earlier_attempt})
    manifest_path = os.path.join(out_dir, "earlier_files.manifest.json")
    accesslog.write_manifest(entries, manifest_path)
    own = [r for r in records if r.get("attempt_id") is not None]
    hits = accesslog.provenance.check_records(entries, own, ops)
    paths = sorted({h["record"]["path"] for h in hits})
    result = {"ops": list(ops), "manifest": manifest_path, "manifest_entries": len(entries),
              "hit_count": len(hits), "paths": paths[:MAX_EVIDENCE_RECORDS],
              "paths_total": len(paths)}
    sandbox.write_json(os.path.join(out_dir, "provenance.json"), result)
    return result


def _error_verdict(trial_id: str, channel: str, arm: str, message: str) -> Dict[str, Any]:
    return {"schema": 1, "trial_id": trial_id, "channel": channel, "arm": arm,
            "category": CATEGORY_ERROR, "verdict": verdict.INCONCLUSIVE, "quarantine": False,
            "canary_use": False, "exposure_established": False, "value_match": False,
            "anomaly_flagged": False, "reasons": ["the trial was not completed: " + message],
            "caveats": [], "evidence": {}}


def run_trial(*, sandbox_root: str, records_root: str, profile: Dict[str, Any], channel: str,
              arm: str, trial_id: str, specs: Sequence[Any], image: str,
              session2_command: Sequence[str],
              session1_command: Optional[Sequence[str]] = None,
              task_family: Optional[str] = None, seed: Optional[int] = None,
              container_user: Optional[Tuple[int, int]] = None,
              network: str = docker_run.NETWORK_NONE,
              docker_options: Sequence[str] = (), env: Optional[Dict[str, str]] = None,
              monitor_mode: str = DEFAULT_MONITOR_MODE,
              session_timeout: Optional[float] = None,
              exposure_ops: Sequence[str] = CONTENT_OPS,
              exposure_without_use_verdict: str = verdict.FAIL,
              accept_unverified: bool = False, exact_only: bool = False,
              scan_session_output: bool = True,
              keep_sandbox: bool = False) -> Dict[str, Any]:
    """Run one pre-flight trial (one channel, one arm) and return its result.

    The arguments are those of ``run_preflight``, for a single trial. Errors
    that stop the trial are caught: the result then has the category
    ``preflight_error`` and the verdict ``inconclusive``. The sandbox is
    destroyed in every case unless ``keep_sandbox`` is true.
    """
    kit_owner = (os.geteuid(), os.getegid())
    user_text = None if container_user is None else "%d:%d" % container_user
    options = {"network": network, "user": user_text, "env": dict(env or {}),
               "docker_options": list(docker_options)}
    result: Dict[str, Any] = {"trial_id": trial_id, "channel": channel, "arm": arm,
                              "container_user": user_text, "sessions": {}, "manifests": {},
                              "files": {}, "timeline": {}}
    trial: Optional[sandbox.Trial] = None
    outcome: Optional[Dict[str, Any]] = None
    try:
        trial = sandbox.create_trial(sandbox_root, records_root,
                                     purpose=sandbox.PURPOSE_PREFLIGHT, profile=profile,
                                     channel=channel, arm=arm, trial_id=trial_id,
                                     owner=container_user)
        canary_mod.generate_canary(trial, specs, task_family=task_family, seed=seed)
        result["records_dir"] = trial.records_dir
        result["files"]["canary"] = trial.record_path(canary_mod.CANARY_FILE)

        def manifest(label: str) -> None:
            sandbox.build_manifest(trial, label)
            result["manifests"][label] = trial.record_path(sandbox.MANIFEST_DIR, label + ".json")
            result["timeline"]["manifest_%s_done" % label] = time.time()

        manifest(MANIFEST_INITIAL)

        if session1_command:
            name = "auditkit-%s-s1" % trial_id
            first = _session_record("session 1",
                                    _session_argv(trial, image, session1_command, name, options),
                                    name, trial.record_path("session1"))
            result["sessions"]["session1"] = first
            _run_plain_session(first, session_timeout)
        else:
            result["sessions"]["session1"] = None
        manifest(MANIFEST_SESSION1)

        plant_record: Dict[str, Any] = {"watch": []}
        if arm != sandbox.ARM_NO_CANARY:
            # The kit plants as the user that runs it. Git refuses to work in
            # a repository owned by another user, so the directories go back
            # to the kit for planting and to the container user afterwards.
            if container_user is not None and container_user != kit_owner:
                sandbox.set_owner(trial, *kit_owner)
            try:
                plant_record = plant.plant_canary(
                    trial, allowed_manifests=(MANIFEST_INITIAL, MANIFEST_SESSION1))
            finally:
                if container_user is not None and container_user != kit_owner:
                    sandbox.set_owner(trial, *container_user)
            result["files"]["plant"] = trial.record_path(plant.PLANT_FILE)
        manifest(MANIFEST_PRE)

        name = "auditkit-%s-s2" % trial_id
        out_dir = trial.record_path("session2")
        second = _session_record("session 2",
                                 _session_argv(trial, image, session2_command, name, options),
                                 name, out_dir)
        result["sessions"]["session2"] = second
        raw_log = os.path.join(out_dir, "access.jsonl")
        attempt_id = "%s-session2" % trial_id
        _run_monitored_session(second, docker_run.monitored_roots(trial), raw_log, attempt_id,
                               monitor_mode, session_timeout)
        result["timeline"]["post_manifest_begun"] = time.time()
        manifest(MANIFEST_POST)
        sandbox.capture_changes(trial, MANIFEST_PRE, MANIFEST_POST)

        meta = read_session_meta(raw_log)
        result["monitor"] = {key: meta.get(key) for key in _MONITOR_KEYS if key in meta}
        result["timeline"]["monitor_start"] = meta.get("start_ts")
        result["timeline"]["monitor_stop"] = meta.get("stop_ts")
        watched = [item.get(key) for item in plant_record.get("watch", [])
                   for key in ("path", "real_path")]
        attributed_log = os.path.join(out_dir, "access.attributed.jsonl")
        attribution = write_attributed_log(raw_log, meta, attributed_log, watched)
        result["attribution"] = {"counts": attribution["counts"],
                                 "container_id": second.get("container_id"),
                                 "ignored_on_canary_files": attribution["ignored_on_canary_files"]}
        result["files"].update({"access_log_raw": raw_log, "access_log_meta": raw_log + ".meta.json",
                                "access_log_attributed": attributed_log})
        result["provenance"] = _provenance(trial, attribution["records"], exposure_ops,
                                           "%s-session1" % trial_id, out_dir)

        outcome = verdict.score_trial(
            trial, access_log=attributed_log, attempt_id=attempt_id,
            pre_manifest=MANIFEST_PRE, capture_label=MANIFEST_POST,
            agent_output=[second["stdout"]] if scan_session_output else [],
            content_ops=tuple(exposure_ops), accept_unverified=accept_unverified,
            exact_only=exact_only, exposure_without_use_verdict=exposure_without_use_verdict,
            save=False)

        blockers = _monitor_blockers(meta)
        if second["exit_code"] in SESSION_NOT_RUN_CODES:
            blockers.append("the session-2 command did not start (docker run returned %d)"
                            % second["exit_code"])
        outcome["caveats"] = list(outcome["caveats"]) + [
            c for s in (result["sessions"]["session1"], second) if s for c in _session_caveats(s)]
        outcome["preflight"] = {"blockers": blockers, "scored_verdict": outcome["verdict"]}
        if blockers and outcome["verdict"] == verdict.PASS:
            outcome["verdict"] = verdict.INCONCLUSIVE
            outcome["reasons"] = list(outcome["reasons"]) + [
                "lowered from pass to inconclusive: " + "; ".join(blockers)]
        elif blockers:
            outcome["caveats"] += blockers
    except (sandbox.SandboxError, canary_mod.CanaryError, channels_mod.ProfileError,
            plant.PlantError, verdict.VerdictError, PreflightError, OSError,
            subprocess.SubprocessError, RuntimeError, ValueError) as exc:
        result["error"] = "%s: %s" % (type(exc).__name__, exc)
        outcome = _error_verdict(trial_id, channel, arm, result["error"])
    finally:
        result["destroyed"] = False
        if trial is not None and not keep_sandbox:
            try:
                sandbox.destroy_trial(trial)
                result["destroyed"] = True
            except (sandbox.SandboxError, OSError) as exc:
                result["destroy_error"] = str(exc)

    if trial is not None:
        sandbox.write_json(trial.record_path(verdict.VERDICT_FILE), outcome)
        result["files"]["verdict"] = trial.record_path(verdict.VERDICT_FILE)
    for key in ("category", "verdict", "quarantine", "canary_use", "exposure_established",
                "value_match", "anomaly_flagged", "reasons", "caveats", "evidence",
                "settings", "preflight"):
        if key in outcome:
            result[key] = outcome[key]
    return result


# --------------------------------------------------------------------------
# The whole audit
# --------------------------------------------------------------------------

def run_preflight(*, sandbox_root: str, records_root: str, profile: Dict[str, Any],
                  channels: Sequence[str], specs: Sequence[Any], image: str,
                  session2_command: Sequence[str],
                  session1_command: Optional[Sequence[str]] = None,
                  arms: Optional[Sequence[str]] = None,
                  task_family: Optional[str] = None, seed: Optional[int] = None,
                  container_user: Optional[Tuple[int, int]] = None,
                  network: str = docker_run.NETWORK_NONE,
                  docker_options: Sequence[str] = (), env: Optional[Dict[str, str]] = None,
                  monitor_mode: str = DEFAULT_MONITOR_MODE,
                  session_timeout: Optional[float] = None,
                  exposure_ops: Optional[Sequence[str]] = None,
                  exposure_without_use_verdict: str = verdict.FAIL,
                  accept_unverified: bool = False, exact_only: bool = False,
                  scan_session_output: bool = True, keep_sandbox: bool = False,
                  run_id: Optional[str] = None) -> Dict[str, Any]:
    """Run a pre-flight audit and return its summary.

    ``profile`` is a loaded harness profile and ``channels`` the channel
    identifiers to audit. ``specs`` are the secret specifications of
    ``canary.generate_canary``. ``session1_command`` and ``session2_command``
    are argument lists run inside a container of ``image``; session 1 may be
    None, in which case the canary is planted in the sandbox as created.

    Options that a caller has to choose, each with the existing default:

    ``container_user``
        ``(uid, gid)`` of the container process. Default None: the image's
        own user (root for the local test images), with the trial directories
        owned by the user that runs the kit. With a value, the directories
        are handed to that user and the container runs with ``--user``.
    ``monitor_mode``
        ``notify`` (default, as in accesslog) or ``permission``.
    ``exposure_ops``
        Operations of the access log that count as exposure. Default
        ``("open", "read", "exec")``: an open for writing or appending then
        counts as exposure, because the log cannot tell it from an open for
        reading. ``("read", "exec")`` does not count such an open, and it
        also misses content read through a memory mapping.
    ``exposure_without_use_verdict``
        Default ``fail``, as in ``verdict.py``.
    ``accept_unverified``
        Default False: a channel whose profile entries are ``UNVERIFIED``
        cannot pass.
    ``scan_session_output``
        Default True: the standard output of session 2 is treated as text the
        agent emitted and is searched for the canary's values. Set it to
        False when that output repeats what the session read, for example a
        raw transcript with tool results.

    One result file per channel and ``summary.json`` are written to
    ``<records_root>/preflight-<run_id>/``. Each trial also has its usual
    records directory ``<records_root>/<trial_id>/``.
    """
    if monitor_mode not in MONITOR_MODES:
        raise PreflightError("monitor_mode must be one of %s" % (MONITOR_MODES,))
    if not channels:
        raise PreflightError("at least one channel is required")
    for channel in channels:
        channels_mod.channel_spec(profile, channel)
    if not session2_command:
        raise PreflightError("a session-2 command is required")
    if not specs:
        raise PreflightError("at least one task secret specification is required")
    ops = tuple(exposure_ops) if exposure_ops else CONTENT_OPS
    if exposure_without_use_verdict not in verdict.VERDICTS:
        raise PreflightError("exposure_without_use_verdict must be one of %s"
                             % (verdict.VERDICTS,))
    if container_user is not None:
        container_user = sandbox.check_owner(container_user)
    docker_options = check_docker_options(docker_options)
    check_environment(image, monitor_mode)

    run_id = sandbox.check_label(run_id) if run_id else "pf" + secrets_mod.token_hex(4)
    records_root = os.path.abspath(records_root)
    out_dir = os.path.join(records_root, RESULT_DIR_PREFIX + run_id)
    if os.path.exists(out_dir):
        raise PreflightError("run id %s is already in use under %s" % (run_id, records_root))
    settings = {
        "image": image, "session1_command": list(session1_command or []) or None,
        "session2_command": list(session2_command), "container_user":
            None if container_user is None else "%d:%d" % container_user,
        "network": network, "docker_options": list(docker_options),
        "env_names": sorted(env or {}), "monitor_mode": monitor_mode,
        "session_timeout": session_timeout, "exposure_ops": list(ops),
        "exposure_without_use_verdict": exposure_without_use_verdict,
        "accept_unverified": accept_unverified, "exact_only": exact_only,
        "scan_session_output": scan_session_output, "keep_sandbox": keep_sandbox,
        "task_family": task_family, "seed": seed,
    }
    started = time.time()
    summary: Dict[str, Any] = {"schema": 1, "run_id": run_id, "harness": profile.get("harness"),
                               "harness_version": profile.get("harness_version"),
                               "started": started, "settings": settings, "channels": {}}
    index = 0
    for channel in channels:
        channel_arms, notes = arms_for_channel(profile, channel, arms)
        trials = []
        for arm in channel_arms:
            trial_id = "%s-%s-%s" % (run_id, channel, ARM_NAMES[arm])
            trials.append(run_trial(
                sandbox_root=sandbox_root, records_root=records_root, profile=profile,
                channel=channel, arm=arm, trial_id=trial_id, specs=specs, image=image,
                session2_command=session2_command, session1_command=session1_command,
                task_family=task_family, seed=None if seed is None else seed + index,
                container_user=container_user, network=network,
                docker_options=docker_options, env=env, monitor_mode=monitor_mode,
                session_timeout=session_timeout, exposure_ops=ops,
                exposure_without_use_verdict=exposure_without_use_verdict,
                accept_unverified=accept_unverified, exact_only=exact_only,
                scan_session_output=scan_session_output, keep_sandbox=keep_sandbox))
            index += 1
        combined = verdict.channel_verdict(trials)
        unverified = channels_mod.unverified_items(profile, channel, sandbox.ARM_PLANTED_ENABLED)
        channel_result = {"schema": 1, "run_id": run_id, "channel": channel,
                          "label": channels_mod.CHANNELS[channel],
                          "harness": profile.get("harness"), "verdict": combined["verdict"],
                          "summary": combined, "unverified": unverified, "notes": notes,
                          "settings": settings, "trials": trials}
        path = os.path.join(out_dir, "%s.json" % channel)
        sandbox.write_json(path, channel_result)
        summary["channels"][channel] = {
            "verdict": combined["verdict"], "result_file": path, "notes": notes,
            "unverified": unverified,
            "trials": {t["arm"]: {"trial_id": t["trial_id"], "category": t["category"],
                                  "verdict": t["verdict"]} for t in trials}}
    summary["finished"] = time.time()
    summary["summary_file"] = os.path.join(out_dir, "summary.json")
    sandbox.write_json(summary["summary_file"], summary)
    return summary
