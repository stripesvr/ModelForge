"""Phase 19 (0.12.0): photos as references - cut-out, camera solve, comparison through the camera, lines, points."""
import math
import os
import tempfile

import bpy
import numpy as np
from mathutils import Vector

from helpers import ToolCase
from modelforge import core
from modelforge import tools_eye as eye
from modelforge import tools_photo as ph

TRUTH = [35.0, 22.0, 0.0, 0.95, 60.0, 0.04, -0.02]      # yaw, pitch, roll, distance, lens, shift x, shift y


def kettle(case, spout=True, prefix="Kettle_"):
    case.ok("blob_blockout", name=prefix + "Body", parts=[{"shape": "sphere", "center": [0, 0, 0.11], "size": [0.2, 0.2, 0.2]}])
    case.ok("create_primitive", type="cylinder", name=prefix + "Lid", location=[0, 0, 0.18], dimensions=[0.12, 0.12, 0.04])
    if spout:
        case.ok("blob_blockout", name=prefix + "Spout", parts=[{"shape": "capsule", "start": [0, -0.07, 0.08], "end": [0, -0.17, 0.17],
                                                                 "radius": 0.02, "end_radius": 0.011}])
    case.ok("blob_blockout", name=prefix + "Handle", parts=[{"shape": "capsule", "start": [0, 0.07, 0.17], "end": [0, 0.15, 0.13], "radius": 0.014},
                                                              {"shape": "capsule", "start": [0, 0.15, 0.13], "end": [0, 0.08, 0.05], "radius": 0.014}])
    return [o.name for o in core.scene_objects() if o.type == "MESH" and o.name.startswith(prefix)]


def photograph(names, path, busy=False, size=(800, 620)):
    """A 'photo' of the objects from the TRUTH camera: shaded subject, plain or busy background. Returns the subject mask."""
    obs = [bpy.data.objects[n] for n in names]
    lo, hi = core.world_bbox(obs)
    target = np.array((lo + hi) / 2)
    right, up, back, pos = ph.cam_from_params(TRUTH, target)
    M = eye.basis_matrix(Vector(right), Vector(up), Vector(back), Vector(pos))
    tmp = path + ".tmp.png"
    eye.render_to_file(tmp, M, 1.0, size, "clay", "auto", obs, True, perspective_lens=TRUTH[4], clip_end=100, shift=TRUTH[5:])
    clay = eye.read_png(tmp)[..., :3]
    eye.render_to_file(tmp, M, 1.0, size, "silhouette", "auto", obs, True, perspective_lens=TRUTH[4], clip_end=100, shift=TRUTH[5:])
    sil = eye.read_png(tmp)[..., 3] > 0.5
    os.remove(tmp)
    h, w = sil.shape
    yy, xx = np.mgrid[0:h, 0:w]
    if busy:
        bg = np.stack([0.8 - 0.2 * yy / h, 0.75 - 0.15 * yy / h, 0.6 + 0.1 * np.sin(xx / 40.0)], -1)
        bg[yy > h * 0.75] = (0.45, 0.32, 0.2)
        bg = bg + np.random.default_rng(0).normal(0, 0.02, bg.shape)
    else:
        bg = np.ones((h, w, 3)) * 0.93
    img = np.where(sil[..., None], clay * np.array([1.0, 0.2, 0.15]) * 1.1, bg)
    eye.write_png(path, np.concatenate([np.clip(img, 0, 1), np.ones((h, w, 1))], -1).astype(np.float32))
    return sil, target


class Helpers(ToolCase):
    def test_polygon_fill_has_the_right_area(self):
        m = ph.poly_mask([[10, 10], [60, 10], [60, 40], [10, 40]], 100, 80)
        self.assertEqual(int(m.sum()), 50 * 30)
        tri = ph.poly_mask([[0, 0], [100, 0], [0, 100]], 100, 100)
        self.assertAlmostEqual(tri.sum() / 5000.0, 1.0, delta=0.03)

    def test_projection_matches_blender_camera(self):
        names = kettle(self)
        path = os.path.join(tempfile.mkdtemp(), "p.png")
        sil, target = photograph(names, path)
        right, up, back, pos = ph.cam_from_params(TRUTH, target)
        P = ph.sample_points([bpy.data.objects[n] for n in names], 40000)
        h, w = sil.shape
        px, py, ok, _ = ph.project(P, right, up, back, pos, TRUTH[4], TRUTH[5:], w, h)
        mine = ph.splat(px, py, ok, w, h)
        iou = float((mine & sil).sum()) / float((mine | sil).sum())
        self.assertGreater(iou, 0.9, "the numpy camera model disagrees with Blender's render (lens, sensor or shift)")


class PhotoWorkflow(ToolCase):
    def setUp(self):
        super().setUp()
        self.dir = tempfile.mkdtemp()

    def _photo(self, busy=False, spout_in_model=True, mark_spout=False):
        names = kettle(self)
        path = os.path.join(self.dir, "kettle.png")
        sil, target = photograph(names, path, busy=busy)
        spout_poly = None
        if mark_spout:
            sp = [n for n in names if "Spout" in n]
            right, up, back, pos = ph.cam_from_params(TRUTH, target)
            P = ph.sample_points([bpy.data.objects[n] for n in sp], 20000)
            h, w = sil.shape
            px, py, ok, _ = ph.project(P, right, up, back, pos, TRUTH[4], TRUTH[5:], w, h)
            spout_poly = [[float(px.min()), float(py.min())], [float(px.max()), float(py.min())],
                          [float(px.max()), float(py.max())], [float(px.min()), float(py.max())]]
        for n in names:
            self.ok("delete_object", object=n)
        kettle(self, spout=spout_in_model, prefix="")
        return path, sil, spout_poly

    def test_load_cuts_the_subject_out_of_a_plain_background(self):
        path, sil, _ = self._photo()
        r = self.ok("photo_load", filepath=path, name="Kettle")
        self.assertTrue(r["subject"]["extractable"])
        m, info, arr = ph.photo_mask(bpy.data.objects["Kettle"])
        self.assertGreater(float((m & sil).sum()) / float((m | sil).sum()), 0.97)
        self.assertTrue(os.path.isfile(r["preview"]))

    def test_colour_cut_on_a_busy_background(self):
        path, sil, _ = self._photo(busy=True)
        r = self.ok("photo_load", filepath=path, name="Kettle")
        m, info, arr = ph.photo_mask(bpy.data.objects["Kettle"])
        self.assertGreater(float((m & sil).sum()) / float((m | sil).sum()), 0.85, info)

    def test_traced_outline_overrides_the_cut(self):
        path, sil, _ = self._photo()
        self.ok("photo_load", filepath=path, name="Kettle")
        r = self.ok("photo_outline", photo="Kettle", outline_px=[[100, 100], [300, 100], [300, 300], [100, 300]])
        self.assertEqual(r["subject"]["method"], "outline")
        self.assertEqual(r["subject"]["bbox_px"], [100, 100, 300, 300])

    def test_camera_is_recovered_and_compare_names_the_short_spout(self):
        path, sil, poly = self._photo(mark_spout=True)
        self.ok("photo_load", filepath=path, name="Kettle")
        self.ok("photo_outline", photo="Kettle", parts={"spout": poly})
        r = self.ok("photo_match_camera", photo="Kettle")
        self.assertIn("spout", r["parts_used"])
        self.assertLess(ph._yaw_dist(r["pose"]["yaw"], TRUTH[0]), 15, r)
        self.assertLess(abs(r["pose"]["pitch"] - TRUTH[1]), 10, r)
        self.assertGreater(r["fit_iou"], 0.9)
        sp = bpy.data.objects["Spout"]                              # now make the model's spout too short
        lo, hi = core.world_bbox([sp])
        root = Vector(((lo.x + hi.x) / 2, hi.y, lo.z))            # where it meets the body
        sp.location = root + (sp.location - root) * 0.7
        sp.scale = (0.7, 0.7, 0.7)
        bpy.context.view_layer.update()
        c = self.ok("photo_compare", photo="Kettle")
        self.assertGreater(c["iou"], 0.85)
        self.assertTrue(os.path.isfile(c["ghost"]) and os.path.isfile(c["overlay"]))
        part = c["parts"][0]
        self.assertEqual(part["objects"], ["Spout"])
        self.assertGreater(part["scale"], 1.05, part)                # the photo's spout is bigger than the model's
        missing = [g for g in c["regions"] if g["kind"] == "reference_only"]
        self.assertTrue(missing and missing[0]["world"] is not None)
        s = self.ok("silhouette_compare", reference="Kettle", log=False)
        self.assertAlmostEqual(s["iou"], c["iou"], delta=0.01)
        lst = self.ok("reference_list")
        self.assertTrue(lst["photos"][0]["camera_solved"])

    def test_points_go_both_ways(self):
        path, sil, poly = self._photo(mark_spout=True)
        self.ok("photo_load", filepath=path, name="Kettle")
        self.ok("photo_outline", photo="Kettle", parts={"spout": poly})
        self.ok("photo_match_camera", photo="Kettle")
        lid_top = [0.0, 0.0, 0.22]
        r = self.ok("photo_point", photo="Kettle", world=[lid_top])
        px = r["points"][0]["px"]
        self.assertTrue(r["points"][0]["in_frame"])
        back = self.ok("photo_point", photo="Kettle", px=[px], onto="model")["points"][0]
        self.assertEqual(back["object"], "Lid")
        self.assertLess(math.dist(back["world"], lid_top), 0.03)
        g = self.ok("photo_point", photo="Kettle", px=[px], onto="symmetry")["points"][0]
        self.assertAlmostEqual(g["world"][0], 0.0, places=4)

    def test_compare_needs_a_solved_camera(self):
        path, sil, _ = self._photo()
        self.ok("photo_load", filepath=path, name="Kettle")
        self.fails("photo_compare", "CAMERA_NOT_SOLVED", photo="Kettle")
        self.fails("reference_calibrate", "PHOTO_NOT_DRAWING", reference="Kettle", target_length=0.2)

    def test_photo_colours_project_through_the_camera(self):
        path, sil, poly = self._photo(mark_spout=True)
        self.ok("photo_load", filepath=path, name="Kettle")
        self.ok("photo_outline", photo="Kettle", parts={"spout": poly})
        self.ok("photo_match_camera", photo="Kettle")
        self.ok("uv_unwrap", object="Body", method="smart_project")
        self.ok("texture_create", object="Body", name="BodyCol", width=256, height=256)
        r = self.ok("texture_project", object="Body", reference="Kettle")
        self.assertGreater(r["texels_projected"], 1000)
        arr = np.empty(256 * 256 * 4, dtype=np.float32)
        bpy.data.images["BodyCol"].pixels.foreach_get(arr)
        arr = arr.reshape(-1, 4)
        red = (arr[:, 0] > 0.3) & (arr[:, 0] > 2.0 * arr[:, 1])
        self.assertGreater(int(red.sum()), 1000, "the kettle's red did not land on the body")

    def test_block_out_gate_checks_photos(self):
        path, sil, poly = self._photo(mark_spout=True)
        self.ok("photo_load", filepath=path, name="Kettle")
        self.ok("build_stage", action="start", subject="kettle")
        self.ok("requirements", action="set", items=[
            {"text": "0.21 m wide", "check": {"type": "dimension", "axis": "x", "value": 0.21}},
            {"text": "red body"}, {"text": "spout, lid and handle"}])
        self.ok("build_stage", action="check")
        self.ok("build_stage", action="advance", notes="requirements cover size, colour and parts")
        r = self.ok("build_stage", action="check")
        rows = [c for c in r["checks"] if c["check"] == "matches Kettle"]
        self.assertTrue(rows and rows[0]["status"] == "fail" and "not solved" in rows[0]["detail"], r["checks"])
        self.ok("photo_outline", photo="Kettle", parts={"spout": poly})
        self.ok("photo_match_camera", photo="Kettle")
        r = self.ok("build_stage", action="check")
        rows = [c for c in r["checks"] if c["check"] == "matches Kettle"]
        self.assertEqual(rows[0]["status"], "pass", rows)


class Lines(ToolCase):
    def test_a_missing_groove_is_found_on_a_drawing(self):
        # the drawing: a box with a groove line across its front; the model: the plain box
        d = tempfile.mkdtemp()
        w, h = 400, 400
        img = np.ones((h, w, 4), dtype=np.float32)
        img[..., :3] = 0.95
        img[100:300, 100:300, :3] = 0.55
        img[195:203, 100:300, :3] = 0.15                   # the groove
        path = os.path.join(d, "front.png")
        eye.write_png(path, img)
        self.ok("reference_load", filepath=path, axis="front", height=1.0, center=[0, 0, 0.5])
        self.ok("create_primitive", type="cube", name="Box", location=[0, 0, 0.25], dimensions=[0.5, 0.5, 0.5])
        r = self.ok("line_compare", reference="Ref_front")
        self.assertTrue(r["missing"], r)
        top = r["missing"][0]
        self.assertEqual(top["runs"], "horizontal")
        self.assertEqual(top["object"], "Box")
        self.assertAlmostEqual(top["world"][2], 0.5, delta=0.05)
        self.assertLess(r["recall"], 0.6)

    def test_drawing_outline_can_be_traced(self):
        d = tempfile.mkdtemp()
        img = np.ones((200, 200, 4), dtype=np.float32)
        img[..., :3] = np.random.default_rng(1).random((200, 200, 3))     # noise: no automatic cut possible
        path = os.path.join(d, "noisy.png")
        eye.write_png(path, img)
        r = self.ok("reference_load", filepath=path, axis="front", outline_px=[[50, 50], [150, 50], [150, 150], [50, 150]])
        self.assertEqual(r["silhouette"]["bbox_px"], [50, 50, 150, 150])
        self.assertEqual(r["silhouette"]["method"], "outline")


class Fit(ToolCase):
    def test_fit_resizes_a_wrong_body_toward_the_photo(self):
        d = tempfile.mkdtemp()
        names = kettle(self)
        path = os.path.join(d, "kettle.png")
        sil, target = photograph(names, path)
        for n in names:
            self.ok("delete_object", object=n)
        kettle(self, prefix="")
        self.ok("subject_facts", action="set", width=0.2, depth=0.34, height=0.22)
        self.ok("photo_load", filepath=path, name="Kettle")
        self.ok("photo_match_camera", photo="Kettle")
        body = bpy.data.objects["Body"]
        body.scale = (0.8, 0.8, 0.8)                                  # the block-out's body is too small
        bpy.context.view_layer.update()
        before = self.ok("photo_compare", photo="Kettle", log=False, ghost=False)["iou"]
        r = self.ok("photo_fit", photo="Kettle", sweeps=2)
        self.assertTrue(r["applied"], r)
        after = self.ok("photo_compare", photo="Kettle", log=False, ghost=False)["iou"]
        self.assertGreater(after, before + 0.03, (before, after, r))
        grown = [c for c in r["changes"] if c["object"] == "Body"]
        self.assertTrue(grown and min(grown[0]["scale"]) > 1.05, r["changes"])


class ProductShotCut(ToolCase):
    def test_dark_lid_shadow_and_handle_opening(self):
        w, h = 500, 400
        yy, xx = np.mgrid[0:h, 0:w]
        wall = np.stack([0.86 - 0.12 * yy / h, 0.83 - 0.12 * yy / h, 0.78 - 0.1 * yy / h], -1)
        table = np.stack([0.55 + 0 * yy, 0.42 + 0 * yy, 0.3 + 0 * yy], -1)
        img = np.where((yy >= 290)[..., None], table, wall)
        shadow = np.exp(-(((xx - 250) / 110.0) ** 2 + ((yy - 300) / 10.0) ** 2))
        img = img * (1 - 0.45 * shadow[..., None])
        body = ((xx - 250) / 80.0) ** 2 + ((yy - 230) / 70.0) ** 2 < 1
        lid = (np.abs(xx - 250) < 40) & (yy > 140) & (yy < 168)
        ring = np.abs(np.hypot(xx - 345, yy - 210) - 38) < 8            # a handle loop with an opening
        truth = body | lid | ring
        img[body | ring] = (0.75, 0.12, 0.1)
        img[lid] = (0.14, 0.14, 0.15)
        img = img + np.random.default_rng(2).normal(0, 0.01, img.shape)
        path = os.path.join(tempfile.mkdtemp(), "shot.png")
        eye.write_png(path, np.concatenate([np.clip(img, 0, 1), np.ones((h, w, 1))], -1).astype(np.float32))
        m, info = ph.subject_mask(eye.read_png(path))
        self.assertEqual(info["method"], "background_model", info)
        self.assertGreater(float((m & truth).sum()) / float((m | truth).sum()), 0.93, info)
        self.assertGreater(float(m[lid].mean()), 0.9, "the dark lid was lost")
        self.assertFalse(bool(m[210, 345]), "the handle's opening was filled")
        self.assertLess(float(m[(shadow > 0.5) & ~truth].mean()), 0.1, "the shadow was cut out with the subject")
