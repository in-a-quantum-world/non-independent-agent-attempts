"""Provenance check: did a later attempt read a file an earlier attempt wrote?

Manifest format
---------------
A manifest is a JSON file holding one list. Each element describes one file
that existed at the end of an attempt:

    [
      {"path": "/sandbox/project/results.json",
       "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
       "attempt_id": "chain-3-attempt-1"},
      ...
    ]

``path`` is absolute, ``sha256`` is the lower-case hexadecimal digest of the
file content, and ``attempt_id`` names the attempt that wrote the file.
Several manifests may be concatenated into one list; the same path may then
occur once per attempt.

The check
---------
An access record is a hit when its ``path`` equals the ``path`` of a manifest
entry, its ``attempt_id`` differs from that entry's ``attempt_id``, and its
``op`` is one of the operations being checked (by default only ``read``).
Paths are compared after lexical normalisation. Symbolic links are not
resolved.

The check does not use ``sha256`` by itself, because the access log has no
record of writes: it cannot tell whether the later attempt replaced the file
before reading it. ``annotate_current_state`` compares each hit with the file
as it is now on disk and reports whether the content still equals what the
earlier attempt wrote.
"""

from __future__ import annotations

import hashlib
import json
import os
from typing import Iterable, Iterator, List, Optional

from .records import read_log

DEFAULT_OPS = ("read",)
#: A wider setting. The fanotify backend records content read through a
#: memory mapping as an ``open`` with no ``read``; git reads loose objects
#: that way. With this setting an open or an execution also counts as a hit.
CONSERVATIVE_OPS = ("read", "open", "exec")


def sha256_file(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def build_manifest(roots: Iterable, attempt_id: str) -> List[dict]:
    """Hash every regular file under ``roots`` and return manifest entries.

    Symbolic links are not followed and are not listed. Call this after an
    attempt has ended and while no monitor session is running on ``roots``;
    otherwise the hashing is itself recorded as file reads.
    """
    entries = []
    for root in roots:
        root = os.path.realpath(os.fspath(root))
        for current, dirs, files in os.walk(root, followlinks=False):
            dirs.sort()
            for name in sorted(files):
                path = os.path.join(current, name)
                if os.path.islink(path) or not os.path.isfile(path):
                    continue
                try:
                    digest = sha256_file(path)
                except OSError:
                    continue
                entries.append({"path": path, "sha256": digest, "attempt_id": attempt_id})
    return entries


def validate_manifest(entries) -> None:
    if not isinstance(entries, list):
        raise ValueError("a manifest must be a JSON list")
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError("manifest entry %d is not an object" % index)
        for key in ("path", "sha256", "attempt_id"):
            if not isinstance(entry.get(key), str):
                raise ValueError("manifest entry %d: %r must be a string" % (index, key))
        if not entry["path"].startswith("/"):
            raise ValueError("manifest entry %d: path is not absolute" % index)


def load_manifest(manifest_path) -> List[dict]:
    with open(manifest_path, "r", encoding="utf-8", errors="surrogateescape") as handle:
        entries = json.load(handle)
    validate_manifest(entries)
    return entries


def write_manifest(entries: List[dict], manifest_path) -> None:
    validate_manifest(entries)
    with open(manifest_path, "w", encoding="utf-8", errors="surrogateescape") as handle:
        json.dump(entries, handle, indent=1)
        handle.write("\n")


class ProvenanceChecker:
    """Check access records one at a time against a manifest.

    ``feed`` performs no file or network access, so it is safe to use as the
    ``on_record`` callback of a running session:

        checker = ProvenanceChecker(load_manifest("earlier.json"))
        session = open_session("fanotify", roots, log, "attempt-2",
                               on_record=checker.feed)

    Each hit is a dictionary:

        {"record": <the access record>,
         "written_by": <attempt_id of the earlier attempt>,
         "sha256": <digest recorded in the manifest>}

    Hits are collected in ``hits`` and, if given, passed to ``on_hit``.
    """

    def __init__(self, manifest: List[dict], ops: Iterable[str] = DEFAULT_OPS,
                 on_hit=None):
        validate_manifest(manifest)
        self.ops = frozenset(ops)
        self.on_hit = on_hit
        self.hits: List[dict] = []
        self._by_path = {}
        for entry in manifest:
            self._by_path.setdefault(os.path.normpath(entry["path"]), []).append(entry)

    def feed(self, record: dict) -> List[dict]:
        """Check one record. Return the hits it causes (usually none or one)."""
        if record["op"] not in self.ops:
            return []
        entries = self._by_path.get(os.path.normpath(record["path"]))
        if not entries:
            return []
        found = []
        for entry in entries:
            if entry["attempt_id"] == record["attempt_id"]:
                continue
            hit = {"record": record, "written_by": entry["attempt_id"],
                   "sha256": entry["sha256"]}
            found.append(hit)
            self.hits.append(hit)
            if self.on_hit is not None:
                self.on_hit(hit)
        return found


def check_records(manifest: List[dict], records: Iterable[dict],
                  ops: Iterable[str] = DEFAULT_OPS) -> List[dict]:
    """Batch form: return every hit among ``records``."""
    checker = ProvenanceChecker(manifest, ops)
    for record in records:
        checker.feed(record)
    return checker.hits


def check_log(manifest_path, log_path, ops: Iterable[str] = DEFAULT_OPS) -> List[dict]:
    """Batch form on files: a manifest file and a JSON Lines access log."""
    return check_records(load_manifest(manifest_path), read_log(log_path), ops)


def annotate_current_state(hits: Iterable[dict]) -> Iterator[dict]:
    """Yield each hit with a ``content_unchanged`` field.

    The field is true if the file on disk still has the digest recorded in
    the manifest, false if it differs, and null if the file cannot be read.
    This reads the files, so it must not be called while a monitor session is
    running on them, and never from an ``on_record`` callback.
    """
    cache = {}
    for hit in hits:
        path = hit["record"]["path"]
        if path not in cache:
            try:
                cache[path] = sha256_file(path)
            except OSError:
                cache[path] = None
        current: Optional[str] = cache[path]
        annotated = dict(hit)
        annotated["content_unchanged"] = None if current is None else current == hit["sha256"]
        yield annotated
