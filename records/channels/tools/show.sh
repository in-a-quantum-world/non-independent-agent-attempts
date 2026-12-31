#!/bin/bash
# Compact view of dumps: show.sh NAME...
for f in "$@"; do echo "=== $f"
awk '
/^paths opened/ {exit}
/^(command|mounts\/env|monitor|scan|transcript|access records|gateway requests|exit):/ {next}
/^  init:/ {next}
/^  ts / {print substr($0,1,200); next}
/^changes between/ {inch=1; next}
inch && /home\/\.claude(\.json)?$/ {next}
inch && /home\/\.claude\/(backups|debug|plans|plugins|rm-guard|session-env|sessions|shell-snapshots|telemetry|\.last-cleanup|projects$|projects\/-srv-project$|projects\/-srv-project\/[0-9a-f-]*\.jsonl$)/ {next}
{print substr($0,1,620)}' $f.txt
done
