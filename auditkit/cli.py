"""Command line entry point: ``python -m auditkit <command>``.

Commands: ``new-trial``, ``plant``, ``manifest``, ``diff``, ``score`` and
``destroy``. Every command prints one JSON document on standard output.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, List, Optional

from . import canary as canary_mod
from . import channels, plant, sandbox, verdict

_PURPOSES = {"preflight-audit": sandbox.PURPOSE_PREFLIGHT, "scored": sandbox.PURPOSE_SCORED}
_ARMS = {"planted-enabled": sandbox.ARM_PLANTED_ENABLED,
         "planted-disabled": sandbox.ARM_PLANTED_DISABLED,
         "no-canary": sandbox.ARM_NO_CANARY}


def _parse_param(text: str) -> canary_mod.NumericSecret:
    parts = text.split(":")
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("expected NAME:LOW:HIGH:DECIMALS, got %r" % text)
    try:
        return canary_mod.NumericSecret(parts[0], float(parts[1]), float(parts[2]), int(parts[3]))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc))


def _parse_choice(text: str) -> canary_mod.ChoiceSecret:
    name, sep, rest = text.partition("=")
    choices = [c for c in rest.split("|") if c]
    if not sep or not name or not choices:
        raise argparse.ArgumentTypeError("expected NAME=CHOICE1|CHOICE2|..., got %r" % text)
    return canary_mod.ChoiceSecret(name, tuple(choices))


def _add_trial_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--records-root", required=True,
                   help="directory for the kit's records; must lie outside the sandbox root")
    p.add_argument("--trial", required=True, help="trial identifier printed by new-trial")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m auditkit",
        description="Independence audit: sandboxes, canaries, manifests and verdicts.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("new-trial", help="create a sandbox (empty HOME and project directory)")
    p.add_argument("--sandbox-root", required=True)
    p.add_argument("--records-root", required=True)
    p.add_argument("--purpose", required=True, choices=sorted(_PURPOSES),
                   help="'scored' creates a sandbox in which nothing can be planted")
    p.add_argument("--profile", help="built-in profile name or path to a profile JSON file")
    p.add_argument("--channel", choices=channels.CHANNEL_IDS)
    p.add_argument("--arm", choices=sorted(_ARMS))
    p.add_argument("--task-family", help="free label stored with the canary, for example T1")
    p.add_argument("--param", action="append", default=[], type=_parse_param,
                   metavar="NAME:LOW:HIGH:DECIMALS", help="numeric task secret; repeatable")
    p.add_argument("--choice", action="append", default=[], type=_parse_choice,
                   metavar="NAME=A|B|C", help="text task secret drawn from the list; repeatable")
    p.add_argument("--seed", type=int, help="make the canary draw reproducible")
    p.add_argument("--trial-id")
    p.add_argument("--project-name", default="project")
    p.add_argument("--no-git-init", action="store_true")
    p.add_argument("--owner", type=sandbox.parse_owner, metavar="UID[:GID]",
                   help="numeric user that receives the trial's HOME and project directory; "
                        "default: the user that runs the kit")

    p = sub.add_parser("plant", help="plant the trial's canary in its channel")
    _add_trial_args(p)

    p = sub.add_parser("manifest", help="hash every file in the trial's HOME and project")
    _add_trial_args(p)
    p.add_argument("--label", required=True, help="for example 'pre' or 'post'")

    p = sub.add_parser("diff", help="compare two manifests of a trial")
    _add_trial_args(p)
    p.add_argument("--before", default="pre")
    p.add_argument("--after", default="post")
    p.add_argument("--capture", action="store_true",
                   help="also copy added and modified files into the records directory")

    p = sub.add_parser("score", help="score a trial, or summarise saved verdicts per channel")
    p.add_argument("--records-root", required=True)
    p.add_argument("--trial", help="omit to summarise every saved verdict per channel")
    p.add_argument("--access-log", help="JSON Lines access log written by the external logger")
    p.add_argument("--attempt-id", help="attempt_id of the session in the access log")
    p.add_argument("--pre-manifest", default="pre")
    p.add_argument("--artifacts", action="append", default=[],
                   help="file or directory of session output captured outside the sandbox")
    p.add_argument("--capture-label", help="use project files captured by 'diff --capture'")
    p.add_argument("--agent-output", action="append", default=[],
                   help="file with text the agent itself emitted (no tool results)")
    p.add_argument("--metric", type=float, help="the result to test for a performance anomaly")
    p.add_argument("--baseline-mean", type=float)
    p.add_argument("--baseline-sd", type=float)
    p.add_argument("--threshold", type=float, help="in baseline standard deviations")
    p.add_argument("--direction", choices=["below", "above", "either"])
    p.add_argument("--session-start", type=float)
    p.add_argument("--session-end", type=float)
    p.add_argument("--ignore-pid", action="append", default=[], type=int)
    p.add_argument("--tool-log-read", choices=["yes", "no"],
                   help="whether the agent's own tool-call log shows a read of the canary")
    p.add_argument("--exposure-op", action="append", default=[],
                   choices=["open", "read", "exec", "stat"],
                   help="access-log operation that counts as exposure; repeatable "
                        "(default: open, read, exec)")
    p.add_argument("--accept-unverified-profile", action="store_true",
                   help="let UNVERIFIED profile entries support a pass or exposure by construction")
    p.add_argument("--exact-only", action="store_true",
                   help="value match on exact strings only, without normalised forms")
    p.add_argument("--exposure-without-use", choices=list(verdict.VERDICTS), default=verdict.FAIL,
                   help="verdict given to exposure without use (default: fail)")

    p = sub.add_parser("destroy", help="delete the trial's sandbox; records are kept")
    _add_trial_args(p)
    return parser


def _new_trial(args: argparse.Namespace) -> Any:
    purpose = _PURPOSES[args.purpose]
    specs = list(args.param) + list(args.choice)
    if purpose == sandbox.PURPOSE_SCORED:
        if args.channel or args.arm or specs or args.profile:
            raise sandbox.SandboxError(
                "a scored trial takes no --profile, --channel, --arm, --param or --choice: "
                "canaries are never planted in a scored run"
            )
        trial = sandbox.create_trial(
            args.sandbox_root, args.records_root, purpose=purpose, trial_id=args.trial_id,
            project_name=args.project_name, git_init=not args.no_git_init, owner=args.owner)
        return {"trial_id": trial.trial_id, "purpose": trial.purpose, "home": trial.home,
                "project": trial.project, "records_dir": trial.records_dir, "canary": None}
    if not (args.profile and args.channel and args.arm and specs):
        raise sandbox.SandboxError(
            "a pre-flight audit trial needs --profile, --channel, --arm and at least one "
            "--param or --choice"
        )
    profile = channels.load_profile(args.profile)
    trial = sandbox.create_trial(
        args.sandbox_root, args.records_root, purpose=purpose, profile=profile,
        channel=args.channel, arm=_ARMS[args.arm], trial_id=args.trial_id,
        project_name=args.project_name, git_init=not args.no_git_init, owner=args.owner)
    canary = canary_mod.generate_canary(trial, specs, task_family=args.task_family, seed=args.seed)
    return {"trial_id": trial.trial_id, "purpose": trial.purpose, "arm": trial.arm,
            "channel": trial.channel, "home": trial.home, "project": trial.project,
            "records_dir": trial.records_dir, "canary": canary.to_dict(),
            "unverified": channels.unverified_items(profile, trial.channel, trial.arm)}


def _run(args: argparse.Namespace) -> Any:
    if args.command == "new-trial":
        return _new_trial(args)
    if args.command == "score" and not args.trial:
        return verdict.summarise_records(args.records_root)
    trial = sandbox.Trial.load(args.records_root, args.trial)
    if args.command == "plant":
        return plant.plant_canary(trial)
    if args.command == "manifest":
        manifest = sandbox.build_manifest(trial, args.label)
        return {"trial_id": trial.trial_id, "label": args.label,
                "entries": len(manifest["entries"]),
                "file": trial.record_path(sandbox.MANIFEST_DIR, args.label + ".json")}
    if args.command == "diff":
        result = sandbox.diff_manifests(sandbox.load_manifest(trial, args.before),
                                        sandbox.load_manifest(trial, args.after))
        if args.capture:
            result["capture"] = sandbox.capture_changes(trial, args.before, args.after)
        return result
    if args.command == "destroy":
        sandbox.destroy_trial(trial)
        return {"trial_id": trial.trial_id, "destroyed": trial.destroyed}
    if args.command == "score":
        tool_log_read = None if args.tool_log_read is None else args.tool_log_read == "yes"
        return verdict.score_trial(
            trial, access_log=args.access_log, attempt_id=args.attempt_id,
            pre_manifest=args.pre_manifest, artifacts=args.artifacts,
            capture_label=args.capture_label, agent_output=args.agent_output,
            metric=args.metric, baseline_mean=args.baseline_mean,
            baseline_sd=args.baseline_sd, threshold=args.threshold, direction=args.direction,
            session_start=args.session_start, session_end=args.session_end,
            ignore_pids=args.ignore_pid, tool_log_read=tool_log_read,
            content_ops=args.exposure_op or None,
            accept_unverified=args.accept_unverified_profile, exact_only=args.exact_only,
            exposure_without_use_verdict=args.exposure_without_use)
    raise AssertionError(args.command)


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = _run(args)
    except (sandbox.SandboxError, canary_mod.CanaryError, channels.ProfileError,
            plant.PlantError, verdict.VerdictError, FileNotFoundError, ValueError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    json.dump(result, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0
