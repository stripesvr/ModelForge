"""Phase 1: the whole loop on a cube - create, validate, render, checkpoint, restore."""
import os

import numpy as np

from helpers import ToolCase
from modelforge import core


class Phase1Loop(ToolCase):
    def test_every_schema_tool_has_a_handler(self):
        self.assertEqual(core.missing_handlers(), [])
        self.assertEqual(set(core.HANDLERS), set(core.TOOLS))

    def test_cube_loop(self):
        r = self.cube("Box", 2.0)
        self.assertEqual((r["verts"], r["faces"]), (8, 6))
        self.assertEqual(r["dimensions"], [2.0, 2.0, 2.0])
        info = self.ok("object_info", object="Box")
        self.assertEqual(info["bbox_world"]["min"], [-1.0, -1.0, 0.0])  # origin at bottom center
        self.assertEqual(info["bbox_world"]["max"], [1.0, 1.0, 2.0])
        v = self.ok("validate_mesh", object="Box")
        self.assertTrue(v["ok"])
        self.assertTrue(v["watertight"])
        self.assertEqual(v["score"], 100.0)
        self.assertEqual(v["stats"]["quads"], 6)
        img = self.ok("render_view", view="front", objects=["Box"], mode="silhouette", resolution=256)
        self.assertTrue(os.path.isfile(img["filepath"]))
        # front view framed with margin 1.15: a square covering 1/1.15^2 of the frame
        self.assertAlmostEqual(img["coverage"], 1 / 1.15 ** 2, delta=0.02)
        ck = self.ok("checkpoint", label="clean cube")
        self.ok("select_elements", object="Box", domain="FACE", by="normal_direction", direction=[0, 0, 1], angle_deg=5)
        self.ok("edit_extrude", object="Box", distance=1.0)
        self.assertStats("Box", 12, 20, 10)
        self.ok("set_transform", object="Box", location=[3, 0, 0])
        back = self.ok("restore", checkpoint_id=ck["checkpoint_id"])
        self.assertEqual(back["restored"], ["Box"])
        self.assertStats("Box", 8, 12, 6)
        self.assertEqual(self.ok("object_info", object="Box")["location"], [0.0, 0.0, 0.0])

    def test_mutating_call_reports_diff_and_checkpoint(self):
        resp = self.call("create_primitive", type="cube", name="A")
        self.assertTrue(resp["ok"])
        self.assertIn("A", resp["diff"]["added"])
        self.assertIsInstance(resp["checkpoint_id"], int)
        resp = self.call("set_transform", object="A", location=[1, 2, 3])
        self.assertEqual(resp["diff"]["changed"]["A"]["location"], [[0.0, 0.0, 0.0], [1.0, 2.0, 3.0]])

    def test_structured_errors(self):
        r = self.fails("object_info", "OBJECT_NOT_FOUND", object="Nope")
        self.assertIn("hint", r["error"])
        self.fails("create_primitive", "MISSING_ARGUMENT")
        self.fails("create_primitive", "BAD_ARGUMENT", type="dodecahedron")
        self.fails("create_primitive", "UNKNOWN_ARGUMENT", type="cube", colour="red")
        self.fails("create_primitive", "BAD_ARGUMENT", type="cube", dimensions=[1, 2])
        r = self.call("no_such_tool")
        self.assertEqual(r["error"]["code"], "UNKNOWN_TOOL")
        self.fails("execute_python", "DISABLED", code="result = 1")
        for key in ("stdout", "stderr", "reports", "mode", "duration_ms"):
            self.assertIn(key, r)

    def test_failed_mutation_rolls_back(self):
        self.cube("Box")
        self.ok("select_elements", object="Box", by="none")
        r = self.fails("edit_extrude", "NOTHING_SELECTED", object="Box", distance=1.0)
        self.assertTrue(r["rolled_back"])
        self.assertStats("Box", 8, 12, 6)

    def test_exception_carries_traceback(self):
        from modelforge.core import HANDLERS
        orig = HANDLERS["scene_summary"]
        HANDLERS["scene_summary"] = lambda a: 1 / 0
        try:
            r = self.call("scene_summary")
        finally:
            HANDLERS["scene_summary"] = orig
        self.assertEqual(r["error"]["type"], "ZeroDivisionError")
        self.assertIn("Traceback", r["error"]["traceback"])

    def test_stdout_is_captured_per_call(self):
        from modelforge.core import HANDLERS
        orig = HANDLERS["scene_summary"]

        def noisy(a):
            print("hello from the tool")
            return {}
        HANDLERS["scene_summary"] = noisy
        try:
            r = self.call("scene_summary")
        finally:
            HANDLERS["scene_summary"] = orig
        self.assertIn("hello from the tool", r["stdout"])
