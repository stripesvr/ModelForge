"""Install the built add-on zip into this user's Blender, enable it and save the preferences.

  blender -b --python scripts/install_into_blender.py -- [port]

The port (default 9876) is stored in the add-on preferences; the MCP bridge must use the same one (MODELFORGE_PORT).
"""
import glob
import os
import sys

import bpy

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
zips = sorted(glob.glob(os.path.join(root, "dist", "modelforge-*.zip")))
if not zips:
    raise SystemExit("No dist/modelforge-*.zip: run python scripts/build.py first")
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
port = int(args[0]) if args else 9876

bpy.ops.preferences.addon_install(filepath=zips[-1], overwrite=True)
bpy.ops.preferences.addon_enable(module="modelforge")
prefs = bpy.context.preferences.addons["modelforge"].preferences
prefs.port = port
bpy.ops.wm.save_userpref()
import modelforge  # noqa: E402
print("MODELFORGE_INSTALLED version=%s port=%d from=%s into=%s" % (
    ".".join(str(v) for v in modelforge.bl_info["version"]), port, os.path.basename(zips[-1]), os.path.dirname(modelforge.__file__)))
