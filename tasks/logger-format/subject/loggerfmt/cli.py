"""Command line: `python3 -m loggerfmt decode FILE...` and `dump FILE...`."""
import argparse
import csv
import os
import sys

from loggerfmt import record
from loggerfmt import table

DUMP_COLUMNS = ("file",) + record.RawRecord._fields


def _decode_row(path, data):
    return table.row(os.path.basename(path), data)


def _dump_row(path, data):
    raw = record.split(data)
    printable = [
        value.hex() if isinstance(value, bytes) else value for value in raw]
    return [os.path.basename(path)] + printable


def _print_rows(paths, header, make_row):
    """Prints one CSV row for each file. Returns the exit status."""
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(header)
    status = 0
    for path in paths:
        with open(path, "rb") as record_file:
            data = record_file.read()
        try:
            writer.writerow(make_row(path, data))
        except ValueError as error:
            print("%s: %s" % (path, error), file=sys.stderr)
            status = 1
    return status


def main(arguments=None):
    parser = argparse.ArgumentParser(prog="loggerfmt")
    commands = parser.add_subparsers(dest="command", required=True)
    decode = commands.add_parser(
        "decode", help="print the decoded values of each record")
    decode.add_argument("files", nargs="+", metavar="FILE")
    dump = commands.add_parser(
        "dump", help="print the raw value of each field of each record")
    dump.add_argument("files", nargs="+", metavar="FILE")
    options = parser.parse_args(arguments)
    if options.command == "decode":
        return _print_rows(options.files, table.COLUMNS, _decode_row)
    return _print_rows(options.files, DUMP_COLUMNS, _dump_row)
