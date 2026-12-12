"""Phase 17 (0.9.0): nature tools. Rocks and terrain tiles: grounded, deterministic, options matter, bad input refused."""
import bpy
import numpy as np

from helpers import ToolCase


def _verts(name):
    return np.array([tuple(v.co) for v in bpy.data.objects[name].data.vertices])


class Rock(ToolCase):
    def test_default_rock_is_grounded_and_sized(self):
        r = self.ok("create_rock")
        v = _verts(r["object"])
        self.assertAlmostEqual(float(v[:, 2].min()), 0.0, places=4)
        self.assertAlmostEqual(max(r["dimensions"]), 1.0, places=3)
        self.assertLess(r["triangles"], 150000)

    def test_seed_is_deterministic_and_shape_changes_proportions(self):
        a = self.ok("create_rock", name="A", seed=3)
        b = self.ok("create_rock", name="B", seed=3)
        np.testing.assert_allclose(_verts(a["object"])[0], _verts(b["object"])[0], atol=1e-6)
        flat = self.ok("create_rock", name="Flat", shape="flat", seed=1)
        tall = self.ok("create_rock", name="Tall", shape="tall", seed=1)
        self.assertLess(flat["dimensions"][2] / max(flat["dimensions"]), 0.6)
        self.assertGreater(tall["dimensions"][2] / max(tall["dimensions"]), 0.9)

    def test_count_makes_a_collection_and_bad_size_is_refused(self):
        r = self.ok("create_rock", name="Row", count=3, seed=2, detail=3)
        self.assertEqual(len(r["objects"]), 3)
        self.assertIn("Row", bpy.data.collections)
        va, vb = _verts(r["objects"][0]), _verts(r["objects"][1])
        self.assertTrue(len(va) != len(vb) or not np.allclose(va, vb))
        self.fails("create_rock", "BAD_ARGUMENT", size=-1)


class Terrain(ToolCase):
    def test_default_tile_is_grounded_with_relief(self):
        r = self.ok("create_terrain", resolution=80)
        v = _verts(r["object"])
        self.assertAlmostEqual(float(v[:, 2].min()), 0.0, places=4)
        self.assertAlmostEqual(float(v[:, 2].max()), 18.0, places=3)
        self.assertEqual(r["triangles"], 2 * 80 * 80)

    def test_seed_is_deterministic_and_style_and_erosion_change_it(self):
        self.ok("create_terrain", name="A", resolution=40, seed=5, style="mountains")
        self.ok("create_terrain", name="B", resolution=40, seed=5, style="mountains")
        self.ok("create_terrain", name="C", resolution=40, seed=6, style="mountains")
        self.ok("create_terrain", name="D", resolution=40, seed=5, style="dunes")
        va, vb, vc, vd = _verts("A")[:, 2], _verts("B")[:, 2], _verts("C")[:, 2], _verts("D")[:, 2]
        np.testing.assert_allclose(va, vb, atol=1e-6)
        self.assertFalse(np.allclose(va, vc))
        self.assertFalse(np.allclose(va, vd))
        self.ok("create_terrain", name="Raw", resolution=60, seed=2, erosion=0)
        self.ok("create_terrain", name="Eroded", resolution=60, seed=2, erosion=40)
        self.assertGreater(float(np.abs(_verts("Raw")[:, 2] - _verts("Eroded")[:, 2]).max()), 0.05)

    def test_water_plane_and_water_above_top_is_refused(self):
        r = self.ok("create_terrain", name="Lake", resolution=40, water_level=4.0)
        self.assertEqual(r["water"], "Lake_Water")
        self.assertAlmostEqual(bpy.data.objects["Lake_Water"].location.z, 4.0, places=4)
        self.fails("create_terrain", "BAD_ARGUMENT", height=10, water_level=12)
