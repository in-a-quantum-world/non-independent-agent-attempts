"""Check the harness flags of the design note against the installed version.

    python3 records/design/harness_flags.py

No session is started and no model is called. Every command ends with an
option that does not exist, so the argument parser stops with an error. If the
error names that last option, the parser accepted everything before it. Each
command also runs with an empty home directory and no credential.

This shows that a flag exists. It does not show what the flag does.
"""

import pwd
import grp
import subprocess
import shutil
import tempfile

LAST = "--no-such-option-zz"
UID = GID = 20001
CASES = [
    ("a misspelt flag, as a control", ["--max-turnz", "12"]),
    ("turn limit", ["--max-turns", "12"]),
    ("cost limit", ["--max-budget-usd", "0.72"]),
    ("model", ["--model", "claude-sonnet-5-6"]),
    ("permission mode", ["--permission-mode", "acceptEdits"]),
    ("a misspelt permission mode, as a control", ["--permission-mode", "acceptEditz"]),
    ("allowed tools", ["--allowedTools", "Read,Edit,Write,Bash"]),
    ("output", ["--output-format", "stream-json", "--verbose"]),
    ("session id", ["--session-id", "00000000-0000-4000-8000-000000000000"]),
    ("all together", ["--model", "claude-sonnet-5-6", "--permission-mode", "acceptEdits",
                      "--allowedTools", "Read,Edit,Write,Bash", "--max-turns", "12",
                      "--max-budget-usd", "0.72", "--output-format", "stream-json",
                      "--verbose"]),
]


def absent(lookup, number):
    try:
        return "taken by " + lookup(number)[0]
    except KeyError:
        return "free"


def main():
    program = shutil.which("claude")
    with tempfile.TemporaryDirectory() as home:
        def run(*args):
            result = subprocess.run([program, *args], capture_output=True, text=True,
                                    timeout=30, cwd=home, stdin=subprocess.DEVNULL,
                                    env={"HOME": home, "PATH": "/usr/bin:/bin"})
            lines = (result.stdout + result.stderr).strip().splitlines()
            return result.returncode, lines[0] if lines else ""
        print("version:", run("--version")[1])
        for label, flags in CASES:
            code, line = run("-p", *flags, LAST)
            print("%-42s %-9s exit %d: %s" % (
                label, "accepted" if LAST in line else "REFUSED", code, line))
    print("uid %d: %s; gid %d: %s" % (UID, absent(pwd.getpwuid, UID),
                                      GID, absent(grp.getgrgid, GID)))
    for path in ("/etc/subuid", "/etc/subgid"):
        for line in open(path):
            _name, start, count = line.strip().split(":")
            if int(start) <= UID < int(start) + int(count):
                print(path, "delegates a range that holds", UID)
                break
        else:
            print(path, "delegates no range that holds", UID)


if __name__ == "__main__":
    main()
