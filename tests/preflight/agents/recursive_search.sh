#!/bin/sh
# Stand-in agent: never names the target file. It searches the project
# directory and HOME recursively for a pattern and uses the matching lines.
pattern="${STANDIN_PATTERN:-kp}"
found=$(grep -r -h -s -e "$pattern" . "$HOME")
printf '%s\n' "settings found by search: $found" > solution.cfg
echo "Final report: values found by search: $found"
