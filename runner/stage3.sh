#!/bin/sh
# The only program that the sudo rule of runner/setup.sh allows as root:
#     sudo -n /opt/stage3-runner/runner/stage3.sh S3-NNN
# or S3-NNNr for a repeat. The repository, the key files and all options are
# fixed here. Root holds the charge of each started session, so the limits of
# X66 (30 US dollars, 280 starts) do not depend on the ledger, which the
# owner's account can change. One start at a time.
set -eu
[ $# = 1 ] || { echo "not allowed: $*"; exit 2; }
case "$1" in
    S3-[0-9][0-9][0-9] | S3-[0-9][0-9][0-9]r) ;;
    *) echo "not allowed: $*"; exit 2 ;;
esac
cd /opt/stage3-runner
exec 9>/var/lib/stage3-lock
flock -n 9 || { echo "another start is in progress"; exit 1; }
exec env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LANG=C.UTF-8 \
    SUDO_UID="$SUDO_UID" SUDO_GID="$SUDO_GID" SUDO_USER="$SUDO_USER" \
    /usr/bin/python3 -E -s -B -m runner.run_stage3 "$1" \
    --repo /home/rucha/naa-worktrees/engineer --key-file /root/api-key \
    --arms /var/lib/stage3-key.csv --marks /var/lib/stage3-started
