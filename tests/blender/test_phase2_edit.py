"""Phase 2: selection criteria and the edit tools not covered by the golden table."""
import bpy

from helpers import ToolCase


class Selection(ToolCase):
    def setUp(self):
        super().setUp()
        self.cube("C", 2.0)

    def sel(self, **kw):
        return self.ok("select_elements", object="C", **kw)

    def test_criteria(self):
        self.assertEqual(self.sel(by="all")["selected"], {"verts": 8, "edges": 12, "faces": 6})
        self.assertEqual(self.sel(by="none")["selected"], {"verts": 0, "edges": 0, "faces": 0})
        r = self.sel(by="normal_direction", direction=[0, 0, 1], angle_deg=5)
        self.assertEqual(r["indices"], [5])
        self.assertEqual(r["bbox_world"], {"min": [-1.0, -1.0, 2.0], "max": [1.0, 1.0, 2.0]})
        self.assertEqual(self.sel(by="invert")["selected"]["faces"], 5)
        self.assertEqual(self.sel(domain="VERT", by="plane_side", plane_point=[0, 0, 1], plane_normal=[0, 0, 1])["selected"]["verts"], 4)
        self.assertEqual(self.sel(domain="VERT", by="box", box_min=[0.5, 0.5, -0.1], box_max=[1.5, 1.5, 2.1])["selected"]["verts"], 2)
        self.assertEqual(self.sel(domain="VERT", by="radius", center=[1, 1, 2], radius=0.1)["selected"]["verts"], 1)
        self.assertEqual(self.sel(by="indices", indices=[0, 1])["indices"], [0, 1])
        self.assertEqual(self.sel(by="sharp_edges", angle_deg=30)["selected"]["edges"], 12)
        self.assertEqual(self.sel(domain="EDGE", by="boundary")["selected"]["edges"], 0)
        self.assertEqual(len(self.sel(by="edge_ring", indices=[1])["indices"]), 4)
        # an edge loop runs through 4-valence vertices, so on a bare cube it stops at the corners
        self.assertEqual(self.sel(by="edge_loop", indices=[0])["indices"], [0])
        self.ok("edit_loop_cut", object="C", edge=1)
        new_edge = next(e.index for e in bpy.data.objects["C"].data.edges if e.select)
        self.assertEqual(len(self.sel(by="edge_loop", indices=[new_edge])["indices"]), 4)

    def test_actions_combine(self):
        self.sel(by="normal_direction", direction=[0, 0, 1], angle_deg=5)
        self.assertEqual(self.sel(by="normal_direction", direction=[0, 0, -1], angle_deg=5, action="add")["selected"]["faces"], 2)
        self.assertEqual(self.sel(by="indices", indices=[5], action="remove")["indices"], [4])
        self.sel(by="all")
        self.assertEqual(self.sel(by="indices", indices=[2, 3], action="intersect")["indices"], [2, 3])

    def test_local_space_and_world_space(self):
        self.ok("set_transform", object="C", location=[10, 0, 0])
        self.assertEqual(self.sel(domain="VERT", by="box", box_min=[10.5, -2, -1], box_max=[12, 2, 3])["selected"]["verts"], 4)
        self.assertEqual(self.sel(domain="VERT", by="box", box_min=[0.5, -2, -1], box_max=[2, 2, 3], space="local")["selected"]["verts"], 4)

    def test_selection_errors(self):
        self.fails("select_elements", "MISSING_ARGUMENT", object="C", by="box")
        self.fails("select_elements", "INDEX_OUT_OF_RANGE", object="C", by="indices", indices=[77])
        self.fails("select_elements", "BAD_ARGUMENT", object="C", by="normal_direction", direction=[0, 0, 0])
        self.ok("camera_preset", view="front", objects=["C"])
        self.fails("select_elements", "NOT_A_MESH", object="Cam_front", by="all")


class EditOps(ToolCase):
    def test_loop_cut_position_and_direction(self):
        self.cube("C", 2.0)
        r = self.ok("edit_loop_cut", object="C", edge=1, fraction=0.25, toward=[0, 0, 1])
        self.assertEqual(r["loop_center"], [0.0, 0.0, 0.5])
        self.assertEqual(r["ring_edges"], 4)
        self.ok("restore")
        r = self.ok("edit_loop_cut", object="C", edge=1, fraction=0.25, toward=[0, 0, -1])
        self.assertEqual(r["loop_center"], [0.0, 0.0, 1.5])
        self.fails("edit_loop_cut", "INDEX_OUT_OF_RANGE", object="C", edge=500)

    def test_loop_cut_needs_quads(self):
        self.cube("C")
        self.ok("edit_convert_faces", object="C", to="triangles")
        self.fails("edit_loop_cut", "NO_EDGE_RING", object="C", edge=0)

    def test_bridge_two_loops(self):
        self.ok("create_primitive", type="plane", name="A", dimensions=[1, 1, 0])
        self.ok("create_primitive", type="plane", name="B", dimensions=[1, 1, 0], location=[0, 0, 1])
        self.ok("join_objects", objects=["A", "B"])
        self.ok("select_elements", object="A", by="all")
        self.ok("edit_delete", object="A", domain="ONLY_FACE")
        self.assertStats("A", 8, 8, 0)
        self.ok("select_elements", object="A", domain="EDGE", by="all")
        r = self.ok("edit_bridge", object="A")
        self.assertEqual(r["new_faces"], 4)
        self.ok("edit_fill", object="A", method="holes")
        v = self.assertClean("A")
        self.assertTrue(v["watertight"])
        self.assertStats("A", 8, 12, 6)

    def test_bridge_and_fill_fail_cleanly(self):
        self.cube("C")
        self.ok("select_elements", object="C", domain="EDGE", by="indices", indices=[0])
        r = self.call("edit_bridge", object="C")
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["code"], "BRIDGE_FAILED")
        self.assertTrue(r["rolled_back"])
        self.assertStats("C", 8, 12, 6)
        self.fails("edit_fill", "FILL_FAILED", object="C", method="holes")

    def test_merge_by_distance(self):
        self.cube("A", 2.0)
        self.cube("B", 2.0, location=[2, 0, 0])
        self.ok("apply_transforms", object="B", location=True)
        self.ok("join_objects", objects=["A", "B"])
        self.assertEqual(self.ok("validate_mesh", object="A")["problems"]["duplicate_verts"]["count"], 4)
        r = self.ok("edit_merge_by_distance", object="A", distance=0.001)
        self.assertEqual(r["removed_verts"], 4)
        self.assertEqual(r["verts"], 12)
        self.assertEqual(self.ok("validate_mesh", object="A")["problems"]["duplicate_verts"]["count"], 0)

    def test_falloff_moves_neighbours_smoothly(self):
        self.ok("create_primitive", type="plane", name="P", dimensions=[2, 2, 0])
        self.ok("select_elements", object="P", domain="EDGE", by="all")
        self.ok("edit_subdivide", object="P", cuts=9)
        self.ok("select_elements", object="P", domain="VERT", by="radius", center=[0, 0, 0], radius=0.05)
        r = self.ok("edit_transform", object="P", translate=[0, 0, 1], falloff_radius=0.8)
        self.assertGreater(r["moved_verts"], 20)
        zs = sorted(round(v.co.z, 4) for v in bpy.data.objects["P"].data.vertices)
        self.assertEqual(zs[-1], 1.0)
        self.assertEqual(zs[0], 0.0)
        self.assertTrue(any(0.05 < z < 0.95 for z in zs))

    def test_edit_transform_pivot_and_rotation(self):
        self.cube("C", 2.0)
        self.ok("select_elements", object="C", by="all")
        self.ok("edit_transform", object="C", rotate_deg=[0, 0, 45], pivot="origin")
        b = self.ok("measure", kind="bounds", object="C")
        self.assertAlmostEqual(b["dimensions"][0], 2 * 2 ** 0.5, places=4)
        self.ok("edit_transform", object="C", scale=[0.5, 0.5, 0.5], pivot="point", pivot_point=[0, 0, 0])
        self.assertAlmostEqual(self.ok("measure", kind="bounds", object="C")["dimensions"][2], 1.0, places=4)
        self.fails("edit_transform", "MISSING_ARGUMENT", object="C")

    def test_extrude_needs_a_direction_and_a_selection(self):
        self.cube("C")
        self.fails("edit_extrude", "MISSING_ARGUMENT", object="C")
        self.ok("select_elements", object="C", by="none")
        self.fails("edit_bevel", "NOTHING_SELECTED", object="C", width=0.1)
        self.fails("edit_inset", "NOTHING_SELECTED", object="C", thickness=0.1)

    def test_unapplied_scale_warning(self):
        self.cube("C")
        self.ok("set_transform", object="C", scale=[2, 1, 1])
        self.ok("select_elements", object="C", by="normal_direction", direction=[0, 0, 1], angle_deg=5)
        self.assertIn("unapplied scale", self.ok("edit_extrude", object="C", distance=0.5)["warning"])


class Modifiers(ToolCase):
    def test_configure_reorder_remove(self):
        self.cube("C")
        self.ok("modifier_add", object="C", type="SUBSURF", settings={"levels": 1})
        self.ok("modifier_add", object="C", type="BEVEL", name="EdgeBevel", settings={"width": 0.02})
        r = self.ok("modifier_configure", object="C", modifier="EdgeBevel", settings={"segments": 3, "width": 0.05})
        self.assertEqual(r["settings"]["segments"], 3)
        self.assertEqual(self.ok("modifier_reorder", object="C", modifier="EdgeBevel", index=0)["stack"], ["EdgeBevel", "Subdivision"])
        self.assertEqual(self.ok("modifier_remove", object="C", modifier="Subdivision")["stack"], ["EdgeBevel"])
        self.assertStats("C", 8, 12, 6)  # nothing applied yet

    def test_setting_errors_are_explained(self):
        self.cube("C")
        r = self.fails("modifier_add", "UNKNOWN_SETTING", object="C", type="SUBSURF", settings={"level": 2})
        self.assertIn("levels", r["error"]["hint"])
        self.assertEqual(self.ok("object_info", object="C")["modifiers"], [])  # rolled back
        r = self.fails("modifier_add", "BAD_SETTING", object="C", type="BOOLEAN", settings={"operation": "SUBTRACT"})
        self.assertIn("DIFFERENCE", r["error"]["hint"])
        self.fails("modifier_configure", "MODIFIER_NOT_FOUND", object="C", modifier="Nope", settings={})
        self.fails("modifier_add", "OBJECT_NOT_FOUND", object="C", type="BOOLEAN", settings={"object": "Ghost"})
        self.ok("modifier_add", object="C", type="SUBSURF")
        self.fails("modifier_reorder", "INDEX_OUT_OF_RANGE", object="C", modifier="Subdivision", index=3)

    def test_boolean_difference(self):
        self.cube("C", 2.0)
        self.cube("Cutter", 1.0, location=[1, 1, 1.5])
        r = self.ok("modifier_add", object="C", type="BOOLEAN", settings={"operation": "DIFFERENCE", "object": "Cutter"})
        self.assertIn("Cutter", r["notes"][0])
        self.assertTrue(bpy.data.objects["Cutter"].hide_render)
        self.ok("modifier_apply", object="C", modifier="Boolean")
        v = self.ok("validate_mesh", object="C")
        self.assertTrue(v["watertight"])
        self.assertGreater(v["stats"]["verts"], 8)
        self.assertEqual(self.ok("measure", kind="bounds", object="C")["dimensions"], [2.0, 2.0, 2.0])

    def test_decimate_remesh_shrinkwrap(self):
        self.ok("create_primitive", type="uv_sphere", name="S", dimensions=[2, 2, 2])
        self.ok("modifier_add", object="S", type="DECIMATE", settings={"ratio": 0.5})
        r = self.ok("modifier_apply", object="S")
        self.assertLess(r["faces"], 512 * 2 * 0.6)
        self.ok("modifier_add", object="S", type="REMESH", settings={"mode": "VOXEL", "voxel_size": 0.2})
        self.assertGreater(self.ok("modifier_apply", object="S")["faces"], 100)
        self.ok("create_primitive", type="plane", name="P", dimensions=[0.5, 0.5, 0], location=[0, 0, 5])
        self.ok("modifier_add", object="P", type="SHRINKWRAP", settings={"target": "S"})
        self.ok("modifier_apply", object="P")
        self.assertLess(self.ok("measure", kind="bounds", object="P")["max"][2], 2.2)

    def test_apply_on_shared_mesh_is_refused(self):
        self.cube("C")
        self.ok("duplicate_object", object="C", name="D", linked=True)
        self.ok("modifier_add", object="C", type="SUBSURF")
        self.fails("modifier_apply", "SHARED_MESH", object="C")
