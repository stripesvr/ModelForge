"""Phase 17 (0.9.0, built): a building with a facade grammar, and hanging cables, ropes and chains of lights."""
import time

import bpy
import numpy as np

from helpers import ToolCase


def _coords(name):
    me = bpy.data.objects[name].data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


class Building(ToolCase):
    def test_default_apartment_is_grounded_and_stacked(self):
        t0 = time.time()
        r = self.ok("create_building", name="Flats")
        self.assertLess(time.time() - t0, 10.0)
        self.assertEqual(r["style"], "apartment")
        self.assertEqual(r["floors"], 5)
        self.assertGreater(r["triangles"], 500)
        self.assertLess(r["triangles"], 150000)
        self.assertEqual(len(r["objects"]), len(set(r["objects"])))
        w, d, h = r["dimensions"]
        self.assertGreater(w, 14.0)
        self.assertLess(w, 16.5)  # side balconies stick out 0.9 m
        self.assertGreater(h, 17.0)
        self.assertLess(h, 20.0)  # the stair housing rises 2.6 m above the roof
        lowest = min(_coords(o)[:, 2].min() for o in r["objects"])
        self.assertAlmostEqual(lowest, 0.0, places=3)
        self.assertIn("Flats", bpy.data.collections)

    def test_same_seed_same_building_different_seed_differs(self):
        a = self.ok("create_building", name="A", style="tower", seed=4)
        b = self.ok("create_building", name="B", style="tower", seed=4)
        c = self.ok("create_building", name="C", style="tower", seed=5)
        self.assertEqual(a["faces"], b["faces"])
        self.assertTrue(np.allclose(_coords("A")[:50], _coords("B")[:50]))
        self.assertTrue(a["altered_windows"] != c["altered_windows"] or
                        not np.allclose(_coords("A").sum(0), _coords("C").sum(0)))

    def test_variation_changes_the_windows(self):
        plain = self.ok("create_building", name="Plain", style="apartment", variation=0.0)
        busy = self.ok("create_building", name="Busy", style="apartment", variation=1.0)
        self.assertEqual(plain["altered_windows"], 0)
        self.assertEqual(busy["altered_windows"], busy["windows"])
        self.assertGreater(busy["faces"], plain["faces"])

    def test_house_gets_a_gable_above_its_walls(self):
        r = self.ok("create_building", name="House", style="house")
        self.assertEqual(r["roof"], "gable")
        self.assertGreater(r["dimensions"][2], 9.5)

    def test_bad_style_is_refused(self):
        self.fails("create_building", "BAD_ARGUMENT", style="castle")


class Cable(ToolCase):
    def test_sag_is_met(self):
        r = self.ok("create_cable", name="Wire", start=[0, 0, 5], end=[10, 0, 5], sag=1.0)
        self.assertAlmostEqual(r["sag"], 1.0, delta=0.02)
        self.assertGreater(r["length"], 10.0)
        self.assertIn("Wire", bpy.data.objects)

    def test_default_length_is_three_percent_over_span(self):
        r = self.ok("create_cable", name="Line", start=[0, 0, 6], end=[10, 0, 6])
        self.assertAlmostEqual(r["length"], 10.3, delta=0.03)
        self.assertGreater(r["sag"], 0.3)

    def test_sloped_ends_keep_the_given_length(self):
        r = self.ok("create_cable", name="Slope", start=[0, 0, 8], end=[10, 0, 4], length=12.0)
        self.assertAlmostEqual(r["length"], 12.0, delta=0.05)
        self.assertGreater(r["sag"], 0.0)
        co = _coords("Slope")
        self.assertAlmostEqual(co[:, 2].max(), 8.0, delta=0.1)

    def test_parallel_runs_and_clamps_at_named_objects(self):
        self.ok("create_primitive", type="cylinder", name="PoleA", dimensions=[0.3, 0.3, 6], location=[0, 0, 0])
        self.ok("create_primitive", type="cylinder", name="PoleB", dimensions=[0.3, 0.3, 6], location=[12, 0, 0])
        r = self.ok("create_cable", name="Lines", start_object="PoleA", end_object="PoleB", count=3, sag=0.8, seed=2)
        self.assertEqual(len(r["objects"]), 3)
        self.assertAlmostEqual(r["start"][2], 6.0, places=3)
        for s in r["sags"]:
            self.assertGreater(s, 0.72)
            self.assertLess(s, 0.88)

    def test_rope_and_chain_lights(self):
        rope = self.ok("create_cable", name="Rope", start=[0, 0, 4], end=[8, 0, 4], kind="rope", radius=0.02)
        chain = self.ok("create_cable", name="Chain", start=[0, 0, 4], end=[8, 0, 4], sag=0.6, kind="chain_lights")
        self.assertEqual(len(bpy.data.objects["Rope"].material_slots), 1)
        self.assertEqual(len(bpy.data.objects["Chain"].material_slots), 2)
        self.assertGreater(chain["triangles"], rope["triangles"] // 6)
        self.assertGreater(rope["faces"], 100)

    def test_too_short_and_bad_ends_are_refused(self):
        self.fails("create_cable", "TOO_SHORT", name="Short", start=[0, 0, 0], end=[10, 0, 0], length=9.0)
        self.fails("create_cable", "BAD_ARGUMENT", name="Up", start=[0, 0, 0], end=[0, 0, 5])
        self.fails("create_cable", "MISSING_ARGUMENT", name="Nowhere", end=[5, 0, 0])

    def test_seed_is_deterministic(self):
        self.ok("create_cable", name="One", start=[0, 0, 5], end=[10, 2, 4], count=2, seed=9)
        before = _coords("One_01").copy()
        self.ok("create_cable", name="Two", start=[0, 0, 5], end=[10, 2, 4], count=2, seed=9)
        self.assertTrue(np.allclose(before, _coords("Two_01")))
        self.ok("create_cable", name="Three", start=[0, 0, 5], end=[10, 2, 4], count=2, seed=10)
        self.assertFalse(np.allclose(before, _coords("Three_01")))
