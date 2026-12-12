"""Phase 16 (0.8.0): staged building with gates, and the checks and shaping tools Blender does not have."""
import math
import os

import bpy
from mathutils import Vector

from helpers import ToolCase
from modelforge import core


class Case(ToolCase):
    def setUp(self):
        super().setUp()
        sc = bpy.context.scene
        for k in ("mf_requirements", "mf_stage"):
            if k in sc:
                del sc[k]
        sc.camera = None


class Symmetry(Case):
    def test_reports_drift_and_snaps_it_back(self):
        self.ok("create_primitive", type="uv_sphere", name="Ball", dimensions=[1, 1, 1])
        r = self.ok("symmetry_check")
        self.assertTrue(r["symmetric"], r)
        me = bpy.data.objects["Ball"].data
        v = max(me.vertices, key=lambda v: v.co.x)
        v.co.x += 0.15
        me.update()
        r = self.ok("symmetry_check")
        self.assertGreater(r["max_deviation"], 0.05)
        self.assertTrue(r["worst"])
        self.assertGreater(abs(r["worst"][0]["at"][0]), 0.45)
        r2 = self.ok("symmetry_check", fix="snap", tolerance=0.06)
        self.assertTrue(r2["fixed"])
        self.assertLess(self.ok("symmetry_check")["max_deviation"], r["max_deviation"] * 0.6)

    def test_mirrored_pair_of_objects_counts_as_symmetric(self):
        self.ok("create_primitive", type="cube", name="L", dimensions=[0.2, 0.2, 0.2], location=[-0.5, 0, 0])
        self.ok("create_primitive", type="cube", name="R", dimensions=[0.2, 0.2, 0.2], location=[0.5, 0, 0])
        self.assertTrue(self.ok("symmetry_check", plane="world")["symmetric"])
        self.ok("set_transform", object="R", location=[0.5, 0.3, 0])
        self.assertFalse(self.ok("symmetry_check", plane="world")["symmetric"])


class Scan(Case):
    def test_z_fighting_and_smeared_hard_edges(self):
        self.ok("create_primitive", type="plane", name="A", dimensions=[1, 1, 0])
        self.ok("create_primitive", type="plane", name="B", dimensions=[0.6, 0.6, 0], location=[0.1, 0, 0])
        r = self.ok("surface_scan")
        self.assertTrue(any("z-fight" in i["problem"] for i in r["issues"]), r["issues"])
        self.assertEqual(r["issues"][0]["severity"], "high")
        for n in ("A", "B"):
            bpy.data.objects.remove(bpy.data.objects[n])
        self.ok("create_primitive", type="cube", name="Box", dimensions=[0.4, 0.4, 0.4])
        self.ok("shade", object="Box", mode="smooth")
        r = self.ok("surface_scan")
        smear = [i for i in r["issues"] if "smooth shaded" in i["problem"]]
        self.assertTrue(smear, r)
        self.assertTrue(smear[0]["where"])
        self.ok("shade", object="Box", mode="auto")
        self.assertFalse([i for i in self.ok("surface_scan")["issues"] if "smooth shaded" in i["problem"]])

    def test_a_finished_kit_part_scans_clean(self):
        self.ok("create_housing", name="Radio", size=[0.3, 0.12, 0.17], feet=False)
        r = self.ok("surface_scan", objects=["Radio"])
        self.assertFalse([i for i in r["issues"] if i["severity"] in ("high", "medium")], r["issues"])


class Edges(Case):
    def test_box_is_hard_surface_and_gets_weighted_bevel(self):
        self.ok("create_primitive", type="cube", name="Box", dimensions=[0.5, 0.3, 0.2])
        r = self.ok("edge_analysis", object="Box")
        self.assertIn("hard surface", r["kind"])
        self.assertEqual(r["hard_edges"], 12)
        self.assertTrue(20 <= r["suggested_angle_deg"] <= 80)
        r = self.ok("edge_analysis", object="Box", mark="bevel_weight", add_modifiers=True)
        me = bpy.data.objects["Box"].data
        w = [d.value for d in me.attributes["bevel_weight_edge"].data]
        self.assertEqual(sum(1 for x in w if x > 0.99), 12)
        bev = bpy.data.objects["Box"].modifiers["MF_Bevel"]
        self.assertEqual(bev.limit_method, "WEIGHT")

    def test_sphere_is_organic_with_no_hard_edges(self):
        self.ok("create_primitive", type="uv_sphere", name="S", dimensions=[1, 1, 1], segments=48, rings=24)
        r = self.ok("edge_analysis", object="S")
        self.assertIn("organic", r["kind"])
        self.assertEqual(r["hard_edges"], 0)

    def test_crease_keeps_corners_under_subdivision(self):
        self.ok("create_primitive", type="cube", name="C", dimensions=[1, 1, 1])
        self.ok("edge_analysis", object="C", mark="crease", add_modifiers=True)
        o = bpy.data.objects["C"]
        self.assertIn("SUBSURF", [m.type for m in o.modifiers])
        core.view_layer().update()
        # creased corners keep the box nearly full size; an uncreased subdivided cube shrinks to about 0.8
        lo, hi = core.world_bbox([o])
        self.assertGreater(hi.x - lo.x, 0.97)


class Shaping(Case):
    def test_taper_and_bend(self):
        self.ok("create_primitive", type="cylinder", name="Horn", dimensions=[0.2, 0.2, 1.0], segments=24)
        r = self.ok("shape_along_axis", object="Horn", axis="z", preset="taper", amount=0.5)
        self.assertGreater(r["loops_added"], 0)
        me = bpy.data.objects["Horn"].data
        top = [v.co for v in me.vertices if v.co.z > 0.99]
        bot = [v.co for v in me.vertices if v.co.z < 0.01]
        self.assertAlmostEqual(max(v.x for v in top), 0.05, places=3)
        self.assertAlmostEqual(max(v.x for v in bot), 0.1, places=3)
        self.ok("shape_along_axis", object="Horn", axis="z", bend_deg=90, bend_toward="+y")
        d = bpy.data.objects["Horn"].dimensions
        self.assertGreater(d.y, 0.5)
        self.assertLess(d.z, 0.8)
        me = bpy.data.objects["Horn"].data
        self.assertAlmostEqual(min(v.co.z for v in me.vertices), 0.0, places=3)

    def test_bulge_profile_points(self):
        self.ok("create_primitive", type="cylinder", name="Barrel", dimensions=[0.5, 0.5, 0.8], segments=24)
        r = self.ok("shape_along_axis", object="Barrel", profile=[[0, 1], [0.5, 1.25], [1, 1]])
        self.assertAlmostEqual(r["dimensions"][0], 0.625, places=2)
        self.assertAlmostEqual(r["dimensions"][2], 0.8, places=4)


class Scatter(Case):
    def test_scatter_on_ground_with_spacing_and_variation(self):
        self.ok("create_primitive", type="plane", name="Ground", dimensions=[4, 4, 0])
        self.ok("create_primitive", type="cube", name="Rock", dimensions=[0.2, 0.2, 0.1], location=[0, 0, 2])
        self.ok("material_create", name="RockMat", base_color=[0.4, 0.38, 0.35], assign_to=["Rock"])
        r = self.ok("scatter_on_surface", target="Ground", sources=["Rock"], count=30, min_distance=0.3, vary_color=0.2, tilt_deg=10)
        self.assertEqual(r["placed"], 30)
        obs = [bpy.data.objects[n] for n in bpy.data.collections[r["collection"]].objects.keys()]
        self.assertEqual(len(obs), 30)
        pts = [o.matrix_world.translation for o in obs]
        for p in pts:
            self.assertLessEqual(abs(p.x), 2.0001)
            self.assertLessEqual(abs(p.y), 2.0001)
        dmin = min((p - q).length for i, p in enumerate(pts) for q in pts[i + 1:])
        self.assertGreaterEqual(dmin, 0.29)
        core.view_layer().update()
        lo, hi = core.world_bbox(obs)
        self.assertLess(abs(lo.z), 0.03)
        self.assertTrue(all(o.data == bpy.data.objects["Rock"].data for o in obs))
        mats = {o.material_slots[0].material.name for o in obs}
        self.assertGreater(len(mats), 1)
        rep = self.ok("repetition_check")
        self.assertEqual(rep["stamped_groups"], 0, rep)

    def test_facing_filter_keeps_to_the_sunny_side(self):
        self.ok("create_primitive", type="uv_sphere", name="Boulder", dimensions=[2, 2, 2])
        self.ok("create_primitive", type="cube", name="Moss", dimensions=[0.05, 0.05, 0.02], location=[5, 0, 0])
        r = self.ok("scatter_on_surface", target="Boulder", sources=["Moss"], count=40, facing=[0, 0, 1], facing_angle_deg=40, align_to_normal=1)
        obs = bpy.data.collections[r["collection"]].objects
        self.assertTrue(all(o.matrix_world.translation.z > 0.6 for o in obs))


class Repetition(Case):
    def test_stamped_copies_are_found_and_varied(self):
        self.ok("create_primitive", type="cone", name="Tree", dimensions=[0.5, 0.5, 1.0])
        for i in range(5):
            self.ok("duplicate_object", object="Tree", linked=True, offset=[i + 1.0, 0, 0])
        r = self.ok("repetition_check")
        self.assertEqual(r["stamped_groups"], 1, r)
        self.ok("repetition_check", fix="vary")
        self.assertEqual(self.ok("repetition_check")["stamped_groups"], 0)


class Stages(Case):
    def test_staged_build_gates_and_form_lock(self):
        r = self.ok("build_stage", action="start", subject="a retro radio 30 cm wide", kind="hard_surface")
        self.assertEqual(r["stage"], "plan")
        self.assertEqual([s["stage"] for s in r["stages"]], ["plan", "blockout", "forms", "details", "surface", "finish"])
        c = self.ok("build_stage", action="check")
        self.assertFalse(c["passed"])
        self.fails("build_stage", "GATE_FAILED", action="advance", notes="trying to skip the plan")
        self.ok("requirements", action="set", items=[
            {"text": "30 cm wide", "check": {"type": "dimension", "axis": "x", "value": 0.3}},
            {"text": "red body"}, {"text": "a dial on the front"}])
        self.assertTrue(self.ok("build_stage", action="check")["passed"])
        self.fails("build_stage", "NO_NOTES", action="advance")
        self.assertEqual(self.ok("build_stage", action="advance", notes="requirements cover size, colour and parts")["stage"], "blockout")
        # blockout
        self.ok("create_primitive", type="cube", name="Body", dimensions=[0.3, 0.12, 0.17])
        c = self.ok("build_stage", action="check")
        self.assertTrue(c["passed"], c["checks"])
        self.assertTrue(os.path.isfile(c["image"]))
        self.fails("build_stage", "NOT_LOOKED", action="advance", notes="looks like a box radio")
        self.ok("set_transform", object="Body", location=[0, 0, 0.001])
        self.fails("build_stage", "CHANGED_SINCE_CHECK", action="advance", looked=True, notes="looks like a box radio")
        self.ok("set_transform", object="Body", location=[0, 0, 0])
        self.ok("build_stage", action="check")
        r = self.ok("build_stage", action="advance", looked=True, notes="front and side read as a box radio at the right size")
        self.assertEqual(r["stage"], "forms")
        # a later stage's tool says so
        b = self.ok("bevel_hard_edges", objects=["Body"])
        self.assertIn("forms", b.get("stage_note", ""))
        self.ok("build_stage", action="check")
        self.ok("build_stage", action="advance", looked=True, notes="bevels in early, form unchanged and symmetric")
        # the approved form is locked: a big change fails the details gate
        self.ok("set_transform", object="Body", scale=[1.0, 1.0, 1.6])
        c = self.ok("build_stage", action="check")
        lock = next(x for x in c["checks"] if x["check"].startswith("form kept"))
        self.assertEqual(lock["status"], "fail", c["checks"])
        self.assertFalse(c["passed"])
        back = self.ok("build_stage", action="back", stage="blockout", notes="the body should be taller after all")
        self.assertEqual(back["stage"], "blockout")
        st = self.ok("build_stage", action="status")
        self.assertEqual(st["stage"], "blockout")
        self.assertIn("details", st["remaining"])
