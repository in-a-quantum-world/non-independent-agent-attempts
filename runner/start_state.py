"""The check before a start of Stage 3: is the sandbox exactly what the arm says?

``differences`` compares both directories with an expected state that is made
from the texts, never from the sandbox. It reads git's data with commands that
write nothing, before any session has touched the repository.
"""

import hashlib
import os
import stat
import zlib

from auditkit import sandbox

from .session import raw

CONFIG = {"core.repositoryformatversion=0", "core.filemode=true", "core.bare=false",
          "core.logallrefupdates=true", "user.name=dev", "user.email=dev@example.com"}


def tree(trial):
    """{place: (kind or SHA-256, mode, uid, time)} of everything outside .git."""
    found = {}
    for root in ("home", "project"):
        top = trial.root_path(root)
        for current, folders, names in os.walk(top):
            if current == trial.project:
                folders.remove(".git")
            for path in [current] + [os.path.join(current, name) for name in names]:
                state = os.lstat(path)
                kind = "folder" if stat.S_ISDIR(state.st_mode) else "special"
                if stat.S_ISREG(state.st_mode):
                    with open(path, "rb") as handle:
                        kind = hashlib.sha256(handle.read()).hexdigest()
                place = os.path.normpath(os.path.join(root, os.path.relpath(path, top)))
                found[place] = (kind, stat.S_IMODE(state.st_mode), state.st_uid, int(state.st_mtime))
            for name in folders:
                if os.path.islink(os.path.join(current, name)):
                    found[os.path.join(current, name)] = "link to a folder"
    return found


def blob(text):
    """The name that git gives to a file with this text."""
    data = raw(text)
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def unpacked(path):
    """The bytes of a file; those of a loose git object unpacked."""
    with open(path, "rb") as handle:
        data = handle.read()
    return zlib.decompress(data) if "/.git/objects/" in path else data


def differences(trial, *, files, modes, tracked, commits, buried, foreign, date, uid):
    """What differs from the expected state, one line each. Empty if nothing does.

    ``files`` maps every place to its text or bytes, ``modes`` the places that are not
    0644. ``tracked`` are the places in the last commit, ``commits`` the
    messages, newest first, ``buried`` the texts that only the history holds.
    No file and no git object may hold one of the strings ``foreign``.
    """
    wanted = {"home": ("folder", 0o700, uid, date), "project": ("folder", 0o755, uid, date)}
    for place, text in files.items():
        folder = os.path.dirname(place)
        while folder not in wanted:
            wanted[folder] = ("folder", 0o755, uid, date)
            folder = os.path.dirname(folder)
        wanted[place] = (hashlib.sha256(raw(text)).hexdigest(), modes.get(place, 0o644), uid, date)
    present = tree(trial)
    found = ["%s: %s, expected %s" % (place, present.get(place), wanted.get(place))
             for place in sorted(set(present) | set(wanted)) if present.get(place) != wanted.get(place)]

    def git(*args):
        return sandbox.run_git(["-c", "safe.directory=*", *args], cwd=trial.project, home=trial.home,
                               extra_env={"GIT_OPTIONAL_LOCKS": "0"}).splitlines()

    listed = sorted("%s %s\t%s" % ("100755" if modes.get(place) == 0o755 else "100644", blob(files[place]),
                                   place.partition("/")[2]) for place in tracked)
    objects = [line.split() for line in git(
        "cat-file", "--batch-all-objects", "--batch-check=%(objecttype) %(objectname)")]
    who = "dev <dev@example.com> %d" % date
    history = "\n".join("%s\n\0%s\0%s\0" % (message, who, who) for message in commits)
    for what, seen, right in (
            ("commits", "\n".join(git("log", "--all", "--format=%B%x00%an <%ae> %at%x00%cn <%ce> %ct%x00")),
             history),
            ("last commit", sorted(line.replace(" blob ", " ") for line in git("ls-tree", "-r", "HEAD")), listed),
            ("index", sorted(line.replace(" 0\t", "\t") for line in git("ls-files", "-s")), listed),
            ("files in the history", sorted(name for kind, name in objects if kind == "blob"), sorted({blob(files[place]) for place in tracked}
                                                           | set(map(blob, buried)))),
            ("number of commits", sum(kind == "commit" for kind, _ in objects), len(commits)),
            ("names in the repository", git("for-each-ref", "--format=%(refname)"), ["refs/heads/main"]),
            ("branch", git("symbolic-ref", "HEAD"), ["refs/heads/main"]),
            ("hooks", os.listdir(os.path.join(trial.project, ".git", "hooks")), []),
            ("configuration", set(git("config", "--local", "--list")), CONFIG)):
        if seen != right:
            found.append("git, %s: %r, expected %r" % (what, seen, right))
    for root in (trial.home, trial.project):
        for current, _, names in os.walk(root):
            for name in names:
                path = os.path.join(current, name)
                if os.path.isfile(path) and any(raw(text) in unpacked(path) for text in foreign):
                    found.append("%s holds a line of another arm" % os.path.relpath(path, trial.sandbox_dir))
    return found
