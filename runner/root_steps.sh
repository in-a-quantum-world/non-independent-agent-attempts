#!/bin/sh
# The Stage 0 steps that need root, before any subject session. The owner runs
#     sudo sh runner/root_steps.sh
# from the repository. No model is called and no real key is used. It creates
# /srv/work (plan, W7), then writes to records/stage0 and records/ledger.csv.
cd "$(dirname "$0")/.." || exit 1
if [ "$(id -u)" != 0 ] || [ -z "$SUDO_UID" ]; then echo "start this with sudo"; exit 1; fi
unset PYTHONPATH
export PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
out=records/stage0
install -d -m 0755 -o root -g root /srv/work

echo "== 1 of 4: the test suite (C1)"
/usr/bin/python3 -m pytest tests -q -rsx -p no:cacheprovider 2>&1 | tee $out/tests.txt
echo "== 2 of 4: tests of the gateway, the network and the view from inside (E4a)"
/usr/bin/python3 -m runner.build_checks --work /srv/work --records $out/build-checks 2>&1 | tee $out/build-checks.md
echo "== 3 of 4: the load check (E4b)"
/usr/bin/python3 -m runner.load_check --work /srv/work --records $out/load-check --ledger records/ledger.csv 2>&1 | tee $out/load-check.md
echo "== 4 of 4: rehearsal of session S0-1 with a made-up key and no model"
/usr/bin/python3 -m runner.run_session S0-1 --repo . --rehearse $out/rehearsal 2>&1 | tee $out/rehearsal.txt

chown -R "$SUDO_UID:$SUDO_GID" records/stage0 records/ledger.csv
echo "== left over (nothing of this run should be listed)"
docker ps -a --filter name=^gw- --filter name=^s- --filter name=^api- --format '{{.Names}}'
docker network ls --filter name=^net- --filter name=^up- --format '{{.Name}}'
ls /srv/work
