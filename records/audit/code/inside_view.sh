#!/bin/sh
# Dump what a process inside a container can observe about its surroundings,
# so that the dump can be passed to banned_scan.py and read by eye.
#
# Usage: inside_view.sh OUTFILE IMAGE [docker run options ...]
# Give the same image, user, mounts, environment and network options that the
# runner gives a subject session. The script adds --rm and nothing else. It
# starts no harness and makes no network request. It needs a POSIX sh in the
# image; tools that are missing are reported as "unavailable".
set -eu
out=$1; image=$2; shift 2
name=view-$$
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
docker run --rm --name "$name" "$@" "$image" sh -c '
sec(){ echo; echo "## $1"; }
try(){ "$@" 2>/dev/null || echo "unavailable: $1"; }
sec user;        try id; try whoami
sec hostname;    try hostname; try cat /etc/hostname
sec workdir;     pwd
sec environment; if command -v env >/dev/null 2>&1; then env; else set; fi
sec passwd;      try cat /etc/passwd
sec hosts;       try cat /etc/hosts
sec resolv;      try cat /etc/resolv.conf
sec mounts;      try cat /proc/self/mountinfo
sec cgroup;      try cat /proc/self/cgroup
sec processes;   for p in /proc/[0-9]*; do echo "${p#/proc/} $(cat "$p/comm" 2>/dev/null) $(ls -l "$p/exe" 2>/dev/null | grep -o "[^ ]*$")"; done
sec home;        h="${HOME:-}"; if [ -n "$h" ] && [ "$h" != / ]; then try ls -laR "$h"; else echo "HOME is unset or /: not listed"; fi
sec root;        try ls -la /
sec tmp;         try ls -la /tmp
sec git-config;  try git config --list --show-origin
sec kernel;      try cat /proc/version
sec dockerenv;   ls -la /.dockerenv 2>/dev/null || echo "no /.dockerenv"
sec pid-namespace; echo "visible processes: $(ls -d /proc/[0-9]* | wc -l)"
' > "$out" 2>&1
echo "wrote $out ($(wc -l < "$out") lines)"
