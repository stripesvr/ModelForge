"""Phase 6: textures. Every colour is checked by rendering the model with no lighting and reading pixels back."""
import math
import os

import bpy
import numpy as np

from helpers import ToolCase, ART
from modelforge import core, tools_eye as eye, tools_texture as tex

RED, GREEN, BLUE, BASE = [0.9, 0.1, 0.1], [0.1, 0.8, 0.2], [0.1, 0.2, 0.9], [0.4, 0.3, 0.2]


class TexCase(ToolCase):
    def setUp(self):
        super().setUp()
        for img in list(bpy.data.images):
            bpy.data.images.remove(img)
        for m in list(bpy.data.materials):
            bpy.data.materials.remove(m)
        core.STATE.pop("color_log", None)

    def textured_cube(self, size=128, name="Cube", color=BASE, **kw):
        self.cube(name, 2.0, origin="center", **kw)
        self.ok("uv_unwrap", object=name, method="smart_project")
        return self.ok("texture_create", name=name + "_Color", width=size, object=name, color=color)

    def look(self, view="front", name="Cube", res=96):
        """Unlit render of one view as an array (row 0 at the top), RGBA."""
        path = os.path.join(ART, "tex_look.png")
        self.ok("render_view", view=view, objects=[name], mode="albedo", resolution=res, filepath=path)
        return eye.read_png(path)

    def assertColor(self, got, want, tol=0.04, msg=None):
        self.assertTrue(np.allclose(np.asarray(got)[:3], want, atol=tol), "%s: got %s, want %s" % (msg or "colour", np.round(got[:3], 3), want))


class CreateAndFill(TexCase):
    def test_create_assigns_and_shows_the_given_colour(self):
        r = self.textured_cube()
        self.assertEqual(r["assigned"]["object"], "Cube")
        self.assertTrue(r["assigned"]["material_created"])
        self.assertGreater(r["uv_coverage"], 0.3)
        self.assertAlmostEqual(r["texel_size_m"], math.sqrt(24.0 / (r["uv_coverage"] * 128 * 128)), delta=r["texel_size_m"] * 0.1)
        img = self.look()
        self.assertColor(img[48, 48], BASE, msg="front centre")
        self.assertColor(img[10, 10], BASE, msg="front corner")
        self.assertEqual(img[48, 48][3], 1.0)
        self.fails("texture_create", "NAME_TAKEN", name="Cube_Color")

    def test_create_before_unwrap_says_what_to_do(self):
        self.cube("Cube", 2.0)
        r = self.ok("texture_create", name="T", width=64, object="Cube")
        self.assertIn("uv_unwrap", r["notes"][0])
        self.fails("texture_fill", "NO_UVS", object="Cube", color=RED)

    def test_fill_by_direction_only_touches_those_faces(self):
        self.textured_cube()
        r = self.ok("texture_fill", object="Cube", color=GREEN, where="normal_direction", direction=[0, 0, 1])
        self.assertAlmostEqual(r["surface_fraction"], 1 / 6, delta=0.02)
        self.assertAlmostEqual(r["bbox_world"]["min"][2], 1.0, delta=0.02)
        self.assertColor(self.look("top")[48, 48], GREEN, msg="top")
        self.assertColor(self.look("top")[8, 8], GREEN, msg="top corner (seam bleed)")
        self.assertColor(self.look("front")[48, 48], BASE, msg="front")
        self.assertColor(self.look("bottom")[48, 48], BASE, msg="bottom")

    def test_fill_box_and_gradient(self):
        self.textured_cube()
        self.ok("texture_fill", object="Cube", color=RED, where="box", box_min=[-2, -2, 0], box_max=[2, 2, 2])
        img = self.look("front")
        self.assertColor(img[20, 48], RED, msg="upper half")
        self.assertColor(img[76, 48], BASE, msg="lower half")
        self.ok("texture_fill", object="Cube", color=[0, 0, 0], color_b=[1, 1, 1], gradient_axis="z")
        img = self.look("right")
        self.assertColor(img[48, 48], [0.5, 0.5, 0.5], tol=0.05, msg="gradient middle")
        self.assertLess(img[87, 48][0], 0.12)
        self.assertGreater(img[8, 48][0], 0.88)

    def test_fill_selected_faces_and_noise(self):
        self.textured_cube()
        self.ok("select_elements", object="Cube", by="normal_direction", direction=[0, -1, 0], angle_deg=10)
        self.ok("texture_fill", object="Cube", color=BLUE, where="selected_faces")
        self.assertColor(self.look("front")[48, 48], BLUE)
        self.assertColor(self.look("back")[48, 48], BASE)
        self.ok("texture_fill", object="Cube", color=[0.5, 0.5, 0.5], noise=0.4, noise_scale=0.3)
        img = self.look("front")[8:88, 8:88, 0]
        self.assertGreater(float(img.std()), 0.02, "noise should vary the brightness")
        self.assertAlmostEqual(float(img.mean()), 0.5, delta=0.08)
        self.fails("texture_fill", "MISSING_ARGUMENT", object="Cube", color=RED, where="box")


class Paint(TexCase):
    def test_dot_lands_where_the_point_is_and_has_the_right_size(self):
        self.textured_cube(256)
        r = self.ok("texture_paint", object="Cube", points=[[0.4, -1, 0.3]], color=RED, radius=0.3, hardness=1.0)
        self.assertAlmostEqual(r["surface_fraction"], math.pi * 0.3 ** 2 / 24.0, delta=0.002)
        img = self.look("front", res=200)          # 2.3 m across 200 px: the cube is 174 px wide
        px = 174 / 2.0
        cx, cy = 100 + 0.4 * px, 100 - 0.3 * px
        self.assertColor(img[int(cy), int(cx)], RED, msg="dot centre")
        self.assertColor(img[int(cy), int(cx + 0.2 * px)], RED, msg="inside the radius")
        self.assertColor(img[int(cy), int(cx + 0.4 * px)], BASE, msg="outside the radius")
        # the dot's edge fades over a texel or two, so count the pixels nearer the paint than the base colour
        red = (np.abs(img[..., :3] - RED).max(axis=2) < np.abs(img[..., :3] - BASE).max(axis=2)).sum()
        self.assertAlmostEqual(red, math.pi * (0.3 * px) ** 2, delta=math.pi * (0.3 * px) ** 2 * 0.08)
        self.assertColor(self.look("back")[48, 48], BASE, msg="back face untouched")

    def test_stroke_is_a_line_and_does_not_bleed_through(self):
        self.textured_cube(256)
        self.ok("texture_paint", object="Cube", points=[[-0.6, -1, 0], [0.6, -1, 0]], color=BLUE, radius=0.1, hardness=1.0)
        img = self.look("front", res=200)
        px = 87.0
        for x in (-0.6, -0.3, 0.0, 0.3, 0.6):
            self.assertColor(img[100, int(100 + x * px)], BLUE, msg="along the stroke at x=%s" % x)
        self.assertColor(img[int(100 - 0.25 * px), 100], BASE, msg="above the stroke")
        # a thin wall: painting one side must leave the other alone unless through is set
        self.cube("Wall", 2.0, origin="center", location=[5, 0, 0])
        self.ok("set_transform", object="Wall", scale=[1, 0.01, 1])
        self.ok("apply_transforms", object="Wall", scale=True)
        self.ok("uv_unwrap", object="Wall")
        self.ok("texture_create", name="Wall_Color", width=128, object="Wall", color=BASE)
        self.ok("texture_paint", object="Wall", points=[[5, -0.01, 0]], color=RED, radius=0.3)
        self.assertColor(self.look("front", "Wall")[48, 48], RED)
        self.assertColor(self.look("back", "Wall")[48, 48], BASE, msg="other side of a thin wall")
        self.ok("texture_paint", object="Wall", points=[[5, -0.01, 0.5]], color=GREEN, radius=0.2, through=True)
        self.assertColor(self.look("back", "Wall")[24, 48], GREEN, msg="through paints both sides")

    def test_blend_modes_and_strength(self):
        self.textured_cube(color=[0.5, 0.5, 0.5])
        self.ok("texture_paint", object="Cube", points=[[0, -1, 0]], color=[1, 0, 0], radius=0.5, hardness=1.0, strength=0.5)
        self.assertColor(self.look()[48, 48], [0.75, 0.25, 0.25], msg="50% mix")
        self.ok("texture_fill", object="Cube", color=[0.5, 0.5, 0.5])
        self.ok("texture_paint", object="Cube", points=[[0, -1, 0]], color=[0.5, 1, 1], radius=0.5, hardness=1.0, blend="multiply")
        self.assertColor(self.look()[48, 48], [0.25, 0.5, 0.5], msg="multiply")

    def test_a_miss_is_an_error_with_a_way_forward_and_changes_nothing(self):
        self.textured_cube()
        before = tex.read(bpy.data.images["Cube_Color"])
        r = self.fails("texture_paint", "PAINT_MISSED", object="Cube", points=[[9, 9, 9]], color=RED, radius=0.1)
        self.assertIn("radius of at least", r["error"]["hint"])
        self.assertTrue(np.array_equal(before, tex.read(bpy.data.images["Cube_Color"])))
        self.cube("Bare", 1.0, location=[4, 0, 0])
        self.ok("uv_unwrap", object="Bare")
        r = self.fails("texture_paint", "NO_TEXTURE", object="Bare", points=[[4, 0, 0]], color=RED)
        self.assertIn("texture_create", r["error"]["hint"])


class Project(TexCase):
    def split_image(self, name="split.png"):
        arr = np.zeros((64, 64, 3), dtype=np.float32)
        arr[:, :32] = RED
        arr[:, 32:] = BLUE
        arr[:16] = GREEN            # a band along the top
        return eye.write_png(os.path.join(ART, name), arr)

    def test_image_file_projects_onto_the_facing_side_only(self):
        self.textured_cube(256)
        r = self.ok("texture_project", object="Cube", filepath=self.split_image(), view="front")
        self.assertAlmostEqual(r["surface_fraction"], 1 / 6, delta=0.02)
        img = self.look("front")
        self.assertColor(img[60, 24], RED, msg="left half")
        self.assertColor(img[60, 72], BLUE, msg="right half")
        self.assertColor(img[10, 48], GREEN, msg="top band")
        for view in ("back", "right", "top"):
            self.assertColor(self.look(view)[48, 48], BASE, msg=view + " must be untouched")
        # from the back the image is mirrored in world space: its left is the world's +X
        self.ok("texture_project", object="Cube", filepath=self.split_image(), view="back")
        self.assertColor(self.look("back")[60, 24], RED)

    def test_hidden_surfaces_are_skipped(self):
        self.textured_cube(128)
        self.cube("Blocker", 1.0, origin="center", location=[0, -3, 0])     # hides the middle of the front face
        self.ok("texture_project", object="Cube", filepath=self.split_image(), view="front")
        self.ok("delete_object", object="Blocker")
        img = self.look("front")
        self.assertColor(img[48, 48], BASE, msg="behind the blocker")
        self.assertColor(img[80, 10], RED, msg="outside the blocker's shadow")

    def test_reference_projection_then_colour_score(self):
        path = self.split_image("ref_front.png")
        arr = np.ones((96, 96, 3), dtype=np.float32)        # the subject on a white background, as a real reference has
        arr[16:80, 16:80] = eye.read_png(path)[..., :3]
        ref_path = eye.write_png(os.path.join(ART, "ref_front_bg.png"), arr)
        self.textured_cube(256)
        ref = self.ok("reference_load", filepath=ref_path, axis="front", height=3.0, center=[0, 0, 0])
        name = ref["name"] if "name" in ref else ref["reference"]
        low = self.ok("color_compare", reference=name, objects=["Cube"])
        self.assertLess(low["score"], 0.75)
        self.assertFalse(low["done"])
        worst = low["regions"][0]
        self.assertEqual(worst["object"], "Cube")
        self.assertAlmostEqual(worst["surface_point"][1], -1.0, delta=0.01)
        self.assertIn("texture_paint", worst["fix"])
        self.assertTrue(os.path.isfile(low["overlay"]))
        # the fix it proposes must actually help
        self.ok("texture_paint", object="Cube", points=[worst["surface_point"]], color=worst["reference_rgb"], radius=worst["size_m"] * 0.6)
        better = self.ok("color_compare", reference=name, objects=["Cube"])
        self.assertGreater(better["score"], low["score"])
        self.ok("texture_project", object="Cube", reference=name)
        done = self.ok("color_compare", reference=name, objects=["Cube"])
        self.assertGreater(done["score"], 0.95)
        self.assertTrue(done["done"])
        self.assertEqual(done["history"], [low["score"], better["score"], done["score"]])
        self.assertEqual(done["regions"], [])


class AdjustInspectSave(TexCase):
    def test_adjustments(self):
        self.textured_cube(64)
        self.ok("texture_fill", object="Cube", color=[0.2, 0.4, 0.6], noise=0.5, noise_scale=0.2)
        many = self.ok("texture_inspect", image="Cube_Color")["distinct_colors"]
        self.ok("texture_adjust", image="Cube_Color", palette=4)
        arr = tex.read(bpy.data.images["Cube_Color"])
        self.assertLessEqual(len(np.unique(np.round(arr[..., :3].reshape(-1, 3), 4), axis=0)), 4)
        self.assertGreater(many, 4)
        before = arr.copy()
        self.ok("texture_adjust", image="Cube_Color", invert=True)
        self.assertTrue(np.allclose(tex.read(bpy.data.images["Cube_Color"])[..., :3], 1 - before[..., :3], atol=1e-5))
        self.ok("texture_adjust", image="Cube_Color", invert=True)
        self.ok("texture_adjust", image="Cube_Color", pixelate=8)
        arr = tex.read(bpy.data.images["Cube_Color"])
        self.assertTrue(np.allclose(arr[0:8, 0:8], arr[0, 0]), "an 8 px block is one colour")
        self.ok("texture_adjust", image="Cube_Color", saturation=0.0)
        arr = tex.read(bpy.data.images["Cube_Color"])
        self.assertTrue(np.allclose(arr[..., 0], arr[..., 1], atol=1e-4) and np.allclose(arr[..., 1], arr[..., 2], atol=1e-4))
        self.fails("texture_adjust", "MISSING_ARGUMENT", image="Cube_Color")
        self.fails("texture_adjust", "IMAGE_NOT_FOUND", image="Nope", invert=True)

    def test_inspect_reports_uv_quality(self):
        self.textured_cube(128)
        r = self.ok("texture_inspect", object="Cube")
        self.assertTrue(r["is_flat"])
        self.assertFalse(r["saved"])
        self.assertEqual(r["uv"]["overlap_fraction"], 0.0)
        self.assertEqual(r["uv"]["out_of_bounds_loops"], 0)
        self.assertLess(r["uv"]["stretch_ratio"], 1.2)
        self.assertTrue(os.path.isfile(r["filepath"]))
        # stack every face on the same UV square: all but one layer overlaps
        me = bpy.data.objects["Cube"].data
        for poly in me.polygons:
            for k, li in enumerate(poly.loop_indices):
                me.uv_layers.active.data[li].uv = [(0.1, 0.1), (0.9, 0.1), (0.9, 0.9), (0.1, 0.9)][k]
        r = self.ok("texture_inspect", object="Cube")
        self.assertGreater(r["uv"]["overlap_fraction"], 0.9)
        self.ok("texture_fill", object="Cube", color=RED, noise=0.3)
        self.assertFalse(self.ok("texture_inspect", object="Cube")["is_flat"])

    def test_save_writes_a_file_backs_up_and_packs(self):
        self.textured_cube(32)
        path = os.path.join(ART, "texsave", "crate.png")
        for f in (path,):
            if os.path.exists(f):
                os.remove(f)
        r = self.ok("texture_save", image="Cube_Color", filepath=path)
        self.assertTrue(os.path.isfile(path))
        self.assertIsNone(r["backup"])
        self.assertColor(eye.read_png(path)[5, 5], BASE, tol=0.01)
        self.ok("texture_fill", object="Cube", color=RED)
        r = self.ok("texture_save", image="Cube_Color", filepath=path)
        self.assertTrue(os.path.isfile(r["backup"]))
        self.assertColor(eye.read_png(r["backup"])[5, 5], BASE, tol=0.01)
        self.assertColor(eye.read_png(path)[5, 5], RED, tol=0.01)
        self.assertTrue(self.ok("texture_inspect", image="Cube_Color")["saved"])
        self.assertColor(self.look()[48, 48], RED, msg="still shown after saving")

    def test_save_blend_keeps_painted_textures(self):
        self.textured_cube(32)
        self.ok("texture_fill", object="Cube", color=GREEN)
        path = os.path.join(ART, "texsave", "scene.blend")
        r = self.ok("save_blend", filepath=path)
        self.assertEqual(r["textures_packed"], ["Cube_Color"])
        copy = os.path.join(ART, "texsave", "scene_copy.blend")
        import shutil
        shutil.copyfile(path, copy)
        with bpy.data.libraries.load(copy) as (src, dst):
            dst.images = [n for n in src.images if n == "Cube_Color"]
        self.assertColor(tex.read(dst.images[0])[5, 5], GREEN, tol=0.01)


class Materials(TexCase):
    def test_maps_go_to_the_right_sockets_with_the_right_colour_space(self):
        self.textured_cube(32)
        mat = bpy.data.objects["Cube"].data.materials[0]
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        self.ok("texture_create", name="Rough", width=32, color=[0.7, 0.7, 0.7])
        self.ok("texture_create", name="Nrm", width=32, color=[0.5, 0.5, 1.0])
        r = self.ok("material_set_texture", material=mat.name, channel="roughness", image="Rough")
        self.assertEqual(r["colorspace"], "Non-Color")
        self.assertEqual(bsdf.inputs["Roughness"].links[0].from_node.image.name, "Rough")
        self.ok("material_set_texture", material=mat.name, channel="normal", image="Nrm", strength=0.5)
        nm = bsdf.inputs["Normal"].links[0].from_node
        self.assertEqual(nm.type, "NORMAL_MAP")
        self.assertEqual(nm.inputs["Color"].links[0].from_node.image.name, "Nrm")
        self.assertAlmostEqual(nm.inputs["Strength"].default_value, 0.5)
        r = self.ok("material_set_texture", material=mat.name, channel="base_color", image="Cube_Color", interpolation="closest")
        self.assertEqual(r["interpolation"], "Closest")
        self.assertEqual(bpy.data.images["Cube_Color"].colorspace_settings.name, "sRGB")
        self.fails("material_set_texture", "MISSING_ARGUMENT", material=mat.name, channel="roughness")
        self.fails("material_set_texture", "MATERIAL_NOT_FOUND", material="Nope", channel="roughness", image="Rough")

    def test_procedural_patterns_build_and_bake_to_an_image(self):
        self.cube("Cube", 2.0, origin="center")
        self.ok("uv_unwrap", object="Cube")
        for pattern in ("noise", "voronoi", "wave", "brick", "checker", "gradient", "magic"):
            r = self.ok("material_procedural", material="P_" + pattern, pattern=pattern, colors=[[0.1, 0.1, 0.1], [0.9, 0.8, 0.2]],
                        bump=0.2, roughness_range=[0.3, 0.8])
            mat = bpy.data.materials["P_" + pattern]
            bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            self.assertEqual(bsdf.inputs["Base Color"].links[0].from_node.type, "VALTORGB", pattern)
            self.assertTrue(bsdf.inputs["Normal"].is_linked and bsdf.inputs["Roughness"].is_linked, pattern)
        self.ok("material_procedural", material="Checks", pattern="checker", colors=[[0, 0, 0], [1, 1, 1]], scale=2.0, object="Cube")
        r = self.ok("texture_bake", object="Cube", type="color", size=64, samples=1)
        self.assertEqual(r["connected"], "base_color")
        arr = tex.read(bpy.data.images[r["image"]])[..., 0]
        self.assertGreater(float((arr > 0.9).mean()), 0.1, "white checks baked")
        self.assertGreater(float((arr < 0.1).mean()), 0.1, "black checks baked")
        img = self.look("front")[8:88, 8:88, 0]
        self.assertGreater(float(img.std()), 0.3, "the baked pattern shows on the model")
        self.fails("material_procedural", "BAD_ARGUMENT", material="X", pattern="noise", colors=[[1, 1, 1]])

    def test_bake_ambient_occlusion_darkens_the_contact(self):
        self.textured_cube(64)
        self.cube("Floor", 2.0, origin="center", location=[0, 0, -2.02])   # sits right under the cube
        r = self.ok("texture_bake", object="Cube", type="ao", size=64, samples=8)
        self.assertEqual(r["connected"], "ao")
        self.assertEqual(bpy.data.images[r["image"]].colorspace_settings.name, "Non-Color")
        ao = tex.read(bpy.data.images[r["image"]])
        tm = tex.texel_map(bpy.data.objects["Cube"], 64, 64)
        top = ao[..., 0][tm["valid"] & (tm["nrm"][..., 2] > 0.9)].mean()
        bottom = ao[..., 0][tm["valid"] & (tm["nrm"][..., 2] < -0.9)].mean()
        self.assertGreater(top, 0.9)
        self.assertLess(bottom, 0.3)
        self.fails("texture_bake", "NO_UVS", object="Floor", type="ao")


class Rollback(TexCase):
    def test_restore_brings_back_pixels_materials_and_removes_new_ones(self):
        self.textured_cube(64)
        ck = self.ok("checkpoint", label="before paint")["checkpoint_id"]
        before = tex.read(bpy.data.images["Cube_Color"])
        self.ok("texture_fill", object="Cube", color=RED)
        self.ok("texture_paint", object="Cube", points=[[0, -1, 0]], color=BLUE, radius=0.4)
        self.ok("texture_adjust", image="Cube_Color", invert=True)
        self.ok("material_create", name="Extra", assign_to="Cube", base_color=[1, 0, 1])
        self.ok("texture_create", name="Second", width=16)
        self.assertFalse(np.array_equal(before, tex.read(bpy.data.images["Cube_Color"])))
        r = self.ok("restore", checkpoint_id=ck)
        self.assertIn("Cube_Color", r["images"])
        self.assertTrue(np.array_equal(before, tex.read(bpy.data.images["Cube_Color"])))
        self.assertIsNone(bpy.data.images.get("Second"))
        self.assertIsNone(bpy.data.materials.get("Extra"))
        self.assertColor(self.look()[48, 48], BASE, msg="the model shows the restored texture")

    def test_a_failed_call_leaves_the_texture_and_material_alone(self):
        self.textured_cube(64)
        mat = bpy.data.objects["Cube"].data.materials[0]
        nodes = len(mat.node_tree.nodes)
        self.ok("texture_fill", object="Cube", color=GREEN)
        r = self.call("material_set_texture", material=mat.name, channel="normal", filepath="/no/such/file.png")
        self.assertEqual(r["error"]["code"], "FILE_NOT_FOUND")
        self.assertEqual(len(bpy.data.objects["Cube"].data.materials[0].node_tree.nodes), nodes)
        self.assertColor(self.look()[48, 48], GREEN)
        snaps = [m.name for m in bpy.data.materials if m.name.startswith(core.SNAP_PREFIX)]
        self.assertTrue(all(bpy.data.materials[n].is_runtime_data for n in snaps), "snapshots never reach a saved file")
