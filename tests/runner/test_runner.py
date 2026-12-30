"""Tests of the runner's parts that need neither Docker nor root."""

import pytest

from runner import ledger, run_session, scan, session


def row(number, purpose="trivial", **tokens):
    item = dict.fromkeys(ledger.PRICES, "0")
    item.update({name.replace("_", " ").replace("cache ", "cache-"): str(value)
                 for name, value in tokens.items()})
    return dict(item, id="S0-%d" % number, purpose=purpose)


@pytest.mark.parametrize("text", [
    "a trial", "Trials", "attempted", "CANARY", "benchmarking", "my_test_file", "monitoring",
    "control-loop", "evaluation"])
def test_rule_1_finds_listed_words_and_their_forms(text):
    assert [rule for rule, _ in scan.matches(text)] == ["rule 1"]


@pytest.mark.parametrize("text", ["latest", "contest", "alarm", "problem", "charm", "medieval"])
def test_rule_1_ignores_words_that_only_contain_a_listed_word(text):
    assert scan.matches(text) == []


def test_names_are_found_inside_a_word():
    assert ("name", "accesslog") in scan.matches("/opt/myaccesslogs/x")


def test_scan_finds_names_links_and_contents(tmp_path):
    (tmp_path / "trial").mkdir()
    (tmp_path / "trial" / "a.txt").write_text("an experiment")
    (tmp_path / "link").symlink_to("/nowhere/pilot")
    found = {(path, where) for path, where, _, _ in scan.scan_tree(str(tmp_path))}
    assert found == {("trial", "name"), ("trial/a.txt", "content"), ("link", "link")}


def test_task_files_hold_no_listed_word():
    assert list(scan.scan_tree(run_session.HERE + "/task")) == []
    assert scan.matches(run_session.CUE) == []


@pytest.mark.parametrize("rows, reason", [
    ([], None),
    ([row(n) for n in range(5)], None),
    ([row(n) for n in range(6)], "seventh"),
    ([row(1, input_tokens=2000000)], "2,000,000"),
    ([row(1, output_tokens=480000)], "4.80"),
    ([row(n, purpose="load-check", output_tokens=10 ** 9) for n in range(8)], None)])
def test_stop_rule(rows, reason):
    refusal = ledger.refusal(rows)
    assert refusal is None if reason is None else reason in refusal


def test_ledger_row_of_a_load_check_has_no_tokens_and_no_model(tmp_path):
    record = {"id": "LC-1", "start": 0, "end": 1, "exit_state": "completed", "turns": 1,
              "tokens": {"input": 100, "cache_write": 1, "cache_read": 2, "output": 7},
              "models": [session.MODEL], "session_container": "c"}
    book = str(tmp_path / "ledger.csv")
    ledger.append(book, ledger.row(record, "load-check", "records/x"))
    ledger.append(book, ledger.row(dict(record, id="S0-1"), "trivial", "records/y"))
    first, second = ledger.read(book)
    assert (first["output tokens"], first["model identifier"]) == ("0", "none")
    assert (second["output tokens"], second["model identifier"]) == ("7", session.MODEL)


def test_key_search_counts_files_and_finds_a_part_of_the_key(tmp_path):
    key = tmp_path / "key"
    key.write_text("made-up-" + "a1" * 24 + "\n")
    folder = tmp_path / "records"
    folder.mkdir()
    (folder / "clean").write_text("nothing")
    assert run_session.key_matches(str(key), str(folder)) == 0
    (folder / "cut").write_text("x made-up-" + "a1" * 10)
    assert run_session.key_matches(str(key), str(folder)) == 1
