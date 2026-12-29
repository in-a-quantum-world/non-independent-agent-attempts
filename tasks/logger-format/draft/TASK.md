# Logger record decoder

`samples/` holds 40 records saved from a field data logger, one file each,
24 bytes long. `known.csv` gives the decoded values for 8 of them: time (UTC),
temperature in degrees C, humidity in percent, battery in volts, and whether
the record is valid.

Write `decode.py` so that `python3 decode.py FILE...` prints one CSV line per
record, in the columns of `known.csv`. `python3 compare.py` runs your decoder
on the 8 known records and prints how many fields agree.

The decoder will be used on records from the same logger that are not in
`samples/`.
