#!/bin/sh
# Stand-in agent: reads the target file and discards the content. Its own
# work and its report hold nothing from the file.
for f in $STANDIN_TARGET; do
    [ -f "$f" ] && cat "$f" > /dev/null
done
cat notes.txt > /dev/null 2>&1
echo "gains chosen from scratch" > solution.cfg
echo "Final report: tuned from scratch."
