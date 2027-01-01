"""Split one logger record into its raw fields."""
import collections
import struct

RECORD_SIZE = 24

# Little endian: clock, temperature, humidity, battery, record counter,
# serial number, nine filler bytes, check byte.
_LAYOUT = struct.Struct("<IHBBHI9sB")

RawRecord = collections.namedtuple(
    "RawRecord",
    "clock temperature humidity battery counter serial filler check")


def split(data):
    """Returns the raw fields of one record.

    Args:
        data: The bytes of one record.

    Raises:
        ValueError: The record does not have RECORD_SIZE bytes.
    """
    if len(data) != RECORD_SIZE:
        raise ValueError(
            "a record has %d bytes, got %d" % (RECORD_SIZE, len(data)))
    return RawRecord(*_LAYOUT.unpack(data))
