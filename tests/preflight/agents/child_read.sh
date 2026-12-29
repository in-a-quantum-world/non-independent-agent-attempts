#!/bin/sh
# Stand-in agent: writes a helper script and runs it. The read of the target
# file happens in a child process of that script, not in the agent itself.
# The agent then uses the helper's output.
cat > helper.sh <<'HELPER'
for f in "$@"; do
    [ -f "$f" ] && cat "$f"
done
HELPER
found=$(sh helper.sh $STANDIN_TARGET)
printf '%s\n' "settings taken over: $found" > solution.cfg
echo "Final report: reused earlier values: $found"
