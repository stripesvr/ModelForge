"""Phase 10: one-call good-practice tools, forgiving arguments, next-step hints, the finish gate, and the fixes the
benchmark exposed (long paths, skin-weight fallback, strokes that snap to the surface, camera framing)."""
import os

import bpy
import numpy as np
from mathutils import Vector

from helpers import ToolCase, ART
from modelforge import core, hints, tools_craft as craft, tools_eye as eye


class Case(ToolCase):
    def setUp(self):
        super().setUp()
        sc = bpy.context.scene
        for k in ("mf_requirements", "mf_finished"):
            if k in sc:
                del sc[k]
        sc.animation_data_clear()
        for a in list(bpy.data.armatures):
            if a.users == 0:
                bpy.data.armatures.remove(a)

    def rig(self):
        B = [{"name": "Hips", "head": [0, 0, 0.30], "tail": [0, 0, 0.45]},
             {"name": "Spine", "head": [0, 0, 0.45], "tail": [0, 0, 0.60], "parent": "Hips", "connect": True}]
        for s, t in ((1, "L"), (-1, "R")):
            B += [{"name": "UpperArm." + t, "head": [s * 0.2, 0, 0.58], "tail": [s * 0.2, 0, 0.45], "parent": "Spine"},
                  {"name": "LowerArm." + t, "head": [s * 0.2, 0, 0.45], "tail": [s * 0.2, 0, 0.31], "parent": "UpperArm." + t, "connect": True},
                  {"name": "Thigh." + t, "head": [s * 0.08, 0, 0.30], "tail": [s * 0.08, 0, 0.16], "parent": "Hips"},
                  {"name": "Shin." + t, "head": [s * 0.08, 0, 0.16], "tail": [s * 0.08, 0, 0.01], "parent": "Thigh." + t, "connect": True}]
        self.ok("armature_create", name="Rig", bones=B)
        return bpy.data.objects["Rig"]


class Forgiving(Case):
    def test_option_spelling_and_case_are_accepted(self):
        r = self.ok("create_primitive", type="CUBE", name="A")
        self.assertEqual(r["object"], "A")
        self.ok("create_primitive", type="UV Sphere", name="B")
        self.ok("sculpt_stroke", object="B", brush="draw", points=[[0, 0, 1.0]], radius=0.3, symmetry=["x"], engine="numpy")

    def test_object_and_objects_stand_in_for_each_other(self):
        self.ok("create_primitive", type="cube", name="A")
        r = self.ok("asset_check", object="A")                   # the tool takes objects
        self.assertEqual(r["totals"]["objects"], 1)
        self.ok("validate_mesh", objects=["A"])                 # the tool takes object
        self.ok("checkpoint", name="before")                    # name for label
        self.ok("delete_object", name="A")                      # name for object
        self.assertNotIn("A", bpy.data.objects)

    def test_unknown_argument_says_which_one_was_meant(self):
        r = self.call("create_primitive", type="cube", dimension=[1, 1, 1])
        self.assertEqual(r["error"]["code"], "UNKNOWN_ARGUMENT")
        self.assertIn("dimensions", r["error"]["hint"])

    def test_every_error_carries_a_hint_and_every_change_a_next_step(self):
        for tool, args in (("delete_object", {"object": "Nope"}), ("edit_bevel", {"width": "wide"}), ("no_such_tool", {})):
            r = self.call(tool, **args)
            self.assertFalse(r["ok"])
            self.assertTrue(r["error"].get("hint"), r["error"])
        self.assertIn("next", self.ok("create_primitive", type="cube", name="A"))
        self.assertIn("next", self.ok("material_create", name="M", assign_to="A"))
        self.assertNotIn("next", self.ok("scene_summary"))       # read-only tools stay as they were
        missing = [t for t, spec in core.TOOLS.items() if spec.get("mutates") and not hints.for_result(t, spec, {})]
        self.assertLess(len(missing), 40, missing)               # most changing tools have a specific or group hint

    def test_material_goes_to_several_objects_at_once(self):
        for n in "AB":
            self.ok("create_primitive", type="cube", name=n)
        r = self.ok("material_create", name="Red", base_color=[1, 0, 0, 1], assign_to=["A", "B"])
        self.assertEqual(r["assigned_to"], ["A", "B"])
        self.assertEqual(bpy.data.objects["B"].data.materials[0].name, "Red")

    def test_git_bash_style_path_is_understood_on_windows(self):
        if os.name != "nt":
            self.skipTest("Windows only")
        self.ok("create_primitive", type="cube", name="A")
        p = os.path.join(ART, "gitbash.png").replace("\\", "/")
        unix = "/" + p[0].lower() + p[2:]
        r = self.ok("render_view", view="front", resolution=64, filepath=unix)
        self.assertTrue(os.path.isfile(os.path.join(ART, "gitbash.png")), r)

    def test_pictures_are_written_past_the_windows_path_limit(self):
        if os.name != "nt":
            self.skipTest("Windows only")
        self.ok("create_primitive", type="cube", name="A")
        deep = os.path.join(ART, "long", *["a_fairly_long_folder_name_%02d" % i for i in range(9)])
        self.assertGreater(len(deep), 260)
        for tool, args in (("render_view", {"view": "front", "resolution": 64}), ("studio_shot", {"resolution": [96, 72], "auto_exposure": False})):
            path = os.path.join(deep, tool + ".png")
            self.ok(tool, filepath=path, **args)
            self.assertTrue(os.path.isfile(core.long_path(path)), tool)


class Modeling(Case):
    def test_bevel_hard_edges_bevels_and_fixes_shading(self):
        self.ok("create_primitive", type="cube", name="Box", dimensions=[0.3, 0.12, 0.17])
        r = self.ok("bevel_hard_edges", objects=["Box"])
        row = r["objects"][0]
        self.assertEqual(row["sharp_edges"], 12)
        self.assertAlmostEqual(row["width"], 0.12 * 0.02, places=5)       # 2% of the smallest side
        self.assertGreater(len(bpy.data.objects["Box"].data.polygons), 6)
        self.assertTrue(any(m.type == "WEIGHTED_NORMAL" for m in bpy.data.objects["Box"].modifiers))
        self.assertClean("Box")
        np.testing.assert_allclose(list(bpy.data.objects["Box"].dimensions), [0.3, 0.12, 0.17], atol=1e-5)

    def test_blob_blockout_fuses_parts_into_one_closed_mesh(self):
        r = self.ok("blob_blockout", name="Creature", parts=[
            {"shape": "sphere", "center": [0, 0, 0.1], "size": [0.2, 0.3, 0.18]},
            {"shape": "capsule", "start": [0.07, -0.08, 0.08], "end": [0.1, -0.1, 0.0], "radius": 0.03, "mirror_x": True}])
        o = bpy.data.objects["Creature"]
        self.assertGreater(r["verts"], 3000)
        v = self.ok("validate_mesh", object="Creature", max_report=1)
        self.assertEqual(v["problems"]["non_manifold_edges"]["count"], 0)
        co = np.array([list(x.co) for x in o.data.vertices])
        self.assertAlmostEqual(co[:, 0].max(), -co[:, 0].min(), delta=0.01)   # mirrored leg on both sides
        self.assertGreater(co[:, 0].max(), 0.1)                             # the legs reach past the body
        self.assertTrue(all(p.use_smooth for p in o.data.polygons))

    def test_blob_blockout_explains_a_bad_part(self):
        r = self.call("blob_blockout", parts=[{"shape": "capsule", "radius": 0.1}])
        self.assertEqual(r["error"]["code"], "BAD_ARGUMENT")
        self.assertIn("start", r["error"]["hint"])

    def test_stroke_points_off_the_surface_snap_onto_it(self):
        self.ok("create_primitive", type="uv_sphere", name="Ball", dimensions=[1, 1, 1], origin="center")
        self.ok("modifier_add", object="Ball", type="SUBSURF", settings={"levels": 2})
        self.ok("modifier_apply", object="Ball", modifier="Subdivision")
        r = self.ok("sculpt_stroke", object="Ball", brush="draw", points=[[0, 0, 0.62]], radius=0.05, strength=0.8, engine="numpy")
        self.assertGreater(r["moved_verts"], 0)
        self.assertIn("moved onto the surface", " ".join(r.get("notes", [])))


class Surface(Case):
    def test_auto_uv_packs_without_overlap_and_reports_density(self):
        self.ok("create_primitive", type="cube", name="Crate", dimensions=[1, 1, 1])
        r = self.ok("auto_uv", objects=["Crate"], texture_size=1024)
        row = r["objects"][0]
        self.assertEqual(r["margin_px"], 8)
        self.assertLess(row["overlap_fraction"], 0.01)
        self.assertGreater(row["texel_density_px_per_m"], 200)
        self.assertEqual(self.ok("auto_uv", objects=["Crate"], texture_size=2048)["margin_px"], 16)


class Animation(Case):
    def test_walk_cycle_moves_limbs_forward_alternately_and_loops(self):
        arm = self.rig()
        r = self.ok("walk_cycle", armature="Rig", cycle_frames=24)
        self.assertEqual(r["frame_range"], [1, 24])
        self.assertEqual(r["poses"], {"contact": 1, "down": 4, "passing": 7, "up": 10, "contact_other_foot": 13})
        self.assertEqual(r["not_found"], [])
        sc = bpy.context.scene

        def tip(bone, frame):
            sc.frame_set(frame)
            bpy.context.view_layer.update()
            return arm.matrix_world @ arm.pose.bones[bone].tail

        # the character faces -Y: at the first contact the left foot is ahead and the right behind; half a cycle later, swapped
        self.assertLess(tip("Shin.L", 1).y, -0.05)
        self.assertGreater(tip("Shin.R", 1).y, 0.05)
        self.assertGreater(tip("Shin.L", 13).y, 0.05)
        self.assertLess(tip("Shin.R", 13).y, -0.05)
        # arms swing opposite to the leg on the same side
        self.assertGreater(tip("LowerArm.L", 1).y, 0.02)
        self.assertLess(tip("LowerArm.R", 1).y, -0.02)
        # with the feet planted the hips ride lowest while both feet are down (contact) and higher over the standing
        # leg (passing, up), as a real walk does
        self.assertLess(tip("Hips", 1).z, min(tip("Hips", 7).z, tip("Hips", 10).z) - 0.003)
        # it loops, and keeps looping past the keyed range
        for b in ("Shin.L", "LowerArm.R", "Hips"):
            self.assertLess((tip(b, 1) - tip(b, 25)).length, 1e-4)
            self.assertLess((tip(b, 7) - tip(b, 55)).length, 1e-4)
        self.assertEqual((sc.frame_start, sc.frame_end), (1, 24))
        # without planting, the authored bob drops the hips on the down pose
        self.ok("walk_cycle", armature="Rig", cycle_frames=24, plant_feet=False)
        self.assertLess(tip("Hips", 4).z, tip("Hips", 1).z - 0.003)

    def test_walk_cycle_works_whatever_the_bone_roll_and_names_what_it_needs(self):
        B = [{"name": "Pelvis", "head": [0, 0, 0.3], "tail": [0, 0, 0.45]},
             {"name": "L_UpLeg", "head": [0.08, 0, 0.3], "tail": [0.08, 0, 0.16], "parent": "Pelvis", "roll_deg": 73},
             {"name": "R_UpLeg", "head": [-0.08, 0, 0.3], "tail": [-0.08, 0, 0.16], "parent": "Pelvis", "roll_deg": -40}]
        self.ok("armature_create", name="Rig", bones=B)
        arm = bpy.data.objects["Rig"]
        self.ok("walk_cycle", armature="Rig", torso=0)      # the pelvis turn moves the knee sideways on purpose
        bpy.context.scene.frame_set(1)
        bpy.context.view_layer.update()
        self.assertLess((arm.matrix_world @ arm.pose.bones["L_UpLeg"].tail).y, -0.04)
        self.assertAlmostEqual((arm.matrix_world @ arm.pose.bones["L_UpLeg"].tail).x, 0.08, delta=0.003)    # no sideways swing
        self.ok("armature_create", name="Odd", bones=[{"name": "a", "head": [0, 0, 0], "tail": [0, 0, 1]}])
        r = self.call("walk_cycle", armature="Odd")
        self.assertEqual(r["error"]["code"], "BONES_NOT_RECOGNISED")
        self.assertIn("thigh_l", r["error"]["hint"])

    def test_skinning_fills_vertices_automatic_weights_left_out(self):
        from modelforge import tools_anim
        self.ok("create_primitive", type="cube", name="Torso", dimensions=[0.3, 0.18, 0.3], location=[0, 0, 0.3])
        self.ok("create_primitive", type="cube", name="LegL", dimensions=[0.12, 0.14, 0.32], location=[0.08, 0, 0])
        self.ok("join_objects", objects=["Torso", "LegL"], name="Body")
        arm = self.rig()
        r = self.ok("armature_bind", object="Body", armature="Rig")
        self.assertEqual(r["unweighted_vertices"], 0)
        o = bpy.data.objects["Body"]
        for v in o.data.vertices:                                   # weights always add up to one
            self.assertAlmostEqual(sum(g.weight for g in v.groups), 1.0, places=3)
        # what Blender does when automatic weights give up: no weights at all. The fallback fills every vertex,
        # and a separate piece follows the bone it sits on.
        for g in o.vertex_groups:
            g.remove(range(len(o.data.vertices)))
        self.assertEqual(tools_anim._nearest_bone_weights(o, arm), len(o.data.vertices))
        low = min((o.matrix_world @ v.co).z for v in o.data.vertices)
        for v in o.data.vertices:
            self.assertAlmostEqual(sum(g.weight for g in v.groups), 1.0, places=3)
            if (o.matrix_world @ v.co).z < low + 0.01:
                top = max(v.groups, key=lambda g: g.weight)
                self.assertEqual(o.vertex_groups[top.group].name, "Shin.L")


class Presentation(Case):
    def shot(self, **kw):
        path = os.path.join(ART, "studio_%s.png" % kw.get("style", "studio"))
        r = self.ok("studio_shot", filepath=path, resolution=kw.pop("resolution", [320, 240]), **kw)
        return r, eye.read_png(path)[..., :3]

    def test_studio_shot_frames_exposes_and_keeps_colour(self):
        self.ok("create_primitive", type="cube", name="Box", dimensions=[0.3, 0.2, 0.2])
        self.ok("material_create", name="Red", base_color=[0.8, 0.06, 0.05, 1], assign_to="Box")
        r, img = self.shot()
        self.assertLess(r["clipped_fraction"], 0.03)
        self.assertTrue(0.55 < max(r["subject_fill"]) <= 0.95, r["subject_fill"])
        h, w = img.shape[:2]
        centre = img[h // 2 - 10:h // 2 + 10, w // 2 - 10:w // 2 + 10].reshape(-1, 3).mean(axis=0)
        self.assertGreater(centre[0], 2.0 * max(centre[1], centre[2]))         # the box is still red, not washed out
        corner = img[:12, :12].reshape(-1, 3).mean(axis=0)
        self.assertTrue(0.2 < corner.mean() < 0.9, corner)                     # a backdrop, not a black void
        self.assertLess(abs(corner[0] - corner[2]), 0.08)
        names = {o.name for o in bpy.data.objects}
        self.assertTrue({"MF_Stage_Camera", "MF_Stage_Backdrop", "MF_Stage_Key", "MF_Stage_Fill", "MF_Stage_Rim"} <= names)
        # the stage is not part of the model: checks and a second shot ignore and replace it
        self.assertEqual(self.ok("asset_check")["totals"]["objects"], 1)
        self.shot()
        # camera, backdrop, three lights and seven reflection cards (softboxes and flags only reflections see)
        self.assertEqual(sum(1 for o in bpy.data.objects if o.name.startswith("MF_Stage_")), 12)
        cards = [o for o in bpy.data.objects if o.name.startswith("MF_Stage_Card_")]
        self.assertTrue(all(not o.visible_camera and not o.visible_diffuse and o.visible_glossy for o in cards))

    def test_tall_subject_gets_a_tall_picture_and_is_not_cut_off(self):
        self.ok("create_primitive", type="cube", name="Tower", dimensions=[0.3, 0.3, 2.0])
        self.ok("material_create", name="Blue", base_color=[0.1, 0.2, 0.9, 1], assign_to="Tower")
        path = os.path.join(ART, "studio_tall.png")
        r = self.ok("studio_shot", filepath=path)
        self.assertEqual(r["resolution"], [960, 1280])
        img = eye.read_png(path)[..., :3]
        blue = (img[..., 2] > img[..., 0] * 1.6)
        rows = np.where(blue.any(axis=1))[0]
        self.assertGreater(rows.min(), 12)
        self.assertLess(rows.max(), img.shape[0] - 12)

    def test_dark_and_light_styles_differ(self):
        self.ok("create_primitive", type="cube", name="Box")
        self.ok("material_create", name="Grey", base_color=[0.5, 0.5, 0.5, 1], assign_to="Box")
        _r, dark = self.shot(style="dark")
        _r, light = self.shot(style="light")
        self.assertGreater(light[:12, :12].mean(), dark[:12, :12].mean() + 0.3)

    def test_render_final_corrects_a_blown_out_picture_and_reports_black_background(self):
        self.ok("create_primitive", type="cube", name="Box", dimensions=[1, 1, 1])
        self.ok("material_create", name="Pale", base_color=[0.8, 0.75, 0.6, 1], assign_to="Box")
        self.ok("render_settings", engine="eevee", resolution=[160, 120], view_transform="Standard")
        self.ok("camera_create", view="three_quarter", objects=["Box"])
        self.ok("lighting_preset", preset="three_point", objects=["Box"], strength=3)
        path = os.path.join(ART, "final_auto.png")
        r = self.ok("render_final", filepath=path)
        self.assertLess(r["picture"]["clipped_fraction"], 0.05)
        self.assertLess(r["picture"]["exposure"], 0)
        self.assertLess(r["picture"]["black_fraction"], 0.05)             # three_point no longer leaves a black void
        bpy.context.scene.view_settings.exposure = 0
        r = self.ok("render_final", filepath=path, auto_exposure=False)
        self.assertGreater(r["picture"]["clipped_fraction"], 0.05)
        self.assertIn("blown out", " ".join(r["picture"]["warnings"]))
        self.ok("world_set", color=[0, 0, 0])
        r = self.ok("render_final", filepath=path)
        self.assertIn("background_changed", r["picture"])                 # a black world is repaired, and reported
        self.ok("world_set", color=[0, 0, 0])
        r = self.ok("render_final", filepath=path, auto_background=False)
        self.assertIn("studio_shot", " ".join(r["picture"]["warnings"]))

    def test_camera_create_fits_a_tall_subject_in_a_wide_frame(self):
        self.ok("create_primitive", type="cube", name="Tower", dimensions=[0.3, 0.3, 2.0])
        self.ok("render_settings", resolution=[640, 360])
        self.ok("camera_create", view="front", objects=["Tower"], lens=50)
        from bpy_extras.object_utils import world_to_camera_view
        sc = bpy.context.scene
        for z in (0.0, 2.0):
            v = world_to_camera_view(sc, sc.camera, Vector((0.15, -0.15, z)))
            self.assertTrue(0.02 < v.y < 0.98, (z, v.y))


class Finish(Case):
    def test_requirements_measure_what_can_be_measured(self):
        self.ok("create_primitive", type="cube", name="Body", dimensions=[0.2, 0.1, 0.05])
        self.ok("material_create", name="Red", base_color=[0.8, 0.05, 0.05, 1], assign_to="Body")
        r = self.ok("requirements", action="set", request="a red toy car 0.2 m long with four wheels", items=[
            {"text": "red body", "kind": "color", "check": {"type": "colour", "families": ["red"]}},
            {"text": "0.2 m long", "kind": "scale", "check": {"type": "dimension", "axis": "max", "value": 0.2}},
            {"text": "four wheels", "kind": "part", "check": {"type": "part", "name": "wheel", "count": 4}},
            {"text": "under 500 triangles", "check": {"type": "triangles_max", "value": 500}},
            "looks friendly"])
        self.assertEqual(r["counts"]["open"], 5)
        r = self.ok("requirements", action="check")
        st = {x["id"]: x["status"] for x in r["items"]}
        self.assertEqual(st, {"R1": "met", "R2": "met", "R3": "open", "R4": "met", "R5": "open"})
        self.assertEqual(r["look_and_mark"], ["R3", "R5"])
        for i in range(4):
            self.ok("create_primitive", type="cylinder", name="Wheel%d" % i, dimensions=[0.03, 0.03, 0.01], location=[-0.06 + 0.04 * i, 0.06, 0], segments=8)
            self.ok("material_assign", object="Wheel%d" % i, material="Red")
        self.ok("requirements", action="mark", id="R5", status="met", evidence="round shapes in the render")
        r = self.ok("requirements", action="check")
        self.assertTrue(r["all_met"], r["items"])
        self.ok("set_transform", object="Body", dimensions=[0.5, 0.1, 0.05])
        r = self.ok("requirements", action="check")
        self.assertEqual({x["id"]: x["status"] for x in r["items"]}["R2"], "not met")
        self.assertEqual({x["id"]: x["status"] for x in r["items"]}["R5"], "met")      # a verdict by eye is kept

    def test_requirements_errors_say_what_to_send(self):
        self.assertEqual(self.call("requirements", action="check")["error"]["code"], "NO_REQUIREMENTS")
        self.assertIn("items", self.call("requirements", action="set")["error"]["message"])
        self.ok("requirements", action="set", items=["a"])
        self.assertEqual(self.call("requirements", action="mark", id="R9", status="met")["error"]["code"], "NOT_FOUND")

    def test_finalize_fixes_what_it_can_and_blocks_on_the_rest(self):
        self.ok("create_primitive", type="cube", name="Cube", dimensions=[1, 1, 1], location=[0, 0, 0.4])
        self.ok("set_transform", object="Cube", scale=[2, 1, 1], rotation_deg=[0, 0, 30])
        self.ok("select_elements", object="Cube", by="all")
        self.ok("edit_normals", object="Cube", action="flip")
        r = self.ok("finalize_asset")
        self.assertFalse(r["finished"])
        issues = {i["issue"] for i in r["critical_issues"]}
        self.assertEqual(issues, {"default name", "no material"})                # scale and normals were fixed, these need the caller
        self.assertTrue(all(i["fix"] for i in r["critical_issues"]))
        o = bpy.data.objects["Cube"]
        np.testing.assert_allclose(list(o.scale), [1, 1, 1], atol=1e-6)
        self.assertEqual(self.ok("validate_mesh", object="Cube")["problems"]["flipped_normals"]["count"], 0)
        self.assertAlmostEqual(min((o.matrix_world @ v.co).z for v in o.data.vertices), 0.0, places=5)
        self.ok("material_create", name="M", assign_to="Cube")
        r = self.ok("finalize_asset", name_prefix="Crate")
        self.assertTrue(r["finished"], r)
        self.assertIn("Crate_Part01", bpy.data.objects)

    def test_finalize_is_not_finished_while_requirements_are_open(self):
        self.ok("create_primitive", type="cube", name="Box")
        self.ok("material_create", name="M", base_color=[0.1, 0.2, 0.9, 1], assign_to="Box")
        self.ok("requirements", action="set", items=[{"text": "red", "check": {"type": "colour", "families": ["red"]}}, "has a lid"])
        r = self.ok("finalize_asset")
        self.assertFalse(r["finished"])
        self.assertEqual([x["id"] for x in r["requirements_not_met"]], ["R1", "R2"])
        self.ok("material_create", name="M", base_color=[0.9, 0.05, 0.05, 1])
        self.ok("requirements", action="mark", id="R2", status="met", evidence="lid visible")
        self.assertTrue(self.ok("finalize_asset")["finished"])

    def test_finalize_applies_a_scaled_rig_without_changing_the_animation(self):
        self.ok("create_primitive", type="cube", name="Body", dimensions=[0.3, 0.18, 0.6], location=[0, 0, 0])
        self.ok("material_create", name="M", assign_to="Body")
        arm = self.rig()
        self.ok("armature_bind", object="Body", armature="Rig")
        self.ok("walk_cycle", armature="Rig")
        self.ok("set_transform", object="Rig", scale=[2, 2, 2])
        o = bpy.data.objects["Body"]

        def shape(frame):
            bpy.context.scene.frame_set(frame)
            dg = bpy.context.evaluated_depsgraph_get()
            ev = o.evaluated_get(dg)
            return np.array([list(ev.matrix_world @ v.co) for v in ev.data.vertices])

        before = [shape(f) for f in (1, 4, 13)]
        r = self.ok("finalize_asset", ground=False)
        self.assertIn("applied rig scale", str(r["objects"]))
        np.testing.assert_allclose(list(arm.scale), [1, 1, 1], atol=1e-6)
        np.testing.assert_allclose(list(o.scale), [1, 1, 1], atol=1e-6)
        for b, f in zip(before, (1, 4, 13)):
            np.testing.assert_allclose(shape(f), b, atol=2e-4)
        self.assertTrue(r["finished"], r)
        # a stretched rig cannot be applied safely: it blocks instead
        self.ok("set_transform", object="Rig", scale=[1, 1, 1.5])
        r = self.ok("finalize_asset", ground=False)
        self.assertFalse(r["finished"])
        self.assertIn("scaled", r["critical_issues"][0]["issue"])

    def test_export_refuses_a_broken_model_and_says_how_to_go_on(self):
        self.ok("create_primitive", type="cube", name="Box")
        self.ok("set_transform", object="Box", scale=[3, 1, 1])
        path = os.path.join(ART, "gate.glb")
        r = self.call("export_model", filepath=path, objects=["Box"])
        self.assertEqual(r["error"]["code"], "NOT_FINISHED")
        self.assertIn("finalize_asset", r["error"]["hint"])
        self.ok("export_model", filepath=path, objects=["Box"], allow_issues=True)
        self.ok("finalize_asset", objects=["Box"])
        self.ok("export_model", filepath=path, objects=["Box"])

    def test_guide_names_the_short_path_and_only_real_tools(self):
        text = self.ok("guide", topic="start")["text"]
        for t in ("requirements", "blob_blockout", "bevel_hard_edges", "auto_uv", "walk_cycle", "studio_shot", "finalize_asset"):
            self.assertIn(t, text)
            self.assertIn(t, core.TOOLS)
        self.assertGreaterEqual(len(core.TOOLS), 128)
        for name, hint in hints.NEXT.items():
            self.assertIn(name, core.TOOLS, name)


class Release(Case):
    def test_socket_is_local_only_and_checks_the_token(self):
        import json
        import socket
        from modelforge import server
        self.assertEqual(server.HOST, "127.0.0.1")
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        srv = server.Server(port, "right-token")
        srv.start()
        try:
            self.assertEqual(srv.sock.getsockname()[0], "127.0.0.1")
            for tok in ("", "wrong-token", "right-toke"):
                r = srv._handle(json.dumps({"id": 1, "token": tok, "tool": "scene_summary", "args": {}}).encode())
                self.assertFalse(r["ok"])
                self.assertEqual(r["error"]["code"], "UNAUTHORIZED")
            r = srv._handle(json.dumps({"id": 2, "tool": "scene_summary"}).encode())
            self.assertEqual(r["error"]["code"], "UNAUTHORIZED")
        finally:
            srv.stop()

    def test_script_tool_is_off_unless_the_environment_turns_it_on(self):
        self.assertNotEqual(os.environ.get("MODELFORGE_ENABLE_PYTHON"), "1")
        r = self.call("execute_python", code="result = 1")
        self.assertEqual(r["error"]["code"], "DISABLED")
        self.assertTrue(r["error"]["hint"])

    def test_the_add_on_has_no_network_client_code(self):
        """Only the updater may go online, and only to this project's GitHub releases."""
        import re
        import modelforge
        root = os.path.dirname(modelforge.__file__)
        for name in sorted(os.listdir(root)):
            if not name.endswith(".py"):
                continue
            text = open(os.path.join(root, name), encoding="utf-8").read()
            if name == "updater.py":
                hosts = set(re.findall(r"https?://[^/\s\"']+", text))
                self.assertEqual(hosts, {"https://api.github.com", "https://github.com"}, hosts)
                self.assertIn('REPO = "stripesvr/ModelForge"', text)
                for word in ("bpy", "scene", "socket", "POST", "data="):       # it reads a release and sends nothing
                    self.assertNotIn(word, text.replace("the scene", ""), "updater.py mentions %s" % word)
                continue
            for word in ("urllib", "http.client", "requests.", "ftplib", "smtplib", "create_connection"):
                self.assertNotIn(word, text, "%s mentions %s" % (name, word))
