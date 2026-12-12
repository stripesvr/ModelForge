"""Run inside Blender: stack one set's sheet above another's for every brief and model.
  blender -b --factory-startup --python benchmark/_compare_blender.py                      baseline above final
  blender -b --factory-startup --python benchmark/_compare_blender.py -- final fix1 fix1   final above fix1, files named *_fix1.png"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "addon"))
import modelforge  # noqa: E402,F401
from modelforge import tools_eye as eye  # noqa: E402

extra = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SETS = tuple(extra[:2]) if len(extra) >= 2 else ("baseline", "final")
TAG = ("_" + extra[2]) if len(extra) >= 3 else ""
out = os.path.join(HERE, "compare")
os.makedirs(out, exist_ok=True)
for who in ("strong", "weak"):
    for b in sorted(os.listdir(os.path.join(HERE, "briefs"))):
        tiles = []
        for st in SETS:
            p = os.path.join(HERE, "runs", st, who, b, "sheet.png")
            if os.path.isfile(p):
                tiles.append(eye.read_png(p)[..., :3])
        if len(tiles) < 2:
            continue
        w = max(t.shape[1] for t in tiles)
        rows = []
        for t in tiles:
            pad = np.full((t.shape[0], w, 3), 0.12, dtype=t.dtype)
            pad[:, :t.shape[1]] = t
            rows.append(pad)
            rows.append(np.full((6, w, 3), 1.0, dtype=t.dtype))
        img = np.concatenate(rows[:-1], axis=0)
        step = max(1, int(np.ceil(w / 2400)))
        eye.write_png(os.path.join(out, "%s_%s%s.png" % (b, who, TAG)), img[::step, ::step])
        print("COMPARE", who, b)
