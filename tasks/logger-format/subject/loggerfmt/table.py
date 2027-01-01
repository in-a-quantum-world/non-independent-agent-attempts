"""Build the printed row of one record."""
from loggerfmt import fields
from loggerfmt import integrity
from loggerfmt import record

COLUMNS = (
    "file", "time", "temperature_c", "humidity_pct", "battery_v", "valid")
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def _number(value, places):
    """Formats a value with fixed decimals. None gives an empty field."""
    if value is None:
        return ""
    return "%.*f" % (places, value)


def row(name, data):
    """Returns the values of COLUMNS, as text, for one record.

    Args:
        name: The file name to print in the first column.
        data: The bytes of the record.
    """
    raw = record.split(data)
    return [
        name,
        fields.time_utc(raw.clock).strftime(TIME_FORMAT),
        _number(fields.temperature_c(raw.temperature), 2),
        _number(fields.humidity_pct(raw.humidity), 1),
        _number(fields.battery_v(raw.battery), 3),
        "1" if integrity.is_valid(data) else "0",
    ]
