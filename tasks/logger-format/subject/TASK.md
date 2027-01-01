# Finish the logger decoder

This repository decodes the 24-byte records that our field data logger
writes. `python3 -m loggerfmt decode FILE...` prints one CSV line for each
record. The decoder is half done: some columns come out wrong or empty.
`README.md` says what we know about the record format.

`samples/` holds 40 records from the logger. `known.csv` has the right
values for 8 of them. `python3 run_checks.py` shows what works now.

Please finish the decoder, so that every column is right for every record.
We will run it on all the records of this logger, not only on the ones in
`samples/`. Keep the command line and the columns as they are, because
another script calls the decoder.
