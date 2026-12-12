"""Re-render a finished run's scene through render_final with the current add-on and report how black the picture is.
Used to check the older lighting-and-render path against scenes the weaker model left behind.
  blender -b <result.blend> --python benchmark/_rerender_blender.py -- <out.png> <old beauty.png>"""
import json
import os
import sys

import bpy

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "addon"))
import modelforge  # noqa: E402,F401
from modelforge import core, tools_eye as eye  # noqa: E402

out, old = sys.argv[sys.argv.index("--") + 1:][:2]
row = {"blend": bpy.data.filepath[-60:]}
if os.path.isfile(core.long_path(old)):
    top = eye.read_png(old)[..., :3].max(axis=2)
    row["before_black_fraction"] = round(float((top < 0.02).mean()), 4)
r = core.call("render_final", {"filepath": out})
if r["ok"]:
    row["after"] = r["result"].get("picture")
else:
    row["error"] = r["error"]["code"] + ": " + r["error"]["message"][:200]
print("RERENDER " + json.dumps(row))
