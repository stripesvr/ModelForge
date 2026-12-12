"""Phase 17 (0.9.0): apply_wear puts edge, dirt, dust, rust and scratch wear where it happens, through material networks."""
import bpy

from helpers import ToolCase

FRAME = "MF Wear"


def _painted(name="Painted metal red", metallic=0.0, rgb=(0.5, 0.02, 0.02)):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    p = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    p.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
    p.inputs["Metallic"].default_value = metallic
    p.inputs["Roughness"].default_value = 0.35
    return mat


def _frames(mat):
    return [n for n in mat.node_tree.nodes if n.type == "FRAME" and n.label == FRAME]


class Wear(ToolCase):
    def box(self, name="Box", mat=None):
        self.ok("create_primitive", type="cube", name=name, dimensions=[1.0, 0.6, 0.8])
        self.ok("bevel_hard_edges", objects=[name], width=0.03, segments=2)
        obj = bpy.data.objects[name]
        obj.data.materials.clear()
        obj.data.materials.append(mat or _painted())
        return obj

    def test_default_call_masks_and_wears_material(self):
        obj = self.box()
        r = self.ok("apply_wear", objects=["Box"])
        res = r["objects"][0]
        self.assertGreater(res["vertices"], 8)
        self.assertEqual(res["materials_changed"], 1)
        names = {a.name for a in obj.data.color_attributes}
        for a in ("mf_edge", "mf_cavity", "mf_up", "mf_low"):
            self.assertIn(a, names)
        self.assertGreater(res["mask_means"]["mf_edge"], res["mask_means"]["mf_cavity"])   # convex edges, not creases
        self.assertEqual(len(_frames(obj.data.materials[0])), 1)
        mat = obj.data.materials[0]
        p = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        self.assertTrue(p.inputs["Base Color"].is_linked)
        self.assertTrue(p.inputs["Roughness"].is_linked)
        self.assertEqual(res["materials"][0]["reveal_metal"], True)  # "Painted metal" name: bare metal under paint

    def test_seed_is_deterministic_and_changes_the_pattern(self):
        self.box()
        a = self.ok("apply_wear", objects=["Box"], seed=4)["objects"][0]
        mat = bpy.data.objects["Box"].data.materials[0]
        locs = lambda: [tuple(n.inputs["Location"].default_value) for n in mat.node_tree.nodes if n.type == "MAPPING"]
        first = locs()
        b = self.ok("apply_wear", objects=["Box"], seed=4)["objects"][0]
        self.assertEqual(first, locs())
        self.assertEqual(a["mask_means"], b["mask_means"])
        self.ok("apply_wear", objects=["Box"], seed=9)
        self.assertNotEqual(first, locs())

    def test_key_option_changes_the_network(self):
        self.box()
        mat = bpy.data.objects["Box"].data.materials[0]
        r = self.ok("apply_wear", objects=["Box"], edge_wear=0.4, dirt=0.3)
        self.assertIn("dirt", r["objects"][0]["materials"][0]["layers"])
        r = self.ok("apply_wear", objects=["Box"], edge_wear=0.4, dirt=0.0)
        self.assertNotIn("dirt", r["objects"][0]["materials"][0]["layers"])
        self.assertEqual(len(_frames(mat)), 1)

    def test_second_call_replaces_instead_of_stacking(self):
        self.box()
        mat = bpy.data.objects["Box"].data.materials[0]
        self.ok("apply_wear", objects=["Box"], dust=0.2, scratches=0.2)
        n1 = len(mat.node_tree.nodes)
        self.ok("apply_wear", objects=["Box"], dust=0.2, scratches=0.2)
        self.assertEqual(len(_frames(mat)), 1)
        self.assertEqual(len(mat.node_tree.nodes), n1)

    def test_zero_amounts_remove_the_wear_and_restore_the_links(self):
        self.box()
        mat = bpy.data.objects["Box"].data.materials[0]
        self.ok("apply_wear", objects=["Box"])
        self.assertEqual(len(_frames(mat)), 1)
        self.ok("apply_wear", objects=["Box"], edge_wear=0, dirt=0)
        self.assertEqual(len(_frames(mat)), 0)
        p = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        self.assertFalse(p.inputs["Base Color"].is_linked)
        self.assertFalse(p.inputs["Roughness"].is_linked)
        self.assertNotIn("mf_edge", {a.name for a in bpy.data.objects["Box"].data.color_attributes})

    def test_rust_only_on_metal_and_masks_follow_the_geometry(self):
        self.box("Dull", mat=_painted("Plastic grey", metallic=0.0, rgb=(0.3, 0.3, 0.3)))
        r = self.ok("apply_wear", objects=["Dull"], rust=0.8)
        self.assertIn("rust", r["objects"][0]["materials"][0]["skipped"])
        self.assertFalse(r["objects"][0]["materials"][0]["rust_on"])
        self.box("Iron", mat=_painted("Iron", metallic=1.0, rgb=(0.7, 0.7, 0.7)))
        r = self.ok("apply_wear", objects=["Iron"], rust=0.8)
        self.assertIn("rust", r["objects"][0]["materials"][0]["layers"])
        self.assertTrue(r["objects"][0]["materials"][0]["rust_on"])

    def test_subdivision_modes_keep_the_surface(self):
        obj = self.box()
        before = obj.dimensions[:]
        never = self.ok("apply_wear", objects=["Box"], subdivide_for_masks="never")["objects"][0]
        self.assertFalse(never["subdivided"])
        self.assertEqual(never["vertices"], never["vertices_before"])
        always = self.ok("apply_wear", objects=["Box"], subdivide_for_masks="always")["objects"][0]
        self.assertTrue(always["subdivided"])
        self.assertGreater(always["vertices"], never["vertices"])
        self.assertEqual(len(obj.data.vertices), always["vertices"])
        self.assertLess(max(abs(a - b) for a, b in zip(before, obj.dimensions)), 1e-4)

    def test_bad_input_gives_an_error(self):
        self.box()
        self.fails("apply_wear", "BAD_ARGUMENT", objects=["Box"], edge_wear=2.0)
        self.fails("apply_wear", "OBJECT_NOT_FOUND", objects=["Nope"])
        self.fails("apply_wear", "BAD_ARGUMENT", objects=["Box"], subdivide_for_masks="maybe")
