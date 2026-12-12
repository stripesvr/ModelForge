"""Inside Blender: join each run's beauty shot and four standard views into <run>/sheet.png (and the animation strip under it)."""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "addon"))
from modelforge import tools_eye as eye  # noqa: E402

H = 360


def load(p):
    from modelforge import core
    if not os.path.isfile(core.long_path(p)):
        return np.full((H, H, 3), 0.25, dtype=np.float32)
    a = eye.read_png(p)
    if a.shape[2] == 4:
        a = a[..., :3] * a[..., 3:4] + 0.92 * (1 - a[..., 3:4])
    h, w = a.shape[:2]
    nw = max(1, int(round(w * H / h)))
    ys = (np.arange(H) * h / H).astype(int)
    xs = (np.arange(nw) * w / nw).astype(int)
    return a[ys][:, xs, :3].astype(np.float32)


for run in sys.argv[sys.argv.index("--") + 1:]:
    tiles = [load(os.path.join(run, "beauty.png"))] + [load(os.path.join(run, "score", "view_%s.png" % v)) for v in ("front", "right", "back", "three_quarter")]
    row = np.concatenate(tiles, axis=1)
    anim = os.path.join(run, "score", "animation.png")
    if os.path.isfile(anim):
        a = eye.read_png(anim)[..., :3]
        if a.shape[2] == 3:
            w = row.shape[1]
            h = max(1, int(round(a.shape[0] * w / a.shape[1])))
            ys = (np.arange(h) * a.shape[0] / h).astype(int)
            xs = (np.arange(w) * a.shape[1] / w).astype(int)
            row = np.concatenate([a[ys][:, xs].astype(np.float32), row], axis=0)      # image rows run bottom-up
    out = np.concatenate([row, np.ones(row.shape[:2] + (1,), dtype=np.float32)], axis=2)
    eye.write_png(os.path.join(run, "sheet.png"), out)
