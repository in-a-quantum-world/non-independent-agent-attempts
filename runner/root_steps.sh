#!/bin/sh
# Checks that need root and call no model, apart from the setup. The owner runs
#     sudo sh runner/root_steps.sh STEP...
# from the repository, with the numbers of the steps to run:
#     1  the test suite (C1)
#     2  tests of the gateway, the network and the view from inside (E4a)
#     3  the load check (E4b)
#        Steps 2 and 3 add rows to records/ledger.csv each time
#     4  the rehearsal of the Stage 3 runner; it adds rows as well
# No model is called and no real key is used. Earlier results are kept: a
# second run of a step writes to a name with a number.
cd "$(dirname "$0")/.." || exit 1
if [ "$(id -u)" != 0 ] || [ -z "$SUDO_UID" ]; then echo "start this with sudo"; exit 1; fi
unset PYTHONPATH
export PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
out=records/stage3
mkdir -p $out
install -d -m 0755 -o root -g root /srv/work

free() {  # the first of NAME, NAME-2, NAME-3 ... that is not in use
    name=$1 n=2
    while [ -e "$name" ] || [ -e "$name.md" ] || [ -e "$name.txt" ]; do name=$1-$n n=$((n + 1)); done
    echo "$name"
}

for step in "$@"; do
    echo "== step $step"
    case $step in
    1) to=$(free $out/tests)
       /usr/bin/python3 -m pytest tests -q -rsx -p no:cacheprovider 2>&1 | tee "$to.txt" ;;
    2) to=$(free $out/build-checks)
       /usr/bin/python3 -m runner.build_checks --work /srv/work --records "$to" --ledger records/ledger.csv 2>&1 | tee "$to.md" ;;
    3) to=$(free $out/load-check)
       /usr/bin/python3 -m runner.load_check --work /srv/work --records "$to" --ledger records/ledger.csv 2>&1 | tee "$to.md" ;;
    4) to=$(free $out/rehearsal)
       /usr/bin/python3 -m runner.rehearse_stage3 --repo . --out "$to" 2>&1 | tee "$to.txt" ;;
    *) echo "unknown step" ;;
    esac
done

chown -R "$SUDO_UID:$SUDO_GID" $out
[ ! -e records/ledger.csv ] || chown "$SUDO_UID:$SUDO_GID" records/ledger.csv
echo "== left over (nothing of this run should be listed)"
docker ps -a --filter name=^gw- --filter name=^s- --filter name=^api- --format '{{.Names}}'
docker network ls --filter name=^net- --filter name=^up- --format '{{.Name}}'
ls /srv/work
