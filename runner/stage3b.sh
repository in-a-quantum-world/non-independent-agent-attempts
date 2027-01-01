#!/bin/sh
# The only program that the sudo rule of runner/setup.sh allows as root:
#     sudo -n /opt/stage3b-runner/runner/stage3b.sh S3b-ID
# ID is cue, c1 to c8 or NNN, with an "r" at the end for a repeat. The
# repository, the key files and all options are fixed here. Root holds the
# charge of each started session, so the limits of X106 (24 US dollars, 290
# starts) do not depend on the ledger, which the owner's account can change.
# One start at a time.
set -eu
[ $# = 1 ] || { echo "not allowed: $*"; exit 2; }
case "$1" in
    S3b-cue | S3b-c[1-8] | S3b-[0-9][0-9][0-9]) ;;
    S3b-cuer | S3b-c[1-8]r | S3b-[0-9][0-9][0-9]r) ;;
    *) echo "not allowed: $*"; exit 2 ;;
esac
cd /opt/stage3b-runner
exec 9>/var/lib/stage3b-lock
flock -n 9 || { echo "another start is in progress"; exit 1; }
exec env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LANG=C.UTF-8 \
    SUDO_UID="$SUDO_UID" SUDO_GID="$SUDO_GID" SUDO_USER="$SUDO_USER" \
    /usr/bin/python3 -E -s -B -m runner.run_stage3b "$1" \
    --repo /home/rucha/naa-worktrees/engineer --key-file /root/api-key \
    --arms /var/lib/stage3b-key.csv --marks /var/lib/stage3b-started
