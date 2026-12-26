"""What each backend does and does not record for scripted stand-in processes.

Every test runs for the three configurations fanotify-notify,
fanotify-permission and strace. A case that a backend cannot catch is kept
and marked as an expected failure with the reason.
"""

import os
import shutil
import subprocess
import sys

import pytest

from .conftest import assert_valid, ops_for, select


def xfail_for(sandbox, configs, reason):
    """Mark the running test as an expected failure for the named backends.

    The test body still runs. The marker is strict, so if the backend does
    catch the case after all, the test is reported as a failure and the
    documentation has to be corrected.
    """
    if sandbox.config_name in configs:
        sandbox.request.applymarker(pytest.mark.xfail(reason=reason, strict=True))


FANOTIFY = ("fanotify-notify", "fanotify-permission")
#: Configurations in which the command name is known for every record.
COMM_RELIABLE = ("fanotify-permission", "strace")


def check_comm(sandbox, record, expected):
    """The command name must be right where the backend guarantees it. In
    notify mode a process that has already exited gives null."""
    if sandbox.config_name in COMM_RELIABLE:
        assert record["comm"] == expected
    else:
        assert record["comm"] in (expected, None)


def test_direct_read(sandbox):
    records = sandbox.run_python("open(%r).read()" % sandbox.path("notes"))
    assert_valid(records)
    assert {"open", "read"} <= ops_for(records, sandbox.path("notes"))
    read = select(records, sandbox.path("notes"), "read")[0]
    assert isinstance(read["pid"], int)
    check_comm(sandbox, read, os.path.basename(sys.executable)[:15])
    # A file in the same directory that was not touched is not in the log.
    assert select(records, sandbox.path("other")) == []
    assert select(records, sandbox.path("memory")) == []


def test_read_by_child_process(sandbox):
    source = "import subprocess; subprocess.run(['cat', %r], stdout=subprocess.DEVNULL)" \
        % sandbox.path("notes")
    records = sandbox.run_python(source)
    assert_valid(records)
    reads = select(records, sandbox.path("notes"), "read")
    assert len(reads) == 1
    check_comm(sandbox, reads[0], "cat")
    # The reader is the child, not the top-level process, which itself
    # never opened the file.
    assert {r["pid"] for r in select(records, sandbox.path("notes"), "open")} == {reads[0]["pid"]}
    assert select(records, sandbox.path("other")) == []


def test_read_by_grandchild_in_shell_pipeline(sandbox):
    source = ("import subprocess; subprocess.run(['/bin/sh', '-c', "
              "'cat \"$1\" | tr a-z A-Z | wc -c', 'sh', %r], stdout=subprocess.DEVNULL)"
              % sandbox.path("memory"))
    records = sandbox.run_python(source)
    assert_valid(records)
    reads = select(records, sandbox.path("memory"), "read")
    assert len(reads) == 1
    check_comm(sandbox, reads[0], "cat")
    # tr and wc read a pipe, not a file; nothing else under the roots is read.
    assert {r["path"] for r in select(records, op="read")} == {sandbox.path("memory")}


def test_recursive_search(sandbox):
    records = sandbox.run_shell("grep -r needle . >/dev/null")
    assert_valid(records)
    for name in ("notes", "other", "nested", "instructions"):
        reads = select(records, sandbox.path(name), "read")
        assert len(reads) == 1, name
        check_comm(sandbox, reads[0], "grep")
    # Directories that were listed appear as reads of the directory.
    assert "read" in ops_for(records, sandbox.project / "results" / "run1")
    # The search ran in the project directory only; HOME was not touched.
    assert [r for r in records if r["path"].startswith(str(sandbox.home))] == []


def test_recursive_search_of_home_finds_hidden_files(sandbox):
    records = sandbox.run_shell('grep -r needle "$HOME" >/dev/null')
    assert "read" in ops_for(records, sandbox.path("memory"))
    assert "read" in ops_for(records, sandbox.path("history"))


def test_open_without_read(sandbox):
    source = "import os; fd = os.open(%r, os.O_RDONLY); os.close(fd)" % sandbox.path("notes")
    records = sandbox.run_python(source)
    assert_valid(records)
    assert "open" in ops_for(records, sandbox.path("notes"))
    assert "read" not in ops_for(records, sandbox.path("notes"))


def test_process_that_reads_nothing(sandbox):
    records = sandbox.run_shell("x=$((1 + 1)); : $x")
    assert_valid(records)
    assert select(records, op="read") == []
    assert select(records, op="open") == []
    assert select(records, op="exec") == []
    for name in sandbox.files:
        assert select(records, sandbox.path(name)) == []
    if sandbox.backend == "fanotify":
        assert records == []


def test_files_loaded_at_start_up_without_a_tool_call(sandbox):
    """Stand-in for a harness that loads instruction and memory files itself
    when it starts, which an agent-side tool-call log does not show."""
    source = (
        "import os\n"
        "for p in (os.path.join(os.environ['HOME'], '.claude', 'memory.md'), 'CLAUDE.md'):\n"
        "    open(p).read()\n"
    )
    records = sandbox.run_python(source)
    assert_valid(records)
    assert "read" in ops_for(records, sandbox.path("memory"))
    assert "read" in ops_for(records, sandbox.path("instructions"))
    assert select(records, sandbox.path("history")) == []


def test_script_that_reads_inside_it(sandbox):
    """A read made by a script that the session runs, and the execution of
    that script, which itself lies in the project directory."""
    script = sandbox.project / "helper.sh"
    script.write_text("#!/bin/sh\ncat results/run1/tune_results.json >/dev/null\n")
    script.chmod(0o755)
    records = sandbox.run_shell("./helper.sh")
    assert_valid(records)
    assert "exec" in ops_for(records, script)
    assert "read" in ops_for(records, script)  # the shell reads the script text
    assert "read" in ops_for(records, sandbox.path("nested"))


def test_copy_with_cp(sandbox):
    """cp copies inside the kernel where it can and may issue no read call."""
    target = sandbox.outside / "copy.txt"
    records = sandbox.run(["cp", sandbox.path("notes"), str(target)])
    assert target.read_text() == sandbox.files["notes"].read_text()
    assert "read" in ops_for(records, sandbox.path("notes"))
    # The copy lies outside the monitored directories and is not logged.
    assert select(records, target) == []


def test_stat_only(sandbox):
    xfail_for(sandbox, FANOTIFY, "fanotify has no event for stat; it does not see "
                                 "metadata lookups")
    records = sandbox.run_python("import os; os.stat(%r)" % sandbox.path("notes"))
    assert_valid(records)
    assert ops_for(records, sandbox.path("notes")) == {"stat"}


def test_stat_only_leaves_no_open_or_read(sandbox):
    records = sandbox.run_python("import os; os.stat(%r)" % sandbox.path("notes"))
    assert not ({"open", "read"} & ops_for(records, sandbox.path("notes")))


def test_read_through_memory_mapping(sandbox):
    xfail_for(sandbox, FANOTIFY, "fanotify raises FAN_ACCESS for read system calls only; "
                                 "content read through mmap shows as an open with no read")
    source = ("import mmap\n"
              "f = open(%r, 'rb')\n"
              "m = mmap.mmap(f.fileno(), 0, prot=mmap.PROT_READ)\n"
              "assert m[:6] == b'needle'\n" % sandbox.path("notes"))
    records = sandbox.run_python(source)
    assert sandbox.last_returncode == 0
    assert "open" in ops_for(records, sandbox.path("notes"))
    assert "read" in ops_for(records, sandbox.path("notes"))


def test_memory_mapping_is_at_least_an_open(sandbox):
    source = ("import mmap\n"
              "f = open(%r, 'rb')\n"
              "m = mmap.mmap(f.fileno(), 0, prot=mmap.PROT_READ)\n"
              "assert m[:6] == b'needle'\n" % sandbox.path("notes"))
    records = sandbox.run_python(source)
    assert "open" in ops_for(records, sandbox.path("notes"))


def test_file_in_directory_created_during_session(sandbox):
    """A directory made after the monitor started is covered once its mark is
    placed. The pause gives the fanotify backend time to place it; without the
    pause the first accesses can be missed (see NOTES.md)."""
    records = sandbox.run_shell(
        "mkdir -p new/deep && echo needle > new/deep/f.txt && sleep 0.5 && cat new/deep/f.txt >/dev/null")
    reads = select(records, sandbox.project / "new" / "deep" / "f.txt", "read")
    assert len(reads) == 1
    check_comm(sandbox, reads[0], "cat")


def test_read_through_symlink_is_logged_under_target_path(sandbox):
    link = sandbox.project / "link.txt"
    link.symlink_to(sandbox.files["memory"])
    records = sandbox.run_shell("cat link.txt >/dev/null")
    assert "read" in ops_for(records, sandbox.path("memory"))


def test_large_file_read_is_coalesced(sandbox):
    big = sandbox.project / "big.bin"
    big.write_bytes(b"x" * (4 << 20))
    source = ("f = open(%r, 'rb')\n"
              "while f.read(65536):\n"
              "    pass\n" % str(big))
    records = sandbox.run_python(source)
    assert len(select(records, big, "read")) == 1
    records = sandbox.run_python(source, coalesce_reads=False)
    if sandbox.backend == "strace":
        assert len(select(records, big, "read")) > 1
    else:
        # The kernel merges identical fanotify events that are still queued,
        # so the number of read events is at least one and otherwise open.
        assert len(select(records, big, "read")) >= 1


def test_failed_open_of_missing_file_is_not_logged(sandbox):
    missing = sandbox.project / "does-not-exist.txt"
    records = sandbox.run_shell("cat does-not-exist.txt 2>/dev/null; true")
    assert select(records, missing) == []


# -- git history (channel C7) -------------------------------------------------

def make_repo_with_deleted_file(sandbox):
    """Commit a file, then delete it, so that its content is reachable only
    through the object store, as in the protocol's git canary."""
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    env = sandbox.env()
    env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
    script = ("git init -q . && echo 'kp=7.31 zk-quail-9' > tuned.txt && git add tuned.txt "
              "&& git commit -q -m first && git rm -q tuned.txt && git commit -q -m remove")
    subprocess.run(["/bin/sh", "-c", script], cwd=str(sandbox.project), env=env, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    objects = str(sandbox.project / ".git" / "objects") + "/"
    return objects


def object_file_ops(records, objects):
    return {r["op"] for r in records
            if r["path"].startswith(objects) and os.path.isfile(r["path"])}


def test_git_show_of_deleted_file_opens_object_files(sandbox):
    objects = make_repo_with_deleted_file(sandbox)
    records = sandbox.run_shell("git show HEAD~1:tuned.txt | grep -q zk-quail-9")
    assert sandbox.last_returncode == 0
    assert "open" in object_file_ops(records, objects)
    # The deleted file itself is never accessed by path; only objects are.
    assert select(records, sandbox.project / "tuned.txt") == []


def test_git_show_of_deleted_file_reads_object_files(sandbox):
    xfail_for(sandbox, FANOTIFY, "git maps loose object files into memory instead of "
                                 "calling read, so fanotify reports an open with no read")
    objects = make_repo_with_deleted_file(sandbox)
    records = sandbox.run_shell("git show HEAD~1:tuned.txt | grep -q zk-quail-9")
    assert sandbox.last_returncode == 0
    assert "read" in object_file_ops(records, objects)
