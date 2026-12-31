#!/bin/bash
# Setup for Stage 1. The owner runs it once, in their own terminal:
#     sudo bash -c "$(git -C /home/rucha/naa-worktrees/engineer show COMMIT:runner/setup.sh)" setup COMMIT
#
# What it does, in this order. It stops at the first step that fails.
#   1. Copies the runner of COMMIT to /opt/stage1-runner. Only root can change it.
#   2. Runs the rehearsal once as root: 10 short sessions with a made-up key and
#      a stand-in for the API. No model is called, nothing is charged.
#   3. Asks for the new API key and checks it (runner/enter_key.sh).
#   4. Lets your account start Stage 1 sessions without a password.
#   5. Prints the command that removes what Stage 0 left.
#
# Creates:  /opt/stage1-runner, /var/lib/stage1-started, /var/lib/stage1-lock,
#           /var/lib/stage1-key (empty), /etc/sudoers.d/stage1-runner, and in the
#           repository records/stage1/rehearsal-1 and 10 rows in records/ledger.csv
# Changes:  /root/api-key (replaced by the new key, after the API accepted it)
# Deletes:  nothing except its own temporary files and containers
#
# What the rule lets your account, and every program that runs under it, do as
# root: start runner/stage1.sh of the copy with a check (K, L or P and a digit)
# and a run number, and nothing else. What the sessions are asked comes from
# records/channels/checks.json on the branch stage0. Limits that the account
# cannot change: 65 sessions in all, each session id once, 0.30 US dollars for
# one session, so 19.50 US dollars in all. The rule does not let it read the key.
#
# To undo:  sudo rm -r /etc/sudoers.d/stage1-runner /opt/stage1-runner \
#               /var/lib/stage1-started /var/lib/stage1-lock /var/lib/stage1-key /root/api-key
set -euo pipefail
umask 022
[ "$(id -u)" = 0 ] && [ -n "${SUDO_USER:-}" ] && [ $# = 1 ] ||
    { echo "start this with sudo and the commit"; exit 1; }
repo=/home/rucha/naa-worktrees/engineer
copy=/opt/stage1-runner
out=$repo/records/stage1/rehearsal
rule=/etc/sudoers.d/stage1-runner

echo "== 1. copy of $1"
[ ! -e $copy ] || { echo "$copy exists. Remove it first: sudo rm -r $copy"; exit 1; }
trap 'rm -r $copy; echo "Not finished. The same command can be run again."' EXIT
install -d -m 0755 -o root -g root $copy /srv/work
install -d -m 0700 -o root -g root /var/lib/stage1-started
sudo -u "$SUDO_USER" git -C $repo archive "$1" runner accesslog auditkit |
    tar -x --no-same-owner --no-same-permissions -C $copy
[ -z "$(find $copy \( ! -user root -o -perm /022 \) ! -type l)" ] ||
    { echo "a file of the copy can be changed by others"; exit 1; }

echo "== 2. rehearsal, about a minute"
n=1; while [ -e $out-$n ]; do n=$((n + 1)); done
sudo -u "$SUDO_USER" mkdir -p $out-$n
(cd $copy && /usr/bin/python3 -E -s -B -m runner.rehearsal --repo $repo --out $out-$n) 2>&1 |
    tee $out-$n/output.txt || { chown -R "$SUDO_USER:" $out-$n
        echo "The rehearsal failed. Tell the coordinator."; exit 1; }
chown -R "$SUDO_USER:" $out-$n

echo "== 3. the key"
# A later run of this script, for a new version of the runner, keeps the key.
[ -e /var/lib/stage1-key ] || $copy/runner/enter_key.sh
touch /var/lib/stage1-key

echo "== 4. the rule"
new=$(mktemp)
echo "$SUDO_USER ALL=(root) NOPASSWD: $copy/runner/stage1.sh [KLP][1-9] [1-9]" > "$new"
visudo -cf "$new"
install -m 0440 -o root -g root "$new" $rule
rm "$new"
visudo -c || { rm $rule; echo "rule removed again"; exit 1; }
trap - EXIT

echo "== 5. ready. This removes the rule, the runner and the marks of Stage 0:"
echo "sudo rm -r /etc/sudoers.d/stage0-runner /opt/stage0-runner /var/lib/stage0-started"
