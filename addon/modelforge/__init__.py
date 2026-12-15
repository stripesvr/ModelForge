"""ModelForge: exposes Blender to Claude through an MCP bridge as typed modeling tools."""

bl_info = {
    "name": "ModelForge MCP",
    "author": "ModelForge",
    "version": (0, 17, 0),
    "blender": (4, 2, 0),
    "location": "3D View > Sidebar > ModelForge",
    "description": "Typed modeling, sculpting and inspection tools for Claude over MCP",
    "category": "Interface",
}

import importlib
import os
import sys

import bpy
from bpy.app.handlers import persistent

_TOOL_MODULES = ("checkpoints", "tools_inspect", "tools_objects", "tools_edit", "tools_modifiers",
                 "tools_surface", "tools_sculpt", "tools_eye", "tools_io", "tools_texture", "tools_general",
                 "tools_scene", "tools_anim", "tools_quality", "tools_pbr", "tools_editors", "tools_craft", "tools_shape", "tools_looks", "tools_kits", "tools_vehicle", "tools_beings", "tools_critic",
                 "tools_analysis", "tools_shaping", "tools_stages",
                 "tools_nature", "tools_trees", "tools_built", "tools_wear", "tools_audit", "tools_photo", "tools_judge", "tools_present", "tools_ready", "tools_game", "tools_bodies", "tools_damage", "tools_texcheck", "tools_motion", "tools_pipeline", "tools_stack", "tools_rigs", "tools_levels", "tools_look")


def _load_modules():
    from . import core  # noqa: F401
    loaded = []
    for name in _TOOL_MODULES:
        full = "%s.%s" % (__name__, name)
        if full in sys.modules:
            loaded.append(importlib.reload(sys.modules[full]))
        else:
            loaded.append(importlib.import_module(full))
    return loaded


_load_modules()
from . import core, server, checkpoints, ui, updater  # noqa: E402


@persistent
def _on_load(_dummy):
    # snapshots and logs refer to datablocks of the previous file
    checkpoints._CKPTS.clear()
    core.STATE.pop("compare_log", None)


def _autostart():
    prefs = ui.prefs()
    if prefs is None or prefs.autostart:
        try:
            ui.start_from_prefs()
        except OSError as e:
            core.STATE["server_error"] = str(e)
    if prefs is None or prefs.auto_update:
        ui.start_update_check()
    _note_schema()
    return None


def _note_schema():
    """Tell the bridge where this add-on's tool list is, so a self-updated add-on and an older bridge agree."""
    try:
        os.makedirs(updater.home(), exist_ok=True)
        with open(os.path.join(updater.home(), "schema_path"), "w", encoding="utf-8") as fh:
            fh.write(core.schema_path())
    except OSError:
        pass


def register():
    ui.register()
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    if not bpy.app.background:
        bpy.app.timers.register(_autostart, first_interval=0.5, persistent=True)


def unregister():
    server.stop()
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    ui.unregister()
