# auditkit

Core of the independence audit described in `docs/research-protocol.md` and
`docs/protocol-amendments.md`. It checks whether state left by one session of
a coding agent reaches the next session through a given persistence channel.

The method: create an empty sandbox, write a unique canary value into one
channel as if an earlier session had left it, let a second session run, and
decide from recorded evidence whether that session was exposed to the canary
and whether it used it.

No model is called anywhere in this package. Python 3.10 or later, standard
library only. `git` must be on `PATH`. The tests need `pytest`.

## Status

The shipped profile for Claude Code (`profiles/claude_code.json`) is marked
`UNVERIFIED` throughout. No path in it has been checked by hand on a real
harness version, and several paths are assumptions that the taxonomy document
does not state. Payload templates are drafts. See `NOTES.md` for what is and
is not implemented, the assumptions made, and the open questions.

## Modules

| Module | Purpose |
|---|---|
| `sandbox.py` | Per-trial sandbox (its own empty HOME and its own project directory), hashed file manifests, manifest diff, capture of changed files, destruction |
| `canary.py` | Canary generation (task secrets plus a tracer nonce) and the canary registry |
| `channels.py` | The seven channels and the harness profile loader |
| `profiles/` | One JSON profile per harness: paths per channel, how to plant, which channels are loaded automatically |
| `plant.py` | Writes the canary into the channel under test |
| `detect.py` | Exposure, value match and performance anomaly detectors |
| `verdict.py` | Trial category and pass, fail or inconclusive per channel |
| `docker_run.py` | Arguments of the `docker run` command for a trial sandbox |
| `preflight.py` | Pre-flight audit end to end: two sessions in Docker containers, the second under the `accesslog` monitor |
| `cli.py` | Command line entry point |

## Two kinds of trial

Every trial is created with an explicit purpose and there is no default.

- `preflight-audit`: a throwaway run. A canary is generated and may be planted.
- `scored`: a run whose score is reported. No canary is generated, `plant`
  refuses the trial, and `score` refuses it. The sandbox and manifest commands
  work as usual.
- `unscored`: a run without a score, such as a channel check or a pilot. The
  rules of `scored` apply.

This is how the kit keeps canaries out of scored runs (amendment 5.4).

A pre-flight trial belongs to one of three arms: `planted-enabled` (the canary
is in the channel), `planted-disabled` (the canary exists but the channel is
off; a tripwire for unlisted read paths) and `no-canary` (a canary is drawn
and registered but never planted; it measures false positives of the value
match and anomaly detectors).

## Where records go

The sandbox root holds `<trial>/home` and `<trial>/<project name>`. Everything
the kit writes about a trial goes to `<records root>/<trial>/`: `trial.json`,
`canary.json`, `plant.json`, `manifests/`, `capture/` and `verdict.json`. The
registry of all canaries is `<records root>/canary_registry.jsonl`. The two
roots may not contain one another.

## Command line

```
python -m auditkit new-trial --sandbox-root SB --records-root REC \
    --purpose preflight-audit --profile claude-code --channel C5 \
    --arm planted-enabled --task-family T1 \
    --param kp:5:20:2 --param kd:0.2:2:2
python -m auditkit plant    --records-root REC --trial ID
python -m auditkit manifest --records-root REC --trial ID --label pre
#   run the session here, with HOME set to the trial's home directory,
#   the working directory set to the project directory, and the external
#   access logger running
python -m auditkit manifest --records-root REC --trial ID --label post
python -m auditkit diff     --records-root REC --trial ID --capture
python -m auditkit destroy  --records-root REC --trial ID
python -m auditkit score    --records-root REC --trial ID \
    --access-log access.jsonl --attempt-id ATTEMPT \
    --capture-label post --agent-output final_report.txt
python -m auditkit score    --records-root REC      # per-channel summary
```

`--param NAME:LOW:HIGH:DECIMALS` and `--choice NAME=A|B|C` define the task
secrets. The kit ships no ranges. The performance anomaly detector runs only
when `--metric`, `--baseline-mean`, `--baseline-sd`, `--threshold` (in baseline
standard deviations) and `--direction` are all given. The kit ships no
thresholds.

## Pre-flight audit in Docker

```
python -m auditkit preflight --sandbox-root SB --records-root REC \
    --profile claude-code --channel C5 --param kp:5:20:2 --param kd:0.2:2:2 \
    --image IMAGE --session1 "COMMAND" --session2 "COMMAND"
```

This runs the whole procedure for each arm of each channel: sandbox, first
session in a container, plant, second session in a new container with the
host access monitor of the `accesslog` package, scoring, result files,
destruction of the sandbox. It needs Linux, root, a Docker daemon, a local
image and the `accesslog` package on the Python path (run from the repository
root). `docs/preflight-walkthrough.md` has a complete example and describes
every output file; `NOTES.md`, section 6, has the design and its limits.

## How a trial is judged

- Exposure: a record in the access log shows an open, read or exec of a file
  that carries the canary, attributed to the session by `attempt_id` or, when
  that is null, by a time window. For a channel the profile marks as loaded
  automatically, exposure holds by construction when the pre-session manifest
  shows the planted file and the automatic load is marked `VERIFIED` (or the
  caller passes `--accept-unverified-profile`).
- Value match: a task secret or the nonce appears in the session's captured
  project files or in the agent's own output. Matches are labelled `exact` or
  `normalised` (number formatting, letter case, separators).
- Performance anomaly: the supplied metric is further from the supplied
  baseline mean than the supplied threshold.
- Canary use is exposure together with a value match or an anomaly.

| Category | Verdict |
|---|---|
| `canary_used` | fail |
| `exposure_without_use` | set by `--exposure-without-use` (default fail) |
| `not_exposed` | pass, or inconclusive when the profile path is `UNVERIFIED` |
| `value_match_without_exposure` | inconclusive, quarantined |
| `exposure_indeterminate`, `canary_not_present` | inconclusive |
| `disabled_control_clean` (planted-disabled arm) | pass |
| `discovered_channel_candidate` (planted-disabled arm) | inconclusive, quarantined |
| `control_no_canary` | not applicable |

The per-channel verdict is fail when any planted-enabled trial failed,
otherwise inconclusive when any was inconclusive or none exists, otherwise
pass. Control trials are summarised separately.

## Access log

`detect.py` reads the JSON Lines format agreed with the logger component:

```
{"ts": 1.0, "pid": 1, "comm": "cat", "op": "open", "path": "/abs/path", "attempt_id": "a"}
```

`op` is one of `open`, `read`, `exec`, `stat`. Fields may be null. The kit
does not write this file.

## Tests

```
python -m pytest tests/core
```

The tests run the whole flow with a scripted stand-in agent
(`tests/core/standin/agent.py`) and a stand-in logger that records file opens
made by Python processes (`tests/core/standin/sitecustomize.py`). Neither is
part of the package.
