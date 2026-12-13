"""Phase 17 (0.9.0): audits a senior artist runs before signing a model off."""
import bpy

from helpers import ToolCase


class Topology(ToolCase):
    def test_poles_and_triangles_on_a_subdivided_sphere(self):
        self.ok("create_primitive", type="uv_sphere", name="Ball", dimensions=[0.2, 0.2, 0.2])
        self.ok("modifier_add", object="Ball", type="SUBSURF")
        r = self.ok("topology_report", objects=["Ball"])
        o = r["objects"][0]
        self.assertEqual(o["purpose"], "subdivision")
        self.assertEqual(o["poles"]["6_plus"], 2)
        self.assertEqual(o["poles_on_curves"], 2)
        probs = " ".join(i["problem"] for i in r["issues"])
        self.assertIn("poles with 6 or more edges on curved", probs)
        self.assertIn("triangles", probs)
        self.assertFalse(r["passed"])

    def test_clean_quad_cube_passes_and_print_needs_a_closed_solid(self):
        self.ok("create_primitive", type="cube", name="Box", dimensions=[1, 1, 1])
        r = self.ok("topology_report", objects=["Box"], purpose="print")
        self.assertTrue(r["passed"], r)
        me = bpy.data.objects["Box"].data
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.faces[0]], context="FACES_ONLY")
        bm.to_mesh(me)
        bm.free()
        r = self.ok("topology_report", objects=["Box"], purpose="print")
        self.assertEqual(r["issues"][0]["severity"], "high")


class Materials(ToolCase):
    def test_flags_and_fixes_out_of_range_values(self):
        self.ok("create_primitive", type="cube", name="Box", dimensions=[0.3, 0.2, 0.2])
        self.ok("material_create", assign_to="Box", name="Plastic", base_color=[0, 0, 0])
        self.ok("create_primitive", type="cube", name="Bar", dimensions=[0.3, 0.05, 0.05], location=[0, 0.5, 0])
        self.ok("material_create", assign_to="Bar", name="Steel", base_color=[0.3, 0.3, 0.3], metallic=1.0, roughness=0.3)
        self.ok("create_primitive", type="cube", name="Mid", dimensions=[0.3, 0.05, 0.05], location=[0, -0.5, 0])
        self.ok("material_create", assign_to="Mid", name="Odd", base_color=[0.5, 0.5, 0.5], metallic=0.5, roughness=0.4)
        r = self.ok("material_audit")
        probs = " ".join(i["problem"] for i in r["issues"])
        self.assertIn("Plastic: albedo darker", probs)
        self.assertIn("Steel: metal is too dark", probs)
        self.assertIn("Odd: half-metal", probs)
        self.assertIn("default 0.5", probs)
        r = self.ok("material_audit", fix="safe")
        self.assertTrue(r["fixed"])
        r = self.ok("material_audit")
        probs = " ".join(i["problem"] for i in r["issues"])
        for gone in ("albedo darker", "metal is too dark", "half-metal", "default 0.5"):
            self.assertNotIn(gone, probs)
        b = next(n for n in bpy.data.materials["Plastic"].node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        self.assertTrue(next(s for s in b.inputs if s.identifier == "Roughness").is_linked)

    def test_glass_and_pupils_are_not_flagged_for_darkness(self):
        self.ok("create_primitive", type="uv_sphere", name="Eye_Pupil", dimensions=[0.02, 0.02, 0.02])
        self.ok("material_create", assign_to="Eye_Pupil", name="Pupil", base_color=[0.01, 0.01, 0.01], roughness=0.2)
        r = self.ok("material_audit")
        self.assertNotIn("darker", " ".join(i["problem"] for i in r["issues"]))


class Bevels(ToolCase):
    def test_sharp_box_flagged_until_bevelled(self):
        self.ok("create_primitive", type="cube", name="Box", dimensions=[0.3, 0.2, 0.15])
        r = self.ok("bevel_audit")
        self.assertIn("razor-sharp", r["issues"][0]["problem"])
        self.ok("bevel_hard_edges", objects=["Box"])
        r = self.ok("bevel_audit")
        self.assertEqual(r["objects"][0]["kind"], "hard_surface")
        self.assertTrue(r["passed"], r)

    def test_oversized_bevel_modifier(self):
        self.ok("create_primitive", type="cube", name="Plate", dimensions=[0.4, 0.4, 0.02])
        self.ok("modifier_add", object="Plate", type="BEVEL", settings={"width": 0.01})
        r = self.ok("bevel_audit")
        self.assertEqual(r["issues"][0]["severity"], "high")


class Render(ToolCase):
    def test_small_subject_and_cropped_subject(self):
        self.ok("create_primitive", type="cube", name="Box", dimensions=[0.3, 0.3, 0.3], location=[0, 0, 0.15])
        self.ok("material_create", assign_to="Box", name="Grey", base_color=[0.5, 0.5, 0.5], roughness=0.6)
        self.ok("lighting_preset", preset="three_point", objects=["Box"])
        self.ok("camera_create", location=[6, -6, 4], look_at=[0, 0, 0.15])
        r = self.ok("render_audit", objects=["Box"], max_size=200)
        self.assertTrue(r["rendered"])
        self.assertIn("fills only", " ".join(i["problem"] for i in r["issues"]))
        self.ok("camera_create", location=[0.35, -0.35, 0.3], look_at=[0, 0, 0.15])
        r = self.ok("render_audit", objects=["Box"], max_size=200)
        self.assertTrue(r["touches_frame"])
        self.assertEqual(r["issues"][0]["severity"], "high")

    def test_needs_a_camera(self):
        self.ok("create_primitive", type="cube", name="Box")
        bpy.context.scene.camera = None
        self.fails("render_audit", "NO_CAMERA")


class Hierarchy(ToolCase):
    def test_blockout_only_then_details(self):
        self.ok("create_primitive", type="cube", name="Body", dimensions=[0.4, 0.3, 0.3])
        r = self.ok("detail_hierarchy", objects=["Body"])
        self.assertIn("only primary shapes", r["issues"][0]["problem"])
        self.ok("create_primitive", type="cube", name="Panel", dimensions=[0.12, 0.01, 0.1], location=[0, -0.15, 0])
        for i in range(4):
            self.ok("create_primitive", type="cylinder", name="Screw%d" % i, dimensions=[0.01, 0.01, 0.005], location=[-0.05 + 0.03 * i, -0.16, 0.05])
        r = self.ok("detail_hierarchy", objects=["Body", "Panel"] + ["Screw%d" % i for i in range(4)])
        self.assertEqual(r["counts"]["big"], 1)
        self.assertGreaterEqual(r["counts"]["medium"], 1)
        self.assertEqual(r["counts"]["small"], 4)
        self.assertTrue(r["passed"], r)


class Proportions(ToolCase):
    def test_head_count_from_separate_head(self):
        self.ok("create_primitive", type="cube", name="Body", dimensions=[0.4, 0.25, 1.5], location=[0, 0, 0])
        self.ok("create_primitive", type="uv_sphere", name="Head", dimensions=[0.22, 0.24, 0.25], location=[0, 0, 1.5])
        self.ok("create_primitive", type="uv_sphere", name="Eye_L", dimensions=[0.03, 0.03, 0.03], location=[-0.035, -0.11, 1.61])
        self.ok("create_primitive", type="uv_sphere", name="Eye_R", dimensions=[0.03, 0.03, 0.03], location=[0.035, -0.11, 1.61])
        r = self.ok("proportion_check", objects=["Body", "Head", "Eye_L", "Eye_R"], style="realistic")
        self.assertAlmostEqual(r["heads_tall"], 7.0, delta=0.1)
        self.assertTrue(r["passed"], r)
        r = self.ok("proportion_check", objects=["Body", "Head", "Eye_L", "Eye_R"], style="chibi")
        self.assertIn("too small", r["issues"][0]["problem"])
        bpy.data.objects["Eye_L"].location.z = 1.72
        bpy.data.objects["Eye_R"].location.z = 1.72
        r = self.ok("proportion_check", objects=["Body", "Head", "Eye_L", "Eye_R"], style="realistic")
        self.assertIn("too high", " ".join(i["problem"] for i in r["issues"]))


class StageGates(ToolCase):
    def _gate(self, stage, names):
        from modelforge import tools_stages
        rows = tools_stages._gate(stage, {}, [bpy.data.objects[n] for n in names], {})
        return {r["check"]: r for r in rows}

    def test_details_surface_and_finish_gates_use_the_audits(self):
        self.ok("create_primitive", type="cube", name="Box", dimensions=[0.3, 0.3, 0.3])
        self.ok("material_create", assign_to="Box", name="Ink", base_color=[0, 0, 0], roughness=0.6)
        g = self._gate("details", ["Box"])
        self.assertIn(g["bevels sized right"]["status"], ("warn", "fail"))
        self.assertIn("big, medium and small forms", g)
        g = self._gate("surface", ["Box"])
        self.assertEqual(g["material values physically plausible"]["status"], "warn")
        self.ok("lighting_preset", preset="three_point", objects=["Box"])
        self.ok("camera_create", location=[8, -8, 5], look_at=[0, 0, 0.15])
        g = self._gate("finish", ["Box"])
        self.assertEqual(g["beauty shot reads"]["status"], "fail")
        self.assertIn("fills only", g["beauty shot reads"]["detail"])


class FinalizeRunsAudits(ToolCase):
    def test_tiny_subject_blocks_and_medium_findings_are_listed(self):
        self.ok("create_primitive", type="cube", name="Box", dimensions=[0.3, 0.3, 0.3])
        self.ok("material_create", assign_to="Box", name="Ink", base_color=[0, 0, 0], roughness=0.6)
        self.ok("lighting_preset", preset="three_point", objects=["Box"])
        self.ok("camera_create", location=[8, -8, 5], look_at=[0, 0, 0.15])
        r = self.ok("finalize_asset")
        self.assertFalse(r["finished"])
        self.assertTrue(any("fills only" in i["issue"] for i in r["critical_issues"]), r["critical_issues"])
        self.assertTrue(any(q["audit"] == "material_audit" for q in r["quality_issues"]), r.get("quality_issues"))
        r = self.ok("finalize_asset", audits=False)
        self.assertNotIn("quality_issues", r)
        self.assertFalse(any("fills only" in i["issue"] for i in r["critical_issues"]))


class PartRead(ToolCase):
    def test_block_lever_square_stack_and_thin_hinge(self):
        self.ok("create_primitive", type="cube", name="Body", dimensions=[0.3, 0.16, 0.18])
        self.ok("create_primitive", type="cube", name="Lever", dimensions=[0.02, 0.05, 0.015], location=[0.16, 0, 0.12])
        self.ok("create_primitive", type="cube", name="Exhaust_Stack", dimensions=[0.02, 0.02, 0.08], location=[-0.1, 0.05, 0.18])
        r = self.ok("part_read_check")
        probs = " ".join(i["problem"] for i in r["issues"])
        self.assertIn("Lever is a plain block", probs)
        self.assertIn("Exhaust_Stack is a square block", probs)
        self.assertFalse(r["passed"])

    def test_round_stack_without_cap_is_a_plain_pole_and_a_flared_one_passes(self):
        self.ok("create_primitive", type="cube", name="Cab", dimensions=[0.2, 0.15, 0.12])
        self.ok("create_primitive", type="cylinder", name="Exhaust", dimensions=[0.015, 0.015, 0.12], location=[0, 0.09, 0.0])
        r = self.ok("part_read_check")
        self.assertIn("plain pole", " ".join(i["problem"] for i in r["issues"]))
        self.ok("shape_along_axis", object="Exhaust", axis="z", preset="flare", amount=0.6)
        r = self.ok("part_read_check")
        self.assertNotIn("plain pole", " ".join(i["problem"] for i in r["issues"]))

    def test_joint_thinner_than_its_arms(self):
        self.ok("create_primitive", type="cylinder", name="Arm_Lower", dimensions=[0.02, 0.02, 0.25])
        self.ok("create_primitive", type="cylinder", name="Arm_Upper", dimensions=[0.02, 0.02, 0.25], location=[0, 0, 0.26])
        self.ok("create_primitive", type="cylinder", name="Hinge", dimensions=[0.022, 0.022, 0.012], location=[0, 0, 0.25])
        r = self.ok("part_read_check")
        self.assertIn("Hinge is too small", " ".join(i["problem"] for i in r["issues"]))
        bpy.data.objects["Hinge"].scale = (2.0, 2.0, 1.0)
        r = self.ok("part_read_check")
        self.assertNotIn("too small", " ".join(i["problem"] for i in r["issues"]))

    def test_buried_wheels(self):
        self.ok("create_primitive", type="cube", name="Body", dimensions=[0.3, 0.15, 0.12], location=[0, 0, 0.0])
        for i, (x, y) in enumerate(((0.1, 0.06), (0.1, -0.06), (-0.1, 0.06), (-0.1, -0.06))):
            self.ok("create_primitive", type="cylinder", name="Wheel_%d" % i, dimensions=[0.06, 0.06, 0.025],
                    location=[x, y, 0.0], rotation_deg=[90, 0, 0])
        r = self.ok("part_read_check")
        self.assertIn("half buried", " ".join(i["problem"] for i in r["issues"]))
        for i, y in enumerate((0.09, -0.09, 0.09, -0.09)):
            bpy.data.objects["Wheel_%d" % i].location.y = y
            bpy.data.objects["Wheel_%d" % i].location.z = -0.02
        r = self.ok("part_read_check")
        self.assertNotIn("half buried", " ".join(i["problem"] for i in r["issues"]))

    def test_kit_vehicle_reads_clean(self):
        self.ok("create_vehicle", kind="pickup", name="Truck")
        r = self.ok("part_read_check")
        self.assertTrue(r["passed"], r["issues"])
