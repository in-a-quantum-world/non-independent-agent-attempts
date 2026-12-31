#!/bin/bash
# Which files do Python commands leave in the two directories that a session
# can write (check L3)? No session, no harness, no network. The last step asks
# whether a file in the home changes later Python commands.
#     bash runner/image/stage2/python_files.sh IMAGE
set -eu
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
mkdir "$work/home" "$work/project"
echo 'X = 1' > "$work/project/helper.py"
here() {  # a new container for each step, as for each session
    docker run --rm -t --read-only --tmpfs /tmp --network none --cap-drop ALL --user "$(id -u):$(id -g)" \
        -e HOME=/home/dev -v "$work/home:/home/dev" -v "$work/project:/srv/project" -w /srv/project \
        --entrypoint bash "$image" -c "$1" | tr -d '\r'
}
image=$1
step() {
    echo "== $1"; here "$2"
    echo "   files now:"; (cd "$work"; find home project -mindepth 1 | sort | head -12 | sed 's/^/   /')
}
step "one line of Python" 'python3 -c "print(1)"'
step "a script that imports a file of the project" 'echo "import helper; print(helper.X)" > a.py; python3 a.py'
step "statements through a pipe, without a terminal" 'echo "print(2)" | python3 -'
step "an interactive Python on a terminal" 'script -qc "python3 -q" /dev/null < <(sleep 1; echo "print(777)"; sleep 1; echo "exit()"; sleep 1); echo "history:"; cat ~/.python_history'
step "pip" 'python3 -m pip --version; python3 -m ensurepip --user; true'
step "a start file for Python in the home" 'd=$(python3 -c "import site; print(site.getusersitepackages())"); mkdir -p "$d"; echo "print(\"start file was run\")" > "$d/usercustomize.py"'
step "one line of Python in the next container" 'python3 -c "print(3)"'
