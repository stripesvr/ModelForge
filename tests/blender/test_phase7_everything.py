"""Phase 7: the rest of Blender. Generic reach (operators, properties, nodes), scene, animation, rigging, physics, quality."""
import math
import os
import re

import bpy
from mathutils import Vector

from helpers import ToolCase, ART
from modelforge import core, tools_eye as eye, tools_quality


class Case(ToolCase):
    def setUp(self):
        super().setUp()
        for coll in (bpy.data.images, bpy.data.materials, bpy.data.actions, bpy.data.node_groups, bpy.data.lights,
                     bpy.data.curves, bpy.data.armatures):
            for d in list(coll):
                coll.remove(d)
        sc = bpy.context.scene
        sc.frame_start, sc.frame_end = 1, 250
        sc.frame_set(1)
        if sc.rigidbody_world is not None:
            bpy.ops.rigidbody.world_remove()

    def box(self, name="Cube", size=2.0, **kw):
        return self.cube(name, size, origin="center", **kw)

    def top_z(self, name):
        return self.ok("object_info", object=name)["bbox_world"]["max"][2]


class Search(Case):
    def test_finds_operators_nodes_and_tools(self):
        r = self.ok("blender_search", query="subdivide", kind="operators")
        self.assertIn("mesh.subdivide", [x["name"] for x in r["results"]])
        r = self.ok("blender_search", query="noise texture", kind="nodes")
        self.assertIn("ShaderNodeTexNoise", [x["name"] for x in r["results"]])
        r = self.ok("blender_search", query="paint")
        self.assertEqual(r["results"][0]["kind"], "tool")
        self.assertIn("texture_paint", [x["name"] for x in r["results"][:3]])
        self.assertIn("TRACK_TO", [x["name"] for x in self.ok("blender_search", query="track", kind="constraints")["results"]])
        self.assertEqual(self.ok("blender_search", query="zzzqqq")["total"], 0)


class Operators(Case):
    def test_describe_lists_arguments(self):
        r = self.ok("operator_describe", operator="mesh.subdivide")
        args = {x["name"]: x for x in r["arguments"]}
        self.assertEqual(args["number_cuts"]["type"], "int")
        self.assertEqual(args["number_cuts"]["default"], 1)
        self.assertTrue(r["allowed"])
        self.assertFalse(self.ok("operator_describe", operator="wm.save_mainfile")["allowed"])
        self.fails("operator_describe", "UNKNOWN_OPERATOR", operator="mesh.subdivvide")

    def test_call_runs_in_the_right_mode_and_returns_to_object_mode(self):
        self.box()
        r = self.call("operator_call", operator="mesh.subdivide", args={"number_cuts": 1}, object="Cube", mode="EDIT", select_all=True)
        self.assertTrue(r["ok"], r.get("error"))
        self.assertEqual(r["mode"], "OBJECT")
        self.assertStats("Cube", 26, 48, 24)
        self.assertEqual(r["diff"]["changed"]["Cube"]["verts"], [8, 26])
        self.ok("restore", checkpoint_id=r["checkpoint_id"])
        self.assertStats("Cube", 8, 12, 6)

    def test_angles_are_degrees_and_arguments_are_checked(self):
        self.box()
        self.ok("operator_call", operator="mesh.primitive_cone_add", args={"rotation": [0, 0, 90], "location": [3, 0, 0]})
        cone = next(o for o in bpy.data.objects if o.name.startswith("Cone"))
        self.assertAlmostEqual(cone.rotation_euler.z, math.pi / 2, places=5)
        r = self.fails("operator_call", "UNKNOWN_ARGUMENT", operator="mesh.subdivide", args={"cuts": 2}, object="Cube", mode="EDIT")
        self.assertIn("number_cuts", r["error"]["hint"])
        self.fails("operator_call", "BAD_ARGUMENT", operator="mesh.subdivide", args={"number_cuts": "two"}, object="Cube", mode="EDIT")
        self.fails("operator_call", "BAD_ARGUMENT", operator="mesh.subdivide", args={"number_cuts": 100000}, object="Cube", mode="EDIT")
        self.fails("operator_call", "CANNOT_RUN", operator="mesh.subdivide", object="Cube")
        self.assertEqual(core.current_mode(), "OBJECT")

    def test_script_file_and_app_operators_are_refused(self):
        self.box()
        for op in ("script.python_file_run", "wm.quit_blender", "wm.save_mainfile", "export_scene.gltf", "image.save_as",
                   "preferences.addon_enable", "text.run_script", "wm.open_mainfile", "render.render", "ed.undo",
                   "wm.read_factory_settings", "object.bake_image" if False else "image.open"):
            r = self.call("operator_call", operator=op)
            self.assertFalse(r["ok"], op)
            self.assertEqual(r["error"]["code"], "REFUSED", "%s: %s" % (op, r["error"]))
        self.assertIsNotNone(bpy.data.objects.get("Cube"))


class Data(Case):
    def test_get_set_with_units(self):
        self.box()
        r = self.ok("data_set", values={"scene.render.resolution_x": 640, 'objects["Cube"].location': [1, 2, 3],
                                        'objects["Cube"].rotation_euler': [0, 0, 90]})
        o = bpy.data.objects["Cube"]
        self.assertEqual(bpy.context.scene.render.resolution_x, 640)
        self.assertEqual(list(o.location), [1, 2, 3])
        self.assertAlmostEqual(o.rotation_euler.z, math.pi / 2, places=5)
        self.assertEqual(r["set"]['objects["Cube"].location']["previous"], [0, 0, 0])
        got = self.ok("data_get", paths=['objects["Cube"].rotation_euler', 'objects["Cube"].location[2]', "scene.frame_end"])["values"]
        self.assertAlmostEqual(got['objects["Cube"].rotation_euler'][2], 90, places=3)
        self.assertEqual(got['objects["Cube"].location[2]'], 3)
        self.ok("data_set", values={'objects["Cube"].location[2]': 5})
        self.assertEqual(o.location.z, 5)
        self.ok("light_create", name="L", type="POINT")
        self.ok("data_set", values={'lights["L"].color': [0.5, 0.5, 0.5]})
        self.assertAlmostEqual(bpy.data.lights["L"].color[0], core.to_linear([0.5])[0], places=4)
        self.assertAlmostEqual(self.ok("data_get", paths=['lights["L"].color'])["values"]['lights["L"].color'][0], 0.5, places=3)

    def test_pointers_enums_and_ranges(self):
        self.box()
        self.box("Target", location=[5, 0, 0])
        self.ok("modifier_add", object="Cube", type="SHRINKWRAP", name="Wrap")
        self.ok("data_set", values={'objects["Cube"].modifiers["Wrap"].target': "Target",
                                    'objects["Cube"].modifiers["Wrap"].wrap_method': "PROJECT"})
        mod = bpy.data.objects["Cube"].modifiers["Wrap"]
        self.assertEqual(mod.target.name, "Target")
        self.assertEqual(mod.wrap_method, "PROJECT")
        self.ok("data_set", values={'objects["Cube"].modifiers["Wrap"].target': None} if False else {'objects["Cube"].modifiers["Wrap"].offset': 0.5})
        self.ok("data_set", values={'objects["Cube"].modifiers["Wrap"].target': 'objects["Target"]'})
        self.assertEqual(mod.target.name, "Target")
        r = self.fails("data_set", "BAD_ARGUMENT", values={'objects["Cube"].modifiers["Wrap"].wrap_method': "PROJEKT"})
        self.assertIn("PROJECT", r["error"]["hint"])
        self.fails("data_set", "BAD_ARGUMENT", values={"scene.render.resolution_x": -5})
        self.fails("data_set", "BAD_ARGUMENT", values={"scene.render.resolution_x": "wide"})
        self.fails("data_set", "NOT_FOUND", values={'objects["Cube"].modifiers["Wrap"].target': "Nobody"})
        r = self.fails("data_set", "NO_SUCH_PROPERTY", values={'objects["Cube"].locaton': [0, 0, 0]})
        self.assertIn("location", r["error"]["hint"])
        self.fails("data_set", "READ_ONLY", values={'objects["Cube"].dimensions[0]': 1} if False else {'objects["Cube"].users': 3})
        self.fails("data_get", "NOT_FOUND", paths=['objects["Ghost"].location'])

    def test_describe_discovers_settings(self):
        self.box()
        r = self.ok("data_describe", path="scene.render", filter="resolution")
        props = {p["name"]: p for p in r["properties"]}
        self.assertEqual(props["resolution_x"]["value"], bpy.context.scene.render.resolution_x)
        self.assertEqual(props["resolution_x"]["type"], "int")
        self.assertIn("Cube", self.ok("data_describe", path="objects")["items"])
        top = self.ok("data_describe", path="")
        self.assertIn("objects", [x["name"] for x in top["items"]])
        self.assertNotIn("texts", [x["name"] for x in top["items"]])
        r = self.ok("data_describe", path='objects["Cube"]', filter="rotation_euler")
        self.assertEqual(r["properties"][0]["unit"], "degrees")

    def test_nothing_is_evaluated_and_script_carriers_are_refused(self):
        self.box()
        o = bpy.data.objects["Cube"]
        o.driver_add("location", 0)
        bpy.data.texts.new("notes")
        for path in ('objects["Cube"].animation_data.drivers[0].driver.expression', 'texts["notes"].name', "texts", "window_managers"):
            r = self.call("data_set", values={path: "x"})
            self.assertEqual(r["error"]["code"], "REFUSED", "%s: %s" % (path, r["error"]))
        o = bpy.data.objects["Cube"]
        for path in ("__import__('os').system('echo hi')", 'objects["Cube"].__class__', "objects[\"Cube\"].location; 1", "scene.render.resolution_x = 5"):
            r = self.call("data_get", paths=[path])
            self.assertIn(r["error"]["code"], ("BAD_PATH", "NO_SUCH_PROPERTY"), "%s: %s" % (path, r["error"]))
        self.assertEqual(o.animation_data.drivers[0].driver.expression, "0.0", "the expression was never written")
        bpy.data.texts.remove(bpy.data.texts["notes"])


class Nodes(Case):
    def test_shader_graph_build_and_inspect(self):
        self.box()
        r = self.ok("node_edit", material="Rock", operations=[
            {"op": "add", "type": "ShaderNodeTexNoise", "name": "Grain", "inputs": {"Scale": 12.0}},
            {"op": "add", "type": "ShaderNodeValToRGB", "name": "Ramp"},
            {"op": "link", "from": "Grain.Fac", "to": "Ramp.Fac"},
            {"op": "link", "from": "Ramp.Color", "to": "Principled BSDF.Base Color"},
            {"op": "set", "node": "Principled BSDF", "inputs": {"Roughness": 0.25, "Emission Color": [1.0, 0.5, 0.0]}}])
        self.assertTrue(r["created"])
        nt = bpy.data.materials["Rock"].node_tree
        bsdf = nt.nodes["Principled BSDF"]
        self.assertEqual(bsdf.inputs["Base Color"].links[0].from_node.name, "Ramp")
        self.assertAlmostEqual(bsdf.inputs["Roughness"].default_value, 0.25)
        self.assertAlmostEqual(bsdf.inputs["Emission Color"].default_value[1], core.to_linear([0.5])[0], places=4)
        self.assertAlmostEqual(nt.nodes["Grain"].inputs["Scale"].default_value, 12.0)
        insp = self.ok("node_inspect", material="Rock")
        self.assertIn({"from": "Ramp.Color", "to": "Principled BSDF.Base Color"}, insp["links"])
        rough = next(i for n in insp["nodes"] if n["name"] == "Principled BSDF" for i in n["inputs"] if i["name"] == "Roughness")
        self.assertAlmostEqual(rough["value"], 0.25, places=5)
        self.ok("node_edit", material="Rock", operations=[{"op": "unlink", "to": "Principled BSDF.Base Color"}, {"op": "remove", "node": "Grain"}])
        self.assertFalse(bsdf.inputs["Base Color"].is_linked)
        self.assertIsNone(nt.nodes.get("Grain"))

    def test_errors_name_the_operation_and_the_choices(self):
        self.ok("node_edit", material="M", operations=[{"op": "set", "node": "Principled BSDF", "inputs": {"Roughness": 0.5}}])
        r = self.fails("node_edit", "SOCKET_NOT_FOUND", material="M", operations=[{"op": "set", "node": "Principled BSDF", "inputs": {"Shinyness": 1}}])
        self.assertIn("Roughness", r["error"]["hint"])
        self.assertIn("Operation 0", r["error"]["message"])
        r = self.fails("node_edit", "UNKNOWN_NODE_TYPE", material="M", operations=[{"op": "add", "type": "ShaderNodeTexNoize"}])
        self.assertIn("ShaderNodeTexNoise", r["error"]["hint"])
        self.fails("node_edit", "REFUSED", material="M", operations=[{"op": "add", "type": "ShaderNodeScript"}])
        self.fails("node_edit", "NODE_NOT_FOUND", material="M", operations=[{"op": "remove", "node": "Ghost"}])
        self.fails("node_edit", "BAD_ARGUMENT", operations=[{"op": "clear"}])
        self.fails("node_inspect", "MATERIAL_NOT_FOUND", material="Ghost")
        # a failed edit rolls the material back
        before = len(bpy.data.materials["M"].node_tree.nodes)
        self.fails("node_edit", "NODE_NOT_FOUND", material="M", operations=[{"op": "add", "type": "ShaderNodeTexNoise"}, {"op": "remove", "node": "Ghost"}])
        self.assertEqual(len(bpy.data.materials["M"].node_tree.nodes), before)

    def test_geometry_nodes_move_the_mesh(self):
        self.box()
        self.assertAlmostEqual(self.top_z("Cube"), 1.0, places=4)
        r = self.ok("node_edit", object="Cube", modifier="Lift", operations=[
            {"op": "add", "type": "GeometryNodeSetPosition", "name": "Move", "inputs": {"Offset": [0, 0, 1.5]}},
            {"op": "link", "from": "Group Input.Geometry", "to": "Move.Geometry"},
            {"op": "link", "from": "Move.Geometry", "to": "Group Output.Geometry"}])
        self.assertTrue(r["created"])
        self.assertAlmostEqual(self.top_z("Cube"), 2.5, places=4)
        self.ok("node_edit", object="Cube", modifier="Lift", operations=[{"op": "set", "node": "Move", "inputs": {"Offset": [0, 0, 3.0]}}])
        self.assertAlmostEqual(self.top_z("Cube"), 4.0, places=4)

    def test_world_and_compositor_graphs(self):
        self.ok("world_set", color=[0.2, 0.3, 0.4], strength=2.0)
        insp = self.ok("node_inspect", world=True)
        bg = next(n for n in insp["nodes"] if n["type"] == "ShaderNodeBackground")
        col = next(i for i in bg["inputs"] if i["name"] == "Color")["value"]
        self.assertAlmostEqual(col[1], 0.3, places=3)
        self.ok("node_edit", world=True, operations=[{"op": "set", "node": bg["name"], "inputs": {"Strength": 0.5}}])
        self.assertAlmostEqual(bpy.context.scene.world.node_tree.nodes[bg["name"]].inputs["Strength"].default_value, 0.5)
        r = self.ok("node_edit", compositor=True, operations=[{"op": "add", "type": "CompositorNodeBlur", "name": "Soft"}])
        self.assertIn("Soft", [n["name"] for n in r["nodes"]])


class Scene(Case):
    def test_lights_aim_and_presets_replace_themselves(self):
        self.box()
        r = self.ok("light_create", name="Key", type="AREA", location=[3, -3, 4], look_at=[0, 0, 0], energy=800, color=[1, 0.5, 0.5])
        o = bpy.data.objects["Key"]
        aim = o.matrix_world.to_3x3() @ Vector((0, 0, -1))
        self.assertGreater(aim.dot((Vector((0, 0, 0)) - o.location).normalized()), 0.9999)
        self.assertEqual(o.data.energy, 800)
        self.assertEqual(r["type"], "AREA")
        r = self.ok("lighting_preset", preset="three_point", objects=["Cube"])
        self.assertEqual(len(r["lights"]), 3)
        r = self.ok("lighting_preset", preset="outdoor_sun", objects=["Cube"])
        lights = [x for x in bpy.data.objects if x.type == "LIGHT"]
        self.assertEqual(sorted(x.name for x in lights), ["Key", "MF_Light_Sun"])
        self.assertEqual(bpy.data.objects["MF_Light_Sun"].data.type, "SUN")

    def test_camera_frames_the_model_and_final_render_writes_backed_up_files(self):
        self.box()
        self.ok("material_create", name="Red", base_color=[0.9, 0.1, 0.1], assign_to="Cube")
        out = os.path.join(ART, "final")
        os.makedirs(out, exist_ok=True)
        for f in os.listdir(out):
            if os.path.isfile(os.path.join(out, f)):
                os.remove(os.path.join(out, f))
        self.fails("render_final", "NO_CAMERA", filepath=os.path.join(out, "shot.png"))
        self.ok("render_settings", resolution=[160, 120])          # the camera frames for the picture's shape
        r = self.ok("camera_create", name="Shot", view="three_quarter", objects=["Cube"], orthographic=False)
        self.assertTrue(r["active"])
        self.ok("lighting_preset", preset="three_point", objects=["Cube"])
        s = self.ok("render_settings", engine="eevee", resolution=[160, 120], samples=8)
        self.assertEqual(s["resolution"], [160, 120])
        self.assertEqual(s["camera"], "Shot")
        path = os.path.join(out, "shot.png")
        r = self.ok("render_final", filepath=path)
        img = eye.read_png(path)
        self.assertEqual(img.shape[:2], (120, 160))
        centre = img[50:70, 70:90, :3].reshape(-1, 3).mean(axis=0)
        self.assertGreater(centre[0], 0.25, "the lit red cube is in the middle of the frame")
        self.assertGreater(centre[0], centre[1] * 2)
        self.assertLess(float(img[2:8, 2:8, :3].mean()), 0.2, "dark background in the corner")
        self.assertIsNone(r["backup"])
        r = self.ok("render_final", filepath=path)
        self.assertTrue(os.path.isfile(r["backup"][0]))
        keep = (bpy.context.scene.render.filepath, bpy.context.scene.frame_current)
        r = self.ok("render_final", filepath=os.path.join(out, "seq.png"), animation=True, frame_start=1, frame_end=3)
        self.assertEqual([os.path.basename(f) for f in r["files"]], ["seq_0001.png", "seq_0002.png", "seq_0003.png"])
        self.assertTrue(all(os.path.isfile(f) for f in r["files"]))
        self.assertEqual((bpy.context.scene.render.filepath, bpy.context.scene.frame_current), keep)
        self.assertEqual(bpy.context.scene.frame_end, 250)
        self.fails("render_final", "BAD_ARGUMENT", filepath=os.path.join(out, "clip.mp4"))
        self.fails("render_final", "BAD_ARGUMENT", filepath=os.path.join(out, "shot.tiff"))

    def test_video_output(self):
        self.box()
        out = os.path.join(ART, "final")
        os.makedirs(out, exist_ok=True)
        path = os.path.join(out, "clip.mp4")
        if os.path.exists(path):
            os.remove(path)
        self.ok("camera_create", name="Shot", view="front", objects=["Cube"])
        self.ok("render_settings", engine="workbench", resolution=[64, 64])
        r = self.ok("render_final", filepath=path, animation=True, frame_start=1, frame_end=4)
        self.assertGreater(r["size_bytes"], 500)
        self.assertEqual(bpy.context.scene.render.image_settings.file_format, "PNG")

    def test_curves_text_and_conversion(self):
        r = self.ok("curve_create", name="Rod", points=[[0, 0, 0], [0, 0, 2]], kind="poly", bevel_depth=0.1)
        self.assertAlmostEqual(r["length"], 2.0, places=4)
        self.assertAlmostEqual(self.ok("object_info", object="Rod")["dimensions"][0], 0.2, delta=0.01)
        r = self.ok("object_convert", object="Rod", target="MESH")
        self.assertEqual(r["type"], "MESH")
        self.assertGreater(r["verts"], 16)
        self.assertTrue(self.ok("validate_mesh", object="Rod")["problems"]["non_manifold_edges"]["count"] == 0)
        r = self.ok("text_create", name="Sign", text="OK", size=0.5, extrude=0.05, to_mesh=True)
        self.assertEqual(r["type"], "MESH")
        self.assertAlmostEqual(r["dimensions"][2], 0.1, delta=0.005)     # depth = 2 x extrude
        self.fails("object_convert", "BAD_ARGUMENT", object="Sign", target="MESH")
        ck = self.ok("curve_create", name="Loop", points=[[0, 0, 0], [1, 0, 0], [1, 1, 0]], closed=True)
        self.assertGreater(ck["length"], 3.0)

    def test_import_scales_and_grounds(self):
        self.box("Crate", 2.0)
        path = os.path.join(ART, "imp", "crate.glb")
        self.ok("export_model", filepath=path, objects=["Crate"])
        self.ok("delete_object", object="Crate")
        r = self.ok("import_model", filepath=path, scale_to_height=0.5, on_ground=True)
        self.assertAlmostEqual(r["bounds"]["dimensions"][2], 0.5, places=4)
        self.assertAlmostEqual(r["bounds"]["min"][2], 0.0, places=4)
        self.assertAlmostEqual(r["bounds"]["dimensions"][0], 0.5, places=4)
        self.fails("import_model", "FILE_NOT_FOUND", filepath=os.path.join(ART, "imp", "nope.glb"))
        self.fails("import_model", "FILE_NOT_FOUND" if False else "BAD_ARGUMENT", filepath=__file__)


class Animation(Case):
    def test_keys_interpolate_and_can_be_seen(self):
        self.box()
        r = self.ok("keyframe_insert", object="Cube", property="location", interpolation="LINEAR",
                    keys=[{"frame": 1, "value": [0, 0, 0]}, {"frame": 25, "value": [0, 0, 2]}])
        self.assertEqual(r["fcurves"], 3)
        self.assertEqual(self.ok("frame_set", frame=13)["frame"], 13)
        self.assertAlmostEqual(bpy.data.objects["Cube"].matrix_world.translation.z, 1.0, places=4)
        info = self.ok("animation_info", object="Cube")
        self.assertEqual(info["frame_range"], [1.0, 25.0])
        zc = next(c for c in info["curves"] if c["property"] == "location" and c["index"] == 2)
        self.assertEqual(zc["keys"], [[1.0, 0.0], [25.0, 2.0]])
        self.assertEqual(zc["interpolation"], ["LINEAR"])
        sheet = self.ok("animation_contact_sheet", frames=[1, 13, 25], objects=["Cube"], view="front", resolution=96, mode="silhouette")
        self.assertAlmostEqual(sheet["moved"]["Cube"], 2.0, places=4)
        self.assertEqual(bpy.context.scene.frame_current, 13)
        img = eye.read_png(sheet["filepath"])
        tiles = [img[:, i * 100:i * 100 + 96, 0] > 0.5 for i in range(3)]
        rows = [float(t.nonzero()[0].mean()) for t in tiles]
        self.assertGreater(rows[0] - rows[1], 15, "the cube is higher in each later tile")
        self.assertGreater(rows[1] - rows[2], 15)

    def test_rotation_in_degrees_single_channel_and_data_properties(self):
        self.box()
        self.ok("keyframe_insert", object="Cube", property="rotation_euler", keys=[{"frame": 1, "value": [0, 0, 0]}, {"frame": 11, "value": [0, 0, 90]}])
        self.ok("frame_set", frame=11)
        self.assertAlmostEqual(bpy.data.objects["Cube"].rotation_euler.z, math.pi / 2, places=5)
        r = self.ok("keyframe_insert", object="Cube", property="location[0]", keys=[{"frame": 1, "value": 0}, {"frame": 5, "value": 4}])
        self.assertEqual(r["fcurves"], 1)
        self.ok("light_create", name="Lamp", type="POINT")
        self.ok("keyframe_insert", object="Lamp", property="data.energy", keys=[{"frame": 1, "value": 0}, {"frame": 9, "value": 800}], interpolation="LINEAR")
        self.ok("frame_set", frame=5)
        self.assertAlmostEqual(bpy.data.lights["Lamp"].energy, 400, delta=0.5)
        self.assertEqual(self.ok("animation_info", object="Lamp")["curves"][0]["owner"], "data")
        self.fails("keyframe_insert", "NO_SUCH_PROPERTY", object="Cube", property="locaton", keys=[{"frame": 1}])
        self.fails("keyframe_insert", "BAD_ARGUMENT", object="Cube", keys=[{"value": [0, 0, 0]}])

    def test_delete_keys_and_restore_undoes_animation(self):
        self.box()
        ck = self.ok("checkpoint", label="still")["checkpoint_id"]
        self.ok("keyframe_insert", object="Cube", keys=[{"frame": 1, "value": [0, 0, 0]}, {"frame": 10, "value": [3, 0, 0]}, {"frame": 20, "value": [0, 0, 0]}])
        r = self.ok("keyframe_delete", object="Cube", property="location", frames=[10])
        self.assertEqual(r["removed"], 3)
        self.ok("frame_set", frame=10)
        self.assertAlmostEqual(bpy.data.objects["Cube"].location.x, 0.0, places=4)
        mid = self.ok("checkpoint", label="two keys")["checkpoint_id"]
        self.ok("keyframe_insert", object="Cube", keys=[{"frame": 10, "value": [9, 0, 0]}])
        self.ok("restore", checkpoint_id=mid)
        self.ok("frame_set", frame=10)
        self.assertAlmostEqual(bpy.data.objects["Cube"].location.x, 0.0, places=4)
        self.assertEqual(self.ok("animation_info", object="Cube")["curves"][0]["key_count"], 2)
        self.ok("keyframe_delete", object="Cube", property="location")
        self.fails("keyframe_delete", "NO_KEYS", object="Cube", property="location")
        self.ok("restore", checkpoint_id=ck)
        self.assertEqual(self.ok("animation_info", object="Cube")["curves"], [])

    def test_shape_keys_and_constraints(self):
        self.box()
        top = [v.index for v in bpy.data.objects["Cube"].data.vertices if v.co.z > 0]
        r = self.ok("shape_key", object="Cube", action="add", name="Tall", value=1.0, offsets=[{"index": i, "offset": [0, 0, 1]} for i in top])
        self.assertEqual([k["name"] for k in r["shape_keys"]], ["Basis", "Tall"])
        self.assertAlmostEqual(self.top_z("Cube"), 2.0, places=4)
        self.ok("shape_key", object="Cube", action="set", name="Tall", value=0.5)
        self.assertAlmostEqual(self.top_z("Cube"), 1.5, places=4)
        self.ok("keyframe_insert", object="Cube", property='data.shape_keys.key_blocks["Tall"].value',
                keys=[{"frame": 1, "value": 0}, {"frame": 11, "value": 1}], interpolation="LINEAR")
        self.ok("frame_set", frame=6)
        self.assertAlmostEqual(self.top_z("Cube"), 1.5, places=3)
        self.assertEqual(self.ok("animation_info", object="Cube")["curves"][0]["owner"], "shape_keys")
        self.fails("shape_key", "NOT_FOUND", object="Cube", action="set", name="Wide")
        self.box("Aim", 0.5, location=[0, -5, 0])
        self.ok("constraint_add", object="Cube", type="limit_location", properties={"use_max_z": True, "max_z": 0.25})
        self.ok("set_transform", object="Cube", location=[0, 0, 4])
        self.assertAlmostEqual(bpy.data.objects["Cube"].matrix_world.translation.z, 0.25, places=4)
        r = self.ok("constraint_add", object="Aim", type="TRACK_TO", target="Cube", properties={"track_axis": "TRACK_Y", "up_axis": "UP_Z"})
        self.assertEqual(bpy.data.objects["Aim"].constraints[r["constraint"]].target.name, "Cube")
        r = self.fails("constraint_add", "BAD_ARGUMENT", object="Cube", type="TRACK_TOO")
        self.assertIn("TRACK_TO", r["error"]["hint"])
        n = len(bpy.data.objects["Cube"].constraints)
        self.fails("constraint_add", "NO_SUCH_PROPERTY", object="Cube", type="LIMIT_LOCATION", properties={"max_zed": 1})
        self.assertEqual(len(bpy.data.objects["Cube"].constraints), n)


class Rigging(Case):
    def rig(self):
        self.ok("create_primitive", type="cylinder", name="Arm", dimensions=[0.2, 0.2, 2.0], segments=12)
        self.ok("operator_call", operator="mesh.subdivide", args={"number_cuts": 7}, object="Arm", mode="EDIT", select_all=True)
        return self.ok("armature_create", name="Rig", bones=[
            {"name": "Lower", "head": [0, 0, 0], "tail": [0, 0, 1]},
            {"name": "Upper", "head": [0, 0, 1], "tail": [0, 0, 2], "parent": "Lower", "connect": True}])

    def test_bones_bind_and_pose_deforms_the_mesh(self):
        r = self.rig()
        self.assertEqual([(b["name"], b["parent"]) for b in r["bones"]], [("Lower", None), ("Upper", "Lower")])
        self.assertAlmostEqual(r["bones"][1]["length"], 1.0, places=5)
        b = self.ok("armature_bind", object="Arm", armature="Rig", method="automatic")
        self.assertEqual(b["unweighted_vertices"], 0, b)
        self.assertGreater(b["groups"]["Lower"], 10)
        self.assertGreater(b["groups"]["Upper"], 10)
        self.assertAlmostEqual(self.top_z("Arm"), 2.0, places=3)
        p = self.ok("pose_bone", armature="Rig", bone="Upper", rotation_deg=[90, 0, 0])
        self.assertAlmostEqual(p["tail_world"][2], 1.0, delta=0.001)
        self.assertAlmostEqual(abs(p["tail_world"][1]), 1.0, delta=0.001)
        bb = self.ok("object_info", object="Arm")["bbox_world"]
        self.assertLess(bb["max"][2], 1.4, "the upper half folded over")
        self.assertGreater(bb["max"][1] - bb["min"][1], 0.9)
        self.ok("pose_bone", armature="Rig", reset=True)
        self.assertAlmostEqual(self.top_z("Arm"), 2.0, places=3)

    def test_bone_keys_and_manual_weights(self):
        self.rig()
        self.ok("armature_bind", object="Arm", armature="Rig", method="empty")
        r = self.ok("vertex_group", object="Arm", action="list")
        self.assertEqual({g["name"]: g["vertices"] for g in r["groups"]}, {"Lower": 0, "Upper": 0})
        upper = [v.index for v in bpy.data.objects["Arm"].data.vertices if v.co.z > 1.01]
        r = self.ok("vertex_group", object="Arm", action="assign", name="Upper", indices=upper)
        self.assertEqual(next(g for g in r["groups"] if g["name"] == "Upper")["vertices"], len(upper))
        self.ok("pose_bone", armature="Rig", bone="Upper", rotation_deg=[0, 0, 0], frame=1)
        self.ok("pose_bone", armature="Rig", bone="Upper", rotation_deg=[90, 0, 0], frame=11)
        self.ok("frame_set", frame=11)
        self.assertLess(self.top_z("Arm"), 1.4)
        self.ok("frame_set", frame=1)
        self.assertAlmostEqual(self.top_z("Arm"), 2.0, places=3)
        self.ok("keyframe_insert", object="Rig", bone="Lower", property="rotation_euler", keys=[{"frame": 1, "value": [0, 0, 0]}, {"frame": 5, "value": [0, 45, 0]}])
        self.assertTrue(any("Lower" in c["property"] for c in self.ok("animation_info", object="Rig")["curves"]))
        self.fails("pose_bone", "BONE_NOT_FOUND", armature="Rig", bone="Wrist", rotation_deg=[1, 0, 0])
        self.fails("armature_create", "BAD_ARGUMENT", name="Bad", bones=[{"name": "A", "head": [0, 0, 0], "tail": [0, 0, 0]}])
        self.assertIsNone(bpy.data.objects.get("Bad"), "a failed create leaves nothing behind")
        self.fails("vertex_group", "INDEX_OUT_OF_RANGE", object="Arm", action="assign", name="Upper", indices=[99999])


class Physics(Case):
    def test_a_box_falls_and_comes_to_rest_on_the_floor(self):
        self.ok("create_primitive", type="cube", name="Floor", dimensions=[10, 10, 0.2], location=[0, 0, -0.1], origin="center")   # top at z = 0
        self.ok("create_primitive", type="cube", name="Shelf", dimensions=[1, 1, 0.2], location=[20, 0, 0])              # origin at its base
        self.assertIn("set_origin", self.ok("physics_add", object="Shelf", type="rigid_body_passive", collision_shape="BOX")["settings"]["warning"])
        self.ok("delete_object", object="Shelf")
        self.box("Crate", 1.0, location=[0, 0, 3])
        self.ok("physics_add", object="Floor", type="rigid_body_passive", collision_shape="BOX")
        r = self.ok("physics_add", object="Crate", type="rigid_body_active", mass=2.0, collision_shape="BOX")
        self.assertEqual(r["settings"]["mass"], 2.0)
        sim = self.ok("simulation_run", frame_start=1, frame_end=70, samples=8)
        crate = sim["objects"]["Crate"]
        self.assertAlmostEqual(crate["path"][0]["lowest_z"], 2.5, places=3)
        self.assertAlmostEqual(crate["path"][-1]["lowest_z"], 0.0, delta=0.06)
        self.assertTrue(crate["at_rest"])
        self.assertAlmostEqual(crate["travelled"], 2.5, delta=0.06)
        zs = [p["lowest_z"] for p in crate["path"]]
        self.assertEqual(zs, sorted(zs, reverse=True), "it only ever goes down")
        self.assertTrue(sim["objects"]["Floor"]["at_rest"])
        self.assertAlmostEqual(sim["objects"]["Floor"]["travelled"], 0.0, places=5)

    def test_checkpoints_never_join_the_simulation(self):
        self.ok("create_primitive", type="plane", name="Ground", dimensions=[6, 6, 0])
        self.box("Crate", 0.6, location=[0, 0, 1.6])
        before = self.ok("checkpoint", label="no physics")["checkpoint_id"]
        self.ok("physics_add", object="Ground", type="rigid_body_passive", collision_shape="MESH")
        self.ok("physics_add", object="Crate", type="rigid_body_active", collision_shape="CONVEX_HULL")
        self.ok("checkpoint", label="with physics", objects=["Crate", "Ground"])
        sim = self.ok("simulation_run", frame_start=1, frame_end=60, objects=["Crate"], samples=4)   # checkpoints Crate again
        world = bpy.context.scene.rigidbody_world.collection.objects
        self.assertEqual(sorted(o.name for o in world), ["Crate", "Ground"])
        self.assertAlmostEqual(sim["objects"]["Crate"]["path"][-1]["lowest_z"], 0.0, delta=0.06)
        self.assertTrue(sim["objects"]["Crate"]["at_rest"])
        sheet = self.ok("animation_contact_sheet", frames=[1, 7, 60], objects=["Crate"], view="front", resolution=96, mode="silhouette", isolate=True) \
            if "isolate" in core.TOOLS["animation_contact_sheet"]["args"] else \
            self.ok("animation_contact_sheet", frames=[1, 7, 60], objects=["Crate"], view="front", resolution=96, mode="silhouette")
        self.assertAlmostEqual(sheet["moved"]["Crate"], 1.3, delta=0.06)
        img = eye.read_png(sheet["filepath"])
        tiles = [img[:, i * 100:i * 100 + 96, 0] > 0.5 for i in range(3)]
        tops = [int(t.nonzero()[0].min()) for t in tiles]
        self.assertGreater(tops[1] - tops[0], 3, "part-way down at frame 7")
        self.assertGreater(tops[2] - tops[1], 20, "on the ground at frame 60")
        again = self.ok("simulation_run", frame_start=1, frame_end=60, objects=["Crate"], samples=2)
        self.assertAlmostEqual(again["objects"]["Crate"]["path"][-1]["lowest_z"], 0.0, delta=0.06)
        self.assertEqual(sorted(o.name for o in world), ["Crate", "Ground"])
        self.ok("frame_set", frame=1)
        self.ok("restore", checkpoint_id=before)
        self.assertEqual([o.name for o in bpy.context.scene.rigidbody_world.collection.objects], [])
        self.assertIsNone(bpy.data.objects["Crate"].rigid_body)

    def test_cloth_and_errors(self):
        self.ok("create_primitive", type="plane", name="Sheet", dimensions=[1, 1, 0], location=[0, 0, 1])
        self.ok("operator_call", operator="mesh.subdivide", args={"number_cuts": 6}, object="Sheet", mode="EDIT", select_all=True)
        self.fails("physics_add", "NOT_FOUND", object="Sheet", type="cloth", pin_group="Pins")
        self.ok("physics_add", object="Sheet", type="cloth", properties={"quality": 4})
        self.assertEqual(bpy.data.objects["Sheet"].modifiers["Cloth"].settings.quality, 4)
        sim = self.ok("simulation_run", frame_start=1, frame_end=12, samples=3)
        self.assertLess(sim["objects"]["Sheet"]["path"][-1]["lowest_z"], 0.95, "unpinned cloth falls")
        self.fails("physics_add", "NO_SUCH_PROPERTY", object="Sheet", type="collision", properties={"stickyness": 1})
        self.box("Lone")
        self.ok("delete_object", object="Sheet")
        self.fails("simulation_run", "NO_PHYSICS")


class Quality(Case):
    def test_asset_check_walks_a_cube_from_failing_to_ready(self):
        self.box()
        self.ok("set_transform", object="Cube", scale=[1, 1, 2])
        r = self.ok("asset_check", objects=["Cube"])
        self.assertFalse(r["ready"])
        failed = {c["check"]: c for c in r["checks"] if c["status"] == "fail"}
        self.assertEqual(set(failed), {"scale_applied", "material", "uvs"})
        self.assertIn("apply_transforms", failed["scale_applied"]["fix"])
        self.assertEqual(r["totals"]["triangles"], 12)
        self.ok("apply_transforms", object="Cube", scale=True)
        self.ok("uv_unwrap", object="Cube")
        self.ok("texture_create", name="Skin", width=64, object="Cube")
        r = self.ok("asset_check", objects=["Cube"])
        self.assertTrue(r["ready"])
        warn = {c["check"]: c["detail"] for c in r["checks"] if c["status"] == "warn"}
        self.assertIn("flat colour", warn["texture"])
        self.ok("texture_fill", object="Cube", color=[0.5, 0.3, 0.2], noise=0.3)
        r = self.ok("asset_check", objects=["Cube"])
        self.assertIn("not saved", next(c["detail"] for c in r["checks"] if c["check"] == "texture"))
        self.ok("texture_save", image="Skin")
        r = self.ok("asset_check", objects=["Cube"])
        self.assertEqual(r["summary"], "0 failed, 0 warnings, %d passed" % len(r["checks"]))
        self.assertEqual(r["score"], 100)
        self.assertFalse(self.ok("asset_check", objects=["Cube"], max_triangles=10)["ready"])

    def test_broken_meshes_fail(self):
        self.box()
        self.ok("select_elements", object="Cube", by="indices", indices=[0])
        self.ok("edit_delete", object="Cube", domain="FACE") if "domain" in core.TOOLS["edit_delete"]["args"] else self.ok("edit_delete", object="Cube")
        r = self.ok("asset_check", objects=["Cube"], needs_texture=False, target="print")
        self.assertFalse(r["ready"])
        self.assertIn("watertight", [c["check"] for c in r["checks"] if c["status"] == "fail"])
        r = self.ok("asset_check", objects=["Cube"], needs_texture=False, target="game")
        self.assertTrue(r["ready"], "an open shell is only a warning for a game asset")

    def test_guides_only_name_tools_that_exist(self):
        topics = self.ok("guide")["topics"]
        self.assertEqual(set(topics), set(core.TOOLS["guide"]["args"]["topic"]["enum"]))
        words_ok = {"rotation_euler", "frame_start", "frame_end", "rotation_deg", "bevel_depth", "dof_distance", "color_b", "pin_group",
                    "overlap_fraction", "out_of_bounds_loops", "stretch_ratio", "texel_density", "smart_project", "normal_direction",
                    "pixel_art", "high_poly", "clay_strips", "three_point", "studio_soft", "outdoor_sun", "three_quarter", "checkpoint_id",
                    "can_run_now", "unweighted_vertices", "collision_shape", "rigid_body_passive", "rigid_body_active", "chain_count",
                    "key_blocks", "shape_keys", "use_raytracing", "default_value", "node_tree", "anything_else", "lighting_rendering",
                    "convex_hull", "track_to", "follow_path", "metal_plates", "rusty_metal", "subject_px", "bbox_px",
                    "upper_arm", "mirror_x"}
        # topic names, argument names and option values are fine too (the recipes quote real calls)
        words_ok |= set(topics)
        for spec in core.TOOLS.values():
            for an, ad in spec["args"].items():
                words_ok.add(an)
                words_ok |= {str(e) for e in ad.get("enum", [])}
        for topic in topics:
            text = self.ok("guide", topic=topic)["text"]
            self.assertGreater(len(text), 300, topic)
            for word in set(re.findall(r"\b[a-z]+(?:_[a-z0-9]+)+\b", text)):
                self.assertTrue(word in core.TOOLS or word in words_ok or word.upper() in text,
                                "guide %r mentions %r, which is not a tool" % (topic, word))

    def test_every_tool_has_a_handler_and_the_generic_tools_cover_what_is_left(self):
        self.assertEqual(core.missing_handlers(), [])
        self.assertGreaterEqual(len(core.TOOLS), 121)
        for domain, query in (("hair", "particle system"), ("grease pencil", "grease pencil"), ("video editing", "sequencer strip"),
                              ("uv editing", "uv pack"), ("fluid", "fluid"), ("lattice", "lattice")):
            r = self.ok("blender_search", query=query, kind="operators")
            self.assertGreater(r["total"], 0, "no operators found for %s" % domain)
