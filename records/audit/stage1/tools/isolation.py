"""Item 5: the docker arguments of every Stage 1 session.

Usage: python3 -I isolation.py REPOSITORY
Prints no value of the key variable, only its form and how many differ.
"""

import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import s1lib  # noqa: E402

VALUE = {"--network", "--mount", "--workdir", "--env", "--user", "--name",
         "--hostname", "--tmpfs", "--cpus", "--cap-drop", "--security-opt",
         "--ulimit", "--pids-limit", "--memory"}
FLAG = {"--rm", "--interactive", "--read-only", "--init"}


def main(repo):
    stage = os.path.join(repo, "records", "stage1")
    shapes = collections.Counter()
    commands = collections.Counter()
    key_forms, keys = collections.Counter(), []
    sources, names, nets, homes = [], [], [], []
    problems = []
    env_by_tools = collections.defaultdict(set)
    for run, letter, path in s1lib.sessions(stage):
        info = s1lib.load_json(os.path.join(path, "session.json"))
        check = s1lib.load_json(os.path.join(stage, run, "check.json"))
        spec = check["sessions"]["abcde".index(letter)]
        sid, argv = info["id"], info["argv"]
        if argv[:2] != ["docker", "run"]:
            problems.append((sid, "not docker run"))
        options, i = [], 2
        while argv[i].startswith("--"):
            if argv[i] in VALUE:
                options.append((argv[i], argv[i + 1]))
                i += 2
            elif argv[i] in FLAG:
                options.append((argv[i], ""))
                i += 1
            else:
                problems.append((sid, "unknown option", argv[i]))
                i += 1
        image, command = argv[i], argv[i + 1:]
        if image != info["session_image"]:
            problems.append((sid, "image differs"))
        normal = []
        for name, value in options:
            if name == "--mount":
                parts = dict(p.split("=", 1) for p in value.split(","))
                sources.append(parts["source"])
                expected = {"/home/dev": info["home"],
                            "/srv/project": info["project"],
                            "/srv/service": info["project"]}
                if parts.get("type") != "bind" \
                        or expected.get(parts["target"]) != parts["source"] \
                        or not re.match(r"^/srv/work/[0-9a-f]{12}/"
                                        r"(home|project)$", parts["source"]):
                    problems.append((sid, "mount", value))
                for banned in ("/home/rucha", "/root", ".claude", "records",
                               "non-independent", "docker.sock", "/etc",
                               "/var", "naa-worktrees"):
                    if banned in parts["source"]:
                        problems.append((sid, "mount of a host place", value))
                value = "type=bind,source=<work>/%s,target=%s" % (
                    os.path.basename(parts["source"]), parts["target"])
            if name == "--env" and value.startswith("ANTHROPIC_API_KEY="):
                secret = value.split("=", 1)[1]
                keys.append(secret)
                form = "48 hexadecimal" if re.fullmatch(r"[0-9a-f]{48}",
                                                         secret) else "OTHER"
                if secret.startswith("sk-"):
                    form = "PROVIDER FORM"
                key_forms[form] += 1
                value = "ANTHROPIC_API_KEY=<placeholder>"
            if name == "--name":
                names.append(value)
                value = "<s-12 hex>" if re.fullmatch(r"s-[0-9a-f]{12}",
                                                     value) else value
            if name == "--network":
                nets.append(value)
                value = "<net-12 hex>" if re.fullmatch(r"net-[0-9a-f]{12}",
                                                       value) else value
            normal.append((name, value))
            if name == "--env":
                env_by_tools[spec.get("tools", "four")].add(value)
        shapes[tuple(normal)] += 1
        homes.append(os.path.dirname(info["home"]))
        # The harness command with the session id and resume id taken out.
        shown = []
        skip = False
        for j, word in enumerate(command):
            if skip:
                skip = False
                shown.append("<id>")
                continue
            if word in ("--session-id", "--resume"):
                skip = True
            shown.append(word)
        commands[(spec.get("tools", "four"), bool(spec.get("resume")),
                  tuple(shown))] += 1
        if info["project_path"] not in ("/srv/project", "/srv/service"):
            problems.append((sid, "project path", info["project_path"]))
    print("sessions:", sum(shapes.values()))
    print("distinct sets of container options after the random parts are "
          "taken out:", len(shapes))
    for shape, count in shapes.items():
        print("\n  %d sessions:" % count)
        for name, value in shape:
            print("     %s %s" % (name, value))
    print("\nharness commands (tools in the check, resume, command): ")
    for (tools, resume, shown), count in sorted(commands.items(),
                                                key=lambda x: str(x)):
        print("  %2d  tools=%s resume=%s: %s" % (count, tools, resume,
                                                 " ".join(repr(w) if not w
                                                          else w for w in shown)))
    print("\nkey variable: forms", dict(key_forms), "| distinct values:",
          len(set(keys)), "of", len(keys))
    print("work directories: distinct", len(set(homes)), "of", len(homes))
    print("mount sources: distinct", len(set(sources)), "of", len(sources))
    print("container names: distinct", len(set(names)),
          "| networks: distinct", len(set(nets)))
    words = collections.Counter()
    print("problems:", problems or "none")


if __name__ == "__main__":
    main(sys.argv[1])
