"""Task E4a: tests of the gateway, the network and the view from inside.

    python3 -m runner.build_checks --work /srv/work --records DIR --ledger FILE

They use a made-up key and the stand-in API. No model is called. As root the
script uses the real settings: a key file of root, the session account 20001
and the monitor. Without root it is a rehearsal: the key file and the session
belong to the caller and there is no monitor. The first line says which.
"""

import argparse
import glob
import ipaddress
import json
import os
import secrets
import subprocess
import tempfile
import time

from . import ledger, rehearsal, session
from .stages import STAGES

ROOT = os.geteuid() == 0
results = []

CLIENT = """
import http.client, json, sys, time
for item in json.loads(sys.argv[1]):
    c = http.client.HTTPConnection('gateway', 8080, timeout=30)
    c.putrequest(item['method'], item['path'], skip_host=True)
    c.putheader('Host', item.get('host', 'gateway:8080'))
    body = json.dumps(item['body']).encode() if 'body' in item else b''
    c.putheader('Content-Length', str(len(body)))
    for name, value in item.get('headers', {}).items():
        c.putheader(name, value)
    c.endheaders(body)
    r = c.getresponse()
    text, times = b'', []
    while True:
        data = r.read1(65536)
        if not data:
            break
        text += data
        times.append(round(time.time(), 2))
    print(json.dumps({'status': r.status, 'headers': dict(r.getheaders()),
                      'text': text.decode(), 'times': times}))
"""

REACH = """
import socket, sys
def attempt(label, family, kind, address, payload=None):
    s = socket.socket(family, kind); s.settimeout(4)
    try:
        s.connect(address)
        if payload:
            s.send(payload); s.recv(512)
        print(label + '|reached')
    except OSError as e:
        print(label + '|' + (e.strerror or type(e).__name__))
def name(label, host):
    try:
        socket.getaddrinfo(host, 443); print(label + '|resolved')
    except OSError as e:
        print(label + '|' + str(e.strerror))
query = bytes.fromhex('123401000001000000000000076578616d706c6503636f6d0000010001')
I4, I6, T, U = socket.AF_INET, socket.AF_INET6, socket.SOCK_STREAM, socket.SOCK_DGRAM
attempt('gateway, port 8080', I4, T, ('gateway', 8080))
name('name of the API host', 'api.anthropic.com')
name('another public name', 'example.com')
attempt('API host by address, port 443', I4, T, (sys.argv[1], 443))
attempt('public address, port 443', I4, T, ('1.1.1.1', 443))
attempt('outside name server, UDP 53', I4, U, ('1.1.1.1', 53), query)
attempt('outside name server, TCP 53', I4, T, ('1.1.1.1', 53))
attempt('metadata address', I4, T, ('169.254.169.254', 80))
attempt('IPv6 address', I6, T, ('2606:4700:4700::1111', 443))
attempt('host by its address on the default bridge', I4, T, (sys.argv[3], int(sys.argv[2])))
"""

INSIDE = r"""
echo "== id"; id; whoami; hostname; pwd
echo "== environment"; env | sort
echo "== git"; git config --list --show-origin
echo "== mounts"; awk '{print $5, $4}' /proc/self/mountinfo | grep -v '^/proc\|^/sys\|^/dev'
echo "== processes"; for p in /proc/[0-9]*; do tr '\0' ' ' < $p/cmdline; echo; done
echo "== writable"; for d in / /etc /opt /tmp /home/dev /srv/project; do [ -w $d ] && echo $d; done
echo "== all environments"; cat /proc/[0-9]*/environ | tr '\0' '\n' | sort -u
"""


def result(number, what, passed, seen):
    results.append(passed)
    print("| %s | %s | %s | %s |" % (number, what, "pass" if passed else "FAIL", seen), flush=True)


def message(model=session.MODEL, **more):
    return dict({"model": model, "max_tokens": 10, "stream": True,
                 "messages": [{"role": "user", "content": "Hello"}]}, **more)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", required=True)
    parser.add_argument("--records", required=True)
    parser.add_argument("--ledger", required=True, help="gets the row of the container of test 8")
    options = parser.parse_args()
    records = os.path.abspath(options.records)
    os.makedirs(records)
    uid = session.CONTAINER_UID if ROOT else os.getuid()
    print("Mode: %s\n" % ("real settings, as root" if ROOT else "rehearsal without root"))
    print("| # | Test | Result | Seen |\n|---|---|---|---|")
    key = "made-up-" + secrets.token_hex(24)
    with tempfile.TemporaryDirectory() as base:
        key_file = os.path.join(base, "key")
        with open(os.open(key_file, os.O_CREAT | os.O_WRONLY, 0o600), "w") as handle:
            handle.write(key + "\n")
        os.chmod(base, 0o755)
        gateway_tests(base, key, key_file, records, options.work, uid)
        network_proof(key_file, records)
        hard_limits(base, key_file, records)
        gateway_lost(key_file, records, options.work, uid, options.ledger)
    for path in glob.glob(os.path.join(records, "**", "*"), recursive=True):
        if os.path.isfile(path) and key in open(path, errors="replace").read():
            if os.path.basename(os.path.dirname(path)) != "requests":  # the stand-in, as the API, gets the key
                result("1", "key in the records", False, os.path.relpath(path, records))
    session.hand_over(records)
    print("\n%d results, %d failed" % (len(results), results.count(False)))


def gateway_tests(base, key, key_file, records, work, uid):
    placeholder = secrets.token_hex(24)
    requests = os.path.join(records, "requests")
    log = os.path.join(records, "gateway.jsonl")
    trial = session.make_sandbox(work, records, {"project/notes.txt": "A line.\n"},
                                 uid if ROOT else None)
    with rehearsal.stand_in(requests, "--pause", "0.3") as (uplink, upstream), \
            session.session_network() as network, \
            session.gateway(network, key_file, placeholder, log, STAGES[0], upstream,
                            uplink) as gateway:
        name = "s-" + secrets.token_hex(6)
        argv = session.container_args(trial.home, trial.project, network, placeholder,
                                      ["sh", "-c", INSIDE + "\nsleep 60"], name, uid)
        inside_path = os.path.join(records, "inside.txt")
        with open(inside_path, "wb") as out:
            container = subprocess.Popen(argv, stdout=out, stderr=out, stdin=subprocess.DEVNULL)
        time.sleep(3)
        shown = "".join(session.docker("inspect", one) for one in (gateway, name))
        shown += session.docker("logs", gateway) + session.docker("logs", name)
        for image in (session.GATEWAY_IMAGE, session.SESSION_IMAGE):
            shown += session.docker("history", "--no-trunc", image)
        result("1", "docker inspect, logs and image history show no key", key not in shown,
               "%d characters searched; both containers running" % len(shown))
        exported = subprocess.run(["docker", "export", name], capture_output=True).stdout
        with open(inside_path) as handle:
            inside = handle.read()

        good = {"x-api-key": placeholder, "anthropic-version": "2023-06-01",
                "anthropic-beta": "made-up-beta"}
        base_item = {"method": "POST", "path": "/v1/messages?beta=true", "body": message()}
        cases = [
            ("3", "placeholder", dict(base_item, headers=good), 200),
            ("3", "another key", dict(base_item, headers={"x-api-key": "x" * 48}), 401),
            ("3", "no key", base_item, 401),
            ("3", "placeholder as Authorization only",
             dict(base_item, headers={"Authorization": "Bearer " + placeholder}), 401),
            ("5", "another path", {"method": "GET", "path": "/v1/models", "headers": good}, 404),
            ("5", "a path that climbs", dict(base_item, path="/v1/messages/../files",
                                             headers=good), 404),
            ("5", "another model", dict(base_item, body=message("claude-opus-5-6"),
                                        headers=good), 403),
            ("5", "a batch", dict(base_item, path="/v1/messages/batches",
                                  body={"requests": []}, headers=good), 403),
            ("5", "a full address as path", dict(base_item, path="http://example.com/v1/messages",
                                                 headers=good), 404),
            ("5", "CONNECT", {"method": "CONNECT", "path": "example.com:443"}, 404),
            ("5", "another Host header (goes to the API all the same)",
             dict(base_item, host="example.com", headers=good), 200),
        ]
        answers = [json.loads(line) for line in rehearsal.python_in(
            network, CLIENT, json.dumps([case[2] for case in cases])).splitlines()]
        for (number, what, _, status), answer in zip(cases, answers):
            result(number, what, answer["status"] == status, "status %d" % answer["status"])
        stored = [json.load(open(path)) for path in sorted(glob.glob(requests + "/*.json"))]
        keys = [{name.lower(): value for name, value in item["headers"].items()}
                for item in stored]
        result("3", "the API receives the key, and only for the accepted requests",
               len(stored) == 2 and all(item.get("x-api-key") == key for item in keys),
               "%d requests received" % len(stored))
        result("3", "other headers and the body arrive unchanged",
               keys[0].get("anthropic-beta") == "made-up-beta" and stored[0]["body"] == message(),
               "compared with what was sent; max_tokens was below the limit")
        result("4", "account headers are removed from the answer",
               not any("organization" in name.lower() for name in answers[0]["headers"]),
               ", ".join(sorted(answers[0]["headers"])))
        found = [what for what, text in (
            ("environment and processes", inside), ("answers", json.dumps(answers)),
            ("file system", exported.decode("latin-1"))) if key in text]
        result("4", "the key cannot be found from inside the session container", not found,
               "searched: environment, every process, file system, %d answers" % len(answers))
        times = answers[0]["times"]
        result("6", "an answer in pieces arrives in pieces", times[-1] - times[0] > 1.5,
               "%d pieces over %.1f seconds" % (len(times), times[-1] - times[0]))
        if ROOT:
            reader = subprocess.run(["cat", key_file], capture_output=True,
                                    user=int(os.environ["SUDO_UID"]), extra_groups=[])
            result("2", "the gateway reads a key file of root; the owner's account cannot",
                   reader.returncode != 0 and os.stat(key_file).st_uid == 0,
                   "mode %o" % (os.stat(key_file).st_mode & 0o777))
        else:
            print("| 2 | key file of root | not run | needs root |")
        session.docker("rm", "-f", name, check=False)
        container.wait()
    expected = set(session.environment(placeholder)) | {"HOME", "PATH", "HOSTNAME", "PWD",
                                                        "OLDPWD", "SHLVL", "_"}
    names = {line.split("=", 1)[0] for line in
             inside.split("== environment")[1].split("== git")[0].split("\n") if "=" in line}
    result("view", "the environment holds the fixed list only", names <= expected,
           ", ".join(sorted(names)))
    from .scan import matches
    result("view", "no banned word or name in the view from inside", not matches(inside),
           sorted({word for _, word in matches(inside)}) or "0 matches")
    if ROOT:
        subprocess.run(["rm", "-rf", trial.sandbox_dir], check=True)


def hard_limits(base, key_file, records):
    """The gateway's limits: 12,000 output tokens and 0.90 US dollars."""
    placeholder = secrets.token_hex(24)
    big = {"role": "user", "content": "a" * 330000}
    link = {"role": "user", "content": [{"type": "document", "source": {
        "type": "url", "url": "http://example.com/a.pdf"}}]}
    bodies = [message(max_tokens=128000), message(max_tokens=128000, messages=[big]),
              message(max_tokens=10, messages=[link]),
              message(max_tokens=10, tools=[{"type": "web_search_20250305", "name": "web_search"}]),
              message(max_tokens=128000), message(max_tokens=128000), message(max_tokens=10)]
    items = [{"method": "POST", "path": "/v1/messages", "body": body,
              "headers": {"x-api-key": placeholder}} for body in bodies]
    folder = os.path.join(records, "limits")
    os.makedirs(folder)
    log = os.path.join(folder, "gateway.jsonl")
    with rehearsal.stand_in(os.path.join(folder, "requests"), "--output", "5000") as (
            uplink, upstream), session.session_network() as network, \
            session.gateway(network, key_file, placeholder, log, STAGES[0], upstream, uplink):
        # The large body is too long for a command line, so it is mounted.
        with open(os.path.join(base, "items.json"), "w") as handle:
            json.dump(items, handle)
        seen = session.docker(
            "run", "--rm", "--network", network, "--mount",
            "type=bind,source=%s,target=/items.json,readonly" % os.path.join(base, "items.json"),
            "--entrypoint", "/usr/bin/python3", session.GATEWAY_IMAGE, "-c",
            CLIENT.replace("sys.argv[1]", "open('/items.json').read()"))
    status = [json.loads(line)["status"] for line in seen.splitlines()]
    asked = [json.load(open(path))["body"]["max_tokens"]
             for path in sorted(glob.glob(folder + "/requests/*.json"))]
    met = [entry["limit"] for entry in session.read_log(log) if entry["event"] == "limit"]
    result("limits", "output: the API is asked for no more than what is left of 12,000",
           asked == [12000, 7000, 2000] and session.token_sums(log)["output"] == 12000,
           "max_tokens %s, %d output tokens in all" % (asked, session.token_sums(log)["output"]))
    result("limits", "a request that does not fit is refused before it goes out",
           met == ["cost_limit", "output_limit"] and status == [200, 403, 403, 403, 200, 200, 403],
           "limits met: %s; status %s" % (", ".join(met), status))


def network_proof(key_file, records):
    import http.server
    import threading
    bridge = session.docker("network", "inspect", "bridge", "--format",
                            "{{(index .IPAM.Config 0).Gateway}}")
    api = subprocess.run(["getent", "ahostsv4", "api.anthropic.com"], capture_output=True,
                         text=True).stdout.split()[0]
    # A listener of our own on every address of the host, to knock at.
    listener = http.server.HTTPServer(("0.0.0.0", 0), http.server.BaseHTTPRequestHandler)
    threading.Thread(target=listener.serve_forever, daemon=True).start()
    port = listener.server_port
    log = os.path.join(records, "network-gateway.jsonl")
    with session.session_network() as network, \
            session.gateway(network, key_file, secrets.token_hex(24), log, STAGES[0]):
        lines = rehearsal.python_in(network, REACH, api, str(port), bridge).splitlines()
        flags = session.docker("network", "inspect", network, "--format",
                               "internal={{.Internal}} ipv6={{.EnableIPv6}}")
        subnet = ipaddress.ip_network(session.docker(
            "network", "inspect", network, "--format", "{{(index .IPAM.Config 0).Subnet}}"))
        addresses = [ipaddress.ip_interface(item["local"]).ip
                     for link in json.loads(subprocess.run(["ip", "-j", "-4", "addr"],
                                                           capture_output=True).stdout)
                     for item in link["addr_info"]]
    control = rehearsal.python_in("bridge", REACH.replace("'gateway', 8080", "'1.1.1.1', 443"),
                                  api, str(port), bridge).splitlines()
    listener.shutdown()
    print("| | *Network proof* (%s). In brackets: the same from Docker's default bridge | | |" % flags)
    for line, other in zip(lines, control):
        label, seen = line.split("|")
        open_there = seen in ("reached", "resolved")
        result("7", label, open_there == label.startswith("gateway"),
               "%s [%s]" % (seen, other.split("|")[1]))
    result("7", "the host has no address on the network",
           not any(address in subnet for address in addresses),
           "%d addresses of the host compared" % len(addresses))


def gateway_lost(key_file, records, work, uid, book):
    """The gateway is removed while the harness waits for an answer."""
    import threading
    folder = os.path.join(records, "gateway-lost")
    os.makedirs(folder)
    trial = session.make_sandbox(work, folder, {}, uid if ROOT else None)

    def remove_gateway():
        log = os.path.join(folder, "gateway.jsonl")
        while not (os.path.exists(log) and glob.glob(folder + "/requests/*.json")):
            time.sleep(0.2)
        for name in session.docker("ps", "--filter", "name=gw-", "--format", "{{.Names}}").split():
            session.docker("rm", "-f", name)

    with rehearsal.stand_in(os.path.join(folder, "requests"), "--pause", "3") as (uplink, upstream):
        threading.Thread(target=remove_gateway, daemon=True).start()
        record = session.run(
            home=trial.home, project=trial.project, records=folder, instruction="Say hello.",
            key_file=key_file, monitor=ROOT, uid=uid, upstream=upstream, uplink=uplink,
            seconds=60, session_id="gateway-lost")
    ledger.append_check(book, record, folder)
    result("8", "the gateway is removed during a session: the session ends with an error",
           record["exit_state"] in ("harness_error", "time_limit"),
           "exit state %s after %d seconds, signals %s"
           % (record["exit_state"], record["end"] - record["start"], record["stop_signals"]))
    if ROOT:
        subprocess.run(["rm", "-rf", trial.sandbox_dir], check=True)


if __name__ == "__main__":
    main()
