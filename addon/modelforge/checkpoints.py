"""Checkpoints: exact per-object snapshots held in Blender's memory.

A snapshot is a hidden copy of the object (with a copy of its mesh) that is linked to
no collection. Copies with no users are not written when the file is saved, so
checkpoints live only for the session. The undo stack is never used.
"""
import time
import zlib

import bpy
import numpy as np
from mathutils import Matrix

from . import core
from .core import ToolError, SNAP_PREFIX

MAX_CHECKPOINTS = 50
_CKPTS = []
_next_id = [1]


def _own(data):
    """Object data that belongs in a snapshot: meshes, curves, armatures, cameras, lights. Not shared images."""
    return isinstance(data, bpy.types.ID) and not isinstance(data, bpy.types.Image)


def _action(o):
    ad = o.animation_data
    return ad.action if ad is not None else None


def _physics_collections():
    """The scene collections that decide which objects are simulated."""
    rbw = core.scene().rigidbody_world
    if rbw is None:
        return []
    return [c for c in (rbw.collection, rbw.constraints) if c is not None]


def _mod_object_refs(obj):
    refs = {}
    for mod in obj.modifiers:
        for prop in mod.bl_rna.properties:
            if prop.type == "POINTER" and not prop.is_readonly:
                val = getattr(mod, prop.identifier, None)
                if isinstance(val, bpy.types.Object):
                    refs.setdefault(mod.name, {})[prop.identifier] = val.name
    return refs


def create(label="manual", names=None, auto=False):
    core.ensure_object_mode()
    sc = core.scene()
    all_objs = core.scene_objects()
    if names:
        wanted = []
        for n in names:
            o = sc.objects.get(n)
            if o is not None and o not in wanted:
                wanted.append(o)
    else:
        wanted = all_objs if not auto else []
    cid = _next_id[0]
    _next_id[0] += 1
    ao = core.active_object()
    entry = {"id": cid, "label": label, "auto": auto, "time": time.strftime("%H:%M:%S"),
             "scene_objects": [o.name for o in all_objs], "active": ao.name if ao else None, "objects": {}}
    for o in wanted:
        snap = o.copy()
        if _own(o.data):
            snap.data = o.data.copy()
            snap.data.name = "%s%d.%s" % (SNAP_PREFIX, cid, o.data.name)
        snap.name = "%s%d.%s" % (SNAP_PREFIX, cid, o.name)
        for idb in (snap, snap.data if _own(o.data) else None):
            if idb is not None and hasattr(idb, "is_runtime_data"):
                idb.is_runtime_data = True      # never written into a saved .blend
        act, act_copy = _action(o), None
        if act is not None:
            act_copy = act.copy()
            act_copy.name = "%s%d.%s" % (SNAP_PREFIX, cid, act.name)
            _runtime(act_copy)
        simulated = [c.name for c in _physics_collections() if o.name in c.objects]
        for c in _physics_collections():        # Blender enrols a copy of a rigid body; a snapshot must not be simulated
            if snap.name in c.objects:
                c.objects.unlink(snap)
        parent = o.parent.name if o.parent else None
        snap.parent = None  # keeps matrix_parent_inverse; avoids showing up in parent.children
        entry["objects"][o.name] = {
            "copy": snap.name,
            "simulated": simulated,
            "action": (act.name, act_copy.name) if act is not None else None,
            "data_name": o.data.name if _own(o.data) else None,
            "collections": [c.name for c in o.users_collection],
            "scene_root": sc.collection in o.users_collection,
            "parent": parent,
            "parent_inverse": [list(row) for row in o.matrix_parent_inverse],
            "mod_refs": _mod_object_refs(o),
            "children": [c.name for c in o.children if not c.name.startswith(SNAP_PREFIX)],
        }
    _CKPTS.append(entry)
    while len(_CKPTS) > MAX_CHECKPOINTS:
        _free(_CKPTS.pop(0))
    return entry


def _runtime(idb, on=True):
    if idb is not None and hasattr(idb, "is_runtime_data"):
        idb.is_runtime_data = on


def save_image(img):
    """Remember an image's pixels in the checkpoint of the running call, once, before a tool changes them."""
    if not _CKPTS:
        return
    store = _CKPTS[-1].setdefault("images", {})
    if img.name in store:
        return
    w, h = img.size
    px = np.empty(w * h * img.channels, dtype=np.float32)
    img.pixels.foreach_get(px)
    store[img.name] = {"size": (w, h), "data": zlib.compress(px.tobytes(), 1)}


def save_material(mat):
    """Remember a material (its whole node tree) in the checkpoint of the running call, once."""
    if not _CKPTS:
        return
    e = _CKPTS[-1]
    store = e.setdefault("materials", {})
    if mat.name in store:
        return
    snap = mat.copy()
    snap.name = "%s%d.%s" % (SNAP_PREFIX, e["id"], mat.name)
    _runtime(snap)
    store[mat.name] = snap.name


def note_new(kind, name):
    """Record an image or material created by the running call, so restore can remove it. kind: images | materials."""
    if _CKPTS:
        _CKPTS[-1].setdefault("new_" + kind, []).append(name)


def _restore_surface(entry, remove_new):
    """Put images and materials back to how they were when this checkpoint was taken."""
    later = _CKPTS[_CKPTS.index(entry):]
    imgs, mats, new_i, new_m = {}, {}, [], []
    for e in later:   # the oldest record of each is its state at the checkpoint
        for n, rec in e.get("images", {}).items():
            imgs.setdefault(n, rec)
        for n, snap in e.get("materials", {}).items():
            mats.setdefault(n, snap)
        new_i += e.get("new_images", [])
        new_m += e.get("new_materials", [])
    out = {"images": [], "materials": []}
    for n, rec in imgs.items():
        img = bpy.data.images.get(n)
        if img is None or n in new_i:
            continue
        if tuple(img.size) != tuple(rec["size"]):
            img.scale(*rec["size"])
        img.pixels.foreach_set(np.frombuffer(zlib.decompress(rec["data"]), dtype=np.float32))
        img.update()
        out["images"].append(n)
    for n, snap_name in mats.items():
        snap = bpy.data.materials.get(snap_name)
        if snap is None or n in new_m:
            continue
        new = snap.copy()
        _runtime(new, False)
        cur = bpy.data.materials.get(n)
        if cur is not None:
            cur.user_remap(new)
            bpy.data.materials.remove(cur)
        new.name = n
        out["materials"].append(n)
    if remove_new:
        for n in new_m:
            m = bpy.data.materials.get(n)
            if m is not None:
                bpy.data.materials.remove(m)
        for n in new_i:
            i = bpy.data.images.get(n)
            if i is not None:
                bpy.data.images.remove(i)
    return out


def _free(entry):
    for snap_name in entry.get("materials", {}).values():
        snap = bpy.data.materials.get(snap_name)
        if snap is not None:
            bpy.data.materials.remove(snap)
    for rec in entry["objects"].values():
        if rec.get("action"):
            ac = bpy.data.actions.get(rec["action"][1])
            if ac is not None:
                bpy.data.actions.remove(ac)
        snap = bpy.data.objects.get(rec["copy"])
        if snap is None:
            continue
        data = snap.data
        bpy.data.objects.remove(snap, do_unlink=True)
        if _own(data) and data.users == 0:
            bpy.data.batch_remove([data])


def drop(cid):
    for i, e in enumerate(_CKPTS):
        if e["id"] == cid:
            _free(_CKPTS.pop(i))
            return True
    return False


def clear():
    while _CKPTS:
        _free(_CKPTS.pop())


def find(cid=None):
    if not _CKPTS:
        raise ToolError("NO_CHECKPOINT", "There are no checkpoints yet")
    if cid is None:
        return _CKPTS[-1]
    for e in _CKPTS:
        if e["id"] == cid:
            return e
    raise ToolError("NO_CHECKPOINT", "No checkpoint with id %r" % cid,
                    hint="Stored ids: %s (only the newest %d are kept)" % ([e["id"] for e in _CKPTS], MAX_CHECKPOINTS))


def _remove_object(o):
    data = o.data
    bpy.data.objects.remove(o, do_unlink=True)
    if _own(data) and data.users == 0:
        bpy.data.batch_remove([data])


def restore(cid=None, remove_new=True):
    entry = find(cid)
    core.ensure_object_mode()
    sc = core.scene()
    restored, removed, recreated = [], [], []
    if remove_new:
        known = set(entry["scene_objects"])
        for o in core.scene_objects():
            if o.name not in known:
                removed.append(o.name)
                _remove_object(o)
    new_objs = {}
    for name, rec in entry["objects"].items():
        snap = bpy.data.objects.get(rec["copy"])
        if snap is None:
            continue
        new = snap.copy()
        if _own(snap.data):
            new.data = snap.data.copy()
        for idb in (new, new.data if _own(snap.data) else None):
            if idb is not None and getattr(idb, "is_runtime_data", False):
                idb.is_runtime_data = False     # the restored object is real scene data again
        old = sc.objects.get(name)
        if old is not None:
            old_data = old.data
            old.user_remap(new)
            bpy.data.objects.remove(old, do_unlink=True)
            if _own(old_data) and old_data.users == 0:
                bpy.data.batch_remove([old_data])
            restored.append(name)
        else:
            recreated.append(name)
        new.name = name
        if rec.get("action"):
            saved = bpy.data.actions.get(rec["action"][1])
            if saved is not None:
                back = saved.copy()
                _runtime(back, False)
                cur = bpy.data.actions.get(rec["action"][0])
                if cur is not None:
                    cur.user_remap(back)
                    bpy.data.actions.remove(cur)
                back.name = rec["action"][0]
                if new.animation_data is None:
                    new.animation_data_create()
                if new.animation_data.action is not back:
                    new.animation_data.action = back
        if rec["data_name"] and _own(new.data):
            new.data.name = rec["data_name"]
        targets = [bpy.data.collections.get(c) for c in rec["collections"]]
        targets = [c for c in targets if c is not None]
        if rec["scene_root"] or not targets:
            targets.append(sc.collection)
        for col in list(new.users_collection):
            if col not in targets:
                col.objects.unlink(new)
        for col in targets:
            if new.name not in col.objects:
                col.objects.link(new)
        for c in _physics_collections():
            want, has = c.name in rec.get("simulated", []), new.name in c.objects
            if want and not has:
                c.objects.link(new)
            elif has and not want:
                c.objects.unlink(new)
        new_objs[name] = (new, rec)
    for name, (new, rec) in new_objs.items():
        if rec["parent"]:
            parent = sc.objects.get(rec["parent"])
            if parent is not None:
                new.parent = parent
                new.matrix_parent_inverse = Matrix(rec["parent_inverse"])
        for child_name in rec["children"]:
            child = sc.objects.get(child_name)
            if child is not None and child.parent is None and child_name not in new_objs:
                child.parent = new
        for mod_name, props in rec["mod_refs"].items():
            mod = new.modifiers.get(mod_name)
            if mod is None:
                continue
            for prop, target in props.items():
                if getattr(mod, prop, None) is None:
                    tgt = sc.objects.get(target)
                    if tgt is not None:
                        setattr(mod, prop, tgt)
    active = sc.objects.get(entry["active"]) if entry["active"] else None
    if active is not None:
        try:
            core.set_active(active)
        except ToolError:
            pass
    surface = _restore_surface(entry, remove_new)
    core.view_layer().update()
    return {"checkpoint_id": entry["id"], "label": entry["label"], "restored": restored,
            "removed": removed, "recreated": recreated, "images": surface["images"], "materials": surface["materials"]}


def listing():
    return [{"checkpoint_id": e["id"], "label": e["label"], "auto": e["auto"],
             "objects": list(e["objects"]), "time": e["time"]} for e in _CKPTS]


# --------------------------------------------------------------------------- tools

@core.tool("checkpoint")
def t_checkpoint(a):
    names = a.get("objects")
    if names:
        for n in names:
            core.get_obj(n)
    e = create(a["label"], names=names, auto=False)
    return {"checkpoint_id": e["id"], "label": e["label"], "objects": list(e["objects"]), "kept": len(_CKPTS)}


@core.tool("restore")
def t_restore(a):
    return restore(a.get("checkpoint_id"), a["remove_new_objects"])


@core.tool("checkpoint_list")
def t_checkpoint_list(a):
    return {"checkpoints": listing(), "max": MAX_CHECKPOINTS}


@core.tool("tool_log")
def t_tool_log(a):
    return {"calls": list(core.STATE["log"])[-a["limit"]:]}
