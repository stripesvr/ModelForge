"""Phase 24 (0.17.0): Blender mastery. Files that travel, render plans, platform budgets, export round trips, modifier
stacks, bakes, LOD sets, simulations, rig logic, clips, joint loops, garment fit, mechanisms, modular kits, levels,
toon shading and camera rigs. Each check passes clean work and names the fault in broken work."""
import math
import os
import tempfile

import bmesh
import bpy
from mathutils import Matrix, Vector

from helpers import ToolCase
from modelforge import core


def problems(r):
    return " | ".join(i["problem"] for i in r["issues"])


def cube(name, size=1.0, loc=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=size)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    o.location = loc
    bpy.context.scene.collection.objects.link(o)
    return o


def cylinder(name, r=0.05, depth=0.6, seg=12, rings=12, loc=(0, 0, 0)):
    """A capped cylinder along Z with `rings` evenly spaced loops."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rows = []
    for k in range(rings + 1):
        z = -depth / 2 + depth * k / rings
        rows.append([bm.verts.new((r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), z)) for i in range(seg)])
    for k in range(rings):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((rows[k][i], rows[k][j], rows[k + 1][j], rows[k + 1][i]))
    bm.faces.new(list(reversed(rows[0])))
    bm.faces.new(rows[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    o.location = loc
    bpy.context.scene.collection.objects.link(o)
    return o


def limb(name, rings):
    """A two-bone arm along Z (upper 0..0.3, lower 0.3..0.6) skinned with a linear blend over the middle third."""
    arm_d = bpy.data.armatures.new(name + "_Rig")
    arm = bpy.data.objects.new(name + "_Rig", arm_d)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    b1 = arm_d.edit_bones.new("upper_arm.L")
    b1.head, b1.tail = (0, 0, 0), (0, 0, 0.3)
    b2 = arm_d.edit_bones.new("forearm.L")
    b2.head, b2.tail = (0, 0, 0.3), (0, 0, 0.6)
    b2.parent = b1
    b2.use_connect = True
    bpy.ops.object.mode_set(mode="OBJECT")
    m = cylinder(name, r=0.04, depth=0.6, seg=10, rings=rings, loc=(0, 0, 0.3))
    g1 = m.vertex_groups.new(name="upper_arm.L")
    g2 = m.vertex_groups.new(name="forearm.L")
    for v in m.data.vertices:
        z = v.co.z + 0.3
        w = min(1.0, max(0.0, (z - 0.24) / 0.12))
        if w < 1:
            g1.add([v.index], 1 - w, "REPLACE")
        if w > 0:
            g2.add([v.index], w, "REPLACE")
    mod = m.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    return m, arm


class Files(ToolCase):
    def test_a_clean_file_passes(self):
        cube("Box")
        cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
        bpy.context.scene.collection.objects.link(cam)
        bpy.context.scene.camera = cam
        r = self.ok("file_check")
        self.assertFalse(any(i["severity"] == "high" for i in r["issues"]), problems(r))
        self.assertEqual(r["images"]["missing"], [])

    def test_missing_images_lost_actions_and_test_settings_are_named(self):
        o = cube("Box")
        img = bpy.data.images.new("Ghost", 8, 8)
        img.source = "FILE"
        img.filepath = "C:/nowhere/ghost_texture.png"
        mat = bpy.data.materials.new("M")
        mat.use_nodes = True
        t = mat.node_tree.nodes.new("ShaderNodeTexImage")
        t.image = img
        mat.node_tree.links.new(t.outputs["Color"], mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
        o.data.materials.append(mat)
        bpy.data.actions.new("Orphan_Clip")
        sc = bpy.context.scene
        self.addCleanup(setattr, sc.render, "use_simplify", False)
        sc.render.resolution_percentage = 25
        sc.render.use_simplify = True
        sc.render.simplify_subdivision_render = 1
        r = self.ok("file_check", target="farm")
        p = problems(r)
        self.assertIn("Ghost", r["images"]["missing"])
        self.assertIn("do not exist", p)
        self.assertIn("will be deleted on save", p)
        self.assertIn("25%", p)
        self.assertIn("Simplify", p)
        self.assertFalse(r["passed"])

    def test_python_drivers_and_dead_compositor_are_flagged(self):
        o = cube("Box")
        fc = o.driver_add("location", 2)
        fc.driver.expression = "__import__('math').sin(frame)"
        sc = bpy.context.scene
        tree = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        old = getattr(sc, "compositing_node_group", None)
        sc.compositing_node_group = tree
        self.addCleanup(setattr, sc, "compositing_node_group", old)
        r = self.ok("file_check")
        p = problems(r)
        self.assertIn("need Auto Run", p)
        self.assertIn("no Render Layers", p)


class Render(ToolCase):
    def test_wasteful_cycles_settings_are_named_and_fixed_ones_pass(self):
        sc = bpy.context.scene
        sc.render.engine = "CYCLES"
        c = sc.cycles
        keep = (c.samples, c.use_adaptive_sampling, c.max_bounces, c.sample_clamp_indirect, c.use_denoising)
        self.addCleanup(lambda: [setattr(c, k, v) for k, v in zip(("samples", "use_adaptive_sampling", "max_bounces", "sample_clamp_indirect", "use_denoising"), keep)])
        o = cylinder("Box", seg=24, rings=24)
        sub = o.modifiers.new("Sub", "SUBSURF")
        sub.render_levels = 6
        c.samples, c.use_adaptive_sampling, c.max_bounces, c.sample_clamp_indirect, c.use_denoising = 4096, False, 32, 0.0, True
        r = self.ok("render_plan", purpose="final")
        p = problems(r)
        self.assertIn("Adaptive sampling is off", p)
        self.assertIn("4096 samples", p)
        self.assertIn("Total bounces 32", p)
        self.assertIn("faces", p)
        self.assertEqual(r["heaviest"][0]["faces"], (24 * 24 + 2) * 4 ** 6)
        sub.render_levels = 2
        c.samples, c.use_adaptive_sampling, c.adaptive_threshold, c.max_bounces, c.sample_clamp_indirect = 512, True, 0.01, 8, 10.0
        c.caustics_reflective = c.caustics_refractive = False
        r = self.ok("render_plan", purpose="final")
        self.assertTrue(r["passed"], problems(r))

    def test_estimate_scales_a_test_frame(self):
        sc = bpy.context.scene
        cube("Box")
        cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
        cam.location = (0, -6, 1)
        cam.rotation_euler = (math.radians(85), 0, 0)
        sc.collection.objects.link(cam)
        sc.camera = cam
        sc.render.resolution_x, sc.render.resolution_y = 320, 180
        r = self.ok("render_plan", estimate=True)
        e = r["estimate"]
        self.assertGreater(e["seconds_per_frame"], 0)
        self.assertEqual(sc.render.resolution_percentage, 100)      # restored


class Budget(ToolCase):
    def test_a_heavy_scene_breaks_the_mobile_budget_not_the_pc_one(self):
        for i in range(30):
            o = cube("Prop%02d" % i, 0.4, (i % 6 - 3, i // 6 - 2, 0))
            for k in range(3):
                o.data.materials.append(bpy.data.materials.new("Mat%02d_%d" % (i, k)))
        r = self.ok("scene_budget", platform="mobile_low", in_view=False)
        self.assertEqual(r["draw_calls_est"], 90)
        self.assertGreater(r["materials"], 8)
        self.assertIn("Materials over", problems(r))
        r = self.ok("scene_budget", platform="pc", in_view=False)
        self.assertNotIn("Draw calls over", problems(r))


class Roundtrip(ToolCase):
    def test_glb_round_trip_matches_and_leaves_no_trace(self):
        o = cube("Crate", 0.5)
        o.data.uv_layers.new(name="UVMap")
        o.data.materials.append(bpy.data.materials.new("Crate_Mat"))
        n_obj, n_mesh = len(bpy.data.objects), len(bpy.data.meshes)
        r = self.ok("roundtrip_check", objects=["Crate"], format="glb")
        self.assertTrue(r["passed"], problems(r))
        self.assertAlmostEqual(r["scale_ratio"], 1.0, places=2)
        self.assertEqual((len(bpy.data.objects), len(bpy.data.meshes)), (n_obj, n_mesh))
        self.assertEqual(len(bpy.data.scenes), 1)

    def test_shape_keys_lost_to_applied_modifiers_are_caught(self):
        o = cube("Face", 0.3)
        o.shape_key_add(name="Basis")
        k = o.shape_key_add(name="Smile")
        k.data[0].co.x += 0.05
        o.modifiers.new("Bev", "BEVEL")
        r = self.ok("roundtrip_check", objects=["Face"], format="glb", apply_modifiers=True)
        self.assertIn("shape keys changed", problems(r))


class Modifiers(ToolCase):
    def test_broken_stack_is_named(self):
        o = cube("Hull", 1.0)
        m = o.modifiers.new("Mirror", "MIRROR")                 # the cube straddles X=0: doubled geometry
        m.use_clip = False
        s = o.modifiers.new("Sub", "SUBSURF")
        s.render_levels = 5
        cutter = cube("Cutter", 0.4, (0, 0, 0.3))               # top face at z=0.5, the hull's top
        b = o.modifiers.new("Bool", "BOOLEAN")
        b.object = cutter
        b.solver = "FAST" if "FAST" in [i.identifier for i in b.bl_rna.properties["solver"].enum_items] else b.solver
        r = self.ok("modifier_audit", objects=["Hull"])
        p = problems(r)
        self.assertIn("mirrored side", p)
        self.assertIn("render level 5", p)
        self.assertIn("coplanar", p)
        self.assertIn("visible in renders", p)
        self.assertEqual(r["objects"][0]["stack"], ["MIRROR", "SUBSURF", "BOOLEAN"])

    def test_clean_stack_passes(self):
        me = bpy.data.meshes.new("Half")
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co.x = max(0.0, v.co.x)
        bm.to_mesh(me)
        bm.free()
        o = bpy.data.objects.new("Half", me)
        bpy.context.scene.collection.objects.link(o)
        m = o.modifiers.new("Mirror", "MIRROR")
        m.use_clip = True
        s = o.modifiers.new("Sub", "SUBSURF")
        s.levels, s.render_levels = 1, 2
        r = self.ok("modifier_audit", objects=["Half"])
        self.assertTrue(r["passed"], problems(r))

    def test_a_curve_deform_on_a_flat_plank_wants_loops(self):
        o = cube("Plank", 1.0)
        o.scale = (2, 0.1, 0.05)
        cd = bpy.data.curves.new("Path", "CURVE")
        cd.splines.new("BEZIER")
        cu = bpy.data.objects.new("Path", cd)
        bpy.context.scene.collection.objects.link(cu)
        m = o.modifiers.new("Curve", "CURVE")
        m.object = cu
        r = self.ok("modifier_audit", objects=["Plank"])
        self.assertIn("over only 2 loops", problems(r))


class Bake(ToolCase):
    def test_cage_distance_is_measured(self):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.5, segments=32, ring_count=16)
        bpy.context.active_object.name = "Low"
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.515, segments=64, ring_count=32)
        bpy.context.active_object.name = "High"                 # 15 mm outside the low surface
        r = self.ok("bake_check", low="Low", high=["High"])
        self.assertAlmostEqual(r["gap_mm"]["median"], 15, delta=2)
        self.assertGreater(r["recommended"]["cage_extrusion"], 0.015)
        self.assertLess(r["no_hit_share"], 0.01)
        self.assertTrue(r["passed"], problems(r))

    def test_a_high_mesh_somewhere_else_finds_nothing(self):
        low = cube("Low", 1.0)
        low.data.uv_layers.new(name="UVMap")
        cube("High", 1.0, (5, 0, 0))
        r = self.ok("bake_check", low="Low", high=["High"])
        self.assertGreater(r["no_hit_share"], 0.5)
        self.assertEqual(r["issues"][0]["severity"], "high")


class LODs(ToolCase):
    def test_lod_chain_rules(self):
        cylinder("Barrel_LOD0", seg=32, rings=8)
        cylinder("Barrel_LOD1", seg=16, rings=4)
        cylinder("Barrel_LOD2", seg=15, rings=4)                  # saves almost nothing over LOD1
        bad = cylinder("Barrel_LOD3", seg=6, rings=1, loc=(0.2, 0, 0))
        r = self.ok("lod_check", objects=["Barrel"])
        p = problems(r)
        self.assertIn("Barrel_LOD2 keeps", p)
        self.assertIn("origin is 200.0 mm", p)
        self.assertEqual([l["name"] for l in r["assets"][0]["levels"]], ["Barrel_LOD0", "Barrel_LOD1", "Barrel_LOD2", "Barrel_LOD3"])

    def test_concave_or_bulging_collision_is_flagged(self):
        cube("Box_LOD0", 1.0)
        cube("Box_LOD1", 1.0)
        cube("UCX_Box_01", 1.2)                                  # 10 cm past the surface
        r = self.ok("lod_check", objects=["Box"])
        self.assertIn("sticks out", problems(r))


class Sims(ToolCase):
    def test_overlapping_bodies_and_mesh_shapes_are_named(self):
        bpy.ops.rigidbody.world_add()
        self.addCleanup(bpy.ops.rigidbody.world_remove)
        a = cube("A", 1.0, (0, 0, 1))
        b = cube("B", 1.0, (0.3, 0, 1.2))
        for o in (a, b):
            core.set_active(o)
            bpy.ops.rigidbody.object_add(type="ACTIVE")
        a.rigid_body.collision_shape = "MESH"
        r = self.ok("simulation_check")
        p = problems(r)
        self.assertIn("overlap at the start frame", p)
        self.assertIn("Mesh collision shape", p)

    def test_resting_contact_is_not_an_overlap(self):
        bpy.ops.rigidbody.world_add()
        self.addCleanup(bpy.ops.rigidbody.world_remove)
        g = cube("Ground", 4.0, (0, 0, -2))
        c = cube("Crate", 0.5, (0, 0, 0.25))
        core.set_active(g)
        bpy.ops.rigidbody.object_add(type="PASSIVE")
        core.set_active(c)
        bpy.ops.rigidbody.object_add(type="ACTIVE")
        c.rigid_body.mass = 8
        r = self.ok("simulation_check")
        self.assertNotIn("overlap", problems(r))

    def test_cloth_without_colliders_and_sparse_mesh(self):
        bpy.ops.mesh.primitive_plane_add(size=2)
        cape = bpy.context.active_object
        cape.name = "Cape"
        m = cape.modifiers.new("Cloth", "CLOTH")
        m.settings.quality = 3
        r = self.ok("simulation_check")
        p = problems(r)
        self.assertIn("cloth quality 3", p)
        self.assertIn("Collision modifier", p)
        self.assertIn("cm long", p)


class RigLogic(ToolCase):
    def test_ik_without_chain_child_of_without_inverse_and_python_driver(self):
        m, arm = limb("Arm", 12)
        tgt = bpy.data.objects.new("Hand_Target", None)
        tgt.location = (0.3, 0, 0.5)
        bpy.context.scene.collection.objects.link(tgt)
        pb = arm.pose.bones["forearm.L"]
        ik = pb.constraints.new("IK")
        ik.target = tgt
        ik.chain_count = 0
        co = arm.pose.bones["upper_arm.L"].constraints.new("CHILD_OF")
        co.target = tgt
        co.set_inverse_pending = False                          # as after Clear Inverse
        lim = pb.constraints.new("LIMIT_ROTATION")
        pb.constraints.move(1, 0)                                # the limit now runs before the IK
        fc = arm.driver_add('pose.bones["upper_arm.L"].location', 0)
        fc.driver.expression = "__import__('os').getpid() * 0"
        r = self.ok("rig_logic_check", armature=arm.name, target="game")
        p = problems(r)
        self.assertIn("chain length 0", p)
        self.assertIn("no inverse", p)
        self.assertIn("overrides it", p)
        self.assertIn("needs Python", p)
        self.assertIn("live constraints", p)

    def test_a_plain_rig_passes(self):
        m, arm = limb("Arm", 12)
        r = self.ok("rig_logic_check", armature=arm.name)
        self.assertTrue(r["passed"], problems(r))

    def test_dependency_cycle(self):
        a = cube("A")
        m, arm = limb("Arm", 8)
        arm.pose.bones["upper_arm.L"].constraints.new("COPY_LOCATION").target = a
        c = a.constraints.new("COPY_ROTATION")                  # A follows the bone that follows A
        c.target = arm
        c.subtarget = "forearm.L"
        r = self.ok("rig_logic_check", armature=arm.name)
        self.assertIn("Dependency cycle", problems(r))


class Actions(ToolCase):
    def test_dead_channels_fractional_keys_and_flips(self):
        m, arm = limb("Arm", 8)
        pb = arm.pose.bones["forearm.L"]
        pb.rotation_mode = "QUATERNION"
        from mathutils import Quaternion
        pb.rotation_quaternion = Quaternion((1, 0, 0), math.radians(10))
        pb.keyframe_insert("rotation_quaternion", frame=1)
        q = Quaternion((1, 0, 0), math.radians(40))
        pb.rotation_quaternion = (-q.w, -q.x, -q.y, -q.z)        # same orientation, opposite sign
        pb.keyframe_insert("rotation_quaternion", frame=10.5)
        act = arm.animation_data.action
        act.name = "Arm_Attack"
        core.set_active(arm)                                    # a channel for a bone that was deleted later
        bpy.ops.object.mode_set(mode="EDIT")
        arm.data.edit_bones.new("ghost").tail = (0, 0.1, 0)
        bpy.ops.object.mode_set(mode="OBJECT")
        arm.pose.bones["ghost"].keyframe_insert("location", frame=1)
        bpy.ops.object.mode_set(mode="EDIT")
        arm.data.edit_bones.remove(arm.data.edit_bones["ghost"])
        bpy.ops.object.mode_set(mode="OBJECT")
        r = self.ok("action_check", objects=[arm.name], target="game")
        p = problems(r)
        self.assertIn("do not exist", p)
        self.assertIn("between whole frames", p)
        self.assertIn("flip sign", p)

    def test_nla_cut_without_blend(self):
        o = cube("Mover")
        for name, f in (("Walk", 1), ("Run", 30)):
            act = bpy.data.actions.new(name)
            o.animation_data_create()
            o.animation_data.action = act
            o.location.x = f
            o.keyframe_insert("location", index=0, frame=1)
            o.location.x = f + 5
            o.keyframe_insert("location", index=0, frame=29)
            o.animation_data.action = None
            tr = o.animation_data.nla_tracks[0] if o.animation_data.nla_tracks else o.animation_data.nla_tracks.new()
            tr.strips.new(name, f, act)
        r = self.ok("action_check", objects=["Mover"], target="film")
        self.assertIn("cuts straight into", problems(r))


class Joints(ToolCase):
    def test_a_well_looped_limb_passes_and_a_bare_one_fails(self):
        m, arm = limb("Good", 20)
        r = self.ok("joint_check", object="Good")
        row = r["joints"][0]
        self.assertGreaterEqual(row["loops_near_joint"], 3, row)
        self.assertLess(abs(row["weight_crossover_cm"]), 3)
        self.assertTrue(r["passed"], problems(r))
        reset_arm = arm
        m2, arm2 = limb("Bare", 2)
        r = self.ok("joint_check", object="Bare")
        self.assertIn("edge loop", problems(r))


    def test_a_triangulated_limb_is_read_by_its_weights(self):
        m, arm = limb("Tri", 20)
        mod = m.modifiers.new("Tri", "TRIANGULATE")
        core.set_active(m)
        bpy.ops.object.modifier_apply(modifier=mod.name)
        r = self.ok("joint_check", object="Tri")
        self.assertIn("edge loops cannot be counted", problems(r))
        row = r["joints"][0]
        self.assertIsNone(row["loops_near_joint"])
        self.assertLess(abs(row["weight_crossover_cm"]), 3)
        self.assertGreater(row["blend_cm"], 5)


class Fit(ToolCase):
    def test_shirt_inside_the_body_and_one_floating(self):
        body = cylinder("Body", r=0.15, depth=1.0, seg=24, rings=10)
        cylinder("Shirt", r=0.145, depth=0.6, seg=24, rings=6)
        cylinder("Poncho", r=0.25, depth=0.6, seg=24, rings=6)
        r = self.ok("fit_check", objects=["Shirt", "Poncho"], body="Body", kind="cloth")
        p = problems(r)
        self.assertIn("Shirt", p)
        self.assertIn("is inside Body", p)
        self.assertIn("Poncho floats", p)
        good = cylinder("Tee", r=0.156, depth=0.6, seg=24, rings=6)
        r = self.ok("fit_check", objects=["Tee"], body="Body", kind="cloth")
        self.assertTrue(r["passed"], problems(r))


class Mechanisms(ToolCase):
    def test_wheel_rolls_without_skating(self):
        body = cube("Car", 1.0)
        wheel = cylinder("Wheel", r=0.33, depth=0.2, seg=24, rings=1)
        wheel.rotation_euler = (0, math.radians(90), 0)
        bpy.context.view_layer.update()
        bpy.ops.object.select_all(action="DESELECT")
        core.set_active(wheel)
        bpy.ops.object.transform_apply(rotation=True)
        r = self.ok("mechanism_add", kind="wheel", object="Wheel", driver="Car", forward="Y")
        self.assertEqual(r["axis"], "X")
        self.assertAlmostEqual(r["radius"], 0.33, places=2)
        self.assertLess(r["skate_percent"], 1.0)
        self.assertTrue(r["runs_without_python"])

    def test_hinge_limits_and_gear_ratio(self):
        door = cube("Door", 1.0)
        door.scale = (0.9, 0.05, 2.1)
        bpy.context.view_layer.update()
        r = self.ok("mechanism_add", kind="hinge", object="Door", axis="Z", limits=[0, 100], hinge_side="-X")
        self.assertAlmostEqual(r["pivot"][0], -0.45, places=2)
        door.rotation_euler.z = math.radians(170)
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        self.assertAlmostEqual(math.degrees(door.evaluated_get(dg).matrix_world.to_euler().z), 100, delta=0.5)
        a = cylinder("GearA", r=0.2, depth=0.05, seg=20, rings=1)
        b = cylinder("GearB", r=0.1, depth=0.05, seg=10, rings=1, loc=(0.3, 0, 0))
        r = self.ok("mechanism_add", kind="gear", object="GearB", driver="GearA", axis="Z", ratio=2.0)
        self.assertTrue(r["runs_without_python"])
        a.rotation_euler.z = 0.5
        bpy.context.scene.frame_set(bpy.context.scene.frame_current)
        fc = b.animation_data.drivers[0]
        self.assertTrue(fc.driver.is_valid, fc.driver.expression)
        self.assertAlmostEqual(b.rotation_euler.z, -1.0, places=3)


class Kits(ToolCase):
    def test_built_kit_passes_its_own_check(self):
        r = self.ok("create_wall_kit", name="Bunker", style="scifi")
        names = [p["object"] for p in r["pieces"]]
        self.assertEqual(len(names), 8)
        door = bpy.data.objects["Bunker_Wall_Door"]
        bm = bmesh.new()
        bm.from_mesh(door.data)
        self.assertTrue(all(e.is_manifold for e in bm.edges))   # closed solid with reveals
        bm.free()
        for o in bpy.data.objects:
            if o.get("mf_kit_piece"):
                o.location = (round(o.location.x * 2) / 2, 0, 0)
        c = self.ok("kit_check", objects=names, snap=0.5)
        self.assertTrue(c["passed"], problems(c))

    def test_off_grid_centred_and_mixed_pieces_fail(self):
        a = cube("Wall_A", 1.0)
        a.scale = (1.98, 0.15, 3.0)                     # 1.98 m, centred origin, unapplied scale
        b = cube("Wall_B", 1.0)
        b.scale = (2.0, 0.05, 3.0)
        b.rotation_euler.z = math.radians(37)
        r = self.ok("kit_check", objects=["Wall_A", "Wall_B"])
        p = problems(r)
        self.assertIn("off the 0.25 m snap grid", p)
        self.assertIn("not on a floor corner", p)
        self.assertIn("90-degree steps", p)
        self.assertIn("thickness differs", p)


class Levels(ToolCase):
    def test_corridor_too_narrow_and_too_low(self):
        floor = cube("Floor", 1.0)
        floor.scale = (10, 3, 0.1)
        floor.location = (0, 0, -0.05)
        wl = cube("WallL", 1.0, (0, -0.35, 1.5))
        wl.scale = (10, 0.1, 3)
        wr = cube("WallR", 1.0, (0, 0.35, 1.5))
        wr.scale = (10, 0.1, 3)
        roof = cube("Roof", 1.0, (2, 0, 1.75))
        roof.scale = (3, 3, 0.1)
        bpy.context.view_layer.update()
        r = self.ok("level_check", objects=["Floor"])
        p = problems(r)
        self.assertIn("narrower than the player", p) if r["blocked"] else self.assertIn("wide", p)
        self.assertIn("headroom", p)
        self.assertIn("PLAYER_START", p)

    def test_open_room_with_a_good_spawn_passes(self):
        floor = cube("Floor", 1.0)
        floor.scale = (12, 12, 0.1)
        floor.location = (0, 0, -0.05)
        e = bpy.data.objects.new("PLAYER_START", None)
        e.location = (0, 0, 0.1)
        bpy.context.scene.collection.objects.link(e)
        bpy.context.view_layer.update()
        r = self.ok("level_check", objects=["Floor"])
        self.assertTrue(r["passed"], problems(r))


class Toon(ToolCase):
    def test_toon_materials_outline_and_scene(self):
        o = cube("Hero", 1.8)
        mat = bpy.data.materials.new("Skin")
        mat.use_nodes = True
        mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.8, 0.5, 0.4, 1)
        o.data.materials.append(mat)
        r = self.ok("toon_setup", objects=["Hero"], bands=3, rim=True)
        names = [sl.material.name for sl in o.material_slots]
        self.assertEqual(names, ["Skin_Toon", "Toon_Outline"])
        nodes = bpy.data.materials["Skin_Toon"].node_tree.nodes
        ramp = next(n for n in nodes if n.type == "VALTORGB" and len(n.color_ramp.elements) == 4)
        self.assertEqual(ramp.color_ramp.interpolation, "CONSTANT")
        self.assertTrue(any(n.bl_idname == "ShaderNodeShaderToRGB" for n in nodes))
        tint = r["shadow_tints"]["Skin"]
        self.assertLess(sum(tint), 0.8 * (0.8 + 0.5 + 0.4))      # darker, never black
        self.assertGreater(min(tint), 0.0)
        mod = o.modifiers["Toon_Outline"]
        self.assertTrue(mod.use_flip_normals)
        self.assertEqual(mod.material_offset, 1)
        self.assertTrue(bpy.data.materials["Toon_Outline"].use_backface_culling)
        self.assertEqual(bpy.context.scene.view_settings.view_transform, "Standard")
        self.assertIn("EEVEE", bpy.context.scene.render.engine)


class Cameras(ToolCase):
    def test_orbit_rig_with_rack_focus_and_handheld(self):
        cube("Statue", 1.0, (0, 0, 0.5))
        cube("Vase", 0.3, (1.5, 1.0, 0.15))
        sc = bpy.context.scene
        sc.frame_start, sc.frame_end = 1, 96
        r = self.ok("camera_rig", kind="orbit", subject="Statue", amount=90, lens=85, handheld=1.0,
                    rack_focus=True, focus_to="Vase", rack_frames=12)
        cam = bpy.data.objects[r["camera"]]
        self.assertEqual(sc.camera, cam)
        self.assertTrue(cam.data.dof.use_dof)
        self.assertEqual(cam.constraints[0].type, "TRACK_TO")
        root = bpy.data.objects["ShotCam_ROOT"]
        sc.frame_set(96)
        self.assertAlmostEqual(math.degrees(root.rotation_euler.z), 90, delta=0.5)
        sc.frame_set(1)
        p1 = cam.matrix_world.translation.copy()
        sc.frame_set(48)
        self.assertGreater((cam.matrix_world.translation - p1).length, 0.5)
        aim = bpy.data.objects["ShotCam_AIM"]
        from modelforge.tools_motion import action_curves
        mods = [m for fc in action_curves(aim.animation_data.action) for m in fc.modifiers if m.type == "NOISE"]
        self.assertEqual(len(mods), 6)
        self.assertEqual(len({round(m.phase, 1) for m in mods}), 6)        # a different phase on every channel
        self.assertEqual(r["focus"], "ShotCam_FOCUS")
