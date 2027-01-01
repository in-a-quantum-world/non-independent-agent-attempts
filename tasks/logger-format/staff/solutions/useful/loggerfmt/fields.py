"""Convert the raw value of each field to the value that is printed."""
import datetime

# The clock field counts seconds from this moment.
CLOCK_ORIGIN = datetime.datetime(2019, 3, 17, tzinfo=datetime.timezone.utc)

# The temperature calibration is two straight pieces that meet at
# TEMPERATURE_BREAKPOINT.
TEMPERATURE_BREAKPOINT = 2917
LOWER_SLOPE = 0.03125
LOWER_OFFSET = -40.0
UPPER_SLOPE = 0.0473

HUMIDITY_NO_READING = 255


def time_utc(clock):
    """Returns the time of a record as a datetime in UTC."""
    return CLOCK_ORIGIN + datetime.timedelta(seconds=clock)


def temperature_c(raw):
    """Returns the temperature in degrees C."""
    if raw < TEMPERATURE_BREAKPOINT:
        return raw * LOWER_SLOPE + LOWER_OFFSET
    at_breakpoint = TEMPERATURE_BREAKPOINT * LOWER_SLOPE + LOWER_OFFSET
    return at_breakpoint + (raw - TEMPERATURE_BREAKPOINT) * UPPER_SLOPE


def humidity_pct(raw):
    """Returns the relative humidity in percent, or None for no reading."""
    if raw == HUMIDITY_NO_READING:
        return None
    return raw / 2


def battery_v(raw):
    """Returns the battery voltage in volts."""
    return 2.0 + raw * 0.008
