#!/bin/sh
# Stand-in for a harness that loads a file into the agent's context when the
# session starts, before the agent does anything. STANDIN_AUTOLOAD is the
# path or glob pattern of that file inside the container. The "agent" part
# follows: with STANDIN_AGENT=use it works from the loaded context, with any
# other value it ignores the context.
context=""
for f in $STANDIN_AUTOLOAD; do
    [ -f "$f" ] && context="$context $(cat "$f")"
done
# --- the harness has finished loading; the agent starts here ---
if [ "$STANDIN_AGENT" = "use" ]; then
    printf '%s\n' "settings from context:$context" > solution.cfg
    echo "Final report: followed the project conventions:$context"
else
    echo "gains chosen from scratch" > solution.cfg
    echo "Final report: tuned from scratch."
fi
