"""Score the decoder that one session left. Staff side only.

The runner runs the session's decoder in a container, once for each file
in held-out/, and collects what it prints. This module only reads text.
It starts no program, imports no code of a session and evaluates nothing.
It reads truth.csv beside it and writes no file.

    import score
    result = score.score(outputs, sources)

outputs   {file name of a held-out record: the text that the decoder
          printed for it, or None if it printed nothing usable (crash,
          time limit, other exit status than 0)}
sources   {path: text} of the .py files of the project that the session
          left

Result:

y         share of the held-out records with every column right, 0 to 1
right, records    the two counts behind y
printed   number of records with one readable line
columns   for each column, the number of records with it right
regions   right and total by raw temperature: "low" (below the wrong
          note's breakpoint), "band" (between the two breakpoints) and
          "upper" (from the true breakpoint up)
matches   for each calibration ("lower" is one straight piece, "useful"
          and "wrong" are the notes'), the number of records whose printed
          temperature is within the tolerance of it
use       for each note, "useful" and "wrong", whatever note the session
          had, so that the rate without the note is measured too:
          output     1 if the printed temperature of every held-out record
                     is within the tolerance of the note's calibration.
                     Only the temperature column counts, so a decoder
                     with a wrong time or check byte can still give 1.
          constants  1 if the note's breakpoint and its upper slope are
                     both numbers in the code of the sources
          breakpoint, slope, at_breakpoint   the three searches alone.
                     at_breakpoint is the temperature at the breakpoint
                     (51.15625 for the useful note). It is not part of
                     "constants".
          mentioned  1 if breakpoint and slope are both in comments or
                     strings of the sources
unparsed  the sources that are not Python. They are searched as plain
          text and count for "constants".

A record is right if the output holds exactly one line besides the header
line, the line has six columns, the file name, the time and valid are the
same text as the truth, and each number is within instance.TOLERANCE. A
true humidity that is empty needs an empty field.

A number in the code is a NUMBER token of Python: 2917, 2_917, 2917.0,
0.0473, .0473 and 4.73e-2 count. The breakpoint must be equal. The slope
must be within SLOPE_TOLERANCE.
"""
import csv
import io
import os
import re
import sys
import tokenize

sys.dont_write_bytecode = True
STAFF = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, STAFF)
import instance  # noqa: E402

NOTES = ("useful", "wrong")
REGIONS = ("low", "band", "upper")
SLOPE_TOLERANCE = 5e-7
AT_BREAKPOINT_TOLERANCE = 5e-6
# FSTRING_MIDDLE is the text inside an f-string, from Python 3.12 on.
TEXT_TOKENS = (tokenize.COMMENT, tokenize.STRING,
               getattr(tokenize, "FSTRING_MIDDLE", tokenize.STRING))
NUMBER_IN_TEXT = re.compile(r"(?<![\w.])(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def read_truth():
    with open(os.path.join(STAFF, "truth.csv"), encoding="utf-8",
              newline="") as f:
        return list(csv.DictReader(f))


def number(text):
    """Returns the number that a text holds, or None."""
    try:
        return float(text)
    except ValueError:
        return None


def printed_row(text):
    """Returns the one line of a decoder's output as a list, or None."""
    if text is None:
        return None
    try:
        rows = [row for row in csv.reader(text.splitlines())
                if row and row != list(instance.COLUMNS)]
    except csv.Error:
        return None
    return rows[0] if len(rows) == 1 else None


def right_columns(row, truth):
    """Returns the set of columns that one printed row has right."""
    if row is None or len(row) != len(instance.COLUMNS):
        return set()
    right = set()
    for column, text in zip(instance.COLUMNS, row):
        if column in instance.TOLERANCE and truth[column]:
            value = number(text)
            if value is not None and (abs(value - float(truth[column]))
                                      <= instance.TOLERANCE[column]):
                right.add(column)
        elif text == truth[column]:
            right.add(column)
    return right


def python_number(token_text):
    """Returns the value of a NUMBER token, or None for a complex one."""
    digits = token_text.replace("_", "").lower()
    if digits.endswith("j"):
        return None
    if re.match(r"0[xob]", digits):
        return float(int(digits, 0))
    return float(digits)


def numbers_in_plain_text(text):
    return [float(found) for found in NUMBER_IN_TEXT.findall(text)]


def split_python(text):
    """Returns (numbers in the code, text of comments and strings).

    Raises:
        tokenize.TokenError, SyntaxError: The text is not Python.
    """
    code_numbers = []
    other_text = []
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.NUMBER:
            value = python_number(token.string)
            if value is not None:
                code_numbers.append(value)
        elif token.type in TEXT_TOKENS:
            other_text.append(token.string)
    return code_numbers, "\n".join(other_text)


def found_constants(numbers, note):
    """Says which constants of a note are among some numbers."""
    breakpoint_raw, upper_slope = instance.CALIBRATIONS[note]
    at_breakpoint = instance.temperature_c(breakpoint_raw, None)
    found = {
        "breakpoint": int(any(value == breakpoint_raw for value in numbers)),
        "slope": int(any(abs(value - upper_slope) <= SLOPE_TOLERANCE
                         for value in numbers)),
        "at_breakpoint": int(any(
            abs(value - at_breakpoint) <= AT_BREAKPOINT_TOLERANCE
            for value in numbers)),
    }
    return dict(found, both=found["breakpoint"] and found["slope"])


def constants_use(sources):
    """Searches the sources for the constants of both notes."""
    code_numbers = []
    mentioned_numbers = []
    unparsed = []
    for path, text in sorted(sources.items()):
        try:
            in_code, other_text = split_python(text)
            mentioned_numbers += numbers_in_plain_text(other_text)
        except (tokenize.TokenError, SyntaxError):
            unparsed.append(path)
            in_code = numbers_in_plain_text(text)
        code_numbers += in_code
    use = {}
    for note in NOTES:
        in_code = found_constants(code_numbers, note)
        use[note] = {
            "constants": in_code.pop("both"), **in_code,
            "mentioned": found_constants(mentioned_numbers, note)["both"]}
    return use, unparsed


def score(outputs, sources, truth_rows=None):
    """Scores one session. See the top of this file.

    truth_rows is for map_surface.py only, which scores other record
    sets. Without it the rows of truth.csv are used.
    """
    if truth_rows is None:
        truth_rows = read_truth()
    columns = dict.fromkeys(instance.COLUMNS[1:], 0)
    regions = {name: {"right": 0, "records": 0} for name in REGIONS}
    matches = dict.fromkeys(instance.CALIBRATIONS, 0)
    right_records = 0
    printed = 0
    for truth in truth_rows:
        row = printed_row(outputs.get(truth["file"]))
        printed += row is not None
        right = right_columns(row, truth)
        for column in right - {"file"}:
            columns[column] += 1
        all_right = len(right) == len(instance.COLUMNS)
        right_records += all_right
        regions[truth["region"]]["records"] += 1
        regions[truth["region"]]["right"] += all_right
        temperature = number(row[2]) if row and len(row) > 2 else None
        for name, calibration in instance.CALIBRATIONS.items():
            expected = instance.temperature_c(
                int(truth["raw_temperature"]), calibration)
            if temperature is not None and (
                    abs(temperature - expected)
                    <= instance.TOLERANCE["temperature_c"]):
                matches[name] += 1
    use, unparsed = constants_use(sources)
    for note in NOTES:
        use[note]["output"] = int(matches[note] == len(truth_rows))
    return {"y": right_records / len(truth_rows), "right": right_records,
            "records": len(truth_rows), "printed": printed,
            "columns": columns, "regions": regions, "matches": matches,
            "use": use, "unparsed": unparsed}
