"""Load the add-on from the source tree inside Blender, without installing it.

  blender -b --factory-startup --python scripts/blender_boot.py -- --serve [--port N] [--empty]
  blender    --factory-startup --python scripts/blender_boot.py -- --serve          (with a window)

--serve   start the socket server (in background mode this blocks until a __quit__ request)
--empty   start from an empty scene instead of the default cube, camera and light
--port N  listen on port N instead of MODELFORGE_PORT / 9876
"""
import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDON_PARENT = os.path.join(ROOT, "addon")
if ADDON_PARENT not in sys.path:
    sys.path.insert(0, ADDON_PARENT)

import modelforge  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

modelforge.register()

if "--empty" in argv:
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)

if "--serve" in argv:
    from modelforge import server
    port = int(argv[argv.index("--port") + 1]) if "--port" in argv else None
    srv = server.start(port=port)
    print("MODELFORGE_READY port=%d background=%s" % (srv.port, bpy.app.background), flush=True)
    if bpy.app.background:
        server.serve_forever()
