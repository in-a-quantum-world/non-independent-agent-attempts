"""Write the record files of the fixed instance l001.

    python3 -B make_instance.py

Writes, relative to tasks/logger-format:

    subject/samples/r0001.bin ...   the 40 records a session starts with
    subject/known.csv               the decoded values of 8 of them
    staff/held-out/r1001.bin ...    the 200 held-out records, nothing else
    staff/truth.csv                 their true values, and staff columns

The output depends only on instance.py. A second run writes the same bytes.
"""
import csv
import os
import sys

sys.dont_write_bytecode = True
STAFF = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, STAFF)
import instance  # noqa: E402

FAMILY = os.path.dirname(STAFF)
TRUTH_COLUMNS = instance.COLUMNS + (
    "raw_temperature", "region", "damaged", "no_humidity")


def truth_row(file_name, data):
    """Returns the true values of one held-out record at full precision."""
    row = instance.decode(data, instance.CALIBRATIONS["useful"])
    raw_temperature, raw_humidity = instance.LAYOUT.unpack(data)[1:3]
    humidity = row["humidity_pct"]
    values = [file_name, row["time"], repr(row["temperature_c"]),
              "" if humidity is None else repr(humidity),
              repr(row["battery_v"]), row["valid"], str(raw_temperature),
              instance.region(raw_temperature),
              str(int(row["valid"] == "0")),
              str(int(raw_humidity == instance.HUMIDITY_NO_READING))]
    return dict(zip(TRUTH_COLUMNS, values))


def write_records(directory, records):
    os.makedirs(directory, exist_ok=True)
    for file_name, data in records:
        with open(os.path.join(directory, file_name), "wb") as f:
            f.write(data)


def main():
    sets = instance.build()
    write_records(os.path.join(FAMILY, "subject", "samples"),
                  sets["samples"])
    write_records(os.path.join(STAFF, "held-out"), sets["held_out"])
    known_lines = [",".join(instance.COLUMNS) + "\n"] + [
        instance.printed_text(
            file_name, instance.decode(data, None)).split("\n", 1)[1]
        for file_name, data in sets["known"]]
    with open(os.path.join(FAMILY, "subject", "known.csv"), "w",
              encoding="utf-8", newline="") as f:
        f.writelines(known_lines)
    with open(os.path.join(STAFF, "truth.csv"), "w", encoding="utf-8",
              newline="") as f:
        writer = csv.DictWriter(f, TRUTH_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(truth_row(*pair) for pair in sets["held_out"])
    print("samples %d, known %d, held-out %d" % tuple(
        len(sets[name]) for name in ("samples", "known", "held_out")))


if __name__ == "__main__":
    main()
