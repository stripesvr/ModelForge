"""Phase 8: PBR texture sets. Maps are checked as numbers; the lit result is checked by rendering."""
import os

import bpy
import numpy as np

from helpers import ART
from modelforge import core, tools_eye as eye, tools_texture as tex, tools_pbr as pbr
from test_phase6_texture import TexCase, BASE


def px(name):
    return tex.read(bpy.data.images[name])


class Generate(TexCase):
    def test_every_pattern_makes_a_complete_valid_tiling_set(self):
        for pat in pbr.PATTERNS:
            r = self.ok("pbr_generate", pattern=pat, size=128, name="G_" + pat)
            self.assertEqual(sorted(r["maps"]), sorted(pbr.CHANNELS), pat)
            col, rough, metal, nrm, h = (px(r["maps"][c]) for c in ("base_color", "roughness", "metallic", "normal", "height"))
            self.assertGreater(float(col[..., :3].std()), 0.01, pat + ": colour varies")
            self.assertGreater(float(rough[..., 0].std()), 0.004, pat + ": roughness varies")
            self.assertGreater(float(h[..., 0].std()), 0.02, pat + ": has relief")
            n = nrm[..., :3] * 2 - 1
            self.assertTrue(np.allclose(np.linalg.norm(n, axis=2), 1.0, atol=0.03), pat + ": unit normals")
            self.assertGreater(float(n[..., 2].min()), 0.0, pat + ": normals face out")
            self.assertLess(float(n[..., 2].mean()), 0.9995, pat + ": normals carry detail")
            self.assertEqual(bpy.data.images[r["maps"]["base_color"]].colorspace_settings.name, "sRGB")
            for c in ("roughness", "metallic", "normal", "height", "ao"):
                self.assertEqual(bpy.data.images[r["maps"][c]].colorspace_settings.name, "Non-Color", pat + " " + c)
            for c in ("base_color", "roughness", "height"):
                self.assertLess(pbr._seam(px(r["maps"][c])[..., :3].mean(axis=2)), 1.2, "%s %s tiles" % (pat, c))
            m = metal[..., 0]
            self.assertLess(float(((m > 0.15) & (m < 0.85)).mean()), 0.25, pat + ": metallic is nearly binary")
        self.assertGreater(px("G_metal_plates_Metallic")[..., 0].mean(), 0.99)
        self.assertLess(px("G_bricks_Metallic")[..., 0].max(), 0.01)
        rust = px("G_rusty_metal_Metallic")[..., 0]
        self.assertTrue(0.2 < float(rust.mean()) < 0.8, "rusty metal is part metal, part rust")
        # rust is rough, bare metal is smooth
        rr = px("G_rusty_metal_Roughness")[..., 0]
        self.assertGreater(float(rr[rust < 0.1].mean()) - float(rr[rust > 0.9].mean()), 0.3)

    def test_normal_map_matches_the_height_map(self):
        r = self.ok("pbr_generate", pattern="bricks", size=256, name="B")
        h = px("B_Height")[..., 0].astype(np.float64)
        n = px("B_Normal")[..., :3] * 2 - 1
        dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1))
        dv = (np.roll(h, 1, 0) - np.roll(h, -1, 0))
        strong = np.abs(dx) > 0.02
        self.assertTrue((np.sign(n[..., 0][strong]) == -np.sign(dx[strong])).all(), "x tilts away from rising height")
        strong = np.abs(dv) > 0.02
        self.assertTrue((np.sign(n[..., 1][strong]) == -np.sign(dv[strong])).all(), "y tilts away from rising height (green up)")
        self.assertGreater(float(px("B_AO")[..., 0][h < 0.4].mean()) + 0.05, 0.0)
        self.assertLess(float(px("B_AO")[..., 0][h < 0.35].mean()), float(px("B_AO")[..., 0][h > 0.6].mean()), "mortar is occluded")

    def test_seed_colours_and_scale(self):
        a = self.ok("pbr_generate", pattern="stone", size=128, name="S1", seed=3)
        b = self.ok("pbr_generate", pattern="stone", size=128, name="S2", seed=3)
        c = self.ok("pbr_generate", pattern="stone", size=128, name="S3", seed=4)
        self.assertTrue(np.array_equal(px("S1_Height"), px("S2_Height")))
        self.assertFalse(np.array_equal(px("S1_Height"), px("S3_Height")))
        g = self.ok("pbr_generate", pattern="bricks", size=128, name="Green", colors=[[0.1, 0.7, 0.2], [0.9, 0.9, 0.9]])
        mean = g["stats"]["base_color_mean"]
        self.assertGreater(mean[1], mean[0] + 0.15)
        self.assertGreater(mean[1], mean[2] + 0.15)
        wet = self.ok("pbr_generate", pattern="bricks", size=128, name="Wet", roughness_offset=-0.4)
        self.assertLess(wet["stats"]["roughness_mean"], g["stats"]["roughness_mean"] - 0.3)
        self.fails("pbr_generate", "BAD_ARGUMENT", pattern="lava")

    def test_assign_shows_on_the_object_and_the_relief_shows_in_light(self):
        self.cube("Wall", 2.0, origin="center")
        r = self.ok("pbr_generate", pattern="bricks", size=256, object="Wall", name="Bricks")
        self.assertIn("box projection", r["note"])
        self.assertEqual(len(bpy.data.objects["Wall"].data.uv_layers), 1)
        path = os.path.join(ART, "pbr_wall_albedo.png")
        self.ok("render_view", view="front", objects=["Wall"], mode="albedo", resolution=128, filepath=path)
        alb = eye.read_png(path)[20:108, 20:108, :3]
        self.assertGreater(float(alb[..., 0].mean()), float(alb[..., 2].mean()) + 0.1, "brick red shows")
        self.assertGreater(float(alb.std()), 0.05, "bricks and mortar are both visible")
        # the normal map changes the lit picture: compare against the same material with a flat normal map
        self.ok("light_create", type="SUN", name="Sun", location=[-3, -4, 3], look_at=[0, 0, 0], energy=3)
        lit = os.path.join(ART, "pbr_wall_lit.png")
        self.ok("render_view", view="front", objects=["Wall"], mode="shaded", resolution=128, filepath=lit)
        with_relief = eye.read_png(lit)[20:108, 20:108, :3].copy()
        flat = px("Bricks_Normal")
        flat[..., :3] = (0.5, 0.5, 1.0)
        tex.write(bpy.data.images["Bricks_Normal"], flat)
        self.ok("render_view", view="front", objects=["Wall"], mode="shaded", resolution=128, filepath=lit)
        without = eye.read_png(lit)[20:108, 20:108, :3]
        self.assertGreater(float(np.abs(with_relief - without).mean()), 0.004, "the normal map affects shading")

    def test_rollback_and_restore(self):
        self.cube("Wall", 2.0, origin="center")
        self.ok("pbr_generate", pattern="tiles", size=128, name="T")
        before = px("T_BaseColor").copy()
        ck = self.ok("checkpoint", label="before")
        self.ok("pbr_generate", pattern="tiles", size=128, name="T", seed=9, colors=[[0.1, 0.1, 0.8], [0, 0, 0]])
        self.assertFalse(np.array_equal(before, px("T_BaseColor")))
        self.ok("restore", checkpoint_id=ck["checkpoint_id"])
        self.assertTrue(np.allclose(before, px("T_BaseColor"), atol=1 / 255))


class Painted(TexCase):
    def pbr_cube(self, size=128):
        self.textured_cube(size)
        return self.ok("pbr_create", object="Cube")

    def test_create_keeps_the_colour_and_adds_flat_maps(self):
        r = self.pbr_cube()
        self.assertEqual(r["maps"]["base_color"], "Cube_Color")
        self.assertEqual(sorted(r["created"]), ["ao", "height", "metallic", "normal", "roughness"])
        self.assertColor(self.look()[48, 48], BASE)
        self.assertAlmostEqual(float(px("Cube_Roughness")[..., 0].mean()), 0.6, delta=0.01)
        self.assertAlmostEqual(float(px("Cube_Metallic")[..., 0].max()), 0.0, delta=0.01)
        self.assertTrue(np.allclose(px("Cube_Normal")[..., :3], (0.5, 0.5, 1.0), atol=0.01))
        again = self.ok("pbr_create", object="Cube")
        self.assertEqual(again["created"], [])
        nodes = bpy.data.materials[r["material"]].node_tree.nodes
        bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
        for sock in ("Roughness", "Metallic", "Normal", "Base Color"):
            self.assertTrue(bsdf.inputs[sock].is_linked, sock)

    def test_create_without_a_colour_texture_makes_one(self):
        self.cube("Cube", 2.0, origin="center")
        self.ok("uv_unwrap", object="Cube", method="smart_project")
        r = self.ok("pbr_create", object="Cube", size=128, color=[0.2, 0.5, 0.8], metallic=1.0, roughness=0.3)
        self.assertIn("base_color", r["created"])
        self.assertColor(self.look()[48, 48], [0.2, 0.5, 0.8])
        self.assertAlmostEqual(float(px("Cube_Metallic")[..., 0].mean()), 1.0, delta=0.01)

    def test_one_fill_writes_every_channel_on_the_chosen_faces(self):
        self.pbr_cube()
        r = self.ok("texture_fill", object="Cube", color=[0.7, 0.7, 0.72], roughness=0.25, metallic=1.0, where="normal_direction", direction=[0, 0, 1])
        self.assertEqual(r["channels"], ["color", "metallic", "roughness"])
        tm = tex.texel_map(bpy.data.objects["Cube"], 128, 128)
        top = tm["valid"] & (tm["nrm"][..., 2] > 0.9)
        side = tm["valid"] & (tm["nrm"][..., 1] < -0.9)
        self.assertAlmostEqual(float(px("Cube_Metallic")[..., 0][top].mean()), 1.0, delta=0.02)
        self.assertAlmostEqual(float(px("Cube_Roughness")[..., 0][top].mean()), 0.25, delta=0.02)
        self.assertAlmostEqual(float(px("Cube_Metallic")[..., 0][side].mean()), 0.0, delta=0.02)
        self.assertAlmostEqual(float(px("Cube_Roughness")[..., 0][side].mean()), 0.6, delta=0.02)
        self.assertColor(self.look("top")[48, 48], [0.7, 0.7, 0.72])
        self.assertColor(self.look("front")[48, 48], BASE)

    def test_channel_only_paint_leaves_the_colour_alone(self):
        self.pbr_cube()
        before = px("Cube_Color").copy()
        r = self.ok("texture_paint", object="Cube", points=[[0, -1, 0]], radius=0.4, roughness=0.05, hardness=1.0)
        self.assertEqual(r["channels"], ["roughness"])
        self.assertTrue(np.array_equal(before, px("Cube_Color")))
        self.assertLess(float(px("Cube_Roughness")[..., 0].min()), 0.1)
        self.fails("texture_paint", "BAD_ARGUMENT", object="Cube", points=[[0, -1, 0]], radius=0.4)

    def test_painted_height_becomes_a_normal_map_that_points_the_right_way(self):
        self.pbr_cube(256)
        self.ok("texture_paint", object="Cube", points=[[0, -1, 0]], radius=0.3, height=0.9, hardness=0.7)
        self.assertGreater(float(px("Cube_Height")[..., 0].max()), 0.8)
        n = px("Cube_Normal")[..., :3] * 2 - 1
        self.assertLess(float(n[..., 2].min()), 0.98, "the bump tilts the normals")
        tm = tex.texel_map(bpy.data.objects["Cube"], 256, 256)
        front = tm["valid"] & (tm["nrm"][..., 1] < -0.9)
        other = tm["valid"] & (tm["nrm"][..., 1] > 0.9)
        self.assertGreater(float(np.abs(n[..., 0][front]).max()), 0.05)
        self.assertLess(float(np.abs(n[..., 0][other]).max()), 0.02, "the far side stays flat")
        # in light: a bump lit from the left is brighter on its left slope than its right slope
        self.ok("texture_fill", object="Cube", color=[0.6, 0.6, 0.6])
        self.ok("light_create", type="SUN", name="Sun", location=[-5, -4, 0], look_at=[0, -1, 0], energy=4)
        path = os.path.join(ART, "pbr_bump.png")
        self.ok("render_view", view="front", objects=["Cube"], mode="shaded", resolution=128, filepath=path)
        img = eye.read_png(path)[..., :3].mean(axis=2)
        left, right = float(img[58:70, 42:54].mean()), float(img[58:70, 74:86].mean())
        self.assertGreater(abs(left - right), 0.02, "the two slopes are lit differently (left %.3f right %.3f)" % (left, right))
        self.assertGreater(left, right, "raised bump, light from the left: left slope is brighter")

    def test_failed_paint_rolls_every_map_back(self):
        self.pbr_cube()
        self.ok("texture_fill", object="Cube", roughness=0.3)
        before = {n: px(n).copy() for n in ("Cube_Color", "Cube_Roughness", "Cube_Height", "Cube_Normal")}
        ck = self.ok("checkpoint", label="x")
        self.ok("texture_paint", object="Cube", points=[[0, -1, 0]], radius=0.5, color=[1, 0, 0], roughness=1.0, height=0.2)
        self.assertFalse(np.array_equal(before["Cube_Normal"], px("Cube_Normal")))
        self.ok("restore", checkpoint_id=ck["checkpoint_id"])
        for n, arr in before.items():
            self.assertTrue(np.allclose(arr, px(n), atol=1 / 255), n)

    def test_baking_ao_fills_the_sets_own_map_and_keeps_the_colour(self):
        self.pbr_cube()
        self.cube("Block", 2.0, origin="center", location=[0, -1.6, 0])          # something to cast occlusion on the front
        r = self.ok("texture_bake", object="Cube", type="ao", samples=8)
        self.assertEqual(r["image"], "Cube_AO", "baked into the set, not a second image")
        self.assertLess(float(px("Cube_AO")[..., 0].min()), 0.6, "occlusion was baked")
        self.ok("delete_object", object="Block")
        self.assertColor(self.look("top")[48, 48], BASE, tol=0.06, msg="base colour survives re-connecting AO")
        self.ok("material_set_texture", material=self.ok("pbr_create", object="Cube")["material"], channel="base_color", image="Cube_Color")
        mat = bpy.data.materials[self.ok("pbr_create", object="Cube")["material"]]
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        self.assertEqual(bsdf.inputs["Base Color"].links[0].from_node.name, "mf_ao_aux", "AO still multiplies the colour")
        r = self.ok("pbr_inspect", object="Cube", tile=64)
        self.assertIn("Cube", r["note"])
        self.assertNotIn("sphere", r["note"])

    def test_painting_channels_without_a_set_explains(self):
        self.textured_cube()
        self.fails("texture_fill", "NO_PBR_SET", object="Cube", color=[1, 0, 0], roughness=0.2)
        self.assertColor(self.look()[48, 48], BASE, msg="the failed call left the colour alone")


class InspectExport(TexCase):
    def test_inspect_passes_a_generated_set_and_shows_it(self):
        self.ok("pbr_generate", pattern="rusty_metal", size=128, name="Rust")
        r = self.ok("pbr_inspect", material="Rust", tile=96, filepath=os.path.join(ART, "pbr_inspect_rust.png"))
        self.assertTrue(r["ok"], r["checks"])
        self.assertFalse([c for c in r["checks"] if c["status"] != "pass"], r["checks"])
        self.assertLess(r["seam_ratio"], 1.2)
        ramp = np.tile(np.linspace(0, 1, 64)[None, :], (64, 1))
        self.assertGreater(pbr._seam(ramp), 10, "a texture that does not wrap is caught")
        img = eye.read_png(r["filepath"])
        self.assertEqual(img.shape[1], 6 * 96 + 5 * 4)
        ball = img[96 + 4:, img.shape[1] // 2 - 96:img.shape[1] // 2 + 96, :3]
        self.assertGreater(float(ball[60:130, 60:130].mean()), 0.08, "the sphere is lit")
        self.assertGreater(float(ball[60:130, 60:130].std()), 0.03, "the surface is not one flat tone")
        self.assertEqual(len([o for o in bpy.data.objects if not o.name.startswith(".")]), 0, "the preview sphere is gone")

    def test_inspect_flags_what_is_wrong(self):
        self.textured_cube()
        self.ok("pbr_create", object="Cube")
        self.ok("texture_fill", object="Cube", metallic=0.5)
        r = self.ok("pbr_inspect", object="Cube", tile=64)
        by = {c["check"]: c for c in r["checks"]}
        self.assertEqual(by["roughness_variation"]["status"], "warn")
        self.assertEqual(by["metallic_binary"]["status"], "warn")
        self.assertEqual(by["normal_valid"]["status"], "pass")
        bad = tex.read(bpy.data.images["Cube_Normal"])
        bad[..., :3] = 0.1
        tex.write(bpy.data.images["Cube_Normal"], bad)
        r = self.ok("pbr_inspect", object="Cube", tile=64)
        self.assertFalse(r["ok"])
        self.assertIn("texture_height_to_normal", next(c for c in r["checks"] if c["check"] == "normal_valid")["fix"])
        self.fails("pbr_inspect", "MATERIAL_NOT_FOUND", material="Nope")

    def test_export_separate_and_packed(self):
        self.ok("pbr_generate", pattern="rusty_metal", size=64, name="Rust")
        out = os.path.join(ART, "px")
        import shutil
        shutil.rmtree(core.long_path(out), ignore_errors=True)
        r = self.ok("pbr_export", material="Rust", directory=out)
        self.assertEqual(sorted(r["files"]), ["AO", "BaseColor", "Height", "Metallic", "Normal", "Roughness"])
        for p in r["files"].values():
            self.assertTrue(os.path.isfile(p))
        rough = eye.read_png(r["files"]["Roughness"])
        self.assertTrue(np.allclose(rough[..., 0], px("Rust_Roughness")[..., 0], atol=1.5 / 255))
        gl = eye.read_png(r["files"]["Normal"])
        r2 = self.ok("pbr_export", material="Rust", directory=out, packing="orm", normal_format="directx")
        self.assertEqual(sorted(r2["files"]), ["BaseColor", "Height", "Normal", "ORM"])
        self.assertEqual(len(r2["backups"]), 3, "files written again were backed up first")
        for b in r2["backups"]:
            self.assertTrue(os.path.isfile(core.long_path(b)))
        orm = eye.read_png(r2["files"]["ORM"])
        self.assertTrue(np.allclose(orm[..., 0], px("Rust_AO")[..., 0], atol=1.5 / 255))
        self.assertTrue(np.allclose(orm[..., 1], px("Rust_Roughness")[..., 0], atol=1.5 / 255))
        self.assertTrue(np.allclose(orm[..., 2], px("Rust_Metallic")[..., 0], atol=1.5 / 255))
        dx = eye.read_png(r2["files"]["Normal"])
        self.assertTrue(np.allclose(dx[..., 1], 1.0 - gl[..., 1], atol=1.5 / 255), "green is flipped for DirectX")
        self.assertTrue(np.allclose(dx[..., 0], gl[..., 0], atol=1.5 / 255))

    def test_height_to_normal_from_any_image(self):
        self.ok("texture_create", name="Bump", width=64, color=[0.5, 0.5, 0.5])
        arr = px("Bump")
        arr[:, 32:, :3] = 0.9                    # a step up to the right
        tex.write(bpy.data.images["Bump"], arr)
        self.ok("material_create", name="M", base_color=[0.5, 0.5, 0.5])
        r = self.ok("texture_height_to_normal", height="Bump", strength=2.0, material="M")
        self.assertEqual(r["connected"], "M")
        n = px(r["normal"])[..., :3] * 2 - 1
        self.assertLess(float(n[10, 32, 0]), -0.1, "the step tilts normals toward the low side")
        self.assertAlmostEqual(float(n[10, 10, 0]), 0.0, delta=0.02)
        inv = self.ok("texture_height_to_normal", height="Bump", strength=2.0, invert=True, normal="BumpInv")
        self.assertGreater(float((px("BumpInv")[..., :3] * 2 - 1)[10, 32, 0]), 0.1)
        self.assertEqual(bpy.data.images[r["normal"]].colorspace_settings.name, "Non-Color")


class Delivery(TexCase):
    def test_glb_export_carries_the_maps_and_the_guide_covers_pbr(self):
        self.cube("Wall", 2.0, origin="center")
        self.ok("uv_unwrap", object="Wall", method="cube")
        self.ok("pbr_generate", pattern="metal_plates", size=64, object="Wall", name="Plates")
        path = os.path.join(ART, "pbr_wall.glb")
        self.ok("export_model", filepath=path, objects=["Wall"])
        data = open(path, "rb").read()
        for key in (b"normalTexture", b"metallicRoughnessTexture", b"baseColorTexture"):
            self.assertIn(key, data)
        g = self.ok("guide", topic="pbr")
        self.assertIn("pbr_generate", g["text"])
        self.assertIn("pbr", self.ok("guide", topic="start")["text"])
        chk = self.ok("asset_check", objects=["Wall"])
        self.assertFalse([c for c in chk["checks"] if c["status"] == "fail"], chk["checks"])
