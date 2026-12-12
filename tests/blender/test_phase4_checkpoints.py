"""Phase 4: checkpoints restore exactly, stay bounded and never leak into the scene or the file."""
import os

import bpy
import numpy as np

from helpers import ToolCase, ART
from modelforge import checkpoints, core


def fingerprint(name):
    """Everything restore promises to bring back, as comparable data."""
    o = bpy.data.objects[name]
    me = o.data
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    sel = np.empty(n, dtype=bool)
    me.vertices.foreach_get("select", sel)
    polys = [tuple(p.vertices) for p in me.polygons]
    edges = sorted(tuple(sorted(e.vertices)) for e in me.edges)
    uvs = None
    if me.uv_layers:
        uvs = np.empty(len(me.loops) * 2, dtype=np.float32)
        me.uv_layers.active.data.foreach_get("uv", uvs)
        uvs = uvs.tobytes()
    info = core.call("object_info", {"object": name})["result"]
    dg = bpy.context.evaluated_depsgraph_get()
    ev = o.evaluated_get(dg)
    em = ev.to_mesh()
    eco = np.empty(len(em.vertices) * 3, dtype=np.float32)
    em.vertices.foreach_get("co", eco)
    ev.to_mesh_clear()
    return {"co": co.tobytes(), "sel": sel.tobytes(), "polys": polys, "edges": edges, "uvs": uvs,
            "smooth": [p.use_smooth for p in me.polygons], "mat_idx": [p.material_index for p in me.polygons],
            "matrix": [tuple(round(x, 6) for x in row) for row in o.matrix_world],
            "modifiers": info["modifiers"], "materials": info["materials"], "parent": info["parent"],
            "children": info["children"], "collections": info["collections"], "data_name": me.name,
            "props": {k: o[k] for k in o.keys()}, "evaluated": eco.tobytes()}


class Checkpoints(ToolCase):
    def build(self):
        self.cube("Body", 2.0, collection="Model")
        self.cube("Cutter", 0.8, location=[1, 1, 1.6])
        self.cube("Mirror_Target", 0.1, location=[0, 3, 0])
        self.cube("Kid", 0.5, location=[3, 0, 0])
        self.ok("set_parent", object="Kid", parent="Body")
        self.ok("edit_loop_cut", object="Body", edge=1, fraction=0.3, toward=[0, 0, 1])
        self.ok("select_elements", object="Body", by="normal_direction", direction=[0, 0, 1], angle_deg=5)
        self.ok("edit_inset", object="Body", thickness=0.2, depth=-0.1)
        self.ok("uv_unwrap", object="Body")
        self.ok("material_create", name="Base", assign_to="Body")
        self.ok("material_create", name="Trim", base_color=[1, 0, 0], assign_to="Body", selected_faces=True)
        self.ok("shade", object="Body", mode="auto")
        self.ok("modifier_add", object="Body", type="BOOLEAN", settings={"operation": "DIFFERENCE", "object": "Cutter"})
        self.ok("modifier_add", object="Body", type="MIRROR", settings={"mirror_object": "Mirror_Target", "use_axis": [False, True, False]})
        self.ok("modifier_add", object="Body", type="BEVEL", settings={"width": 0.03, "segments": 2})
        self.ok("set_transform", object="Body", location=[0.5, -0.25, 0.1], rotation_deg=[5, 10, 15], scale=[1.1, 0.9, 1.0])
        bpy.data.objects["Body"]["note"] = "hand-set property"
        self.ok("select_elements", object="Body", domain="VERT", by="plane_side", plane_point=[0, 0, 1], plane_normal=[1, 0, 0])

    def wreck(self):
        self.ok("select_elements", object="Body", by="all")
        self.ok("edit_extrude", object="Body", distance=0.3, individual=True)
        self.ok("edit_convert_faces", object="Body", to="triangles")
        self.ok("modifier_remove", object="Body", modifier="Mirror")
        self.ok("modifier_configure", object="Body", modifier="Bevel", settings={"segments": 5})
        self.ok("modifier_apply", object="Body", modifier="Boolean")
        self.ok("set_transform", object="Body", location=[9, 9, 9], scale=[3, 3, 3])
        self.ok("set_parent", object="Kid")
        self.ok("material_create", name="Other", assign_to="Body")
        self.ok("uv_unwrap", object="Body", method="cube")
        self.ok("collection_manage", action="move", collection="Elsewhere", objects=["Body"])
        self.ok("rename_object", object="Kid", name="Renamed")
        self.ok("create_primitive", type="cone", name="Extra")

    def test_restore_is_exact(self):
        self.build()
        before = {n: fingerprint(n) for n in ("Body", "Cutter", "Kid")}
        ck = self.ok("checkpoint", label="built")
        self.assertEqual(sorted(ck["objects"]), ["Body", "Cutter", "Kid", "Mirror_Target"])
        self.wreck()
        self.assertNotEqual(fingerprint("Body")["co"], before["Body"]["co"])
        r = self.ok("restore", checkpoint_id=ck["checkpoint_id"])
        self.assertIn("Extra", r["removed"])
        self.assertIn("Renamed", r["removed"])          # the renamed child counts as new...
        self.assertIn("Kid", r["recreated"])            # ...and the original comes back
        for name, fp in before.items():
            after = fingerprint(name)
            for key in fp:
                self.assertEqual(after[key], fp[key], "%s.%s differs after restore" % (name, key))
        mods = {m.name: m for m in bpy.data.objects["Body"].modifiers}
        self.assertIs(mods["Boolean"].object, bpy.data.objects["Cutter"])
        self.assertIs(mods["Mirror"].mirror_object, bpy.data.objects["Mirror_Target"])
        self.assertIs(bpy.data.objects["Kid"].parent, bpy.data.objects["Body"])

    def test_restore_twice_and_older_checkpoints(self):
        self.cube("C", 2.0)
        first = self.ok("checkpoint", label="one")["checkpoint_id"]
        self.ok("select_elements", object="C", domain="EDGE", by="all")
        self.ok("edit_bevel", object="C", width=0.2)
        second = self.ok("checkpoint", label="two")["checkpoint_id"]
        self.ok("edit_convert_faces", object="C", to="triangles")
        self.ok("restore", checkpoint_id=second)
        self.assertStats("C", 24, 48, 26)
        self.ok("restore", checkpoint_id=second)
        self.assertStats("C", 24, 48, 26)
        self.ok("restore", checkpoint_id=first)
        self.assertStats("C", 8, 12, 6)
        self.ok("restore", checkpoint_id=second)      # forward again
        self.assertStats("C", 24, 48, 26)
        self.fails("restore", "NO_CHECKPOINT", checkpoint_id=9999)

    def test_every_mutating_call_checkpoints_and_reads_do_not(self):
        self.cube("C")
        n0 = len(checkpoints._CKPTS)
        r1 = self.call("set_transform", object="C", location=[1, 0, 0])
        r2 = self.call("select_elements", object="C", by="all")
        self.assertEqual(r2["checkpoint_id"], r1["checkpoint_id"] + 1)
        self.call("object_info", object="C")
        self.call("validate_mesh", object="C")
        self.call("render_view", view="front", resolution=64)
        self.assertEqual(len(checkpoints._CKPTS), n0 + 2)
        self.ok("restore", checkpoint_id=r1["checkpoint_id"])   # state before the move
        self.assertEqual(self.ok("object_info", object="C")["location"], [0.0, 0.0, 0.0])
        listing = self.ok("checkpoint_list")
        self.assertTrue(all(c["auto"] for c in listing["checkpoints"]))
        self.assertEqual(listing["max"], 50)

    def test_at_most_fifty_are_kept_and_old_snapshots_are_freed(self):
        self.cube("C")
        for i in range(60):
            self.ok("set_transform", object="C", location=[i, 0, 0])
        listing = self.ok("checkpoint_list")["checkpoints"]
        self.assertEqual(len(listing), 50)
        snaps = [o for o in bpy.data.objects if o.name.startswith(core.SNAP_PREFIX)]
        self.assertEqual(len(snaps), 50)
        self.assertEqual(len([m for m in bpy.data.meshes if m.name.startswith(core.SNAP_PREFIX)]), 50)
        oldest = listing[0]["checkpoint_id"]
        self.ok("restore", checkpoint_id=oldest)
        self.assertEqual(self.ok("object_info", object="C")["location"], [9.0, 0.0, 0.0])
        self.fails("restore", "NO_CHECKPOINT", checkpoint_id=oldest - 1)

    def test_snapshots_are_invisible_and_not_saved(self):
        self.cube("P")
        self.cube("K", location=[2, 0, 0])
        self.ok("set_parent", object="K", parent="P")
        self.ok("checkpoint", label="x")
        self.ok("set_transform", object="K", location=[3, 0, 0])
        s = self.ok("scene_summary")
        self.assertEqual(sorted(o["name"] for o in s["objects"]), ["K", "P"])
        self.assertEqual(self.ok("object_info", object="P")["children"], ["K"])
        self.assertEqual(self.ok("render_view", view="front", mode="silhouette", resolution=64)["images"].__len__(), 1)
        path = os.path.join(ART, "ckpt_save.blend")
        if os.path.exists(path):
            os.remove(path)
        self.ok("save_blend", filepath=path)
        import shutil
        copy = os.path.join(ART, "ckpt_save_copy.blend")   # Blender refuses to link from the open file
        shutil.copyfile(path, copy)
        with bpy.data.libraries.load(copy) as (src, _dst):
            objs, meshes = list(src.objects), list(src.meshes)
        self.assertEqual([n for n in objs + meshes if n.startswith(core.SNAP_PREFIX)], [])
        self.assertEqual(sorted(objs), ["K", "P"])
        self.ok("restore")   # still works after saving
        self.assertEqual(self.ok("object_info", object="K")["location"], [2.0, 0.0, 0.0])
        self.ok("save_blend")   # and what restore put back is real data that does get saved
        shutil.copyfile(path, copy)
        with bpy.data.libraries.load(copy) as (src, _dst):
            objs, meshes = list(src.objects), list(src.meshes)
        self.assertEqual(sorted(objs), ["K", "P"])
        self.assertEqual(sorted(meshes), ["K", "P"])

    def test_remove_new_objects_can_be_kept(self):
        self.cube("C")
        ck = self.ok("checkpoint")["checkpoint_id"]
        self.cube("Later")
        self.ok("set_transform", object="C", location=[1, 1, 1])
        r = self.ok("restore", checkpoint_id=ck, remove_new_objects=False)
        self.assertEqual(r["removed"], [])
        self.assertEqual(self.ok("scene_summary")["object_count"], 2)
        self.assertEqual(self.ok("object_info", object="C")["location"], [0.0, 0.0, 0.0])

    def test_deleted_boolean_cutter_is_relinked_on_restore(self):
        self.cube("Body", 2.0)
        self.cube("Cutter", 1.0, location=[1, 1, 1.5])
        self.ok("modifier_add", object="Body", type="BOOLEAN", settings={"operation": "DIFFERENCE", "object": "Cutter"})
        ck = self.ok("checkpoint")["checkpoint_id"]
        self.ok("delete_object", object="Cutter")
        self.assertIsNone(bpy.data.objects["Body"].modifiers["Boolean"].object)
        self.ok("restore", checkpoint_id=ck)
        self.assertIs(bpy.data.objects["Body"].modifiers["Boolean"].object, bpy.data.objects["Cutter"])
        self.assertGreater(len(self.ok("object_info", object="Body")["bbox_world"]["min"]), 0)

    def test_multires_and_sculpt_mode_survive_restore(self):
        self.cube("M", 1.0)
        self.ok("multires_setup", object="M", levels=2)
        before = fingerprint("M")
        ck = self.ok("checkpoint")["checkpoint_id"]
        self.ok("sculpt_mode", object="M", action="enter")
        self.assertEqual(bpy.data.objects["M"].mode, "SCULPT")
        self.ok("sculpt_stroke", object="M", brush="inflate", points=[[0, 0, 1]], radius=1.0, strength=1.0, engine="numpy")
        self.ok("modifier_remove", object="M", modifier="Multires")
        self.ok("restore", checkpoint_id=ck)
        after = fingerprint("M")
        self.assertEqual(after["evaluated"], before["evaluated"])
        self.assertEqual(after["co"], before["co"])
        self.assertEqual(bpy.data.objects["M"].modifiers["Multires"].total_levels, 2)

    def test_tool_log(self):
        self.cube("C")
        self.call("object_info", object="Nope")
        log = self.ok("tool_log", limit=5)["calls"]
        self.assertEqual([c["tool"] for c in log], ["create_primitive", "object_info"])
        self.assertTrue(log[0]["ok"])
        self.assertIn("OBJECT_NOT_FOUND", log[1]["error"])


class Files(ToolCase):
    def test_save_backs_up_existing_file(self):
        d = os.path.join(ART, "save_case")
        os.makedirs(d, exist_ok=True)
        for f in os.listdir(d):
            p = os.path.join(d, f)
            if os.path.isfile(p):
                os.remove(p)
        path = os.path.join(d, "scene.blend")
        self.cube("C")
        r = self.ok("save_blend", filepath=path)
        self.assertIsNone(r["backup"])
        self.ok("set_transform", object="C", location=[1, 0, 0])
        r = self.ok("save_blend")
        self.assertTrue(os.path.isfile(r["backup"]))
        self.assertEqual(os.path.basename(os.path.dirname(r["backup"])), "backups")
        with bpy.data.libraries.load(r["backup"]) as (src, _d):
            self.assertEqual(list(src.objects), ["C"])

    def test_export_formats_and_backup(self):
        d = os.path.join(ART, "exp")
        os.makedirs(d, exist_ok=True)
        self.cube("C")
        self.ok("modifier_add", object="C", type="SUBSURF", settings={"levels": 1})
        for ext in ("glb", "fbx", "obj", "stl"):
            path = os.path.join(d, "model." + ext)
            r = self.ok("export_model", filepath=path, objects=["C"])
            self.assertGreater(r["size_bytes"], 100, ext)
            self.assertEqual(r["format"], ext)
            self.assertTrue(os.path.isfile(r["scene_backup"]) and r["scene_backup"].endswith(".blend"), ext)
            self.assertEqual(os.path.basename(os.path.dirname(r["scene_backup"])), "backups")
        r = self.ok("export_model", filepath=os.path.join(d, "model.glb"), objects=["C"])
        self.assertTrue(os.path.isfile(r["backup"]))
        self.fails("export_model", "BAD_ARGUMENT", filepath=os.path.join(d, "model.xyz"))
        self.assertEqual(self.ok("object_info", object="C")["modifiers"][0]["type"], "SUBSURF")  # export applied nothing
