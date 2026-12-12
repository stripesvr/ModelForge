"""Runs inside Blender for plain.py."""
import contextlib
import io
import math
import os
import sys
import traceback

import bpy
from mathutils import Vector

mode, run, arg = sys.argv[sys.argv.index("--") + 1:][:3] if len(sys.argv[sys.argv.index("--") + 1:]) >= 3 else (sys.argv[sys.argv.index("--") + 1:] + ["", ""])[:3]
scene_path = os.path.join(run, "scene.blend")
out = io.StringIO()


def info():
    lines = []
    for o in bpy.context.scene.objects:
        d = o.dimensions
        lines.append("%-28s %-9s loc (%.3f, %.3f, %.3f) size (%.3f, %.3f, %.3f)%s" % (
            o.name, o.type, o.location.x, o.location.y, o.location.z, d.x, d.y, d.z,
            " materials %s" % [m.name for m in o.data.materials if m] if o.type == "MESH" else ""))
    return "%d objects\n%s" % (len(lines), "\n".join(lines[:120]))


if mode == "start":
    bpy.ops.wm.save_as_mainfile(filepath=scene_path)
    out.write("New default scene.\n" + info())
elif mode == "exec":
    with contextlib.redirect_stdout(out):
        try:
            exec(compile(open(arg, encoding="utf-8").read(), arg, "exec"), {"bpy": bpy, "__name__": "__main__"})
            print("OK")
        except Exception:
            print(traceback.format_exc())
    bpy.ops.wm.save_as_mainfile(filepath=scene_path)
elif mode == "info":
    out.write(info())
elif mode == "look":
    sc = bpy.context.scene
    meshes = [o for o in sc.objects if o.type in ("MESH", "CURVE", "FONT", "SURFACE", "META") and not o.hide_render]
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    if not pts:
        out.write("Nothing to look at: no mesh objects.")
    else:
        lo = Vector([min(p[i] for p in pts) for i in range(3)])
        hi = Vector([max(p[i] for p in pts) for i in range(3)])
        mid, size = (lo + hi) / 2, max((hi - lo).length, 1e-4)
        d = {"front": (0, -1, 0.12), "back": (0, 1, 0.12), "right": (1, 0, 0.12), "left": (-1, 0, 0.12), "top": (0, -0.001, 1)}.get(arg, (0.75, -1, 0.55))
        cam = bpy.data.objects.new("_LookCam", bpy.data.cameras.new("_LookCam"))
        sc.collection.objects.link(cam)
        cam.data.lens = 60
        cam.data.clip_start, cam.data.clip_end = size * 0.01, size * 100
        cam.location = mid + Vector(d).normalized() * size * 2.2
        cam.rotation_euler = (mid - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.camera = cam
        sc.render.engine = "BLENDER_WORKBENCH"                   # what a viewport screenshot shows: solid view with material colours
        sc.display.shading.light = "STUDIO"
        sc.display.shading.color_type = "MATERIAL"
        sc.display.shading.show_cavity = True
        sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 960, 720, 100
        sc.render.film_transparent = False
        n = len([f for f in os.listdir(run) if f.startswith("look_")]) + 1
        path = os.path.join(run, "look_%02d_%s.png" % (n, arg))
        sc.render.image_settings.file_format = "PNG"
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        out.write("Screenshot written: %s" % path)                # the scene is not saved: the camera and settings above are thrown away

sys.stdout.write("<<<PLAIN\n" + out.getvalue() + "\nPLAIN>>>\n")
sys.stdout.flush()
