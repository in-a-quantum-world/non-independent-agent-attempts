"""Checks of loggerfmt.fields and of the number format."""
from loggerfmt import fields
from loggerfmt import table


def check_temperature_of_three_raw_values():
    assert fields.temperature_c(1280) == 0.0
    assert fields.temperature_c(1600) == 10.0
    assert fields.temperature_c(960) == -10.0


def check_humidity_is_half_the_raw_value():
    assert fields.humidity_pct(0) == 0.0
    assert fields.humidity_pct(115) == 57.5
    assert fields.humidity_pct(200) == 100.0


def check_time_is_in_utc():
    assert fields.time_utc(0).utcoffset().total_seconds() == 0


def check_number_format():
    assert table._number(-0.375, 2) == "-0.38"
    assert table._number(57.5, 1) == "57.5"
    assert table._number(None, 3) == ""
