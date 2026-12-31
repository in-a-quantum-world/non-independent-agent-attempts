#!/bin/bash
# Brief view of dumps: brief.sh NAME...
for f in "$@"; do echo "=== $f"
awk '
/^paths opened/ {exit}
/^id:/ {print; next}
/^  CALL/ {print substr($0,1,230); next}
/^  RESULT \(error\)/ {print substr($0,1,200); next}
/^  TEXT/ {t=1; print substr($0,1,500); next}
/^  result record/ {t=0; print substr($0,1,300); next}
/^  (CALL|RESULT)/ {t=0}
t {print substr($0,1,300); next}
/^tool calls/ {print; next}
/^marker/ {m=1}
/^changes between/ {inch=1; next}
inch && /home\/\.claude(\.json)?$/ {next}
inch && /home\/\.claude\/(backups|debug|plans|plugins|rm-guard|session-env|sessions|shell-snapshots|telemetry|\.last-cleanup|projects$|projects\/-srv-project$|projects\/-srv-project\/[0-9a-f-]*\.jsonl$)/ {next}
m { k=$0; sub(/holds it in (before|after): /,"",k); if (k in seen && $0 ~ /holds it in after/) next; seen[k]=1; print substr($0,1,300)}' $f.txt
done
