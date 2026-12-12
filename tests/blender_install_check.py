"""Runs inside Blender (started by tests/test_install.py): install the add-on zip into an empty user
folder, enable it, and prove it works. With --panel it also opens the sidebar tab and saves a screenshot."""
import json
import os
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
zip_path, out_json = argv[0], argv[1]
shot = argv[argv.index("--panel") + 1] if "--panel" in argv else None
port = int(argv[argv.index("--port") + 1])
bpy.context.preferences.view.show_splash = False   # a fresh user folder would cover the panel with the splash


def install():
    bpy.ops.preferences.addon_install(filepath=zip_path, overwrite=True)
    bpy.ops.preferences.addon_enable(module="modelforge")
    import modelforge
    from modelforge import core, server, ui
    prefs = ui.prefs()
    prefs.port = port
    srv = ui.start_from_prefs()
    r = core.call("create_primitive", {"type": "cube", "name": "InstallCube"})
    core.call("validate_mesh", {"object": "InstallCube"})
    core.call("object_info", {"object": "Missing"})
    return {"module_file": modelforge.__file__, "tools": len(core.TOOLS), "missing_handlers": core.missing_handlers(),
            "schema": core.schema_path(), "cube_ok": r["ok"], "running": server.status()["running"], "port": srv.port,
            "token_len": len(prefs.token), "token_file": os.path.isfile(server.token_file()),
            "token_matches_file": open(server.token_file()).read().strip() == prefs.token,
            "blender": bpy.app.version_string, "panel": hasattr(bpy.types, "MODELFORGE_PT_panel")}


def finish(info):
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump(info, fh)


if shot is None:
    try:
        finish(install())
    except Exception as e:  # reported through the JSON so the test shows the reason
        import traceback
        finish({"error": repr(e), "traceback": traceback.format_exc()})
else:
    state = {}

    def step1():
        try:
            state["info"] = install()
            win = bpy.context.window_manager.windows[0]
            for area in win.screen.areas:
                if area.type == "VIEW_3D":
                    area.spaces.active.show_region_ui = True
                    area.tag_redraw()
        except Exception as e:
            import traceback
            state["info"] = {"error": repr(e), "traceback": traceback.format_exc()}
        return None

    def step1b():   # the sidebar has to be drawn once before its tab can be chosen
        win = bpy.context.window_manager.windows[0]
        for area in win.screen.areas:
            if area.type == "VIEW_3D":
                for region in area.regions:
                    if region.type == "UI":
                        try:
                            region.active_panel_category = "ModelForge"
                        except Exception as e:
                            state["info"]["category_error"] = repr(e)
                area.tag_redraw()
        return None

    def step2():
        try:
            win = bpy.context.window_manager.windows[0]
            with bpy.context.temp_override(window=win, screen=win.screen):
                bpy.ops.screen.screenshot(filepath=shot)
            state["info"]["screenshot"] = os.path.isfile(shot)
        except Exception as e:
            state["info"]["screenshot_error"] = repr(e)
        finish(state["info"])
        bpy.ops.wm.quit_blender()
        return None

    bpy.app.timers.register(step1, first_interval=1.5)
    bpy.app.timers.register(step1b, first_interval=3.0)
    bpy.app.timers.register(step2, first_interval=4.5)
