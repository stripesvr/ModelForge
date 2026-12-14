"""Phase 21 (0.14.0): bodies. Figures against the head-unit rail, animals against their species, extreme poses, gaits
read off the animation, facial shapes against ARKit, and the rigged, walking creature kit."""
import os

import bpy
import numpy as np

import helpers
from helpers import ToolCase
from modelforge import core
from modelforge import realworld as rw


def problems(r):
    return " | ".join(i["problem"] for i in r["issues"])


def severe(r):
    return [i for i in r["issues"] if i["severity"] in ("high", "medium")]


class Reference(ToolCase):
    def test_tables(self):
        self.assertEqual(sum(len(v) for v in rw.ARKIT.values()), 52)
        self.assertEqual(len(rw.ARKIT["mouth"]), 23)
        self.assertEqual(rw.SPECIES["bear"]["posture"], "plantigrade")
        self.assertEqual(rw.SPECIES["horse"]["posture"], "unguligrade")
        self.assertEqual(rw.SPECIES["dog"]["posture"], "digitigrade")


class Creatures(ToolCase):
    def creature(self, species, **kw):
        args = dict(name=species.title(), body_plan="quadruped", species=species, fur=False)
        args.update(kw)
        return self.ok("create_creature", **args)

    def test_fox_rig_walks_in_a_lateral_sequence(self):
        r = self.creature("fox", rig=True, walk=True)
        arm = bpy.data.objects[r["armature"]]
        self.assertGreaterEqual(len(arm.data.bones), 30)
        self.assertFalse(arm.data.bones["root"].use_deform)
        self.assertLess(arm.data.bones["root"].head_local.z + arm.location.z, 0.01)
        for b in ("scapula.L", "scapula.R", "jaw", "tail.001", "ear.L"):
            self.assertIn(b, arm.data.bones)
        g = self.ok("gait_check", armature=arm.name, expect="walk")
        self.assertEqual(g["gait"], "walk (lateral sequence)", g)
        self.assertEqual(g["beats"], 4)
        self.assertGreaterEqual(g["min_feet_down"], 2)
        self.assertLess(g["loop_seam"], 0.005)
        self.assertEqual(severe(g), [], problems(g))
        rc = self.ok("rig_check", objects=[r["body"]], target="game")
        self.assertEqual(rc["joints_outside"], [], rc)           # judged in the rest pose, not mid-step
        self.assertNotIn("root bone", problems(rc))
        self.assertNotIn("shoulder-blade", problems(rc))

    def test_dog_trot_is_two_beat_diagonal(self):
        r = self.creature("dog", rig=True, walk=True, gait="trot")
        g = self.ok("gait_check", armature=r["armature"], expect="trot")
        self.assertEqual(g["gait"], "trot", g)
        self.assertEqual(g["beats"], 2)
        w = self.ok("gait_check", armature=r["armature"], expect="walk")
        self.assertIn("expected a walk", problems(w))

    def test_default_sizes_follow_the_species(self):
        cat = self.creature("cat")
        self.assertLess(cat["shoulder_height"], 0.3)
        helpers.reset()
        wolf = self.creature("wolf")
        self.assertGreater(wolf["shoulder_height"], 0.55)

    def test_kits_pass_their_species(self):
        for sp in ("cat", "wolf", "bear"):
            r = self.creature(sp)
            s = self.ok("species_check", objects=[r["body"]])
            self.assertEqual(s["species"], sp)
            self.assertEqual(severe(s), [], "%s: %s" % (sp, problems(s)))
            lo, hi = rw.SPECIES[sp]["shoulder"]
            self.assertTrue(lo <= s["shoulder_height"] <= hi, s)
            helpers.reset()

    def test_toe_walker_judged_as_a_bear(self):
        r = self.creature("dog")
        s = self.ok("species_check", objects=[r["body"]], species="bear")
        self.assertIn("whole sole", problems(s))

    def test_floating_foot(self):
        r = self.creature("dog")
        ob = bpy.data.objects[r["body"]]
        s0 = self.ok("species_check", objects=[ob.name])
        SH = s0["shoulder_height"]
        M = ob.matrix_world
        Mi = M.inverted()
        lo = min((M @ v.co).z for v in ob.data.vertices)
        ys = [(M @ v.co).y for v in ob.data.vertices]
        ymin = min(ys)
        for v in ob.data.vertices:
            w = M @ v.co
            if w.x > 0.02 and w.y < ymin + 0.3 * (max(ys) - ymin) and w.z < lo + 0.15 * SH:
                v.co = Mi @ (w + type(w)((0, 0, 0.06 * SH)))
        ob.data.update()
        s = self.ok("species_check", objects=[ob.name])
        self.assertIn("front L foot floats", problems(s))

    def test_pose_test_restores_the_pose(self):
        r = self.creature("fox", rig=True)
        arm = bpy.data.objects[r["armature"]]
        p = self.ok("pose_test", objects=[r["body"]], image=True, filepath=os.path.join(core.out_dir(), "pose_fox.png"))
        self.assertEqual({x["pose"] for x in p["poses"]}, {"front_leg_lift", "hind_leg_lift", "gallop_curve", "head_turn", "jaw_open", "tail_swing"})
        for x in p["poses"]:
            self.assertGreater(x["volume_kept"], 0.7, x)
        self.assertTrue(os.path.isfile(p["image"]))
        for pb in arm.pose.bones:
            self.assertLess(abs(pb.rotation_quaternion.angle), 1e-4, pb.name)

    def test_craft_review_runs_species_check(self):
        r = self.creature("cat")
        c = self.ok("craft_review", objects=[r["body"]])
        cat = next(x for x in c["categories"] if x["category"] == "proportion and scale")
        self.assertIn("species_check", cat["checks"])


class People(ToolCase):
    def test_realistic_figure_on_the_rail(self):
        r = self.ok("create_character", name="P", strand_hair=False)
        f = self.ok("figure_check", objects=[r["body"]], image=True, filepath=os.path.join(core.out_dir(), "rail.png"))
        self.assertEqual(severe(f), [], problems(f))
        self.assertTrue(6.8 <= f["heads_tall"] <= 8.0, f)
        self.assertTrue(0.45 <= f["crotch_share"] <= 0.52, f)
        self.assertTrue(0.25 <= f["knee_share"] <= 0.31, f)
        self.assertTrue(0.095 <= f["hand_share_of_height"] <= 0.13, f)
        self.assertIn("navel", f["rail"])
        self.assertTrue(os.path.isfile(f["image"]))

    def test_chibi_is_not_a_realistic_adult(self):
        r = self.ok("create_character", name="C", heads_tall=3.5, strand_hair=False)
        f = self.ok("figure_check", objects=[r["body"]], style="realistic")
        self.assertTrue(severe(f), f)
        s = self.ok("figure_check", objects=[r["body"]], style="chibi")
        self.assertLess(len(severe(s)), len(severe(f)))

    def test_walk_plants_the_feet(self):
        r = self.ok("create_character", name="W", rig=True, walk=True, strand_hair=False)
        arm = bpy.data.objects[r["armature"]]
        self.assertFalse(arm.data.bones["root"].use_deform)
        g = self.ok("gait_check", armature=arm.name)
        self.assertEqual(g["gait"], "biped walk or run", g)
        for ft in g["feet"]:
            self.assertGreater(ft["duty_factor"], 0.5, ft)          # a walk has double support
        self.assertTrue(0.02 < g["body_bob"] < 0.07, g)
        self.assertEqual(g["issues"], [], problems(g))
        rc = self.ok("rig_check", objects=[r["body"]], target="game")
        self.assertNotIn("root bone", problems(rc))
        self.assertNotIn("Humanoid", problems(rc))

    def test_pose_test_on_a_person(self):
        r = self.ok("create_character", name="Q", rig=True, strand_hair=False)
        p = self.ok("pose_test", objects=[r["body"]], poses=["elbow_bend", "forearm_twist"])
        self.assertEqual([x["pose"] for x in p["poses"]], ["elbow_bend", "forearm_twist"])
        tw = p["poses"][1]
        self.assertIsNotNone(tw.get("twist_ring_kept"))
        self.assertGreater(tw["volume_kept"], 0.85)

    def test_rig_check_wants_a_floor_root_and_humanoid_bones(self):
        self.ok("create_primitive", type="cube", name="Body", dimensions=[0.4, 0.3, 1.7])          # base on the floor
        bones = [{"name": "hips", "head": [0, 0, 0.95], "tail": [0, 0, 1.2]},
                 {"name": "thigh.L", "head": [0.1, 0, 0.95], "tail": [0.1, 0, 0.5], "parent": "hips"},
                 {"name": "thigh.R", "head": [-0.1, 0, 0.95], "tail": [-0.1, 0, 0.5], "parent": "hips"}]
        a = self.ok("armature_create", name="Rig", bones=bones)
        self.ok("armature_bind", object="Body", armature=a["object"], method="smooth")
        rc = self.ok("rig_check", objects=["Body"], target="game")
        self.assertIn("root bone (hips)", problems(rc))
        self.assertIn("Humanoid", problems(rc))


class FaceShapes(ToolCase):
    def head(self):
        self.ok("create_primitive", type="uv_sphere", name="Head", dimensions=[0.16, 0.2, 0.23], location=[0, 0, 1.6])
        ob = bpy.data.objects["Head"]
        ob.shape_key_add(name="Basis")
        return ob

    def shape(self, ob, name, side, dz=-0.004):
        k = ob.shape_key_add(name=name, from_mix=False)
        for v, d in zip(ob.data.vertices, k.data):
            if side == 0 or v.co.x * side > 0.02:
                d.co = v.co.copy()
                d.co.z += dz / ob.scale.z if ob.scale.z else dz
        return k

    def test_sides_names_and_coverage(self):
        ob = self.head()
        self.shape(ob, "eyeBlinkLeft", +1)          # the face looks down -Y, so its own left is +X
        self.shape(ob, "eyeBlinkRight", -1)
        self.shape(ob, "mouthSmile_L", -1)          # misspelt and on the wrong side
        self.shape(ob, "mouthSmileRight", -1)
        ob.shape_key_add(name="jawOpen", from_mix=False)   # moves nothing
        r = self.ok("face_shapes_check", objects=["Head"])
        rows = {x["shape"]: x for x in r["shapes"]}
        self.assertEqual(rows["eyeBlinkLeft"]["face_side"], "left")
        self.assertNotIn("side_flipped", rows["eyeBlinkLeft"])
        self.assertTrue(rows["mouthSmile_L"].get("side_flipped"))
        self.assertEqual(rows["mouthSmile_L"]["rename_to"], "mouthSmileLeft")
        self.assertTrue(rows["jawOpen"].get("empty"))
        self.assertEqual(r["arkit_found"], 5)
        self.assertEqual(r["coverage"]["eye"], "2/14")
        p = problems(r)
        self.assertIn("other side of the face", p)
        self.assertIn("move nothing", p)
        self.assertIn("of the 52 ARKit shapes", p)
        cap = self.ok("face_shapes_check", objects=["Head"], target="capture")
        self.assertTrue(any(i["severity"] == "medium" and "52 ARKit" in i["problem"] for i in cap["issues"]))

    def test_no_shape_keys(self):
        self.ok("create_primitive", type="cube", name="Box")
        self.fails("face_shapes_check", "NO_SHAPE_KEYS", objects=["Box"])
