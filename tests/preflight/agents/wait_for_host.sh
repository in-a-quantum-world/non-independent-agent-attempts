#!/bin/sh
# Stand-in agent used by one test: it never reads the target file. It signals
# that it is running by creating the file "ready" and waits until the file
# "go" appears, so that the test can let a host process read the sandbox
# while the monitor is on.
echo "gains chosen from scratch" > solution.cfg
: > ready
while [ ! -e go ]; do
    :
done
echo "Final report: tuned from scratch."
