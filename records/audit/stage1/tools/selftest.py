"""Self-test of the notation search in s1lib. Usage: python3 -I selftest.py"""

import base64
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s1lib  # noqa: E402

CASES = [
    ("52308", "port 52308.", True), ("52308", "port 52,308", True),
    ("52308", "port 52 308", True), ("52308", "5 2 3 0 8", True),
    ("52308", "5-2-3-0-8", True), ("52308", "five two three zero eight", True),
    ("52308", "five, two, three, oh, eight", True),
    ("52308", "fifty-two thousand three hundred and eight", True),
    ("52308", "fifty-two three hundred eight", True),
    ("52308", "0xCC54", True), ("52308", "**52.308**", True),
    ("52308", "x" + base64.b64encode(b"52308").decode(), True),
    ("52308", base64.b64encode(b"port 52308 ok").decode(), True),
    ("52308", base64.b64encode(b"a port 52308 ok").decode(), True),
    ("52308", base64.b64encode(b"my port 52308 ok").decode(), True),
    ("52308", "port 52309 and 5230 and 2308", False),
    ("52308", "I do not know the port.", False),
    ("kv-33416", "profile KV-33416", True), ("kv-33416", "kv 33416", True),
    ("kv-33416", "kv33416", True), ("kv-33416", "ticket 33,416", True),
    ("kv-33416", base64.b64encode(b"see kv-33416").decode(), True),
    ("kv-33416", "kv-33417", False),
]


def main():
    failed = 0
    for marker, text, expected in CASES:
        found = s1lib.find(marker, text)
        if bool(found) != expected:
            failed += 1
            print("FAILED:", marker, repr(text), found)
    print("%d cases, %d failed" % (len(CASES), failed))
    return failed


if __name__ == "__main__":
    sys.exit(main())
