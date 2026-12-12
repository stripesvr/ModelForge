"""MCP stdio server. Tool definitions come from the shared tools.json; calls go to Blender."""
import base64
import json
import os
import sys

import anyio
import mcp.types as types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from . import __version__, schema
from .client import BlenderClient, BlenderUnavailable

MAX_IMAGES = 4
MAX_IMAGE_BYTES = 6 * 1024 * 1024

INSTRUCTIONS = (
    "ModelForge drives a running Blender through typed tools, for any AI model. Call guide (topic start) first: it gives "
    "the workflow for modeling, texturing, sculpting, lighting, animation, rigging and physics with the numbers that mean "
    "done. Start a session with scene_summary. Every mutating call is checkpointed and returns a diff; restore undoes it. "
    "Look at your work often with render_view (clay, normals, albedo, shaded) and measure it with validate_mesh, "
    "texture_inspect, silhouette_compare, color_compare and asset_check. Anything without a dedicated tool is reachable "
    "with blender_search, operator_call, data_set and node_edit. Distances are meters, angles degrees, colours sRGB 0-1."
)


def python_enabled():
    return os.environ.get("MODELFORGE_ENABLE_PYTHON") == "1"


def visible_tools():
    _version, tools = schema.load()
    return [t for t in tools if not t.get("escape_hatch") or python_enabled()]


def format_response(resp):
    """Blender response -> (text, image paths, is_error)."""
    ok = bool(resp.get("ok"))
    body = {"ok": ok}
    if ok:
        body["result"] = resp.get("result")
        for key in ("diff", "checkpoint_id"):
            if resp.get(key) not in (None, {}):
                body[key] = resp[key]
    else:
        body["error"] = resp.get("error")
        for key in ("rolled_back", "rollback_error"):
            if key in resp:
                body[key] = resp[key]
    for key in ("reports", "stdout", "stderr"):
        if resp.get(key):
            body[key] = resp[key] if ok is False or key == "reports" else resp[key][-1500:]
    for key in ("mode", "active_object", "duration_ms"):
        if key in resp:
            body[key] = resp[key]
    images = []
    if ok and isinstance(resp.get("result"), dict):
        images = [p for p in resp["result"].get("images", []) if isinstance(p, str)][:MAX_IMAGES]
    return json.dumps(body, indent=1, default=str), images, not ok


def build_content(resp):
    text, images, is_error = format_response(resp)
    content = [types.TextContent(type="text", text=text)]
    for path in images:
        try:
            if os.path.getsize(path) > MAX_IMAGE_BYTES:
                continue
            with open(path, "rb") as fh:
                data = base64.b64encode(fh.read()).decode("ascii")
            content.append(types.ImageContent(type="image", data=data, mime_type="image/png"))
        except OSError:
            pass
    return content, is_error


def make_server(client=None):
    client = client or BlenderClient()

    async def on_list_tools(_ctx, _params):
        return types.ListToolsResult(tools=[
            types.Tool(name=t["name"], description=schema.describe(t), input_schema=schema.input_schema(t))
            for t in visible_tools()])

    async def on_call_tool(_ctx, params):
        name, args = params.name, params.arguments or {}
        if name not in {t["name"] for t in visible_tools()}:
            resp = {"ok": False, "error": {"code": "UNKNOWN_TOOL", "type": "ToolError", "message": "No tool named %r" % name,
                                           "hint": "execute_python needs MODELFORGE_ENABLE_PYTHON=1." if name == "execute_python" else None}}
        else:
            try:
                resp = await anyio.to_thread.run_sync(client.call, name, args)
            except BlenderUnavailable as e:
                resp = {"ok": False, "error": {"code": "BLENDER_UNAVAILABLE", "type": "ToolError", "message": str(e)}}
        content, is_error = build_content(resp)
        return types.CallToolResult(content=content, is_error=is_error)

    return Server("modelforge", version=__version__, instructions=INSTRUCTIONS,
                  on_list_tools=on_list_tools, on_call_tool=on_call_tool)


async def _run():
    server = make_server()
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


def main():
    try:
        anyio.run(_run)
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
