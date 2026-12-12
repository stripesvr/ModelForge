"""Phase 3: rendering, references, calibration and silhouette comparison with known answers."""
import math
import os

import numpy as np

from helpers import ToolCase, ART, GOLDEN
from modelforge import tools_eye as eye

VASE = [[0.05, 0.0], [0.09, 0.08], [0.06, 0.2], [0.04, 0.3]]


def save_mask(name, mask, alpha=True, bg=(1, 1, 1), fg=(0.1, 0.1, 0.1)):
    """Write a reference image from a boolean mask (row 0 at the top)."""
    h, w = mask.shape
    img = np.zeros((h, w, 4), dtype=np.float32)
    if alpha:
        img[mask] = (1, 1, 1, 1)
    else:
        img[..., :3] = bg
        img[mask, :3] = fg
        img[..., 3] = 1
    path = os.path.join(ART, name)
    eye.write_png(path, img)
    return path


def square(size=200, lo=50, hi=150):
    m = np.zeros((size, size), dtype=bool)
    m[lo:hi, lo:hi] = True
    return m


def circle(size=400, radius=100):
    y, x = np.mgrid[0:size, 0:size]
    return (x + 0.5 - size / 2) ** 2 + (y + 0.5 - size / 2) ** 2 <= radius ** 2


def vase_mask(height_px=600, world_h=0.4, width_px=300):
    """Front silhouette of the VASE lathe profile; the image is world_h tall and centered on the axis."""
    mpp = world_h / height_px
    m = np.zeros((height_px, width_px), dtype=bool)
    zs = [p[1] for p in VASE]
    rs = [p[0] for p in VASE]
    for row in range(height_px):
        z = (height_px - row - 0.5) * mpp - 0.05  # image bottom is 5 cm below the vase base
        if z < zs[0] or z > zs[-1]:
            continue
        r = np.interp(z, zs, rs)
        half = r / mpp
        m[row, int(round(width_px / 2 - half)):int(round(width_px / 2 + half))] = True
    return m


class PixelHelpers(ToolCase):
    def test_label_regions(self):
        m = np.zeros((10, 12), dtype=bool)
        m[1:3, 1:4] = True      # 6 px
        m[5:9, 6:11] = True     # 20 px
        m[8, 11] = True         # touches the 20 px block and the right border
        regs = eye.label_regions(m)
        self.assertEqual([r["area"] for r in regs], [21, 6])
        self.assertEqual((regs[0]["x0"], regs[0]["x1"], regs[0]["y0"], regs[0]["y1"]), (6, 12, 5, 9))
        self.assertTrue(regs[0]["border"])
        self.assertFalse(regs[1]["border"])
        self.assertEqual(regs[1]["centroid"], (2.0, 1.5))

    def test_label_regions_joins_u_shapes(self):
        m = np.zeros((6, 7), dtype=bool)
        m[0:5, 1] = m[0:5, 5] = True
        m[4, 1:6] = True
        self.assertEqual(len(eye.label_regions(m)), 1)

    def test_resample_mask(self):
        m = square(200, 50, 150)
        self.assertEqual(int(eye.resample_mask(m, 100, 100).sum()), 2500)
        self.assertEqual(int(eye.resample_mask(m, 400, 400).sum()), 40000)

    def test_png_round_trip(self):
        path = save_mask("rt.png", square(64, 16, 48))
        arr = eye.read_png(path)
        self.assertEqual(arr.shape, (64, 64, 4))
        self.assertTrue(arr[20, 20, 3] > 0.99 and arr[2, 2, 3] < 0.01 and arr[16, 16, 3] > 0.99 and arr[15, 15, 3] < 0.01)


class Rendering(ToolCase):
    def test_modes_and_views(self):
        self.cube("C", 2.0)
        for mode in ("clay", "normals", "shaded", "silhouette"):
            r = self.ok("render_view", view="three_quarter", objects=["C"], mode=mode, resolution=128)
            arr = eye.read_png(r["filepath"])
            self.assertEqual(max(arr.shape[:2]), 128, mode)
            self.assertEqual(r["images"], [r["filepath"]])
            if mode != "silhouette":
                self.assertGreater(float(arr[..., :3].std()), 0.02, "%s render is blank" % mode)
        for view in ("front", "back", "left", "right", "top", "bottom"):
            r = self.ok("render_view", view=view, objects=["C"], mode="silhouette", resolution=128)
            self.assertAlmostEqual(r["coverage"], 1 / 1.15 ** 2, delta=0.03, msg=view)

    def test_render_does_not_change_the_scene(self):
        import bpy
        self.cube("C", 2.0)
        sc = bpy.context.scene
        before = (sc.render.engine, sc.render.resolution_x, sc.render.film_transparent, sc.camera, len(bpy.data.objects),
                  len(bpy.data.scenes), len(bpy.data.cameras), len(bpy.data.materials), len(bpy.data.worlds))
        self.ok("render_view", view="front", mode="clay", resolution=96)
        self.ok("render_view", view="front", mode="normals", resolution=96, engine="eevee")
        after = (sc.render.engine, sc.render.resolution_x, sc.render.film_transparent, sc.camera, len(bpy.data.objects),
                 len(bpy.data.scenes), len(bpy.data.cameras), len(bpy.data.materials), len(bpy.data.worlds))
        self.assertEqual(before, after)

    def test_view_orientation(self):
        # a tall box offset to +X: in the front view it is right of center, in the back view left
        self.cube("Ref", 0.2, location=[0, 0, 0])
        self.ok("create_primitive", type="cube", name="Tall", dimensions=[0.5, 0.5, 2], location=[2, 0, 0])
        for view, side in (("front", "right"), ("back", "left")):
            r = self.ok("render_view", view=view, mode="silhouette", resolution=200)
            a = eye.read_png(r["filepath"])[..., 3] > 0.5
            cols = np.nonzero(a.any(axis=0))[0]
            tall_cols = np.nonzero(a.sum(axis=0) > a.shape[0] * 0.5)[0]
            mid = (cols.min() + cols.max()) / 2
            self.assertTrue((tall_cols.mean() > mid) == (side == "right"), view)
        r = self.ok("render_view", view="top", mode="silhouette", resolution=200)
        a = eye.read_png(r["filepath"])[..., 3] > 0.5
        self.assertGreater(a.shape[1], a.shape[0])  # wider than tall from above

    def test_isolate_and_camera(self):
        self.cube("A", 2.0)
        self.cube("B", 2.0, location=[10, 0, 0])
        cam = self.ok("camera_preset", view="front", objects=["A"])
        self.assertAlmostEqual(cam["ortho_scale"], 2.3, places=3)
        r = self.ok("render_view", camera=cam["camera"], mode="silhouette", resolution=100)
        self.assertAlmostEqual(r["coverage"], 1 / 1.15 ** 2, delta=0.03)
        both = self.ok("render_view", view="front", objects=["A"], mode="silhouette", resolution=100)["coverage"]
        only = self.ok("render_view", view="front", objects=["A"], isolate=True, mode="silhouette", resolution=100)["coverage"]
        self.assertAlmostEqual(only, both, delta=0.01)  # B is outside the frame either way
        wide = self.ok("render_view", view="front", mode="silhouette", resolution=100)
        self.assertEqual(wide["resolution"][0], 100)
        self.assertLess(wide["resolution"][1], 30)
        self.fails("render_view", "NOT_A_CAMERA", camera="A")

    def test_contact_sheet(self):
        self.cube("C")
        r = self.ok("render_contact_sheet", objects=["C"], views=["front", "right", "top", "three_quarter", "back"], tile_resolution=64)
        self.assertEqual(r["grid"], [3, 2])
        self.assertEqual(eye.read_png(r["filepath"]).shape[:2], (128, 192))

    def test_viewport_capture_without_window(self):
        self.cube("C")
        r = self.fails("viewport_capture", "NO_GUI")
        self.assertIn("render_view", r["error"]["hint"])

    def test_golden_renders_within_two_percent(self):
        self.ok("create_primitive", type="cylinder", name="Cyl", dimensions=[1, 1, 2], segments=24)
        self.ok("create_primitive", type="cube", name="Base", dimensions=[2, 2, 0.3])
        for mode in ("silhouette", "clay", "normals"):
            r = self.ok("render_view", view="three_quarter", mode=mode, resolution=160, engine="workbench")
            got = eye.read_png(r["filepath"])
            gold_path = os.path.join(GOLDEN, "render_%s.png" % mode)
            if os.environ.get("MODELFORGE_UPDATE_GOLDEN") == "1" or not os.path.isfile(gold_path):
                eye.write_png(gold_path, got)
            gold = eye.read_png(gold_path)
            self.assertEqual(got.shape, gold.shape, mode)
            differing = float((np.abs(got - gold).max(axis=2) > 0.1).mean())
            self.assertLessEqual(differing, 0.02, "%s: %.2f%% of pixels differ from the golden render" % (mode, differing * 100))


class References(ToolCase):
    def test_load_places_image_in_view_plane(self):
        path = save_mask("sq.png", square())
        r = self.ok("reference_load", filepath=path, axis="front", height=4.0, center=[0, 0, 1])
        self.assertEqual(r["reference"], "Ref_front")
        self.assertEqual(r["image_size"], [200, 200])
        self.assertEqual(r["world_size"], [4.0, 4.0])
        self.assertEqual(r["plane_axes"], {"horizontal": "+X", "vertical": "+Z"})
        self.assertTrue(r["silhouette"]["extractable"])
        self.assertEqual(r["silhouette"]["method"], "alpha")
        self.assertEqual(r["silhouette"]["bbox_px"], [50, 50, 150, 150])
        self.assertEqual(r["silhouette"]["bbox_world"]["min"], [-1.0, 0.0, 0.0])
        self.assertEqual(r["silhouette"]["bbox_world"]["max"], [1.0, 0.0, 2.0])
        side = self.ok("reference_load", filepath=path, axis="right", height=4.0, center=[0, 0, 1])
        self.assertEqual(side["plane_axes"], {"horizontal": "+Y", "vertical": "+Z"})
        top = self.ok("reference_load", filepath=path, axis="top", height=4.0)
        self.assertEqual(top["plane_axes"], {"horizontal": "+X", "vertical": "+Y"})
        self.assertEqual(self.ok("scene_summary")["references"], ["Ref_front", "Ref_right", "Ref_top"])

    def test_missing_and_duplicate_reference(self):
        r = self.fails("reference_load", "FILE_NOT_FOUND", filepath=os.path.join(ART, "nope.png"), axis="front")
        self.assertIn("assumption", r["error"]["hint"])
        path = save_mask("sq.png", square())
        self.ok("reference_load", filepath=path, axis="front")
        self.fails("reference_load", "NAME_TAKEN", filepath=path, axis="front")
        self.fails("silhouette_compare", "NOT_A_REFERENCE", reference="Nope") if False else None
        self.cube("C")
        self.fails("silhouette_compare", "NOT_A_REFERENCE", reference="C")

    def test_background_threshold_and_noise(self):
        path = save_mask("sq_white.png", square(), alpha=False)
        r = self.ok("reference_load", filepath=path, axis="front", name="White")
        self.assertEqual(r["silhouette"]["method"], "background_threshold")
        self.assertTrue(r["silhouette"]["extractable"])
        self.assertEqual(r["silhouette"]["bbox_px"], [50, 50, 150, 150])
        rng = np.random.default_rng(1)
        noisy = np.concatenate([rng.random((120, 120, 3)).astype(np.float32), np.ones((120, 120, 1), dtype=np.float32)], axis=2)
        npath = os.path.join(ART, "noise.png")
        eye.write_png(npath, noisy)
        r = self.ok("reference_load", filepath=npath, axis="right", name="Noisy")
        self.assertFalse(r["silhouette"]["extractable"])
        self.assertIn("No clean silhouette", r["inventory_note"])

    def test_highlight_pinholes_are_filled(self):
        m = square(200, 40, 160)
        img_mask = m.copy()
        img_mask[95:100, 95:100] = False  # a white highlight inside a dark subject on a white background
        path = save_mask("pinhole.png", img_mask, alpha=False)
        self.ok("reference_load", filepath=path, axis="front", name="Pin")
        import bpy
        mask, info = eye.ref_mask(bpy.data.objects["Pin"])
        self.assertEqual(int(mask.sum()), 120 * 120)

    def test_calibrate_from_silhouette_height(self):
        path = save_mask("sq.png", square())
        self.ok("reference_load", filepath=path, axis="front", height=1.0)
        r = self.ok("reference_calibrate", reference="Ref_front", target_length=2.0)
        self.assertAlmostEqual(r["meters_per_pixel"], 0.02)
        self.assertEqual(r["world_size"], [4.0, 4.0])
        self.assertEqual(r["center"], [0.0, 0.0, 1.0])            # grounded: silhouette bottom on Z=0
        self.assertEqual(r["silhouette_world"]["min"], [-1.0, 0.0, 0.0])
        self.assertEqual(r["silhouette_world"]["max"], [1.0, 0.0, 2.0])
        self.assertIsNone(r["assumption"])

    def test_calibrate_from_pixel_pair_and_all(self):
        path = save_mask("sq.png", square())
        self.ok("reference_load", filepath=path, axis="front")
        self.ok("reference_load", filepath=path, axis="top")
        r = self.ok("reference_calibrate", reference="Ref_front", pixel_a=[50, 100], pixel_b=[150, 100], target_length=0.5,
                    apply_to_all=True, ground=False)
        self.assertAlmostEqual(r["meters_per_pixel"], 0.005)
        self.assertEqual(r["also_scaled"], ["Ref_top"])
        refs = {x["reference"]: x for x in self.ok("reference_list")["references"]}
        self.assertEqual(refs["Ref_top"]["world_size"], [1.0, 1.0])

    def test_calibrate_estimates_from_category_and_records_assumption(self):
        path = save_mask("sq.png", square())
        self.ok("reference_load", filepath=path, axis="front")
        r = self.ok("reference_calibrate", reference="Ref_front", category="chair")
        self.assertEqual(r["target_length"], 0.9)
        self.assertIn("assumed a typical chair is 0.90 m tall", r["assumption"])
        r = self.ok("reference_calibrate", reference="Ref_front")
        self.assertEqual(r["target_length"], 1.0)
        self.assertIn("no known category", r["assumption"])
        self.assertIn("no known category", self.ok("reference_list")["references"][0]["assumption"])

    def test_inventory_lists_missing_views(self):
        self.assertEqual(self.ok("reference_list")["notes"], ["No references loaded."])
        path = save_mask("sq.png", square())
        self.ok("reference_load", filepath=path, axis="front")
        inv = self.ok("reference_list")
        self.assertEqual(inv["missing_views"], ["right", "top"])
        self.assertTrue(any("No back view" in n for n in inv["notes"]))
        self.assertEqual(self.ok("reference_remove", reference="Ref_front")["removed"], "Ref_front")
        self.assertEqual(self.ok("reference_list")["references"], [])

    def test_camera_background(self):
        path = save_mask("sq.png", square())
        r = self.ok("reference_load", filepath=path, axis="front", height=4.0, center=[0, 0, 1], camera_background=True)
        self.assertEqual(r["camera"], "Cam_Ref_front")
        import bpy
        cam = bpy.data.objects["Cam_Ref_front"]
        self.assertEqual(cam.data.ortho_scale, 4.0)
        self.assertEqual(len(cam.data.background_images), 1)


class SilhouetteCompare(ToolCase):
    def _front_square(self, **kw):
        return self.ok("reference_load", filepath=save_mask("sq.png", square()), axis="front", height=4.0, center=[0, 0, 1], **kw)

    def test_known_answer_cube_matches_square(self):
        self._front_square()
        self.cube("C", 2.0)
        r = self.ok("silhouette_compare", reference="Ref_front", objects=["C"], resolution=400)
        self.assertGreater(r["iou"], 0.985)
        self.assertTrue(r["reached_threshold"] and r["done"])
        self.assertEqual(r["regions"], [])
        self.assertTrue(os.path.isfile(r["overlay"]))
        for k, v in r["extents"]["delta"].items():
            self.assertAlmostEqual(v, 0.0, delta=0.011, msg=k)

    def test_known_answer_cube_against_circle_is_pi_over_four(self):
        # reference: a disc of diameter 2 m; model: a 2 m cube. Intersection / union = (pi r^2) / (2r)^2
        path = save_mask("disc.png", circle(400, 100))
        self.ok("reference_load", filepath=path, axis="front", height=4.0, center=[0, 0, 1])
        self.cube("C", 2.0)
        r = self.ok("silhouette_compare", reference="Ref_front", objects=["C"], resolution=400)
        self.assertAlmostEqual(r["iou"], math.pi / 4, delta=0.01)
        self.assertFalse(r["reached_threshold"])
        kinds = {x["kind"] for x in r["regions"]}
        self.assertEqual(kinds, {"model_only"})
        self.assertEqual(len(r["regions"]), 4)           # the four corners
        for reg in r["regions"]:
            cx, _cy, cz = reg["center_world"]
            self.assertAlmostEqual(abs(cx), 0.85, delta=0.1)
            self.assertAlmostEqual(abs(cz - 1.0), 0.85, delta=0.1)
            self.assertIn("inward", reg["fix"])
        self.ok("delete_object", object="C")
        self.ok("create_primitive", type="uv_sphere", name="S", dimensions=[2, 2, 2], segments=64, rings=32)
        self.assertGreater(self.ok("silhouette_compare", reference="Ref_front", objects=["S"], resolution=400)["iou"], 0.97)

    def test_known_answer_vase(self):
        path = save_mask("vase.png", vase_mask())
        self.ok("reference_load", filepath=path, axis="front", height=0.4, center=[0, 0, 0.15])
        self.ok("create_profile_mesh", method="lathe", name="Vase", points=VASE, segments=64)
        r = self.ok("silhouette_compare", reference="Ref_front", objects=["Vase"], resolution=600)
        self.assertGreater(r["iou"], 0.97)
        # the same vase 20% too narrow: IoU is the width ratio, and the extents say which sides are short
        self.ok("set_transform", object="Vase", scale=[0.8, 0.8, 1.0])
        r = self.ok("silhouette_compare", reference="Ref_front", objects=["Vase"], resolution=600)
        self.assertAlmostEqual(r["iou"], 0.8, delta=0.02)
        self.assertAlmostEqual(r["extents"]["delta"]["right"], -0.018, delta=0.003)
        self.assertAlmostEqual(r["extents"]["delta"]["left"], 0.018, delta=0.003)
        self.assertAlmostEqual(r["extents"]["delta"]["top"], 0.0, delta=0.002)
        self.assertEqual({x["kind"] for x in r["regions"]}, {"reference_only"})
        self.assertIn("outward", r["regions"][0]["fix"])

    def test_extents_and_regions_point_at_the_error(self):
        self._front_square()
        self.ok("create_primitive", type="cube", name="C", dimensions=[2, 2, 1.5], location=[0.5, 0, 0])
        r = self.ok("silhouette_compare", reference="Ref_front", objects=["C"], resolution=400)
        d = r["extents"]["delta"]
        self.assertAlmostEqual(d["right"], 0.5, delta=0.02)
        self.assertAlmostEqual(d["left"], 0.5, delta=0.02)
        self.assertAlmostEqual(d["top"], -0.5, delta=0.02)
        self.assertAlmostEqual(d["bottom"], 0.0, delta=0.02)
        self.assertEqual(r["extents"]["axes"]["horizontal"], "+X")
        by_kind = {x["kind"]: x for x in reversed(r["regions"])}
        self.assertGreater(by_kind["model_only"]["center_world"][0], 1.0)       # sticks out on +X
        self.assertLess(by_kind["reference_only"]["center_world"][0], 0.0)      # missing on -X / top
        self.assertAlmostEqual(by_kind["model_only"]["thickness_m"], 0.5, delta=0.05)

    def test_side_and_top_views_use_the_right_axes(self):
        path = save_mask("sq.png", square())
        self.ok("reference_load", filepath=path, axis="right", height=4.0, center=[0, 0, 1])
        self.ok("reference_load", filepath=path, axis="top", height=4.0, center=[0, 0, 0])
        self.ok("create_primitive", type="cube", name="C", dimensions=[1, 2, 2], location=[0, 0.4, 0])
        side = self.ok("silhouette_compare", reference="Ref_right", objects=["C"], resolution=200)
        self.assertEqual(side["extents"]["axes"]["horizontal"], "+Y")
        self.assertAlmostEqual(side["extents"]["delta"]["right"], 0.4, delta=0.03)
        top = self.ok("silhouette_compare", reference="Ref_top", objects=["C"], resolution=200)
        self.assertEqual(top["extents"]["axes"], {"horizontal": "+X", "vertical": "+Y", "depth_not_measured": "+Z"})
        self.assertAlmostEqual(top["extents"]["delta"]["right"], -0.5, delta=0.03)   # 1 m wide model vs 2 m reference
        self.assertAlmostEqual(top["extents"]["delta"]["top"], 0.4, delta=0.03)

    def test_iteration_log_and_convergence(self):
        self._front_square()
        self.ok("create_primitive", type="cube", name="C", dimensions=[1.0, 2, 2])
        ious = []
        for i, width in enumerate((1.0, 1.4, 1.8)):
            self.ok("set_transform", object="C", dimensions=[width, 2, 2])
            r = self.ok("silhouette_compare", reference="Ref_front", objects=["C"], label="width %.1f" % width)
            ious.append(r["iou"])
            self.assertEqual(r["iteration"], i + 1)
            self.assertFalse(r["done"])
        self.assertTrue(ious[0] < ious[1] < ious[2] < 0.92)
        for _ in range(3):  # no further change: improvement over the last three iterations is under 0.005
            r = self.ok("silhouette_compare", reference="Ref_front", objects=["C"])
        self.assertTrue(r["flattened"] and r["done"] and not r["reached_threshold"])
        h = self.ok("compare_history")
        self.assertEqual(len(h["history"]["Ref_front"]), 6)
        self.assertEqual(h["history"]["Ref_front"][0]["label"], "width 1.0")
        self.assertTrue(h["verdict"]["Ref_front"]["flattened"])
        unlogged = self.ok("silhouette_compare", reference="Ref_front", objects=["C"], log=False)
        self.assertEqual(unlogged["iteration"], 7)
        self.assertEqual(len(self.ok("compare_history", clear=True)["history"]["Ref_front"]), 6)
        self.assertEqual(self.ok("compare_history")["history"], {})

    def test_compare_includes_modifiers_and_ignores_other_objects(self):
        self._front_square()
        self.ok("create_primitive", type="cube", name="C", dimensions=[1, 2, 2], location=[-0.5, 0, 0])
        self.cube("Other", 2.0, location=[5, 0, 0])
        low = self.ok("silhouette_compare", reference="Ref_front", objects=["C"])["iou"]
        self.assertAlmostEqual(low, 0.5, delta=0.02)
        self.ok("modifier_add", object="C", type="ARRAY", settings={"count": 2})
        self.assertGreater(self.ok("silhouette_compare", reference="Ref_front", objects=["C"])["iou"], 0.97)
