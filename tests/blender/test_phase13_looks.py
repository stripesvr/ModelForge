"""Phase 13 (0.5.0): one-call finished materials, a detailed wheel, and cuts that cannot wreck a part."""
import bpy

from helpers import ToolCase
from modelforge import tools_looks as looks
from test_phase11_shape import volume


class MaterialPreset(ToolCase):
    def test_every_preset_builds_a_material_that_varies_across_the_surface(self):
        self.cube("Box", 1.0)
        for p in sorted(looks.PRESETS):
            r = self.ok("material_preset", name="M_" + p, preset=p, assign_to=["Box"])
            self.assertTrue(r["materials"], p)
            for n in r["materials"]:
                m = bpy.data.materials[n]
                b = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
                if p not in ("glass", "clear_glass", "emissive"):                                           # these are meant to be plain
                    self.assertTrue(any(i.is_linked for i in b.inputs), p + ": nothing drives the shader, it is a flat colour")
            self.assertIn(bpy.data.objects["Box"].data.materials[0].name, r["materials"], p)

    def test_wood_grain_runs_along_each_part(self):
        self.ok("create_primitive", type="cube", name="Shelf", dimensions=[1.0, 0.2, 0.02])
        self.ok("create_primitive", type="cube", name="Side", dimensions=[0.02, 0.2, 1.5], location=[1, 0, 0])
        r = self.ok("material_preset", name="Oak", preset="wood", assign_to=["Shelf", "Side"])
        self.assertNotEqual(r["assigned"]["Shelf"], r["assigned"]["Side"])           # one variant per grain direction
        self.assertAlmostEqual(r["pattern_size_m"], 1.51, places=3)                  # the largest span of the parts it is put on

    def test_colour_is_kept_and_bad_names_are_refused(self):
        self.cube("Box", 1.0)
        self.ok("material_preset", name="Paint", preset="car_paint", color=[0.8, 0.1, 0.05], assign_to=["Box"])
        c = bpy.data.materials["Paint"].diffuse_color
        self.assertGreater(c[0], c[1] * 3)
        self.fails("material_preset", "BAD_ARGUMENT", name="X", preset="unobtainium")
        self.fails("material_preset", "OBJECT_NOT_FOUND", name="X", preset="wood", assign_to=["Nope"])


class Wheel(ToolCase):
    def test_wheel_has_the_asked_size_and_three_materials(self):
        r = self.ok("create_wheel", name="W", radius=0.3, width=0.2, location=[1, 2, 0.3], axis="x", facing="+")
        o = bpy.data.objects["W"]
        self.assertAlmostEqual(o.dimensions.z, 0.6, delta=0.012)
        self.assertAlmostEqual(o.dimensions.y, 0.6, delta=0.012)
        self.assertAlmostEqual(o.dimensions.x, 0.2, delta=0.03)
        self.assertAlmostEqual(o.location.x, 1.0, places=4)
        self.assertEqual(len(r["materials"]), 3)
        self.assertGreater(r["faces"], 400)                                         # tread, rim, spokes, hub: not a plain cylinder
        low = min((o.matrix_world @ v.co).z for v in o.data.vertices)
        self.assertAlmostEqual(low, 0.0, delta=0.006)                               # sits on the ground

    def test_disc_style_and_other_axis(self):
        self.ok("create_wheel", name="D", radius=0.05, width=0.04, axis="y", style="disc")
        o = bpy.data.objects["D"]
        self.assertAlmostEqual(o.dimensions.x, 0.1, delta=0.003)
        self.assertAlmostEqual(o.dimensions.y, 0.04, delta=0.008)


class SafeCuts(ToolCase):
    def test_a_hairline_groove_is_cut_as_one_slot(self):
        self.cube("Body", 2.0)
        r = self.ok("cut_details", object="Body", view="front", shapes=[{"kind": "groove", "rect": [-0.5, 1.0, 0.5, 1.03], "depth": 0.02, "width": 0.03}])
        self.assertEqual(r["cuts_made"], 1)
        lost = 8.0 - volume("Body")
        self.assertGreater(lost, 0.0002)
        self.assertLess(lost, 0.002)                                               # a slot, not a crater
        self.assertClean("Body")

    def test_grooves_drawn_either_way_round_cut_the_same(self):
        for i, pts in enumerate(([[-0.5, 0.5], [0.5, 0.5], [0.5, 1.5], [-0.5, 1.5]], [[-0.5, 1.5], [0.5, 1.5], [0.5, 0.5], [-0.5, 0.5]])):
            self.cube("B%d" % i, 2.0, location=[5 * i, 0, 0])
            self.ok("cut_details", object="B%d" % i, view="front", shapes=[{"kind": "groove", "points": [[p[0] + 5 * i, p[1]] for p in pts], "depth": 0.05, "width": 0.04}])
        self.assertAlmostEqual(volume("B0"), volume("B1"), places=4)
        self.assertGreater(volume("B0"), 7.98)
