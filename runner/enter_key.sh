#!/bin/bash
# Checks the API key in /root/api-key. If the API refuses it, or there is
# none, takes a new one from the terminal and puts it there.
#     sudo /opt/stage3-runner/runner/enter_key.sh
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
if [ -n "$old" ]; then
    answer=$(status "$old")
    case $answer in
    200) echo "The API accepts the present key (status 200). It stays."; exit 0 ;;
    401 | 403) echo "The API refuses the present key (status $answer)." ;;
    *) echo "The API gave no clear answer (status $answer). Try again later."; exit 1 ;;
    esac
fi
while :; do
    echo "Paste the NEW key and press Enter. Nothing will appear while you paste. Ctrl-C stops."
    read -rsp "Key: " value </dev/tty; echo
    value=${value%$'\r'}
    if [[ ! $value =~ ^sk-ant-[A-Za-z0-9_-]+$ ]]; then
        echo "That is not a key: it must start with sk-ant- and hold no space."
    elif [ "$value" = "$old" ]; then
        echo "That is the key that the API refused."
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
