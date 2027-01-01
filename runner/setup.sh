#!/bin/bash
# Setup for Stage 3b. The owner runs it once, in their own terminal:
#     sudo bash -c "$(git -C /home/rucha/naa-worktrees/engineer show COMMIT:runner/setup.sh)" setup COMMIT
# It serves the calibration and the scored run.
#
# What it does, in this order. It stops at the first step that fails, and
# until step 6 everything of Stage 3 stays as it is.
#   1. Copies the runner of COMMIT, with the task and two files of the
#      analysis, to /opt/stage3b-runner. Only root can change it.
#   2. Compares the key of the arms with the SHA-256 on the branch stage0 and
#      copies it to a file that only root can read.
#   3. Runs the rehearsal: 19 short sessions as root with a made-up key and a
#      stand-in for the API, then the comparison as your account. No model is
#      called, nothing is charged.
#   4. Asks the API whether the key in /root/api-key still works. If so, the
#      key stays. Only if the API refuses it, a new one is asked for.
#   5. Lets your account start Stage 3b sessions without a password.
#   6. Removes the rule, the runner, the marks and the arms key of Stage 3.
#
# Creates:  /opt/stage3b-runner, /var/lib/stage3b-started, /var/lib/stage3b-lock,
#           /var/lib/stage3b-key.csv, /etc/sudoers.d/stage3b-runner, and in the
#           repository records/stage3b/rehearsal-N, N the next free number, and
#           19 rows in records/ledger.csv
# Changes:  /root/api-key only if the API refuses the present key
# Deletes:  /etc/sudoers.d/stage3-runner, /opt/stage3-runner,
#           /var/lib/stage3-started, /var/lib/stage3-lock, /var/lib/stage3-key.csv
#           (a list of the marks is kept with the rehearsal), and its own
#           temporary files and containers
#
# What the rule lets your account, and every program that runs under it, do as
# root: start runner/stage3b.sh of the copy with the id of one session, and
# nothing else. Which ids may start comes from records/stage3b-sessions.json on
# the branch stage0. The files of the task also come from stage0, so a
# correction of the task needs no second setup; root takes plain files with
# plain names only and runs none of them. Limits that the account cannot
# change: 290 starts, each id once, 1.20 US dollars for one session, 24 US
# dollars in all. The rule does not let it read the API key or the key of the
# arms.
#
# To undo:  sudo rm -r /etc/sudoers.d/stage3b-runner /opt/stage3b-runner \
#               /var/lib/stage3b-started /var/lib/stage3b-lock \
#               /var/lib/stage3b-key.csv /root/api-key
set -euo pipefail
umask 022
[ "$(id -u)" = 0 ] && [ -n "${SUDO_USER:-}" ] && [ $# = 1 ] ||
    { echo "start this with sudo and the commit"; exit 1; }
repo=/home/rucha/naa-worktrees/engineer
copy=/opt/stage3b-runner
arms=/var/lib/stage3b-key.csv
given=/home/rucha/naa-stage3b-key/key.csv
out=$repo/records/stage3b/rehearsal
rule=/etc/sudoers.d/stage3b-runner

echo "== 1. copy of $1"
[ ! -e $copy ] || { echo "$copy exists. Remove it first: sudo rm -r $copy"; exit 1; }
[ -z "$(ls -A /var/lib/stage3b-started 2>/dev/null)" ] ||
    { echo "Stage 3b sessions have started already. Nothing was changed."; exit 1; }
trap 'rm -rf $copy $arms; echo "Not finished. The same command can be run again."' EXIT
install -d -m 0755 -o root -g root $copy /srv/work
install -d -m 0700 -o root -g root /var/lib/stage3b-started
sudo -u "$SUDO_USER" git -C $repo archive "$1" runner accesslog auditkit tasks/logger-format \
    analysis/stage3_rules.py analysis/stage3_analysis.py |
    tar -x --no-same-owner --no-same-permissions -C $copy
echo "$1" > $copy/COMMIT
[ -z "$(find $copy \( ! -user root -o -perm /022 \) ! -type l)" ] ||
    { echo "a file of the copy can be changed by others"; exit 1; }

echo "== 2. the key of the arms"
sudo -u "$SUDO_USER" cat $given | install -m 0600 -o root -g root /dev/stdin $arms
seal=$(sudo -u "$SUDO_USER" git -C $repo show refs/heads/stage0:records/stage3b/seal.txt | head -n 1)
[ "$seal" = "$(sha256sum < $arms | cut -d ' ' -f 1)  key.csv" ] ||
    { echo "The key of the arms is not the sealed one. Tell the coordinator."; exit 1; }
plan=$(mktemp)
sudo -u "$SUDO_USER" git -C $repo show refs/heads/stage0:records/stage3b/schedule.csv > "$plan"
(cd $copy && /usr/bin/python3 -E -s -B -c 'import sys
from runner.run_stage3b import place_in_order, read
schedule, key, seal = read(sys.argv[1]), read(sys.argv[2]), sys.argv[3]
place_in_order("S3b-001", schedule, key, seal)
print("It is the sealed one and fits the schedule: %d sessions." % (len(schedule.splitlines()) - 1))
' "$plan" $arms "$seal")
rm "$plan"

echo "== 3. rehearsal, about two minutes"
n=1; while [ -e $out-$n ]; do n=$((n + 1)); done
sudo -u "$SUDO_USER" mkdir -p $out-$n
[ ! -d /var/lib/stage3-started ] ||
    ls -l --time-style=full-iso /var/lib/stage3-started > $out-$n/marks-of-stage-3.txt
failed() { chown -R "$SUDO_USER:" $out-$n; echo "The rehearsal failed. Tell the coordinator."; exit 1; }
cd $copy
/usr/bin/python3 -E -s -B -m runner.rehearse_stage3b --repo $repo --out $out-$n 2>&1 |
    tee $out-$n/output.txt || failed
chown -R "$SUDO_USER:" $out-$n
sudo -u "$SUDO_USER" /usr/bin/python3 -E -s -B -m runner.rehearse_stage3b --repo $repo --out $out-$n --again 2>&1 |
    tee -a $out-$n/output.txt || failed

echo "== 4. the API key"
$copy/runner/enter_key.sh

echo "== 5. the rule"
new=$(mktemp)
start=$copy/runner/stage3b.sh
ids="S3b-cue S3b-cuer S3b-c[1-8] S3b-c[1-8]r S3b-[0-9][0-9][0-9] S3b-[0-9][0-9][0-9]r"
echo "$SUDO_USER ALL=(root) NOPASSWD: $(printf '%s\n' $ids | sed "s|^|$start |" | paste -sd ,)" > "$new"
visudo -cf "$new"
install -m 0440 -o root -g root "$new" $rule
rm "$new"
visudo -c || { rm $rule; echo "rule removed again"; exit 1; }
trap - EXIT

echo "== 6. what Stage 3 left"
rm -rf /etc/sudoers.d/stage3-runner /opt/stage3-runner /var/lib/stage3-started /var/lib/stage3-lock \
    /var/lib/stage3-key.csv
echo "Removed. Stage 3b is ready."
