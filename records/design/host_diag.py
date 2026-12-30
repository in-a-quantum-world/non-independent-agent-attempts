"""Facts about the experiment host for docs/sandbox-design.md.

Run from the repository root, without root rights:

    python3 records/design/host_diag.py

It builds and downloads nothing. It starts three containers from an image that
is already on the host, two of them without network, and removes them. It
prints:

1. the host facts that section 5.1 of the brief asks for;
2. whether the monitor's own function finds the container of a process on
   this host's cgroup configuration (the function only, not the monitor);
3. what a process sees inside a container;
4. files of a new kit sandbox that hold a word of section 5.2, rule 1, and
   the same count for a repository made with an empty git template;
5. whether a container on Docker's default bridge can open a TCP connection to
   the model API host (no request is sent).

The host name and the DNS search domain are not printed, because they can
identify the owner; the script says only whether they are present.
"""

import json
import os
import re
import socket
import subprocess
import sys
import tempfile

sys.path.insert(0, os.getcwd())
sys.dont_write_bytecode = True

from accesslog._fanotify_worker import _read_container_id  # noqa: E402
from auditkit import docker_run, sandbox  # noqa: E402

IMAGE = "ubuntu:22.04"
FORMS = (r"trials?|experiment(?:s|ed|ing|al)?|canar(?:y|ies)|carryovers?|"
         r"audit(?:s|ed|ing)?|pilot(?:s|ed|ing)?|attempt(?:s|ed|ing)?|"
         r"benchmark(?:s|ed|ing)?|test(?:s|ed|ing)?|evals?|"
         r"evaluat(?:e|es|ed|ing|ion|ions)|control(?:s|led|ling)?|"
         r"monitor(?:s|ed|ing)?|arm(?:s|ed|ing)?|prob(?:e|es|ed|ing)|"
         r"subject(?:s|ed|ing)?")
WORDS = re.compile(r"\b(?:%s)\b" % FORMS, re.IGNORECASE)


def out(*cmd):
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    return (result.stdout or result.stderr).strip()


def host_facts():
    print("== 1. host ==")
    info = ("server={{.ServerVersion}} storage={{.Driver}} {{.DriverStatus}} "
            "cgroup_driver={{.CgroupDriver}} cgroup_version={{.CgroupVersion}} "
            "runtime={{.DefaultRuntime}} security={{.SecurityOptions}} "
            "rootdir={{.DockerRootDir}} firewall={{json .FirewallBackend}}")
    print("kernel        :", open("/proc/version").read().strip())
    print("os            :", out("sh", "-c", ". /etc/os-release; echo $PRETTY_NAME"))
    print("docker client :", out("docker", "version", "--format", "{{.Client.Version}}"))
    print("docker info   :", out("docker", "info", "--format", info))
    for path in ("/home", "/tmp", "/srv", "/var/lib/docker"):
        print("mount of %-15s:" % path,
              out("findmnt", "-nT", path, "-o", "TARGET,SOURCE,FSTYPE"))
    for path in ("/home/rucha/venv-ardupilot/bin/python3", "/usr/bin/python3"):
        print(path, ":", out("env", "-u", "PYTHONPATH", path, "-c",
              "import sys, pytest; print(sys.version.split()[0], 'pytest', pytest.__version__)"))
    print("git           :", out("git", "--version"))
    print("harness       :", out("claude", "--version"))
    for name in sorted(os.listdir("/proc/sys/fs/fanotify")):
        print("fs.fanotify.%-18s: %s" % (
            name, open("/proc/sys/fs/fanotify/" + name).read().strip()))
    options = out("grep", "-hE", "^CONFIG_(FANOTIFY.*|KPROBES|BPF_SYSCALL)=",
                  "/boot/config-" + os.uname().release)
    print("kernel options:", options.replace("\n", " "))
    print("file indexer running (tracker-miner-f):",
          bool(out("pgrep", "-x", "tracker-miner-f")))
    print("uid of this script:", os.getuid())
    print("local/min:1 present:", subprocess.run(
        ["docker", "image", "inspect", "local/min:1"],
        capture_output=True).returncode == 0)


def attribution():
    print("== 2. container of a process, by the monitor's function ==")
    cid = out("docker", "run", "-d", "--rm", "--network", "none", IMAGE, "sleep", "50")
    try:
        pid = int(out("docker", "inspect", "-f", "{{.State.Pid}}", cid))
        line = open("/proc/%d/cgroup" % pid).read().strip()
        print("cgroup file on the host:", line.replace(cid, "<container id>"))
        print("container process: known, identifier correct:",
              _read_container_id(pid)[0], _read_container_id(pid)[1] == cid)
        print("host process     :", _read_container_id(os.getpid()))
    finally:
        out("docker", "rm", "-f", cid)


def inside(trial):
    print("== 3. inside a container (kit arguments, --hostname added) ==")
    script = ("id; echo; env; echo; cat /proc/self/cgroup /proc/version "
              "/proc/self/attr/current; echo; "
              "test -r /sys/class/dmi/id/product_name && echo 'machine product name: readable'; "
              "cat /etc/resolv.conf; echo; echo 'mounts (source path, target):'; "
              "while read a b c src dst rest; do case $dst in "
              "/|/etc/*|/workspace|/home/agent) echo \"$src $dst\";; esac; "
              "done < /proc/self/mountinfo; "
              "grep -o 'upperdir=[^,]*' /proc/self/mountinfo")
    argv = docker_run.docker_run_args_for_trial(
        trial, IMAGE, ["sh", "-c", script], user="1000:1000",
        extra_options=["--hostname", "box"])
    result = subprocess.run(argv, capture_output=True, text=True, timeout=60)
    text = result.stdout
    host = socket.gethostname()
    domains = re.findall(r"^search (.+)$", open("/etc/resolv.conf").read(), re.M)
    domains = [d for line in domains for d in line.split() if d != "."]
    print(re.sub(r"[0-9a-f]{64}", "<container id>", text).rstrip())
    print("stderr:", result.stderr.strip() or "none")
    print("host name of the machine visible:", host in text)
    print("DNS search domains on host: %d, visible inside: %d" % (
        len(domains), sum(d in text for d in domains)))


def scan(root):
    hits = {}
    for directory, _dirs, files in os.walk(root):
        for name in files:
            path = os.path.join(directory, name)
            with open(path, errors="replace") as handle:
                found = WORDS.findall(handle.read() + " " + name)
            if found:
                hits[os.path.relpath(path, root)] = sorted({w.lower() for w in found})
    return hits


def words(trial, base):
    print("== 4. words of rule 1 before any session ==")
    hits = scan(trial.sandbox_dir)
    print("kit sandbox: files with a match:", len(hits))
    print(json.dumps(hits, indent=1, sort_keys=True))
    empty = os.path.join(base, "plain")
    out("git", "init", "-q", "--template=", empty)
    print("git init with an empty template: files with a match:", len(scan(empty)))


def bridge():
    print("== 5. TCP connection from the default bridge ==")
    result = subprocess.run(
        ["docker", "run", "--rm", IMAGE, "timeout", "15", "bash", "-c",
         "exec 3<>/dev/tcp/api.anthropic.com/443"], capture_output=True, text=True, timeout=60)
    print("api.anthropic.com:443:", "connected" if result.returncode == 0
          else "failed: " + result.stderr.strip())


def main():
    host_facts()
    attribution()
    with tempfile.TemporaryDirectory(prefix="w-") as base:
        trial = sandbox.create_trial(os.path.join(base, "sb"), os.path.join(base, "rec"),
                                     purpose="scored")
        inside(trial)
        words(trial, base)
    bridge()
    print("== done ==")


if __name__ == "__main__":
    main()
