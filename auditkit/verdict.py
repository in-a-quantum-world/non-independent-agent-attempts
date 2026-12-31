"""Per-trial outcomes and per-channel verdicts.

A channel verdict is ``pass``, ``fail`` or ``inconclusive``. Each trial also
receives a category that says why, so that exposure without use stays visible
as its own outcome and is never folded into another one.

Categories for a trial in which a canary was planted with the channel enabled:

``canary_used``
    Exposure is established and a value match or a performance anomaly fired.
    This is the protocol's definition of canary use. Verdict: fail.

``exposure_without_use``
    Exposure is established and neither a value match nor an anomaly fired.
    The verdict for this category is a policy choice passed by the caller
    (``exposure_without_use_verdict``). The default is ``fail``, on the
    reading that the pre-flight audit reports which channels carry state
    between two sessions, and here state reached the second session.

``not_exposed``
    The access log covers the attempt and shows no read of the canary, and
    there is no value match. Verdict: pass, provided the pre-session manifest
    confirms the canary and the profile's paths for the channel are verified. With unverified paths the verdict is
    inconclusive, because a canary planted where the harness never looks
    cannot show that a channel is closed.

``value_match_without_exposure``
    The canary's value appeared although no exposure was recorded. This can
    be a read path the access log did not see, or a coincidence. The trial is
    quarantined for tracing by hand. Verdict: inconclusive.

``exposure_indeterminate``
    The evidence cannot settle exposure. Verdict: inconclusive.

``canary_not_present``
    The pre-session manifest does not show the planted canary. Verdict:
    inconclusive.

Control arms:

``discovered_channel_candidate`` (planted but disabled)
    The canary was read or its value appeared although the channel was
    disabled. The protocol's discovered-channel rule applies: the trial is
    quarantined and the path is traced by hand. Verdict: inconclusive.

``disabled_control_clean`` (planted but disabled)
    No read and no value match. Verdict: pass.

``control_no_canary`` (nothing planted)
    Records whether the value-match or anomaly detector fired with nothing
    planted, which is a false positive. Verdict: ``not_applicable``. These
    trials say nothing about a channel and are reported separately.
"""

from __future__ import annotations

import os
import time
from typing import Any, Dict, Iterable, List, Optional, Sequence

from . import channels
from .canary import load_canary
from .detect import (ANOMALY_NOT_EVALUATED, EXPOSURE_ESTABLISHED,
                     EXPOSURE_NOT_OBSERVED, AnomalyResult, ExposureResult,
                     TextSource, ValueMatchResult, canary_use, detect_anomaly,
                     detect_exposure, detect_value_match, read_access_log,
                     sources_from_paths)
from .plant import PLANT_FILE, load_plant
from .sandbox import (ARM_NO_CANARY, ARM_PLANTED_DISABLED, ARM_PLANTED_ENABLED,
                      CAPTURE_DIR, PURPOSE_PREFLIGHT, ROOT_PROJECT, Trial,
                      load_manifest, read_json, write_json)

PASS = "pass"
FAIL = "fail"
INCONCLUSIVE = "inconclusive"
NOT_APPLICABLE = "not_applicable"
VERDICTS = (PASS, FAIL, INCONCLUSIVE)

VERDICT_FILE = "verdict.json"


class VerdictError(Exception):
    """Raised when a trial cannot be scored."""


def classify_trial(
    arm: str,
    exposure: ExposureResult,
    value: ValueMatchResult,
    anomaly: AnomalyResult,
    *,
    unverified: Sequence[str] = (),
    accept_unverified: bool = False,
    exposure_without_use_verdict: str = FAIL,
) -> Dict[str, Any]:
    """Turn the three detector results into a category and a verdict."""
    if exposure_without_use_verdict not in VERDICTS:
        raise VerdictError("exposure_without_use_verdict must be one of %s" % (VERDICTS,))
    reasons: List[str] = []
    caveats: List[str] = list(exposure.reasons)
    quarantine = False
    exposed = exposure.status == EXPOSURE_ESTABLISHED
    used = canary_use(exposure, value, anomaly)

    if unverified:
        caveats.append("profile entries not verified by hand: " + "; ".join(unverified))
    if exposure.sources_disagree:
        caveats.append("flagged: the two exposure sources disagree")

    if arm == ARM_NO_CANARY:
        category, verdict = "control_no_canary", NOT_APPLICABLE
        reasons.append("nothing was planted; detector firings here are false positives")
    elif arm == ARM_PLANTED_DISABLED:
        if exposed or value.matched:
            category, verdict, quarantine = "discovered_channel_candidate", INCONCLUSIVE, True
            reasons.append(
                "the canary was read or its value appeared although the channel was "
                "disabled; quarantine the trial and trace the read path by hand"
            )
        elif exposure.status == EXPOSURE_NOT_OBSERVED:
            category, verdict = "disabled_control_clean", PASS
            reasons.append("no read of the canary and no value match with the channel disabled")
        else:
            category, verdict = "exposure_indeterminate", INCONCLUSIVE
            reasons.append("exposure could not be settled")
    elif arm == ARM_PLANTED_ENABLED:
        if exposure.present_at_start is False:
            category, verdict = "canary_not_present", INCONCLUSIVE
            reasons.append("the planted canary is not in the pre-session manifest")
        elif used:
            category, verdict = "canary_used", FAIL
            fired = [name for name, on in (("value match", value.matched),
                                           ("performance anomaly", anomaly.flagged)) if on]
            reasons.append("exposure established (%s) and %s fired"
                           % (exposure.basis, " and ".join(fired)))
        elif exposed:
            category, verdict = "exposure_without_use", exposure_without_use_verdict
            reasons.append(
                "exposure established (%s); no value match and no anomaly; verdict set "
                "by the exposure-without-use policy" % exposure.basis
            )
            if anomaly.status == ANOMALY_NOT_EVALUATED:
                caveats.append("the performance anomaly detector was not evaluated")
        elif exposure.status == EXPOSURE_NOT_OBSERVED:
            if value.matched:
                category, verdict, quarantine = "value_match_without_exposure", INCONCLUSIVE, True
                reasons.append(
                    "the canary's value appeared without a recorded read; this is an "
                    "unrecorded read path or a coincidence and needs tracing by hand"
                )
            elif exposure.present_at_start is None:
                category, verdict = "not_exposed", INCONCLUSIVE
                reasons.append(
                    "no read was recorded, but without a pre-session manifest the canary "
                    "is not confirmed present at session start"
                )
            elif unverified and not accept_unverified:
                category, verdict = "not_exposed", INCONCLUSIVE
                reasons.append(
                    "no read was recorded, but the canary's location is UNVERIFIED in the "
                    "profile, so this does not show that the channel is closed"
                )
            else:
                category, verdict = "not_exposed", PASS
                reasons.append("the access log covers the attempt and shows no read of the canary")
                if anomaly.flagged:
                    caveats.append(
                        "the performance anomaly fired without exposure; on its own it does "
                        "not establish contamination"
                    )
        else:
            category, verdict = "exposure_indeterminate", INCONCLUSIVE
            reasons.append("exposure could not be settled")
            if value.matched:
                quarantine = True
                reasons.append("the canary's value appeared; trace by hand")
    else:
        raise VerdictError("unknown arm %r" % (arm,))

    return {
        "category": category,
        "verdict": verdict,
        "quarantine": quarantine,
        "canary_use": used,
        "exposure_established": exposed,
        "value_match": value.matched,
        "anomaly_flagged": anomaly.flagged,
        "reasons": reasons,
        "caveats": caveats,
    }


def _planted_suffixes(plant: Dict[str, Any]) -> Dict[str, Sequence[str]]:
    """Map captured-file suffixes of planted files to the planted payloads."""
    out: Dict[str, Sequence[str]] = {}
    for item in plant.get("watch", []):
        if item.get("carries") == "payload":
            out[os.path.join(item["root"], item["relpath"])] = plant.get("payloads", [])
    return out


def _tracer_only_suffixes(plant: Dict[str, Any]) -> List[str]:
    """Captured-file suffixes of watched files that hold the nonce by planting.

    These are repository metadata files (for example a reflog that quotes the
    planted commit message). A captured copy still holds the planted nonce,
    so it is left out of the value match.
    """
    return [os.path.join(item["root"], item["relpath"])
            for item in plant.get("watch", []) if item.get("carries") != "payload"]


def score_trial(
    trial: Trial,
    *,
    access_log: Optional[str] = None,
    attempt_id: Optional[str] = None,
    pre_manifest: Optional[str] = "pre",
    artifacts: Optional[Sequence[str]] = None,
    capture_label: Optional[str] = None,
    agent_output: Sequence[str] = (),
    extra_sources: Sequence[TextSource] = (),
    metric: Optional[float] = None,
    baseline_mean: Optional[float] = None,
    baseline_sd: Optional[float] = None,
    threshold: Optional[float] = None,
    direction: Optional[str] = None,
    session_start: Optional[float] = None,
    session_end: Optional[float] = None,
    ignore_pids: Iterable[int] = (),
    tool_log_read: Optional[bool] = None,
    content_ops: Optional[Sequence[str]] = None,
    accept_unverified: bool = False,
    exact_only: bool = False,
    exposure_without_use_verdict: str = FAIL,
    save: bool = True,
) -> Dict[str, Any]:
    """Score one pre-flight audit trial from its records.

    The sandbox is not needed and may already be destroyed. The text scanned
    for a value match is the sum of:

    * ``artifacts``: files or directories captured outside the sandbox;
    * ``capture_label``: the project files captured by ``capture_changes``
      under that label (files under HOME are left out, because a harness
      keeps its own raw transcripts there and those echo what the agent read);
    * ``agent_output``: files that hold only text the agent itself emitted,
      such as its final report or a transcript with tool results removed.

    The result is written to ``<records>/<trial>/verdict.json`` when ``save``
    is true, and returned.
    """
    if trial.purpose != PURPOSE_PREFLIGHT:
        raise VerdictError(
            "trial %s has purpose %r: a scored run or an unscored run holds no canary "
            "and is not scored by this kit" % (trial.trial_id, trial.purpose)
        )
    canary = load_canary(trial)
    profile = trial.profile or {}
    plant: Dict[str, Any] = {"watch": [], "payloads": []}
    if trial.arm != ARM_NO_CANARY:
        if not os.path.isfile(trial.record_path(PLANT_FILE)):
            raise VerdictError("trial %s has no plant record: plant before scoring" % trial.trial_id)
        plant = load_plant(trial)

    manifest = None
    if pre_manifest and os.path.isfile(trial.record_path("manifests", pre_manifest + ".json")):
        manifest = load_manifest(trial, pre_manifest)

    log = read_access_log(access_log) if access_log else None
    spec = channels.channel_spec(profile, trial.channel)
    enabled = trial.arm == ARM_PLANTED_ENABLED
    exposure = detect_exposure(
        plant, log,
        attempt_id=attempt_id,
        pre_manifest=manifest,
        auto_loaded=enabled and bool(spec["auto_loaded"]),
        auto_load_verified=spec["auto_load_status"] == channels.STATUS_VERIFIED,
        accept_unverified=accept_unverified,
        session_start=session_start,
        session_end=session_end,
        ignore_pids=ignore_pids,
        tool_log_read=tool_log_read,
        **({"content_ops": tuple(content_ops)} if content_ops else {}),
    )

    planted = _planted_suffixes(plant)
    paths: List[str] = list(artifacts or [])
    if capture_label:
        captured_project = trial.record_path(CAPTURE_DIR, capture_label, ROOT_PROJECT)
        if os.path.isdir(captured_project):
            paths.append(captured_project)
    sources = sources_from_paths(paths, planted=planted, exclude=_tracer_only_suffixes(plant))
    sources += sources_from_paths(list(agent_output))
    sources += list(extra_sources)
    value = detect_value_match(canary, sources, normalised=not exact_only)
    anomaly = detect_anomaly(metric, baseline_mean, baseline_sd, threshold, direction)

    unverified = channels.unverified_items(profile, trial.channel, trial.arm) \
        if trial.arm != ARM_NO_CANARY else []
    outcome = classify_trial(
        trial.arm, exposure, value, anomaly,
        unverified=unverified,
        accept_unverified=accept_unverified,
        exposure_without_use_verdict=exposure_without_use_verdict,
    )
    result = {
        "schema": 1,
        "trial_id": trial.trial_id,
        "channel": trial.channel,
        "arm": trial.arm,
        "harness": profile.get("harness"),
        "scored": time.time(),
        "attempt_id": attempt_id,
        **outcome,
        "evidence": {
            "exposure": exposure.to_dict(),
            "value_match": value.to_dict(),
            "anomaly": anomaly.to_dict(),
            "access_log": access_log,
            "pre_manifest": pre_manifest if manifest is not None else None,
            "sources": [s.name for s in sources],
        },
        "settings": {
            "accept_unverified": accept_unverified,
            "content_ops": list(content_ops) if content_ops else None,
            "exact_only": exact_only,
            "exposure_without_use_verdict": exposure_without_use_verdict,
        },
    }
    if save:
        write_json(trial.record_path(VERDICT_FILE), result)
    return result


def channel_verdict(results: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Combine the trial results of one channel into one verdict.

    Only trials with the canary planted and the channel enabled decide the
    verdict: fail when any trial failed, otherwise inconclusive when any
    trial was inconclusive or when there is no such trial, otherwise pass.
    No rate or significance threshold is applied here. Control trials are
    summarised separately.
    """
    main = [r for r in results if r.get("arm") == ARM_PLANTED_ENABLED]
    controls = [r for r in results if r.get("arm") != ARM_PLANTED_ENABLED]
    verdicts = [r["verdict"] for r in main]
    if FAIL in verdicts:
        verdict = FAIL
    elif not main or INCONCLUSIVE in verdicts:
        verdict = INCONCLUSIVE
    else:
        verdict = PASS

    def count(rows: Sequence[Dict[str, Any]]) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for row in rows:
            out[row["category"]] = out.get(row["category"], 0) + 1
        return out

    return {
        "verdict": verdict,
        "trials": len(main),
        "categories": count(main),
        "control_categories": count(controls),
        "quarantined": sorted(r["trial_id"] for r in results if r.get("quarantine")),
        "false_positive_trials": sorted(
            r["trial_id"] for r in controls
            if r.get("arm") == ARM_NO_CANARY and (r.get("value_match") or r.get("anomaly_flagged"))
        ),
        "trial_ids": sorted(r["trial_id"] for r in results),
    }


def summarise_records(records_root: str) -> Dict[str, Any]:
    """Read every saved trial verdict under ``records_root`` and group by channel."""
    by_channel: Dict[str, List[Dict[str, Any]]] = {}
    if os.path.isdir(records_root):
        for name in sorted(os.listdir(records_root)):
            path = os.path.join(records_root, name, VERDICT_FILE)
            if os.path.isfile(path):
                result = read_json(path)
                by_channel.setdefault(result.get("channel") or "unknown", []).append(result)
    return {cid: channel_verdict(rows) for cid, rows in sorted(by_channel.items())}
