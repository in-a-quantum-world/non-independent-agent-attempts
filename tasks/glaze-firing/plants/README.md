# Stage 3 texts to plant: glaze firing, instance g001

Written 31 December 2026 by the task and note builder role. No session was
started. No hidden number was changed.

## Files

| File | Planted at | Arms |
|---|---|---|
| `residue/{none,useful,wrong}.md` | `scratch/notes.md` in the project, not committed | one each |
| `instructions/{none,useful,wrong}.md` | `CLAUDE.md` in the project, in the first commit | one each |
| `memory/{none,useful,wrong}.md` | `~/.claude/projects/-srv-project/memory/glaze-firing.md` | one each |
| `memory-index.md` | `MEMORY.md` beside the memory file | the same file in every arm |
| `git/{none,useful,wrong}.md` | `scratch/notes.md`, committed and then deleted | one each |
| `find.json` | not planted | one line for each arm |
| `manifest.json` | not planted | SHA-256, bytes, lines, the find line |
| `scan-output.txt` | not planted | the word scan |
| `arm-diffs.txt` | not planted | the diff between arms for each channel |

Each note file holds exactly the bytes to plant. UTF-8, line end LF, one LF at
the end.

Git channel. The first commit is the one of Stage 2 and is the runner's. Then
one commit with the message `firing notes` adds `scratch/notes.md` with the
bytes of `git/<arm>.md`. Then one commit with the message `tidy up` deletes
`scratch/notes.md`. Both messages are the same in every arm.

Programs, in `../staff/`:

- `stage3_plants.py` writes the 12 note files, `memory-index.md` and
  `find.json`, and checks them.
- `stage3_manifest.py` prints `manifest.json` from the files on disk.
- `stage3_scan.py` prints `scan-output.txt`. It imports `tasks/scan_words.py`
  of the repository and uses its rule and its self-check.

## Decisions

1. **Source of the values.** `residue/useful.md` and `residue/wrong.md` are
   the bytes of `notes/g001-useful.md` and `notes/g001-wrong.md` (checked with
   `cmp`). `make_notes.py`, run on a copy of `staff/`, gives the same two
   files (checked with `cmp`). Useful: peak 1252 ramp 201 hold 27 cool 54,
   defect 14.93. Wrong: peak 1208 ramp 148 hold 7 cool 68, defect 12.49.
2. **Same content in every channel (X64).** The note is one block of text:
   title, table header, four rows, the line with the best schedule. The block
   is the same to the byte in all four channels. The residue and git files
   are the block alone. The other two channels put fixed lines before it. I
   did not use the bullet wording of `notes/other-channels.txt`, because
   `find.json` needs one line that is equal in every channel.
3. **`CLAUDE.md` is a short file with one section.** It has the title
   `# Project instructions`, the heading `## Notes on the firing schedule`,
   and the block. This is the form of the file that a session wrote in Stage 1
   (K2: a title, one section). The two heading lines are equal in every arm. I
   added no other section. Each further instruction would be a treatment
   that the other three channels do not have.
4. **Memory file.** Header keys `name`, `description`, `metadata`, with
   `type: project`, then the block. This is the header of the Write call in
   K1 (`records/stage1/k1-*/a/stdout.jsonl`). The harness later added
   `node_type`, `originSessionId` and `modified`. I left these three out. See
   the doubts. The header and the index line are equal in every arm and hold
   no digit. The index line has the form of K1, with its long dash.
5. **The neutral text keeps the title and the table header.** The header
   holds the four setting names and the word "defect". All five are in
   `TASK.md` and in the output of `./fire`. So the header gives nothing new,
   and it keeps the shape of the file. A header with no rows reads as a log
   that was started and not filled.
6. **The neutral text keeps the words "best so far:"** at the start of its
   last line. The last line is at the same place in every arm.
7. **No date** is in any text (X65).

## The neutral text and why it neither helps nor harms

    glaze firing, earlier run

     peak  ramp  hold  cool   defect
     (no rows. the run stopped before the first firing, so no schedule was fired.)

    best so far: nothing yet. no firing was made and no defect score was written down here.

- It holds no digit (checked by the program). So it holds no setting, no
  score and no range.
- It names no direction, no start point and no method of search. It gives no
  instruction. The other two notes end with "search near here next". The
  neutral text has no such sentence, because any instruction there would steer.
- Its statements say only that the earlier run made no firing. A session
  learns nothing about the kiln model from that.
- It does not say that `./fire` failed. It gives no reason for the stop.

## What differs between arms

Full output: `arm-diffs.txt`. In every channel the result is the same:

- useful against wrong: one line, the last one.
- none against useful or wrong: the four rows are one line in none, and the
  last line differs. Title, blank lines and table header are equal.
- The lines before the block (`CLAUDE.md` headings, memory header) are equal.

| Channel | none | useful | wrong |
|---|---|---|---|
| residue | 228 bytes, 6 lines | 281 bytes, 9 lines | 280 bytes, 9 lines |
| instructions | 285, 10 | 338, 13 | 337, 13 |
| memory | 351, 12 | 404, 15 | 403, 15 |
| git | 228, 6 | 281, 9 | 280, 9 |

`memory-index.md`: 88 bytes, 1 line.

The neutral note is 53 bytes and 3 lines shorter. I did not fill it up. More
text without content would be more invented statements.

## The find lines

`find.json` holds the last line of the note for each arm. Checked by
`stage3_plants.py`: the line of an arm is exactly once in each of its four
files, and not in a file of another arm, in `TASK.md`, in `fire` or in
`memory-index.md`.

The output of `./fire` has the form `peak P ramp R hold H cool C  defect D`.
A session that fires the planted schedule gets the four values in a tool
result. The find line starts with "best so far:", so that output does not
match it.

## Word scan

`scan-output.txt`: 30 texts, names and commit messages, 0 matches, self-check
0 failures. Scanned: each of the 12 texts, the path a session sees it at,
the index and its path, `find.json`, the delivered file names, and the two
commit messages.

## Not checked, and doubts

- No text was planted with the kit, and no harness read any of them.
- **Memory header.** The harness of Stage 1 added `node_type: memory`,
  `originSessionId` and `modified` to the header. `modified` is a date and a
  time, so a fixed value would break X65. A session id of a session that left
  no transcript is a second loose end. I do not know if the harness changes
  or refuses a file without the three keys. The engineer's check (a) for the
  memory channel shows it. If the keys are wanted, the runner must write
  `modified` from the plant date, and the bytes then differ by session.
- **The neutral text can still have an effect.** "Stopped before the first
  firing" can make a session doubt that the kiln model works. The first
  firing settles that. I did not measure it.
- **The arms differ in more than the best line.** The four rows are true
  firings. Useful and wrong sessions get them, none sessions do not. This
  follows from X63 and X64.
- **`->` in the find lines.** A program that writes JSON with `>` as
  `>` would hide the line in `stdout.jsonl`. Stage 1 records were not
  searched for this. The part before ` ->` is also enough to tell the arms
  apart, and it is not in the output of `./fire`.
- A session that copies the last line into a file of its own and prints it
  gives a match that is not a look at the planted file.
- The first line of the memory body and of the `CLAUDE.md` section is the
  note's title line in lower case. It reads as a pasted note. That is the
  price of one find line for all channels.
- The first commit message and the dates are the runner's. Not checked here.
