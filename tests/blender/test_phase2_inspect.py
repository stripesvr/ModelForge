"""Phase 2: scene inspection, validate_mesh on broken fixtures, measure."""
import bpy

from helpers import ToolCase


def mesh_obj(name, verts, edges, faces):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, edges, faces)
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


class Inspect(ToolCase):
    def test_scene_summary(self):
        self.cube("A")
        self.ok("create_primitive", type="cylinder", name="B", location=[3, 0, 0], collection="Props")
        self.ok("set_parent", object="B", parent="A")
        s = self.ok("scene_summary")
        self.assertEqual(s["units"], "METRIC")
        self.assertEqual(s["unit_scale"], 1.0)
        self.assertEqual(s["object_count"], 2)
        by = {o["name"]: o for o in s["objects"]}
        self.assertEqual(by["B"]["parent"], "A")
        self.assertEqual(by["B"]["collections"], ["Props"])
        self.assertEqual(by["A"]["verts"], 8)
        self.assertEqual(s["active_object"], "B")
        self.assertEqual(s["mode"], "OBJECT")
        self.assertIn("Props", [c["name"] for c in s["collections"]])

    def test_object_info(self):
        self.cube("A", 2.0, location=[1, 2, 3])
        self.ok("set_transform", object="A", scale=[2, 1, 1], rotation_deg=[0, 0, 90])
        self.ok("modifier_add", object="A", type="BEVEL", settings={"width": 0.05, "segments": 2})
        self.ok("material_create", name="Red", base_color=[1, 0, 0], assign_to="A")
        i = self.ok("object_info", object="A")
        self.assertEqual(i["location"], [1.0, 2.0, 3.0])
        self.assertEqual(i["rotation_deg"], [0.0, 0.0, 90.0])
        self.assertEqual(i["unapplied"], {"scale": True, "rotation": True})
        self.assertEqual(i["mesh"]["quads"], 6)
        self.assertEqual(i["materials"], ["Red"])
        self.assertEqual(i["modifiers"][0]["type"], "BEVEL")
        self.assertEqual(i["modifiers"][0]["settings"]["segments"], 2)
        # rotated 90 degrees about Z with X scaled by 2: 2 m along X, 4 m along Y
        self.assertAlmostEqual(i["bbox_world"]["dimensions"][1], 4.0, places=3)

    def test_validate_reports_each_problem_with_indices_and_coordinates(self):
        # two quads sharing an edge plus a third face on the same edge (non-manifold), a loose vertex,
        # a duplicate vertex, a zero-area face and a sliver triangle
        verts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (2, 0, 0), (2, 1, 0),   # 0-5 two quads
                 (1, 0, 1), (1, 1, 1),                                                # 6-7 fin on edge 1-2
                 (5, 5, 5),                                                           # 8 loose
                 (0, 0, 0),                                                           # 9 duplicate of 0
                 (3, 0, 0), (4, 0, 0), (3.5, 0, 0),                                   # 10-12 zero-area tri
                 (6, 0, 0), (8, 0, 0), (7, 0.0005, 0)]                                # 13-15 sliver tri
        faces = [(0, 1, 2, 3), (1, 4, 5, 2), (1, 2, 7, 6), (10, 11, 12), (13, 14, 15)]
        o = mesh_obj("Bad", verts, [], faces)
        o.location = (10, 0, 0)
        v = self.ok("validate_mesh", object="Bad")
        p = v["problems"]
        self.assertFalse(v["ok"])
        self.assertFalse(v["watertight"])
        self.assertEqual(p["non_manifold_edges"]["count"], 1)
        self.assertEqual(p["non_manifold_edges"]["items"][0]["co"], [11.0, 0.5, 0.0])  # world space, object at x=10
        self.assertEqual(p["loose_verts"]["count"], 2)   # the loose one and the unused duplicate
        self.assertIn(8, [i["index"] for i in p["loose_verts"]["items"]])
        self.assertEqual(p["duplicate_verts"]["count"], 1)
        self.assertEqual(p["zero_area_faces"]["count"], 1)
        self.assertEqual(p["zero_area_faces"]["items"][0]["index"], 3)
        self.assertEqual(p["degenerate_tris"]["count"], 1)
        self.assertEqual(p["degenerate_tris"]["items"][0]["index"], 4)
        self.assertLess(v["score"], 70)
        self.assertTrue(v["notes"])

    def test_validate_ngons_and_unapplied_scale(self):
        self.ok("create_primitive", type="cylinder", name="Cyl", segments=12)
        v = self.ok("validate_mesh", object="Cyl")
        self.assertTrue(v["ok"])
        self.assertEqual(v["problems"]["ngons"]["count"], 2)
        self.assertLess(v["score"], 100)
        self.ok("set_transform", object="Cyl", scale=[2, 2, 2])
        v = self.ok("validate_mesh", object="Cyl")
        self.assertFalse(v["ok"])
        self.assertTrue(v["unapplied"]["scale"])
        self.ok("apply_transforms", object="Cyl")
        self.assertTrue(self.ok("validate_mesh", object="Cyl")["ok"])

    def test_validate_max_report_caps_items_not_counts(self):
        self.ok("create_primitive", type="plane", name="P")
        self.ok("select_elements", object="P", domain="EDGE", by="all")
        self.ok("edit_subdivide", object="P", cuts=5)
        v = self.ok("validate_mesh", object="P", max_report=3)
        self.assertEqual(v["problems"]["boundary_edges"]["count"], 24)
        self.assertEqual(len(v["problems"]["boundary_edges"]["items"]), 3)

    def test_flipped_normals_on_inverted_closed_mesh(self):
        self.cube("A")
        self.ok("edit_normals", object="A", action="recalculate_inside")
        v = self.ok("validate_mesh", object="A")
        self.assertEqual(v["problems"]["flipped_normals"]["count"], 6)

    def test_measure(self):
        self.cube("A", 2.0)
        d = self.ok("measure", kind="distance", points=[{"object": "A", "vertex": 0}, {"point": [0, 0, 0]}])
        self.assertAlmostEqual(d["distance"], 2 ** 0.5, places=5)
        d = self.ok("measure", kind="distance", points=[{"object": "A"}, {"point": [3, 4, 0]}])
        self.assertAlmostEqual(d["distance"], 5.0, places=5)
        ang = self.ok("measure", kind="angle", points=[{"point": [1, 0, 0]}, {"point": [0, 0, 0]}, {"point": [0, 1, 0]}])
        self.assertAlmostEqual(ang["angle_deg"], 90.0, places=3)
        b = self.ok("measure", kind="bounds", object="A")
        self.assertEqual(b["dimensions"], [2.0, 2.0, 2.0])
        c = self.ok("measure", kind="bounds_vs_target", object="A", target_dimensions={"z": 2.5, "x": 2.0})
        self.assertAlmostEqual(c["axes"]["z"]["error"], -0.5)
        self.assertAlmostEqual(c["axes"]["z"]["scale_to_fix"], 1.25)
        self.assertAlmostEqual(c["axes"]["x"]["error"], 0.0)
        self.assertAlmostEqual(c["max_abs_error"], 0.5)
        self.cube("B", 1.0, location=[4, 0, 0])
        both = self.ok("measure", kind="bounds", objects=["A", "B"])
        self.assertEqual(both["dimensions"], [5.5, 2.0, 2.0])
        self.assertEqual(both["objects"], ["A", "B"])
        self.fails("measure", "BAD_ARGUMENT", kind="distance", points=[{"point": [0, 0, 0]}])
        self.fails("measure", "INDEX_OUT_OF_RANGE", kind="distance", points=[{"object": "A", "vertex": 99}, {"object": "A"}])
        self.fails("measure", "MISSING_ARGUMENT", kind="bounds_vs_target", object="A")

    def test_bounds_include_modifiers(self):
        self.cube("A", 2.0)
        self.ok("modifier_add", object="A", type="ARRAY", settings={"count": 2})
        i = self.ok("object_info", object="A")
        self.assertAlmostEqual(i["bbox_world"]["max"][0], 3.0, places=4)       # evaluated
        self.assertAlmostEqual(i["bbox_world_base"]["max"][0], 1.0, places=4)  # base mesh
