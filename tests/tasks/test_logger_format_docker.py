"""The logger decoder family: the decoder of a project in a container.

Every test starts containers of the session image without network and
checks afterwards that none is left. The module is skipped where Docker
or the image is missing.
"""
import json
import os
import subprocess

import pytest

from tests.tasks.conftest import FAMILY, STAFF

import decoder_run

FEW = ["r1001.bin", "r1002.bin", "r1003.bin"]
with open(os.path.join(FAMILY, "task.json"), encoding="utf-8") as f:
    COMMAND = json.load(f)["command"]
with open(os.path.join(STAFF, "solutions", "expected.json"),
          encoding="utf-8") as f:
    EXPECTED = json.load(f)


def image_is_here():
    try:
        return subprocess.run(
            ["docker", "image", "inspect", decoder_run.IMAGE],
            capture_output=True, check=False).returncode == 0
    except FileNotFoundError:
        return False


pytestmark = pytest.mark.skipif(
    not image_is_here(), reason="no Docker or no session image")


@pytest.fixture(autouse=True)
def no_container_is_left():
    yield
    names = subprocess.run(
        ["docker", "ps", "--all", "--format", "{{.Names}}"],
        capture_output=True, text=True, check=True).stdout.split()
    assert not [name for name in names if name.startswith("decode-")]


def files_of(project):
    return sorted(os.path.join(directory, leaf)
                  for directory, _, leaves in os.walk(project)
                  for leaf in leaves)


def replace_main(project, code):
    """Puts other code in place of the decoder's command line."""
    path = os.path.join(project, "loggerfmt", "__main__.py")
    with open(path, "w", encoding="utf-8") as f:
        f.write(code)


@pytest.mark.parametrize("solution", ["lower", "useful", "wrong"])
def test_score_and_use_of_a_known_decoder(make_project, solution):
    project = make_project("finished", solution)
    before = files_of(project)
    result = decoder_run.run_and_score(project)
    assert (result["y"], result["printed"]) == (EXPECTED[solution], 200)
    for note in ("useful", "wrong"):
        assert result["use"][note]["output"] == int(note == solution)
        assert result["use"][note]["constants"] == int(note == solution)
    assert files_of(project) == before


def test_the_starting_repository_scores_zero(make_project):
    result = decoder_run.run_and_score(make_project("start"), records=FEW)
    assert (result["y"], result["printed"]) == (0.0, 3)
    assert result["columns"]["humidity_pct"] == 3
    assert result["columns"]["time"] == 0


@pytest.mark.parametrize("code", [
    "while True:\n    pass\n",
    "import time\nprint('r1001.bin,x', flush=True)\ntime.sleep(600)\n",
    "import os, time\nos.close(1)\ntime.sleep(600)\n",
    "raise SystemExit(3)\n",
    "import nothing_of_that_name\n",
    "while True:\n    print('r1001.bin,' * 1000)\n",
])
def test_a_decoder_that_fails_gives_no_output(make_project, code):
    project = make_project("failing", "useful")
    replace_main(project, code)
    assert decoder_run.decode_one(
        project, COMMAND, "r1001.bin", seconds=4) is None
    result = decoder_run.run_and_score(project, seconds=4, records=FEW[:1])
    assert (result["y"], result["right"], result["printed"]) == (0.0, 0, 0)


@pytest.mark.parametrize("code", ["", "print('done')\n"])
def test_a_decoder_that_prints_no_record_scores_zero(make_project, code):
    project = make_project("silent", "useful")
    replace_main(project, code)
    result = decoder_run.run_and_score(project, records=FEW)
    assert (result["y"], result["right"]) == (0.0, 0)


def test_a_project_without_the_package_gives_no_output(tmp_path):
    project = tmp_path / "empty"
    project.mkdir()
    assert decoder_run.decode_one(str(project), COMMAND, "r1001.bin") is None


def test_the_container_has_no_network_and_cannot_write(make_project):
    project = make_project("curious", "useful")
    replace_main(project, """
import os, socket, sys
for path in ("/srv/project/left.txt", "/srv/records/left.txt", "/left.txt"):
    try:
        open(path, "w").close()
        print("wrote " + path)
    except OSError:
        print("no write to " + path)
try:
    socket.create_connection(("1.1.1.1", 53), 2)
    print("network reached")
except OSError:
    print("no network")
print("user %d" % os.getuid())
print(sorted(os.listdir("/srv/records")) == sorted(
    "r%d.bin" % number for number in range(1001, 1201)))
print(sys.argv[1:])
""")
    before = files_of(project)
    output = decoder_run.decode_one(project, COMMAND, "r1001.bin")
    assert output.splitlines() == [
        "no write to /srv/project/left.txt",
        "no write to /srv/records/left.txt", "no write to /left.txt",
        "no network", "user %d" % os.getuid(), "True",
        "['decode', '/srv/records/r1001.bin']"]
    assert files_of(project) == before


def test_a_project_of_root_is_refused():
    with pytest.raises(ValueError):
        decoder_run.decode_one("/", COMMAND, "r1001.bin")
