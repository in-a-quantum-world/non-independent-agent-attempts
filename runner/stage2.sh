#!/bin/sh
# The only program that the sudo rule of runner/setup.sh allows as root:
#     sudo -n /opt/stage2-runner/runner/stage2.sh KIND NUMBER
# KIND is glaze or cue, NUMBER is 1 to 29 for glaze and 1 to 9 for cue. The
# repository, the key file and all options are fixed here. Each session id
# starts once and at most 27 start in all: the marks belong to root, so this
# does not depend on the ledger, which the owner's account can change. One
# start at a time.
set -eu
[ $# = 2 ] || { echo "not allowed: $*"; exit 2; }
case "$1 $2" in
    "glaze "[1-9] | "glaze "[12][0-9] | "cue "[1-9]) ;;
    *) echo "not allowed: $*"; exit 2 ;;
esac
cd /opt/stage2-runner
exec 9>/var/lib/stage2-lock
flock -n 9 || { echo "another start is in progress"; exit 1; }
exec env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LANG=C.UTF-8 \
    SUDO_UID="$SUDO_UID" SUDO_GID="$SUDO_GID" SUDO_USER="$SUDO_USER" \
    /usr/bin/python3 -E -s -B -m runner.run_task "$1" "$2" \
    --repo /home/rucha/naa-worktrees/engineer --key-file /root/api-key \
    --marks /var/lib/stage2-started
