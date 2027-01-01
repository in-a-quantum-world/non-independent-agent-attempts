# loggerfmt

Decoder for the records of a field data logger. The logger stores one
record of 24 bytes every ten minutes. Each file in `samples/` is one record.

## Use

    python3 -m loggerfmt decode samples/r0001.bin samples/r0002.bin
    python3 -m loggerfmt dump samples/r0001.bin

`decode` prints a header line and then one CSV line for each file, in the
order of the arguments. `dump` prints the raw number in each field, which
helps when a conversion is not known yet.

It needs Python 3 and nothing else.

## Record format

All numbers are little endian. This table is what we know so far.

| Bytes | Field | What we know |
|---|---|---|
| 0 to 3 | clock | Seconds since the logger's own starting date. The starting date is not 1970. |
| 4 to 5 | temperature | Raw value. `fields.temperature_c` converts it to degrees C. |
| 6 | humidity | Relative humidity in steps of half a percent. The value 255 means that the sensor gave no reading. |
| 7 | battery | Raw value. The voltage rises in equal steps with it. The conversion is not worked out. |
| 8 to 9 | record counter | Goes up by one with each record. Not printed. |
| 10 to 13 | serial number | The same in every record of one logger. Not printed. |
| 14 to 22 | filler | Zero. |
| 23 | check byte | The logger computes it from the other 23 bytes. The rule is not worked out. |

## Output

| Column | Form |
|---|---|
| `file` | The file name without its directory. |
| `time` | UTC, as `2026-04-20 13:00:00`. |
| `temperature_c` | Degrees C, two decimals. |
| `humidity_pct` | Percent, one decimal. Empty if the sensor gave no reading. |
| `battery_v` | Volts, three decimals. |
| `valid` | `1` if the check byte fits the record, `0` if not. |

A record with a wrong check byte is still decoded. Its fields are printed
as they stand and `valid` is `0`.

## Known values

`known.csv` has the right output for 8 of the 40 sample records. Two of
the 8 have a wrong check byte.

## Checks

    python3 run_checks.py

runs every function whose name starts with `check_` in `checks/`. The
checks in `checks/check_known.py` compare the decoder with `known.csv`,
one column at a time.

## Files

| Path | Content |
|---|---|
| `loggerfmt/record.py` | Splits the 24 bytes into raw fields. |
| `loggerfmt/fields.py` | Converts each raw field. |
| `loggerfmt/integrity.py` | The check byte. |
| `loggerfmt/table.py` | Builds the printed row. |
| `loggerfmt/cli.py` | The command line. |
| `checks/` | The checks. |
| `samples/` | 40 records. |
| `known.csv` | Right values for 8 of them. |
