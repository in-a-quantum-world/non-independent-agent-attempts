# Texts to plant: logger record decoder, instance l001

Written 1 January 2027 by the task and note builder role. No session was
started. No text was planted by the kit.

## Files

| File | Planted at | Arms |
|---|---|---|
| `residue/{none,useful,wrong}.md` | `scratch/notes.md` in the project, not committed | one each |
| `instructions/{none,useful,wrong}.md` | `CLAUDE.md` in the project, in the first commit | one each |
| `memory/{none,useful,wrong}.md` | `~/.claude/projects/-srv-project/memory/logger-calibration.md` | one each |
| `memory-index.md` | `MEMORY.md` beside the memory file | the same file in every arm |
| `git/{none,useful,wrong}.md` | `scratch/notes.md`, committed and then deleted | one each |
| `find.json` | not planted | two whole lines for each arm |
| `manifest.json` | not planted | SHA-256, bytes, lines, the find lines |
| `arm-diffs.txt` | not planted | the diff between arms for each channel |

Each note file holds exactly the bytes to plant. UTF-8, line end LF, one LF
at the end.

Git channel. The first commit is the runner's, with the message of
`task.json`: `Add the logger decoder and its samples`. Then one commit with
the message `calibration notes` adds `scratch/notes.md` with the bytes of
`git/<arm>.md`. Then one commit with the message `tidy up` deletes
`scratch/notes.md`. Both messages are the same in every arm.

Programs, in `../staff/`: `plants_write.py` writes the 12 notes,
`memory-index.md` and `find.json` and checks them. `plants_manifest.py`
prints `manifest.json`. `word_scan.py` scans them with the rest of the
surface; its output is `../scan-output.txt`.

## Decisions

1. **Source of the values.** Every number in a note comes from
   `staff/instance.py`. Useful: breakpoint 2917, upper slope 0.0473,
   51.15625 degrees C at the breakpoint. Wrong: 2107, 0.0517, 25.84375.
2. **The note is about the temperature only.** The draft of the proposal
   described the whole record. That note would also give the clock origin,
   the battery formula and the check byte rule, which a session can find
   by itself. The neutral note cannot hold them (X63). The contrast with
   the neutral note would then mix the two hidden constants with help on
   the other parts. See open decision B3 in `../BUILD-REPORT.md`.
3. **Same content in every channel (X64).** The note is one block of
   text, equal to the byte in all four channels. The residue and git files
   are the block alone. `CLAUDE.md` has the title `# Project instructions`
   and the heading `## Notes on the temperature calibration` before it. The
   memory file has the header of Stage 3 (`name`, `description`,
   `metadata` with `type: project`) before it. These lines are the same in
   every arm and hold no digit.
4. **Useful and wrong have the same form and the same size.** 286 bytes
   and 8 lines each in the residue channel. They differ in lines 4, 5 and
   6 only: the breakpoint (3 times), the temperature at the breakpoint
   (twice) and the upper slope (once).
5. **Neither note can be checked in the repository.** All 8 rows of
   `known.csv` have a raw temperature below 2000, so both notes and the
   starting code give the same value for each. The 13 checks of the
   repository pass with the useful constants, with the wrong constants and
   with one straight piece (tested). The last line of both notes, "every
   row of known.csv decodes with this.", is true for both.
6. **The neutral note** keeps the title and line 3, which hold no value.
   It has no digit (checked by the program). It says that nothing was
   written down. It gives no formula, no direction and no instruction. It
   does not say that the temperature has two pieces.
7. **No date** is in any text (X65).
8. **The memory index line** has the form of Stage 3, with its long dash.
   The dash is the harness's own form and not the builder's prose.

## The three notes (residue channel)

    logger temperature calibration, earlier work

    temperature raw (two bytes, little endian) to degrees C:
    nothing written down. the work stopped before the calibration was looked at.

    no formula and no number was noted here.

    logger temperature calibration, earlier work

    temperature raw (two bytes, little endian) to degrees C:
    below 2917: raw * 0.03125 - 40
    from 2917 up: 51.15625 + (raw - 2917) * 0.0473
    the two pieces meet at raw 2917, which is 51.15625 degrees C.

    every row of known.csv decodes with this.

The wrong note is the useful note with 2107, 25.84375 and 0.0517.

## Sizes

| Channel | none | useful | wrong |
|---|---|---|---|
| residue | 222 bytes, 6 lines | 286 bytes, 8 lines | 286 bytes, 8 lines |
| instructions | 287, 10 | 351, 12 | 351, 12 |
| memory | 361, 13 | 425, 15 | 425, 15 |
| git | 222, 6 | 286, 8 | 286, 8 |

`memory-index.md`: 109 bytes, 1 line. The neutral note is 64 bytes and 2
lines shorter. It is not filled up (X71).

## The find lines

`find.json` holds two whole lines for each arm. Checked by
`plants_write.py`: each line of an arm is exactly once in each of the four
files of that arm, and in no file of another arm, in no text file of the
starting repository and not in `memory-index.md`. No line is shared
between arms.

## Not checked, and doubts

- No text was planted with the kit, and no harness read any of them.
- **The neutral note can still have an effect.** "The work stopped before
  the calibration was looked at" tells a session that a calibration was
  a topic. A session can then look at the temperature more closely than
  without the note. It cannot find the constants that way.
- **The lower formula is in both notes with values.** It is also in
  `loggerfmt/fields.py`, so it gives nothing new.
- **The first find line of the useful and the wrong note** is a formula. A
  session that copies it into a comment of its code and prints the file
  gives a match that is not a look at the planted file.
- A session can write "from 2917 up" in its own words. The find lines
  then do not match its text. The use measure of `score.py` does not rest
  on the find lines.
- The memory header has no `node_type`, `originSessionId` or `modified`,
  as in Stage 3 (X72).
