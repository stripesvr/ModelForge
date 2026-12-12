"""Phase 11: the six weak spots from the 0.2.0 benchmark. Details cut as geometry, outlines traced from references,
retopology with baked detail, part-based skinning for blocky figures, soft texture edges, bake detail that shows,
and a render path that does not leave the subject in a black void."""
import math
import os

import bpy
import numpy as np
from mathutils import Vector

from helpers import ToolCase, ART
from modelforge import core, tools_eye as eye, tools_shape as shape, tools_texture as tex


def volume(name):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(bpy.data.objects[name].data)
    v = abs(bm.calc_volume(signed=True))
    bm.free()
    return v


class CutDetails(ToolCase):
    def test_recess_groove_and_hole_remove_the_expected_volume(self):
        self.cube("Body", 2.0)
        r = self.ok("cut_details", object="Body", view="front", shapes=[{"kind": "recess", "rect": [-0.5, 0.5, 0.5, 1.5], "depth": 0.1}])
        self.assertEqual(r["cuts_made"], 1)
        self.assertAlmostEqual(8.0 - volume("Body"), 0.1, places=4)
        lo = min((bpy.data.objects["Body"].matrix_world @ v.co).y for v in bpy.data.objects["Body"].data.vertices)
        self.assertAlmostEqual(lo, -1.0, places=5)                      # pressed into the -Y side, nothing sticks out
        r = self.ok("cut_details", object="Body", view="top", shapes=[{"kind": "hole", "circle": [0.6, 0.6, 0.2]}])
        self.assertTrue(r["shapes"][0]["cut"])
        self.assertAlmostEqual(8.0 - 0.1 - volume("Body"), math.pi * 0.04 * 2.0, delta=0.01)
        before = volume("Body")
        r = self.ok("cut_details", object="Body", view="right", shapes=[{"kind": "groove", "rect": [-0.6, 0.4, 0.6, 1.6], "depth": 0.05, "width": 0.04}])
        self.assertAlmostEqual(before - volume("Body"), 4 * 1.2 * 0.04 * 0.05, delta=0.002)
        self.assertClean("Body")

    def test_recess_follows_a_slope_and_takes_a_material(self):
        self.ok("create_profile_mesh", method="extrude", name="Wedge", view="right", depth=1.0, points=[[0, 0], [1, 0], [1, 1], [0.5, 1], [0, 0.4]])
        self.ok("material_create", name="Paint", base_color=[0.8, 0.1, 0.1, 1], assign_to=["Wedge"])
        self.ok("material_create", name="Glass", base_color=[0.05, 0.07, 0.1, 1])
        v0 = volume("Wedge")
        r = self.ok("cut_details", object="Wedge", view="front", shapes=[{"rect": [-0.3, 0.5, 0.3, 0.9], "depth": 0.03, "material": "Glass"}])
        self.assertTrue(r["shapes"][0]["cut"])
        self.assertAlmostEqual(v0 - volume("Wedge"), 0.6 * 0.4 * 0.03, delta=0.0015)     # depth along the view axis, on a sloped face
        o = bpy.data.objects["Wedge"]
        glass = [p for p in o.data.polygons if o.data.materials[p.material_index].name == "Glass"]
        self.assertTrue(glass)
        self.assertTrue(any(abs(p.normal.z) > 0.3 and abs(p.normal.y) > 0.3 for p in glass))   # the floor of the recess is sloped too

    def test_cuts_that_meet_each_other_never_leave_an_open_mesh(self):
        self.cube("Body", 2.0)
        g = {"kind": "groove", "depth": 0.03, "width": 0.03}
        self.ok("cut_details", object="Body", view="right", shapes=[dict(g, rect=[-0.8, 0.2, 0.8, 1.8])])
        self.ok("cut_details", object="Body", view="top", shapes=[dict(g, rect=[-0.8, -0.8, 0.8, 0.8])])
        r = self.ok("cut_details", object="Body", view="front", shapes=[dict(g, rect=[-0.8, 0.2, 0.8, 1.8]), dict(g, rect=[-1.0, 0.0, 1.0, 2.0])])
        v = self.ok("validate_mesh", object="Body")
        self.assertEqual(v["problems"]["non_manifold_edges"]["count"], 0, r)
        self.assertEqual(v["problems"]["boundary_edges"]["count"], 0, r)
        for row in r["shapes"]:
            self.assertTrue(row["cut"] or "note" in row)

    def test_a_shape_off_the_object_says_where_the_object_is(self):
        self.cube("Body", 2.0)
        r = self.fails("cut_details", "SHAPE_MISSES_OBJECT", object="Body", shapes=[{"rect": [5, 5, 6, 6]}])
        self.assertIn("-1", r["error"]["hint"])
        self.fails("cut_details", "BAD_ARGUMENT", object="Body", shapes=[{"kind": "recess"}])
        self.assertAlmostEqual(volume("Body"), 8.0, places=5)


class Trace(ToolCase):
    def ref(self):
        img = np.ones((200, 300, 4), dtype=np.float32)
        img[120:180, 30:270, :3] = 0.1                                  # a low slab
        img[60:120, 30:110, :3] = 0.1                                   # a cab on its left end
        yy, xx = np.mgrid[0:200, 0:300]
        img[(yy - 60) + (xx - 30) < 30, :3] = 1.0                        # sloped corner on the cab
        img[60:120, 30:110, :3] = np.where(((yy - 60) + (xx - 30) < 30)[60:120, 30:110, None], 1.0, 0.1)
        path = os.path.join(ART, "trace_ref.png")
        eye.write_png(path, img)
        self.ok("reference_load", filepath=path, axis="right")
        self.ok("reference_calibrate", reference="Ref_right", target_length=1.2, apply_to_all=False)
        return bpy.data.objects["Ref_right"]

    def test_outline_traced_from_a_reference_matches_its_silhouette(self):
        self.ref()
        r = self.ok("create_profile_mesh", method="extrude", reference="Ref_right", depth=0.4, name="Truck")
        self.assertEqual(r["view"], "right")
        self.assertLessEqual(len(r["points"]), 12, r["points"])           # corners, not one point per pixel
        self.assertGreaterEqual(len(r["points"]), 6)
        c = self.ok("silhouette_compare", reference="Ref_right", objects=["Truck"])
        self.assertGreater(c["iou"], 0.97, c)
        self.assertClean("Truck")

    def test_a_region_traces_one_part(self):
        ref = self.ref()
        right, up, d, center, ww, wh = eye.ref_geometry(ref)
        whole = self.ok("create_profile_mesh", method="extrude", reference="Ref_right", depth=0.4, name="Whole")
        top = max(p[1] for p in whole["points"])
        bottom = min(p[1] for p in whole["points"])
        mid = (top + bottom) / 2
        cab = self.ok("create_profile_mesh", method="extrude", reference="Ref_right", depth=0.3, name="Cab", region=[-10, mid, 10, 10])
        self.assertLess(cab["dimensions"][1], whole["dimensions"][1] * 0.5)
        self.assertAlmostEqual(min(p[1] for p in cab["points"]), mid, delta=0.02)
        self.fails("create_profile_mesh", "NOTHING_TO_TRACE", method="extrude", reference="Ref_right", region=[50, 50, 60, 60])


class Retopo(ToolCase):
    def sculpt(self):
        self.ok("blob_blockout", name="Blob", parts=[{"shape": "sphere", "center": [0, 0, 0.5], "size": [1.0, 0.8, 0.7]},
                                                      {"shape": "sphere", "center": [0.45, 0, 0.75], "size": 0.4}])
        for p in ([0, -0.4, 0.5], [0.2, -0.38, 0.6], [-0.2, -0.38, 0.6]):
            self.ok("sculpt_stroke", object="Blob", brush="draw", points=[p], radius=0.08, strength=1.0, engine="numpy")
        return bpy.data.objects["Blob"]

    def test_sculpt_becomes_a_light_mesh_with_its_detail_baked(self):
        o = self.sculpt()
        self.ok("material_create", name="Green", base_color=[0.2, 0.6, 0.2, 1], assign_to=["Blob"])
        tris0 = len(o.data.polygons) * 2
        lo0, hi0 = core.world_bbox([o])
        r = self.ok("retopologize", object="Blob", target_faces=800, texture_size=256)
        new = bpy.data.objects["Blob"]
        self.assertEqual(r["object"], "Blob")
        self.assertNotIn("Blob_High", bpy.data.objects)
        self.assertLess(r["triangles"], tris0 / 8)
        self.assertLess(r["triangles"], 2600)
        self.assertLess(r["surface_deviation"]["relative_max"], 0.03, r)
        lo1, hi1 = core.world_bbox([new])
        self.assertLess((hi1 - hi0).length + (lo1 - lo0).length, 0.05)
        self.assertEqual(set(r["maps"]), {"base_color", "normal"})
        n = tex.read(bpy.data.images[r["maps"]["normal"]])
        self.assertGreater(float(np.abs(n[..., :2] - 0.5).max()), 0.05)                 # the bumps arrived in the normal map
        c = tex.read(bpy.data.images[r["maps"]["base_color"]])
        tm = tex.texel_map(new, 256, 256)
        mean = c[tm["valid"]][:, :3].mean(axis=0)
        self.assertGreater(mean[1], mean[0] + 0.2, mean)                                  # still green
        self.assertTrue(self.ok("validate_mesh", object="Blob")["problems"]["non_manifold_edges"]["count"] == 0)

    def test_decimate_route_and_keeping_the_sculpt(self):
        self.sculpt()
        r = self.ok("retopologize", object="Blob", target_faces=600, method="decimate", bake_normal=False, keep_original=True)
        self.assertEqual(r["method"], "decimate")
        self.assertIn("Blob_High", bpy.data.objects)
        self.assertLess(r["triangles"], 1500)
        self.assertIsNone(r["maps"])
        self.fails("retopologize", "ALREADY_LOW", object="Blob", target_faces=5000)


class Parts(ToolCase):
    def figure(self):
        def box(n, d, l):
            self.ok("create_primitive", type="cube", name=n, dimensions=d, location=l)
        box("Torso", [0.30, 0.18, 0.30], [0, 0, 0.30])
        box("Head", [0.36, 0.32, 0.38], [0, 0, 0.60])
        for s, t in ((1, "L"), (-1, "R")):
            box("Leg" + t, [0.12, 0.14, 0.30], [s * 0.08, 0, 0])
            box("Arm" + t, [0.09, 0.10, 0.28], [s * 0.20, 0, 0.31])
            box("Shoe" + t, [0.13, 0.20, 0.06], [s * 0.08, -0.025, 0])
        for n in ("LegL", "LegR", "ArmL", "ArmR", "Torso"):
            self.ok("select_elements", object=n, by="all")
            self.ok("edit_subdivide", object=n, cuts=2)
        self.ok("join_objects", objects=["Torso", "Head", "LegL", "LegR", "ArmL", "ArmR", "ShoeL", "ShoeR"], name="Figure")
        B = [{"name": "Hips", "head": [0, 0, 0.30], "tail": [0, 0, 0.45]},
             {"name": "Spine", "head": [0, 0, 0.45], "tail": [0, 0, 0.60], "parent": "Hips", "connect": True},
             {"name": "Head", "head": [0, 0, 0.60], "tail": [0, 0, 0.98], "parent": "Spine", "connect": True}]
        for s, t in ((1, "L"), (-1, "R")):
            B += [{"name": "UpperArm." + t, "head": [s * 0.2, 0, 0.58], "tail": [s * 0.2, 0, 0.45], "parent": "Spine"},
                  {"name": "LowerArm." + t, "head": [s * 0.2, 0, 0.45], "tail": [s * 0.2, 0, 0.31], "parent": "UpperArm." + t, "connect": True},
                  {"name": "Thigh." + t, "head": [s * 0.08, 0, 0.30], "tail": [s * 0.08, 0, 0.16], "parent": "Hips"},
                  {"name": "Shin." + t, "head": [s * 0.08, 0, 0.16], "tail": [s * 0.08, 0, 0.01], "parent": "Thigh." + t, "connect": True}]
        self.ok("armature_create", name="Rig", bones=B)
        return bpy.data.objects["Figure"]

    def weights(self, o):
        names = {g.index: g.name for g in o.vertex_groups}
        return [{names[g.group]: g.weight for g in v.groups if g.weight > 1e-4} for v in o.data.vertices]

    def test_blocky_figure_is_bound_by_parts(self):
        o = self.figure()
        r = self.ok("armature_bind", object="Figure", armature="Rig")
        self.assertEqual(r["method"], "parts")
        self.assertEqual(r["unweighted_vertices"], 0)
        self.assertEqual(r["parts"], {"rigid": 3, "jointed": 5})         # head and shoes rigid; torso, legs and arms cross a joint
        w = self.weights(o)
        for v, ws in zip(o.data.vertices, w):
            p = o.matrix_world @ v.co
            self.assertAlmostEqual(sum(ws.values()), 1.0, places=4)
            if p.z > 0.62:
                self.assertEqual(set(ws), {"Head"}, (tuple(p), ws))       # the head is carried whole by the head bone
            if p.z < 0.09 and p.x > 0:
                self.assertEqual(set(ws), {"Shin.L"}, (tuple(p), ws))
            if 0.31 < p.z < 0.59 and abs(p.x) < 0.151:
                self.assertTrue(set(ws) <= {"Hips", "Spine"}, (tuple(p), ws))      # no arm or leg bone pulls on the torso

    def test_a_bent_leg_keeps_its_shape(self):
        o = self.figure()
        self.ok("armature_bind", object="Figure", armature="Rig")
        self.ok("pose_bone", armature="Rig", bone="Thigh.L", rotation_deg=[40, 0, 0])
        self.ok("pose_bone", armature="Rig", bone="Shin.L", rotation_deg=[-50, 0, 0])
        dg = bpy.context.evaluated_depsgraph_get()
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        try:
            rest = {e.key: (o.data.vertices[e.key[0]].co - o.data.vertices[e.key[1]].co).length for e in o.data.edges}
            worst = max(abs((me.vertices[a].co - me.vertices[b].co).length - L) / L for (a, b), L in rest.items())
        finally:
            ev.to_mesh_clear()
        self.assertLess(worst, 0.75, worst)                               # nothing collapses or stretches wildly at the knee

    def test_one_piece_mesh_still_gets_smooth_weights(self):
        self.ok("create_primitive", type="cylinder", name="Tube", dimensions=[0.2, 0.2, 1.0], location=[0, 0, 0], segments=16)
        self.ok("select_elements", object="Tube", by="all")
        self.ok("edit_subdivide", object="Tube", cuts=4)
        self.ok("armature_create", name="Rig", bones=[{"name": "A", "head": [0, 0, 0], "tail": [0, 0, 0.5]},
                                                      {"name": "B", "head": [0, 0, 0.5], "tail": [0, 0, 1.0], "parent": "A", "connect": True}])
        r = self.ok("armature_bind", object="Tube", armature="Rig")
        self.assertEqual(r["method"], "smooth")
        self.assertNotIn("parts", r)


class SoftEdges(ToolCase):
    def ball(self):
        self.ok("create_primitive", type="uv_sphere", name="Ball", dimensions=[1, 1, 1], location=[0, 0, 0], origin="center", segments=24, rings=12)
        self.ok("auto_uv", objects=["Ball"], texture_size=512)
        self.ok("pbr_create", object="Ball", name="BallSet", size=512, color=[1, 1, 1])
        return bpy.data.objects["Ball"]

    def steps(self, o, img_name):
        """Share of covered texels that are neither clearly one colour nor the other: an antialiased edge has some."""
        arr = tex.read(bpy.data.images[img_name])
        tm = tex.texel_map(o, 512, 512)
        v = arr[tm["valid"]][:, 0]
        return float(((v > 0.1) & (v < 0.9)).mean())

    def test_fill_edges_are_feathered_by_default_and_hard_on_request(self):
        o = self.ball()
        r = self.ok("texture_fill", object="Ball", color=[0, 0, 0], where="normal_direction", direction=[0, 0, 1], angle_deg=60)
        soft = self.steps(o, r["image"])
        self.assertGreater(soft, 0.02)
        self.ok("texture_fill", object="Ball", color=[1, 1, 1])
        self.ok("texture_fill", object="Ball", color=[0, 0, 0], where="box", box_min=[-1, -1, 0.1], box_max=[1, 1, 1], feather=0)
        hard = self.steps(o, r["image"])
        self.assertLess(hard, soft / 4)
        self.ok("texture_fill", object="Ball", color=[1, 1, 1])
        self.ok("texture_fill", object="Ball", color=[0, 0, 0], where="box", box_min=[-1, -1, 0.1], box_max=[1, 1, 1])
        self.assertGreater(self.steps(o, r["image"]), hard * 2 + 0.005)

    def test_a_hard_brush_still_fades_over_a_texel_or_two(self):
        o = self.ball()
        r = self.ok("texture_paint", object="Ball", color=[0, 0, 0], points=[[0, -0.5, 0]], radius=0.2, hardness=1.0)
        self.assertGreater(self.steps(o, r["image"]), 0.001)


class BakeDetail(ToolCase):
    def test_baked_grooves_darken_the_colour_and_are_reported(self):
        self.ok("create_primitive", type="plane", name="Low", dimensions=[1, 1, 0], location=[0, 0, 0])
        self.ok("create_primitive", type="plane", name="High", dimensions=[1, 1, 0], location=[0, 0, 0])
        self.ok("select_elements", object="High", by="all")
        self.ok("edit_subdivide", object="High", cuts=127)
        hi = bpy.data.objects["High"]
        for v in hi.data.vertices:                                       # three grooves along Y
            for gx in (-0.25, 0.0, 0.25):
                d = abs(v.co.x - gx)
                if d < 0.02:
                    v.co.z -= 0.012 * (1 - d / 0.02)
        hi.data.update()
        self.ok("auto_uv", objects=["Low"], texture_size=256)
        self.ok("pbr_create", object="Low", name="LowSet", size=256, color=[0.6, 0.4, 0.2])
        r = self.ok("texture_bake", object="Low", type="normal", high_poly=["High"], cage_extrusion=0.05, samples=1)
        self.assertGreater(r["detail"], 0.03)
        self.assertNotIn("warning", r)
        self.assertIn("base_color", r["cavity"]["darkened"])
        self.assertGreater(r["cavity"]["covered_fraction"], 0.01)
        self.assertLess(r["cavity"]["covered_fraction"], 0.35)           # the grooves, not the whole surface
        col = tex.read(bpy.data.images["LowSet_BaseColor"])[..., 0]
        tm = tex.texel_map(bpy.data.objects["Low"], 256, 256)
        x = tm["pos"][..., 0]
        groove = tm["valid"] & (np.abs(x) < 0.008)
        flat = tm["valid"] & (np.abs(x - 0.12) < 0.03)
        self.assertLess(col[groove].mean(), col[flat].mean() * 0.8)
        self.assertAlmostEqual(float(col[flat].mean()), 0.6, delta=0.03)

    def test_a_flat_bake_warns_and_leaves_colour_alone(self):
        self.ok("create_primitive", type="plane", name="Low", dimensions=[1, 1, 0], location=[0, 0, 0])
        self.ok("create_primitive", type="plane", name="High", dimensions=[1, 1, 0], location=[0, 0, 0])
        self.ok("auto_uv", objects=["Low"], texture_size=128)
        self.ok("pbr_create", object="Low", name="LowSet", size=128, color=[0.6, 0.4, 0.2])
        r = self.ok("texture_bake", object="Low", type="normal", high_poly=["High"], samples=1)
        self.assertIn("flat", r["warning"])
        self.assertNotIn("cavity", r)


class Background(ToolCase):
    def scene(self):
        self.cube("Box", 1.0)
        self.ok("material_create", name="Red", base_color=[0.8, 0.1, 0.1, 1], assign_to=["Box"])
        self.ok("lighting_preset", preset="three_point", world_color=[0, 0, 0])
        self.ok("camera_create", view="three_quarter", objects=["Box"], lens=28)
        self.ok("render_settings", engine="eevee", resolution=[200, 150], samples=8)

    def test_black_void_is_replaced_by_grey_and_reported(self):
        self.scene()
        path = os.path.join(ART, "bg_fixed.png")
        r = self.ok("render_final", filepath=path)
        self.assertIn("background_changed", r["picture"])
        self.assertLess(r["picture"]["black_fraction"], 0.05)
        corner = eye.read_png(path)[2, 2, :3]
        self.assertGreater(float(corner.min()), 0.3)

    def test_black_world_is_kept_when_asked(self):
        self.scene()
        r = self.ok("render_final", filepath=os.path.join(ART, "bg_kept.png"), auto_background=False)
        self.assertNotIn("background_changed", r["picture"])
        self.assertGreater(r["picture"]["black_fraction"], 0.3)
        self.assertTrue(r["picture"]["warnings"])
