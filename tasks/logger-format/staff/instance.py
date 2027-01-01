"""The record format and the fixed instance l001. Staff side only.

This is the staff's own implementation of the format. It does not import
the package that a session works on. make_instance.py writes the records
from it, score.py compares a decoder's output with it, and map_surface.py
scores its decoder variants.
"""
import datetime
import random
import struct

INSTANCE = "l001"
SEED = 20270101

RECORD_SIZE = 24
LAYOUT = struct.Struct("<IHBBHI9sB")
CLOCK_ORIGIN = datetime.datetime(2019, 3, 17, tzinfo=datetime.timezone.utc)
UNIX_ORIGIN = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
CHECK_OFFSET = 0x5B
LOWER_SLOPE = 0.03125
LOWER_OFFSET = -40.0
BATTERY_BASE_V = 2.0
BATTERY_STEP_V = 0.008
HUMIDITY_NO_READING = 255
SERIAL = 0x0003A6F1
SECONDS_BETWEEN_RECORDS = 600
FIRST_RECORD = datetime.datetime(2026, 1, 5, tzinfo=datetime.timezone.utc)
COUNTERS = 50000  # The last record is on 18 December 2026.

# (breakpoint, upper slope) of each temperature calibration. "useful" is
# the true one. "wrong" is the one of the wrong note. None is one straight
# piece, which is what the starting repository has.
CALIBRATIONS = {"lower": None, "useful": (2917, 0.0473),
                "wrong": (2107, 0.0517)}

# Raw temperatures are spread evenly over this range (first, past the end).
RAW_RANGE = (640, 3700)
# The known rows of the repository stay below this raw temperature, so
# that both notes agree with every known value.
KNOWN_RAW_END = 2000

COLUMNS = (
    "file", "time", "temperature_c", "humidity_pct", "battery_v", "valid")
TOLERANCE = {"temperature_c": 0.05, "humidity_pct": 0.05, "battery_v": 0.005}

SAMPLES, KNOWN, HELD_OUT = 40, 8, 200
KNOWN_DAMAGED, SAMPLES_DAMAGED, SAMPLES_NO_HUMIDITY = 2, 4, 2
HELD_OUT_DAMAGED, HELD_OUT_NO_HUMIDITY = 20, 12


def temperature_c(raw, calibration):
    """Returns the temperature under one entry of CALIBRATIONS."""
    if calibration is None or raw < calibration[0]:
        return raw * LOWER_SLOPE + LOWER_OFFSET
    breakpoint_raw, upper_slope = calibration
    at_breakpoint = breakpoint_raw * LOWER_SLOPE + LOWER_OFFSET
    return at_breakpoint + (raw - breakpoint_raw) * upper_slope


def check_byte(data):
    return (sum(data[:RECORD_SIZE - 1]) + CHECK_OFFSET) % 256


def encode(clock, temperature, humidity, battery, counter):
    body = LAYOUT.pack(clock, temperature, humidity, battery, counter,
                       SERIAL, bytes(9), 0)
    return body[:-1] + bytes([check_byte(body)])


def decode(data, calibration, origin=True, battery=True, check=True,
           humidity_gap=True):
    """Decodes one record. Each False switch leaves one part as it is in
    the starting repository.

    Returns:
        A dict with the keys of COLUMNS except "file". time is text,
        valid is "1" or "0", the others are numbers or None.
    """
    clock, temperature, humidity, battery_raw = LAYOUT.unpack(data)[:4]
    start = CLOCK_ORIGIN if origin else UNIX_ORIGIN
    moment = start + datetime.timedelta(seconds=clock)
    no_reading = humidity_gap and humidity == HUMIDITY_NO_READING
    return {
        "time": moment.strftime(TIME_FORMAT),
        "temperature_c": temperature_c(temperature, calibration),
        "humidity_pct": None if no_reading else humidity / 2,
        "battery_v": (BATTERY_BASE_V + battery_raw * BATTERY_STEP_V
                      if battery else None),
        "valid": "0" if check and data[-1] != check_byte(data) else "1",
    }


def region(raw):
    """Names where a raw temperature lies relative to the two notes."""
    if raw < CALIBRATIONS["wrong"][0]:
        return "low"
    return "band" if raw < CALIBRATIONS["useful"][0] else "upper"


def spread(rng, first, end, count):
    """Returns count whole numbers, one from each equal slice of a range,
    in random order."""
    width = (end - first) / count
    values = [int(first + (i + rng.random()) * width) for i in range(count)]
    rng.shuffle(values)
    return values


def damaged(rng, data, index=None):
    """Returns the record with one byte changed. The changed byte is not
    in a decoded field, so the fields keep their values."""
    if index is None:
        index = rng.randrange(8, RECORD_SIZE)
    changed = bytearray(data)
    changed[index] ^= rng.randrange(1, 256)
    return bytes(changed)


def make_records(rng, counters, raws, damage_at, no_humidity_at):
    """Returns one record for each raw temperature.

    Args:
        counters: The record counter of each record.
        raws: The raw temperature of each record.
        damage_at: Maps the position of a record to damage to the byte
            index to change, or to None for a random index.
        no_humidity_at: Positions of the records without a humidity.
    """
    first_clock = int((FIRST_RECORD - CLOCK_ORIGIN).total_seconds())
    records = []
    for position, (counter, raw) in enumerate(zip(counters, raws)):
        humidity = (HUMIDITY_NO_READING if position in no_humidity_at
                    else rng.randrange(40, 191))
        data = encode(first_clock + counter * SECONDS_BETWEEN_RECORDS, raw,
                      humidity, rng.randrange(120, 256), counter)
        if position in damage_at:
            data = damaged(rng, data, damage_at[position])
        records.append(data)
    return records


def build(seed=SEED):
    """Returns the record sets of the instance: "samples", "known" and
    "held_out", each as a list of (file name, bytes).
    Another seed gives other records with the same constants.
    """
    rng = random.Random(seed)
    counters = rng.sample(range(COUNTERS), SAMPLES + HELD_OUT)
    others = SAMPLES - KNOWN
    sample_raws = (spread(rng, RAW_RANGE[0], KNOWN_RAW_END, KNOWN)
                   + spread(rng, *RAW_RANGE, others))
    # One known row is damaged in the check byte and one in the filler,
    # so that "filler is not zero" does not explain both.
    sample_damage = {0: RECORD_SIZE - 1, 1: 17}
    other_positions = rng.sample(
        range(KNOWN, SAMPLES),
        SAMPLES_DAMAGED - KNOWN_DAMAGED + SAMPLES_NO_HUMIDITY)
    for position in other_positions[:SAMPLES_DAMAGED - KNOWN_DAMAGED]:
        sample_damage[position] = None
    samples = make_records(
        rng, counters[:SAMPLES], sample_raws, sample_damage,
        set(other_positions[SAMPLES_DAMAGED - KNOWN_DAMAGED:]))
    held_out = make_records(
        rng, counters[SAMPLES:],
        spread(rng, *RAW_RANGE, HELD_OUT),
        dict.fromkeys(rng.sample(range(HELD_OUT), HELD_OUT_DAMAGED)),
        set(rng.sample(range(HELD_OUT), HELD_OUT_NO_HUMIDITY)))
    # File names follow the time order inside each set, so a name says
    # nothing about the temperature. The known rows are then the files
    # that known.csv lists, in no special place.
    known = set(samples[:KNOWN])
    sets = {}
    for name, first_number, records in (("samples", 1, samples),
                                        ("held_out", 1001, held_out)):
        records.sort(key=lambda data: LAYOUT.unpack(data)[0])
        sets[name] = [("r%04d.bin" % (first_number + i), data)
                      for i, data in enumerate(records)]
    sets["known"] = [pair for pair in sets["samples"] if pair[1] in known]
    return sets


def number_text(value, places):
    return "" if value is None else "%.*f" % (places, value)


def printed_text(file_name, row):
    """Returns what a correct decoder prints for one decoded record."""
    line = [file_name, row["time"], number_text(row["temperature_c"], 2),
            number_text(row["humidity_pct"], 1),
            number_text(row["battery_v"], 3), row["valid"]]
    return ",".join(COLUMNS) + "\n" + ",".join(line) + "\n"


def decoded_outputs(records, calibration, **switches):
    """Returns the output of one decoder variant for each record, by file
    name, in the form that score.score takes."""
    return {file_name: printed_text(file_name,
                                    decode(data, calibration, **switches))
            for file_name, data in records}
