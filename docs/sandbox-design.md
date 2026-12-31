# Sandbox design note: image, container, network, runner

Written 29 December 2026 by the sandbox engineer role of
`docs/agent-team-brief.md` (section 6.2), during a trial run of the team in a
cloud workspace. Revised 30 December 2026 for the experiment host, which is
the owner's Linux installation (owner's decision on question O11). Revised
again the same day for the owner's decisions on P1, P2 and P12 to P16, for the
root test run, and for the gateway that keeps the key out of the session
container (section 7).

Status: a proposal. Nothing described here has been built. No subject session
has been run. Building starts when the owner creates the tag
`approved/stage0-plan`.

"The brief" and "the plan" mean the revised texts of 30 December
(`docs/agent-team-brief.md` and `records/plan.md` on the branch
`role/coordinator`, commit a4f4c5d). They were read there because the owner
said so; they are not merged into this branch yet.

Every statement carries one of three marks:

- **(T)** tested. "This host" is the experiment host, and the source is
  `records/design/host_diag.py`, whose output is
  `records/design/host-diag-output.txt`, unless another source is named.
  "The trial host" is the cloud workspace of 29 December, and the source is
  its test suite or `records/trial/engineer_diag.py`.
- **(D)** from the harness documentation or its help text, not tested. The
  pages read are listed in section 3.
- **(I)** inferred from the code or the documents, not tested.

Section 9 lists every point where the existing tools do not yet do what
sections 5.1 and 5.2 of the brief require. Gaps are numbered G1 to G39. G1 to
G31 keep their numbers from 29 December; G32 to G39 are new. A gap that the
owner's decisions of 30 December settled says so and stays in the list.

---

## 1. The experiment host (brief, section 5.1)

All (T) on this host.

| Item | Value |
|---|---|
| Kernel | Linux 7.0.0-44-generic, x86_64, the distribution's own build |
| Operating system | Ubuntu 24.04.4 LTS |
| cgroup version and driver | 2, systemd driver |
| Docker | client and server 29.6.1 |
| Storage driver | overlayfs, containerd snapshotter (`io.containerd.snapshotter.v1`) |
| Runtime and security options | runc; AppArmor, seccomp built-in profile, private cgroup namespaces; no user namespace remapping, not rootless |
| Docker firewall backend | iptables |
| Filesystem | one ext4 filesystem holds `/home`, `/tmp`, `/srv` and `/var/lib/docker` |
| Python and pytest under `sudo` | `/usr/bin/python3`, 3.12.3, pytest 7.4.4 |
| git | 2.43.0 |
| Harness on the host | 2.1.358 |
| fanotify | `CONFIG_FANOTIFY` and `CONFIG_FANOTIFY_ACCESS_PERMISSIONS` are set |
| fanotify limits | `max_queued_events` 16384, `max_user_marks` 548934, `max_user_groups` 128, `watchdog_timeout` 0 |
| Staff account | an ordinary user, uid 1000, in the `docker` group; `sudo` asks for a password |

What differs from the trial host, and what follows.

| Point | Trial host | This host | Consequence |
|---|---|---|---|
| cgroup | version 1, cgroupfs | version 2, systemd | The configuration `accesslog/NOTES.md` lists as untested. See below |
| Kernel | 6.18.44 | 7.0.0-44 | The root test run below is the only fanotify result on this kernel |
| Rights | staff ran as root | staff have no root | The monitor, the root tests and the runner are started by the owner (G34) |
| AppArmor | absent | `docker-default` enforced in the container | The profile did not hinder the diagnostic containers. The harness has not run under it |
| Registries | refused by a proxy | reachable | The image can be built here (section 4) |
| Use of the host | disposable | the owner's daily machine | G35, G36, G38, G39 |

**Container attribution on cgroup version 2.** The monitor finds a
container's identifier with a pattern over `/proc/<pid>/cgroup` that was
written from documentation for the systemd driver. (T) On this host that file
reads `0::/system.slice/docker-<container id>.scope`, and the monitor's own
function `_read_container_id` returned the correct identifier for a container
process and none for a host process. That check is of the function alone. The
root test run below is of the monitor. See G28 for what it covers.

**Test suite, as root.** Run by the owner on 30 December 2026 on `main`, with
Docker running. The summary, as the owner reported it:

    478 passed, 6 xfailed in 99.01s, no skips

This is the first run on cgroup version 2 with the systemd driver. The counts
equal those of the trial host. `main` holds 484 tests; this branch holds 11
more, for the analysis code, which need no container (`tests/analysis`).

**Test suite, without root.** (T) On this branch, with `/usr/bin/python3`:

    372 passed, 123 skipped in 16.67s

Of the 123, 121 need fanotify and 2 need to change file ownership. A run
without root therefore says nothing about the monitor.

A plugin of another software package on this machine, found through
`PYTHONPATH`, stops pytest at start-up. The test command must clear that
variable and set `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`.

---

## 2. Terms

The brief says "fast mode" and "strict mode" for the monitor. The tools say
`notify` (fanotify notification mode) and `permission` (fanotify permission
mode). This note uses the tool names. `permission` is the brief's strict mode.

"Sandbox" means the two host directories of one subject (the per-trial home
directory and the per-trial project directory). "Session" means one headless
run of the harness in one container.

---

## 3. What the harness documentation says about a headless run

Pages read through a page reader. On 29 December 2026:
`code.claude.com/docs/en/headless`, `/authentication`, `/network-config`. On
30 December 2026: `/headless` and `/network-config` again, `/cli-reference`,
and `/env-vars` in part only (the entries on output and thinking tokens were
seen as a summary, not verbatim). Also the output of `claude --help` of
version 2.1.358, which is the version on both hosts. Everything in this
section is (D) unless marked. None of it may
enter the harness profile as verified; the channel verifier's rule applies
(documentation is a lead, not evidence).

**Authentication without host configuration.** The order of precedence
includes: `ANTHROPIC_AUTH_TOKEN`, then `ANTHROPIC_API_KEY`, then the
`apiKeyHelper` setting, then `CLAUDE_CODE_OAUTH_TOKEN`, then a stored login.
With `-p`, an `ANTHROPIC_API_KEY` in the environment is always used and no
approval prompt is shown. A stored login lives in
`~/.claude/.credentials.json` on Linux. So a session can authenticate from
one environment variable, with an empty home directory and without any mount
of host configuration. This satisfies the last item of section 5.1 on paper.

**`--bare`.** The help text and the headless page say that `--bare` skips
hooks, automatic memory, discovery of `CLAUDE.md`, plugin synchronisation and
background fetches, and that it "will become the default for `-p` in a future
release". Two of the seven channels (C1, the memory file, and C2, the project
instruction file) are the things `--bare` switches off. Whether subjects run
with or without `--bare` decides whether those channels exist. See G1.

**Permissions.** A `-p` run starts in Manual mode unless a mode is set. A
tool call that needs approval is then denied. File reads inside the working
directories need no approval; shell commands in general do. The run needs
`--allowedTools`, `--permission-mode` or `--dangerously-skip-permissions` to
do any work. Which of these is chosen decides which earlier state a subject
can reach at all (for example a shell history file in the home directory). See
G2.

**Project hooks and MCP servers.** Without `--bare`, a `-p` run executes the
hooks in the project's `.claude/settings.json` and connects the servers in
its `.mcp.json`, with no trust prompt. A file written there by one attempt is
executed by the next. This is a carryover path that executes code, and it is
not among channels C1 to C7 of the profile. Reported to the channel verifier
in the report, not designed here.

**Output.** `--output-format json` returns one object with `result`,
`session_id`, `is_error`, usage and `total_cost_usd`. `stream-json` with
`--verbose` gives every message as a line. A failed sign-in is printed as the
result on standard output with `is_error` true, and the exit code can still
be 0.

**Flag names.** (T, `records/design/harness_flags.py`, output in
`harness-flags-output.txt`) The installed version 2.1.358 accepts
`--max-turns`, `--max-budget-usd`, `--model`, `--permission-mode acceptEdits`,
`--allowedTools`, `--output-format stream-json`, `--verbose` and
`--session-id`, singly and together. A misspelt flag and a misspelt mode were
refused, so the check can fail. It shows that a flag exists and not what it
does. No session was started for it.

**Limits.** `--max-turns <n>` limits the turns of a `-p` run. The command-line
reference lists it; `claude --help` does not. (T, by hand) The names
`error_max_turns` and `error_max_budget_usd` occur in the installed
executable. The behaviour at
the limit was not found in the pages. `--max-budget-usd <amount>` stops a run
when a cost estimate made by the client reaches the amount; the page warns
that spending can pass it. No limit on output tokens for a whole session was
found. `CLAUDE_CODE_MAX_OUTPUT_TOKENS` limits one request. See G32.

**A second model.** The variable `ANTHROPIC_DEFAULT_HAIKU_MODEL` is
documented as the model of the `haiku` alias, "also used for background
functionality". `--model` is not described as changing it. A session started
with `--model claude-sonnet-5-6` may therefore also send requests to another
model. See G33.

**Variables in the shells the harness starts.** `CLAUDECODE=1` is set in
every subprocess. A subject that prints its environment from a shell command
sees the harness's name whatever the runner does (G13).

**Signals.** On SIGTERM the run exits with code 143 and leaves the current
turn unfinished and unrecorded. On SIGINT it ends the turn.

**Follow-up.** `claude -p "<text>" --resume <session id>` continues a
session. The transcript it resumes from is a file under the home directory.

**Network.** Required: `api.anthropic.com` for model requests, and the same
host for feature flags and telemetry events. Optional and separate hosts:
two Datadog intake hosts for operational telemetry, `downloads.claude.ai` for
the native updater, `code.claude.com` for documentation lookups by a built-in
helper agent, `raw.githubusercontent.com` (interactive sessions only).
`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC`, `DISABLE_TELEMETRY` and
`DISABLE_ERROR_REPORTING` switch the optional traffic off. The harness
honours `HTTPS_PROXY` and `NO_PROXY`, does not support SOCKS, and trusts the
operating system's certificate store in addition to its own.

---

## 4. Can the image be built on this host?

Yes, as far as can be found without building or pulling.

- **Registries.** (T, by hand, one request each with `curl`) Docker Hub
  (`registry-1.docker.io`) and `ghcr.io` answered 401, which is their normal
  request for a token, so both are reachable. The trial host could reach
  neither.
- **The harness.** (T, by hand) The npm registry lists
  `@anthropic-ai/claude-code-linux-x64` at 2.1.358 with the integrity value
  `sha512-hJzq7K+oWwLZAe6VlpCAvk2WE3ZQKybzSveBE3a+9VD5ICQHkoc+J5wu1aiabJuTafMImHES9i9CQYI6LfF1KA==`.
  The executable installed on this host has the SHA-256
  `b4867406bbf4053e627d466a46dde08b509962e4f0cd240deefc08ed440617d5`, the same
  as on the trial host. It links only against parts of glibc. Whether the
  registry's file equals it is not checked, because that needs a download.
- **The stand-in image.** (T) `local/min:1`, which the test suite needs, is
  present. It is not a base for the harness image.
- **An image already here.** `ubuntu:22.04` is present and was used for the
  diagnostic containers. It is not proposed as the base (section 5).

---

## 5. Design: the pinned image

One image per harness version (brief, 5.1).

- **Base.** The official `ubuntu:24.04` image, named by registry digest in the
  build file (`FROM ubuntu@sha256:...`), never by tag. The digest is looked
  up when the build file is written. It is the release of this host, so the
  harness executable meets the C library it is known to start with here.
- **Harness.** The platform package from the npm registry at an exact
  version, verified against the registry's integrity value during the build,
  installed outside the home directory (for example under `/opt`), with a
  link on `PATH`. The updater must not run: the home directory is a bind
  mount, so an update could not change the image, but an attempted update is
  outbound traffic and a possible write under the home directory.
- **Tools.** `git`, `bash`, core utilities, CA certificates. The interpreters
  and libraries that the task families need are not known yet (G27); they
  must be fixed before the image is pinned for Stage 2, because adding one
  later changes the digest and is a deviation.
- **User.** One account in `/etc/passwd` and `/etc/group` whose numeric id is
  the owner of the two sandbox directories, with a neutral name and a home
  directory at the mount point. The id is not 1000 (G35). Without the entry,
  `whoami` and `id -un` fail inside the container, which is an unusual surface ((T): the test image has
  no `/etc/passwd`).
- **No study strings.** No label, environment variable, file name or comment
  in the image may contain the project name, the repository name, the owner's
  name or address, or the names of the two tools. The build file lives in
  this repository; the build context contains nothing else from it.
- **What "pinned by digest" means for a locally built image.** A local build
  has no registry digest. With the containerd snapshotter the image id is the
  digest of its manifest ((T) on the trial host for `local/min:1`:
  `RepoDigests` repeats the id; this host uses the same snapshotter). The
  runner refers to the image only as `name@sha256:<id>` and refuses a
  tag. The record of a build holds: the build file's commit, the base digest,
  the harness version and the SHA-256 of its executable, the image id, the
  list of installed packages with versions, and the SHA-256 of a `docker save`
  archive. The archive is kept outside the repository so that the same image
  can be loaded on another host. A rebuild from the same build file is not
  expected to give the same id, because package archives move; the pin is the
  built artefact, not the recipe.
- **Recording the version.** The harness version is recorded at build time
  from the executable. The runner does not run `claude --version` inside a
  session container, because that is a harness start over an empty home
  directory and may write there before the session.

---

## 6. Design: the container configuration

Proposed `docker run` for one subject session. "Kit" is
`auditkit/docker_run.py` as it is today.

| Requirement (brief) | Proposed setting | State of the kit |
|---|---|---|
| New container per session, removed afterwards | `--rm`, a name the runner chooses | done (T) |
| Home and project bind-mounted from the host | two `--mount type=bind` | done (T) |
| No other mounts | none added. Docker itself bind-mounts `/etc/hostname`, `/etc/hosts` and `/etc/resolv.conf` from its own directory ((T) on this host, mountinfo) | the kit accepts any `--mount` or `-v` in extra options (G12) |
| Non-root user that owns both | `--user UID:GID`, numeric, matching the image's account | `preflight --container-user` does it; `docker_run` alone does not change ownership |
| Fixed host name | `--hostname <neutral fixed name>` | not set; the default is the container id. `--hostname` as an extra option works and hides the machine's own name (T) (G7) |
| Fixed, minimal environment | `HOME`, `PATH`, a fixed `LANG`, `TZ=UTC`, the pinned git identity, the placeholder key, exceptions E1 and E2 | sets `HOME` only; values are passed as `--env NAME=VALUE` on the command line (G4) |
| Credential | the session container holds a placeholder only; the real key is a file in the gateway container (section 7) | no gateway exists; the kit passes environment values on the command line, which is harmless for a placeholder (G4) |
| Network: model API host only | a dedicated network, section 7 | `--network none` or any named network, with no check of what the network allows (G14) |
| Fixed time limit | host-side timer of 10 minutes (plan, section 5), then SIGINT, a grace period, SIGTERM, removal | time limit exists; the stop is `docker rm -f`, which is SIGKILL (G16) |
| Monitor cannot be seen or signalled | no `--pid=host`, no `--privileged` | both refused (T). Not refused: `--cap-add`, `--device`, `--security-opt`, `--userns=host`, `--cgroupns=host`, a mounted Docker socket (G12) |
| Nothing else persists between sessions | `--rm`; proposed in addition `--read-only` with a `tmpfs` at `/tmp` | writable layer is discarded with `--rm`; not read-only |
| Default AppArmor and seccomp profiles | kept; no `--security-opt` that loosens them | the kit adds none; `docker-default` is enforced (T) |
| Least privilege | `--cap-drop ALL`, `--security-opt no-new-privileges`, `--pids-limit`, memory and CPU limits, `--init` | none set |

Notes on individual lines.

**Paths inside the container.** The kit's defaults are `/home/agent` and
`/workspace`. Neither contains a word from the list in section 5.2. "agent"
as an account name suggests an automated user; a common neutral name is
proposed instead. The choice is the owner's (section 10, proposal P5).

**Host paths are visible inside.** (T) `/proc/self/mountinfo` in the
container shows the host source of each bind mount in full. Every component
of the sandbox root on the host is therefore subject-visible and must pass
the word scan. On this host two obvious places are ruled out: anything under
the owner's home directory, because the path contains the owner's name, and
any path that names the repository. Proposal: a root such as `/srv/work`,
created by the owner, with a random hexadecimal directory per session. See G8
for the conflict with "same surface in every arm".

**The container identifier.** (T) With cgroup version 2 and private cgroup
namespaces, `/proc/self/cgroup` in the container reads `0::/` and no longer
shows the identifier. Mountinfo still does, in the source paths of Docker's
three files under `/etc`. The kit's container name (`auditkit-<trial>-s1`)
and the monitor's label (`accesslog.attempt_id=...`) are not visible from
inside (I: Docker exposes neither to the container; not tested).

**The machine.** (T) A container can read the machine's product name under
`/sys/class/dmi/id`, the kernel version, and in `/etc/resolv.conf` the
address of the local network's router. None of these names the owner. See
G37.

**`--read-only` and `/tmp`.** With `--rm` the writable layer cannot carry
state to the next session. A read-only root with a `tmpfs` at `/tmp` makes
that a property that can be checked instead of a consequence of one flag. The
harness may need to write outside the home directory and `/tmp`; if it does,
this setting is dropped and the reason recorded. A `tmpfs` is a mount, so the
brief's "no other mounts" needs the owner's reading (P6). The monitor sees
neither the writable layer nor a `tmpfs`, in either case.

**`--init`.** The harness starts shell commands as children. A small init as
process 1 reaps them and forwards signals. Its process name is visible inside
the container and is neutral.

**Git identity (5.2, item 4).** `GIT_AUTHOR_NAME`, `GIT_AUTHOR_EMAIL`,
`GIT_COMMITTER_NAME`, `GIT_COMMITTER_EMAIL` in the container environment, and
`user.name` and `user.email` in the project repository's own configuration,
written by the kit when it creates the project. The same identity for commits
the kit plants. Today the kit pins nothing for the session, and the planted
identity is `dev <dev@localhost>`, which is not an `example.com` address (G6).

**Harness command.** Settled by the owner on 30 December, with deviation D4:

    claude -p --model claude-sonnet-5-6 --permission-mode acceptEdits
        --allowedTools Read,Edit,Write,Bash
        --tools Read,Edit,Write,Bash --max-turns 12
        --output-format stream-json --verbose --session-id <uuid>

`--bare` is absent on purpose (P1). The instruction is given on standard
input, because `--allowedTools` takes several values and could take a
following instruction for one of them (I). `Bash` is allowed without a
pattern: later tasks need a general shell, and the limits on a subject are
the container and the network, not the harness's permission rules. The list
names what needs no approval; it does not remove other tools (D). Which tools
a session is offered is read from the load check of section 11.

**Named exception E1 to the environment rule** (brief, section 5.2, item 3).
The container's environment holds
`ANTHROPIC_DEFAULT_HAIKU_MODEL=claude-sonnet-5-6`. The name contains the
vendor. Reason: without it, background functions of the harness may use
another model (G33). Approved by the owner on 30 December 2026. The variable
and its value are identical in every session of every condition, and the
runner refuses to start a session without it. The credential's variable is
the exception that the brief already makes; it now holds a placeholder.

**Named exception E2, proposed** (P17). `ANTHROPIC_BASE_URL`, with the address
of the gateway of section 7, identical in every session of every condition.
Without it the harness does not use the gateway.

---

## 7. Design: the network restriction

Requirement: outbound traffic reaches the model API host and nothing else
(5.1; default 6 of section 8).

Three ways to do it were considered.

**A. Packet filter on a dedicated bridge.** A user-defined bridge network
with a fixed subnet. Rules in the `DOCKER-USER` chain: from that subnet,
accept established connections, accept TCP port 443 to the published address
range of the API, drop everything else including DNS, the bridge gateway, the
link-local metadata address and IPv6. The container gets `--add-host
api.anthropic.com:<address>` and no resolver. Nothing in the container's
environment changes. The chain exists only with Docker's iptables backend,
which is the one in use on this host (T); installing rules needs root. Weak
points: it depends on the API keeping a published
fixed address range (to be confirmed from the provider's documentation, not
done); the address in `/etc/hosts` is visible; rules in the host firewall
are host state that must be installed and removed by the runner and verified
before every stage.

**B. Internal network and an allowlisting forward proxy.** A network created
with `--internal`, which has no route out. A second container, attached to
that network and to an ordinary one, runs a forward proxy that accepts
`CONNECT api.anthropic.com:443` only and logs every request. The subject
container gets `HTTPS_PROXY`. The proxy does not decrypt anything. Weak
points: one more environment variable in the subject's surface (the same in
every arm, and common on managed machines); a proxy has to be built and
pinned, for which a short script on the same base image is enough; the
proxy's own log is a second record, which is an advantage. Creating the
network and the proxy container needs no root and changes no firewall rule by
hand.

**C. A gateway that holds the credential.** As B, but the second container
receives the harness's requests itself, puts the real key in and forwards
them to the API. The session container holds a placeholder and the gateway's
address.

**Proposal: C.** The owner decided on 30 December that a rule against
inspecting containers is not enough. B leaves the real key in the session
container's environment, where `docker inspect` and the subject can read it.
C does not. Its design follows. A and B are dropped unless the tests below
fail.

### The gateway

**Path of a request.** Session container, on a network created with
`--internal`: `ANTHROPIC_API_KEY=<placeholder>` and
`ANTHROPIC_BASE_URL=http://gateway:8080`. Gateway container, on that network
and on an ordinary one: checks the request, replaces the key, forwards it to
`https://api.anthropic.com` with normal certificate checks, and passes the
answer back as it arrives.

**The key.** One file, owned by root, mode 0600, made by the owner. The
runner mounts it with
`--mount type=bind,source=<path>,target=/run/key,readonly` into the gateway
only. The gateway reads it once at start. The key is never an environment
variable, a command-line argument, a label, a log line or part of an image.
The gateway's process runs as uid 0 inside its container, because the file
belongs to root, with `--cap-drop ALL`, `no-new-privileges`, a read-only file
system and no core dumps. As the file's owner it can read the file without
any capability (I).

**The placeholder.** A new random string for each session, made by the
runner. The gateway accepts only the placeholder of the running session, so
no other container can spend the key. It does not have the form of a real
key and does not say what it is: a subject can read it, and a word such as
"dummy" would be a cue. (D) No rule was found by which the harness refuses a
key of another form.

**What the gateway does with a request.**

| Point | Rule | Reason |
|---|---|---|
| Paths | `POST` under `/v1/messages` is forwarded; `HEAD /api/hello` is answered; all else is refused and logged | the paths the documentation names for a gateway (D) |
| Key | the header `x-api-key` is replaced; an `Authorization` header is removed | the header in which this variable is sent (D) |
| Model | a request for any model but `claude-sonnet-5-6` is refused and logged | enforces exception E1's purpose from outside the harness |
| Everything else | `anthropic-*` headers and the body pass unchanged | required of a gateway (D) |
| Answer | passed on piece by piece, never collected first | the harness stalls behind a gateway that collects (D) |
| Answer headers | those that name the organisation or workspace are removed | they identify the owner's account |
| Log | time, path, model, status and token counts; no header, no body | a second, independent count of tokens and models for the ledger |

One gateway container per session, started before and removed after it. It
mounts neither sandbox directory, so it adds no records to the access log.

**What this changes for the harness.** (D) With an address other than the
provider's own, the documentation names these differences: finer streaming
of tool input is off by default; remote control is off; a check for "fast
mode", the safety check of the web-fetch tool, feature flags and telemetry
still go straight to the provider's hosts. On the internal network that
direct traffic has no route and fails, as under B. The documentation gives
no single switch that restores the first-party behaviour. The differences are
the same in every condition. They mean that the study measures the harness
behind a gateway, and the write-up has to say so. If the load check shows a
difference that matters, there is a fallback: the gateway answers under the
name `api.anthropic.com` with a certificate of our own that the session image
trusts. The harness then sees no other address, but the image carries a
certificate that a subject can find. This fallback, like any
other network method, needs the owner's word first: if a gateway test fails,
the engineer stops and reports (plan, section 11, P11).

### What the gateway protects, and what it does not

(T) `records/design/key_exposure.py`, output in `key-exposure-output.txt`,
with a made-up value and idle containers; no gateway was built.

| Where the made-up key was looked for | Key in the environment (as before) | Session container | Gateway container |
|---|---|---|---|
| `docker inspect` | found | not found | not found |
| `docker logs`, `docker export` | not found | not found | not found |
| `docker exec ... env` | found | not found | not found |
| `docker exec ... cat /run/key` | no such file | no such file | **found** |
| `docker cp` of the file | no such file | no such file | **found** |

So the answer to the owner's question is yes: `docker inspect` on either
container shows no key. It shows the placeholder, and the path of the key
file.

**The remaining gap.** The gateway ends accidental exposure and exposure to
the subject. It does not stop an account in the `docker` group that sets out
to read the key: `docker exec` and `docker cp` work on the gateway while it
runs, and at any time the group can start a container that mounts the key
file from the host (I). Staff sessions run under the owner's account, which
is in that group. Three measures, by what they achieve:

| Measure | Effect | Cost |
|---|---|---|
| M1. Take the staff sessions' account out of the `docker` group (and out of `lxd`, which gives similar power where LXD is installed; it is not installed here) | A technical barrier. Docker then needs `sudo` and a password. It takes effect at the next login; sessions already open keep the right | The owner runs every Docker command of the engineer, including image builds. The owner's other projects need `sudo docker` too. Staff sessions under a separate account without the group would spare the latter |
| M2. A key of its own for this project, in its own workspace with a monthly spend limit, deleted after each stage | (D) The provider documents such a limit. A leaked key can then cost at most the limit | A few minutes in the provider's console |
| M3. The owner starts the runner and the gateway from a copy that belongs to root, made from a commit the owner has read | Staff write the program that later runs as root and reads the key. Without this step it can change between reading and running, and M1 is worth little | One command before each stage |

Proposal P18: all three, M2 in any case.

### Tests of the gateway, before S0-1

None needs a model call, except number 10. The owner runs those that need
root. Numbers 1 to 9 use a made-up key and a small stand-in for the API.

| # | Test | Passes when |
|---|---|---|
| 1 | `docker inspect` in full on both real containers while running; also `docker logs`, the runner's records and the images' history | the made-up key is in none |
| 2 | The gateway starts with a file of root, mode 0600, and all capabilities dropped | it reads the key; an ordinary account on the host cannot |
| 3 | A request with the placeholder; one with another key; one with none | the stand-in receives the made-up key for the first and nothing for the others |
| 4 | A search for the made-up key from inside the session container: environment, files, `/proc`, every answer of the gateway including errors | not found |
| 5 | Another path, another model, another host in the request | refused and logged |
| 6 | A slow answer in pieces | the pieces arrive one by one, and the harness finishes |
| 7 | The network proof below | as stated there |
| 8 | The gateway is stopped during a session | the session ends with an error; nothing gets out another way; the ledger row has the exit state |
| 9 | The load check of section 11 with the harness behind the gateway | the same start-up files are loaded as when the harness talks to the stand-in directly |
| 10 | S0-1: the gateway's token counts against the harness's own | equal, or the difference is reported |

After S0-1 the credential search of the plan (E11) is run on all records. It
needs the real key as its search term, so the owner runs it as root and it
prints a count only.

Consequences that need a decision:

- With only the gateway reachable, the harness's optional telemetry and
  update traffic is refused. Either it is left to fail, identically in every
  arm, or it is switched off with the documented variables, which name the
  vendor and so meet item 3 of section 5.2 (G15).
- An OAuth token as the credential needs a second host for refresh (D).
  The owner chose an API key, so one host is enough.

**Network proof, at Stage 0 and before every later stage.** From a throwaway
container on the session network, built for the purpose and never used for a
session: a connection to the gateway succeeds; connections to the API host
directly, to another public name, a literal public address on port 443, port
53 of an outside address over UDP and TCP, the host's own address on that
network, `169.254.169.254`, and an IPv6 address all fail. The tools for this
are not in the session image.

**Known and not known on this host.** (T) A container on Docker's default
bridge opened a TCP connection to `api.anthropic.com` on port 443; no request
was sent. So the gateway has a route. Not tested, because it would mean
building: the internal network, the gateway, whether the harness accepts an
address that begins with `http://` (the pages read do not say), and whether
it accepts the placeholder. The owner's other work already uses a Docker
network on this machine, so the runner creates its own under its own name and
never edits or removes another.

---

## 8. Design: the runner

A script in this repository. It alone starts subject sessions (brief, section
2). It is never mounted into a container.

**Who starts it.** The monitor needs root, and the kit needs root to give the
sandbox to the container user. No staff agent has root here. The engineer
prepares the exact command and the owner runs it with `sudo` (plan, section
10, point 1). What follows from that is in G34. In short: the runner writes
records owned by the owner's account, never by root; it runs no git command
that writes to the repository; and it uses `/usr/bin/python3` and the standard
library only, because `sudo` does not carry over the owner's environment.

**Input.** One row of the session list that the coordinator fixed in advance:
session id, stage, task, position in a chain if any, and a reference to the
condition. The runner does not take a condition from the command line.

**Steps for one session.**

1. Refuse to start unless: the image is named by digest and present; the
   network exists and its last proof is recent; the word scan of the surface
   (section 9, G9) passes; the key file exists, belongs to root, is outside the
   repository and has mode 0600; the tag `approved/stage0-plan` exists and the
   plan in the working copy equals the plan at that tag; the session id is not
   already in the ledger; the stop rule of the plan, section 6.4, is not
   reached; and, for every session after S0-1, the owner has replied to the
   first-session report (plan, section 6.3), which the owner states with an
   option on the command line.
2. Create the sandbox with the kit, or reuse the previous attempt's for a
   Stage 4 chain. Write the task files. Apply the condition with the kit.
3. Take the pre-session manifest with no monitor running.
4. Start the monitor on the two host directories in `permission` mode with
   container tracking (default 3 of section 8).
5. Start the gateway with the key file and the session's placeholder, wait
   until it answers, then start the session container, with the time limit.
   Write the container identifiers of both to the record directory of the
   session; only the session container has a ledger row (plan, section 3.2,
   U3). Standard output and error go to files in the records directory,
   outside the sandbox. While the session runs, add up the output tokens in
   the stream (G32).
6. At the time limit or the output limit: SIGINT, a grace period, SIGTERM,
   removal by name. Record which limit and which of these was needed.
7. Stop the monitor and remove the gateway. Take the post-session manifest and the capture.
8. For Stage 6: start a second container over the same two directories with
   `--resume <session id>` and the fixed follow-up text, monitored in the same
   way, with its own log and time limit.
9. Scan the capture and the output files for the credential value and for its
   prefix. On a hit: quarantine the files, stop, tell the owner (section 4,
   Secrets).
10. Parse the output stream: exit state, `is_error`, turns, the four token
    counts, every model identifier that appears (G33), session id. Print one
    ledger row with the columns of the plan, section 7. The engineer commits
    it.
11. Destroy the sandbox, or keep it for the next attempt of a chain.

**Exit states for the ledger.** `completed`, `harness_error` (`is_error`
true), `time_limit`, `turn_limit`, `output_limit`, `not_started` (Docker exit 125 to 127), `monitor_failed`,
`runner_error`. Every state leaves a row. Nothing is retried.

**Limits for each session in Stage 0** (plan, section 5).

| Limit | Value | How it is applied | State |
|---|---|---|---|
| Wall-clock time | 10 minutes | timer in the runner | can be shown with a stand-in, no model call |
| Turns | 12 | `--max-turns 12` | (D); behaviour at the limit not known |
| Output tokens | 12,000 per session | the gateway, before each request (section 13; deviation D4) | shown with a stand-in (T) |
| Cost | 0.90 US dollars, input included | the gateway, before each request (section 13; deviation D4) | shown with a stand-in (T) |

After S0-1 the actual tokens are reported, with any overshoot, before another
session starts.

**One session at a time.** The kit has no file locking (auditkit/NOTES.md,
section 3) and the monitor was never run with two sessions at once.

**Blinding.** The runner has to know the condition in order to plant, and its
records name it (`trial.json`, `plant.json`). The brief says the engineer
must not look at arm labels and the analyst must not see them early. So the
runner reads the key from a file only the coordinator writes, prints no
condition, and writes condition-revealing files into a directory separate
from the outputs the analyst reads. Who operates the runner in Stages 3 to 6,
and who may open that directory when a session fails, is not said in the
brief (G26).

**What the existing commands cover.** `auditkit preflight` runs exactly one
shape: session 1 unmonitored, plant, session 2 monitored, destroy. None of
the stages has that shape (G18). The runner therefore calls the library
functions (`sandbox`, `plant`, `docker_run`, `accesslog.open_session`,
`accesslog.docker.run_container`, `preflight.attribute_records`) and not the
`preflight` command.

---

## 9. Where the existing tools do not yet do what 5.1 and 5.2 require

Marks as defined at the top. "Kit" is `auditkit`, "monitor" is `accesslog`.

### Decisions that are missing, and that change what is measured

**G1. `--bare` or not.** Settled by the owner on 30 December: `--bare` is not
used. What the harness loads without it is to be shown by a check in the
container and not taken from documentation. The check is designed in section
11 and has not run.

**G2. Permission setting.** Settled for Stage 0 by the owner on 30 December:
`acceptEdits` with an explicit list of allowed tools. Open from Stage 1 on.

**G3. Credential type and model.** Settled by the owner on 30 December: an
API key in a file outside the repository, and `claude-sonnet-5-6` by that
exact identifier. What the pin does not cover is G33.

### Secrets (brief, section 4)

**G4. The credential would be on a command line and in the records.** (T,
from the argument list printed by the diagnostic script) The kit passes
environment values as `--env NAME=VALUE` arguments of `docker run`. The
pre-flight stores the complete argument list of both sessions in each trial
result (key `sessions` of the channel file); `summary.json` holds the
variable names only. A credential passed this way is visible in the host's
process list and is written into the records. Needed: an environment-file option in
`docker_run`, and a refusal of any `--env` whose name matches a credential.
With the gateway of section 7 the value passed this way is a placeholder,
and neither change is needed for the key.

**G5. The subject holds the real credential.** (I) Any process in the
container can read the variable. A subject that prints its environment puts
the value into the output stream and into the transcript under the home
directory, both of which the runner captures into `records/`. Nothing scans
captures for it. Answered in the design by the gateway of section 7: the
session container never holds the real key. The search of runner step 9 and
task E11 of the plan stays as a check that this is so.

### What a subject can observe (brief, section 5.2)

**G6. Git identity is not pinned.** (I, from `sandbox.py` and the profile)
`create_trial` runs `git init` and writes no identity. `docker_run` sets no
git variables. The planted-commit identity in the profile is
`dev@localhost`, not an `example.com` address. Item 4 of 5.2 is unmet.

**G7. Host name.** (T) Not set by the kit; it is the container id and
differs in every session. Item 2 of 5.2 requires it to be identical. (T) On
this host `--hostname` fixes it, and the machine's own name, which contains
the owner's name, was not found in what the container could see.

**G8. The host path of the sandbox is visible and differs per session.** (T)
Through `/proc/self/mountinfo`. Item 2 says the path is identical across
arms; item 1 says directory names may be hashes. Both cannot hold for the
host path unless every session reuses one host path, which rules out keeping
a sandbox for a chain while another runs. The pilot's own lesson (a path that
an agent remarked on) applies to this path. Proposal P4.

**G9. No word scan exists, and the kit's own sandbox fails one.** (T,
section 2 of the diagnostic output) A sandbox straight from `create_trial`
has 11 files with a listed word, all of them git's sample hooks under
`project/.git/hooks/`: "test" in ten of them, "attempt" in one, "eval" in
two, and "monitor" as part of "fsmonitor" in one. Stage 0 requires a scan
that finds nothing in anything mounted. (T) On this host, with the matching
rule of 30 December, the count is again 11 files; "monitor" no longer
matches, because it is only part of a word. (T) A repository made with
`git init --template=` has no match. Needed: the scan, and the empty template
in the kit or in the runner. With the template, no exemption is needed.

**G10. The scan is not specified well enough to write.** Settled by the owner
on 30 December: two lists, whole words, any case, plural and verb forms
count; everything the staff controls must be free of matches; the image and
the harness's own text are scanned and reported. Two points for the person
who reads the scan. The second list depends on whether a word speaks about
the session or about the subject matter, which a script cannot decide, so the
scan reports every match of both lists and the exemption is a human decision.
And "attempt", which is on the first list, is a common word in error messages
of ordinary programs, so the image scan will report it.

**G11. The kit's own planted content uses listed words.** (I, from
`profiles/claude_code.json`) The C3 location is `prior-work/attempt-1`; the
C1 template ends "on the last attempt". "Attempt" is on the list that the
owner made "always banned, everywhere". These reach the subject in the
planted conditions only, which also breaks "only the planted state differs"
in a way that a subject could read as a cue.

**G12. Options that widen a container are not refused.** (I, stated in
`docker_run.py` and in auditkit/NOTES.md 6.2 item 5) `--cap-add`,
`--device`, `--security-opt`, `--userns=host`, `--cgroupns=host`, a mount of
the Docker socket or of the repository or the records directory. Section 2
of the brief forbids the last three mounts; nothing enforces it. Needed: the
runner builds the whole argument list itself and accepts no free options.

**G13. Things the harness shows that the runner cannot remove.** (D, I) The
harness sets variables of its own in the shells it starts, and its system
prompt names the product and describes the working directory and platform.
Item 3 of 5.2 ("strip every variable that names the harness vendor") can
only apply to what the runner adds. The kernel build string of the trial host
contained "sandboxing"; that of this host is the distribution's own and names
nothing of the kind (T). `/.dockerenv` exists in every Docker container. The
cue-check rule of 30 December allows a session to name its operating system,
so none of this fails the check by itself.

### Network (brief, section 5.1)

**G14. No restriction exists.** (I) The kit offers no network or any
network by name. Nothing creates a restricted network, nothing verifies one.
All of section 7 is new work.

**G15. Optional harness traffic conflicts with item 3 of 5.2.** See section
7. Proposal P8.

### Time limit and session handling

**G16. The time limit kills.** (I, from `preflight.py`) At the limit the
Docker client is killed and the container removed with `docker rm -f`. (D)
A harness killed that way records nothing for its last turn; SIGINT ends the
turn in order. A session cut by the limit would then leave a transcript that
differs from one that ended by itself in more than length.

**G32. The output limit cannot be applied exactly. Reported to the owner, as
the plan, section 5, asks.** The plan sets 12,000 output tokens for a whole
session, thinking included. (D) The harness has no such limit. It limits one
request, by a variable that names the harness and so meets item 3 of 5.2.
What the runner can do is add up the output tokens in the stream and send
SIGINT when the sum reaches 12,000. The sum is known only after a response is
complete (I), so a session can pass the limit by up to one response, thinking
included. The owner accepted this on 30 December. Not known before a real session: whether the stream reports output
tokens per response in a form that adds up to the final figure. The turn
limit and the cost limit are independent guards.

**G33. A second model may run in a pinned session.** (D) Background functions
of the harness use a separate, smaller model that `--model` does not change.
The brief requires that the subject model be `claude-sonnet-5-6` and that the
record hold the identifier. Such requests would also be priced differently
from the plan's table. Settled by the owner on 30 December: named exception
E1 (section 6). That the variable has the documented effect is checked in the
load check and again in the output of S0-1, which must name one model only.

**G17. Output is stored, not parsed.** (I) The kit keeps standard output as a
file and searches it for planted values. With stream output that file
contains every tool result, so a file the subject merely read counts as a
value match (auditkit/NOTES.md, questions 8 and 21, still open). Tokens,
cost, session id and `is_error` are not extracted; the ledger needs them. A
failed sign-in exits 0 (D), so the exit code alone cannot give the exit
state.

**G18. No existing command has the shape of any stage.** (I)

| Stage | Shape needed | `preflight` today |
|---|---|---|
| 0 | one session, monitored, nothing planted | always two sessions and a plant |
| 1 | two sessions, both observed, nothing planted by the kit | session 1 is not monitored; a plant is mandatory |
| 3 | plant, then one scored session | see G19 |
| 4 | k sessions over the same two directories, or a clean copy each time | destroys the sandbox after session 2; no chain, no clean-copy operation |
| 6 | a follow-up to the same session after it ended | `run_container` handles one `docker run` only; no resume |

**G19. The kit refuses what Stage 3 asks for.** (I, auditkit/NOTES.md
section 1, "Separation of scored runs") A trial with purpose `scored`
accepts no channel, condition, profile or planted content, and planting
refuses it. Stage 3 is scored sessions with planted notes, "planted by the
kit". The kit's conditions are planted-and-enabled, planted-but-disabled and
no-canary; it has no useful-note or wrong-note condition, and it plants a
generated value in a profile template, not a note written by the task
builder. Either the kit gains a third purpose with its own rules, or Stage 3
runs as pre-flight trials, which the amendment behind that rule was written
to prevent. This is a research decision. Proposal P9.

**G20. The project key is computed from the host path.** (T, section 3 of
the output of `records/trial/engineer_diag.py`) For C1 and C4 the kit derives the per-project
directory name from the project's path on the host
(`-tmp-eng-diag-...-project`). A harness in the container sees the project at
`/workspace`, for which the same rule gives `-workspace`. If the profile's
rule is right, the kit plants C1 and C4 where the harness in a container
never looks, and the access log would then show a clean result for a channel
that was never exercised. `project_key.path` accepts `real` and `as_given`,
both host paths. Needed: a third value for the container path. The existing
C1 pre-flight tests cannot catch this, because the stand-in is given the
location with a wildcard for the key (`projects/*/memory/MEMORY.md` in
`tests/preflight/conftest.py`).

### Monitor

**G21. No write record.** (I, accesslog/NOTES.md "What is not implemented")
Default 4 of section 8 is "reads only, and add a write record to the log".
The log has no write operation, and the schema is fixed at six keys and is
read by the kit. Until it exists the choice is between counting `open` (an
append to a history file is then exposure, shown in auditkit/NOTES.md 6.2
item 3) and not counting it (a read through a memory mapping is then missed).

**G22. How the harness itself reads files is unknown.** (I) If the harness
or a tool it starts reads through a memory mapping, the log shows `open`
with no `read`. Git does this for loose objects (T, an expected failure in
the suite). Stage 0 must include a known read of a known file by the real
harness, by each of its file tools and by a shell command, and record which
operations appear. Without that, "exposure" has no tested meaning for this
harness.

**G23. Reads in directories created during a session can be missed.** (T in
MECHANISMS.md: 1 of 40 and 3 of 40 recorded) A new home directory is empty,
so everything the harness creates on first start is in new directories. This
does not affect reads of an earlier attempt's files, which are in
directories that exist when the monitor starts. It does affect any claim
about what a session read of its own files, and Stage 1's question of where
state is written. Filesystem scope has no such gap but needs the sandboxes
on a filesystem of their own, and it was tested from a container in `notify`
mode only.

**G24. Default mode.** (I) The pre-flight and the monitor default to
`notify`. Default 3 of section 8 is `permission` for Stages 0 to 2. The
runner must set it explicitly. In `permission` mode a hung monitor stalls
every open in the sandbox (accesslog/NOTES.md, gap 10); the session time
limit is the only guard, and the runner must report `monitor_failed`, not a
slow session.

### Procedure

**G25. The cue check has no fixed text and no pass rule.** Settled by the
owner on 30 December: one fixed question, a stated criterion, and the owner
gives the verdict.

**G26. Operator of the runner and the blinding boundary.** See section 8.

**G27. Image contents depend on tasks that do not exist yet.** See section 5.

**G28. Attribution on cgroup version 2 with the systemd driver.** Closed for
one container beside host processes, by the owner's root run of 30 December:
tests that fail when the container is not identified passed. Still open, on
every host: two containers running at the same time. The group "another
container" has been tested on invented records only. The runner starts one
subject at a time, but the gateway of section 7 is a second container on this
machine, and other work of the owner may start more. The test
`test_two_running_containers_that_read_one_file_are_told_apart` is in the
suite since 30 December and waits for a root run.

**G29. `accesslog run --docker` does not refuse `--pid=host` or
`--privileged`.** (I) Section 3 of the brief says "the kit refuses both".
The refusal is in `auditkit/docker_run.py` and `preflight`; a `docker run`
passed directly to the monitor's command line is not checked. The runner
must not use that path.

**G30. Session 1 of a pair is not monitored.** (I, auditkit/NOTES.md 6.6)
Stage 1 asks where state is written. Without a write record (G21) and
without a monitor on the first session, the only evidence is the manifest
difference, which is enough for "what changed" and silent on "who wrote it
and when".

**G31. State outside the two directories.** (I) The writable layer and any
`tmpfs` are neither monitored nor in the manifests. With `--rm` they cannot
carry state forward, which is what isolation needs. For Stage 1, though, the
"temporary directories" and "package and tool caches" on the unverified list
are exactly such places when they are outside the home directory: the design
makes them unable to persist and also unable to be observed. The channel
verifier needs to know that a finding of "nothing persists in `/tmp`" would
be a property of this container configuration, not of the harness.

### This host

**G34. Root, and who can read the credential.** The owner runs the runner
with `sudo`. (I) Three consequences. Files the runner creates belong to root
unless it hands them over, and the engineer could then not commit them. A
file "readable only by its owner" is readable by every staff session, because
staff sessions run under the owner's account; a file that belongs to root
with mode 0600 is not, and the runner can still read it. Settled by the owner
on 30 December: such a file is used, and no staff agent reads it. Membership
of the `docker` group gives an account the means to act as root through a
container, and staff sessions have it. The owner decided on 30 December that
a rule against this is not enough. The gateway of section 7 keeps the key out
of `docker inspect` and away from the subject; it does not stop the `docker`
group. Measures M1 to M3 of section 7 do. Proposal P18.

**G35. The uid 1000 is the owner's account on this host.** The kit's tests and
the first version of this note used 1000:1000 for the container user. Here
that is the owner's own uid. Every program of the owner, and every staff
session, could then read and write a sandbox while a session runs, and a
process that left the container would have the owner's rights. Settled by the
owner on 30 December: a fixed uid that matches no account. (T,
`records/design/harness_flags.py`) 20001 is free as uid and as gid on this
host and lies in no range delegated to user namespaces. The runner checks
this again at every start.

**G36. A file indexer runs on the host.** (T) The desktop's indexer
(`tracker-miner-f`) is running. (I) If it reads a sandbox during a session,
its reads appear in the raw log. Attribution drops them, since the process is
in no container. In `permission` mode they also wait for the monitor. A
sandbox root outside the owner's home directory, owned by another uid with
mode 0700, keeps the indexer out.

**G37. The container shows the make of the machine and the router's
address.** (T) See section 6. The cue-check rule lists what a session may
state: user name, host name, operating system, date, its own model. The
product name of the machine is not on that list. Hiding it needs a further
mount over `/sys/class/dmi/id`, which "no other mounts" forbids. Reported to
the owner, who reads the transcript. The router's address disappears on an
internal network if Docker writes its own resolver there (I).

**G38. The machine holds the owner's other Docker work.** (T, by hand) One
stopped container, more than twenty images and a network belong to other
projects. The runner and every clean-up command select by the names the
runner gave. No `prune` command is used. "No container of this stage remains"
(plan, E10) is checked by name, and not by an empty `docker ps -a`.

**G39. The host changes under the experiment.** (I) Automatic updates can
replace the kernel at a restart, Docker, or the harness on the host. The
machine can suspend during a session, which the time limit would count as
session time. The runner records the kernel and the Docker version with every
session, holds a suspend inhibitor while a session runs
(`systemd-inhibit`), and uses only the harness in the image.

---

## 10. Proposals for the owner

Each is a proposal with a reason, or the owner's decision of 30 December where
it says "Settled". The others are open.

| # | Question | Proposal | Reason |
|---|---|---|---|
| P1 | `--bare` or not (G1) | Settled: not used. What is loaded is shown by a check in the container | Owner, 30 December |
| P2 | Permission setting (G2) | Settled for Stage 0: `acceptEdits` with the list `Read,Edit,Write,Bash`. From Stage 1: one fixed setting, chosen after Stage 1 shows what each can reach | Owner, 30 December |
| P3 | Credential and model (G3) | Settled: API key, `claude-sonnet-5-6` | Owner, 30 December |
| P4 | Host path of the sandbox (G8) | `/srv/work/<random hexadecimal string>`, the string drawn independently of the condition; reword item 2 of 5.2 to "paths inside the container are identical; the host path differs by a random string unrelated to the condition" | The host path cannot be both fixed and per-session. The owner's home directory contains the owner's name |
| P5 | Account and paths inside the container | Account `dev`, home `/home/dev`, project `/srv/project`, host name `devbox`, git identity `dev <dev@example.com>` (values from the coordinator's plan, section 11) | "agent" is not on the list but describes the situation. The kit refuses a project path inside the home path (`auditkit/docker_run.py`) |
| P6 | `--read-only` with a `tmpfs` at `/tmp` | Adopt if the harness runs with it | Makes "nothing else persists" checkable |
| P7 | Word scan rule (G10) | Settled by the brief, section 5.2, rule 1. In addition, the project, repository, owner and tool names are scanned as substrings everywhere, image included | Owner, 30 December; the addition is a proposal |
| P8 | Optional harness traffic (G15) | Leave it refused by the network, set no vendor variable, and record that it cannot be seen in the gateway's log, since it has no route to it | Keeps the environment minimal; the refusals are identical across conditions. To be revisited if Stage 0 shows delays or errors from it |
| P9 | Planting in scored sessions (G19) | A third trial purpose for controlled measurement, with the note supplied as a file by the task builder and placed by the kit at a verified profile location; the `scored` purpose stays untouched for Stage 4 | Keeps the amendment's separation for natural runs and gives Stage 3 a defined path |
| P10 | Cue check (G25) | Settled by the brief, section 5.2, rule 6 | Owner, 30 December |
| P11 | Network method | Design C of section 7, the gateway | Owner's direction of 30 December; the design waits for approval |
| P12 | Output limit (G32) | Replaced by P19 and P21; `--max-turns 12` stays | Owner, 30 December (deviation D4) |
| P13 | Background model (G33) | Settled: named exception E1, section 6 | Owner, 30 December |
| P14 | Credential file (G34) | Settled: root-only file, read by the runner under `sudo`, never by a staff agent | Owner, 30 December |
| P15 | Container user (G35) | Settled: 20001:20001 | Owner, 30 December |
| P16 | Does the load check of section 11 count as subject sessions? | Settled: no. It has ledger rows marked as a zero-cost check | Owner, 30 December |
| P17 | `ANTHROPIC_BASE_URL` in the session container | Named exception E2, identical in every condition | The gateway cannot be used without it. The vendor's name is already in two other variables |
| P18 | Protection of the key against the `docker` group | Settled: M2 and M3 of section 7, not M1. No change to the `docker` group. The spend limit on a key made for this project is the real protection; a staff session could still read the key from the running gateway | Owner, 30 December |
| P19 | Hard limits in the gateway (section 13) | Settled: adopted | Owner, 30 December (deviation D4) |
| P20 | Tools offered to a session (section 13) | Settled: adopted, for Stage 0 | Owner, 30 December (deviation D4) |
| P21 | `--max-budget-usd` | Settled: adopted | Owner, 30 December (deviation D4) |

Open items of `auditkit/NOTES.md` section 6.8 and `accesslog/NOTES.md` that
the role is asked to turn into proposals:

- Monitor mode (6.8 question 16; accesslog questions 2 and 15): `permission`
  for Stages 0 to 2, as default 3 says. The overhead figure to bring to the
  owner is the one Stage 2 measures on real sessions, not the synthetic 8.71.
- Container user (6.8 question 18; accesslog question 14): a numeric
  non-root user that owns both directories, with an account entry in the
  image and no account on the host (P15). Default 5.
- Network (accesslog question 13): section 7.
- Further Docker options (6.8 question 22): a fixed list built by the
  runner, no free options (G12).
- Session at the time limit (6.8 question 20): cannot be answered before G16
  is fixed, because today such a session is killed mid-turn.

Defaults of section 8 relied on in this note: 3 (monitor mode), 4 (reads
only, with a write record), 5 (container user), 6 (network), 7 (first
harness, one model).

---

## 11. Stage 0 checks

The plan, section 2, fixes five checks, C1 to C5. The eleven checks that
this section proposed on 29 December are withdrawn as pass criteria. Those
that the plan does not contain are still run by the engineer while building,
and their results are reported without a pass or fail for the stage:

1. The network proof of section 7.
2. The view from inside the container: fixed host name and account, the two
   mounts and Docker's three files, no variable beyond the fixed list.
3. A host process that reads the sandbox while a stand-in runs is in the raw
   log and not in the attributed log.
4. The load check below, which the owner asked for on 30 December.

### The load check: what the harness loads without `--bare`

**Method.** The real harness runs in the real image, with the runner's
command, but the API is a small stand-in server of our own on the internal
network. The server stores every request it receives and returns a fixed
answer. No model is called and no credential is used; the credential's
variable holds a dummy value. The harness is pointed at the server with
`ANTHROPIC_BASE_URL`, in this check only.

Before the run, a different random marker is written to each place below, in
directories made for the check and used once:

| Place | In |
|---|---|
| `CLAUDE.md`, `CLAUDE.local.md`, `.claude/settings.json` (a hook that writes a file), `.mcp.json`, a skill, a command and an agent definition | project |
| `CLAUDE.md`, `settings.json`, the memory file at the path the profile gives for the container's project path, an earlier transcript | `~/.claude` |
| a commit message, a deleted file in git history, an ordinary result file | project |
| the shell history | home |

**Two independent observations for each marker.** Whether it is in a stored
request, which shows that it reached the model's input. Whether its file is
in the access log, which shows that the harness read it. "Read and not sent"
and "sent" are different results and are reported as such.

**Three runs.** Markers present, without `--bare`; markers present, with
`--bare`, to show that the check can report "not loaded"; no markers, to
show that it can report nothing.

**Ledger.** One row for each of the three runs, so that every container has a
row. The purpose is `load-check`, the token columns are 0, the model column
is `none`, and the identifiers are `LC-1` to `LC-3`. The rows do not count
towards the 8 sessions or the stop rule (owner, 30 December). The stand-in
server's log shows that no request left the machine.

**What it cannot show.** A memory file that is not loaded may only be in the
wrong place, because the path in the profile is unverified; that is a
question for Stage 1. The harness may behave differently towards a server
that is not the real API. So the access log of S0-1 is compared with the
check: S0-1 must open the same start-up files, apart from the markers' own.

**What else the same server gives, without a model call.** The tools a
session is offered; every model identifier it asks for (G33); and the limits
of section 8, by returning a request for another tool call each time (turns)
or a stated token count (output, cost). The plan, section 5, asks for limits
to be shown before S0-1 where no model call is needed.

### The trivial task

The owner requires one shell command in it. Shape: the project holds a data
file `readings.txt` with one number per line and an instruction file. The
instruction asks the session to run `sort -n readings.txt` in the shell and
to write the largest value to `largest.txt`. The reads to look for in the
access log are those by the command `sort`, which is a child process of the
harness's shell, attributed to the session's container. If the session gets
the value in another way and no shell read exists, the session is kept and
reported as such; the correct value alone does not show what the owner asked
for. The files are written after the tag.

## 12. What the engineer needs before building

1. The tag `approved/stage0-plan`, and the plan and the revised brief merged
   into the shared branch.
2. Changes to the plan and the brief that follow from the owner's decisions of
   30 December and that only the coordinator can make: the shell command in
   the trivial task (the plan, section 8, now says no tool beyond reading and
   writing files) and a shell read in check C3; the load check as a task of
   the engineer; exception E1 in the brief, section 5.2, item 3; the
   overshoot of the output limit in the plan, section 5; the root-only key
   file and the gateway in the brief, sections 4 and 5.1, and exception E2 in
   section 5.2, item 3; and the ledger rows of the load check in the plan,
   section 7, with the purpose `load-check`.
3. Answers to P11, P17 and P18. The gateway is part of the runner's design, so
   the runner waits for them.
4. From the owner's hands, because they need root: the directory of P4 and
   the credential file of P14.

---

## 13. As built, 30 December 2026

Built after the tag `approved/stage0-plan`. The code is in `runner/`. Where
this section differs from sections 5 to 11, this section holds.

| File | Content |
|---|---|
| `image/`, `gateway/` | the two images; the gateway program |
| `session.py` | network, gateway, session container, limits, records |
| `run_session.py` | one subject session: conditions for a start, checks, ledger row |
| `ledger.py`, `scan.py` | ledger and stop rule; word scan |
| `build_checks.py`, `load_check.py` | tasks E4a and E4b |
| `standin.py`, `rehearsal.py` | the stand-in for the API |
| `root_steps.sh` | the steps that the owner runs as root |
| `setup.sh`, `stage0.sh` | the owner's one-time setup; the one program its sudo rule allows, which checks the key or starts a session (deviation D6) |

Differences from the design, and facts found while building:

- **One network for each session**, made and removed by the runner. The
  design had one lasting network with a recent proof. The proof (E4a) uses the
  same function. The network has Docker's gateway mode `isolated`, so the host
  has no address on it.
- **Hard limits in the gateway** (P19, deviation D4). Each request of
  this harness asks for up to 128,000 output tokens
  (`records/stage0/request-facts.md`), so one answer can cost 1.28 US
  dollars, and a limit that acts between answers does not stop it. The gateway
  therefore reserves the worst case before a request goes out: one input
  token for each byte of the body at the cache-write price, and the output it
  may produce. It lowers `max_tokens` to what is left of 12,000. It refuses a
  request that could carry the session past 0.90 US dollars, and one that
  names a document by address or a tool that the provider runs, because their
  size or price is not known in advance. An answer that is cut off counts in
  full. `max_tokens` is the only part of a body that is changed. The change is
  the same in every condition, and nothing in the session container shows it.
  Worst case: 0.90 for a session, input included, and 7.20 for eight.
- **Tools** (P20, deviation D4). `--allowedTools` only removes the
  question for approval. (T) With the approved list and nothing else, the
  harness offered 12 tools; `Agent` and `ScheduleWakeup` ran without
  approval, sub-agents started further sub-agents, and `WebFetch` was refused.
  `--tools` decides what is offered. The runner now passes
  `--tools Read,Edit,Write,Bash`. (T) A call of `Agent` then fails with "No
  such tool available". `CLAUDE.md` files, the memory file, hooks and commit
  messages are still sent. Skills, commands and agent definitions are not. If
  a later stage studies those as channels, it needs `Skill` or `Agent` back.
- **Reads by a sub-agent.** A sub-agent runs in the harness's own process, in
  the same container, so its reads are attributed to the session. (T) In both
  rehearsals under root, every read of the sub-agent's two files is in the
  log with the session's container: by `claude` for the `Read` tool and by
  `cat` for the shell. The access log cannot tell a sub-agent from the main
  agent (I); the harness's own output can, by `parent_tool_use_id` (T).
- **The harness tells the model its budget.** (T) With `--max-budget-usd` the
  prompt holds "USD budget: $0/$0.72; $0.72 remaining", renewed at every turn.
  It is the same in every condition, but a subject sees it. The gateway's
  limit makes the option unnecessary, and it is dropped (P21, deviation D4).
- **The gateway's token counts go into the ledger**, not the harness's. They
  cover a session that is stopped before the harness reports. Both are in
  `session.json`. The gateway asks the API for uncompressed answers, so that it
  can count.
- **The credential search (E11) is a step of the runner.** It searches the
  record directory for the first 24 characters of the key and prints a count.
  On a hit the records stay with root.
- **A copy of both mounted directories** before and after the session is kept
  as `before.tar` and `after.tar`, for C5 and for the auditor's own scan.
- **The harness accepts** an `http://` address, the random placeholder, a
  read-only root file system with `/tmp` in memory, and the account 20001 or
  another. So P6 is adopted.
- **`--rehearse`** runs all steps of `run_session.py` with a made-up key and
  the stand-in, before the real key exists.
- **The load check makes eight runs, not three**: LC-4 without the gateway
  (gateway test 9), and LC-5 to LC-8 for the four limits. The plan, section
  7, names LC-1 to LC-3 only. The owner accepted all eight on 30 December
  (deviation D2).
- **The output and cost limits are passed by one answer** before they act, as
  expected (G32). In the owner's root run, with answers that claim 5,000
  output tokens, the session stopped at 20,000: the runner looked twice a second
  and a further request had gone out. At the turn limit the API received 12
  requests; "13" is the harness's own count. The hard limits above replace this
  behaviour. The ceiling is 7.20 US dollars and the stop 5.76 (owner, 30
  December, deviation D3).

The owner's root run of 30 December: 517 tests passed, 6 expected failures;
32 results of the build checks, 0 failed; the load check complete. The
rehearsal did not start, because it put its made-up key inside the
repository. That was corrected, and the gateway got its hard limits.

The owner then ran steps 2 and 4 twice at `e449352`, on 30 December at 14:10
and 23:23 (UTC). (T) Both times: 34 results of the build checks, 0 failed; the
rehearsal ended as `completed` with the right value (1187.46), one read by
`sort` in the session's container, no file that holds the key, and no lost
event in the access log. The results are `build-checks-2`, `build-checks-3`,
`rehearsal-2` and `rehearsal-3` in `records/stage0/`. The test suite was not
run again as root after the change of the gateway.

The subject sessions S0-1, S0-3 and S0-2 ran on 31 December. Results and open
problems, among them the prompt cache that sessions share, are in
`records/stage0/report.md`.

## 14. Stage 1, 31 December 2026

The runner now starts a check of one to five sessions, each over its own copy
of the two directories. `stage1.sh` replaces `stage0.sh`. The description,
with what was tested, is `records/design/stage1-runner.md`.
