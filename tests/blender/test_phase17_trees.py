"""Phase 17 (0.9.0): create_tree grows trees and bushes from branch recursion."""
import bpy
import numpy as np

from helpers import ToolCase


class Trees(ToolCase):
    def test_default_oak_is_grown_and_stands_on_the_ground(self):
        r = self.ok("create_tree")
        self.assertEqual(r["objects"], ["Tree_Trunk", "Tree_Leaves"], r)
        self.assertIn("Tree", bpy.data.collections)
        trunk = bpy.data.objects["Tree_Trunk"]
        leaves = bpy.data.objects["Tree_Leaves"]
        self.assertIn(trunk, list(bpy.data.collections["Tree"].objects))
        z = np.array([v.co.z for v in trunk.data.vertices] + [v.co.z for v in leaves.data.vertices])
        self.assertAlmostEqual(float(z.min()), 0.0, places=4)
        self.assertAlmostEqual(float(z.max()), 9.0, places=3)
        self.assertAlmostEqual(r["dimensions"][2], 9.0, places=3)
        self.assertGreaterEqual(r["dimensions"][0], 0.9 * 9.0)   # broad: crown at least 0.9x the height across
        self.assertGreaterEqual(r["dimensions"][1], 0.9 * 9.0)
        self.assertLess(r["triangles"], 120000)
        self.assertGreater(r["branch_count"], 40)
        self.assertGreater(r["leaf_count"], 500)
        self.assertEqual(r["species"], "oak")
        self.assertTrue(trunk.data.materials)

    def test_same_seed_same_tree_different_seed_differs(self):
        a = self.ok("create_tree", name="A", seed=4)
        b = self.ok("create_tree", name="B", seed=4)
        c = self.ok("create_tree", name="C", seed=5)
        ma, mb, mc = (bpy.data.objects[n].data for n in ("A_Trunk", "B_Trunk", "C_Trunk"))
        self.assertEqual(len(ma.vertices), len(mb.vertices))
        self.assertEqual(tuple(ma.vertices[0].co), tuple(mb.vertices[0].co))
        self.assertEqual(a["branch_count"], b["branch_count"])
        differs = (len(ma.vertices) != len(mc.vertices)
                   or any(tuple(x.co) != tuple(y.co) for x, y in zip(ma.vertices, mc.vertices)))
        self.assertTrue(differs)

    def test_key_options_change_the_result(self):
        full = self.ok("create_tree", name="Full", seed=2, leaves="full")
        sparse = self.ok("create_tree", name="Sparse", seed=2, leaves="sparse")
        bare = self.ok("create_tree", name="Bare", seed=2, leaves="none")
        self.assertGreater(full["leaf_count"], sparse["leaf_count"])
        self.assertGreater(sparse["leaf_count"], 0)
        self.assertEqual(bare["leaf_count"], 0)
        self.assertEqual(len(bpy.data.objects["Bare_Leaves"].data.vertices), 0)
        low = self.ok("create_tree", name="Low", seed=2, lod="low")
        high = self.ok("create_tree", name="High", seed=2, lod="high")
        self.assertLess(low["triangles"], full["triangles"])
        self.assertLess(full["triangles"], high["triangles"])

    def test_conifer_foliage_is_strips_with_its_own_material(self):
        r = self.ok("create_tree", name="Sp", species="spruce", seed=5)
        self.assertGreater(r["leaf_count"], 1000)
        self.assertEqual(bpy.data.objects["Sp_Leaves"].data.materials[0].name, "Sp_Leaves_Mat")
        self.assertTrue(all(len(p.vertices) == 4 for p in bpy.data.objects["Sp_Leaves"].data.polygons))

    def test_species_height_and_dead_is_bare(self):
        pine = self.ok("create_tree", name="P", species="pine")
        self.assertAlmostEqual(pine["dimensions"][2], 16.0, places=3)
        bush = self.ok("create_tree", name="Bu", species="bush")
        self.assertAlmostEqual(bush["dimensions"][2], 1.6, places=3)
        palm = self.ok("create_tree", name="Pa", species="palm")
        self.assertGreater(palm["leaf_count"], 100)
        dead = self.ok("create_tree", name="D", species="dead", leaves="full")
        self.assertEqual(dead["leaf_count"], 0)
        self.assertGreater(dead["branch_count"], 5)

    def test_material_flag_and_colour_override(self):
        self.ok("create_tree", name="Bare", material=False)
        self.assertFalse(bpy.data.objects["Bare_Trunk"].data.materials)
        r = self.ok("create_tree", name="Col", bark_color=[0.9, 0.9, 0.85], leaf_color=[0.2, 0.5, 0.1])
        mat = bpy.data.objects[r["objects"][0]].data.materials[0]
        self.assertTrue(mat.use_nodes)

    def test_bad_input_is_an_error(self):
        self.fails("create_tree", "BAD_ARGUMENT", species="cactus")
        self.fails("create_tree", "BAD_ARGUMENT", height=0.05)
        self.fails("create_tree", "BAD_ARGUMENT", lod="ultra")
