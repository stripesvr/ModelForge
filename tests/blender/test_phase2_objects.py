"""Phase 2: primitives at exact size, transforms, origins, hierarchy, collections, shading."""
import bpy

from helpers import ToolCase


class Objects(ToolCase):
    def test_primitives_have_exact_dimensions_and_stand_on_origin(self):
        for kind in ("cube", "uv_sphere", "ico_sphere", "cylinder", "cone"):
            r = self.ok("create_primitive", type=kind, name="P_" + kind, dimensions=[0.4, 0.6, 1.3], location=[1, 2, 3])
            self.assertEqual(r["dimensions"], [0.4, 0.6, 1.3], kind)
            b = self.ok("measure", kind="bounds", object="P_" + kind)
            self.assertAlmostEqual(b["min"][2], 3.0, places=5, msg=kind)
            self.assertAlmostEqual(b["center"][0], 1.0, places=5, msg=kind)
        r = self.ok("create_primitive", type="torus", name="T", dimensions=[2, 2, 0.5], origin="center")
        self.assertEqual(r["dimensions"], [2.0, 2.0, 0.5])
        r = self.ok("create_primitive", type="cube", name="Centered", origin="center")
        self.assertEqual(self.ok("measure", kind="bounds", object="Centered")["min"][2], -0.5)
        self.fails("create_primitive", "BAD_ARGUMENT", type="torus", dimensions=[1, 1, 0.6])
        self.fails("create_primitive", "BAD_ARGUMENT", type="cube", dimensions=[1, -1, 1])

    def test_set_transform_absolute_relative_dimensions(self):
        self.cube("C", 2.0)
        self.ok("set_transform", object="C", location=[1, 0, 0], rotation_deg=[0, 0, 30], scale=[1, 2, 1])
        r = self.ok("set_transform", object="C", location=[1, 1, 1], rotation_deg=[0, 0, 15], scale=[2, 1, 1], relative=True)
        self.assertEqual(r["location"], [2.0, 1.0, 1.0])
        self.assertEqual(r["rotation_deg"], [0.0, 0.0, 45.0])
        self.assertEqual(r["scale"], [2.0, 2.0, 1.0])
        self.ok("set_transform", object="C", rotation_deg=[0, 0, 0], dimensions=[1, 3, 5])
        self.assertEqual(self.ok("measure", kind="bounds", object="C")["dimensions"], [1.0, 3.0, 5.0])
        self.fails("set_transform", "BAD_ARGUMENT", object="C", dimensions=[1, 1, 1], relative=True)

    def test_apply_transforms_bakes_scale(self):
        self.cube("C", 2.0)
        self.ok("set_transform", object="C", scale=[2, 1, 0.5], rotation_deg=[0, 0, 90])
        r = self.ok("apply_transforms", object="C")
        self.assertEqual(r["scale"], [1.0, 1.0, 1.0])
        self.assertEqual(r["rotation_deg"], [0.0, 0.0, 0.0])
        d = self.ok("measure", kind="bounds", object="C")["dimensions"]
        self.assertEqual(d, [2.0, 4.0, 1.0])

    def test_set_origin_keeps_geometry_in_place(self):
        self.cube("C", 2.0, location=[5, 0, 0])
        before = self.ok("measure", kind="bounds", object="C")
        for to, want in (("center", [5, 0, 1]), ("top_center", [5, 0, 2]), ("bottom_center", [5, 0, 0]),
                         ("world_origin", [0, 0, 0]), ("center_of_mass", [5, 0, 1])):
            r = self.ok("set_origin", object="C", to=to)
            for a, b in zip(r["origin"], want):
                self.assertAlmostEqual(a, b, places=4, msg=to)
            after = self.ok("measure", kind="bounds", object="C")
            self.assertEqual(after["min"], before["min"], to)
            self.assertEqual(after["max"], before["max"], to)
        self.ok("set_origin", object="C", to="point", point=[4, 1, 1])
        self.assertEqual(self.ok("object_info", object="C")["location"], [4.0, 1.0, 1.0])
        self.fails("set_origin", "MISSING_ARGUMENT", object="C", to="point")

    def test_set_origin_does_not_move_children(self):
        self.cube("P", 2.0)
        self.cube("Kid", 0.5, location=[3, 0, 0])
        self.ok("set_parent", object="Kid", parent="P")
        self.ok("set_origin", object="P", to="top_center")
        self.assertEqual(self.ok("measure", kind="bounds", object="Kid")["center"], [3.0, 0.0, 0.25])

    def test_parenting_keeps_world_position(self):
        self.cube("P", 1.0, location=[2, 2, 0])
        self.ok("set_transform", object="P", rotation_deg=[0, 0, 45], scale=[2, 2, 2])
        self.cube("K", 1.0, location=[5, 0, 0])
        r = self.ok("set_parent", object="K", parent="P")
        self.assertEqual(r["parent"], "P")
        self.assertEqual(r["location_world"], [5.0, 0.0, 0.0])
        self.assertEqual(self.ok("object_info", object="P")["children"], ["K"])
        r = self.ok("set_parent", object="K")
        self.assertIsNone(r["parent"])
        self.assertEqual(r["location_world"], [5.0, 0.0, 0.0])
        self.ok("set_parent", object="K", parent="P")
        self.fails("set_parent", "BAD_ARGUMENT", object="P", parent="K")

    def test_rename_duplicate_join_delete(self):
        self.cube("C", 1.0)
        self.assertEqual(self.ok("rename_object", object="C", name="Crate")["previous"], "C")
        self.assertEqual(bpy.data.objects["Crate"].data.name, "Crate")
        d = self.ok("duplicate_object", object="Crate", name="Crate2", offset=[2, 0, 0])
        self.assertEqual(d["location"], [2.0, 0.0, 0.0])
        self.assertIsNot(bpy.data.objects["Crate2"].data, bpy.data.objects["Crate"].data)
        self.fails("rename_object", "NAME_TAKEN", object="Crate2", name="Crate")
        j = self.ok("join_objects", objects=["Crate", "Crate2"], name="Pair")
        self.assertEqual((j["verts"], j["faces"]), (16, 12))
        self.assertEqual(self.ok("measure", kind="bounds", object="Pair")["dimensions"], [3.0, 1.0, 1.0])
        self.assertEqual(self.ok("scene_summary")["object_count"], 1)
        self.assertEqual(self.ok("delete_object", object="Pair")["deleted"], ["Pair"])
        self.assertEqual(self.ok("scene_summary")["object_count"], 0)
        self.assertEqual(self.ok("restore")["recreated"], ["Pair"])
        self.assertStats("Pair", 16, 24, 12)

    def test_delete_with_children_restores_all(self):
        self.cube("P")
        self.cube("K1", location=[2, 0, 0])
        self.cube("K2", location=[4, 0, 0])
        self.ok("set_parent", object="K1", parent="P")
        self.ok("set_parent", object="K2", parent="K1")
        self.assertEqual(sorted(self.ok("delete_object", object="P", delete_children=True)["deleted"]), ["K1", "K2", "P"])
        self.assertEqual(sorted(self.ok("restore")["recreated"]), ["K1", "K2", "P"])
        self.assertEqual(self.ok("object_info", object="K2")["parent"], "K1")
        self.assertEqual(self.ok("object_info", object="K1")["parent"], "P")
        self.assertEqual(self.ok("measure", kind="bounds", object="K2")["center"], [4.0, 0.0, 1.0])

    def test_collections(self):
        self.cube("A")
        self.cube("B")
        self.ok("collection_manage", action="create", collection="Props")
        self.ok("collection_manage", action="create", collection="Small", parent_collection="Props")
        r = self.ok("collection_manage", action="move", collection="Small", objects=["A", "B"])
        self.assertEqual(sorted(r["objects"]), ["A", "B"])
        self.assertEqual(self.ok("object_info", object="A")["collections"], ["Small"])
        self.fails("collection_manage", "NAME_TAKEN", action="create", collection="Props")
        self.assertEqual(sorted(self.ok("collection_manage", action="remove", collection="Small")["objects"]), ["A", "B"])
        self.assertEqual(self.ok("scene_summary")["object_count"], 2)
        self.fails("collection_manage", "COLLECTION_NOT_FOUND", action="remove", collection="Nope")

    def test_shade(self):
        self.cube("C")
        r = self.ok("shade", object="C", mode="auto", angle_deg=30, weighted_normals=True)
        self.assertEqual(r["sharp_edges"], 12)
        self.assertEqual(r["smooth_faces"], 6)
        self.assertEqual(self.ok("object_info", object="C")["modifiers"][0]["type"], "WEIGHTED_NORMAL")
        self.assertEqual(self.ok("shade", object="C", mode="auto", angle_deg=95)["sharp_edges"], 0)
        self.assertEqual(self.ok("shade", object="C", mode="flat")["smooth_faces"], 0)
