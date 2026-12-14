"""Phase 20 (0.13.0): craft checks (real sizes, walls, balance, outline, colour, delivery, camera, anatomy) and craft tools."""
import math
import os

import bpy
import numpy as np

from helpers import ToolCase
from modelforge import core
from modelforge import realworld as rw
from modelforge import tools_eye as eye


def box(case, name, dims, loc=(0, 0, 0)):
    case.ok("create_primitive", type="cube", name=name, dimensions=list(dims), location=list(loc))
    return name


def problems(r):
    return " | ".join(i["problem"] for i in r["issues"])


class RealWorld(ToolCase):
    def test_category_words(self):
        self.assertEqual(rw.category("CoffeeTable_Top")[0], "coffee table")
        self.assertEqual(rw.category("Dining_Chair.001")[0], "chair")
        self.assertEqual(rw.category("a red wine bottle")[0], "wine bottle")
        self.assertIsNone(rw.category("Thing")[0])
        self.assertEqual(rw.nearest_fastener(0.0086)[0], "M5")

    def test_chair_at_real_size_and_in_centimetres(self):
        box(self, "Chair", (0.48, 0.5, 0.9))
        r = self.ok("scale_check", objects=["Chair"])
        self.assertEqual(r["category"], "chair")
        self.assertTrue(r["passed"], r)
        bpy.data.objects["Chair"].scale = (100, 100, 100)
        r = self.ok("scale_check", objects=["Chair"])
        self.assertEqual(r["issues"][0]["severity"], "high")
        self.assertIn("centimetres", r["issues"][0]["fix"])
        self.assertAlmostEqual(r["issues"][0]["scale_factor"], 0.01, delta=0.004)

    def test_mug_too_big_and_thin_handle(self):
        box(self, "Mug", (0.09, 0.09, 0.3))
        box(self, "Mug_Handle", (0.003, 0.03, 0.06), (0.06, 0, 0.1))
        r = self.ok("scale_check", objects=["Mug", "Mug_Handle"])
        self.assertIn("a mug this size is not real", problems(r))
        self.assertIn("Mug_Handle cross section", problems(r))

    def test_toys_are_not_judged(self):
        box(self, "Car", (0.2, 0.09, 0.07))
        r = self.ok("scale_check", objects=["Car"])
        self.assertFalse(r["passed"])
        self.ok("subject_facts", action="set", name="toy car")
        r = self.ok("scale_check", objects=["Car"])
        self.assertTrue(r["toy_or_stylised"])
        self.assertTrue(r["passed"], r)

    def test_stairs_and_doors(self):
        names = []
        for i in range(5):
            names.append(box(self, "Step_%d" % i, (1.0, 0.28, 0.25 * (i + 1)), (0, 0.28 * i, 0)))
        r = self.ok("scale_check", objects=names, category="stairs")
        st = next(p for p in r["parts"] if p.get("part") == "stairs")
        self.assertAlmostEqual(st["riser"], 0.25, delta=0.01)
        self.assertIn("stair risers are 250 mm", problems(r))
        box(self, "Door_A", (0.9, 0.04, 2.03), (3, 0, 0))
        box(self, "Door_B", (0.9, 0.04, 2.2), (5, 0, 0))
        r = self.ok("scale_check", objects=["Door_A", "Door_B"])
        self.assertIn("door heads are at different heights", problems(r))

    def test_coin_sized_screws(self):
        box(self, "Radio", (0.3, 0.12, 0.17))
        for i in range(2):
            self.ok("create_primitive", type="cylinder", name="Screw_%d" % i, dimensions=[0.03, 0.03, 0.006], location=[-0.1 + 0.2 * i, -0.063, 0.1])
        r = self.ok("scale_check", objects=["Radio", "Screw_0", "Screw_1"])
        self.assertIn("fastener heads are 30 mm across", problems(r))


class Thickness(ToolCase):
    def test_single_sided_and_thin(self):
        self.ok("create_primitive", type="plane", name="Housing_Shell", dimensions=[0.2, 0.2, 0])
        r = self.ok("thickness_check", objects=["Housing_Shell"])
        self.assertIn("single-sided", problems(r))
        self.ok("create_primitive", type="plane", name="Floor", dimensions=[2, 2, 0], location=[0, 0, -0.5])
        r = self.ok("thickness_check", objects=["Floor"])
        self.assertTrue(r["passed"], r)
        box(self, "Glass_Pane", (0.4, 0.0003, 0.3), (1, 0, 0))
        r = self.ok("thickness_check", objects=["Glass_Pane"])
        self.assertIn("thinner than any real glass", problems(r))
        box(self, "Block", (0.2, 0.2, 0.2), (2, 0, 0))
        r = self.ok("thickness_check", objects=["Block"])
        self.assertTrue(r["passed"], r)
        self.assertAlmostEqual(r["objects"][0]["median"], 0.2, delta=0.02)


class Stability(ToolCase):
    def test_tips_floats_and_short_legs(self):
        box(self, "Base", (0.1, 0.1, 0.02))
        box(self, "Arm", (0.5, 0.1, 0.1), (0.35, 0, 0.02))
        r = self.ok("stability_check", objects=["Base", "Arm"])
        self.assertIn("would tip over", problems(r))
        reset_names = ["Base", "Arm"]
        for n in reset_names:
            bpy.data.objects.remove(bpy.data.objects[n])
        box(self, "Crate", (0.4, 0.4, 0.4), (0, 0, 0.005))
        r = self.ok("stability_check", objects=["Crate"])
        self.assertIn("floats 5.0 mm", problems(r))
        bpy.data.objects["Crate"].location.z = 0
        r = self.ok("stability_check", objects=["Crate"])
        self.assertTrue(r["passed"], r)
        self.assertGreater(r["tip_angle_deg"], 30)

    def test_short_leg(self):
        box(self, "Table_Top", (1.2, 0.8, 0.04), (0, 0, 0.72))
        legs = []
        for i, (x, y) in enumerate(((-0.55, -0.35), (0.55, -0.35), (0.55, 0.35), (-0.55, 0.35))):
            h = 0.72 if i else 0.70
            legs.append(box(self, "Table_Leg_%d" % i, (0.05, 0.05, h), (x, y, 0.72 - h)))
        r = self.ok("stability_check", objects=["Table_Top"] + legs)
        self.assertIn("Table_Leg_0 stops 20 mm above the floor", problems(r))


class Outline(ToolCase):
    def test_blob_and_best_view(self):
        self.ok("create_primitive", type="uv_sphere", name="Blob", dimensions=[0.3, 0.3, 0.3])
        r = self.ok("silhouette_read", objects=["Blob"])
        self.assertIn("plain blob", problems(r))
        self.assertEqual(len(r["views"]), 8)
        box(self, "Post", (0.06, 0.06, 0.5), (1, 0, 0))
        box(self, "Bar", (0.5, 0.06, 0.06), (1, 0, 0.44))
        box(self, "Arm", (0.06, 0.4, 0.06), (1, 0.2, 0.25))
        r = self.ok("silhouette_read", objects=["Post", "Bar", "Arm"])
        self.assertNotIn("plain blob", problems(r))
        self.assertIn(r["best_view"]["azimuth_deg"], range(0, 360, 45))


class Palette(ToolCase):
    def test_neighbours_that_merge(self):
        box(self, "Body", (0.3, 0.2, 0.2))
        box(self, "Lid", (0.3, 0.2, 0.05), (0, 0, 0.2))
        self.ok("material_create", name="BodyMat", base_color=[0.5, 0.5, 0.52], roughness=0.5, assign_to="Body")
        self.ok("material_create", name="LidMat", base_color=[0.51, 0.5, 0.52], roughness=0.52, assign_to="Lid")
        r = self.ok("palette_check", objects=["Body", "Lid"])
        self.assertIn("look the same", problems(r))
        self.ok("material_create", name="LidMat2", base_color=[0.08, 0.08, 0.09], roughness=0.2, assign_to="Lid")
        r = self.ok("palette_check", objects=["Body", "Lid"])
        self.assertNotIn("look the same", problems(r))
        self.assertGreater(r["value_spread"], 0.2)


class Delivery(ToolCase):
    def test_order_names_and_clean_stack(self):
        box(self, "Cube", (0.3, 0.3, 0.3))
        o = bpy.data.objects["Cube"]
        o.modifiers.new("WN", "WEIGHTED_NORMAL")
        o.modifiers.new("Bevel", "BEVEL")
        cutter = box(self, "Cutter", (0.1, 0.1, 0.5), (0.15, 0, 0))
        b = o.modifiers.new("Bool", "BOOLEAN")
        b.object = bpy.data.objects[cutter]
        bpy.data.objects[cutter].hide_set(True)
        self.ok("shade", object="Cube", mode="smooth")
        r = self.ok("delivery_check", objects=["Cube"])
        p = problems(r)
        self.assertIn("modifier order", p)
        self.assertIn("default names", p)
        self.ok("rename_object", object="Cube", name="Housing")
        r = self.ok("clean_stack", objects=["Housing"])
        stack = r["objects"][0]["stack"]
        self.assertEqual(stack[-1], "WEIGHTED_NORMAL")
        self.assertLess(stack.index("BOOLEAN"), stack.index("BEVEL"))
        r = self.ok("delivery_check", objects=["Housing"])
        self.assertNotIn("modifier order", problems(r))
        self.assertNotIn("gradients", problems(r))

    def test_smooth_shading_gradient(self):
        box(self, "Panel", (0.4, 0.3, 0.05))
        self.ok("shade", object="Panel", mode="smooth")
        r = self.ok("delivery_check", objects=["Panel"])
        self.assertIn("smooth-shading gradients", problems(r))
        self.ok("clean_stack", objects=["Panel"], bevel=False)
        r = self.ok("delivery_check", objects=["Panel"])
        self.assertNotIn("gradients", problems(r))


    def test_curved_surfaces_are_not_gradients(self):
        self.ok("create_primitive", type="cylinder", name="Post", dimensions=[0.1, 0.1, 0.6], segments=32)
        self.ok("shade", object="Post", mode="auto")       # sides smooth, caps sharp: what an artist does
        r = self.ok("delivery_check", objects=["Post"])
        self.assertNotIn("smooth-shading gradients", problems(r))


class KitsPassTheirOwnReview(ToolCase):
    def test_kits_have_no_high_or_medium_findings(self):
        self.ok("create_housing", name="Radio", size=[0.30, 0.12, 0.17], preset="painted_metal", color=[0.36, 0.62, 0.6], trim=True)
        self.ok("create_knob", name="Knob", radius=0.016, on="Radio", side="front", at=[0.75, 0.66])
        self.ok("create_container", name="Barrel", kind="barrel", height=0.9, radius=0.3, location=[1.0, 0, 0])
        for objs, cat in ((["Radio", "Radio_Trim", "Radio_Feet", "Knob"], "radio"), (["Barrel", "Barrel_Hoops"], "barrel")):
            objs = [n for n in objs if n in bpy.data.objects]
            r = self.ok("craft_review", objects=objs, category=cat, max_fixes=40)
            bad = [f["problem"] for f in r["fix_first"] if f["severity"] != "low"]
            self.assertEqual(bad, [], cat)
            self.assertTrue(r["shippable"])


class Shot(ToolCase):
    def test_wide_lens_close_up(self):
        box(self, "Headphones", (0.18, 0.08, 0.2))
        self.ok("camera_create", name="Cam", location=[0, -0.35, 0.1], look_at=[0, 0, 0.1], lens=18)
        bpy.context.scene.camera = bpy.data.objects["Cam"]
        r = self.ok("shot_check", objects=["Headphones"])
        self.assertIn("distorts", problems(r))
        self.ok("studio_shot", objects=["Headphones"], engine="eevee", resolution=[320, 240])
        r = self.ok("shot_check", objects=["Headphones"], final=False)
        self.assertNotIn("distorts", problems(r))
        self.assertEqual(r["subject"], "product")


class Anatomy(ToolCase):
    def test_tube_legs_and_mirror(self):
        self.ok("create_primitive", type="cube", name="Body", dimensions=[0.36, 0.22, 0.75], location=[0, 0, 0.8])
        self.ok("create_primitive", type="uv_sphere", name="Head", dimensions=[0.2, 0.23, 0.23], location=[0, 0, 1.55])
        for s, t in ((1, "L"), (-1, "R")):
            self.ok("create_primitive", type="cylinder", name="Leg_" + t, dimensions=[0.13, 0.13, 0.8], location=[s * 0.1, 0, 0])
        bpy.ops.object.select_all(action="DESELECT")
        r = self.ok("anatomy_check", objects=["Body", "Head", "Leg_L", "Leg_R"], style="realistic")
        p = problems(r)
        self.assertIn("straight tubes", p)
        self.assertIn("mirror-perfect", p)
        self.assertGreater(r["heads_tall"], 6)


class Review(ToolCase):
    def test_review_grades_and_orders(self):
        box(self, "Toaster", (0.28, 0.18, 0.2))
        box(self, "Toaster_Lever", (0.02, 0.03, 0.06), (0.15, 0, 0.1))
        self.ok("material_preset", name="Paint", preset="painted_metal", assign_to="Toaster")
        self.ok("material_preset", name="Plastic", preset="plastic", assign_to="Toaster_Lever")
        r = self.ok("craft_review", objects=["Toaster", "Toaster_Lever"])
        self.assertIn(r["grade"], "ABCDE")
        self.assertTrue(r["fix_first"])
        sev = [f["severity"] for f in r["fix_first"]]
        self.assertEqual(sev, sorted(sev, key={"high": 0, "medium": 1, "low": 2}.get))
        cats = {c["category"]: c for c in r["categories"]}
        self.assertIsNone(cats["presentation"]["score"])
        self.assertIn("edges", cats)
        self.assertEqual(r["category_guess"], "toaster")


class Fasteners(ToolCase):
    def test_corner_screws_sit_on_the_front(self):
        box(self, "Housing", (0.3, 0.12, 0.17))
        r = self.ok("add_fasteners", object="Housing", side="front")
        self.assertEqual(r["count"], 4)
        self.assertIn(r["size"], rw.SOCKET_CAP)
        fo = bpy.data.objects[r["object"]]
        lo, hi = core.world_bbox([fo])
        self.assertLess(lo.y, -0.06)
        self.assertGreater(hi.y, -0.064)
        self.assertLess(hi.y - lo.y, 0.01)
        self.assertEqual(fo.parent.name, "Housing")
        r = self.ok("add_fasteners", object="Housing", side="top", kind="hex_bolt", size="M6", pattern="row", count=3, name="Bolts")
        self.assertAlmostEqual(r["head_diameter_mm"], 11.55, delta=0.05)
        self.fails("add_fasteners", "BAD_ARGUMENT", object="Housing", size="M7")

    def test_scale_check_reads_fasteners(self):
        box(self, "Radio", (0.3, 0.12, 0.17))
        self.ok("add_fasteners", object="Radio", side="front", size="M4")
        r = self.ok("scale_check", objects=["Radio", "Radio_Fasteners"])
        fp = next(p for p in r["parts"] if p.get("part") == "fastener heads")
        self.assertEqual(fp["count"], 4)
        self.assertEqual(fp["nearest_iso"], "M4")


class Turntable(ToolCase):
    def test_seamless_loop(self):
        box(self, "Vase", (0.15, 0.15, 0.3), (0.2, 0.1, 0))
        before = bpy.data.objects["Vase"].matrix_world.translation.copy()
        r = self.ok("turntable", objects=["Vase"], seconds=4, fps=24, preview_frames=3)
        self.assertEqual(r["frames"], 96)
        self.assertEqual(r["frame_range"], [1, 96])
        self.assertTrue(os.path.isfile(r["preview"]))
        sc = bpy.context.scene
        sc.frame_set(1)
        piv = bpy.data.objects["MF_Turntable"]
        self.assertAlmostEqual(piv.rotation_euler.z, 0.0, places=4)
        self.assertLess((bpy.data.objects["Vase"].matrix_world.translation - before).length, 1e-5)
        sc.frame_set(49)
        self.assertAlmostEqual(piv.rotation_euler.z, math.pi, places=3)
        sc.frame_set(97)
        self.assertAlmostEqual(piv.rotation_euler.z, 2 * math.pi, places=4)
        # a second call starts again cleanly
        r = self.ok("turntable", objects=["Vase"], seconds=2, fps=24, preview=False)
        self.assertEqual(r["frame_range"], [1, 48])
        sc.frame_set(1)
        self.assertLess((bpy.data.objects["Vase"].matrix_world.translation - before).length, 1e-5)


class Sheets(ToolCase):
    def test_breakdown_sheet(self):
        box(self, "Crate", (0.5, 0.5, 0.5))
        self.ok("material_preset", name="Wood", preset="wood", assign_to="Crate")
        r = self.ok("breakdown_sheet", objects=["Crate"], tile=240)
        img = eye.read_png(r["filepath"])
        self.assertEqual(img.shape[:2], (2 * 240 + 64, 4 * 240))
        self.assertEqual(r["tiles"], ["beauty", "clay", "wireframe", "silhouette", "colour flats", "uv layout", "detail", "scale"])
        self.assertGreater(r["wire_edges_drawn"], 3)
        self.assertEqual(r["triangles"], 12)

    def test_lookdev_cleans_up(self):
        self.ok("create_primitive", type="uv_sphere", name="Ball", dimensions=[0.3, 0.3, 0.3])
        self.ok("material_create", name="White", base_color=[1.0, 1.0, 1.0], roughness=0.3, assign_to="Ball")
        real = lambda: len([o for o in bpy.data.objects if not o.name.startswith(".mfck")])  # noqa: E731
        n_obj, n_lights = real(), len(bpy.data.lights)
        r = self.ok("lookdev", objects=["Ball"], resolution=160)
        self.assertEqual([x["light"] for x in r["lights"]], ["studio", "overcast", "sun"])
        self.assertTrue(os.path.isfile(r["filepath"]))
        self.assertEqual(real(), n_obj)
        self.assertEqual(len(bpy.data.lights), n_lights)
        self.assertFalse([o.name for o in bpy.data.objects if o.name.startswith("mf_tmp")])


class GameReady(ToolCase):
    def test_lods_and_collision(self):
        self.ok("create_primitive", type="uv_sphere", name="Rock", dimensions=[0.5, 0.4, 0.3], segments=48)
        r = self.ok("lod_generate", objects=["Rock"])
        lods = r["objects"][0]["lods"]
        tris = [l["triangles"] for l in lods]
        self.assertEqual(len(lods), 4)
        self.assertTrue(all(tris[i] > tris[i + 1] for i in range(3)), tris)
        self.assertTrue(bpy.data.objects["Rock_LOD3"].hide_render)
        self.assertLess(r["worst_surface_error_share"], 0.05)
        r = self.ok("collision_generate", objects=["Rock"], max_vertices=32)
        h = bpy.data.objects[r["hulls"][0]["object"]]
        self.assertTrue(h.name.startswith("UCX_Rock"))
        self.assertLessEqual(len(h.data.vertices), 40)
        self.assertEqual(h.display_type, "WIRE")
        lo, hi = core.world_bbox([h])
        rlo, rhi = core.world_bbox([bpy.data.objects["Rock"]])
        self.assertLess((lo - rlo).length + (hi - rhi).length, 0.08)


def mesh_from(name, build):
    import bmesh
    bm = bmesh.new()
    build(bm)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    core.scene().collection.objects.link(ob)
    return name


class Printing(ToolCase):
    def test_a_solid_block_prints(self):
        box(self, "Block", (0.03, 0.02, 0.01))
        r = self.ok("print_check", objects=["Block"], process="fdm")
        self.assertFalse([i for i in r["issues"] if i["severity"] == "high"], problems(r))
        self.assertAlmostEqual(r["size_mm"][0], 30.0, delta=0.1)

    def test_holes_thin_walls_and_cavities(self):
        self.ok("create_primitive", type="plane", name="Sheet", dimensions=[0.03, 0.03, 0])
        r = self.ok("print_check", objects=["Sheet"])
        self.assertIn("not watertight", problems(r))
        box(self, "Foil", (0.03, 0.03, 0.0003), (0.1, 0, 0))
        r = self.ok("print_check", objects=["Foil"], process="fdm")
        self.assertIn("walls 0.3", problems(r))
        import bmesh

        def hollow(bm):
            bmesh.ops.create_cube(bm, size=0.03)
            inner = bmesh.ops.create_cube(bm, size=0.02)
            fs = list({f for v in inner["verts"] for f in v.link_faces})
            bmesh.ops.reverse_faces(bm, faces=fs)
        mesh_from("Shell", hollow)
        r = self.ok("print_check", objects=["Shell"], process="sla")
        self.assertIn("escape holes", " ".join(i["fix"] for i in r["issues"]))

    def test_overhang_needs_support_and_orientation(self):
        box(self, "Post", (0.005, 0.005, 0.03))
        box(self, "Cap", (0.04, 0.04, 0.004), (0, 0, 0.03))
        self.ok("join_objects", objects=["Post", "Cap"])
        name = [o.name for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith(".")][0]
        r = self.ok("print_check", objects=[name], process="fdm")
        self.assertIn("needs support", problems(r))
        self.assertEqual(r["best_orientation"], "upside down")
        r = self.ok("print_check", objects=[name], process="sls")
        self.assertNotIn("needs support", problems(r))


class Rigging(ToolCase):
    def _rig(self):
        self.ok("create_primitive", type="cylinder", name="Arm", dimensions=[0.1, 0.1, 1.0], segments=16)
        self.ok("armature_create", name="Rig", bones=[
            {"name": "Upper", "head": [0, 0, 0.0], "tail": [0, 0, 0.5]},
            {"name": "Lower", "head": [0, 0, 0.5], "tail": [0, 0, 1.0], "parent": "Upper", "connect": True}])
        self.ok("armature_bind", object="Arm", armature="Rig")

    def test_clean_bind_and_broken_weights(self):
        self._rig()
        r = self.ok("rig_check", objects=["Arm"])
        self.assertFalse([i for i in r["issues"] if i["severity"] == "high"], problems(r))
        o = bpy.data.objects["Arm"]
        for g in o.vertex_groups:
            g.remove([0])
        r = self.ok("rig_check", objects=["Arm"])
        self.assertIn("no bone weight", problems(r))
        o.vertex_groups["Upper"].add([1], 0.5, "REPLACE")
        o.vertex_groups["Lower"].add([1], 0.5, "REPLACE")
        r = self.ok("rig_check", objects=["Arm"], max_influences=1)
        self.assertIn("more than 1 bone influences", problems(r))

    def test_straight_ik_and_fix(self):
        self._rig()
        pb = bpy.data.objects["Rig"].pose.bones["Lower"]
        c = pb.constraints.new("IK")
        c.chain_count = 2
        r = self.ok("rig_check", objects=["Arm"])
        self.assertIn("perfectly straight", problems(r))
        o = bpy.data.objects["Arm"]
        for g in o.vertex_groups:
            g.add([3], 0.9, "REPLACE")
        r = self.ok("rig_check", objects=["Arm"])
        self.assertIn("do not sum to 1", problems(r))
        r = self.ok("rig_check", objects=["Arm"], fix=True)
        self.assertGreater(r["vertices_fixed"], 0)
        self.assertNotIn("do not sum to 1", problems(r))

    def test_character_kit_passes_its_own_rig_check(self):
        self.ok("create_character", height=1.0, heads_tall=3.5, rig=True)
        meshes = [o.name for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith(".")]
        r = self.ok("rig_check", objects=meshes, target="game")
        self.assertFalse([i for i in r["issues"] if i["severity"] in ("high", "medium")], problems(r))
        self.assertLessEqual(max(m["max_influences"] for m in r["meshes"]), 4)

    def test_joint_outside(self):
        self.ok("create_primitive", type="cylinder", name="Leg", dimensions=[0.1, 0.1, 1.0], segments=16)
        self.ok("armature_create", name="Rig2", bones=[
            {"name": "Thigh", "head": [0.4, 0, 0.0], "tail": [0.4, 0, 0.5]},
            {"name": "Shin", "head": [0.4, 0, 0.5], "tail": [0.4, 0, 1.0], "parent": "Thigh", "connect": True}])
        self.ok("armature_bind", object="Leg", armature="Rig2")
        r = self.ok("rig_check", objects=["Leg"])
        self.assertIn("outside the mesh", problems(r))


class Destinations(ToolCase):
    def test_colour_space_and_web_limits(self):
        box(self, "Tile", (0.5, 0.5, 0.05))
        self.ok("auto_uv", objects=["Tile"]) if "auto_uv" in core.TOOLS else None
        mat = bpy.data.materials.new("TileMat")
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        img = bpy.data.images.new("tile_rough", 300, 300)
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Roughness"])
        bpy.data.objects["Tile"].data.materials.append(mat)
        r = self.ok("delivery_check", objects=["Tile"], target="web")
        p = problems(r)
        self.assertIn("wrong colour space", p)
        self.assertIn("power of two", p)
        img.colorspace_settings.name = "Non-Color"
        r = self.ok("delivery_check", objects=["Tile"], target="web")
        self.assertNotIn("wrong colour space", problems(r))

    def test_game_budget_for_class(self):
        self.ok("create_primitive", type="uv_sphere", name="Pebble", dimensions=[0.1, 0.1, 0.1], segments=64)
        bpy.data.objects["Pebble"].modifiers.new("Sub", "SUBSURF").levels = 2
        r = self.ok("delivery_check", objects=["Pebble"], target="game")
        self.assertEqual(r["asset_class"], "small prop")
        self.assertIn("usual 500-5000", problems(r))

    def test_review_ratings_and_verdict(self):
        box(self, "Housing", (0.3, 0.12, 0.17))
        r = self.ok("craft_review", objects=["Housing"], category="radio", target="print", process="fdm")
        self.assertIn("print_check", [c for x in r["categories"] for c in x.get("checks", [])])
        for c in r["categories"]:
            if c["score"] is not None:
                self.assertIn(c["rating"], (1, 2, 3, 4, 5))
        self.assertIn("verdict", r)
        if r["fix_first"]:
            self.assertIn("Fix only this", r["focus"])


class SheetPanels(ToolCase):
    def test_eight_panels(self):
        box(self, "Crate", (0.4, 0.4, 0.4))
        self.ok("auto_uv", objects=["Crate"]) if "auto_uv" in core.TOOLS else None
        r = self.ok("breakdown_sheet", objects=["Crate"], tile=200, filepath=os.path.join(core.out_dir(), "sheet8.png"))
        self.assertEqual(r["tiles"], ["beauty", "clay", "wireframe", "silhouette", "colour flats", "uv layout", "detail", "scale"])
        img = eye.read_png(r["filepath"])
        self.assertEqual(img.shape[1], 800)
        sil = img[0:200, 600:800, :3]
        self.assertGreater(float((sil.mean(axis=2) < 0.1).mean()), 0.05)     # black outlines on the light panel


class UVChecks(ToolCase):
    def _uvs(self, name):
        me = bpy.data.objects[name].data
        n = len(me.loops)
        uv = np.empty(n * 2)
        me.uv_layers.active.data.foreach_get("uv", uv)
        return me, uv.reshape(-1, 2)

    def test_missing_clean_and_broken_layouts(self):
        box(self, "Crate", (0.5, 0.5, 0.5))
        r = self.ok("uv_check", objects=["Crate"])
        self.assertIn("has no UV map", problems(r))
        self.ok("auto_uv", objects=["Crate"])
        r = self.ok("uv_check", objects=["Crate"])
        self.assertFalse([i for i in r["issues"] if i["severity"] in ("high", "medium")], problems(r))
        me, uv = self._uvs("Crate")
        # stack every face on the first one: overlap
        st = [p.loop_start for p in me.polygons]
        for p in me.polygons[1:]:
            for k in range(p.loop_total):
                uv[p.loop_start + k] = uv[st[0] + k % me.polygons[0].loop_total]
        me.uv_layers.active.data.foreach_set("uv", uv.ravel())
        me.update()
        r = self.ok("uv_check", objects=["Crate"])
        self.assertIn("overlaps", problems(r))
        r = self.ok("uv_check", objects=["Crate"], allow_overlap=True)
        self.assertNotIn("overlaps", problems(r))

    def test_density_collapse_and_padding(self):
        self.ok("create_primitive", type="cube", name="Block", dimensions=[1, 1, 1])
        self.ok("auto_uv", objects=["Block"])
        me, uv = self._uvs("Block")
        p = me.polygons[0]
        idx = list(range(p.loop_start, p.loop_start + p.loop_total))
        c = uv[idx].mean(axis=0)
        uv[idx] = c + (uv[idx] - c) * 0.3                     # one island at a third of the density
        q = me.polygons[1]
        uv[q.loop_start:q.loop_start + q.loop_total] = uv[q.loop_start]   # one face squeezed to a point
        me.uv_layers.active.data.foreach_set("uv", uv.ravel())
        me.update()
        r = self.ok("uv_check", objects=["Block"])
        p_ = problems(r)
        self.assertIn("no area in UV space", p_)
        self.assertIn("double the texel density", p_)
        r = self.ok("uv_check", objects=["Block"], resolution=4096, padding_px=200)
        self.assertIn("come within", problems(r))

    def test_empty_gutter_is_found(self):
        self.ok("create_primitive", type="cube", name="Bin", dimensions=[1, 1, 1])
        self.ok("auto_uv", objects=["Bin"], texture_size=256)
        from modelforge import tools_texture as tx
        img = bpy.data.images.new("bin_col", 256, 256)
        tm = tx.texel_map(bpy.data.objects["Bin"], 256, 256)
        arr = np.zeros((256, 256, 4), dtype=np.float32)
        arr[..., 3] = 1
        arr[tm["valid"]] = (0.9, 0.2, 0.1, 1)
        tx.write(img, arr)
        mat = bpy.data.materials.new("BinMat")
        mat.use_nodes = True
        t = mat.node_tree.nodes.new("ShaderNodeTexImage")
        t.image = img
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        mat.node_tree.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
        bpy.data.objects["Bin"].data.materials.append(mat)
        r = self.ok("uv_check", objects=["Bin"])
        self.assertIn("gutter", problems(r))
        arr[...] = (0.9, 0.2, 0.1, 1)                       # dilated: the gutter carries the island colour
        tx.write(img, arr)
        r = self.ok("uv_check", objects=["Bin"])
        self.assertNotIn("gutter", problems(r))


class EngineDelivery(ToolCase):
    def test_sockets_collision_lods_and_names(self):
        self.ok("create_primitive", type="uv_sphere", name="Rock", dimensions=[1, 1, 1], segments=32)
        r = self.ok("socket_add", object="Rock", name="Top", at="top")
        self.assertEqual(r["socket"], "SOCKET_Top")
        self.assertEqual(bpy.data.objects["SOCKET_Top"].parent.name, "Rock")
        top = core.world_bbox([bpy.data.objects["Rock"]])[1].z
        self.assertAlmostEqual(bpy.data.objects["SOCKET_Top"].matrix_world.translation.z, top, places=3)
        # a collision copy as dense as the render mesh, and a LOD with a moved origin
        dup = bpy.data.objects["Rock"].copy()
        dup.data = bpy.data.objects["Rock"].data.copy()
        dup.name = "UCX_Rock_00"
        core.scene().collection.objects.link(dup)
        self.ok("lod_generate", objects=["Rock"])
        bpy.data.objects["Rock_LOD1"].location.x += 0.3
        r = self.ok("delivery_check", objects=["Rock"], target="game", engine="unity")
        p = problems(r)
        self.assertIn("nearly as dense as the render mesh", p)
        self.assertIn("a Unity convex collider allows 255", p)
        self.assertIn("different origin", p)
        self.assertEqual(r["sockets"], ["SOCKET_Top"])
        r = self.ok("delivery_check", objects=["Rock"], target="game", engine="unreal")
        self.assertIn("SM_ or SK_ prefix", problems(r))

    def test_texture_memory_and_card(self):
        box(self, "SM_Crate", (1, 1, 1))
        self.ok("auto_uv", objects=["SM_Crate"])
        mat = bpy.data.materials.new("M_Crate")
        mat.use_nodes = True
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        t = mat.node_tree.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.new("T_Crate_BaseColor", 2048, 2048)
        mat.node_tree.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
        t2 = mat.node_tree.nodes.new("ShaderNodeTexImage")
        t2.image = bpy.data.images.new("T_Crate_Normal", 2048, 2048)
        t2.image.colorspace_settings.name = "Non-Color"
        nm = mat.node_tree.nodes.new("ShaderNodeNormalMap")
        mat.node_tree.links.new(t2.outputs["Color"], nm.inputs["Color"])
        mat.node_tree.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
        bpy.data.objects["SM_Crate"].data.materials.append(mat)
        r = self.ok("delivery_check", objects=["SM_Crate"], target="game", engine="unreal")
        # 2K BC1 colour (2.67 MB with mips) + 2K BC5 normal (5.33 MB)
        self.assertAlmostEqual(r["texture_memory_mb"], 8.0, delta=0.1)
        self.assertIn("OpenGL convention", problems(r))
        path = os.path.join(core.out_dir(), "crate_card.md")
        r = self.ok("asset_card", objects=["SM_Crate"], engine="unreal", purpose="Cover crate.", filepath=path)
        text = open(path, encoding="utf-8").read()
        self.assertIn("Cover crate.", text)
        self.assertIn("T_Crate_Normal", text)
        self.assertIn("| Triangles (LOD0) | 12", text)
