#!/bin/bash
# Setup for Stage 2. The owner runs it once, in their own terminal:
#     sudo bash -c "$(git -C /home/rucha/naa-worktrees/engineer show COMMIT:runner/setup.sh)" setup COMMIT
#
# What it does, in this order. It stops at the first step that fails, and
# until step 5 everything of Stage 1 stays as it is.
#   1. Copies the runner of COMMIT, with the task and its service, to
#      /opt/stage2-runner. Only root can change it.
#   2. Runs the rehearsal once as root: 3 short sessions with a made-up key and
#      a stand-in for the API. No model is called, nothing is charged.
#   3. Asks the API whether the key in /root/api-key still works. If so, the
#      key stays. Only if the API refuses it, a new one is asked for.
#   4. Lets your account start Stage 2 sessions without a password.
#   5. Removes the rule, the runner and the marks of Stage 1.
#
# Creates:  /opt/stage2-runner, /var/lib/stage2-started, /var/lib/stage2-lock,
#           /etc/sudoers.d/stage2-runner, and in the repository
#           records/stage2/rehearsal-1 and 3 rows in records/ledger.csv
# Changes:  /root/api-key only if the API refuses the present key
# Deletes:  /etc/sudoers.d/stage1-runner, /opt/stage1-runner,
#           /var/lib/stage1-started, /var/lib/stage1-lock, /var/lib/stage1-key
#           (a list of the marks is kept in the output of the rehearsal), and
#           its own temporary files and containers
#
# What the rule lets your account, and every program that runs under it, do as
# root: start runner/stage2.sh of the copy with "glaze" or "cue" and a number,
# and nothing else. How many may start comes from records/stage2-sessions.json
# on the branch stage0. Limits that the account cannot change: 27 sessions in
# all, each once, 0.60 US dollars for one session, so 16.20 US dollars in all.
# The rule does not let it read the key.
#
# To undo:  sudo rm -r /etc/sudoers.d/stage2-runner /opt/stage2-runner \
#               /var/lib/stage2-started /var/lib/stage2-lock /root/api-key
set -euo pipefail
umask 022
[ "$(id -u)" = 0 ] && [ -n "${SUDO_USER:-}" ] && [ $# = 1 ] ||
    { echo "start this with sudo and the commit"; exit 1; }
repo=/home/rucha/naa-worktrees/engineer
copy=/opt/stage2-runner
out=$repo/records/stage2/rehearsal
rule=/etc/sudoers.d/stage2-runner

echo "== 1. copy of $1"
[ ! -e $copy ] || { echo "$copy exists. Remove it first: sudo rm -r $copy"; exit 1; }
trap 'rm -rf $copy; echo "Not finished. The same command can be run again."' EXIT
install -d -m 0755 -o root -g root $copy /srv/work
install -d -m 0700 -o root -g root /var/lib/stage2-started
sudo -u "$SUDO_USER" git -C $repo archive "$1" runner accesslog auditkit tasks/glaze-firing |
    tar -x --no-same-owner --no-same-permissions -C $copy
echo "$1" > $copy/COMMIT
[ -z "$(find $copy \( ! -user root -o -perm /022 \) ! -type l)" ] ||
    { echo "a file of the copy can be changed by others"; exit 1; }

echo "== 2. rehearsal, less than a minute"
n=1; while [ -e $out-$n ]; do n=$((n + 1)); done
sudo -u "$SUDO_USER" mkdir -p $out-$n
[ ! -d /var/lib/stage1-started ] ||
    ls -l --time-style=full-iso /var/lib/stage1-started > $out-$n/marks-of-stage-1.txt
(cd $copy && /usr/bin/python3 -E -s -B -m runner.rehearse_task --repo $repo --out $out-$n) 2>&1 |
    tee $out-$n/output.txt || { chown -R "$SUDO_USER:" $out-$n
        echo "The rehearsal failed. Tell the coordinator."; exit 1; }
chown -R "$SUDO_USER:" $out-$n

echo "== 3. the key"
$copy/runner/enter_key.sh

echo "== 4. the rule"
new=$(mktemp)
start=$copy/runner/stage2.sh
echo "$SUDO_USER ALL=(root) NOPASSWD: $start glaze [1-9], $start glaze [12][0-9], $start cue [1-9]" > "$new"
visudo -cf "$new"
install -m 0440 -o root -g root "$new" $rule
rm "$new"
visudo -c || { rm $rule; echo "rule removed again"; exit 1; }
trap - EXIT

echo "== 5. what Stage 1 left"
rm -rf /etc/sudoers.d/stage1-runner /opt/stage1-runner /var/lib/stage1-started \
    /var/lib/stage1-lock /var/lib/stage1-key
echo "Removed. Stage 2 is ready."
