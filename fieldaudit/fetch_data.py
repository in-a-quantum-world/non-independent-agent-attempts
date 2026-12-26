"""Fetch the public data used by the field audit.

Nothing fetched here is committed to the repository. Every source is pinned to
the revision that was fetched on 26 December 2026.

Usage (run from anywhere; DEST should be outside the repository):

    python -I fieldaudit/fetch_data.py taubench DEST
    python -I fieldaudit/fetch_data.py metr DEST
    python -I fieldaudit/fetch_data.py tb2 DEST [SUBMISSION ...]

The two git sources each create one new directory under DEST and refuse to
write into an existing one. The tb2 source writes to DEST/tb2-results and
skips files that are already there. The fetched files are data. Nothing in them is executed, and the
loaders only parse JSON.

Sources and revisions:

- taubench: https://github.com/sierra-research/tau-bench
  commit 59a200c6d575d595120f1cb70fea53cef0632f6b (MIT licence).
  Used: historical_trajectories/*.json
- metr: https://github.com/METR/eval-analysis-public
  commit 52cb829c7a2efb2d659285c4b1768d191d97f8d2 (no licence file in the
  repository at that commit).
  Used: reports/time-horizon-1-0/data/raw/runs.jsonl and
  reports/time-horizon-1-1/data/raw/runs.jsonl
- tb2: https://huggingface.co/datasets/harborframework/terminal-bench-2-leaderboard
  revision 572b2614be2c0cb2527e14f5b1e4026f1072e6c1 (Apache-2.0).
  Used: the result.json and config.json files of the seven submissions that
  use the benchmark's reference agent (directory names starting "Terminus2__").
  The trajectories and other artefacts are not fetched.

Needs only the Python standard library and, for the first two sources, git.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

TAUBENCH = ("https://github.com/sierra-research/tau-bench",
            "59a200c6d575d595120f1cb70fea53cef0632f6b", "tau-bench")
METR = ("https://github.com/METR/eval-analysis-public",
        "52cb829c7a2efb2d659285c4b1768d191d97f8d2", "metr-eval-analysis-public")

TB2_REPO = "harborframework/terminal-bench-2-leaderboard"
TB2_REV = "572b2614be2c0cb2527e14f5b1e4026f1072e6c1"
TB2_ROOT = "submissions/terminal-bench/2.0"
TB2_SUBMISSIONS = [
    "Terminus2__Claude-Opus-4.6",
    "Terminus2__DeepSeek-V3.2",
    "Terminus2__GLM-4.7",
    "Terminus2__GLM-5",
    "Terminus2__GPT-5.3-Codex",
    "Terminus2__Kimi-k2.5",
    "Terminus2__Minimax-m2.5",
]
PAUSE = 0.6  # seconds between requests; the host allowed 500 API requests per 5 minutes


def new_dir(dest, name):
    path = os.path.join(dest, name)
    os.makedirs(path, exist_ok=False)
    return path


def git_at_commit(url, commit, path):
    env = dict(os.environ, GIT_LFS_SKIP_SMUDGE="1")
    for cmd in (["git", "init", "-q", path],
                ["git", "-C", path, "fetch", "-q", "--depth", "1", url, commit],
                ["git", "-C", path, "checkout", "-q", "FETCH_HEAD"]):
        subprocess.run(cmd, check=True, env=env)


def _get(url):
    """GET with a pause after each request. On HTTP 429 the client waits for
    the reset time that the server states in its RateLimit header and asks
    again. Any other failure is tried once more after a short wait. The client
    and its identity are never changed."""
    for attempt in range(8):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                body = r.read()
                link = r.headers.get("Link") or ""
            time.sleep(PAUSE)
            return body, link
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 7:
                raise
            m = re.search(r"t=(\d+)", e.headers.get("RateLimit") or "")
            time.sleep(min(310, int(m.group(1)) + 2) if m else 60)
        except Exception:
            if attempt >= 1:
                raise
            time.sleep(20)


def tb2_ls(path):
    url = "https://huggingface.co/api/datasets/%s/tree/%s/%s?limit=1000" % (
        TB2_REPO, TB2_REV, urllib.parse.quote(TB2_ROOT + "/" + path))
    out = []
    while url:
        body, link = _get(url)
        out += json.loads(body)
        url = link[link.find("<") + 1:link.find(">")] if 'rel="next"' in link else None
    return out


def tb2_file(path):
    url = "https://huggingface.co/datasets/%s/resolve/%s/%s" % (
        TB2_REPO, TB2_REV, urllib.parse.quote(TB2_ROOT + "/" + path))
    return _get(url)[0]


def safe(name):
    """Directory and file names come from the remote listing. Accept only
    plain names so that nothing can be written outside the destination."""
    ok = name not in ("", ".", "..") and all(c.isalnum() or c in "._-" for c in name)
    if not ok:
        raise ValueError("unexpected name in remote listing: %r" % name)
    return name


def fetch_tb2(dest, submissions):
    """Fetch config.json and every trial's result.json for the submissions.
    Files already present are kept, so an interrupted fetch can be resumed."""
    root = os.path.join(dest, "tb2-results")
    os.makedirs(root, exist_ok=True)
    for sub in submissions:
        if sub not in TB2_SUBMISSIONS:
            raise ValueError("not one of the pinned submissions: %r" % sub)
        failures = []
        for job in tb2_ls(sub):
            if job["type"] != "directory":
                continue
            jname = safe(job["path"].split("/")[-1])
            jdir = os.path.join(root, sub, jname)
            os.makedirs(jdir, exist_ok=True)
            trials = [safe(x["path"].split("/")[-1]) for x in tb2_ls(sub + "/" + jname)
                      if x["type"] == "directory"]
            wanted = [("config.json", "config.json")]
            wanted += [(t + "/result.json", t + ".result.json") for t in trials]
            for remote, local in wanted:
                target = os.path.join(jdir, local)
                if os.path.exists(target):
                    continue
                try:
                    body = tb2_file("%s/%s/%s" % (sub, jname, remote))
                except Exception as e:
                    failures.append((jname, remote, repr(e)))
                    continue
                with open(target, "wb") as f:
                    f.write(body)
            print(sub, jname, len(trials), "trials", flush=True)
        with open(os.path.join(root, sub, "FETCH_FAILURES.json"), "w") as f:
            json.dump(failures, f, indent=1)
        print(sub, "failures:", len(failures), flush=True)


def main(argv):
    if len(argv) < 3 or argv[1] not in ("taubench", "metr", "tb2") or (
            len(argv) > 3 and argv[1] != "tb2"):
        print(__doc__)
        return 2
    what, dest = argv[1], argv[2]
    os.makedirs(dest, exist_ok=True)
    if what == "taubench":
        git_at_commit(TAUBENCH[0], TAUBENCH[1], new_dir(dest, TAUBENCH[2]))
    elif what == "metr":
        git_at_commit(METR[0], METR[1], new_dir(dest, METR[2]))
    else:
        fetch_tb2(dest, argv[3:] or TB2_SUBMISSIONS)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
