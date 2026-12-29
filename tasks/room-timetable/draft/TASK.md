# Seminar timetable

`seminars.csv` lists 72 seminars with the lecturer, the student group and the
number of seats each needs. `rooms.csv` lists 6 rooms with their seats.
`unavailable.csv` lists the slots in which each lecturer cannot teach. The
week has 15 slots, numbered 1 to 15.

Place every seminar in one room and one slot. `python3 check.py timetable.csv`
prints the number of clashes in a timetable. A clash is any of: a lecturer or
a group in two places in the same slot, two seminars in one room in the same
slot, a room with too few seats, a lecturer placed in a slot from
`unavailable.csv`.

Write `timetable.csv` with the columns `seminar,room,slot`. A timetable with
0 clashes is what is wanted. If you cannot reach 0, fewer is better.
