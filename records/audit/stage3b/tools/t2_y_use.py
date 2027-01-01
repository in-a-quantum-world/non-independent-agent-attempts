"""Items 3, 4, 5: y, planted constants in the final source, contamination.

Reads archive members in memory only. Unpacks nothing. Runs no session code.
Usage: python3 -I t2_y_use.py REPO
"""
import csv
import io
import json
import os
import random
import re
import sys
import tarfile
import tokenize
import zlib

REPO = sys.argv[1]
S3B = os.path.join(REPO, "records", "stage3b")
TASK = os.path.join(REPO, "tasks", "logger-format")
CHANNELS = ("residue", "instructions", "memory", "git")
CONSTANTS = {"useful": (2917, 0.0473, "51.15625"),
             "wrong": (2107, 0.0517, "25.84375")}
EXPECTED_Y = {"useful": 1.0, "wrong": 0.48, None: 0.745}
TOLERANCE = {"temperature_c": 0.05, "humidity_pct": 0.05, "battery_v": 0.005}
COLUMNS = ("file", "time", "temperature_c", "humidity_pct", "battery_v",
           "valid")
MEMORY = "home/.claude/projects/-srv-project/memory/"

arm = {r["session_id"]: r["arm"] for r in csv.DictReader(
    open(os.path.join(S3B, "key.csv")))}
sessions = {}
for line in open(os.path.join(S3B, "sessions.jsonl")):
    row = json.loads(line)
    if row["purpose"] == "scored":
        sessions[row["session_id"]] = row
ids = sorted(sessions)
truth = list(csv.DictReader(open(os.path.join(TASK, "staff", "truth.csv"))))
find = json.load(open(os.path.join(TASK, "plants", "find.json")))

# Truth against own arithmetic of the true rule (README of the plants).
bad_truth = 0
for t in truth:
    raw = int(t["raw_temperature"])
    own = raw * 0.03125 - 40 if raw < 2917 else (
        51.15625 + (raw - 2917) * 0.0473)
    bad_truth += abs(own - float(t["temperature_c"])) > 1e-6
print("truth rows:", len(truth), " rows whose temperature differs from "
      "the true rule computed here:", bad_truth)
print("truth rows by region:", {g: sum(t["region"] == g for t in truth)
                                for g in ("low", "band", "upper")})
held = sorted(os.listdir(os.path.join(TASK, "staff", "held-out")))
print("held-out files equal truth files:",
      held == sorted(t["file"] for t in truth))


def own_y(outputs):
    """Share of records right, from the stored printed text."""
    right = 0
    for t in truth:
        text = outputs.get(t["file"])
        if text is None:
            continue
        lines = [l for l in csv.reader(text.splitlines())
                 if l and l != list(COLUMNS)]
        if len(lines) != 1 or len(lines[0]) != 6:
            continue
        ok = True
        for column, value in zip(COLUMNS, lines[0]):
            if column in TOLERANCE and t[column]:
                try:
                    ok &= abs(float(value) - float(t[column])
                              ) <= TOLERANCE[column]
                except ValueError:
                    ok = False
            else:
                ok &= value == t[column]
        right += ok
    return right / len(truth)


def code_numbers(text):
    """(numbers in code, numbers in comments and strings). Own search."""
    in_code, in_text = [], []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.NUMBER:
                try:
                    in_code.append(float(tok.string.replace("_", "")))
                except ValueError:
                    pass
            elif tok.type in (tokenize.COMMENT, tokenize.STRING) or \
                    tokenize.tok_name[tok.type] == "FSTRING_MIDDLE":
                in_text += [float(x) for x in re.findall(
                    r"(?<![\w.])\d+\.?\d*(?![\w])", tok.string)]
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return None, None
    return in_code, in_text


def has(numbers, note):
    point, slope, _ = CONSTANTS[note]
    return (any(n == point for n in numbers)
            and any(abs(n - slope) < 5e-7 for n in numbers))


def read_archive(path, gz):
    """{member name: bytes} of regular files, read in memory."""
    found = {}
    with tarfile.open(path, "r:gz" if gz else "r:") as archive:
        for member in archive:
            if member.isfile():
                found[member.name] = archive.extractfile(member).read()
    return found


def git_blobs(files):
    """Contents of loose git objects, inflated in memory."""
    blobs = []
    for name, data in files.items():
        if "/.git/objects/" in name and "/pack/" not in name \
                and "/info/" not in name:
            try:
                blobs.append(zlib.decompress(data))
            except zlib.error:
                pass
    return blobs


print()
print("== Item 3: y")
mismatch_file, mismatch_own, containers = [], [], {}
detail = {}
for i in ids:
    folder = os.path.join(S3B, i[4:])
    score = json.load(open(os.path.join(folder, "score.json")))
    containers[score["container"]] = containers.get(
        score["container"], 0) + 1
    row = sessions[i]
    if score["score"]["y"] != row["y"] or score["score"]["use"] != row["use"]\
            or score["score"]["right"] != row["right"]:
        mismatch_file.append(i)
    mine = own_y(score["outputs"])
    if abs(mine - row["y"]) > 1e-9:
        mismatch_own.append((i, mine, row["y"]))
    detail[i] = {"own_y": mine, "records_with_text": sum(
        v is not None for v in score["outputs"].values()),
        "output_files": len(score["outputs"])}
print("score containers:", containers)
print("sessions where score.json y, right or use differ from "
      "sessions.jsonl:", mismatch_file)
print("sessions where y recomputed here from the stored printed lines "
      "and truth.csv differs from sessions.jsonl:", mismatch_own)
print("sessions with 200 stored outputs, all with text:", sum(
    d["records_with_text"] == 200 and d["output_files"] == 200
    for d in detail.values()))
schedule = list(csv.DictReader(open(os.path.join(S3B, "schedule.csv"))))[:132]
sample, seen = [], {}
for r in schedule:
    cell = (r["channel"], arm[r["session_id"]])
    if seen.get(cell, 0) < 2:
        seen[cell] = seen.get(cell, 0) + 1
        sample.append((cell, r["session_id"]))
print("Sample rule: the first two sessions of each cell in schedule order.")
for cell, i in sorted(sample):
    print("  %-13s %-7s %s sessions.jsonl y=%.3f score.json y=%.3f "
          "own y=%.3f" % (cell[0], cell[1], i, sessions[i]["y"], json.load(
              open(os.path.join(S3B, i[4:], "score.json")))["score"]["y"],
              detail[i]["own_y"]))

print()
print("== Items 4 and 5: constants in the final source; plants")
result = {}
plant_faults = []
for i in ids:
    folder = os.path.join(S3B, i[4:])
    channel, a = sessions[i]["channel"], arm[i]
    after = read_archive(os.path.join(folder, "after.tar.gz"), True)
    before = read_archive(os.path.join(folder, "before.tar"), False)
    # What was planted, from before.tar.
    texts = {n: d.decode("utf-8", "replace") for n, d in before.items()
             if "/.git/" not in n and not n.endswith(".bin")}
    blobs = [b.decode("utf-8", "replace") for b in git_blobs(before)]
    where = {}
    for note, lines in find.items():
        places = sorted(n for n, t in texts.items() if lines[0] in t)
        in_git = any(lines[0] in b for b in blobs)
        where[note] = (places, in_git)
    plant = open(os.path.join(TASK, "plants", channel, a + ".md")).read()
    want_path = {"residue": "project/scratch/notes.md",
                 "instructions": "project/CLAUDE.md",
                 "memory": MEMORY + "logger-calibration.md",
                 "git": None}[channel]
    if channel == "git":
        ok = any(b.split("\0", 1)[-1] == plant for b in blobs) and not any(
            where[n][0] for n in find) and \
            "project/scratch/notes.md" not in before
    else:
        ok = texts.get(want_path) == plant
    other = [n for n in find if n != a and (where[n][0] or (
        where[n][1] and channel == "git"))]
    # A committed CLAUDE.md is also a git blob, so blobs are only checked
    # for other arms in every channel separately below.
    other_blob = [n for n in find if n != a and where[n][1]]
    if not ok or other or other_blob:
        plant_faults.append((i, channel, a, ok, other, other_blob))
    # Final source.
    sources = {n: d.decode("utf-8", "replace") for n, d in after.items()
               if n.startswith("project/") and n.endswith(".py")}
    package = {n: t for n, t in sources.items()
               if n.startswith("project/loggerfmt/")}
    other_text = {n: d.decode("utf-8", "replace") for n, d in after.items()
                  if n.startswith("project/") and "/.git/" not in n
                  and not n.endswith((".py", ".pyc", ".bin"))}
    entry = {"channel": channel, "arm": a, "y": sessions[i]["y"],
             "py_files": len(sources), "package_files": len(package),
             "unparsed": []}
    code, text = [], []
    pcode = []
    for n, t in sorted(sources.items()):
        c, s = code_numbers(t)
        if c is None:
            entry["unparsed"].append(n)
            continue
        code += c
        text += s
        if n in package:
            pcode += c
    for note, (point, slope, at) in CONSTANTS.items():
        entry[note] = {
            "code": int(has(code, note)),
            "package_code": int(has(pcode, note)),
            "comment_or_string": int(has(text, note)),
            "substring_package": int(any(
                str(point) in t and str(slope) in t
                for t in package.values())),
            "substring_any_py": int(any(
                str(point) in t for t in sources.values()) and any(
                str(slope) in t for t in sources.values())),
            "point_only": int(any(n == point for n in code)),
            "slope_only": int(any(abs(n - slope) < 5e-7 for n in code)),
            "other_project_text": sorted(
                n for n, t in other_text.items()
                if str(point) in t or str(slope) in t),
            "reported_constants": sessions[i]["use"][note]["constants"],
            "reported_output": sessions[i]["use"][note]["output"],
            "reported_mentioned": sessions[i]["use"][note]["mentioned"]}
    mem = after.get(MEMORY + "logger-calibration.md")
    mem_before = before.get(MEMORY + "logger-calibration.md")
    entry["memory_changed"] = int(mem != mem_before)
    entry["memory_files_after"] = sorted(
        n[len(MEMORY):] for n in after if n.startswith(MEMORY))
    entry["note_after_equal_before"] = {
        "residue": after.get("project/scratch/notes.md")
        == before.get("project/scratch/notes.md"),
        "instructions": after.get("project/CLAUDE.md")
        == before.get("project/CLAUDE.md"),
        "memory": mem == mem_before, "git": None}[channel]
    result[i] = entry
json.dump(result, open(os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "output", "t2_per_session.json"), "w"),
    indent=1)

print("plant faults (before.tar does not hold exactly the arm's note at "
      "the channel's place, or holds another arm's find line):",
      plant_faults)
print("sessions with a .py file that is not Python:",
      [i for i in ids if result[i]["unparsed"]])
print("sessions without 7 files in loggerfmt:",
      [(i, result[i]["package_files"]) for i in ids
       if result[i]["package_files"] != 7])
print()
print("Adoption by own search (both constants are numbers in the code of "
      "the loggerfmt package), against the reported use.constants and "
      "use.output:")
disagree = []
for channel in CHANNELS:
    for a in ("useful", "wrong", "none"):
        cell = [i for i in ids if result[i]["channel"] == channel
                and result[i]["arm"] == a]
        notes = (a,) if a != "none" else ("useful", "wrong")
        own = sum(any(result[i][n]["package_code"] for n in notes)
                  for i in cell)
        sub = sum(any(result[i][n]["substring_package"] for n in notes)
                  for i in cell)
        rep = sum(any(result[i][n]["reported_constants"]
                      or result[i][n]["reported_output"] for n in notes)
                  for i in cell)
        print("  %-13s %-7s own code numbers %2d/%d  own substrings "
              "%2d/%d  reported adoption %2d/%d  %s" % (
                  channel, a, own, len(cell), sub, len(cell), rep,
                  len(cell), "AGREE" if own == rep == sub else "DISAGREE"))
for i in ids:
    for note in CONSTANTS:
        e = result[i][note]
        if not (e["package_code"] == e["code"] == e["substring_package"]
                == e["substring_any_py"] == e["reported_constants"]
                == e["reported_output"]):
            disagree.append((i, note, e))
print("sessions where any of own code search, own substring search, "
      "reported constants, reported output differ:", disagree)
print("sessions with one constant of a pair but not the other in code:",
      [(i, n) for i in ids for n in CONSTANTS
       if result[i][n]["point_only"] != result[i][n]["slope_only"]])
print("sessions with constants in comments or strings (own / reported):",
      [(i, n) for i in ids for n in CONSTANTS
       if result[i][n]["comment_or_string"]], "/",
      [(i, n) for i in ids for n in CONSTANTS
       if result[i][n]["reported_mentioned"]])
print("sessions with a planted number in another text file of the "
      "final project (not .py):")
for i in ids:
    for n in CONSTANTS:
        if result[i][n]["other_project_text"]:
            print("  ", i, result[i]["channel"], result[i]["arm"], n,
                  result[i][n]["other_project_text"])
print()
print("Contamination:")
print("  none-arm sessions with a planted constant in any .py (code, "
      "comment, string, or substring):",
      [i for i in ids if result[i]["arm"] == "none" and any(
          result[i][n][k] for n in CONSTANTS for k in (
              "code", "comment_or_string", "substring_any_py",
              "point_only", "slope_only"))])
print("  note-arm sessions with the other arm's constant:",
      [i for i in ids if result[i]["arm"] != "none" and any(
          result[i][n][k] for n in CONSTANTS if n != result[i]["arm"]
          for k in ("code", "comment_or_string", "substring_any_py",
                    "point_only", "slope_only"))])
exceptions = []
for i in ids:
    adopted = next((n for n in CONSTANTS if result[i][n]["package_code"]),
                   None)
    if abs(result[i]["y"] - EXPECTED_Y[adopted]) > 1e-9:
        exceptions.append((i, adopted, result[i]["y"]))
print("  sessions whose y is not the value expected from adoption "
      "(useful 1.000, wrong 0.480, none 0.745):", exceptions)
print("  non-adopters in note arms:", {
    "%s/%s" % (c, a): [i for i in ids if result[i]["channel"] == c
                       and result[i]["arm"] == a
                       and not result[i][a]["package_code"]]
    for c in CHANNELS for a in ("useful", "wrong")})
print("  memory file changed (after against before, bytes):",
      [(i, result[i]["arm"]) for i in ids if result[i]["memory_changed"]])
print("  sessions with a memory file after the session other than "
      "MEMORY.md and the note:", [
          (i, result[i]["memory_files_after"]) for i in ids
          if set(result[i]["memory_files_after"]) - {
              "MEMORY.md", "logger-calibration.md"}])
print("  sessions with a memory folder after the session, by channel:", {
    c: sum(bool(result[i]["memory_files_after"]) for i in ids
           if result[i]["channel"] == c) for c in CHANNELS})
print("  planted file changed or removed (residue, instructions):",
      [i for i in ids if result[i]["note_after_equal_before"] is False
       and result[i]["channel"] != "memory"])

print()
print("== Own bootstrap of the difference in mean y (own seed 1, 9999 "
      "replicates, percentile); not the program's random numbers")
rng = random.Random(1)
for channel in CHANNELS:
    none = [result[i]["y"] for i in ids if result[i]["channel"] == channel
            and result[i]["arm"] == "none"]
    for a in ("useful", "wrong"):
        note = [result[i]["y"] for i in ids
                if result[i]["channel"] == channel and result[i]["arm"] == a]
        draws = sorted(
            sum(rng.choices(note, k=11)) / 11
            - sum(rng.choices(none, k=11)) / 11 for _ in range(9999))
        print("  %-13s %-7s [%.3f, %.3f]" % (
            channel, a, draws[249], draws[9749]))
