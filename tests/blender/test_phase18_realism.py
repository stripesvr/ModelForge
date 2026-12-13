"""Phase 18 (0.10.0): realism. Strand fur on animals, anatomical people with strand hair and clean hems, imperfect
materials, daylight car lamps, and the photographic studio_shot."""
import os
import tempfile

import bpy

from helpers import ToolCase


def _principled(mat):
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


class Fur(ToolCase):
    def test_quadruped_grows_coloured_strand_fur(self):
        r = self.ok("create_creature", name="Fox", body_plan="quadruped", species="fox", size=0.7, fur_density=0.3)
        self.assertIn("fur", r)
        fur = bpy.data.objects[r["fur"]["object"]]
        self.assertEqual(fur.type, "CURVES")
        self.assertIn(fur.name, r["objects"])
        self.assertGreater(r["fur"]["strands"], 5000)
        self.assertEqual(fur.parent.name, r["body"])
        self.assertIn("fur_color", fur.data.attributes)
        mat = fur.data.materials[0]
        self.assertTrue(any(n.type == "BSDF_HAIR_PRINCIPLED" for n in mat.node_tree.nodes))
        # the coat is orange: the strands' mean colour has more red than blue
        import numpy as np
        col = np.empty(len(fur.data.points) * 4, dtype=np.float32)
        fur.data.attributes["fur_color"].data.foreach_get("color", col)
        col = col.reshape(-1, 4)
        self.assertGreater(col[:, 0].mean(), col[:, 2].mean() * 1.5)

    def test_fur_false_leaves_a_bare_skin(self):
        r = self.ok("create_creature", name="Cat", body_plan="quadruped", species="cat", size=0.45, fur=False)
        self.assertNotIn("fur", r)
        self.assertFalse(any(bpy.data.objects[n].type == "CURVES" for n in r["objects"]))

    def test_fur_length_scales_the_strands(self):
        a = self.ok("create_creature", name="A", body_plan="quadruped", species="dog", size=0.6, fur_density=0.3, fur_length=0.01)
        b = self.ok("create_creature", name="B", body_plan="quadruped", species="dog", size=0.6, fur_density=0.3, fur_length=0.04,
                    location=[2, 0, 0])
        self.assertAlmostEqual(a["fur"]["length"], 0.01, places=4)
        self.assertAlmostEqual(b["fur"]["length"], 0.04, places=4)

    def test_creature_eyes_have_a_clear_cornea(self):
        r = self.ok("create_creature", name="Wolf", body_plan="quadruped", species="wolf", size=0.9, fur=False)
        mats = {m.name for n in r["objects"] if bpy.data.objects[n].type == "MESH" for m in bpy.data.objects[n].data.materials if m}
        cornea = [m for m in mats if "Cornea" in m]
        self.assertTrue(cornea)
        self.assertGreater(_principled(bpy.data.materials[cornea[0]]).inputs["Transmission Weight"].default_value, 0.9)


class Person(ToolCase):
    def test_realistic_character_has_strand_hair_lids_and_clean_hems(self):
        r = self.ok("create_character", name="Hero", height=1.75, heads_tall=7.5, rig=False)
        names = r["objects"]
        strands = [n for n in names if bpy.data.objects[n].type == "CURVES"]
        self.assertEqual(len(strands), 1)
        face = bpy.data.objects["Hero_Face"]
        fm = [m.name for m in face.data.materials]
        self.assertTrue(any("Cornea" in m for m in fm))
        self.assertTrue(any("Lips" in m for m in fm))
        self.assertTrue(any(m.endswith("_Skin") for m in fm))          # eyelids
        self.assertGreater(r["total_tris"], 20000)                       # the 40000 default keeps the face
        # hems: the shirt is one connected region per side of the waist cut, and its border runs level
        body = bpy.data.objects["Hero"]
        me = body.data
        shirt = [i for i, m in enumerate(me.materials) if m.name.endswith("_Shirt")][0]
        trousers = [i for i, m in enumerate(me.materials) if m.name.endswith("_Trousers")][0]
        border_z = []
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(me)
        for e in bm.edges:
            ms = {f.material_index for f in e.link_faces}
            if ms == {shirt, trousers}:
                border_z.extend(v.co.z for v in e.verts)
        bm.free()
        self.assertTrue(border_z)
        self.assertLess(max(border_z) - min(border_z), 0.02)              # a level hem, not a zigzag

    def test_stylised_character_keeps_the_simple_face(self):
        r = self.ok("create_character", name="Toon", height=1.0, heads_tall=4.0, max_tris=3000, rig=False)
        self.assertFalse(any(bpy.data.objects[n].type == "CURVES" for n in r["objects"]))
        self.assertLessEqual(r["total_tris"], 3000)


class Surfaces(ToolCase):
    def test_presets_are_imperfect_unless_pristine(self):
        self.ok("create_primitive", type="cube", name="A")
        self.ok("create_primitive", type="cube", name="B", location=[3, 0, 0])
        self.ok("material_preset", name="Used", preset="painted_metal", assign_to=["A"])
        self.ok("material_preset", name="New", preset="painted_metal", assign_to=["B"], pristine=True)
        used = bpy.data.materials["Used"].node_tree
        new = bpy.data.materials["New"].node_tree
        self.assertTrue(any(n.type == "AMBIENT_OCCLUSION" for n in used.nodes))
        self.assertFalse(any(n.type == "AMBIENT_OCCLUSION" for n in new.nodes))
        self.assertTrue(_principled(bpy.data.materials["Used"]).inputs["Roughness"].links)

    def test_car_lamps_are_off_in_daylight_by_default(self):
        r = self.ok("create_vehicle", name="Car", kind="sedan")
        head = bpy.data.materials["Car_Headlight"]
        p = _principled(head)
        self.assertEqual(p.inputs["Emission Strength"].default_value, 0.0)
        self.assertGreater(p.inputs["Metallic"].default_value, 0.9)
        glass = bpy.data.materials["Car_Glass"]
        self.assertEqual(glass.get("mf_preset"), "glass")


class Photo(ToolCase):
    def test_studio_shot_photo_look(self):
        self.ok("create_primitive", type="uv_sphere", name="Ball", dimensions=[0.4, 0.4, 0.4])
        self.ok("material_preset", name="Chrome", preset="chrome", assign_to=["Ball"])
        out = os.path.join(tempfile.mkdtemp(), "shot.png")
        r = self.ok("studio_shot", filepath=out, resolution=[160, 120])
        self.assertEqual(r["look"], "photo")
        self.assertEqual(r["engine"], "cycles")
        self.assertTrue(os.path.isfile(out))
        sc = bpy.context.scene
        self.assertTrue(sc.view_settings.view_transform.startswith("AgX"))
        self.assertIsNotNone(sc.world.node_tree)
        self.assertTrue(any(n.type == "TEX_ENVIRONMENT" for n in sc.world.node_tree.nodes))
        self.assertTrue(sc.camera.data.dof.use_dof)

    def test_studio_shot_clean_look_is_the_old_fast_one(self):
        self.ok("create_primitive", type="cube", name="Box")
        out = os.path.join(tempfile.mkdtemp(), "clean.png")
        r = self.ok("studio_shot", filepath=out, resolution=[160, 120], look="clean")
        self.assertEqual(r["look"], "clean")
        self.assertEqual(r["engine"], "eevee")
        self.assertFalse(bpy.context.scene.camera.data.dof.use_dof)


class Anatomy(ToolCase):
    def test_smooth_union_is_closed_and_mirror_symmetric(self):
        import bmesh
        from modelforge import tools_beings as tb
        parts = [tb.S("a", (0, 0, 0.5), (0.4, 0.3, 0.5)), tb.Cap("a", (0.1, 0, 0.3), (0.3, -0.1, 0.0), 0.06, 0.03)]
        parts.append(tb.mx(parts[1]))
        ob = tb.sdf_fuse("Blend", parts, 0.01, 0.04)
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        self.assertEqual(sum(1 for e in bm.edges if not e.is_manifold), 0)
        self.assertGreater(bm.calc_volume(signed=True), 0.0)          # normals point out
        xs = [v.co.x for v in ob.data.vertices]
        self.assertAlmostEqual(min(xs), -max(xs), places=4)
        bm.free()

    def test_realistic_body_has_adult_shoulders_and_a_relaxed_arm(self):
        r = self.ok("create_character", name="Man", height=1.75, rig=True)
        ob = bpy.data.objects["Man"]
        band = [ob.matrix_world @ v.co for v in ob.data.vertices]
        z_sh = max(v.z for v in band) - 1.75 / 7.5 * 1.33
        at = [v for v in band if abs(v.z - (z_sh - 0.08)) < 0.02]
        width = max(v.x for v in at) - min(v.x for v in at)
        self.assertTrue(0.40 < width < 0.56, width)                   # shoulders across the deltoids, a real adult's
        arm = bpy.data.objects[r["armature"]].data.bones
        up = (arm["upper_arm.L"].tail_local - arm["upper_arm.L"].head_local).normalized()
        fo = (arm["forearm.L"].tail_local - arm["forearm.L"].head_local).normalized()
        self.assertLess(up.dot(fo), 0.995)                            # the elbow is a little bent, not locked straight

    def test_car_glass_sits_inboard_of_the_shoulder(self):
        self.ok("create_vehicle", name="Hatch", kind="hatchback")
        ob = bpy.data.objects["Hatch"]
        vs = [ob.matrix_world @ v.co for v in ob.data.vertices if abs((ob.matrix_world @ v.co).y) < 0.15]

        def half(z):
            return max(v.x for v in vs if abs(v.z - z) < 0.02)
        belt = 1.48 * 0.64
        self.assertGreater(half(belt - 0.03) - half(belt + 0.08), 0.04)
