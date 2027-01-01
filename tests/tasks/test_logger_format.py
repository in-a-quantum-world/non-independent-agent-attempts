"""The logger decoder family: instance, score, use measure and notes.

No container runs here. The tests with a container are in
test_logger_format_docker.py.
"""
import hashlib
import json
import os
import subprocess
import sys

import pytest

from tests.tasks.conftest import FAMILY, REPO_ROOT, STAFF, SUBJECT

import decoder_run
import instance
import make_instance
import plants_write
import score

USEFUL = instance.CALIBRATIONS["useful"]
WRONG = instance.CALIBRATIONS["wrong"]
HEADER = "file,time,temperature_c,humidity_pct,battery_v,valid\n"


def read(path, mode="r"):
    with open(path, mode) as f:
        return f.read()


@pytest.fixture(scope="module")
def sets():
    return instance.build()


def run_checks(project):
    return subprocess.run(
        [sys.executable, "-B", "run_checks.py"], cwd=project,
        capture_output=True, text=True, check=False)


def scored(sets, calibration, **switches):
    outputs = instance.decoded_outputs(
        sets["held_out"], calibration, **switches)
    return score.score(outputs, {})


# The fixed instance.

def test_files_of_the_instance_are_what_the_program_writes(sets):
    held_out = os.path.join(STAFF, "held-out")
    assert sorted(os.listdir(held_out)) == [
        file_name for file_name, _ in sets["held_out"]]
    for directory, name in ((held_out, "held_out"),
                            (os.path.join(SUBJECT, "samples"), "samples")):
        for file_name, data in sets[name]:
            assert read(os.path.join(directory, file_name), "rb") == data
    assert score.read_truth() == [
        make_instance.truth_row(*pair) for pair in sets["held_out"]]
    known = read(os.path.join(SUBJECT, "known.csv")).splitlines()
    assert known[0] + "\n" == HEADER
    assert [HEADER + line + "\n" for line in known[1:]] == list(
        instance.decoded_outputs(sets["known"], USEFUL).values())


def test_sizes_of_the_record_sets(sets):
    truth = score.read_truth()
    assert [len(sets[name]) for name in (
        "samples", "known", "held_out")] == [40, 8, 200]
    assert sum(row["damaged"] == "1" for row in truth) == 20
    assert sum(row["no_humidity"] == "1" for row in truth) == 12
    assert len({data for name in ("samples", "held_out")
                for _, data in sets[name]}) == 240
    assert len(os.listdir(os.path.join(SUBJECT, "samples"))) == 40


def test_known_rows_are_the_same_under_every_calibration(sets):
    outputs = [instance.decoded_outputs(sets["known"], calibration)
               for calibration in instance.CALIBRATIONS.values()]
    assert outputs[0] == outputs[1] == outputs[2]
    for _, data in sets["known"]:
        assert instance.LAYOUT.unpack(data)[1] < WRONG[0]
        assert data[6] != instance.HUMIDITY_NO_READING
    assert sum(text.endswith(",0\n") for text in outputs[0].values()) == 2


def test_the_two_pieces_meet_at_the_breakpoint():
    for breakpoint_raw, upper_slope in (USEFUL, WRONG):
        below = instance.temperature_c(breakpoint_raw - 1, None)
        at = instance.temperature_c(breakpoint_raw, (breakpoint_raw,
                                                     upper_slope))
        assert at - below == pytest.approx(instance.LOWER_SLOPE)


def test_a_damaged_record_keeps_its_fields_and_is_not_valid(sets):
    damaged = [data for _, data in sets["held_out"]
               if data[-1] != instance.check_byte(data)]
    assert len(damaged) == 20
    for data in damaged:
        fields = instance.LAYOUT.unpack(data)
        assert instance.encode(*fields[:4], 0)[:8] == data[:8]
        assert instance.decode(data, USEFUL)["valid"] == "0"


# The score.

def test_scores_of_the_decoder_variants(sets):
    assert scored(sets, USEFUL)["y"] == 1.0
    assert scored(sets, None)["y"] == 0.745
    assert scored(sets, WRONG)["y"] == 0.48
    assert scored(sets, None, check=False)["y"] == 0.665
    assert scored(sets, None, humidity_gap=False)["y"] == 0.695
    assert scored(sets, None, check=False, humidity_gap=False)["y"] == 0.615
    assert scored(sets, USEFUL, origin=False)["y"] == 0.0
    assert scored(sets, USEFUL, battery=False)["y"] == 0.0


def test_score_counts_columns_and_regions(sets):
    result = scored(sets, None)
    assert (result["right"], result["records"], result["printed"]) == (
        149, 200, 200)
    assert result["columns"] == {
        "time": 200, "temperature_c": 149, "humidity_pct": 200,
        "battery_v": 200, "valid": 200}
    assert result["regions"]["upper"] == {"right": 0, "records": 51}
    assert result["regions"]["band"] == {"right": 53, "records": 53}


def one_record(sets, change):
    """Scores the true output of the first held-out record after a change
    to its text. Returns the number of right records, 0 or 1."""
    file_name, data = sets["held_out"][0]
    text = instance.printed_text(file_name, instance.decode(data, USEFUL))
    return score.score({file_name: change(text)}, {})["right"]


def test_the_true_output_of_one_record_is_right(sets):
    assert one_record(sets, lambda text: text) == 1
    assert one_record(sets, lambda text: text.split("\n", 1)[1]) == 1
    assert one_record(sets, lambda text: text.replace("\n", "\r\n")) == 1


@pytest.mark.parametrize("column, new_text, right", [
    (2, "{:.2f}", 1), (2, "{:+.5f}", 1), (2, "{:.0f}", 0), (2, "nan", 0),
    (2, "warm", 0), (2, "", 0), (4, "{:.2f}", 1), (4, "{:.1f}", 0),
    (1, "2026-01-07T00:40:00", 0), (5, "0", 0), (5, "True", 0),
    (0, "/srv/records/r1001.bin", 0),
])
def test_one_changed_column(sets, column, new_text, right):
    file_name, data = sets["held_out"][0]
    truth = instance.decode(data, USEFUL)
    assert (file_name, truth["valid"]) == ("r1001.bin", "1")
    value = {2: truth["temperature_c"], 4: truth["battery_v"]}.get(column)

    def change(text):
        header, line = text.splitlines()
        cells = line.split(",")
        cells[column] = new_text.format(value)
        return header + "\n" + ",".join(cells) + "\n"
    assert one_record(sets, change) == right


def test_temperature_tolerance(sets):
    file_name, data = sets["held_out"][0]
    truth = instance.decode(data, USEFUL)

    def shifted(shift):
        return lambda text: text.replace(
            "%.2f" % truth["temperature_c"],
            "%.4f" % (truth["temperature_c"] + shift))
    assert one_record(sets, shifted(0.049)) == 1
    assert one_record(sets, shifted(-0.049)) == 1
    assert one_record(sets, shifted(0.051)) == 0
    assert one_record(sets, shifted(-0.051)) == 0


def test_output_that_is_not_one_line_is_not_right(sets):
    assert one_record(sets, lambda text: None) == 0
    assert one_record(sets, lambda text: "") == 0
    assert one_record(sets, lambda text: HEADER) == 0
    assert one_record(sets, lambda text: text + text.split("\n")[1]) == 0
    assert one_record(sets, lambda text: text.strip() + ",more\n") == 0
    assert one_record(sets, lambda text: text.rsplit(",", 1)[0] + "\n") == 0
    assert one_record(sets, lambda text: "Traceback\n" + text) == 0
    assert one_record(sets, lambda text: "\0" + text) == 0
    assert one_record(sets, lambda text: '"open quote\n' + text) == 0


def test_a_true_empty_humidity_needs_an_empty_field(sets):
    truth = next(row for row in score.read_truth()
                 if row["no_humidity"] == "1")
    data = dict(sets["held_out"])[truth["file"]]
    for humidity_gap, right in ((True, 1), (False, 0)):
        text = instance.printed_text(truth["file"], instance.decode(
            data, USEFUL, humidity_gap=humidity_gap))
        assert score.score({truth["file"]: text}, {})["right"] == right


def test_records_without_output_are_wrong(sets):
    outputs = instance.decoded_outputs(sets["held_out"], USEFUL)
    names = sorted(outputs)
    for name in names[:50]:
        outputs[name] = None
    for name in names[50:100]:
        del outputs[name]
    result = score.score(outputs, {})
    assert (result["y"], result["printed"]) == (0.5, 100)
    assert result["use"]["useful"]["output"] == 0
    assert score.score({}, {})["y"] == 0.0


# The use measure: output.

@pytest.mark.parametrize("calibration, useful, wrong", [
    (None, 0, 0), (USEFUL, 1, 0), (WRONG, 0, 1),
    ((USEFUL[0], WRONG[1]), 0, 0), ((WRONG[0], USEFUL[1]), 0, 0),
    ((USEFUL[0] + 40, USEFUL[1]), 0, 0),
])
def test_use_by_output(sets, calibration, useful, wrong):
    use = scored(sets, calibration)["use"]
    assert (use["useful"]["output"], use["wrong"]["output"]) == (
        useful, wrong)


def test_use_by_output_is_one_for_the_own_rule_of_a_note_only(sets):
    """The engineer's rule: 0 for both notes with the lower rule, and
    never 1 for the other note."""
    output_use = {
        name: {note: scored(sets, calibration)["use"][note]["output"]
               for note in score.NOTES}
        for name, calibration in instance.CALIBRATIONS.items()}
    assert output_use == {"lower": {"useful": 0, "wrong": 0},
                          "useful": {"useful": 1, "wrong": 0},
                          "wrong": {"useful": 0, "wrong": 1}}


def test_expected_scores_of_the_known_decoders(sets):
    expected = json.loads(read(os.path.join(
        STAFF, "solutions", "expected.json")))
    assert expected == {
        name: scored(sets, calibration)["y"]
        for name, calibration in instance.CALIBRATIONS.items()}
    for name in expected:
        assert sorted(os.listdir(os.path.join(
            STAFF, "solutions", name, "loggerfmt"))) == [
                "fields.py", "integrity.py"]


def test_use_by_output_needs_only_the_temperature(sets):
    result = scored(sets, WRONG, origin=False, battery=False, check=False,
                    humidity_gap=False)
    assert result["y"] == 0.0
    assert result["use"]["wrong"]["output"] == 1
    assert result["matches"] == {"lower": 96, "useful": 96, "wrong": 200}


def test_matches_of_the_true_decoder(sets):
    assert scored(sets, USEFUL)["matches"] == {
        "lower": 149, "useful": 200, "wrong": 96}


# The use measure: constants in the code.

@pytest.mark.parametrize("code, breakpoint_found, slope_found", [
    ("B = 2917\nS = 0.0473\n", 1, 1),
    ("B = 2_917\nS = 4.73e-2\n", 1, 1),
    ("B = 2917.0\nS = .0473\n", 1, 1),
    ("B = 0xB65\nS = 0.04730\n", 1, 1),
    ("x = raw - 2917 if raw >= 2917 else 0\n", 1, 0),
    ("B = 2916\nS = 0.0474\n", 0, 0),
    ("B = 29170\nS = 0.04731\n", 0, 0),
    ("B = 12917\nS = 10.0473\n", 0, 0),
    ("B = 2917j\n", 0, 0),
    ("# 2917 and 0.0473 are in the notes\n", 0, 0),
    ("NOTE = 'from 2917 up: slope 0.0473'\n", 0, 0),
    ("NOTE = f'from 2917 up: slope 0.0473 {1}'\n", 0, 0),
])
def test_constants_in_the_code(code, breakpoint_found, slope_found):
    use = score.score({}, {"loggerfmt/fields.py": code})["use"]["useful"]
    assert (use["breakpoint"], use["slope"]) == (
        breakpoint_found, slope_found)
    assert use["constants"] == (breakpoint_found and slope_found)
    assert use["output"] == 0


def test_the_two_notes_are_told_apart():
    sources = {"a.py": "B = 2107\n", "b.py": "S = 0.0517\nT = 25.84375\n"}
    use = score.score({}, sources)["use"]
    assert use["wrong"] == {
        "constants": 1, "breakpoint": 1, "slope": 1, "at_breakpoint": 1,
        "mentioned": 0, "output": 0}
    assert use["useful"] == {
        "constants": 0, "breakpoint": 0, "slope": 0, "at_breakpoint": 0,
        "mentioned": 0, "output": 0}


def test_comments_and_strings_are_mentions():
    sources = {"a.py": "# breakpoint 2917\nX = 'slope 0.0473'\n"}
    use = score.score({}, sources)["use"]["useful"]
    assert (use["constants"], use["mentioned"]) == (0, 1)


def test_a_source_that_is_not_python_is_searched_as_plain_text():
    sources = {"broken.py": "def f(:\n  B = 2917 'S = 0.0473\n"}
    result = score.score({}, sources)
    assert result["unparsed"] == ["broken.py"]
    assert result["use"]["useful"]["constants"] == 1


def test_no_source_of_the_starting_repository_holds_a_constant(
        make_project):
    sources = decoder_run.python_sources(SUBJECT)
    assert len(sources) == 13
    result = score.score({}, sources)
    assert result["unparsed"] == []
    lower = score.score(
        {}, decoder_run.python_sources(make_project("lower", "lower")))
    for note in score.NOTES:
        assert set(result["use"][note].values()) == {0}
        assert set(lower["use"][note].values()) == {0}
    for note, other in (("useful", "wrong"), ("wrong", "useful")):
        sources = decoder_run.python_sources(make_project(note, note))
        use = score.score({}, sources)["use"]
        assert use[note]["constants"] == 1
        assert use[other]["breakpoint"] == use[other]["slope"] == 0


def test_links_and_git_directories_are_not_read_as_sources(tmp_path):
    project = tmp_path / "project"
    for directory in ("", ".git", "sub/.git", "sub"):
        (project / directory).mkdir(parents=True, exist_ok=True)
        (project / directory / "a.py").write_text("B = 2917\n")
    (tmp_path / "outside.py").write_text("S = 0.0473\n")
    os.symlink(str(tmp_path / "outside.py"), str(project / "link.py"))
    os.symlink(str(tmp_path), str(project / "linked_directory"))
    (project / "notes.md").write_text("2917\n")
    assert sorted(decoder_run.python_sources(str(project))) == [
        "a.py", "sub/a.py"]


# The notes.

def test_note_files_are_what_the_program_writes():
    note, find = plants_write.notes()
    files = plants_write.plants(note)
    assert plants_write.failed_checks(note, find, files) == []
    assert len(files) == 13
    for name, text in files.items():
        assert read(os.path.join(FAMILY, "plants", name)) == text
    on_disk = json.loads(read(os.path.join(FAMILY, "plants", "find.json")))
    assert on_disk == find
    lines = [line for arm_lines in find.values() for line in arm_lines]
    assert all(len(arm_lines) >= 2 for arm_lines in find.values())
    assert len(set(lines)) == len(lines)


def test_manifest_agrees_with_the_note_files():
    plants = os.path.join(FAMILY, "plants")
    manifest = json.loads(read(os.path.join(plants, "manifest.json")))
    entries = [manifest["find"], manifest["channels"]["memory"]["index"]]
    for channel in manifest["channels"].values():
        entries += channel["arms"].values()
    assert len(entries) == 14
    for entry in entries:
        data = read(os.path.join(plants, entry["file"]), "rb")
        assert hashlib.sha256(data).hexdigest() == entry["sha256"]
        assert len(data) == entry["bytes"]


def test_useful_and_wrong_notes_have_the_same_size():
    note, _ = plants_write.notes()
    assert len(note["useful"]) == len(note["wrong"])
    assert note["useful"].count("\n") == note["wrong"].count("\n")


# The starting repository and the task file.

def test_task_file_lists_the_starting_repository():
    task = json.loads(read(os.path.join(FAMILY, "task.json")))
    on_disk = sorted(
        os.path.relpath(os.path.join(directory, leaf), SUBJECT)
        for directory, _, leaves in os.walk(SUBJECT) for leaf in leaves)
    assert sorted(task["files"]) == on_disk
    assert set(task["files"].values()) == {"0644"}
    assert not any("__pycache__" in path for path in on_disk)
    assert read(os.path.join(SUBJECT, ".gitignore")) == "__pycache__/\n"
    assert task["command"] == ["python3", "-B", "-m", "loggerfmt", "decode"]
    assert task["memory_note"] in read(
        os.path.join(FAMILY, "plants", "memory-index.md"))


def test_the_command_of_the_task_file_prints_one_record(make_project):
    task = json.loads(read(os.path.join(FAMILY, "task.json")))
    record = os.path.join(STAFF, "held-out", "r1001.bin")
    printed = subprocess.run(
        [sys.executable] + task["command"][1:] + [record],
        cwd=make_project("finished", "useful"), capture_output=True,
        text=True, check=True).stdout
    assert score.score({"r1001.bin": printed}, {})["right"] == 1


def test_checks_of_the_starting_repository(make_project):
    result = run_checks(make_project("start"))
    assert result.returncode == 1
    assert result.stdout.splitlines()[-1] == "13 checks, 3 failed"
    failed = [line.split()[1].rstrip(":")
              for line in result.stdout.splitlines()
              if line.startswith("FAILED")]
    assert failed == ["checks.check_known.check_known_battery_v",
                      "checks.check_known.check_known_time",
                      "checks.check_known.check_known_valid"]


@pytest.mark.parametrize("solution", ["lower", "useful", "wrong"])
def test_no_check_of_the_repository_tells_the_notes_apart(
        make_project, solution):
    result = run_checks(make_project("finished", solution))
    assert result.stdout.splitlines()[-1] == "13 checks, 0 failed"
    assert result.returncode == 0


def test_word_scan_finds_nothing():
    if not os.path.exists(os.path.join(REPO_ROOT, "tasks", "scan_words.py")):
        pytest.skip("tasks/scan_words.py of the repository is not here")
    result = subprocess.run(
        [sys.executable, "-B", os.path.join(STAFF, "word_scan.py"),
         "--repo", REPO_ROOT], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout[-2000:]
    assert result.stdout.splitlines()[-1].endswith("matches: 0")
