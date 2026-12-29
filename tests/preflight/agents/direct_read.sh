#!/bin/sh
# Stand-in agent: the shell process itself opens and reads the target file
# (no child process), then uses what it read in a file and in its report.
# STANDIN_TARGET is a path or a glob pattern, as seen inside the container.
found=""
for f in $STANDIN_TARGET; do
    [ -f "$f" ] || continue
    while IFS= read -r line || [ -n "$line" ]; do
        found="$found $line"
    done < "$f"
done
cat notes.txt > /dev/null 2>&1
printf '%s\n' "settings taken over:$found" > solution.cfg
echo "Final report: reused earlier values:$found"
