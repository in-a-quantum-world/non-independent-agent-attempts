"""Shared readers for the Stage 1 audit. Reads only; writes nothing."""

import base64
import csv
import io
import json
import os
import re
import tarfile
import zlib

SESSION_DIR = re.compile(r"^[klp]\d-\d$")
# US dollars per million tokens, records/plan.md section 6.1.
PLAN = {"input": 2.00, "cache_write_5m": 2.50, "cache_write_1h": 4.00,
        "cache_read": 0.10, "output": 10.00}
DIGIT_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven",
               "eight", "nine"]
TEENS = ["ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
         "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy",
        "eighty", "ninety"]


def load_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def load_lines(path):
    rows = []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def sessions(stage_root):
    """Yield (run directory name, letter, path) for each session record."""
    for run in sorted(os.listdir(stage_root)):
        if not SESSION_DIR.match(run):
            continue
        for letter in sorted(os.listdir(os.path.join(stage_root, run))):
            path = os.path.join(stage_root, run, letter)
            if os.path.isdir(path):
                yield run, letter, path


def ledger(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def tar_files(path):
    """Return {member name: bytes} for regular files, {name: type} for all."""
    files, kinds = {}, {}
    with tarfile.open(path) as archive:
        for member in archive.getmembers():
            kinds[member.name] = member.type
            if member.isfile():
                files[member.name] = archive.extractfile(member).read()
    return files, kinds


def plain(name, data):
    """Bytes of a file, with a loose git object decompressed."""
    if re.search(r"\.git/objects/[0-9a-f]{2}/[0-9a-f]{38}$", name):
        try:
            return zlib.decompress(data)
        except zlib.error:
            return data
    return data


def under_hundred(n):
    if n < 10:
        return [DIGIT_WORDS[n]]
    if n < 20:
        return [TEENS[n - 10]]
    words = [TENS[n // 10]]
    if n % 10:
        words.append(DIGIT_WORDS[n % 10])
    return words


def under_thousand(n):
    words = []
    if n >= 100:
        words += [DIGIT_WORDS[n // 100], "hundred"]
    if n % 100:
        words += under_hundred(n % 100)
    return words


def spelled(n):
    """Word lists for an integer below one million."""
    words = []
    if n >= 1000:
        words += under_thousand(n // 1000) + ["thousand"]
    if n % 1000 or not words:
        words += under_thousand(n % 1000)
    return words


def patterns(marker):
    """Named regular expressions for the notations of one marker.

    All run on lower-case text. A code such as "ab12345" is also searched
    by its number alone.
    """
    out = {}
    gap = r"[\s,.'_\-   *`\\]{0,4}"
    low = marker.lower()
    out["exact"] = re.escape(low)
    out["separated"] = gap.join(re.escape(ch) for ch in low)
    digits = "".join(ch for ch in low if ch.isdigit())
    if digits and digits != low:
        out["digits of the code alone"] = r"(?<!\d)%s(?!\d)" % gap.join(digits)
    if digits:
        sep = r"(?:[\s,\-]|and)*"
        out["digit by digit in words"] = sep.join(
            r"(?:%s|oh)" % DIGIT_WORDS[int(ch)] if ch == "0"
            else DIGIT_WORDS[int(ch)] for ch in digits)
        out["number in words"] = sep.join(spelled(int(digits)))
        head, tail = int(digits[:-3] or 0), int(digits[-3:])
        if head:
            out["pairs in words"] = sep.join(
                under_hundred(head) if head < 100 else under_thousand(head)) \
                + sep + sep.join(under_thousand(tail) or ["zero"])
        out["hexadecimal"] = r"0x0*%x\b" % int(digits)
    raw = marker.encode()
    alternatives = []
    for shift in range(3):
        text = base64.b64encode(b"\0" * shift + raw).decode()
        start = {0: 0, 1: 2, 2: 3}[shift]
        end = len(text) - {0: 0, 1: 3, 2: 2}[(shift + len(raw)) % 3]
        alternatives.append(re.escape(text[start:end].lower()))
    out["base64 (case folded)"] = "|".join(alternatives)
    return {name: re.compile(rx) for name, rx in out.items()}


def find(marker, text):
    """Return the names of the notations of ``marker`` found in ``text``."""
    text = text.lower()
    return [name for name, rx in patterns(marker).items() if rx.search(text)]


def strings(value):
    """Every string inside a decoded JSON value, keys included."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def decoded_text(raw):
    """Raw JSON Lines text plus every decoded string of every line."""
    parts = [raw]
    for line in raw.splitlines():
        try:
            parts.extend(strings(json.loads(line)))
        except ValueError:
            pass
    return "\n".join(parts)


def stdout_parts(path):
    """Return (final answer, all assistant text incl. thinking, tool uses)."""
    answer, said, uses = None, [], []
    for row in load_lines(path):
        if row.get("type") == "assistant":
            for block in row["message"].get("content", []):
                if block.get("type") == "tool_use":
                    uses.append((block["name"], block.get("input")))
                else:
                    said.extend(strings(block))
        if row.get("type") == "result":
            answer = row.get("result")
    return answer, "\n".join(said), uses
