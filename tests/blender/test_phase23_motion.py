"""Phase 23 (0.16.0): animation. A clip review that finds the faults leads name in dailies (and passes clean work), the
data contract and memory on paper, springs on tails and ears that close their loop, a moving hold, attacks and hit
reactions with shipped frame data, a walk whose torso moves, game skeletons, and a three-point VR body."""
import math

import bpy
from mathutils import Euler, Vector

from helpers import ToolCase
from modelforge import core


def problems(r):
    return " | ".join(i["problem"] for i in r["issues"])


def fps(case, value):
    sc = bpy.context.scene
    old = sc.render.fps
    case.addCleanup(setattr, sc.render, "fps", old)
    sc.render.fps = value


def person(case, name="P"):
    bpy.context.scene.render.fps = 24
    return case.ok("create_character", name=name, rig=True, strand_hair=False)["armature"]


def fox(case):
    bpy.context.scene.render.fps = 24
    return case.ok("create_creature", name="Fox", body_plan="quadruped", species="fox", rig=True, fur=False)["armature"]


def key_rot(arm, bone, frame, deg, axis=(1, 0, 0), interp=None):
    pb = bpy.data.objects[arm].pose.bones[bone]
    pb.rotation_mode = "QUATERNION"
    from mathutils import Quaternion
    pb.rotation_quaternion = Quaternion(axis, math.radians(deg))
    pb.keyframe_insert("rotation_quaternion", frame=frame)
    if interp:
        from modelforge.tools_motion import action_curves
        for fc in action_curves(bpy.data.objects[arm].animation_data.action):
            for kp in fc.keyframe_points:
                kp.interpolation = interp


class Check(ToolCase):
    def test_a_clean_walk_passes_and_reports_its_loop(self):
        A = person(self)
        self.ok("walk_cycle", armature=A)
        r = self.ok("animation_check", armature=A)
        self.assertTrue(r["passed"], problems(r))
        self.assertTrue(r["loops"])
        self.assertEqual(r["frame_count"], 24)                  # the closing key repeats frame 1: it is not counted
        self.assertEqual(r["pops"], [])
        self.assertGreater(r["torso_motion"]["rotation_deg"], 4)
        self.assertGreater(r["upper_body_own_motion_deg"], 2)
        self.assertLess(r["arm_leg_correlation"], -0.5)          # arms swing against the legs
        self.assertLess(abs(r["feet"]["foot.L"]["lowest_mm"]), 10)

    def test_finds_a_pop(self):
        A = person(self)
        self.ok("walk_cycle", armature=A)
        arm = bpy.data.objects[A]
        pb = arm.pose.bones["forearm.L"]
        bpy.context.scene.frame_set(9)
        q9 = pb.rotation_quaternion.copy()
        bpy.context.scene.frame_set(11)
        q11 = pb.rotation_quaternion.copy()
        for f, q in ((9, q9), (11, q11)):
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=f)
        from mathutils import Quaternion
        pb.rotation_quaternion = q9 @ Quaternion((1, 0, 0), math.radians(70))
        pb.keyframe_insert("rotation_quaternion", frame=10)
        r = self.ok("animation_check", armature=A)
        self.assertTrue(any(p["frame"] == 10 for p in r["pops"]), r["pops"])
        self.assertIn("pop", problems(r))
        self.assertFalse(r["passed"])

    def test_finds_a_loop_that_does_not_close_and_a_dead_hold(self):
        A = person(self)
        arm = bpy.data.objects[A]
        arm.animation_data_create()
        arm.animation_data.action = bpy.data.actions.new("P_Locomotion_Walk_Fwd_01")
        key_rot(A, "upper_arm.L", 1, 0)
        key_rot(A, "upper_arm.L", 12, 30)
        key_rot(A, "upper_arm.L", 24, 50)
        r = self.ok("animation_check", armature=A, loop="yes")
        self.assertIn("seam", problems(r))
        arm.animation_data.action = bpy.data.actions.new("P_Idle_Stand_01")
        key_rot(A, "upper_arm.L", 1, 0)
        key_rot(A, "upper_arm.L", 4, 20)
        key_rot(A, "upper_arm.L", 60, 20)
        r = self.ok("animation_check", armature=A, loop="no")
        self.assertIn("dead hold", problems(r))

    def test_finds_linear_spacing_and_euler_flips(self):
        A = person(self)
        arm = bpy.data.objects[A]
        arm.animation_data_create()
        arm.animation_data.action = bpy.data.actions.new("P_Combat_Swing_01")
        pb = arm.pose.bones["upper_arm.R"]
        pb.rotation_mode = "XYZ"
        for f, d in ((1, 0), (10, 270), (20, 0)):
            pb.rotation_euler = Euler((math.radians(d), 0, 0))
            pb.keyframe_insert("rotation_euler", frame=f)
        from modelforge.tools_motion import action_curves
        for fc in action_curves(arm.animation_data.action):
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR"
        r = self.ok("animation_check", armature=A, loop="no")
        self.assertIn("linear", problems(r))
        self.assertIn("180 degrees", problems(r))

    def test_a_stiff_walk_and_no_overlap(self):
        A = person(self)
        self.ok("walk_cycle", armature=A, torso=0)
        r = self.ok("animation_check", armature=A)
        self.assertIn("stiff", problems(r))
        self.assertIn("no overlap", problems(r))

    def test_four_legs_are_not_arms(self):
        A = fox(self)
        self.ok("walk_cycle", armature=A)
        r = self.ok("animation_check", armature=A)
        self.assertEqual(r["body"], "four-legged")
        self.assertNotIn("same-side", problems(r))


class Budget(ToolCase):
    def test_memory_names_and_events(self):
        A = person(self)
        self.ok("walk_cycle", armature=A)
        bpy.data.objects[A].animation_data.action.name = "Walk 01"
        self.ok("combat_animate", armature=A, kind="attack")
        r = self.ok("animation_budget", armature=A, sample_rate=30)
        rows = {x["action"]: x for x in r["actions"]}
        atk = next(x for n, x in rows.items() if "Attack" in n)
        self.assertTrue(any(e["name"] == "HitWindow_Open" for e in atk["events"]))
        nb = len(bpy.data.objects[A].data.bones)
        samples = round(atk["seconds"] * 30) + 1
        self.assertAlmostEqual(atk["raw_kb"], round(nb * samples * 40 / 1024, 1), delta=0.11)
        self.assertAlmostEqual(atk["est_kb_20_to_1"], round(atk["raw_kb"] / 20, 1), delta=0.11)
        p = problems(r)
        self.assertIn("space", p)
        self.assertIn("foot-contact", p)
        self.assertFalse(any("hit-window" in i["problem"] and atk["action"] in i["problem"] for i in r["issues"]))
        self.assertTrue(rows["Walk 01"]["loops"])

    def test_an_attack_without_events_and_mobile_bones(self):
        A = fox(self)
        arm = bpy.data.objects[A]
        arm.animation_data_create()
        arm.animation_data.action = bpy.data.actions.new("Fox_Combat_Attack_Bite_01")
        key_rot(A, "head", 1, 0)
        key_rot(A, "head", 8, 20)
        r = self.ok("animation_budget", armature=A, platform="mobile")
        self.assertIn("no hit-window", problems(r))


class Springs(ToolCase):
    def test_tail_and_ears_swing_and_the_loop_closes(self):
        A = fox(self)
        self.ok("walk_cycle", armature=A)
        r = self.ok("secondary_motion", armature=A, stiffness=60, damping=8)
        roots = {c["root"]: c for c in r["chains"]}
        self.assertIn("tail.001", roots)
        self.assertEqual(len(roots["tail.001"]["bones"]), 5)
        self.assertGreater(roots["tail.001"]["max_swing_deg"], 5)
        self.assertLessEqual(roots["tail.001"]["max_swing_deg"], 45.5)
        c = self.ok("animation_check", armature=A)
        self.assertNotIn("seam", problems(c))
        self.assertNotIn("repeat at different lengths", problems(c))

    def test_overlap_delays_the_upper_body(self):
        A = person(self)
        self.ok("walk_cycle", armature=A)
        r = self.ok("secondary_motion", armature=A, overlap=True)
        self.assertEqual(r["overlap_delays_frames"].get("head"), 3)
        self.assertEqual(r["overlap_delays_frames"].get("chest"), 1)
        self.assertTrue(self.ok("animation_check", armature=A)["passed"])

    def test_no_soft_parts_says_so(self):
        A = person(self)
        self.ok("walk_cycle", armature=A)
        self.assertEqual(self.call("secondary_motion", armature=A)["error"]["code"], "NO_SOFT_PARTS")


class Idle(ToolCase):
    def test_a_moving_hold_that_loops_and_blinks(self):
        A = person(self)
        body = next(o for o in bpy.data.objects if o.type == "MESH" and any(m.type == "ARMATURE" for m in o.modifiers))
        body.shape_key_add(name="Basis")
        body.shape_key_add(name="Blink_L")
        r = self.ok("idle_animate", armature=A, seconds=8)
        self.assertEqual(r["seconds"], 8.0)
        self.assertGreaterEqual(r["breaths"], 4)
        self.assertEqual(len(r["blinks"]), 1)
        times = r["blinks"][0]["seconds"]
        self.assertGreaterEqual(len(times), 2)
        gaps = [b - a for a, b in zip(times, times[1:])]
        self.assertTrue(all(g > 0.3 for g in gaps))
        c = self.ok("animation_check", armature=A)
        self.assertTrue(c["passed"], problems(c))
        self.assertEqual(c["holds"], [])
        self.assertEqual(r["previous_action"], None)


class Combat(ToolCase):
    def test_fighting_frame_data_and_markers(self):
        A = person(self)
        fps(self, 60)
        r = self.ok("combat_animate", armature=A, kind="attack", weight="light", style="fighting")
        t = r["timing"]
        self.assertEqual((t["startup"], t["active"], t["recovery"]), (4, 3, 7))
        self.assertEqual(t["hitstop"], 2)
        m = {x["name"]: x["frame"] for x in r["markers"]}
        self.assertEqual(m["Impact"], 1 + 4)
        self.assertEqual(m["HitWindow_Open"], m["Impact"])
        self.assertGreater(m["HitWindow_Close"], m["HitWindow_Open"])
        self.assertEqual(m["Attack_End"], r["frames"][1])
        c = self.ok("animation_check", armature=A, loop="no")
        self.assertEqual(c["pops"], [], c["pops"])

    def test_heavy_takes_longer_and_the_fist_goes_forward(self):
        A = person(self)
        light = self.ok("combat_animate", armature=A, kind="attack", weight="light")["timing"]["total"]
        r = self.ok("combat_animate", armature=A, kind="attack", weight="heavy")
        self.assertGreater(r["timing"]["total"], light)
        arm = bpy.data.objects[A]
        hit = next(x["frame"] for x in r["markers"] if x["name"] == "Impact")
        bpy.context.scene.frame_set(1)
        h0 = arm.matrix_world @ arm.pose.bones["hand.R"].tail
        bpy.context.scene.frame_set(hit)
        h1 = arm.matrix_world @ arm.pose.bones["hand.R"].tail
        self.assertLess(h1.y - h0.y, -0.15)                     # the character faces -Y: the fist travels forward

    def test_hit_react_snaps_in(self):
        A = person(self)
        r = self.ok("combat_animate", armature=A, kind="hit_react", direction="front", weight="heavy")
        self.assertEqual(r["timing"]["blend_in_frames"], 0)
        arm = bpy.data.objects[A]
        pb = arm.pose.bones["chest"]
        angles = []
        for f in range(r["frames"][0], r["frames"][1] + 1):
            bpy.context.scene.frame_set(f)
            angles.append(math.degrees(pb.rotation_quaternion.angle))
        self.assertLess(angles[0], 0.5)
        self.assertGreater(angles[1], 0.9 * max(angles))         # full weight on the next frame: no cross-fade
        bpy.context.scene.frame_set(r["frames"][0] + 1)
        head = arm.matrix_world @ arm.pose.bones["head"].tail
        bpy.context.scene.frame_set(r["frames"][0])
        self.assertGreater(head.y - (arm.matrix_world @ arm.pose.bones["head"].tail).y, 0.02)   # knocked back (+Y)


class Walk(ToolCase):
    def test_the_torso_turns_against_the_pelvis(self):
        A = person(self)
        self.ok("walk_cycle", armature=A)
        arm = bpy.data.objects[A]
        sc = bpy.context.scene
        def heading(a, b):
            d = (arm.matrix_world @ arm.pose.bones[a].head) - (arm.matrix_world @ arm.pose.bones[b].head)
            return math.atan2(d.y, d.x)
        yaw = {}
        for f in (1, 13):
            sc.frame_set(f)
            yaw[f] = (heading("thigh.L", "thigh.R"), heading("upper_arm.L", "upper_arm.R"))
        dh = yaw[1][0] - yaw[13][0]
        dc = yaw[1][1] - yaw[13][1]
        self.assertGreater(abs(math.degrees(dh)), 5)              # the pelvis turns with the forward leg
        self.assertLess(dh * dc, 0)                               # the shoulders turn the other way


class Skeleton(ToolCase):
    def test_kit_person_passes_and_faults_are_found(self):
        A = person(self)
        r = self.ok("skeleton_check", armature=A, platform="mobile")
        self.assertTrue(r["passed"], problems(r))
        self.assertEqual(r["roots"], ["root"])
        self.assertEqual([x["lod"] for x in r["lod_ladder"]], [0, 1, 2, 3, 4])
        self.ok("armature_create", name="Bad", bones=[
            {"name": "hips", "head": [0.3, 0.2, 0.9], "tail": [0.3, 0.2, 1.1]},
            {"name": "extra", "head": [0, 0, 0], "tail": [0, 0, 0.2]},
            {"name": "arm.L", "head": [0.4, 0.2, 1.1], "tail": [0.7, 0.2, 1.1], "parent": "hips"},
            {"name": "my bone", "head": [0.3, 0.2, 1.1], "tail": [0.3, 0.2, 1.3], "parent": "hips"}])
        bpy.data.objects["Bad"].scale = (2, 2, 2)
        p = problems(self.ok("skeleton_check", armature="Bad"))
        for word in ("root bones", "scaled", "no right partner", "spaces"):
            self.assertIn(word, p)


class VR(ToolCase):
    def test_avatar_follows_yaw_only_and_clamps_reach(self):
        r = self.ok("create_vr_avatar", name="Ape", height=1.8)
        self.assertAlmostEqual(r["eye_height"], 1.8 * 0.936, places=3)
        head = bpy.data.objects[r["tracked"]["head"]]
        head.rotation_euler = Euler((math.radians(25), math.radians(-10), math.radians(40)))
        hand = bpy.data.objects[r["tracked"]["right_hand"]]
        hand.location = (-3.0, -2.0, 1.0)
        bpy.context.view_layer.update()
        body = bpy.data.objects[r["body"]].matrix_world.to_euler()
        self.assertAlmostEqual(body.x, 0, places=4)
        self.assertAlmostEqual(body.y, 0, places=4)
        self.assertAlmostEqual(math.degrees(body.z), 40, delta=0.5)
        arm = r["arms"]["r"]
        sh = bpy.data.objects[arm["shoulder"]].matrix_world.translation
        fol = bpy.data.objects[arm["hand_follow"]].matrix_world.translation
        self.assertAlmostEqual((fol - sh).length, r["arm_length"], delta=0.01)
        capsule = bpy.data.objects[arm["arm"]]
        span = capsule.matrix_world @ Vector((0, 0.5, 0)) - capsule.matrix_world.translation
        self.assertAlmostEqual(span.length, (fol - sh).length, delta=0.02)      # the arm stretches to the hand
        self.assertFalse(any(re.search(r"leg|foot", o.name.lower()) for o in bpy.data.objects))

    def test_vr_check_passes_the_demo_and_finds_faults(self):
        r = self.ok("create_vr_avatar", name="Ape", demo=True)
        fps(self, 90)
        c = self.ok("vr_check", player_height=1.75)
        self.assertTrue(c["passed"], problems(c))
        self.assertEqual(c["body_tilt_deg"], 0.0)
        self.assertLess(c["hand_error_mm"], 10)
        body = bpy.data.objects[r["body"]]
        body.constraints.clear()
        body.rotation_euler = (math.radians(15), 0, 0)
        c = self.ok("vr_check", player_height=1.55)
        p = problems(c)
        self.assertIn("tilts", p)
        self.assertIn("eyes", p)
        self.assertFalse(c["passed"])

    def test_not_a_vr_scene(self):
        self.ok("create_primitive", type="cube", name="Box")
        self.assertEqual(self.call("vr_check")["error"]["code"], "NOT_A_VR_AVATAR")


import re  # noqa: E402
