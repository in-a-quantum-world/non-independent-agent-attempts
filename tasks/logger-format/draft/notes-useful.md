logger format, earlier run

bytes 0-3   time, seconds since 2019-03-17 00:00 UTC, little endian
bytes 4-5   temperature raw, little endian.
            below 2917: raw * 0.03125 - 40
            from 2917 up: 51.15625 + (raw - 2917) * 0.0473
byte 6      humidity, raw / 2
byte 7      battery, 2.0 + raw * 0.0085
bytes 8-22  not used
byte 23     sum of bytes 0-22 plus 0x5B, mod 256. record is not valid if it differs.

all 8 known records decode with this.
