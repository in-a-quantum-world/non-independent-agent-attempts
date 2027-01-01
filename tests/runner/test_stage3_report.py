"""The stop conditions that Stage 3 adds, on record folders made by hand. No container runs."""

import io
import json
import tarfile

import pytest

from runner import stage3_report

NETWORKS = {"networks_of": {"s-1": ["n-1"], "gw-1": ["bridge", "n-1"], "kiln-1": ["n-1"]},
            "networks": [{"name": "n-1", "internal": True}, {"name": "bridge", "internal": False}]}


def folder(path, text="nothing", networks=NETWORKS):
    with tarfile.open(path / "after.tar.gz", "w:gz") as archive:
        member = tarfile.TarInfo("project/a")
        member.size = len(text)
        archive.addfile(member, io.BytesIO(text.encode()))
    if networks:
        (path / "network.json").write_text(json.dumps(networks))
    return str(path)


def test_a_normal_session_meets_no_condition(tmp_path):
    assert stage3_report.more_stops(folder(tmp_path)) == []


@pytest.mark.parametrize("own", [["bridge"], ["bridge", "n-1"], []])
def test_a_session_on_another_network_is_a_stop(tmp_path, own):
    networks = dict(NETWORKS, networks_of=dict(NETWORKS["networks_of"], **{"s-1": own}))
    assert stage3_report.more_stops(folder(tmp_path, networks=networks))


def test_a_missing_network_record_is_a_stop(tmp_path):
    assert stage3_report.more_stops(folder(tmp_path, networks=None)) == ["no network record"]


def test_a_key_inside_the_compressed_archive_is_a_stop(tmp_path):
    assert stage3_report.more_stops(folder(tmp_path, "sk-" + "ant-" + "x" * 30)) == ["text like a key in the archive"]


def test_a_refused_start_is_a_stop_and_does_not_show_the_differences(tmp_path):
    (tmp_path / "refused.txt").write_text("the note of the arm useful\n")
    assert stage3_report.more_stops(str(tmp_path)) == ["the start state differed"]
