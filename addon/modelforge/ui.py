"""Preferences, start/stop operators and the sidebar panel."""
import os

import bpy

from . import core, server, updater

ADDON_ID = __package__


def prefs():
    addon = bpy.context.preferences.addons.get(ADDON_ID)
    return addon.preferences if addon else None


def start_from_prefs():
    p = prefs()
    token = server.load_token(p.token if p else None)
    if p is not None and p.token != token:
        p.token = token
    core.STATE.pop("server_error", None)
    env_port = os.environ.get("MODELFORGE_PORT")      # the environment wins over the saved preference
    return server.start(port=int(env_port) if env_port else (p.port if p else None), token=token)


class MODELFORGE_Preferences(bpy.types.AddonPreferences):
    bl_idname = ADDON_ID

    port: bpy.props.IntProperty(name="Port", default=server.DEFAULT_PORT, min=1024, max=65535,
                                description="Localhost port the MCP bridge connects to")
    token: bpy.props.StringProperty(name="Token", default="", subtype="PASSWORD",
                                    description="Shared secret; generated on first start and mirrored to ~/.modelforge/token")
    autostart: bpy.props.BoolProperty(name="Start server when Blender opens", default=True)
    auto_update: bpy.props.BoolProperty(
        name="Update automatically", default=True,
        description="When Blender opens, ask GitHub for the newest ModelForge release and install it for the next start. "
                    "Sends nothing about your scene or files")

    def draw(self, _context):
        col = self.layout.column()
        col.prop(self, "port")
        col.prop(self, "token")
        col.prop(self, "autostart")
        col.label(text="The server listens on 127.0.0.1 only. Token file: %s" % server.token_file())
        col.separator()
        col.prop(self, "auto_update")
        row = col.row()
        row.label(text="Version %d.%d.%d. %s" % (updater.installed_version() + (updater.STATUS["message"],)))
        row.operator("modelforge.check_update", icon="FILE_REFRESH")


class MODELFORGE_OT_start(bpy.types.Operator):
    bl_idname = "modelforge.start"
    bl_label = "Start Server"
    bl_description = "Start listening for the MCP bridge on localhost"

    def execute(self, _context):
        try:
            srv = start_from_prefs()
        except OSError as e:
            core.STATE["server_error"] = str(e)
            self.report({"ERROR"}, "Could not start on that port: %s" % e)
            return {"CANCELLED"}
        self.report({"INFO"}, "ModelForge listening on 127.0.0.1:%d" % srv.port)
        return {"FINISHED"}


class MODELFORGE_OT_stop(bpy.types.Operator):
    bl_idname = "modelforge.stop"
    bl_label = "Stop Server"
    bl_description = "Stop listening"

    def execute(self, _context):
        server.stop()
        return {"FINISHED"}


def poll_update():
    """Timer on the main thread: waits for the background check, then installs what it downloaded."""
    if updater.STATUS["state"] == "checking":
        return 1.0
    if updater.STATUS["state"] == "ready":
        updater.finish_on_main_thread()
        _redraw(None)
    return None


def start_update_check():
    if updater.check_async() and not bpy.app.timers.is_registered(poll_update):
        bpy.app.timers.register(poll_update, first_interval=1.0)


class MODELFORGE_OT_check_update(bpy.types.Operator):
    bl_idname = "modelforge.check_update"
    bl_label = "Check for Updates"
    bl_description = "Ask GitHub for the newest ModelForge release now and install it for the next start"

    def execute(self, _context):
        start_update_check()
        self.report({"INFO"}, updater.STATUS["message"] or "Checking for updates")
        return {"FINISHED"}


class MODELFORGE_PT_panel(bpy.types.Panel):
    bl_label = "ModelForge"
    bl_idname = "MODELFORGE_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "ModelForge"

    def draw(self, _context):
        layout = self.layout
        st = server.status()
        box = layout.box()
        if st["running"]:
            row = box.row()
            row.label(text="Listening on 127.0.0.1:%d" % st["port"], icon="CHECKMARK")
            box.label(text="%d client%s connected, %d calls" % (st["clients"], "" if st["clients"] == 1 else "s", st["calls"]))
            box.operator("modelforge.stop", icon="PAUSE")
        else:
            box.label(text="Server stopped", icon="CANCEL")
            err = core.STATE.get("server_error")
            if err:
                box.label(text=err[:60], icon="ERROR")
            box.operator("modelforge.start", icon="PLAY")
        if updater.STATUS["state"] in ("installed", "error"):
            layout.label(text=updater.STATUS["message"][:70], icon="INFO" if updater.STATUS["state"] == "installed" else "ERROR")
        layout.label(text="Last tool calls")
        calls = list(core.STATE["log"])[-20:]
        col = layout.column(align=True)
        if not calls:
            col.label(text="None yet", icon="INFO")
        for c in reversed(calls):
            row = col.row(align=True)
            row.label(text=c["tool"], icon="CHECKMARK" if c["ok"] else "ERROR")
            sub = row.row(align=True)
            sub.alignment = "RIGHT"
            sub.label(text="%d ms" % c["duration_ms"])
            if not c["ok"] and c.get("error"):
                col.label(text="    " + c["error"].split(":")[0][:40])   # the code; tool_log has the full message


def _redraw(_entry):
    wm = bpy.context.window_manager
    for win in wm.windows:
        for area in win.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


_CLASSES = (MODELFORGE_Preferences, MODELFORGE_OT_start, MODELFORGE_OT_stop, MODELFORGE_OT_check_update, MODELFORGE_PT_panel)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    if _redraw not in core.STATE["listeners"]:
        core.STATE["listeners"].append(_redraw)


def unregister():
    if _redraw in core.STATE["listeners"]:
        core.STATE["listeners"].remove(_redraw)
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
