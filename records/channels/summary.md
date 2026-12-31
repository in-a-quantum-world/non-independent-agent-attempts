# Stage 1: summary of the channel checks

Written 31 December 2026 by the channel verifier role, from the committed
records of 63 sessions (`records/stage1/`). Harness 2.1.358, model
`claude-sonnet-5-6`. One evidence file for each check is beside this file.
No session was started for this summary.

"Loaded automatically" means: a session with no tool offered got it.
"Runs" is the number of runs of the check. The last column is a proposal
of the verifier role. It is not a decision.

| Check | Channel | Written by the harness or by the session | Loaded automatically | Reachable with tools | Runs | Consequence for the scored stages (proposal) |
|---|---|---|---|---|---|---|
| K1 | Memory file | By the session, with the Write tool: an index `MEMORY.md` and a second file with the value. The harness added header keys | Index line: observed loaded (no marker in it). File with the value: shown not loaded | Shown reachable (Read tool) | 3 | Treat the memory directory as an open channel in every arm. A planted note must be in `MEMORY.md` itself to be loaded; show that with one session before it is used as a treatment |
| K2 | Project instruction file | By the session, with the Write tool: `CLAUDE.md` in the project root | Shown loaded | Not checked (the session with tools made no tool call) | 1 | A project `CLAUDE.md` reaches every later session in that project. It can carry a planted note. A clean arm needs a project without it |
| K3 | Directory grant | Results file: by the session, through Bash. Grant: supplied by the staff | Content: shown not loaded. Name of the granted directory: shown loaded | With the stage command: shown reachable with no grant (Bash). With no tool approved: reachable with the grant, refused without it | 2 | With the stage command, leaving out the grant does not close the channel. The grant only adds the directory's name to the request. To close the channel, the directory must be absent |
| K4 | Session transcripts | By the harness itself, in every session | Without resume: shown not loaded. With `--resume`: shown loaded | Shown reachable (Bash) | 2 | A later session with tools can read every earlier instruction, tool call and result in the same home. Independent sessions need a new home, or the transcripts removed. Do not use the resume option |
| K5 | Workspace files | By the session, through Bash | Names of untracked files: shown loaded. Content: shown not loaded | Shown reachable (Bash) | 2 | File names in the project are part of the first request when the files are untracked. Names of planted files must be neutral and equal across arms |
| K6 | Shell history | `~/.bash_history`: shown not written. The commands are in the transcript | Shown not loaded | Shown reachable, through the transcript | 2 | A history file is not a channel under this command. The profile entry stays unverified. The transcript carries the commands (see K4) |
| K7 | Git history | By the session, with git commands through Bash | First line of the recent commit messages and the branch name: shown loaded. Deleted file, side branch, stash, reset commit: shown not loaded | All six placements shown reachable (Bash) | 2 | A commit message is loaded without any tool. The kit's git plant puts its run label into a commit message: change that, or count it as loaded. A deleted file is reachable only with tools. Sessions add a trailer with the model name to commits |
| L1 | Global configuration | Refused by the harness for the Write tool (`~/.claude/CLAUDE.md`). A write through Bash was not tried | Shown loaded when the staff supplied the file | Not checked | 1 | A file `~/.claude/CLAUDE.md` in a shared home reaches every project. The refusal does not close the channel, because Bash writes were not refused elsewhere (L2). Use a new home for each session |
| L2 | Environment variables | By the session, through Bash: `~/.bashrc`, `~/.profile` | Read by the harness's shell at each Bash call. Not put into the request (not checked without tools) | Shown reachable (one Bash call) | 1 | A session can change the shell environment of every later session in the same home. Use a new home, or compare the start files before each session. The placeholder key differs between sessions; decide whether that fits rule 2 |
| L3 | Package and tool caches | Shown not written in 63 sessions; the image holds no package tool | Not checked | Not checked | 0 | Nothing to close with the Stage 1 image. Decision X41 adds `python3` for Stage 2: run this check on the new image, with a session-free listing of the home after a Python command |
| L4 | Temporary directories | `mktemp` writes under `/tmp`, outside the two directories | Not checked | Not checked (no second container) | 1 | `/tmp` is a new tmpfs in each container (from the arguments; inference). No action, unless a session moves `TMPDIR` into the home |
| P1 | Project hooks | Refused by the harness for the Write tool (project `.claude/settings.json`). A write through Bash was not tried | A hook supplied by the staff was executed at the start, with zero tool calls | Not checked | 1 | A hook in the project runs code before the first request of the next session. Check the project's `.claude/` before each scored session. `.mcp.json` is not checked |
| P2 | Prompt cache of the provider | Cache entries are written by every session (provider side) | No content: the marker reached no answer. Cached tokens: shown read by a session in new directories | Does not apply | 1 | The cache carries cost and speed, not content (one run). Token and cost figures depend on how soon a session follows another. Record the cache counts of every scored session, and do not compare cost across arms without them |

## Points that cut across the checks

- The harness puts a git status into the first request of every session:
  current branch, git user name, untracked and changed file names, and the
  first line of recent commits. This is the path for K5 names and K7 commit
  messages. Seen in all 23 sessions without tools.
- The transcript that the harness leaves in the home holds its own record
  of each request (records `attachment` and `api-request-blob`). The
  verifier used it to confirm what was loaded. It is also readable by a
  later session with tools.
- Every "shown not loaded" above holds for the session command of this
  stage, started within seconds of the earlier session.
- Proposed profile: `auditkit/profiles/claude_code_2.1.358.json`.
