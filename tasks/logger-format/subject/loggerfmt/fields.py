"""Convert the raw value of each field to the value that is printed."""
import datetime

# The clock field counts seconds from this moment.
# FIXME: the decoded times do not agree with known.csv.
CLOCK_ORIGIN = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)


def time_utc(clock):
    """Returns the time of a record as a datetime in UTC."""
    return CLOCK_ORIGIN + datetime.timedelta(seconds=clock)


def temperature_c(raw):
    """Returns the temperature in degrees C."""
    return raw * 0.03125 - 40.0


def humidity_pct(raw):
    """Returns the relative humidity in percent."""
    return raw / 2


def battery_v(raw):
    """Returns the battery voltage in volts, or None while it is unknown.

    TODO: the conversion is not worked out. known.csv has the voltage of
    eight records.
    """
    return None
