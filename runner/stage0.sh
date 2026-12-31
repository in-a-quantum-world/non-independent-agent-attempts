#!/bin/sh
# The only program that the sudoers rule of runner/setup.sh allows as root:
#     sudo -n /opt/stage0-runner/runner/stage0.sh check-key
#     sudo -n /opt/stage0-runner/runner/stage0.sh session S0-N trivial|cue
# The repository, the key file and all options are fixed here. Each id starts
# once: the marks belong to root, so the ceiling of 8 sessions (S0-1 has run)
# does not depend on the ledger, which the owner's account can change.
set -eu
cd /opt/stage0-runner
key=/root/api-key
marks=/var/lib/stage0-started
case "$*" in
check-key)
    # The key goes through a pipe, never into an argument. No model is called.
    printf 'x-api-key: %s\n' "$(cat $key 2>/dev/null)" |
        curl -q -s -o /dev/null -w 'key check: %{http_code}\n' --max-time 30 -H @- \
             -H 'anthropic-version: 2023-06-01' https://api.anthropic.com/v1/models || true ;;
"session S0-"[2-8]" trivial" | "session S0-"[2-8]" cue")
    mkdir -p $marks
    mkdir "$marks/$2" || { echo "$2 was started before"; exit 1; }
    exec env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LANG=C.UTF-8 \
        SUDO_UID="$SUDO_UID" SUDO_GID="$SUDO_GID" SUDO_USER="$SUDO_USER" \
        /usr/bin/python3 -E -s -B -m runner.run_session "$2" --purpose "$3" --owner-replied \
        --repo /home/rucha/naa-worktrees/engineer --key-file $key ;;
*)  echo "not allowed: $*"; exit 2 ;;
esac
