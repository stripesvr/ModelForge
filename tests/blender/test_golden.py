"""Golden mesh statistics: every geometry tool against tests/golden/mesh_stats.json."""
import json
import os

from helpers import ToolCase, GOLDEN
from modelforge import core


def _load():
    with open(os.path.join(GOLDEN, "mesh_stats.json"), encoding="utf-8") as fh:
        return json.load(fh)["cases"]


class GoldenMeshStats(ToolCase):
    def _run(self, case):
        if case["fixture"] == "cube":
            self.cube("C", 2.0)
        elif case["fixture"] == "plane":
            self.ok("create_primitive", type="plane", name="C", dimensions=[2, 2, 0])
        for tool, args in case["steps"]:
            self.ok(tool, **args)
        exp = dict(case["expect"])
        name = exp.pop("object", "C")
        info = self.ok("object_info", object=name)
        val = self.ok("validate_mesh", object=name)
        got = {"verts": info["mesh"]["verts"], "edges": info["mesh"]["edges"], "faces": info["mesh"]["faces"],
               "ok": val["ok"], "watertight": val["watertight"], "score": val["score"], "ngons": val["stats"]["ngons"],
               "boundary_edges": val["problems"]["boundary_edges"]["count"],
               "flipped_normals": val["problems"]["flipped_normals"]["count"]}
        for key, want in exp.items():
            if key in ("bbox_min", "bbox_max"):
                have = info["bbox_world"][key[5:]]
                for h, w in zip(have, want):
                    self.assertAlmostEqual(h, w, places=4, msg="%s %s: %s != %s" % (case["name"], key, have, want))
            else:
                self.assertEqual(got[key], want, "%s: %s is %r, expected %r (all: %s)" % (case["name"], key, got[key], want, got))

    def test_golden_cases(self):
        cases = _load()
        self.assertGreater(len(cases), 30)
        for case in cases:
            with self.subTest(case=case["name"]):
                from helpers import reset
                reset()
                self._run(case)

    def test_golden_covers_every_geometry_tool(self):
        used = {tool for case in _load() for tool, _a in case["steps"]}
        geometry = {n for n, t in core.TOOLS.items() if t["group"] in ("create", "edit", "modifier")}
        geometry -= {"edit_bridge", "edit_merge_by_distance", "modifier_configure", "modifier_reorder", "modifier_remove"}
        self.assertEqual(sorted(geometry - used), [])  # the excluded five have dedicated tests in test_phase2_edit
