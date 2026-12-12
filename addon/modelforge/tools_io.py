"""File tools and the Python escape hatch."""
import json
import os
import time

import bpy

from . import core, server
from .core import ToolError, tool


@tool("save_blend")
def save_blend(a):
    path = a.get("filepath") or bpy.data.filepath
    if not path:
        raise ToolError("MISSING_ARGUMENT", "The scene has never been saved; pass filepath")
    path = os.path.abspath(bpy.path.abspath(path))
    if not path.lower().endswith(".blend"):
        path += ".blend"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    backup = core.backup_existing(path)
    core.ensure_object_mode()
    from . import tools_texture
    packed = tools_texture.pack_unsaved()      # painted textures that exist only in memory would be lost
    bpy.ops.wm.save_as_mainfile(filepath=path, check_existing=False)
    return {"filepath": path, "backup": backup, "size_bytes": os.path.getsize(path), "textures_packed": packed}


@tool("export_model")
def export_model(a):
    path = os.path.abspath(bpy.path.abspath(a["filepath"]))
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".glb", ".gltf", ".fbx", ".obj", ".stl"):
        raise ToolError("BAD_ARGUMENT", "Unsupported export extension %r" % ext, hint="Use .glb, .gltf, .fbx, .obj or .stl")
    objs = core.get_objs(a.get("objects"))
    if not a["allow_issues"]:
        from . import tools_craft as craft
        issues = craft.critical_issues(objs)
        if issues:
            raise ToolError("NOT_FINISHED", "The model has %d critical issues: %s" % (len(issues), "; ".join("%s: %s" % (i["object"], i["issue"]) for i in issues[:6])),
                            hint="Call finalize_asset to fix them (or: %s). To export anyway pass allow_issues=true." % issues[0]["fix"], details={"issues": issues[:20]})
    os.makedirs(os.path.dirname(path), exist_ok=True)
    backup = core.backup_existing(path)
    core.ensure_object_mode()
    scene_backup = _scene_backup(path)
    core.set_active(objs[0])
    for o in objs:
        o.select_set(True)
    mods = a["apply_modifiers"]
    try:
        if ext in (".glb", ".gltf"):
            bpy.ops.export_scene.gltf(filepath=path, export_format="GLB" if ext == ".glb" else "GLTF_SEPARATE",
                                      use_selection=True, export_apply=mods)
        elif ext == ".fbx":
            bpy.ops.export_scene.fbx(filepath=path, use_selection=True, use_mesh_modifiers=mods)
        elif ext == ".obj":
            bpy.ops.wm.obj_export(filepath=path, export_selected_objects=True, apply_modifiers=mods)
        else:
            bpy.ops.wm.stl_export(filepath=path, export_selected_objects=True, apply_modifiers=mods)
    except AttributeError as e:
        raise ToolError("EXPORTER_UNAVAILABLE", "The %s exporter is not available: %s" % (ext, e),
                        hint="Enable the matching import-export add-on in Blender's preferences.")
    if not os.path.isfile(path):
        raise ToolError("EXPORT_FAILED", "The exporter finished but wrote no file at %s" % path)
    return {"filepath": path, "format": ext[1:], "objects": [o.name for o in objs], "backup": backup,
            "scene_backup": scene_backup, "size_bytes": os.path.getsize(path)}


def _scene_backup(target):
    """Save the working scene as a .blend into backups/ before a file outside it is written."""
    bdir = os.environ.get("MODELFORGE_BACKUPS") or os.path.join(os.path.dirname(target), "backups")
    os.makedirs(bdir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(target))[0]
    dst = os.path.join(bdir, "%s_scene_%s.blend" % (stem, time.strftime("%Y%m%d_%H%M%S")))
    n = 1
    while os.path.exists(dst):
        dst = os.path.join(bdir, "%s_scene_%s_%d.blend" % (stem, time.strftime("%Y%m%d_%H%M%S"), n))
        n += 1
    try:
        bpy.ops.wm.save_as_mainfile(filepath=dst, copy=True, check_existing=False)
    except RuntimeError as e:
        raise ToolError("BACKUP_FAILED", "Could not save the scene backup, so nothing was exported: %s" % str(e).strip()[:200],
                        hint="Check that %s is writable and the path is not too long (Windows stops at 260 characters), "
                             "or set MODELFORGE_BACKUPS to another folder." % bdir)
    return dst


def _jsonable(v):
    try:
        json.dumps(v)
        return v
    except (TypeError, ValueError):
        return repr(v)


@tool("execute_python")
def execute_python(a):
    import bmesh
    import mathutils
    log_file = os.path.join(server.config_dir(), "python_calls.log")
    with open(log_file, "a", encoding="utf-8") as fh:
        fh.write("---- %s pid=%d\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), os.getpid(), a["code"]))
    env = {"bpy": bpy, "bmesh": bmesh, "mathutils": mathutils, "result": None}
    exec(compile(a["code"], "<execute_python>", "exec"), env)  # noqa: S102 - explicit, gated escape hatch
    return {"result": _jsonable(env.get("result")), "log_file": log_file}
