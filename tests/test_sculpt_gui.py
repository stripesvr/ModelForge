"""Native sculpt brushes and viewport capture need a Blender window (a real one, or xvfb on Linux).

Run with the project venv:  python -m unittest tests/test_sculpt_gui.py
Skipped with a reason when no display is available.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import BlenderServer, gui_unavailable_reason  # noqa: E402

REASON = gui_unavailable_reason()


@unittest.skipIf(REASON, REASON or "")
class NativeSculpt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blender = BlenderServer(gui=True)
        cls.c = cls.blender.client()

    @classmethod
    def tearDownClass(cls):
        cls.c.close()
        cls.blender.stop()

    def call(self, tool, **args):
        return self.c.call(tool, args)

    def ok(self, tool, **args):
        r = self.call(tool, **args)
        self.assertTrue(r["ok"], "%s failed: %s" % (tool, r.get("error")))
        return r["result"]

    def setUp(self):
        for o in self.ok("scene_summary")["objects"]:
            self.call("delete_object", object=o["name"])
        self.ok("create_primitive", type="uv_sphere", name="S", dimensions=[2, 2, 2], segments=48, rings=24)
        self.ok("voxel_remesh", object="S", voxel_size=0.06)

    def test_gui_is_detected(self):
        ping = self.c.call("__ping__")["result"]
        self.assertTrue(ping["gui"])
        self.assertFalse(ping["background"])

    def test_every_brush_preset_runs_natively(self):
        cases = [("draw", [[0, 0, 2], [0.2, 0, 2], [0.4, 0, 1.9]]), ("clay_strips", [[0, -1, 1], [0.2, -1, 1.1]]),
                 ("inflate", [[1, 0, 1], [1, 0.1, 1.1]]), ("smooth", [[0, 0, 2], [0.2, 0, 2]]),
                 ("crease", [[0, 1, 1], [0.2, 1, 1.2]]), ("pinch", [[0, 1, 1], [0.2, 1, 1.2]]),
                 ("flatten", [[0, 0, 2], [0.2, 0, 2]]), ("grab", [[-1, 0, 1], [-1, 0.4, 1]]),
                 ("snake_hook", [[0, -1, 1], [0.2, -1, 1.2], [0.4, -1, 1.5]])]
        for brush, pts in cases:
            r = self.ok("sculpt_stroke", object="S", brush=brush, points=pts, radius=0.25, strength=0.8, engine="native")
            self.assertEqual(r["engine"], "native", brush)
            self.assertGreater(r["moved_verts"], 0, brush)
            self.assertGreater(r["max_displacement"], 0.0005, brush)
            self.assertLess(r["max_displacement"], 0.8, brush)
        r = self.ok("sculpt_stroke", object="S", brush="mask", points=[[0, 0, 2], [0.2, 0, 2]], radius=0.25, strength=1.0, engine="native")
        self.assertGreater(r["masked_verts"], 0)
        v = self.ok("validate_mesh", object="S")
        self.assertTrue(v["watertight"])

    def test_draw_lands_where_asked_and_respects_direction_and_symmetry(self):
        before = self.ok("measure", kind="bounds", object="S")
        r = self.ok("sculpt_stroke", object="S", brush="draw", points=[[0.6, 0, 1.8], [0.62, 0.05, 1.79]], radius=0.25,
                    strength=1.0, symmetry=["X"], engine="native")
        after = self.ok("measure", kind="bounds", object="S")
        self.assertLess(abs(after["center"][0]), 0.01)          # mirrored: still centered in X
        self.assertGreater(r["moved_verts"], 20)
        sub = self.ok("sculpt_stroke", object="S", brush="draw", points=[[0, 0, 0], [0.05, 0, 0]], radius=0.3, strength=1.0,
                      direction="subtract", engine="native")
        self.assertGreater(self.ok("measure", kind="bounds", object="S")["min"][2], before["min"][2] + 0.004)

    def test_failed_and_undone_strokes_restore_exactly(self):
        before = self.ok("object_info", object="S")["bbox_world"]
        r = self.call("sculpt_stroke", object="S", brush="grab", points=[[-1, 0, 1], [-1.4, 0, 1]], radius=0.25, engine="native")
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["code"], "DRAG_ALONG_NORMAL")
        self.assertIn("numpy", r["error"]["hint"])
        auto = self.ok("sculpt_stroke", object="S", brush="grab", points=[[-1, 0, 1], [-1.4, 0, 1]], radius=0.25, engine="auto")
        self.assertEqual(auto["engine"], "numpy")
        self.ok("restore")
        self.assertEqual(self.ok("object_info", object="S")["bbox_world"], before)

    def test_dyntopo_block_out_to_voxel_cleanup(self):
        self.ok("sculpt_dyntopo", object="S", enabled=True, detail_size=0.03)
        r = self.ok("sculpt_stroke", object="S", brush="clay_strips", points=[[0, 0, 2], [0.3, 0, 1.95], [0.5, 0, 1.85]],
                    radius=0.2, strength=1.0, engine="native")
        self.assertGreater(r["topology_changed"]["verts_after"], r["topology_changed"]["verts_before"])
        v = self.ok("validate_mesh", object="S")
        self.assertTrue(v["watertight"])
        self.assertEqual(v["stats"]["quads"], 0)                 # dyntopo leaves triangles
        self.ok("sculpt_dyntopo", object="S", enabled=False)
        self.ok("voxel_remesh", object="S", voxel_size=0.05)
        v = self.ok("validate_mesh", object="S")
        self.assertTrue(v["ok"] and v["watertight"])
        self.assertGreater(v["stats"]["quad_ratio"], 0.9)
        self.assertGreaterEqual(v["score"], 95)

    def test_multires_stroke_edits_the_top_level(self):
        self.ok("create_primitive", type="cube", name="M", dimensions=[1, 1, 1], location=[4, 0, 0])
        self.ok("multires_setup", object="M", levels=3)
        top0 = self.ok("measure", kind="bounds", object="M")["max"][2]
        r = self.ok("sculpt_stroke", object="M", brush="draw", points=[[4, 0, 1], [4.1, 0, 1]], radius=0.3, strength=1.0, engine="native")
        self.assertGreater(r["moved_verts"], 0)
        self.assertGreater(self.ok("measure", kind="bounds", object="M")["max"][2], top0 + 0.01)
        self.assertEqual(self.ok("object_info", object="M")["mesh"]["verts"], 8)   # base cage untouched
        self.ok("restore")
        self.assertAlmostEqual(self.ok("measure", kind="bounds", object="M")["max"][2], top0, places=5)

    def test_stroke_lands_at_the_asked_place_with_the_asked_radius(self):
        # a flat, dense plate away from the origin, rotated and scaled: the bump must sit under the stroke
        self.ok("create_primitive", type="plane", name="P", dimensions=[2, 2, 0], location=[5, -3, 1])
        self.ok("select_elements", object="P", domain="EDGE", by="all")
        self.ok("edit_subdivide", object="P", cuts=39)
        self.ok("set_transform", object="P", rotation_deg=[0, 0, 30], scale=[1.5, 1.5, 1.5])
        target = [5.6, -2.5, 1.0]
        r = self.ok("sculpt_stroke", object="P", brush="draw", points=[target], radius=0.3, strength=1.0, engine="native")
        self.assertGreater(r["bbox_world"]["max"][2], 1.05)
        sel = self.ok("select_elements", object="P", domain="VERT", by="plane_side", plane_point=[0, 0, 1.005], plane_normal=[0, 0, 1])
        bb = sel["bbox_world"]
        center = [(bb["min"][i] + bb["max"][i]) / 2 for i in range(2)]
        self.assertAlmostEqual(center[0], target[0], delta=0.06)
        self.assertAlmostEqual(center[1], target[1], delta=0.06)
        width = bb["max"][0] - bb["min"][0]
        self.assertGreater(width, 0.35)          # raised area is about one brush diameter wide (0.6), less falloff
        self.assertLess(width, 0.66)

    def test_viewport_capture(self):
        r = self.ok("viewport_capture", view="three_quarter", shading="solid", wireframe_overlay=True, resolution=500)
        self.assertEqual(r["resolution"][0], 500)
        self.assertGreater(os.path.getsize(r["filepath"]), 5000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
