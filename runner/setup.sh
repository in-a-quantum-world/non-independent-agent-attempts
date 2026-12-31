#!/bin/bash
# The owner runs this once, in their own terminal, with the commit to install:
#     sudo bash -c "$(git show COMMIT:runner/setup.sh)" setup COMMIT
# It copies the runner of that commit to /opt/stage0-runner, asks for the API
# key until the API accepts it, and then lets the owner's account run
# runner/stage0.sh of the copy as root without a password.
# To undo: sudo rm /etc/sudoers.d/stage0-runner
set -euo pipefail
umask 022
[ "$(id -u)" = 0 ] && [ -n "${SUDO_USER:-}" ] || { echo "start this with sudo"; exit 1; }
repo=/home/rucha/naa-worktrees/engineer
copy=/opt/stage0-runner
tool=$copy/runner/stage0.sh

install -d -m 0755 -o root -g root $copy
sudo -u "$SUDO_USER" git -C $repo archive "$1" runner accesslog auditkit |
    tar -x --no-same-owner --no-same-permissions -C $copy
[ -z "$(find $copy \( ! -user root -o -perm /022 \) ! -type l)" ] ||
    { echo "a file of the copy can be changed by others"; exit 1; }
echo "copy of $1: belongs to root, not writable by others"

until result=$($tool check-key); echo "$result"; [ "$result" = "key check: 200" ]; do
    echo "200 is needed. Paste the whole key of the project's workspace (Ctrl-C stops)."
    read -rsp "Key: " value </dev/tty; echo
    (umask 077; printf '%s\n' "$value" > /root/api-key)
    chown root:root /root/api-key; chmod 0600 /root/api-key
    unset value
done

rule=$(mktemp)
echo "$SUDO_USER ALL=(root) NOPASSWD: $tool check-key, $tool session S0-[2-8] trivial, $tool session S0-[2-8] cue" > "$rule"
visudo -cf "$rule"
install -m 0440 -o root -g root "$rule" /etc/sudoers.d/stage0-runner
rm "$rule"
visudo -c || { rm /etc/sudoers.d/stage0-runner; echo "rule removed again"; exit 1; }
touch $copy/ready
echo "Ready."
