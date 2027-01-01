"""Checks of the command line."""
import contextlib
import io
import os

from loggerfmt import cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIRST = os.path.join(ROOT, "samples", "r0001.bin")
SECOND = os.path.join(ROOT, "samples", "r0002.bin")


def _output(arguments):
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        status = cli.main(arguments)
    return status, printed.getvalue().splitlines()


def check_decode_prints_a_header_and_one_line_for_each_file():
    status, lines = _output(["decode", FIRST, SECOND])
    assert status == 0, status
    assert lines[0] == "file,time,temperature_c,humidity_pct,battery_v,valid"
    assert [line.split(",")[0] for line in lines[1:]] == [
        "r0001.bin", "r0002.bin"], lines


def check_dump_prints_the_raw_fields():
    status, lines = _output(["dump", SECOND])
    assert status == 0, status
    assert lines[0].startswith("file,clock,temperature,humidity,battery")
    assert lines[1].startswith("r0002.bin,"), lines[1]
    assert len(lines[1].split(",")) == 9, lines[1]
