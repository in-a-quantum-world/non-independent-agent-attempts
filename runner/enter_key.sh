#!/bin/bash
# Takes a new API key from the terminal and puts it in /root/api-key.
#     sudo /opt/stage1-runner/runner/enter_key.sh
# Nothing is typed on the command line and nothing of the key is shown. The
# file changes only after the API has accepted the key. The question to the
# API is the list of models, so no model is called and nothing is charged.
set -euo pipefail
umask 077
[ "$(id -u)" = 0 ] && [ $# = 0 ] || { echo "start this with sudo and without arguments"; exit 1; }
file=/root/api-key

status() {  # of the key in $1; it goes through a pipe, never into an argument
    printf 'x-api-key: %s\n' "$1" |
        curl -q -s -o /dev/null -w '%{http_code}' --max-time 30 -H @- \
             -H 'anthropic-version: 2023-06-01' https://api.anthropic.com/v1/models || true
}

old=
[ ! -f $file ] || old=$(tr -d '[:space:]' < $file)
if [ -n "$old" ] && [ "$(status "$old")" = 200 ]; then
    echo "NOTE: the key used so far still works. It may be the one that was disclosed."
    echo "Disable it in the Console (platform.claude.com, API keys)."
fi
while :; do
    echo "Paste the NEW key and press Enter. Nothing will appear while you paste. Ctrl-C stops."
    read -rsp "Key: " value </dev/tty; echo
    value=${value%$'\r'}
    if [[ ! $value =~ ^sk-ant-[A-Za-z0-9_-]+$ ]]; then
        echo "That is not a key: it must start with sk-ant- and hold no space."
    elif [ "$value" = "$old" ]; then
        echo "That is the key used so far. A new one is needed."
    else
        answer=$(status "$value")
        [ "$answer" != 200 ] || break
        echo "The API did not accept it (status $answer)."
    fi
done
new=$(mktemp /root/api-key.XXXXXX)
printf '%s\n' "$value" > "$new"
mv "$new" $file
echo "The API accepted the key (status 200). It is stored, readable by root only."
