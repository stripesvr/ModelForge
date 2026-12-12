"""Phase 15 (0.7.0): subject kits, mounting on surfaces, the automatic critic and the recipe guides."""
import bpy
from mathutils import Vector

from helpers import ToolCase
from modelforge import core, geo, tools_quality


def bbox(names):
    return core.world_bbox([bpy.data.objects[n] for n in names])


class Case(ToolCase):
    def setUp(self):
        super().setUp()
        sc = bpy.context.scene
        for k in ("mf_requirements",):
            if k in sc:
                del sc[k]
        sc.camera = None
        sc.animation_data_clear()


class Mounting(Case):
    def test_parts_mount_on_the_real_surface_with_no_gap(self):
        r = self.ok("create_housing", name="Radio", size=[0.30, 0.12, 0.17], corner_radius=0.03)
        self.assertAlmostEqual(r["lowest_z"], 0.0, places=4)
        self.assertAlmostEqual(r["dimensions"][0], 0.30, places=3)
        g = self.ok("create_grille", name="Grille", on="Radio", side="front", at=[0.33, 0.5], size=[0.14, 0.1])
        k = self.ok("create_knob", name="Dial", on="Radio", side="front", at=[0.75, 0.6], style="dial", radius=0.03)
        h = self.ok("create_handle", name="Handle", on="Radio", side="top", span=0.2, height=0.05)
        body_lo, body_hi = bbox(["Radio"])
        # front parts sit on the front face (y = -0.06) and stand out of it, not inside or floating ahead
        for nm in ("Grille", "Dial"):
            lo, hi = bbox([nm])
            self.assertLess(abs(hi.y - body_lo.y), 0.002, nm)
            self.assertLess(lo.y, body_lo.y, nm)
        lo, hi = bbox(["Handle"])
        self.assertLess(abs(lo.z - body_hi.z), 0.01)
        self.assertEqual(bpy.data.objects["Dial"].parent.name, "Radio")
        c = self.ok("critique", check_camera=False)
        self.assertFalse([i for i in c["issues"] if "float" in i["problem"]], c["issues"])
        self.assertGreaterEqual(c["score"], 90, c["issues"])

    def test_at_outside_the_surface_explains_itself(self):
        self.ok("create_housing", name="Box", size=[0.2, 0.2, 0.2])
        r = self.call("create_knob", name="K", on="Box", side="front", at=[1.6, 0.5], radius=0.02)
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["code"], "MISSED_SURFACE")
        self.assertIn("at", r["error"]["hint"])

    def test_snap_to_surface_closes_a_gap_and_sits_on_the_ground(self):
        self.ok("create_primitive", type="cube", name="Base", dimensions=[1, 1, 1])
        self.ok("create_primitive", type="uv_sphere", name="Ball", dimensions=[0.4, 0.4, 0.4], location=[0, 0, 1.5])
        r = self.ok("snap_to_surface", object="Ball", target="Base", direction=[0, 0, -1], embed=0.01)
        lo, _hi = bbox(["Ball"])
        self.assertAlmostEqual(lo.z, 0.99, delta=0.003)
        bpy.data.objects["Base"].location.z += 0.3
        bpy.context.view_layer.update()
        r = self.ok("snap_to_surface", object="Base", with_children=False)
        self.assertEqual(r["onto"], "the ground (z = 0)")
        lo, _hi = bbox(["Base"])
        self.assertAlmostEqual(lo.z, 0.0, places=4)

    def test_surface_panel_follows_a_curved_surface(self):
        self.ok("create_primitive", type="uv_sphere", name="S", dimensions=[1, 1, 1], location=[0, 0, 0], origin="center")
        self.ok("shade", object="S", mode="smooth")
        r = self.ok("surface_panel", name="P", on="S", side="front", size=[0.4, 0.3], offset=0.002, normal="side")
        self.assertGreater(r["faces"], 20)
        bvh = geo.bvh_of(bpy.data.objects["S"])
        p = bpy.data.objects["P"]
        far = 0.0
        for v in p.data.vertices:
            w = p.matrix_world @ v.co
            _loc, _n, _i, d = bvh.find_nearest(w)
            far = max(far, d)
        self.assertLess(far, 0.02)          # stays on the sphere instead of being a flat card


class Kits(Case):
    def test_vehicle_is_finished_and_on_its_wheels(self):
        r = self.ok("create_vehicle", name="Hatch", kind="hatchback", size=[3.6, 1.6, 1.5], color=[0.75, 0.05, 0.04])
        self.assertAlmostEqual(r["lowest_z"], 0.0, places=3)
        self.assertGreater(r["body_clearance"], 0.08)
        self.assertEqual(sum(1 for n in r["objects"] if "Wheel" in n), 4)
        self.assertGreater(r["glass_faces"], 100)
        lo, hi = bbox([n for n in r["objects"] if bpy.data.objects[n].type == "MESH"])
        self.assertAlmostEqual(hi.y - lo.y, 3.6, delta=0.1)
        self.assertAlmostEqual(hi.z - lo.z, 1.5, delta=0.05)
        mats = {m.name for o in r["objects"] for m in bpy.data.objects[o].data.materials if m}
        self.assertTrue(any("Glass" in m for m in mats) and any("Headlight" in m for m in mats))
        c = self.ok("critique", check_camera=False)
        self.assertFalse([i for i in c["issues"] if i["severity"] == "high"], c["issues"])

    def test_every_vehicle_kind_builds(self):
        for i, k in enumerate(("sedan", "coupe", "suv", "van", "pickup")):
            r = self.ok("create_vehicle", name="V%d" % i, kind=k, location=[i * 3.0, 0, 0], detail=16)
            self.assertAlmostEqual(r["lowest_z"], 0.0, places=3, msg=k)

    def test_character_has_proportions_rig_and_walk(self):
        r = self.ok("create_character", name="Hero", height=1.0, heads_tall=5.5, max_tris=2600, walk=True)
        self.assertLessEqual(r["body_tris"], 2700)
        self.assertGreaterEqual(r["bones"], 9)
        self.assertEqual(r["bind"], "smooth")
        body = bpy.data.objects["Hero"]
        self.assertTrue(any(m.type == "ARMATURE" and m.object for m in body.modifiers))
        self.assertEqual(len(body.data.materials), 4)          # skin, shirt, trousers, shoes
        arm = bpy.data.objects[r["armature"]]
        self.assertIsNotNone(arm.animation_data and arm.animation_data.action)
        self.assertEqual(bpy.context.scene.frame_end - bpy.context.scene.frame_start + 1, 24)
        bpy.context.scene.frame_set(1)
        self.assertAlmostEqual(r["dimensions"][2], 1.0, delta=0.06)
        # the head is joined to the body by a neck: no detached pieces in the body mesh
        c = self.ok("critique", objects=["Hero"], check_camera=False, expect_ground=False)
        self.assertFalse([i for i in c["issues"] if "float" in i["problem"]], c["issues"])

    def test_creatures(self):
        r = self.ok("create_creature", name="Toad", body_plan="toad", size=0.4)
        self.assertGreater(r["body_tris"], 8000)
        self.assertAlmostEqual(r["lowest_z"], 0.0, places=4)
        self.assertAlmostEqual(r["dimensions"][1], 0.4, delta=0.08)
        body = bpy.data.objects["Toad"]
        self.assertIn("belly", body.data.color_attributes)
        xs = [v.co.x for v in body.data.vertices]
        self.assertAlmostEqual(max(xs), -min(xs), delta=0.01)   # symmetric
        r = self.ok("create_creature", name="Dog", body_plan="quadruped", size=0.9, location=[1.5, 0, 0], max_tris=8000)
        self.assertLessEqual(r["body_tris"], 8100)
        self.assertEqual(r["species"], "dog")

    def test_quadruped_species(self):
        import time
        t = time.time()
        r = self.ok("create_creature", name="Fox", body_plan="quadruped", species="fox", size=0.7, location=[0, 0, 0])
        self.assertLess(time.time() - t, 60)                     # parts are fused in seconds, not minutes
        self.assertAlmostEqual(r["lowest_z"], 0.0, places=4)
        self.assertGreater(r["dimensions"][1], 0.95)             # the big tail adds to the 0.7 m body
        body = bpy.data.objects["Fox"]
        me = body.data
        self.assertIn("coat", me.color_attributes)
        self.assertTrue(me.has_custom_normals)                   # smooth normals from the dense mesh
        xs = [v.co.x for v in me.vertices]
        self.assertAlmostEqual(max(xs), -min(xs), delta=0.01)    # symmetric
        col = me.color_attributes["coat"].data
        mw = body.matrix_world
        pts = [(mw @ v.co, i) for i, v in enumerate(me.vertices)]
        tip = max(pts, key=lambda p: p[0].y)[1]
        paw = min(pts, key=lambda p: p[0].z)[1]
        back = max((p for p in pts if abs(p[0].y) < 0.03), key=lambda p: p[0].z)[1]
        self.assertGreater(min(col[tip].color[:3]), 0.5, "white tail tip")
        self.assertLess(max(col[paw].color[:3]), 0.08, "dark socks")
        c = col[back].color
        self.assertGreater(c[0], c[2] * 4, "orange back")
        # ears stand well above the head, eyes have vertical slit pupils, the nose is its own glossy material
        self.assertGreater(r["dimensions"][2], 0.5)
        self.assertIn("Fox_Nose", [m.name for m in me.materials])
        self.assertTrue(any(p.material_index == 1 for p in me.polygons))
        crit = self.ok("critique", objects=r["objects"], check_camera=False)
        self.assertFalse([i for i in crit["issues"] if "float" in i["problem"] or "ground" in i["problem"]], crit["issues"])
        for i, sp in enumerate(("wolf", "cat", "bear")):
            r = self.ok("create_creature", name=sp.title(), body_plan="quadruped", species=sp, size=0.7, location=[2 + i * 1.5, 0, 0],
                        max_tris=6000)
            self.assertEqual(r["species"], sp)
            self.assertAlmostEqual(r["lowest_z"], 0.0, places=4)
            self.assertLessEqual(r["body_tris"], 6100)
        # overrides: a plain dog with a bushy tail and pointed ears, no markings
        r = self.ok("create_creature", name="Mutt", body_plan="quadruped", species="dog", size=0.7, location=[0, 3, 0],
                    tail_style="bushy", ear_style="pointed", markings=False, color=[0.2, 0.2, 0.2], max_tris=6000)
        cols = bpy.data.objects["Mutt"].data.color_attributes["coat"].data
        self.assertLess(max(max(c.color[:3]) for c in cols), 0.2)    # one colour, no white markings

    def test_furniture_and_containers(self):
        r = self.ok("create_furniture", name="Shelf", kind="bookcase", size=[0.9, 0.3, 2.0], shelves=4)
        self.assertAlmostEqual(r["dimensions"][2], 2.0, delta=0.01)
        self.assertEqual(sum(1 for n in r["objects"] if "Shelf_Shelf_" in n), 4)
        self.assertIn("Shelf_Books", r["objects"])
        books = bpy.data.objects["Shelf_Books"]
        self.assertGreater(len(books.data.materials), 4)
        r = self.ok("create_furniture", name="Chest", kind="drawers", size=[0.8, 0.45, 0.9], location=[2, 0, 0])
        self.assertEqual(sum(1 for n in r["objects"] if n.endswith("_Knob")), 4)
        r = self.ok("create_furniture", name="T", kind="table", size=[1.2, 0.7, 0.75], location=[4, 0, 0])
        self.assertAlmostEqual(r["lowest_z"], 0.0, places=4)
        r = self.ok("create_container", name="Barrel", kind="barrel", height=0.9, radius=0.28, location=[6, 0, 0])
        self.assertAlmostEqual(r["lowest_z"], 0.0, places=4)
        self.assertIn("Barrel_Hoops", r["objects"])
        r = self.ok("create_container", name="Crate", kind="crate", height=0.5, radius=0.3, location=[7, 0, 0])
        self.assertAlmostEqual(r["lowest_z"], 0.0, places=4)

    def test_kits_undo_in_one_step(self):
        before = set(bpy.data.objects.keys())
        resp = self.call("create_furniture", name="Undo", kind="table", size=[1, 0.6, 0.7])
        self.assertTrue(resp["ok"])
        self.assertTrue(set(bpy.data.objects.keys()) - before)
        self.ok("restore", checkpoint_id=resp["checkpoint_id"], remove_new_objects=True)
        self.assertEqual(set(bpy.data.objects.keys()), before)


class BuilderFindings(Case):
    """Found by the 0.7.0 benchmark builders: each was a reason a small model took a kit apart."""

    def test_character_triangle_budget_covers_face_and_hair(self):
        r = self.ok("create_character", name="Lo", height=1.0, max_tris=3000)
        self.assertLessEqual(r["total_tris"], 3000)
        self.assertIn("Lo_Face", r["objects"])
        self.assertIn("Lo_Hair", r["objects"])

    def test_every_character_part_is_skinned_and_follows_the_head(self):
        r = self.ok("create_character", name="Sk", height=1.0, max_tris=3000, walk=True)
        meshes = [bpy.data.objects[n] for n in r["objects"] if bpy.data.objects[n].type == "MESH"]
        for ob in meshes:
            self.assertTrue(any(m.type == "ARMATURE" and m.object for m in ob.modifiers), ob.name)
            self.assertEqual(ob.parent_type, "OBJECT", ob.name)
        sc = bpy.context.scene
        face = bpy.data.objects["Sk_Face"]

        def top(f):
            sc.frame_set(f)
            e = face.evaluated_get(bpy.context.evaluated_depsgraph_get())
            me = e.to_mesh()
            z = max((e.matrix_world @ v.co).z for v in me.vertices)
            e.to_mesh_clear()
            return z
        self.assertGreater(top(1), 0.8, "the face stays on the head")
        self.assertGreater(top(7), 0.8)

    def test_requirements_mark_takes_several_at_once(self):
        self.ok("requirements", action="set", request="a box", items=[{"text": "red"}, {"text": "big"}, {"text": "round"}])
        self.ok("requirements", action="mark", items=[{"id": "R1", "status": "met", "evidence": "red in render"},
                                                      {"id": "R2", "status": "partly", "evidence": "medium"}])
        r = self.ok("requirements", action="mark", id="R3", status="not met", evidence="square")
        st = {it["id"]: it["status"] for it in r["items"]}
        self.assertEqual(st, {"R1": "met", "R2": "partly", "R3": "not met"})
        self.fails("requirements", "NOT_FOUND", action="mark", items=[{"id": "R9", "status": "met"}])

    def test_vehicle_takes_the_longer_side_as_length(self):
        r = self.ok("create_vehicle", name="Car", kind="hatchback", size=[1.6, 3.6, 1.5])
        self.assertAlmostEqual(r["dimensions"][1], 3.6, delta=0.15)
        self.assertIn("swapped", r["note"])

    def test_every_grille_style_is_a_closed_mesh(self):
        import bmesh
        self.ok("create_housing", name="Box", size=[0.3, 0.12, 0.17])
        for st in ("slats_horizontal", "slats_vertical", "bars", "holes"):
            self.ok("create_grille", name="G_" + st, on="Box", side="front", style=st, size=[0.12, 0.09])
            bm = bmesh.new()
            bm.from_mesh(bpy.data.objects["G_" + st].data)
            bad = sum(1 for e in bm.edges if not e.is_manifold)
            bm.free()
            self.assertEqual(bad, 0, st)


class Critic(Case):
    def test_it_finds_the_common_flaws_with_fixes(self):
        self.ok("create_primitive", type="cube", name="Body", dimensions=[0.3, 0.12, 0.18], location=[0, 0, 0.01])
        self.ok("create_primitive", type="cube", name="Handle", dimensions=[0.2, 0.02, 0.02], location=[0, 0, 0.23])
        c = self.ok("critique", check_camera=False)
        probs = " | ".join(i["problem"] for i in c["issues"])
        self.assertIn("floats", probs)
        self.assertIn("float free", probs)
        self.assertIn("raw primitives", probs)
        self.assertIn("no material", probs)
        for i in c["issues"]:
            self.assertIn("fix", i)
        fix = next(i for i in c["issues"] if "float free" in i["problem"])["fix"]
        self.assertEqual(fix["tool"], "snap_to_surface")
        self.assertLess(c["score"], 50)

    def test_it_reports_a_small_subject_in_camera(self):
        self.ok("create_housing", name="Tiny", size=[0.1, 0.1, 0.1])
        self.ok("camera_create", name="Cam", location=[0, -8, 1], look_at=[0, 0, 0.05])
        c = self.ok("critique")
        self.assertTrue(any("fills only" in i["problem"] for i in c["issues"]), c["issues"])


class Guides(Case):
    def test_recipes_exist_and_name_real_tools(self):
        for topic in ("kits", "common_flaws", "hard_surface_prop", "vehicle", "character", "creature", "furniture", "container"):
            r = self.ok("guide", topic=topic)
            self.assertGreater(len(r["text"]), 300, topic)
        start = self.ok("guide", topic="start")["text"]
        self.assertIn("KITS FIRST", start)
        self.assertIn("critique", start)
        import re
        names = set(core.TOOLS)
        for topic, text in tools_quality.GUIDES.items():
            for word in set(re.findall(r"\b(create_[a-z_]+|snap_to_surface|surface_panel|critique)\b", text)):
                self.assertIn(word, names, "%s mentions unknown tool %s" % (topic, word))
