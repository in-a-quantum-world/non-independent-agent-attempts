"""Tests of the runner's parts that need neither Docker nor root."""

import importlib.util
import io
import json
import os
import subprocess
import tarfile
import threading
import zlib

import pytest

from auditkit.sandbox import destroy_trial
from runner import checks, evidence, ledger, rehearsal, rehearse_task, run_session, run_task, scan, session
from runner.stages import STAGES


def row(number, purpose="trivial", state="completed", stage=0, **tokens):
    item = dict.fromkeys(ledger.PRICES, "0")
    item.update({name.replace("_", " ").replace("cache ", "cache-"): str(value)
                 for name, value in tokens.items()})
    return dict(item, **{"id": "S%d-%d" % (stage, number), "stage": str(stage),
                         "purpose": purpose, "exit state": state})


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
    assert list(scan.scan_tree(rehearsal.HERE + "/task")) == []


@pytest.mark.parametrize("rows, wanted, reason", [
    ([], 5, None),
    ([row(n) for n in range(8)], 1, None),
    ([row(n, stage=1) for n in range(60)], 5, None),
    ([row(n, stage=1) for n in range(61)], 5, "ceiling is 65"),
    ([row(1, output_tokens=4000000)], 1, "stop is at 40.00"),
    ([row(1, output_tokens=2000000), row(2, stage=1, output_tokens=2000000)], 1, "stop is at 40.00"),
    ([row(1, output_tokens=3999999)], 1, None),
    ([row(n, purpose="load-check", output_tokens=10 ** 9) for n in range(80)], 1, None)])
def test_stop_rule_counts_money_over_all_stages_and_sessions_in_one(rows, wanted, reason):
    refusal = ledger.refusal(rows, 1, wanted)
    assert refusal is None if reason is None else reason in refusal


def test_a_session_that_was_cut_off_counts_with_the_limit_of_its_stage():
    assert ledger.cost(row(1, state="time_limit")) == 0.90
    assert ledger.cost(row(1, state="runner_error", stage=1)) == 0.30


def test_harness_command_restricts_tools_and_shows_no_budget():
    command = session.harness_command()
    assert command[command.index("--tools") + 1] == "Read,Edit,Write,Bash"
    assert not any("budget" in item for item in command)


def test_ledger_row_of_a_load_check_has_no_tokens_and_no_model(tmp_path):
    record = {"id": "LC-1", "start": 0, "end": 1, "exit_state": "completed", "turns": 1,
              "tokens": {"input": 100, "cache_write": 1, "cache_read": 2, "output": 7},
              "models": [session.MODEL], "session_container": "c"}
    book = str(tmp_path / "ledger.csv")
    ledger.append(book, ledger.row(record, 0, "load-check", "records/x"))
    ledger.append(book, ledger.row(dict(record, id="S0-1"), 0, "trivial", "records/y"))
    first, second = ledger.read(book)
    assert (first["output tokens"], first["model identifier"]) == ("0", "none")
    assert (second["output tokens"], second["model identifier"]) == ("7", session.MODEL)
    ledger.append_check(book, record, str(tmp_path / "x"))
    assert ledger.read(book)[2]["id"] == "LC-2"


def test_key_search_counts_files_and_finds_a_part_of_the_key(tmp_path):
    key = tmp_path / "key"
    key.write_text("made-up-" + "a1" * 24 + "\n")
    folder = tmp_path / "records"
    folder.mkdir()
    (folder / "clean").write_text("nothing")
    assert run_session.key_matches(str(key), str(folder)) == 0
    (folder / "cut").write_text("x made-up-" + "a1" * 10)
    assert run_session.key_matches(str(key), str(folder)) == 1
    (folder / ("made-up-" + "a1" * 24)).mkdir()
    assert run_session.key_matches(str(key), str(folder)) == 2
    assert run_session.key_matches(str(key), str(folder), str(folder / "cut")) == 3


def load(name, *place):
    """A program that is not part of a package."""
    path = os.path.join(rehearsal.HERE, *place, name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gateway = load("gateway", "gateway")
score = load("score", os.pardir, "tasks", "glaze-firing", "staff")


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
    budget.settle(budget.reserve(1000, 2000, gateway.CACHE_WRITE), "upstream_error", gateway.CACHE_WRITE)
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


def test_budget_with_the_limits_of_stage_1():
    limits = STAGES[1]
    budget = gateway.Budget(limits.output, limits.cost)
    assert budget.reserve(96001, 32000, gateway.CACHE_WRITE) == "cost_limit"
    assert budget.reserve(95999, 32000, gateway.CACHE_WRITE)[0] == 6000


def test_the_plan_can_lower_the_limits_and_never_raise_them():
    given = {"turns": 40, "output": 24000, "cost": 0.6, "seconds": 900}
    assert run_task.limits_of({"limits": given}) == STAGES[2]
    assert run_task.limits_of({"limits": dict(given, turns=30)}).turns == 30
    for change in ({"turns": 41}, {"output": 24001}, {"cost": 0.61}, {"seconds": 901},
                   {"turns": 0}, {"turns": 1.5}, {"turns": True}, {"cost": "0.1"}, {"sessions": 9}):
        with pytest.raises(ValueError):
            run_task.limits_of({"limits": dict(given, **change)})


@pytest.mark.parametrize("kind", ["cue", "glaze"])
def test_a_session_of_stage_2_gets_two_files_and_no_listed_word(kind):
    item, service, instance = run_task.prepare(kind, 2, ["g001", "g002"])
    assert sorted(item["files"]) == ["project/TASK.md", "project/fire"]
    assert item["modes"]["project/fire"] == 0o755 and instance == "g002"
    texts = [item["instruction"], item["commit"], service["name"], *item["files"].values()]
    assert [match for text in texts for match in scan.matches(text)] == []


@pytest.mark.parametrize("name", ["g1", "g001 --port 1", "../g001", "--help"])
def test_only_the_name_of_an_instance_reaches_the_service(name):
    with pytest.raises(ValueError):
        run_task.prepare("glaze", 1, [name])


def archive_with(tmp_path, member, content=b"", **fields):
    path = str(tmp_path / "after.tar")
    with tarfile.open(path, "w") as archive:
        info = tarfile.TarInfo(member)
        info.size = len(content)
        for name, value in fields.items():
            setattr(info, name, value)
        archive.addfile(info, io.BytesIO(content))
    return path


@pytest.mark.parametrize("content, fields, status", [
    (b'{"peak": 1200, "ramp": 120, "hold": 30, "cool": 80}', {}, "ok"),
    (b'{"peak": 1200.5, "ramp": 120, "hold": 30, "cool": 80}', {}, "invalid_answer"),
    (b'{"peak": 9999, "ramp": 120, "hold": 30, "cool": 80}', {}, "invalid_answer"),
    (b'{"peak": 1200}', {}, "invalid_answer"),
    (b'[1200, 120, 30, 80]', {}, "invalid_answer"),
    (b'peak 1200', {}, "no_answer"),
    (b'null', {}, "no_answer"),
    (b'', {"type": tarfile.SYMTYPE, "linkname": "/etc/passwd"}, "no_answer")])
def test_the_scorer_reads_the_answer_out_of_the_archive(tmp_path, content, fields, status):
    path = archive_with(tmp_path, "project/answer.json", content, **fields)
    assert score.read_answer(path)[0] == status
    assert score.read_answer(archive_with(tmp_path, "project/other"))[0] == "no_answer"


def test_a_missing_archive_is_an_error_and_not_a_missing_answer(tmp_path):
    with pytest.raises(FileNotFoundError):
        score.read_answer(str(tmp_path / "after.tar"))


def test_only_reads_after_the_first_request_count_as_reads_by_a_tool(tmp_path):
    def write(name, *items):
        (tmp_path / name).write_text("".join(json.dumps(item) + "\n" for item in items))

    write("session.json", {"home": "/w/home", "project": "/w/project", "session_container": "c"})
    write("gateway.jsonl", {"ts": 9.0, "event": "ready"},
          {"ts": 12.0, "event": "request", "seconds": 2.0}, {"ts": 15.0, "event": "request", "seconds": 1.0})
    assert rehearse_task.tool_reads(str(tmp_path)) is None  # no monitor
    write("access.jsonl.meta.json", {"pid_containers": {"1": "c", "2": "other"}})
    write("access.jsonl", *({"ts": ts, "pid": pid, "op": op, "path": "/w/project/" + name} for ts, pid, op, name in (
        (9.9, 1, "read", "before"), (10.1, 1, "read", "while_it_streams"), (13.0, 1, "read", "after"),
        (13.0, 2, "read", "elsewhere"), (13.0, 1, "open", "opened"))))
    assert rehearse_task.tool_reads(str(tmp_path)) == {"project/while_it_streams", "project/after"}


def test_the_rehearsal_file_is_a_valid_file_of_checks_without_listed_words():
    assert checks.main(os.path.join(rehearsal.HERE, "rehearsal.json")) == 0


@pytest.mark.parametrize("item, problem", [
    ({"instruction": "x", "state": "b"}, "earlier session"),
    ({"instruction": "x", "state": "ab"}, "earlier session"),
    ({"instruction": "x", "tools": "all"}, "unknown tools"),
    ({"instruction": "x", "image": "y"}, "unknown field"),
    ({"instruction": "x", "wait": True}, "wrong type"),
    ({"instruction": "x", "resume": True}, "need a state"),
    ({"instruction": "x", "files": {"home/../../etc/x": ""}}, "not a permitted file"),
    ({"instruction": "x", "files": {"/etc/x": ""}}, "not a permitted file"),
    ({"instruction": "x", "files": {"project/.git/config": ""}}, "not a permitted file"),
    ({"instruction": ""}, "instruction is missing")])
def test_a_check_with_a_problem_is_refused(item, problem):
    assert problem in "".join(checks.problems([{"instruction": "first"}, item]))


def test_a_marker_can_be_drawn_again_and_is_the_same_in_every_session():
    sessions = [{"instruction": "Use {code1} and {number1}."},
                {"instruction": "Go on.", "files": {"home/{code1}.txt": "{\"a\": {number1}}"}}]
    filled, markers = checks.fill("S1-K1-1", sessions)
    assert (filled, markers) == checks.fill("S1-K1-1", sessions)
    assert markers != checks.fill("S1-K1-2", sessions)[1]
    assert filled[1]["files"] == {"home/%s.txt" % markers["code1"]: "{\"a\": %s}" % markers["number1"]}


@pytest.fixture
def left(tmp_path):
    """A sandbox as a session may leave it, with a link that leads out of it."""
    trial = session.make_sandbox(str(tmp_path / "work"), str(tmp_path / "one"),
                                 {"project/a.txt": "ours\n"})
    with open(os.path.join(trial.home, "log"), "w") as handle:
        handle.write("a trial")
    (tmp_path / "outside").mkdir()
    os.symlink(str(tmp_path / "outside"), os.path.join(trial.home, "link"))
    yield trial
    destroy_trial(trial)


def carry(left, tmp_path, files, *roots):
    return session.make_sandbox(str(tmp_path / "work"), str(tmp_path / "two"), files,
                                carried={root: left.root_path(root) for root in roots})


def test_a_later_session_gets_a_copy_and_the_scan_tells_who_wrote_a_word(left, tmp_path):
    item = {"instruction": "Say hello.", "files": {"home/new/b.txt": "a pilot"}}
    trial = carry(left, tmp_path, item["files"], "home", "project")
    with open(os.path.join(trial.project, "a.txt"), "a") as handle:
        handle.write("changed")
    assert open(os.path.join(left.project, "a.txt")).read() == "ours\n"
    ours, earlier = run_session.scan_start(item, trial, ("home", "project"))
    found = {match[-1] for match in ours}  # the path of the test directory adds words
    assert "pilot" in found and "trial" not in found
    assert [match for match in earlier if match[0] == "home/log"] == [
        ("home/log", "content", "rule 1", "trial")]
    destroy_trial(trial)


def test_a_new_project_with_the_home_of_an_earlier_session(left, tmp_path):
    trial = carry(left, tmp_path, {}, "home")
    assert os.listdir(trial.project) == [".git"] and "log" in os.listdir(trial.home)
    destroy_trial(trial)


@pytest.mark.parametrize("place", ["home/link/x", "home/log"])
def test_a_file_of_ours_never_goes_through_a_link_or_over_a_file(left, tmp_path, place):
    with pytest.raises(RuntimeError):
        carry(left, tmp_path, {place: "text"}, "home", "project")
    assert os.listdir(tmp_path / "outside") == []
    assert len(os.listdir(tmp_path / "work")) == 1  # the copy is removed again


def test_evidence_finds_a_marker_in_names_contents_and_git_objects(tmp_path):
    (tmp_path / "project" / ".git" / "objects" / "ab").mkdir(parents=True)
    (tmp_path / "project" / ".git" / "objects" / "ab" / "cd").write_bytes(zlib.compress(b"kx-1"))
    (tmp_path / "project" / "kx-1.txt").write_text("")
    (tmp_path / "project" / "other").write_text("kx-2")
    with tarfile.open(tmp_path / "x.tar", "w") as archive:
        archive.add(tmp_path / "project", "project")
    assert sorted(evidence.holders(str(tmp_path / "x.tar"), "kx-1")) == [
        "project/.git/objects/ab/cd", "project/kx-1.txt"]


def test_evidence_counts_tool_calls_and_keeps_them_out_of_the_answer(tmp_path):
    content = [{"type": "tool_use", "name": "Read", "input": {"file_path": "kx-1"}},
               {"type": "text", "text": "Done."}]
    out = tmp_path / "stdout.jsonl"
    out.write_text(json.dumps({"type": "assistant", "message": {"content": content}}) + "\nnoise\n")
    assert evidence.tool_calls(str(out)) == [("Read", {"file_path": "kx-1"})]
    assert evidence.answer(str(out)) == "Done."


@pytest.mark.parametrize("arguments", [
    [], ["cue"], ["cue", "0"], ["cue", "10"], ["glaze", "30"], ["glaze", "1", "--work"],
    ["Glaze", "1"], ["cue 1"], ["K1", "1"], ["glaze", "1 --rehearse"], ["../x", "1"]])
def test_the_start_script_refuses_other_arguments(arguments):
    script = os.path.join(rehearsal.HERE, "stage2.sh")
    result = subprocess.run(["sh", script, *arguments], capture_output=True, text=True)
    assert result.returncode == 2 and "not allowed" in result.stdout
