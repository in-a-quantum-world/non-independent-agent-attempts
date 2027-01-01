"""Run every check function in checks/ and print the result of each.

    python3 run_checks.py

A check is a function whose name starts with check_, in a file whose name
starts with check_. It fails by raising AssertionError. The exit status is
1 if a check fails.
"""
import importlib
import os
import sys

CHECKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checks")


def main():
    failed = 0
    count = 0
    for leaf in sorted(os.listdir(CHECKS)):
        if not (leaf.startswith("check_") and leaf.endswith(".py")):
            continue
        module = importlib.import_module("checks." + leaf[:-3])
        for name in sorted(vars(module)):
            if not name.startswith("check_"):
                continue
            count += 1
            try:
                getattr(module, name)()
                print("ok      %s.%s" % (module.__name__, name))
            except AssertionError as error:
                failed += 1
                print("FAILED  %s.%s: %s" % (module.__name__, name, error))
    print("%d checks, %d failed" % (count, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
