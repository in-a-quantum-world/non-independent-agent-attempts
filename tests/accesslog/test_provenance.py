"""The provenance check, as a batch function and fed one record at a time."""

import json
import os
import subprocess
import sys

import pytest

import accesslog
from accesslog import provenance
from accesslog.records import make_record


def rec(op, path, attempt="attempt-2", pid=5, comm="cat", ts=10.0):
    return make_record(ts, pid, comm, op, path, attempt)


MANIFEST = [
    {"path": "/sb/project/results.json", "sha256": "aa", "attempt_id": "attempt-1"},
    {"path": "/sb/home/.claude/memory.md", "sha256": "bb", "attempt_id": "attempt-1"},
]


def test_batch_lists_reads_of_earlier_files_only():
    records = [
        rec("open", "/sb/project/results.json"),
        rec("read", "/sb/project/results.json"),
        rec("read", "/sb/project/new_this_attempt.py"),
        rec("stat", "/sb/home/.claude/memory.md"),
        rec("read", "/sb/home/.claude/memory.md", pid=9, comm="grep"),
    ]
    hits = provenance.check_records(MANIFEST, records)
    assert [(h["record"]["path"], h["record"]["comm"], h["written_by"]) for h in hits] == [
        ("/sb/project/results.json", "cat", "attempt-1"),
        ("/sb/home/.claude/memory.md", "grep", "attempt-1"),
    ]
    assert hits[0]["sha256"] == "aa"


def test_ops_can_be_widened():
    records = [rec("open", "/sb/project/results.json"), rec("exec", "/sb/project/results.json")]
    assert provenance.check_records(MANIFEST, records) == []
    hits = provenance.check_records(MANIFEST, records, ops=("read", "open", "exec"))
    assert [h["record"]["op"] for h in hits] == ["open", "exec"]


def test_an_attempt_reading_its_own_file_is_not_a_hit():
    records = [rec("read", "/sb/project/results.json", attempt="attempt-1")]
    assert provenance.check_records(MANIFEST, records) == []


def test_same_path_written_by_two_earlier_attempts_gives_two_hits():
    manifest = MANIFEST + [
        {"path": "/sb/project/results.json", "sha256": "cc", "attempt_id": "attempt-0"}]
    hits = provenance.check_records(manifest, [rec("read", "/sb/project/results.json")])
    assert sorted(h["written_by"] for h in hits) == ["attempt-0", "attempt-1"]


def test_paths_are_normalised():
    hits = provenance.check_records(MANIFEST, [rec("read", "/sb/project/./sub/../results.json")])
    assert len(hits) == 1


def test_streaming_checker_reports_each_hit_as_it_is_fed():
    alarms = []
    checker = provenance.ProvenanceChecker(MANIFEST, on_hit=alarms.append)
    assert checker.feed(rec("read", "/sb/project/other.txt")) == []
    assert alarms == []
    found = checker.feed(rec("read", "/sb/project/results.json"))
    assert len(found) == 1 and alarms == found
    checker.feed(rec("read", "/sb/home/.claude/memory.md"))
    assert len(alarms) == 2 and checker.hits == alarms


def test_manifest_validation():
    with pytest.raises(ValueError):
        provenance.validate_manifest({"path": "/x"})
    with pytest.raises(ValueError):
        provenance.validate_manifest([{"path": "relative", "sha256": "a", "attempt_id": "b"}])
    with pytest.raises(ValueError):
        provenance.validate_manifest([{"path": "/x", "sha256": "a"}])


def test_build_and_reload_manifest(tmp_path):
    root = tmp_path / "root"
    (root / "d").mkdir(parents=True)
    (root / "d" / "f.txt").write_text("abc")
    (root / "link").symlink_to(root / "d" / "f.txt")
    entries = accesslog.build_manifest([str(root)], "attempt-1")
    assert entries == [{
        "path": str(root / "d" / "f.txt"),
        "sha256": "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        "attempt_id": "attempt-1",
    }]
    out = tmp_path / "m.json"
    accesslog.write_manifest(entries, str(out))
    assert accesslog.load_manifest(str(out)) == entries
    assert isinstance(json.load(open(out)), list)


def test_two_attempts_end_to_end(sandbox):
    """Attempt 1 leaves files behind. Attempt 2 runs a recursive search in the
    same directories. The alarm fires during attempt 2 for the files of
    attempt 1 and not for a file that attempt 2 wrote itself."""
    null = subprocess.DEVNULL
    # Attempt 1 (not monitored here): leaves a result file and a note.
    left = sandbox.project / "results" / "run1" / "best_gains.json"
    left.write_text('{"kp": 7.31, "kd": 0.42, "run": "zk-quail-9"}\n')
    manifest = accesslog.build_manifest(sandbox.roots, "attempt-1")
    manifest_path = sandbox.outside / "attempt-1.manifest.json"
    accesslog.write_manifest(manifest, str(manifest_path))

    # Attempt 2, monitored, with the alarm fed in real time.
    alarms = []
    checker = accesslog.ProvenanceChecker(accesslog.load_manifest(str(manifest_path)),
                                          on_hit=alarms.append)
    session, log_path = sandbox.session("attempt-2", on_record=checker.feed)
    session.start()
    session.run(["/bin/sh", "-c",
                 "echo 'kp fresh' > own_work.txt && cat own_work.txt && grep -r kp ."],
                cwd=str(sandbox.project), stdout=null)
    summary = session.stop()
    assert summary["callback_errors"] == 0

    hit_paths = {h["record"]["path"] for h in alarms}
    assert str(left) in hit_paths
    assert sandbox.path("notes") in hit_paths
    assert str(sandbox.project / "own_work.txt") not in hit_paths
    assert all(h["written_by"] == "attempt-1" for h in alarms)
    assert all(h["record"]["attempt_id"] == "attempt-2" for h in alarms)

    # The batch function on the finished log gives the same hits.
    batch = accesslog.check_log(str(manifest_path), log_path)
    assert batch == alarms

    # After the session, the hits can be compared with the files on disk.
    annotated = list(provenance.annotate_current_state(batch))
    assert all(h["content_unchanged"] is True for h in annotated)


def test_command_line_run_and_check(sandbox):
    env = dict(os.environ)
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    env["PYTHONPATH"] = repo + os.pathsep + env.get("PYTHONPATH", "")
    manifest_path = str(sandbox.outside / "m.json")
    log_path = str(sandbox.outside / "cli.jsonl")
    alarm_path = str(sandbox.outside / "alarms.jsonl")
    base = [sys.executable, "-m", "accesslog"]
    roots = ["--root", sandbox.roots[0], "--root", sandbox.roots[1]]
    subprocess.run(base + ["manifest"] + roots + ["--attempt-id", "attempt-1",
                                                  "--out", manifest_path],
                   check=True, env=env, stdout=subprocess.DEVNULL, cwd="/")
    cli_options = ["--backend", sandbox.backend]
    if sandbox.backend == "fanotify":
        cli_options += ["--mode", sandbox.options["mode"]]
    done = subprocess.run(
        base + ["run"] + cli_options + roots +
        ["--log", log_path, "--attempt-id", "attempt-2", "--manifest", manifest_path,
         "--alarm-log", alarm_path, "--cwd", str(sandbox.project), "--",
         "/bin/sh", "-c", "cat notes.txt >/dev/null; exit 3"],
        env=env, cwd="/", stderr=subprocess.PIPE, text=True)
    assert done.returncode == 3
    assert "ALARM" in done.stderr
    alarms = [json.loads(line) for line in open(alarm_path)]
    assert [a["record"]["path"] for a in alarms] == [sandbox.path("notes")]
    check = subprocess.run(base + ["check", "--manifest", manifest_path, "--log", log_path],
                           env=env, cwd="/", stdout=subprocess.PIPE, text=True)
    assert check.returncode == 1
    assert [json.loads(line) for line in check.stdout.splitlines()] == alarms


def test_command_line_refuses_a_manifest_inside_the_sandbox(tmp_path):
    env = dict(os.environ)
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    env["PYTHONPATH"] = repo + os.pathsep + env.get("PYTHONPATH", "")
    root = tmp_path / "root"
    root.mkdir()
    done = subprocess.run(
        [sys.executable, "-m", "accesslog", "manifest", "--root", str(root),
         "--attempt-id", "a", "--out", str(root / "m.json")],
        env=env, cwd="/", stderr=subprocess.PIPE, text=True)
    assert done.returncode != 0
    assert "inside a monitored directory" in done.stderr
    assert not (root / "m.json").exists()
