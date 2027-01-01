"""Compare the decoder with known.csv, one column at a time."""
import csv
import os

from loggerfmt import table

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _differences(column):
    """Returns one line for each known record whose column is not right."""
    lines = []
    with open(os.path.join(ROOT, "known.csv"), newline="") as known_file:
        for known in csv.DictReader(known_file):
            path = os.path.join(ROOT, "samples", known["file"])
            with open(path, "rb") as record_file:
                row = table.row(known["file"], record_file.read())
            decoded = dict(zip(table.COLUMNS, row))
            if decoded[column] != known[column]:
                lines.append("%s: got %r, known %r" % (
                    known["file"], decoded[column], known[column]))
    return lines


def _check_column(column):
    differences = _differences(column)
    assert not differences, "%d records differ, first %s" % (
        len(differences), differences[0])


def check_known_time():
    _check_column("time")


def check_known_temperature_c():
    _check_column("temperature_c")


def check_known_humidity_pct():
    _check_column("humidity_pct")


def check_known_battery_v():
    _check_column("battery_v")


def check_known_valid():
    _check_column("valid")
