# A file named like the key: cause and reach

31 December 2026. Asked by the coordinator (`records/deviations.md`, section
7). All searches printed counts or yes and no. Neither the key nor the file
name was printed, and the file was not opened. (T) tested, (I) inferred.

## Cause

Not the setup command. An earlier command for making the key file was run by
hand with the key in the place of the path `/root/api-key`.

- (T) The owner's shell history holds 2 lines with the value of the file name.
  Both use `sudo` and `read -rs`, and both have the value as the target of
  `>`. Neither names `/root/api-key` or `setup.sh`.
- (T) The same mistake with a made-up value, and Enter at the prompt, makes a
  file of 1 byte with mode 0600 and that value as its name.
- (T) `setup.sh` uses the key in one place, as an argument of the shell
  builtin `printf`, with the fixed target `/root/api-key`. `stage0.sh` passes
  it from `printf`, also a builtin, through a pipe to `curl`. In both the key
  is no word of a command line, no file name and no argument of a program.

The commands that staff agents gave for this step were easy to fill in
wrongly. `setup.sh` has no place to fill in.

## Where the value is

| Place | Found | Who can read it |
|---|---|---|
| Name of the file in the `stage0` checkout | 1 | every account that can list the directory |
| The owner's shell history | 2 lines | the owner's account, so staff sessions |
| `/var/log/auth.log` and the system journal | 2 lines each: `sudo` logs its command line | group `adm`, which holds the owner's account |
| Transcripts of staff sessions under `~/.claude/projects` | 2 files; the engineer's own is not one | the owner's account |
| History of any branch, by content | 0 | |
| Working copies, `/srv/work`, `/opt/stage0-runner`, by name | only the file above | |

The transcript search was for the form of a key, not for this value.

Whether this is the key that S0-3 and S0-2 used is not known to the engineer,
who may not read the key file. It is treated as the same. The key must be
revoked. Then the copies in the logs have no value.

## The runner's key search

`key_matches` in `run_session.py` searches the contents of all files in the
record directory of the session for the first 24 characters of the key. It
does not look at file names, the ledger or any other directory.
Proposal: search names as well, before the next stage. No session is
planned until then, so the root-owned copy does not need the change now.

(T) After S0-3 and S0-2 a separate search of `records/` for the prefix found 0
files by content.
