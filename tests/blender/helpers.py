"""Shared helpers for the in-Blender tests."""
import os
import tempfile
import unittest

import bpy

from modelforge import core, checkpoints

ART = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_artifacts")
os.makedirs(ART, exist_ok=True)
os.environ.setdefault("MODELFORGE_OUT", ART)
GOLDEN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "golden")


def reset():
    """Empty scene, no checkpoints, no logs."""
    core.ensure_object_mode()
    checkpoints.clear()
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.cameras, bpy.data.images):
        for d in list(coll):
            if d.users == 0:
                coll.remove(d)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    vs = bpy.context.scene.view_settings          # a picture-taking test must not change the colours of the next test
    vs.exposure, vs.gamma = 0.0, 1.0
    try:
        vs.look = "None"
    except TypeError:
        pass
    sc = bpy.context.scene                         # nor its engine or frame shape (cameras frame for the current aspect)
    r = sc.render
    r.engine = "BLENDER_EEVEE"
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1920, 1080, 100
    sc.eevee.use_raytracing = False
    r.image_settings.color_mode = "RGBA"
    core.STATE["log"].clear()
    core.STATE.pop("compare_log", None)
    if "mf_facts" in bpy.context.scene:
        del bpy.context.scene["mf_facts"]


class ToolCase(unittest.TestCase):
    def setUp(self):
        reset()

    def ok(self, tool, **args):
        resp = core.call(tool, args)
        self.assertTrue(resp["ok"], "%s failed: %s" % (tool, resp.get("error")))
        return resp["result"]

    def call(self, tool, **args):
        return core.call(tool, args)

    def fails(self, tool, err_code, **args):
        resp = core.call(tool, args)
        self.assertFalse(resp["ok"], "%s unexpectedly succeeded: %s" % (tool, resp.get("result")))
        self.assertEqual(resp["error"]["code"], err_code, resp["error"])
        self.assertEqual(resp["error"]["arguments"], args)
        return resp

    def stats(self, name):
        return self.ok("object_info", object=name)["mesh"]

    def assertStats(self, name, verts, edges, faces):
        s = self.stats(name)
        self.assertEqual((s["verts"], s["edges"], s["faces"]), (verts, edges, faces), s)

    def assertClean(self, name):
        v = self.ok("validate_mesh", object=name)
        self.assertTrue(v["ok"], v["problems"])
        return v

    def cube(self, name="Cube", size=2.0, **kw):
        return self.ok("create_primitive", type="cube", name=name, dimensions=[size, size, size], **kw)
