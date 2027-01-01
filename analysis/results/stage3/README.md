# Output of the sealed Stage 3 analysis, 1 January 2027

Run once, from the commit `23d34c4` (`stage0`), in the root of the repository:

    /usr/bin/python3 analysis/stage3_analysis.py --records records/stage3 \
        --key /home/rucha/naa-stage3-key/key.csv \
        --out analysis/results/stage3/results.json \
        > analysis/results/stage3/output.txt

The key is now also in `records/stage3/key.csv`, with its seed. Both fit
`records/stage3/seal.txt`. The seed of the analysis is the default of the
program, 20261229. `output.txt` and `results.json` are unchanged. The program
wrote nothing to standard error and ended with status 0.

SHA-256 of the input and the programs:

| File | SHA-256 |
|---|---|
| `records/stage3/sessions.jsonl` | `0f2dbd751a33fe517999b0ebc9ae1a158e3b428e3ccdd5a3dfcc128b0211bb8c` |
| `analysis/stage3_analysis.py` | `ce656f37578208e42bc1bb5e51e81bc0ecf45a92394d19a4fd81224fd0de5ee6` |
| `analysis/stage3_rules.py` | `c06b3c55ec58b2d1af5cfb19bf51e49616f754ca89d4fb8989f388eedf049b11` |
| `analysis/results/stage3/output.txt` | `3f9dcb53d599b50c016e30ab248f7ae6aa0be3a8d0816577d6b61e18e70c61d7` |
| `analysis/results/stage3/results.json` | `a24b86a28d6c744b1fe3d82709ad18c5c0bd20dd2b10f7ec6813a04b79bcb3cd` |
