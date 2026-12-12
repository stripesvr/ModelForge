"""End to end: a scripted MCP client -> the stdio bridge -> the socket -> headless Blender."""
import base64
import json
import os
import sys
import unittest

import anyio

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, BlenderServer  # noqa: E402

from mcp import ClientSession, StdioServerParameters  # noqa: E402
from mcp.client.stdio import stdio_client  # noqa: E402


def payload(result):
    return json.loads(result.content[0].text)


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blender = BlenderServer(gui=False)

    @classmethod
    def tearDownClass(cls):
        cls.blender.stop()

    def _params(self, **env):
        e = dict(self.blender.env, PYTHONPATH=os.path.join(ROOT, "bridge"))
        e.update(env)
        return StdioServerParameters(command=sys.executable, args=["-m", "modelforge_bridge"], env=e)

    def test_fixed_tool_sequence(self):
        async def run():
            async with stdio_client(self._params()) as (read, write):
                async with ClientSession(read, write) as s:
                    await s.initialize()
                    tools = (await s.list_tools()).tools
                    names = [t.name for t in tools]
                    self.assertIn("scene_summary", names)
                    self.assertIn("silhouette_compare", names)
                    self.assertNotIn("execute_python", names)  # escape hatch is off by default
                    for t in tools:
                        self.assertEqual(t.input_schema["type"], "object")
                        self.assertTrue(t.description)

                    r = payload(await s.call_tool("scene_summary", {}))
                    self.assertTrue(r["ok"])
                    self.assertEqual(r["result"]["object_count"], 0)

                    r = payload(await s.call_tool("create_primitive", {"type": "cube", "name": "Box", "dimensions": [2, 2, 2]}))
                    self.assertEqual(r["result"]["verts"], 8)
                    self.assertIn("Box", r["diff"]["added"])

                    r = payload(await s.call_tool("validate_mesh", {"object": "Box"}))
                    self.assertTrue(r["result"]["ok"])

                    res = await s.call_tool("render_view", {"view": "three_quarter", "mode": "clay", "resolution": 256})
                    self.assertFalse(res.is_error)
                    self.assertEqual(res.content[1].type, "image")
                    png = base64.b64decode(res.content[1].data)
                    self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")

                    ck = payload(await s.call_tool("checkpoint", {"label": "e2e"}))["result"]["checkpoint_id"]
                    await s.call_tool("select_elements", {"object": "Box", "by": "normal_direction", "direction": [0, 0, 1], "angle_deg": 5})
                    r = payload(await s.call_tool("edit_extrude", {"object": "Box", "distance": 0.5}))
                    self.assertEqual(r["result"]["faces"], 10)
                    r = payload(await s.call_tool("restore", {"checkpoint_id": ck}))
                    self.assertEqual(r["result"]["restored"], ["Box"])
                    r = payload(await s.call_tool("object_info", {"object": "Box"}))
                    self.assertEqual(r["result"]["mesh"]["faces"], 6)

                    res = await s.call_tool("object_info", {"object": "Missing"})
                    self.assertTrue(res.is_error)
                    err = payload(res)["error"]
                    self.assertEqual(err["code"], "OBJECT_NOT_FOUND")
                    self.assertIn("Box", err["hint"])
                    self.assertEqual(err["arguments"], {"object": "Missing"})

                    res = await s.call_tool("execute_python", {"code": "result = 1"})
                    self.assertTrue(res.is_error)
        anyio.run(run)

    def test_wrong_token_is_rejected(self):
        from modelforge_bridge.client import BlenderClient
        c = BlenderClient(port=self.blender.port, token="wrong")
        r = c.call("scene_summary")
        c.close()
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["code"], "UNAUTHORIZED")

    def test_bridge_reports_blender_unavailable(self):
        async def run():
            async with stdio_client(self._params(MODELFORGE_PORT="1")) as (read, write):
                async with ClientSession(read, write) as s:
                    await s.initialize()
                    res = await s.call_tool("scene_summary", {})
                    self.assertTrue(res.is_error)
                    self.assertEqual(payload(res)["error"]["code"], "BLENDER_UNAVAILABLE")
        anyio.run(run)


class EscapeHatch(unittest.TestCase):
    def test_python_runs_only_when_enabled_and_is_logged(self):
        import tempfile
        home = tempfile.mkdtemp(prefix="mf_home_")
        b = BlenderServer(gui=False, python=True, extra_env={"MODELFORGE_HOME": home})
        try:
            c = b.client()
            r = c.call("execute_python", {"code": "result = len(bpy.data.objects) + 41"})
            c.close()
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["result"]["result"], 41)
            with open(os.path.join(home, "python_calls.log"), encoding="utf-8") as fh:
                self.assertIn("len(bpy.data.objects) + 41", fh.read())
        finally:
            b.stop()


if __name__ == "__main__":
    unittest.main(verbosity=2)
