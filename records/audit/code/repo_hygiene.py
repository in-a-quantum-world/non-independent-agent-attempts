"""Repository hygiene checks run by the auditor before a stage.

Checks section 4 (Git, Secrets) of docs/agent-team-brief.md on the current
branch: commit identities, commit-message wording, tracked and historical
bytecode, and credential-shaped strings in tracked files and in every blob
ever committed. Prints counts and locations. Never prints a matched secret:
only the pattern name, the path, the line number and the match length.

Usage (from the repository root):
    python3 -B records/audit/code/repo_hygiene.py
Exit status 1 if any check has a finding.
"""
import re
import subprocess
import sys

OWNER = "Rucha Agashe ruchaagashe212@gmail.com Rucha Agashe ruchaagashe212@gmail.com"
MESSAGE_PATTERNS = re.compile(
    r"co-authored-by|claude|anthropic|\bAI\b|\bagents?\b|\bLLM\b|generated with|assistant", re.I)
SECRET_PATTERNS = {
    "anthropic key": re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    "generic sk- key": re.compile(r"\bsk-[A-Za-z0-9]{32,}\b"),
    "github token": re.compile(r"\b(?:ghp|gho|ghs|ghu|github_pat)_[A-Za-z0-9_]{30,}\b"),
    "aws access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "hugging face token": re.compile(r"\bhf_[A-Za-z0-9]{30,}\b"),
    "google api key": re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    "slack token": re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}"),
    "private key block": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "bearer token": re.compile(r"[Bb]earer\s+[A-Za-z0-9_\-\.=]{25,}"),
    "assigned secret": re.compile(
        r"(?i)\b(?:api[_-]?key|secret|token|passwd|password|auth[_-]?token)\b"
        r"\s*[:=]\s*[\"']?[A-Za-z0-9_\-/+]{20,}"),
}
SECRET_FILENAMES = re.compile(r"(^|/)(\.env(\..*)?|credentials(\.json)?|.*\.pem|.*\.key|id_rsa|id_ed25519|\.netrc|\.npmrc)$")
BYTECODE = re.compile(r"(^|/)__pycache__(/|$)|\.py[co]$")


def git(*args):
    return subprocess.run(("git",) + args, check=True, capture_output=True).stdout.decode("utf-8", "replace")


def main():
    bad = 0
    print("== Commit identities (author name, author email, committer name, committer email)")
    counts = {}
    for line in git("log", "--format=%an %ae %cn %ce").splitlines():
        counts[line] = counts.get(line, 0) + 1
    for ident, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        ok = ident == OWNER
        bad += not ok
        print("%6d  %s  %s" % (n, ident, "owner" if ok else "NOT THE OWNER"))
    for line in git("log", "--format=%h %an <%ae> | %cn <%ce> | %s").splitlines():
        if " ".join(re.sub(r"[<>|]", " ", line.split(" ", 1)[1].rsplit(" | ", 1)[0]).split()) != OWNER:
            print("        commit " + line)

    print("\n== Commit messages")
    log = git("log", "--format=%h%x00%B%x01")
    n = hits = 0
    for entry in log.split("\x01"):
        if "\x00" not in entry:
            continue
        h, body = entry.strip().split("\x00", 1)
        n += 1
        for i, line in enumerate(body.splitlines()):
            if MESSAGE_PATTERNS.search(line):
                hits += 1
                print("   %s line %d: %s" % (h, i + 1, line.strip()[:120]))
    print("commits read: %d, message lines matching the wording patterns: %d" % (n, hits))
    print("(a match needs reading: the rule forbids naming these as author or contributor)")

    print("\n== Bytecode")
    tracked = git("ls-files").splitlines()
    t = [f for f in tracked if BYTECODE.search(f)]
    print("tracked files: %d, tracked bytecode paths: %d" % (len(tracked), len(t)))
    for f in t:
        print("   " + f)
    hist = sorted({l for l in git("log", "--all", "--name-only", "--format=").splitlines() if l})
    hb = [f for f in hist if BYTECODE.search(f)]
    print("paths ever committed on any ref: %d, of which bytecode: %d" % (len(hist), len(hb)))
    for f in hb:
        print("   " + f)
    head = sorted({l for l in git("log", "--name-only", "--format=").splitlines() if l})
    hh = [f for f in head if BYTECODE.search(f)]
    print("paths ever committed in the history of HEAD: %d, of which bytecode: %d" % (len(head), len(hh)))
    bad += len(t) + len(hb)
    ign = subprocess.run(("git", "check-ignore", "-q", "x/__pycache__/y.pyc")).returncode == 0
    print(".gitignore excludes bytecode: %s" % ign)

    print("\n== Credentials")
    names = [f for f in hist if SECRET_FILENAMES.search(f)]
    print("paths ever committed with a credential-like file name: %d" % len(names))
    for f in names:
        print("   " + f)
    bad += len(names)
    found = 0
    for f in tracked:
        try:
            lines = open(f, encoding="utf-8").read().splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for i, line in enumerate(lines, 1):
            for name, pat in SECRET_PATTERNS.items():
                m = pat.search(line)
                if m:
                    found += 1
                    print("   working tree: %s:%d pattern '%s' match length %d" % (f, i, name, len(m.group(0))))
    print("credential-shaped matches in tracked files: %d" % found)
    objs = git("rev-list", "--all", "--objects").splitlines()
    hfound = blobs = 0
    for line in objs:
        parts = line.split(" ", 1)
        if len(parts) < 2 or not parts[1]:
            continue
        if git("cat-file", "-t", parts[0]).strip() != "blob":
            continue
        blobs += 1
        text = git("cat-file", "-p", parts[0])
        for name, pat in SECRET_PATTERNS.items():
            for m in pat.finditer(text):
                hfound += 1
                print("   history: blob %s path %s pattern '%s' match length %d"
                      % (parts[0][:10], parts[1], name, len(m.group(0))))
    print("blobs read from history: %d, credential-shaped matches: %d" % (blobs, hfound))
    bad += found + hfound
    print("\nfindings counted: %d" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
