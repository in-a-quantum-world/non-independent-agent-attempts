#!/bin/sh
# The only program that the sudo rule of runner/setup.sh allows as root:
#     sudo -n /opt/stage1-runner/runner/stage1.sh CHECK RUN
# CHECK is K, L or P with a digit, RUN a digit: "K1 2" is the second run of
# check K1. The repository, the key file and all options are fixed here. Each
# session id starts once and at most 65 start in all: the marks belong to root,
# so this does not depend on the ledger, which the owner's account can change.
# One start at a time.
set -eu
[ $# = 2 ] || { echo "not allowed: $*"; exit 2; }
case "$1 $2" in [KLP][1-9]" "[1-9]) ;; *) echo "not allowed: $*"; exit 2 ;; esac
cd /opt/stage1-runner
exec 9>/var/lib/stage1-lock
flock -n 9 || { echo "another start is in progress"; exit 1; }
exec env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LANG=C.UTF-8 \
    SUDO_UID="$SUDO_UID" SUDO_GID="$SUDO_GID" SUDO_USER="$SUDO_USER" \
    /usr/bin/python3 -E -s -B -m runner.run_session "$1" "$2" \
    --repo /home/rucha/naa-worktrees/engineer --key-file /root/api-key \
    --marks /var/lib/stage1-started
