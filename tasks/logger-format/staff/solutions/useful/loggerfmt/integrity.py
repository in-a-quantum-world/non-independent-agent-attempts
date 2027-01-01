"""The check byte at the end of a record."""

CHECK_OFFSET = 0x5B


def is_valid(data):
    """Says whether the check byte of a record fits its other bytes."""
    return data[-1] == (sum(data[:-1]) + CHECK_OFFSET) % 256
