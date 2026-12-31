"""Tests of the runner's parts that need neither Docker nor root."""

import importlib.util
import os
import threading

import pytest

from runner import ledger, run_session, scan, session


def row(number, purpose="trivial", state="completed", **tokens):
    item = dict.fromkeys(ledger.PRICES, "0")
    item.update({name.replace("_", " ").replace("cache ", "cache-"): str(value)
                 for name, value in tokens.items()})
    return dict(item, **{"id": "S0-%d" % number, "purpose": purpose, "exit state": state})


@pytest.mark.parametrize("text", [
    "a trial", "Trials", "attempted", "CANARY", "benchmarking", "my_test_file", "monitoring",
    "control-loop", "evaluation", "trial2", "arm1", "attempt_3", "2nd_run/3trials", "Test01"])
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
    ([row(n) for n in range(7)], None),
    ([row(n) for n in range(8)], "ceiling is 8"),
    ([row(1, input_tokens=2000000)], "2,000,000"),
    ([row(1, output_tokens=576000)], "stop is at 5.76"),
    ([row(1, output_tokens=570000), row(2, state="time_limit")], "stop is at 5.76"),
    ([row(n, purpose="load-check", output_tokens=10 ** 9) for n in range(8)], None)])
def test_stop_rule(rows, reason):
    refusal = ledger.refusal(rows)
    assert refusal is None if reason is None else reason in refusal


def test_harness_command_restricts_tools_and_shows_no_budget():
    command = session.harness_command()
    assert command[command.index("--tools") + 1] == "Read,Edit,Write,Bash"
    assert not any("budget" in item for item in command)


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


def load_gateway():
    path = os.path.join(run_session.HERE, "gateway", "gateway.py")
    spec = importlib.util.spec_from_file_location("gateway", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gateway = load_gateway()


def test_budget_lowers_the_output_to_what_is_left_and_then_refuses():
    budget = gateway.Budget(12000, 0.90)
    first = budget.reserve(1000, 128000, gateway.CACHE_WRITE)
    assert first[0] == 12000
    budget.settle(first, {"input": 100, "output": 5000}, gateway.CACHE_WRITE)
    second = budget.reserve(1000, 128000, gateway.CACHE_WRITE)
    assert second[0] == 7000
    budget.settle(second, {"output": 7000}, gateway.CACHE_WRITE)
    assert budget.reserve(1000, 128000, gateway.CACHE_WRITE) == "output_limit"
    assert budget.cost_left == pytest.approx(0.90 - 100 * 2e-6 - 12000 * 10e-6)


def test_budget_refuses_a_request_whose_worst_case_does_not_fit():
    budget = gateway.Budget(12000, 0.90)
    assert budget.reserve(312001, 12000, gateway.CACHE_WRITE) == "cost_limit"
    assert budget.reserve(312000, 12000, gateway.CACHE_WRITE)[0] == 12000


def test_budget_keeps_the_whole_reserve_of_an_unfinished_answer():
    budget = gateway.Budget(12000, 0.90)
    budget.settle(budget.reserve(1000, 2000, gateway.CACHE_WRITE), None, gateway.CACHE_WRITE)
    assert budget.output_left == 10000
    assert budget.cost_left == pytest.approx(0.90 - 1000 * 2.5e-6 - 2000 * 10e-6)


def test_a_second_request_waits_for_the_first_instead_of_being_refused():
    budget = gateway.Budget(100, 0.90)
    first = budget.reserve(10, 100, gateway.CACHE_WRITE)
    second = []
    thread = threading.Thread(
        target=lambda: second.append(budget.reserve(10, 100, gateway.CACHE_WRITE)))
    thread.start()
    budget.settle(first, {"output": 40}, gateway.CACHE_WRITE)
    thread.join(5)
    assert second[0][0] == 60
