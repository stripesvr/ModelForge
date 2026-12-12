"""Phase 12: modelling from references the way artists do. The subject box ignores glow and specks, real dimensions are
recorded and checked, flat extrusions get a cross-section, detail waits for a matched block-out, check renders show
relief head-on, and fine repeating detail goes into the normal map."""
import math
import os

import bpy
import numpy as np

from helpers import ToolCase, ART
from modelforge import core, tools_eye as eye, tools_pbr as pbr, tools_texture as tex


def picture(name, boxes, size=(200, 300), fg=0.6, bg=0.05):
    """A light subject on a dark background; boxes are (x0, y0, x1, y1, value)."""
    h, w = size
    img = np.zeros((h, w, 4), dtype=np.float32)
    img[..., :3] = bg
    img[..., 3] = 1
    for x0, y0, x1, y1, val in boxes:
        img[y0:y1, x0:x1, :3] = val
    path = os.path.join(ART, name)
    eye.write_png(path, img)
    return path


def volume(name):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(bpy.data.objects[name].data)
    v = abs(bm.calc_volume(signed=True))
    bm.free()
    return v


class SubjectBox(ToolCase):
    def test_specks_and_glow_do_not_stretch_the_subject(self):
        # subject 200x100 px, plus a small bright speck far to the right (glow, a watermark)
        path = picture("speck.png", [(40, 50, 240, 150, 0.6), (285, 180, 295, 190, 0.6)])
        r = self.ok("reference_load", filepath=path, axis="right")
        self.assertEqual(r["silhouette"]["bbox_px"], [40, 50, 240, 150])
        self.assertAlmostEqual(r["silhouette"]["aspect"], 2.0, places=3)
        self.assertGreater(r["silhouette"]["stray_fraction"], 0)
        c = self.ok("reference_calibrate", reference="Ref_right", target_length=0.2, measure_axis="horizontal")
        self.assertAlmostEqual(c["meters_per_pixel"], 0.001, places=7)
        self.assertAlmostEqual(c["silhouette_world"]["width"], 0.2, places=5)
        mask, info = eye.ref_mask(bpy.data.objects["Ref_right"])
        self.assertFalse(mask[185, 290])                                  # the speck is not part of the silhouette

    def test_a_thin_separate_part_stays_in_the_subject(self):
        # a truck body with an exhaust stack drawn beside it, not touching: 2.5 % of the body's area, but part of the subject
        path = picture("stack.png", [(40, 90, 240, 190, 0.6), (100, 20, 110, 70, 0.6)])
        r = self.ok("reference_load", filepath=path, axis="right")
        self.assertEqual(r["silhouette"]["bbox_px"], [40, 20, 240, 190])
        self.assertEqual(r["silhouette"]["parts"], 2)
        self.assertEqual(r["silhouette"]["stray_fraction"], 0)

    def test_a_model_in_two_parts_is_one_subject(self):
        path = picture("two.png", [(40, 50, 140, 150, 0.6), (160, 50, 260, 150, 0.6)])
        r = self.ok("reference_load", filepath=path, axis="front")
        self.assertEqual(r["silhouette"]["bbox_px"], [40, 50, 260, 150])
        self.assertEqual(r["silhouette"]["parts"], 2)

    def test_subject_px_overrides_the_box(self):
        path = picture("caption.png", [(40, 50, 240, 150, 0.6), (40, 170, 240, 195, 0.6)])      # a caption bar under the subject
        r = self.ok("reference_load", filepath=path, axis="right")
        self.assertEqual(r["silhouette"]["bbox_px"][3], 195)
        c = self.ok("reference_calibrate", reference="Ref_right", target_length=0.1, subject_px=[30, 40, 250, 160])
        self.assertEqual(c["subject_px"], [40, 50, 240, 150])
        self.assertAlmostEqual(c["meters_per_pixel"], 0.001, places=7)
        self.fails("reference_calibrate", "BAD_ARGUMENT", reference="Ref_right", subject_px=[10, 10, 10, 50])


class Facts(ToolCase):
    def test_unknown_and_guessed_dimensions_are_reported(self):
        path = picture("side.png", [(40, 50, 240, 150, 0.6)])
        self.ok("reference_load", filepath=path, axis="right")
        r = self.ok("subject_facts")
        self.assertEqual(r["unknown"], ["width", "depth", "height"])
        self.assertEqual(r["not_shown_in_any_picture"], ["width"])
        r = self.ok("subject_facts", action="set", name="Block", depth=0.2, height=0.1, width=0.03, guessed=["width"], source="test")
        self.assertEqual(r["unknown"], [])
        self.assertEqual(r["guessed"], ["width"])
        self.assertTrue(any("guess" in t for t in r["todo"]))
        self.assertAlmostEqual(r["pictures"][0]["mismatch"], 0.0, places=3)
        self.assertNotIn("warning", r["pictures"][0])
        r = self.ok("subject_facts", action="set", width=0.03)                # looked up now: no longer a guess
        self.assertEqual(r["guessed"], [])

    def test_wrong_variant_is_caught_by_the_picture(self):
        path = picture("side2.png", [(40, 50, 240, 150, 0.6)])               # 2:1
        self.ok("reference_load", filepath=path, axis="right")
        r = self.ok("subject_facts", action="set", depth=0.26, height=0.1)   # 2.6:1
        self.assertIn("warning", r["pictures"][0])
        self.assertGreater(r["pictures"][0]["mismatch"], 0.06)

    def test_check_measures_the_model(self):
        self.ok("subject_facts", action="set", width=0.03, depth=0.2, height=0.1)
        self.ok("create_primitive", type="cube", name="B", dimensions=[0.03, 0.2, 0.1])
        r = self.ok("subject_facts", action="check")
        self.assertTrue(r["model_matches"])
        self.ok("set_transform", object="B", scale=[2, 1, 1])
        r = self.ok("subject_facts", action="check")
        self.assertFalse(r["model_matches"])
        row = [x for x in r["model_check"] if x["dimension"] == "width"][0]
        self.assertAlmostEqual(row["error"], 1.0, places=3)
        self.fails("subject_facts", "BAD_ARGUMENT", action="set", guessed=["length"])


class Section(ToolCase):
    def slab(self, name="Slab"):
        return self.ok("create_profile_mesh", method="extrude", view="right", name=name, depth=0.03,
                       points=[[0, 0], [0.2, 0], [0.2, 0.1], [0, 0.1]])

    def test_round_all_sides_makes_an_oval_section(self):
        self.slab()
        v0 = volume("Slab")
        r = self.ok("shape_section", object="Slab", shape="round", width=0.012, segments=6)
        self.assertEqual(r["thickness_axis"], "x")
        self.assertEqual(r["open_edges"], 0)
        self.assertEqual(r["edges_shaped"], 8)
        # eight quarter-round fillets of radius r remove 2 * perimeter * r^2 * (1 - pi/4), a little less at the corners
        want = 2 * 0.6 * 0.012 ** 2 * (1 - math.pi / 4)
        self.assertAlmostEqual(v0 - volume("Slab"), want, delta=want * 0.2)
        self.assertEqual([round(d, 4) for d in r["dimensions"]], [0.03, 0.2, 0.1])       # the outline is unchanged
        self.assertClean("Slab")

    def test_chamfer_only_the_top(self):
        self.slab()
        v0 = volume("Slab")
        r = self.ok("shape_section", object="Slab", shape="chamfer", width=0.005, sides=["top"])
        self.assertEqual(r["edges_shaped"], 2)
        self.assertAlmostEqual(v0 - volume("Slab"), 2 * 0.2 * 0.005 ** 2 / 2, delta=1e-7)
        o = bpy.data.objects["Slab"]
        top = [v.co for v in o.data.vertices if abs((o.matrix_world @ v.co).z - 0.1) < 1e-6]
        self.assertAlmostEqual(max(abs((o.matrix_world @ c).x) for c in top), 0.01, places=5)   # top face narrowed to 20 mm
        bottom = [v.co for v in o.data.vertices if abs((o.matrix_world @ v.co).z) < 1e-6]
        self.assertAlmostEqual(max(abs((o.matrix_world @ c).x) for c in bottom), 0.015, places=5)

    def test_box_limits_and_taper(self):
        self.slab()
        r = self.ok("shape_section", object="Slab", shape="chamfer", width=0.004, box_min=[-1, -1, 0.09], box_max=[1, 0.1, 1])
        self.assertEqual(r["edges_shaped"], 2)                                            # only the top rim lies in the box
        self.slab("T")
        r = self.ok("shape_section", object="T", sides=["top"], width=0.002, taper_axis="y", taper_start=1.0, taper_end=0.5)
        self.assertTrue(r["tapered"])
        o = bpy.data.objects["T"]
        far = max(abs((o.matrix_world @ v.co).x) for v in o.data.vertices if (o.matrix_world @ v.co).y > 0.199)
        near = max(abs((o.matrix_world @ v.co).x) for v in o.data.vertices if (o.matrix_world @ v.co).y < 0.001)
        self.assertAlmostEqual(far, 0.0075, places=5)
        self.assertAlmostEqual(near, 0.015, places=5)

    def test_width_too_large_for_a_thin_bar_is_reduced_not_folded(self):
        # a trigger guard: a bent bar about 3 mm wide. Rounding it by 3 mm pushes its flat faces through themselves.
        px = [(113, 51), (114, 65), (122, 85), (129, 90), (171, 90), (188, 81), (188, 76), (184, 77), (170, 86), (131, 86),
              (126, 82), (119, 64), (119, 51)]
        self.ok("create_profile_mesh", method="extrude", view="right", name="Guard", depth=0.013,
                points=[[(x - 155) * 0.0008, (169 - y) * 0.0008] for x, y in px])
        v0 = volume("Guard")
        r = self.ok("shape_section", object="Guard", shape="round", width=0.003, segments=3)
        self.assertIn("fold", r["warning"])
        self.assertLess(r["width"], 0.002)
        self.assertEqual(r["width_asked"], 0.003)
        self.assertLess(volume("Guard"), v0)
        self.assertGreater(volume("Guard"), v0 * 0.7)
        self.assertClean("Guard")
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(bpy.data.objects["Guard"].data)
        cap = max(bm.faces, key=lambda f: len(f.verts))
        tris = sum(((lt[1].vert.co - lt[0].vert.co).cross(lt[2].vert.co - lt[0].vert.co)).length / 2
                   for lt in bm.calc_loop_triangles() if lt[0].face == cap)
        self.assertAlmostEqual(tris, cap.calc_area(), delta=cap.calc_area() * 0.01)      # the flat face does not cross itself
        bm.free()

    def test_auto_axis_follows_the_extrusion_not_the_thinnest_side(self):
        self.ok("create_profile_mesh", method="extrude", view="right", name="Bar", depth=0.03, points=[[0, 0], [0.2, 0], [0.2, 0.02], [0, 0.02]])
        r = self.ok("shape_section", object="Bar", shape="chamfer", width=0.004, sides=["top"])       # 20 mm tall, 30 mm thick
        self.assertEqual(r["thickness_axis"], "x")
        self.assertEqual(r["edges_shaped"], 2)

    def test_errors(self):
        self.ok("create_primitive", type="uv_sphere", name="Ball", dimensions=[1, 1, 1])
        self.fails("shape_section", "NO_RIM_EDGES", object="Ball")
        self.slab()
        self.fails("shape_section", "BAD_ARGUMENT", object="Slab", sides=["left"])
        self.fails("shape_section", "BAD_ARGUMENT", object="Slab", taper_axis="x")


class Gate(ToolCase):
    def setup_ref(self):
        path = picture("gate.png", [(50, 50, 250, 150, 0.6)])
        self.ok("reference_load", filepath=path, axis="right")
        self.ok("reference_calibrate", reference="Ref_right", target_length=0.2, measure_axis="horizontal")

    def test_detail_waits_for_a_matched_blockout(self):
        self.setup_ref()
        self.ok("create_profile_mesh", method="extrude", view="right", name="Part", depth=0.03, points=[[-0.1, 0], [0.0, 0], [0.0, 0.1], [-0.1, 0.1]])
        cut = dict(object="Part", view="right", shapes=[{"rect": [-0.08, 0.02, -0.02, 0.08], "depth": 0.002}])
        self.fails("cut_details", "BLOCKOUT_NOT_CHECKED", **cut)
        self.fails("surface_pattern", "BLOCKOUT_NOT_CHECKED", object="Part", view="right", pitch=0.004)
        c = self.ok("silhouette_compare", reference="Ref_right", objects=["Part"])
        self.assertLess(c["iou"], 0.6)                                                    # only half the subject is built
        self.fails("cut_details", "BLOCKOUT_NOT_MATCHED", **cut)
        self.ok("cut_details", skip_blockout_check=True, **cut)                           # the caller can overrule it
        self.ok("create_profile_mesh", method="extrude", view="right", name="Rest", depth=0.03, points=[[0, 0], [0.1, 0], [0.1, 0.1], [0, 0.1]])
        c = self.ok("silhouette_compare", reference="Ref_right", objects=["Part", "Rest"])
        self.assertGreater(c["iou"], 0.95)
        self.ok("cut_details", object="Rest", view="right", shapes=[{"rect": [0.02, 0.02, 0.08, 0.08], "depth": 0.002}])

    def test_no_reference_no_gate(self):
        self.cube("Body", 2.0)
        self.ok("cut_details", object="Body", view="front", shapes=[{"rect": [-0.5, 0.5, 0.5, 1.5], "depth": 0.1}])


class ClayRelief(ToolCase):
    def test_a_shallow_cut_shows_when_viewed_head_on(self):
        self.ok("create_primitive", type="cube", name="Plate", dimensions=[0.2, 0.02, 0.2])
        plain = os.path.join(ART, "relief_plain.png")
        self.ok("render_view", filepath=plain, view="front", mode="clay", resolution=400)
        self.ok("cut_details", object="Plate", view="front", shapes=[{"rect": [-0.05, 0.05, 0.05, 0.15], "depth": 0.002}])
        cutp = os.path.join(ART, "relief_cut.png")
        self.ok("render_view", filepath=cutp, view="front", mode="clay", resolution=400)
        a, b = eye.read_png(plain)[..., :3], eye.read_png(cutp)[..., :3]
        diff = np.abs(a - b).max(axis=2)
        self.assertGreater(float((diff > 0.06).mean()), 0.002)                             # the recess edge is visible


class Pattern(ToolCase):
    def plate(self):
        self.ok("create_primitive", type="cube", name="Grip", dimensions=[0.03, 0.06, 0.1])
        self.ok("material_create", name="Poly", base_color=[0.2, 0.2, 0.22, 1], roughness=0.6, assign_to=["Grip"])

    def test_checkering_goes_into_the_normal_map_not_the_mesh(self):
        self.plate()
        faces = len(bpy.data.objects["Grip"].data.polygons)
        r = self.ok("surface_pattern", object="Grip", view="right", pattern="diamond", pitch=0.003, depth=0.0006, angle_deg=45,
                    rect=[-0.02, 0.02, 0.02, 0.08], size=1024)
        self.assertEqual(len(bpy.data.objects["Grip"].data.polygons), faces)              # geometry untouched
        self.assertTrue(r["made_uvs"] and r["made_pbr_set"])
        self.assertGreater(r["texels_per_pitch"], 6)
        mat = bpy.data.objects["Grip"].data.materials[0]
        s = pbr.pbr_set(mat)
        o = bpy.data.objects["Grip"]
        tm = tex.texel_map(o, 1024, 1024)
        nrm = tex.read(s["normal"])[..., :3] * 2 - 1
        pos = tm["pos"]
        on_side = tm["valid"] & (tm["nrm"][..., 0] > 0.9)
        inside = on_side & (np.abs(pos[..., 1]) < 0.017) & (pos[..., 2] > 0.023) & (pos[..., 2] < 0.077)
        outside = on_side & ((pos[..., 2] < 0.012) | (pos[..., 2] > 0.088))
        other = tm["valid"] & (tm["nrm"][..., 0] < -0.9)                                    # the far side stays plain
        tilt = np.sqrt(nrm[..., 0] ** 2 + nrm[..., 1] ** 2)
        self.assertGreater(float(tilt[inside].mean()), 0.2)
        self.assertLess(float(tilt[outside].mean()), 0.02)
        self.assertLess(float(tilt[other].mean()), 0.02)
        # real slope: a pyramid of depth d over half a pitch
        self.assertAlmostEqual(r["steepest_slope_deg"], math.degrees(math.atan(0.0006 * 2 / 0.003)), delta=0.5)
        col = tex.read(s["base_color"])[..., :3]
        self.assertLess(float(col[inside].mean()), float(col[outside].mean()))             # valleys darken the colour

    def test_too_fine_for_the_texture_warns_and_misses_report(self):
        self.plate()
        r = self.ok("surface_pattern", object="Grip", view="right", pattern="dots", pitch=0.0003, size=512)
        self.assertIn("texels per repeat", r["warning"])
        self.fails("surface_pattern", "PATTERN_MISSES_OBJECT", object="Grip", view="right", pitch=0.003, rect=[5, 5, 6, 6])

    def test_many_small_cuts_point_to_surface_pattern(self):
        self.cube("Body", 2.0)
        r = self.ok("cut_details", object="Body", view="front",
                    shapes=[{"rect": [-0.9 + 0.2 * i, 0.5, -0.8 + 0.2 * i, 1.5], "depth": 0.02} for i in range(8)])
        self.assertIn("surface_pattern", r["advice"])
