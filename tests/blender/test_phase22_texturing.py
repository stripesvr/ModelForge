"""Phase 22 (0.15.0): texturing. Blood in three states on surfaces that take it differently, wounds through their
layers, bruises by age, scars without pores, grime where it collects, texture memory on paper, the five review passes,
weapons against reality, the weapon finishes and blood looks, and the handbook's material values."""
import bpy
import numpy as np

from helpers import ToolCase
from modelforge import core
from modelforge import tools_pbr as pbr
from modelforge import tools_texture as tex


def problems(r):
    return " | ".join(i["problem"] for i in r["issues"])


def maps(name):
    o = bpy.data.objects[name]
    m = [s.material for s in o.material_slots if s.material][0]
    hs = pbr.pbr_set(m)
    return o, {ch: tex.read(img) for ch, img in hs.items()}, hs


def texels(name):
    """World positions of the covered texels and the maps there."""
    o, arr, hs = maps(name)
    w, h = hs["base_color"].size
    tm = tex.texel_map(o, w, h)
    v = tm["valid"]
    return tm["pos"][v], {ch: a[v] for ch, a in arr.items()}


def is_blood(col):
    return (col[:, 0] > 0.12) & (col[:, 1] < 0.12) & (col[:, 0] > 2.5 * col[:, 1] + 0.05)


class Blood(ToolCase):
    def floor(self, name="Floor"):
        self.ok("create_primitive", type="plane", name=name, dimensions=[1, 1, 1])
        return name

    def wall(self, name="Wall"):
        self.ok("create_primitive", type="cube", name=name, dimensions=[1, 0.2, 1])
        return name

    def test_a_pool_on_the_ground_is_red_glossy_and_not_metal_and_dry_is_dark_and_matte(self):
        self.floor()
        r = self.ok("blood_paint", object="Floor", points=[[0, 0, 0]], pattern="pool", size=0.15, texture_size=512)
        self.assertEqual(r["surface"], "ground")
        self.assertTrue(r["made_pbr_set"] and r["made_uvs"])
        P, m = texels("Floor")
        centre = np.linalg.norm(P[:, :2], axis=1) < 0.06
        self.assertTrue(is_blood(m["base_color"][centre]).mean() > 0.9)
        self.assertLess(float(m["roughness"][centre, 0].mean()), 0.4)
        self.assertLess(float(m["metallic"][centre, 0].max()), 0.05)
        self.assertGreater(float(m["height"][centre, 0].mean()), 0.5)                 # a raised film
        self.assertTrue(np.all(m["base_color"][np.linalg.norm(P[:, :2], axis=1) > 0.3, 1] > 0.5))   # nothing far away
        self.ok("blood_paint", object="Floor", points=[[0.3, 0.3, 0]], pattern="pool", size=0.1, state="dry")
        P, m = texels("Floor")
        dry = np.linalg.norm(P[:, :2] - 0.3, axis=1) < 0.04
        self.assertGreater(float(m["roughness"][dry, 0].mean()), 0.55)
        self.assertLess(float((m["base_color"][dry, :3] @ [0.2126, 0.7152, 0.0722]).mean()), 0.12)

    def test_a_drip_runs_down_a_wall_and_a_drop_on_the_level_stays_put(self):
        self.wall()
        r = self.ok("blood_paint", object="Wall", points=[[0, -0.1, 0.8]], pattern="drip", length=0.15, size=0.006, texture_size=1024)
        self.assertEqual(r["runs"], 1)
        P, m = texels("Wall")
        red = is_blood(m["base_color"])
        self.assertLess(float(P[red, 2].min()), 0.8 - 0.1)                            # it ran down
        self.assertLess(float(np.ptp(P[red, 0])), 0.03)                               # and stayed a narrow run
        self.wall("Table")
        bpy.data.objects["Table"].location.x = 3
        r = self.ok("blood_paint", object="Table", points=[[3, 0, 1.0]], pattern="drip", length=0.15, size=0.006, texture_size=1024)
        self.assertEqual(r["runs"], 0)
        self.assertIn("note_drip", r)

    def test_spatter_flies_the_way_it_was_thrown_with_long_drops_far_out(self):
        self.floor()
        r = self.ok("blood_paint", object="Floor", points=[[-0.3, 0, 0]], pattern="spatter", direction=[1, 0, 0], size=0.35,
                    count=60, texture_size=1024)
        self.assertGreaterEqual(r["drops"], 60)
        P, m = texels("Floor")
        red = is_blood(m["base_color"])
        self.assertGreater(red.sum(), 50)
        self.assertGreater(float(P[red, 0].mean()), -0.3 + 0.05)                     # downrange of the source
        self.assertEqual(r["source"], [-0.3, 0.0, 0.0])

    def test_each_surface_takes_blood_its_own_way(self):
        self.ok("create_primitive", type="plane", name="Shirt", dimensions=[0.6, 0.6, 1])
        self.ok("create_primitive", type="plane", name="Knife", dimensions=[0.6, 0.6, 1], location=[2, 0, 0])
        rc = self.ok("blood_paint", object="Shirt", points=[[0, 0, 0]], pattern="drop", size=0.03, texture_size=512)
        rm = self.ok("blood_paint", object="Knife", points=[[2, 0, 0]], pattern="drop", size=0.03, texture_size=512)
        self.assertEqual((rc["surface"], rm["surface"]), ("cloth", "metal"))
        self.assertGreater(rc["roughness"], rm["roughness"])                           # cloth soaks it matte, metal beads it glossy
        P, m = texels("Shirt")
        d = np.linalg.norm(P[:, :2], axis=1)
        ring = (d > 0.036) & (d < 0.05)                                                # the soft wicking edge and halo reach past the drop
        self.assertLess(float(m["base_color"][ring, 1].mean()), 0.595)
        P2, m2 = texels("Knife")
        d2 = np.linalg.norm(P2[:, :2] - [2, 0], axis=1)
        self.assertGreater(float(m2["base_color"][(d2 > 0.036) & (d2 < 0.05), 1].mean()), 0.59)   # metal: a crisp edge

    def test_smear_wipe_and_trail_need_a_path(self):
        self.floor()
        self.fails("blood_paint", "MISSING_ARGUMENT", object="Floor", points=[[0, 0, 0]], pattern="smear")
        r = self.ok("blood_paint", object="Floor", points=[[-0.3, 0, 0], [0.3, 0, 0]], pattern="wipe", texture_size=512)
        self.assertGreater(r["texels"], 100)
        r = self.ok("blood_paint", object="Floor", points=[[-0.4, -0.3, 0], [0.4, -0.3, 0]], pattern="trail", spacing=0.1, texture_size=512)
        self.assertGreaterEqual(r["drops"], 8)


class OnRealMaterials(ToolCase):
    def test_painting_keeps_a_procedural_look_and_each_material_keeps_its_own_maps(self):
        self.ok("create_primitive", type="cube", name="Box", dimensions=[0.5, 0.5, 0.5])
        self.ok("material_preset", name="Planks", preset="wood", assign_to="Box")
        r = self.ok("grime_paint", object="Box", kind="dust", amount=0.5, texture_size=512)
        self.assertIn("baked", r["note"])
        _P, m = texels("Box")
        self.assertGreater(float(m["base_color"][:, 0].std()), 0.02)                   # the grain survived, not one flat colour
        # two materials on one mesh: the mark goes to the material under it, the other keeps its own colour
        self.ok("create_primitive", type="cube", name="Two", dimensions=[0.5, 0.5, 0.5], location=[2, 0, 0])
        self.ok("material_create", name="Top_Paint", base_color=[0.1, 0.3, 0.8, 1], assign_to="Two")
        self.ok("material_create", name="Bottom_Skin", base_color=[0.85, 0.65, 0.55, 1])
        o = bpy.data.objects["Two"]
        o.data.materials.append(bpy.data.materials["Bottom_Skin"])
        for p in o.data.polygons:
            p.material_index = 1 if p.center.z < 0.01 else 0
        self.ok("uv_unwrap", object="Two", method="smart_project")
        a = self.ok("blood_paint", object="Two", points=[[2, 0, 0]], pattern="drop", size=0.03, texture_size=512)
        self.assertEqual(a["material"], "Bottom_Skin")
        b = self.ok("blood_paint", object="Two", points=[[2, 0, 0.5]], pattern="drop", size=0.03)
        self.assertEqual(b["material"], "Top_Paint")
        sets = {m.name: pbr.pbr_set(m) for m in o.data.materials}
        self.assertNotEqual(sets["Bottom_Skin"]["base_color"], sets["Top_Paint"]["base_color"])
        skin = tex.read(sets["Bottom_Skin"]["base_color"])
        tm = tex.texel_map(o, *sets["Bottom_Skin"]["base_color"].size)
        fm = np.array([p.material_index for p in o.data.polygons])
        mine = tm["valid"] & (fm[tm["face"]] == [i for i, m in enumerate(o.data.materials) if m.name == "Bottom_Skin"][0])
        self.assertGreater(float(np.median(skin[mine][:, 0])), 0.7)                     # still skin, not black or blue


class Wounds(ToolCase):
    def arm(self):
        self.ok("create_primitive", type="cylinder", name="Arm", dimensions=[0.1, 0.1, 0.5], segments=48)
        return "Arm"

    def test_a_deep_cut_shows_its_layers_and_bleeds_and_a_scratch_does_not(self):
        self.arm()
        r = self.ok("wound_paint", object="Arm", points=[[0, -0.05, 0.35], [0, -0.05, 0.2]], kind="cut", depth=0.012, width=0.012,
                    texture_size=2048)
        self.assertIn("fat", r["layers_reached"])
        self.assertIn("blood_run_m", r)
        P, m = texels("Arm")
        c = m["base_color"]
        fat = (c[:, 0] > 0.8) & (c[:, 1] > 0.68) & (c[:, 2] < 0.6)
        self.assertGreater(fat.sum(), 5)                                               # yellow fat on the wall
        opening = (np.abs(P[:, 0]) < 0.002) & (P[:, 1] < 0) & (P[:, 2] > 0.25) & (P[:, 2] < 0.3)
        self.assertLess(float(m["height"][opening, 0].mean()), 0.5)                    # a hole, not a sticker
        self.ok("wound_paint", object="Arm", points=[[0, 0.05, 0.35], [0, 0.05, 0.25]], kind="graze", depth=0.0005, width=0.02)
        r = self.ok("wound_paint", object="Arm", points=[[0.05, 0, 0.4], [0.05, 0, 0.3]], kind="cut", depth=0.0008, width=0.003)
        self.assertNotIn("blood_run_m", r)                                             # the dermis was not reached
        self.assertEqual(r["layers_reached"], ["epidermis"])

    def test_bruise_colour_follows_its_age(self):
        self.arm()
        self.ok("material_create", name="Skin", base_color=[0.85, 0.66, 0.55, 1], assign_to="Arm")
        young = self.ok("wound_paint", object="Arm", points=[[0, -0.05, 0.3]], kind="bruise", age_days=3, width=0.04, texture_size=1024)
        old = self.ok("wound_paint", object="Arm", points=[[0, 0.05, 0.3]], kind="bruise", age_days=9, width=0.04)
        self.assertEqual((young["colour_stage"], old["colour_stage"]), ("dark blue-violet", "green"))
        P, m = texels("Arm")
        c = m["base_color"]
        y = np.linalg.norm(P - [0, -0.05, 0.3], axis=1) < 0.008
        o = np.linalg.norm(P - [0, 0.05, 0.3], axis=1) < 0.03
        ring = o & (np.linalg.norm(P - [0, 0.05, 0.3], axis=1) > 0.012)
        self.assertGreater(float(c[y, 2].mean() / c[y, 1].mean()), 0.95)              # violet: blue holds up against green
        self.assertGreater(float(c[ring, 1].mean() / c[ring, 2].mean()), 1.15)         # older: a green-yellow fringe

    def test_a_scar_has_no_pores_and_a_burn_chars(self):
        self.arm()
        self.ok("pbr_create", object="Arm", size=1024)
        self.ok("uv_unwrap", object="Arm", method="smart_project")
        o, arr, hs = maps("Arm")
        rng = np.random.default_rng(3)
        h = arr["height"]
        h[..., :3] = (0.5 + rng.normal(0, 0.03, h.shape[:2]))[..., None]               # pores everywhere
        tex.write(hs["height"], h)
        self.ok("wound_paint", object="Arm", points=[[0, -0.05, 0.4], [0, -0.05, 0.25]], kind="scar", width=0.012)
        P, m = texels("Arm")
        inside = (np.abs(P[:, 0]) < 0.002) & (P[:, 1] < 0) & (P[:, 2] > 0.3) & (P[:, 2] < 0.35)
        outside = (np.abs(P[:, 0]) > 0.03) & (P[:, 1] < 0) & (P[:, 2] > 0.3) & (P[:, 2] < 0.35)
        self.assertLess(float(m["height"][inside, 0].std()), 0.5 * float(m["height"][outside, 0].std()))
        r = self.ok("wound_paint", object="Arm", points=[[0, 0.05, 0.2]], kind="burn", burn_degree=4, width=0.05)
        self.assertIn("char", r["look"])
        P, m = texels("Arm")
        core_ = np.linalg.norm(P - [0, 0.05, 0.2], axis=1) < 0.008
        self.assertLess(float((m["base_color"][core_, :3] @ [0.2126, 0.7152, 0.0722]).mean()), 0.2)
        self.assertGreater(float(m["roughness"][core_, 0].mean()), 0.7)


class Grime(ToolCase):
    def box(self, name="Crate", **mat):
        self.ok("create_primitive", type="cube", name=name, dimensions=[0.6, 0.6, 0.6])
        if mat:
            self.ok("material_create", name=name + "_mat", assign_to=name, **mat)
        return name

    def test_dust_settles_on_top(self):
        self.box()
        self.ok("grime_paint", object="Crate", kind="dust", amount=0.8, texture_size=512)
        P, m = texels("Crate")
        top = P[:, 2] > 0.599
        side = (P[:, 2] > 0.1) & (P[:, 2] < 0.5) & (np.abs(P[:, 1] + 0.3) < 0.001)
        rough = m["roughness"][:, 0] - 0.6                                             # dust is matte: roughness rises toward 0.95
        self.assertGreater(float(rough[top].mean()), 0.1)
        self.assertGreater(float(rough[top].mean()), 3 * float(rough[side].mean()) + 0.02)

    def test_rust_is_not_metal_and_heat_needs_a_source(self):
        self.box("Tank", base_color=[0.75, 0.75, 0.76, 1], metallic=1.0, roughness=0.35)
        r = self.ok("grime_paint", object="Tank", kind="rust", where="all", amount=0.9, texture_size=512)
        self.assertGreater(r["zones"]["crust"], 0)
        _P, m = texels("Tank")
        crust = m["roughness"][:, 0] > 0.8
        self.assertTrue(crust.any())
        self.assertLess(float(m["metallic"][crust, 0].mean()), 0.2)
        self.fails("grime_paint", "MISSING_ARGUMENT", object="Tank", kind="heat_tint")
        r = self.ok("grime_paint", object="Tank", kind="heat_tint", points=[[0, -0.3, 0.3]], radius=0.2)
        self.assertEqual(r["bands"][0], "grey 332 C+")

    def test_hand_wear_polishes_and_wears_a_finish_through_to_steel(self):
        self.box("Slide", base_color=[0.12, 0.13, 0.15, 1], metallic=0.0, roughness=0.3)
        bpy.data.materials["Slide_mat"].name = "Slide_blued"
        r = self.ok("grime_paint", object="Slide", kind="hand_wear", points=[[0.3, 0, 0.6], [0.3, 0.3, 0.6]], radius=0.15, amount=1.0, texture_size=512)
        self.assertGreater(r.get("bare_metal_texels", 0), 0)
        _P, m = texels("Slide")
        self.assertGreater(float(m["metallic"][:, 0].max()), 0.5)
        self.assertLess(float(m["roughness"][:, 0].min()), 0.25)


class Budget(ToolCase):
    def test_memory_formats_and_packing(self):
        self.ok("create_primitive", type="cube", name="Prop")
        self.ok("uv_unwrap", object="Prop", method="smart_project")
        self.ok("pbr_create", object="Prop", size=1024)
        r = self.ok("texture_budget", objects=["Prop"], engine="unreal")
        fm = {row["map"]: row for row in r["maps"]}
        self.assertEqual(fm["normal"]["format"], "BC5")
        self.assertIn("DirectX", fm["normal"]["import"]["compression"])
        self.assertEqual(fm["colour"]["format"], "BC1")
        self.assertAlmostEqual(fm["normal"]["mb"], 1.33, delta=0.01)                   # 1024 x 1024 x 1 B x 1.33
        self.assertAlmostEqual(r["total_mb"], sum(x["mb"] for x in r["maps"]), delta=0.02)
        self.assertIn("separate grey maps", problems(r))
        self.assertFalse(fm["normal"]["import"]["srgb"])
        r = self.ok("texture_budget", objects=["Prop"], budget_mb=2)
        self.assertIn("over the budget", problems(r))
        r = self.ok("texture_budget", objects=["Prop"], platform="mobile")
        self.assertTrue(r["maps"][0]["format"].startswith("ASTC"))


class Review(ToolCase):
    def test_a_flat_set_fails_story_and_scale_and_a_flipped_normal_map_fails_technical(self):
        self.ok("create_primitive", type="cube", name="Prop", dimensions=[0.5, 0.5, 0.5])
        self.ok("uv_unwrap", object="Prop", method="smart_project")
        self.ok("pbr_create", object="Prop", size=512, roughness=0.6)
        r = self.ok("texture_review", objects=["Prop"])
        self.assertEqual(set(r["score_sheet"]), {"identity", "value", "scale", "story", "technical", "delivery"})
        self.assertIn("no wear", problems(r))
        self.assertLessEqual(r["score_sheet"]["story"], 4)
        # paint a bump into height, rebuild the normal map, then flip its green channel as a DirectX map would be
        self.ok("texture_paint", object="Prop", points=[[0, -0.25, 0.25]], radius=0.1, height=0.9, hardness=0.2)
        o, arr, hs = maps("Prop")
        n = arr["normal"]
        n[..., 1] = 1.0 - n[..., 1]
        tex.write(hs["normal"], n)
        r = self.ok("texture_review", objects=["Prop"])
        self.assertIn("green channel inverted", problems(r))
        self.assertEqual(r["fix_first"], "technical")

    def test_grime_that_follows_the_form_gives_it_a_story(self):
        self.ok("create_primitive", type="cylinder", name="Barrel", dimensions=[0.5, 0.5, 0.8], segments=32)
        self.ok("grime_paint", object="Barrel", kind="grime", amount=0.9, texture_size=512)
        self.ok("grime_paint", object="Barrel", kind="mud", amount=0.9)
        r = self.ok("texture_review", objects=["Barrel"])
        self.assertNotIn("one flat surface", problems(r))


class Weapons(ToolCase):
    def pistol(self, scale=1.0, slide_mat="Slide_Steel"):
        s = scale
        self.ok("create_primitive", type="cube", name="Pistol_Slide", dimensions=[0.03 * s, 0.20 * s, 0.035 * s], location=[0, 0, 0.1 * s])
        self.ok("create_primitive", type="cube", name="Pistol_Grip", dimensions=[0.03 * s, 0.05 * s, 0.11 * s], location=[0, 0.07 * s, 0])
        self.ok("material_create", name=slide_mat, base_color=[0.75, 0.75, 0.76, 1], metallic=1, roughness=0.5, assign_to="Pistol_Slide")
        self.ok("material_create", name="Grip_Polymer", base_color=[0.2, 0.2, 0.2, 1], metallic=0, roughness=0.5, assign_to="Pistol_Grip")

    def test_a_real_size_pistol_passes_scale_and_a_double_size_one_fails(self):
        self.pistol()
        r = self.ok("weapon_check", objects=["Pistol_Slide", "Pistol_Grip"])
        self.assertEqual(r["kind"], "pistol")
        self.assertNotIn("long; real ones", problems(r))
        self.assertIn("no wear", problems(r))
        helpers_reset()
        self.pistol(scale=2.0)
        r = self.ok("weapon_check", objects=["Pistol_Slide", "Pistol_Grip"])
        self.assertTrue(any(i["severity"] in ("high", "medium") and "real ones" in i["problem"] for i in r["issues"]), problems(r))

    def test_brands_one_grey_and_metal_logic(self):
        self.pistol(slide_mat="Glock_Steel")
        self.ok("create_primitive", type="cube", name="Pistol_Rail", dimensions=[0.03, 0.06, 0.008], location=[0, -0.05, 0.08])
        self.ok("material_create", name="Rail_Polymer", base_color=[0.3, 0.3, 0.3, 1], metallic=1, roughness=0.5, assign_to="Pistol_Rail")
        r = self.ok("weapon_check", objects=["Pistol_Slide", "Pistol_Grip", "Pistol_Rail"], kind="pistol")
        p = problems(r)
        self.assertIn("real manufacturer", p)
        self.assertIn("one grey", p)
        self.assertIn("not bare metal", p)                                             # polymer at metallic 1
        self.assertIn("21.2 mm", p)

    def test_a_crate_is_not_a_weapon(self):
        self.ok("create_primitive", type="cube", name="Crate")
        self.fails("weapon_check", "NOT_A_WEAPON")


class Looks(ToolCase):
    def test_weapon_finishes_and_blood_looks(self):
        self.ok("create_primitive", type="cube", name="Part")
        for preset in ("blued_steel", "parkerized", "anodized", "polymer", "blade_steel", "blood", "dried_blood"):
            r = self.ok("material_preset", name="M_" + preset, preset=preset, assign_to="Part")
            self.assertEqual(r["preset"], preset)
            if preset == "blade_steel":
                blade = r["materials"][0]
        b = bpy.data.materials[blade]
        bsdf = next(n for n in b.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        self.assertEqual(bsdf.inputs["Metallic"].default_value, 1.0)
        bl = next(n for n in bpy.data.materials["M_blood"].node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        self.assertEqual(bl.inputs["Metallic"].default_value, 0.0)
        a = self.ok("material_audit", objects=["Part"])
        self.assertNotIn("M_blood", problems(a))

    def test_audit_knows_skin_metals_blood_and_rust(self):
        self.ok("create_primitive", type="cube", name="A")
        self.ok("create_primitive", type="cube", name="B", location=[2, 0, 0])
        self.ok("create_primitive", type="cube", name="C", location=[4, 0, 0])
        self.ok("create_primitive", type="cube", name="D", location=[6, 0, 0])
        self.ok("material_create", name="Skin_Face", base_color=[0.8, 0.6, 0.5, 1], roughness=0.45, assign_to="A")
        self.ok("material_create", name="Gold_Trim", base_color=[0.8, 0.8, 0.8, 1], metallic=1, roughness=0.3, assign_to="B")
        self.ok("material_create", name="Blood_Pool", base_color=[0.9, 0.5, 0.6, 1], roughness=0.6, assign_to="C")
        self.ok("material_create", name="Rust_Patch", base_color=[0.5, 0.25, 0.1, 1], metallic=1, roughness=0.8, assign_to="D")
        r = self.ok("material_audit", objects=["A", "B", "C", "D"])
        p = problems(r)
        self.assertIn("IOR", p)
        self.assertIn("gold", p.lower())
        self.assertIn("Blood_Pool", p)
        self.assertIn("Rust_Patch", p)
        self.ok("material_audit", objects=["A"], fix="safe")
        b = next(n for n in bpy.data.materials["Skin_Face"].node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        self.assertAlmostEqual(b.inputs["IOR"].default_value, 1.4, places=3)


def helpers_reset():
    import helpers
    helpers.reset()
