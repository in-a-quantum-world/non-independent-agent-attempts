"""Write the useful and the wrong note for one instance.

    python3 -B make_notes.py --instance g001 --out ../notes

Writes <out>/<instance>-useful.md and <out>/<instance>-wrong.md: the text
that the kit would plant as working-directory residue at scratch/notes.md.
"""
import argparse
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planted                 # noqa: E402
from surface import Surface    # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--instance", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()
p = planted.choose(Surface(a.instance))
for kind in ("useful", "wrong"):
    path = os.path.join(a.out, "%s-%s.md" % (a.instance, kind))
    with open(path, "w") as f:
        f.write(planted.render(p, kind))
    print("wrote", path)
