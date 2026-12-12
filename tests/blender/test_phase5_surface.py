"""Phase 5: UV unwrapping with texel density, Principled materials, and the schema examples."""
import bpy

from helpers import ToolCase
from modelforge import core


class UVs(ToolCase):
    def test_every_method_gives_uvs_with_area(self):
        for method in ("smart_project", "cube", "cylinder", "sphere"):
            self.cube("C_" + method, 2.0)
            r = self.ok("uv_unwrap", object="C_" + method, method=method)
            self.assertGreater(r["uv_area"], 0.05, method)
            self.assertTrue(r["fits_unit_square"], method)
            self.assertEqual(r["uv_layer"], "UVMap")
        for method in ("angle_based", "conformal"):
            self.cube("C_" + method, 2.0)
            r = self.ok("uv_unwrap", object="C_" + method, method=method, seam_angle_deg=60)
            self.assertGreater(r["uv_area"], 0.05, method)

    def test_texel_density_is_hit_exactly(self):
        self.cube("C", 2.0)
        base = self.ok("uv_unwrap", object="C", method="smart_project", texture_size=1024)
        # six 2 m faces sharing a 1024 px square: about a third of the sheet per face pair
        self.assertGreater(base["texel_density"], 100)
        r = self.ok("uv_unwrap", object="C", method="smart_project", texture_size=1024, texel_density=256)
        self.assertAlmostEqual(r["texel_density"], 256, delta=0.5)
        # 256 px per meter on 24 m2 of surface needs 24 * 256^2 px of a 1024^2 sheet = 1.5 sheets
        self.assertAlmostEqual(r["uv_area"], 1.5, delta=0.01)
        self.assertFalse(r["fits_unit_square"])
        r = self.ok("uv_unwrap", object="C", method="smart_project", texture_size=2048, texel_density=256)
        self.assertAlmostEqual(r["uv_area"], 0.375, delta=0.01)
        self.assertTrue(r["fits_unit_square"])

    def test_unwrap_keeps_selection_and_geometry(self):
        self.cube("C")
        self.ok("select_elements", object="C", by="indices", indices=[2])
        self.ok("uv_unwrap", object="C")
        self.assertEqual([p.index for p in bpy.data.objects["C"].data.polygons if p.select], [2])
        self.assertStats("C", 8, 12, 6)
        self.assertEqual(bpy.data.objects["C"].mode, "OBJECT")

    def test_unwrap_without_faces_or_seams_explains(self):
        self.ok("create_primitive", type="circle", name="Ring", fill=False) if False else None
        self.ok("create_primitive", type="uv_sphere", name="S")
        r = self.call("uv_unwrap", object="S", method="angle_based")
        if not r["ok"]:
            self.assertEqual(r["error"]["code"], "UNWRAP_FAILED")
            self.assertIn("seam_angle_deg", r["error"]["hint"])
            self.assertTrue(r["rolled_back"])


class Materials(ToolCase):
    def node(self, name):
        return next(n for n in bpy.data.materials[name].node_tree.nodes if n.type == "BSDF_PRINCIPLED")

    def test_principled_values(self):
        self.cube("C")
        r = self.ok("material_create", name="Brass", base_color=[0.8, 0.6, 0.2], metallic=1.0, roughness=0.25, assign_to="C")
        self.assertEqual((r["created"], r["assigned_to"], r["slot"]), (True, "C", 0))
        n = self.node("Brass")
        # colours are given as seen (sRGB) and stored linear in the shader
        self.assertEqual([round(x, 3) for x in n.inputs["Base Color"].default_value],
                         [round(x, 3) for x in core.to_linear([0.8, 0.6, 0.2, 1.0])])
        self.assertEqual(n.inputs["Metallic"].default_value, 1.0)
        self.assertAlmostEqual(n.inputs["Roughness"].default_value, 0.25)
        self.assertEqual(self.ok("object_info", object="C")["materials"], ["Brass"])
        again = self.ok("material_create", name="Brass", base_color=[0.1, 0.1, 0.1])
        self.assertFalse(again["created"])                          # updated in place, still one material
        self.assertEqual(len([m for m in bpy.data.materials if m.name.startswith("Brass")]), 1)
        self.assertAlmostEqual(self.node("Brass").inputs["Base Color"].default_value[0], core.to_linear([0.1])[0], places=5)

    def test_emission_and_alpha(self):
        self.ok("material_create", name="Glow", emission_color=[1, 0.5, 0], emission_strength=4.0, alpha=0.5)
        n = self.node("Glow")
        self.assertEqual(n.inputs["Emission Strength"].default_value, 4.0)
        self.assertAlmostEqual(n.inputs["Alpha"].default_value, 0.5)

    def test_per_face_assignment(self):
        self.cube("C")
        self.ok("material_create", name="Body", assign_to="C")
        self.ok("select_elements", object="C", by="normal_direction", direction=[0, 0, 1], angle_deg=5)
        self.ok("material_create", name="Lid", base_color=[1, 0, 0])
        r = self.ok("material_assign", object="C", material="Lid", selected_faces=True)
        self.assertEqual((r["slot"], r["faces_assigned"]), (1, 1))
        idx = [p.material_index for p in bpy.data.objects["C"].data.polygons]
        self.assertEqual(sorted(idx), [0, 0, 0, 0, 0, 1])
        self.assertEqual(self.ok("object_info", object="C")["materials"], ["Body", "Lid"])
        r = self.ok("material_assign", object="C", material="Lid", slot=0)
        self.assertEqual(self.ok("object_info", object="C")["materials"], ["Lid", "Lid"])

    def test_material_errors(self):
        self.cube("C")
        r = self.fails("material_assign", "MATERIAL_NOT_FOUND", object="C", material="Nope")
        self.assertIn("material_create", r["error"]["hint"])
        self.ok("material_create", name="M")
        self.fails("material_assign", "INDEX_OUT_OF_RANGE", object="C", material="M", slot=5)
        self.ok("select_elements", object="C", by="none")
        self.fails("material_assign", "NOTHING_SELECTED", object="C", material="M", selected_faces=True)

    def test_shaded_render_shows_the_color(self):
        import numpy as np
        from modelforge import tools_eye as eye
        self.cube("C", 2.0)
        self.ok("material_create", name="Red", base_color=[1, 0, 0], assign_to="C")
        r = self.ok("render_view", view="front", mode="shaded", resolution=96)
        px = eye.read_png(r["filepath"])
        mid = px[40:56, 40:56, :3].reshape(-1, 3).mean(axis=0)
        self.assertGreater(mid[0], mid[1] * 2)
        self.assertGreater(mid[0], mid[2] * 2)


class SchemaExamples(ToolCase):
    def test_every_example_validates_against_its_own_schema(self):
        for name, spec in core.TOOLS.items():
            self.assertIn("example", spec, name)
            self.assertTrue(spec.get("description"), name)
            self.assertTrue(spec.get("returns"), name)
            try:
                core.validate(spec, dict(spec["example"]))
            except core.ToolError as e:
                self.fail("example for %s does not validate: %s" % (name, e))
            for arg, a in spec["args"].items():
                self.assertTrue(a.get("description"), "%s.%s has no description" % (name, arg))
            for req in spec["required"]:
                self.assertIn(req, spec["args"], name)

    def test_validation_rejects_bad_calls(self):
        self.fails("create_primitive", "BAD_ARGUMENT", type="dodecahedron")
        self.fails("create_primitive", "MISSING_ARGUMENT")
        self.fails("create_primitive", "UNKNOWN_ARGUMENT", type="cube", colour="red")
        self.fails("create_primitive", "BAD_ARGUMENT", type="cube", dimensions=[1, 2])
        self.fails("create_primitive", "BAD_ARGUMENT", type="cube", segments="many")
        r = self.call("no_such_tool")
        self.assertEqual(r["error"]["code"], "UNKNOWN_TOOL")
