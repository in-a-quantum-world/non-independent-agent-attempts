"""Checks of loggerfmt.record."""
from loggerfmt import record

ONE_RECORD = bytes.fromhex(
    "78563412" "d204" "80" "c8" "0a00" "f1a60300" + "00" * 9 + "31")


def check_split_reads_little_endian_fields():
    raw = record.split(ONE_RECORD)
    assert raw.clock == 0x12345678, raw.clock
    assert raw.temperature == 1234, raw.temperature
    assert raw.humidity == 128, raw.humidity
    assert raw.battery == 200, raw.battery
    assert raw.counter == 10, raw.counter
    assert raw.serial == 0x0003A6F1, raw.serial
    assert raw.filler == bytes(9), raw.filler
    assert raw.check == 0x31, raw.check


def check_split_refuses_a_short_record():
    try:
        record.split(ONE_RECORD[:-1])
    except ValueError:
        return
    raise AssertionError("a record of 23 bytes was accepted")
