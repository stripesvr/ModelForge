"""Phase 4: sculpting headless - the numpy brush engine, masks, multires, voxel remesh."""
import bpy
import numpy as np

from helpers import ToolCase


def coords(name):
    o = bpy.data.objects[name]
    co = np.empty(len(o.data.vertices) * 3, dtype=np.float32)
    o.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3).copy()


class NumpySculpt(ToolCase):
    def setUp(self):
        super().setUp()
        self.ok("create_primitive", type="uv_sphere", name="S", dimensions=[2, 2, 2], segments=48, rings=24)
        self.ok("voxel_remesh", object="S", voxel_size=0.08)

    def stroke(self, **kw):
        kw.setdefault("object", "S")
        kw.setdefault("engine", "numpy")
        kw.setdefault("radius", 0.3)
        return self.ok("sculpt_stroke", **kw)

    def top(self):
        return float(coords("S")[:, 2].max())

    def test_draw_adds_and_subtracts(self):
        z0 = self.top()
        r = self.stroke(brush="draw", points=[[0, 0, 2]], strength=1.0)
        self.assertEqual(r["engine"], "numpy")
        self.assertGreater(r["moved_verts"], 10)
        self.assertAlmostEqual(self.top() - z0, 0.15, delta=0.03)     # strength * radius * 0.5 for a single dab
        self.assertAlmostEqual(r["max_displacement"], 0.15, delta=0.03)
        self.ok("restore")
        self.stroke(brush="draw", points=[[0, 0, 2]], strength=1.0, direction="subtract")
        self.assertLess(self.top(), z0)

    def test_stroke_strength_is_independent_of_point_spacing(self):
        z0 = self.top()
        self.stroke(brush="draw", points=[[-0.3, 0, 2], [0.3, 0, 2]], strength=1.0)
        coarse = self.top() - z0
        self.ok("restore")
        self.stroke(brush="draw", points=[[-0.3, 0, 2], [-0.1, 0, 2], [0.0, 0, 2], [0.1, 0, 2], [0.3, 0, 2]], strength=1.0)
        self.assertAlmostEqual(self.top() - z0, coarse, delta=0.01)

    def test_each_brush_does_its_job(self):
        before = coords("S")
        r = self.stroke(brush="inflate", points=[[1, 0, 1]], strength=1.0)
        self.assertGreater(coords("S")[:, 0].max(), before[:, 0].max() + 0.05)
        self.ok("restore")

        self.stroke(brush="draw", points=[[0, 0, 2]], strength=1.5, radius=0.2)
        bump = self.top()
        self.stroke(brush="smooth", points=[[0, 0, 2.1]], strength=1.0, radius=0.4)
        self.stroke(brush="smooth", points=[[0, 0, 2.1]], strength=1.0, radius=0.4)
        self.assertLess(self.top(), bump - 0.02)

        self.stroke(brush="flatten", points=[[0, 0, 2]], strength=1.0, radius=0.5)
        c = coords("S")
        patch = c[(c[:, 0] ** 2 + c[:, 1] ** 2 < 0.15 ** 2) & (c[:, 2] > 1)]
        self.assertLess(float(np.ptp(patch[:, 2])), 0.01)   # the cap is flat

        before = coords("S")
        self.stroke(brush="pinch", points=[[0, -1, 1]], strength=1.0, radius=0.4)
        after = coords("S")
        near = np.linalg.norm(before - np.array([0, -1, 1]), axis=1) < 0.4
        d0 = np.linalg.norm(before[near] - np.array([0, -1, 1]), axis=1).mean()
        d1 = np.linalg.norm(after[near] - np.array([0, -1, 1]), axis=1).mean()
        self.assertLess(d1, d0)

        before = coords("S")
        self.stroke(brush="crease", points=[[-1, 0, 0.8], [-1, 0, 1.2]], strength=1.0, radius=0.2)
        self.assertGreater(coords("S")[:, 0].min(), before[:, 0].min())   # a groove on the -X side

        before = coords("S")
        r = self.stroke(brush="clay_strips", points=[[0, 1, 1], [0.2, 0.98, 1.2]], strength=1.0)
        self.assertGreater(coords("S")[:, 1].max(), before[:, 1].max())

    def test_grab_moves_surface_by_the_drag(self):
        before = coords("S")
        r = self.stroke(brush="grab", points=[[0, 0, 2], [0, 0, 2.5]], strength=1.0, radius=0.5)
        self.assertAlmostEqual(self.top() - before[:, 2].max(), 0.5, delta=0.02)
        self.fails("sculpt_stroke", "BAD_ARGUMENT", object="S", brush="grab", points=[[0, 0, 2]], engine="numpy")

    def test_snake_hook_pulls_a_tendril(self):
        z0 = self.top()
        self.stroke(brush="snake_hook", points=[[0, 0, 2], [0, 0, 2.4], [0.3, 0, 2.8]], strength=1.0, radius=0.3)
        self.assertGreater(self.top(), z0 + 0.5)

    def test_symmetry_mirrors_the_stroke(self):
        self.stroke(brush="draw", points=[[0.8, 0, 1.6]], strength=1.0, symmetry=["X"])
        c = coords("S")
        self.assertAlmostEqual(float(c[:, 0].max()), -float(c[:, 0].min()), delta=0.02)
        self.ok("restore")
        self.stroke(brush="draw", points=[[0.8, 0, 1.6]], strength=1.0)
        c = coords("S")
        right = c[c[:, 0] > 0.3]
        left = c[c[:, 0] < -0.3]
        self.assertGreater(np.linalg.norm(right - [0, 0, 1], axis=1).max(), np.linalg.norm(left - [0, 0, 1], axis=1).max() + 0.05)

    def test_mask_protects_vertices(self):
        self.stroke(brush="mask", points=[[0, 0, 2]], strength=1.0, radius=0.5)
        self.assertGreater(self.ok("sculpt_mask", object="S", action="invert")["masked_verts"], 100)
        self.ok("sculpt_mask", object="S", action="invert")
        z0 = self.top()
        r = self.stroke(brush="draw", points=[[0, 0, 2]], strength=1.0, radius=0.3)
        self.assertLess(self.top() - z0, 0.02)             # masked top barely moves
        self.assertEqual(self.ok("sculpt_mask", object="S", action="clear")["masked_verts"], 0)
        self.stroke(brush="draw", points=[[0, 0, 2]], strength=1.0, radius=0.3)
        self.assertGreater(self.top() - z0, 0.1)
        n = len(bpy.data.objects["S"].data.vertices)
        self.assertEqual(self.ok("sculpt_mask", object="S", action="fill")["masked_verts"], n)

    def test_pressure_scales_the_dab(self):
        z0 = self.top()
        self.stroke(brush="draw", points=[[0, 0, 2]], pressures=[0.5], strength=1.0)
        half = self.top() - z0
        self.ok("restore")
        self.stroke(brush="draw", points=[[0, 0, 2]], pressures=[1.0], strength=1.0)
        self.assertAlmostEqual((self.top() - z0) / half, 2.0, delta=0.1)
        self.fails("sculpt_stroke", "BAD_ARGUMENT", object="S", points=[[0, 0, 2]], pressures=[1, 1], engine="numpy")

    def test_missed_stroke_says_where_the_object_is(self):
        r = self.fails("sculpt_stroke", "STROKE_MISSED", object="S", points=[[50, 0, 0]], engine="numpy")
        self.assertIn("spans", r["error"]["hint"])
        self.assertTrue(r["rolled_back"])

    def test_native_engine_without_window_is_a_clear_error(self):
        r = self.fails("sculpt_stroke", "NO_GUI", object="S", points=[[0, 0, 2]], engine="native")
        self.assertIn("numpy", r["error"]["hint"])
        self.assertEqual(self.stroke(brush="draw", points=[[0, 0, 2]], engine="auto")["engine"], "numpy")

    def test_stroke_respects_object_transform(self):
        self.ok("set_transform", object="S", location=[10, 0, 0], scale=[2, 2, 2])
        r = self.stroke(brush="draw", points=[[10, 0, 4]], strength=1.0, radius=0.6)
        self.assertAlmostEqual(r["bbox_world"]["max"][2], 4.3, delta=0.06)
        self.assertAlmostEqual(r["max_displacement"], 0.3, delta=0.06)


class SculptWorkflow(ToolCase):
    def test_block_out_to_sculpt_returns_valid_topology(self):
        """Done-when: a sculpt from a block-out with a few strokes and a voxel remesh validates."""
        self.ok("create_primitive", type="uv_sphere", name="Head", dimensions=[1.0, 1.1, 1.2], location=[0, 0, 0.5])
        self.ok("create_primitive", type="cylinder", name="Neck", dimensions=[0.45, 0.45, 0.6], segments=24)
        self.ok("create_primitive", type="uv_sphere", name="Nose", dimensions=[0.2, 0.3, 0.2], location=[0, -0.6, 0.95])
        for name in ("Head", "Neck", "Nose"):
            self.ok("apply_transforms", object=name, location=True)
        self.ok("join_objects", objects=["Head", "Neck", "Nose"], name="Bust")
        r = self.ok("voxel_remesh", object="Bust", voxel_size=0.04)
        self.assertGreater(r["verts"], 1500)
        self.assertTrue(self.ok("validate_mesh", object="Bust")["watertight"])     # the three parts are one surface now
        before = self.ok("measure", kind="bounds", object="Bust")
        strokes = [
            dict(brush="draw", points=[[0.18, -0.48, 1.2], [0.28, -0.42, 1.22]], radius=0.1, strength=0.8, direction="subtract", symmetry=["X"]),
            dict(brush="clay_strips", points=[[0.2, -0.45, 1.33], [0.32, -0.38, 1.3]], radius=0.09, strength=0.8, symmetry=["X"]),
            dict(brush="inflate", points=[[0.28, -0.35, 0.95]], radius=0.15, strength=0.7, symmetry=["X"]),
            dict(brush="crease", points=[[-0.1, -0.5, 0.8], [0.1, -0.5, 0.8]], radius=0.06, strength=0.8),
            dict(brush="grab", points=[[0, -0.72, 0.95], [0, -0.8, 0.92]], radius=0.14, strength=1.0),
            dict(brush="smooth", points=[[0, 0.3, 1.6], [0, 0.0, 1.7]], radius=0.25, strength=0.6),
        ]
        for s in strokes:
            res = self.ok("sculpt_stroke", object="Bust", engine="numpy", **s)
            self.assertGreater(res["moved_verts"], 0, s["brush"])
        after = self.ok("measure", kind="bounds", object="Bust")
        self.assertLess(after["min"][1], before["min"][1])                       # the nose was pulled forward
        self.ok("voxel_remesh", object="Bust", voxel_size=0.035)
        v = self.ok("validate_mesh", object="Bust")
        self.assertTrue(v["ok"], v["problems"])
        self.assertTrue(v["watertight"])
        self.assertGreaterEqual(v["score"], 95)
        self.assertGreater(v["stats"]["quad_ratio"], 0.9)
        img = self.ok("render_view", view="three_quarter", objects=["Bust"], mode="clay", resolution=384)
        self.assertTrue(img["filepath"].endswith(".png"))

    def test_voxel_remesh_guards(self):
        self.cube("C", 2.0)
        r = self.fails("voxel_remesh", "TOO_DENSE", object="C", voxel_size=0.0005)
        self.assertIn("0.02", r["error"]["hint"])
        self.fails("voxel_remesh", "BAD_ARGUMENT", object="C", voxel_size=0)
        self.ok("set_transform", object="C", scale=[2, 2, 2])
        r = self.ok("voxel_remesh", object="C", voxel_size=0.5)     # world-space voxel size on a scaled object
        self.assertEqual(r["verts"], 488)

    def test_multires_and_dyntopo_setup(self):
        self.cube("C", 1.0)
        r = self.ok("multires_setup", object="C", levels=2)
        self.assertEqual(r["total_levels"], 2)
        self.assertEqual(self.ok("multires_setup", object="C", levels=1)["total_levels"], 3)
        self.assertStats("C", 8, 12, 6)                       # base mesh untouched
        res = self.ok("sculpt_stroke", object="C", brush="draw", points=[[0, 0, 1]], radius=1.0, engine="numpy")
        self.assertIn("multires", res["notes"][0])
        d = self.ok("sculpt_dyntopo", object="C", enabled=True, detail_size=0.05)
        self.assertTrue(d["dyntopo"])
        self.assertAlmostEqual(bpy.data.objects["C"]["mf_dyntopo"], 0.05)
        self.assertFalse(self.ok("sculpt_dyntopo", object="C", enabled=False)["dyntopo"])
        self.assertEqual(self.ok("sculpt_mode", object="C", action="enter")["mode"], "SCULPT")
        self.assertEqual(self.ok("sculpt_mode", object="C", action="exit")["mode"], "OBJECT")
