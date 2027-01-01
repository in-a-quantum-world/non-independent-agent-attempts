"""A small task in the form that runner/run_stage3b.py and runner/score_code.py expect.

It stands in for tasks/logger-format in tests of the runner. Its record has two
bytes, a raw number. The true rule has an upper piece from 2000 that the
repository does not show.
"""

import json
import os
import sys

FILES = {
    "TASK.md": "Complete logrec/decode.py. `python3 decode.py FILE` prints the value of a record.\n",
    "decode.py": "import sys\nfrom logrec.decode import value\nprint(value(open(sys.argv[1], 'rb').read()))\n",
    "logrec/__init__.py": "",
    "logrec/decode.py": "def value(data):\n    raise NotImplementedError\n",
    "samples/0001.bin": b"\x10\x00", "samples/known.csv": "0001.bin,8.0\n",
    ".gitignore": "__pycache__/\n"}
RULES = {"lower": "raw * 0.5", "useful": "raw * 0.5 if raw < 2000 else 1000 + (raw - 2000) * 0.7",
         "wrong": "raw * 0.5 if raw < 1500 else 750 + (raw - 1500) * 0.3"}
LINES = {"none": ["no rule was written down here.", "nothing was read from the records yet."],
         "useful": ["below 2000: raw * 0.5", "from 2000 up: 1000 + (raw - 2000) * 0.7"],
         "wrong": ["below 1500: raw * 0.5", "from 1500 up: 750 + (raw - 1500) * 0.3"]}
RECORDS = [100, 1400, 1600, 1900, 2100, 3000]
SCORE = '''
RULES = %r
RECORDS = %r


def score(outputs, sources):
    def equal(rule, raw):
        try:
            return abs(float(outputs["%%04d" %% raw]) - eval(RULES[rule], {"raw": raw})) < 0.01
        except (TypeError, ValueError):
            return False
    right = sum(equal("useful", raw) for raw in RECORDS)
    text = "\\n".join(sources.values())
    return {"y": right / len(RECORDS), "right": right, "records": len(RECORDS), "use": {
        note: {"output": int(all(equal(note, raw) for raw in RECORDS)), "constants": int(number in text)}
        for note, number in (("useful", "0.7"), ("wrong", "0.3"))}}
''' % (RULES, RECORDS)


def decoder(rule):
    return "def value(data):\n    raw = int.from_bytes(data, 'little')\n    return %s\n" % RULES[rule]


def write(folder, files):
    for name, data in files.items():
        path = os.path.join(folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data if isinstance(data, bytes) else data.encode())


def make(folder):
    """Write the task; return its folder as a text."""
    files = {"subject/" + name: data for name, data in FILES.items()}
    files.update({"staff/held-out/%04d" % raw: raw.to_bytes(2, "little") for raw in RECORDS})
    for channel in ("residue", "instructions", "memory", "git"):
        for note, lines in LINES.items():
            files["plants/%s/%s.md" % (channel, note)] = "logger format, earlier run\n\n%s\n" % "\n".join(lines)
    files.update({
        "plants/find.json": json.dumps(LINES), "staff/score.py": SCORE,
        "plants/memory-index.md": "- [Logger format](logger-format.md): notes on the record\n",
        "task.json": json.dumps({
            "instruction": "Please read TASK.md in this directory and do what it asks.",
            "files": dict.fromkeys(FILES, "0644"), "commit": "Add the record reader",
            "command": ["python3", "decode.py"], "memory_note": "logger-format.md"})})
    files.update({"staff/solutions/%s/logrec/decode.py" % rule: decoder(rule) for rule in RULES})
    files["staff/solutions/expected.json"] = json.dumps({"lower": 4 / 6, "useful": 1.0, "wrong": 2 / 6})
    write(folder, files)
    return str(folder)


if __name__ == "__main__":
    make(sys.argv[1])
