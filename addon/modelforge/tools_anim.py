"""Animation, rigging and physics."""
import math
import os

import bpy
import numpy as np
from mathutils import Vector

from . import core
from . import tools_eye as eye
from . import tools_general as general
from .core import ToolError, tool, rnd


# --------------------------------------------------------------------------- f-curves (legacy and slotted actions)

def fcurve_sets(idb):
    """[(collection the curves live in, [fcurves])] for a datablock's assigned action."""
    ad = getattr(idb, "animation_data", None)
    if ad is None or ad.action is None:
        return []
    act = ad.action
    slot = getattr(ad, "action_slot", None)
    if hasattr(act, "layers") and slot is not None:
        out = []
        for layer in act.layers:
            for strip in layer.strips:
                try:
                    bag = strip.channelbag(slot)
                except (AttributeError, TypeError, RuntimeError):
                    bag = None
                if bag is not None:
                    out.append((bag.fcurves, list(bag.fcurves)))
        return out
    if hasattr(act, "fcurves"):
        return [(act.fcurves, list(act.fcurves))]
    return []


def _owner(a):
    o = core.get_obj(a, required=not core.active_object())
    if a.get("bone"):
        if o.type != "ARMATURE":
            raise ToolError("NOT_AN_ARMATURE", "%r is not an armature, so it has no bones" % o.name)
        pb = o.pose.bones.get(a["bone"])
        if pb is None:
            raise ToolError("BONE_NOT_FOUND", "No bone %r" % a["bone"], hint="Bones: %s" % [b.name for b in o.pose.bones])
        return o, pb
    return o, o


def _target(a):
    o, base = _owner(a)
    path = a["property"]
    if base is not o and path == "rotation_euler" and base.rotation_mode in ("QUATERNION", "AXIS_ANGLE"):
        base.rotation_mode = "XYZ"
    r = general.resolve(path, base)
    if r["prop"] is None or not general._is_struct(r["owner"]):
        raise ToolError("NOT_ANIMATABLE", "%r is not a property that can be keyed" % path,
                        hint="Examples: location, rotation_euler, scale, data.lens, modifiers[\"Bevel\"].width")
    if not r["prop"].is_animatable:
        raise ToolError("NOT_ANIMATABLE", "%s.%s cannot be animated" % (type(r["owner"]).__name__, r["prop"].identifier))
    idx = r["index"] if isinstance(r["index"], int) else -1
    return o, base, r["owner"], r["prop"], idx


@tool("frame_set")
def frame_set(a):
    sc = core.scene()
    if a.get("frame_start") is not None:
        sc.frame_start = a["frame_start"]
    if a.get("frame_end") is not None:
        sc.frame_end = a["frame_end"]
    if a.get("fps"):
        sc.render.fps = a["fps"]
    if a.get("frame") is not None:
        sc.frame_set(a["frame"])
    return {"frame": sc.frame_current, "frame_start": sc.frame_start, "frame_end": sc.frame_end, "fps": sc.render.fps,
            "seconds": round((sc.frame_end - sc.frame_start + 1) / sc.render.fps, 3)}


@tool("keyframe_insert")
def keyframe_insert(a):
    o, base, owner, prop, idx = _target(a)
    frames = []
    for i, k in enumerate(a["keys"]):
        if "frame" not in k or isinstance(k["frame"], bool) or not isinstance(k["frame"], (int, float)):
            raise ToolError("BAD_ARGUMENT", "keys[%d] needs a numeric frame" % i)
        if k.get("value") is not None:
            general.assign(a["property"], k["value"], base)
        if not owner.keyframe_insert(data_path=prop.identifier, frame=k["frame"], index=idx):
            raise ToolError("KEYFRAME_FAILED", "Blender did not insert a key for %s at frame %s" % (a["property"], k["frame"]))
        frames.append(float(k["frame"]))
    idb = owner.id_data
    full = owner.path_from_id(prop.identifier)
    n = 0
    for _coll, fcs in fcurve_sets(idb):
        for fc in fcs:
            if fc.data_path != full or (idx >= 0 and fc.array_index != idx):
                continue
            n += 1
            for kp in fc.keyframe_points:
                if kp.co.x in frames:
                    kp.interpolation = a["interpolation"]
            fc.update()
    sc = core.scene()
    sc.frame_set(sc.frame_current)
    return {"object": o.name, "property": a["property"], "keys_inserted": len(frames), "frame_range": [min(frames), max(frames)], "fcurves": n}


@tool("keyframe_delete")
def keyframe_delete(a):
    o, base, owner, prop, idx = _target(a)
    full = owner.path_from_id(prop.identifier)
    frames = a.get("frames")
    removed = 0
    for coll, fcs in fcurve_sets(owner.id_data):
        for fc in fcs:
            if fc.data_path != full or (idx >= 0 and fc.array_index != idx):
                continue
            if frames is None:
                removed += len(fc.keyframe_points)
                coll.remove(fc)
            else:
                for kp in [kp for kp in fc.keyframe_points if int(round(kp.co.x)) in frames]:
                    fc.keyframe_points.remove(kp)
                    removed += 1
                fc.update()
    if not removed:
        raise ToolError("NO_KEYS", "%r has no keyframes on %s%s" % (o.name, a["property"], " at those frames" if frames else ""),
                        hint="animation_info lists what is animated.")
    return {"object": o.name, "property": a["property"], "removed": removed}


@tool("animation_info")
def animation_info(a):
    o = core.get_obj(a, required=not core.active_object())
    sc = core.scene()
    curves, lo, hi = [], None, None
    owners = [("object", o)]
    if o.data is not None:
        owners.append(("data", o.data))
        if getattr(o.data, "shape_keys", None) is not None:
            owners.append(("shape_keys", o.data.shape_keys))
    for label, idb in owners:
        for _coll, fcs in fcurve_sets(idb):
            for fc in fcs:
                keys = [[round(kp.co.x, 3), round(kp.co.y, 5)] for kp in fc.keyframe_points]
                if keys:
                    lo = keys[0][0] if lo is None else min(lo, keys[0][0])
                    hi = keys[-1][0] if hi is None else max(hi, keys[-1][0])
                curves.append({"owner": label, "property": fc.data_path, "index": fc.array_index, "key_count": len(keys),
                               "keys": keys[:a["max_keys"]],
                               "interpolation": sorted({kp.interpolation for kp in fc.keyframe_points}),
                               "note": "rotation values are radians here" if "rotation" in fc.data_path else None})
    return {"object": o.name, "scene": {"frame": sc.frame_current, "frame_start": sc.frame_start, "frame_end": sc.frame_end, "fps": sc.render.fps},
            "curves": curves, "frame_range": [lo, hi] if lo is not None else None}


@tool("animation_contact_sheet")
def animation_contact_sheet(a):
    sc = core.scene()
    objs = core.get_objs(a.get("objects"))
    frames = a.get("frames")
    if not frames:
        n = min(6, sc.frame_end - sc.frame_start + 1)
        frames = sorted({int(round(sc.frame_start + (sc.frame_end - sc.frame_start) * i / max(1, n - 1))) for i in range(n)})
    keep = sc.frame_current
    right, up, d = eye.view_basis(a["view"])
    try:
        lo_r = lo_u = lo_d = float("inf")
        hi_r = hi_u = hi_d = float("-inf")
        where, poses = {}, {}
        for f in frames:
            sc.frame_set(f)
            core.view_layer().update()
            lo, hi = core.world_bbox(objs)
            for c in eye._corners(lo, hi):
                lo_r, hi_r = min(lo_r, c.dot(right)), max(hi_r, c.dot(right))
                lo_u, hi_u = min(lo_u, c.dot(up)), max(hi_u, c.dot(up))
                lo_d, hi_d = min(lo_d, c.dot(d)), max(hi_d, c.dot(d))
            where[f] = {o.name: o.matrix_world.translation.copy() for o in objs}
            poses[f] = {o.name: o.matrix_world.copy() for o in core.scene_objects() if o.rigid_body is not None}
        span = max(hi_r - lo_r, hi_u - lo_u, 1e-6) * 1.15
        center = right * ((lo_r + hi_r) / 2) + up * ((lo_u + hi_u) / 2) + d * (hi_d + 1.0)
        cam = eye.basis_matrix(right, up, d, center)
        res = a["resolution"]
        tiles = []
        tmp = os.path.join(core.out_dir(), "_anim_tile.png")
        for f in frames:
            sc.frame_set(f)
            core.view_layer().update()
            eye.render_to_file(tmp, cam, span, (res, res), a["mode"], "auto", objs, False, clip_end=(hi_d - lo_d) + 20, poses=poses[f])
            tiles.append(eye.read_png(tmp)[..., :3])
        os.remove(tmp)
    finally:
        sc.frame_set(keep)
    cols = min(len(tiles), 4)
    rows = int(math.ceil(len(tiles) / cols))
    sheet = np.full((rows * res + (rows - 1) * 4, cols * res + (cols - 1) * 4, 3), 0.25, dtype=np.float32)
    for i, t in enumerate(tiles):
        y, x = (i // cols) * (res + 4), (i % cols) * (res + 4)
        sheet[y:y + res, x:x + res] = t[:res, :res]
    path = core.out_path(a.get("filepath"), "animation")
    eye.write_png(path, sheet)
    moved = {o.name: round((where[frames[-1]][o.name] - where[frames[0]][o.name]).length, 5) for o in objs}
    return {"filepath": path, "frames": frames, "columns": cols, "rows": rows, "moved": moved, "images": [path],
            "note": "Tiles are in frame order, left to right then top to bottom, all from the same fixed camera."}


@tool("shape_key")
def shape_key(a):
    o = core.get_obj(a, mesh=True)
    act = a["action"]
    keys = o.data.shape_keys

    def need():
        if not a.get("name"):
            raise ToolError("MISSING_ARGUMENT", "%s needs name" % act)
        kb = keys.key_blocks.get(a["name"]) if keys else None
        if kb is None:
            raise ToolError("NOT_FOUND", "No shape key %r" % a["name"], hint="Shape keys: %s" % ([k.name for k in keys.key_blocks] if keys else []))
        return kb

    if act == "add":
        if not a.get("name"):
            raise ToolError("MISSING_ARGUMENT", "add needs name")
        if keys is None:
            o.shape_key_add(name="Basis", from_mix=False)
        kb = o.shape_key_add(name=a["name"], from_mix=False)
        nv = len(o.data.vertices)
        for i, off in enumerate(a.get("offsets") or []):
            idx = off.get("index")
            if not isinstance(idx, int) or not 0 <= idx < nv or len(off.get("offset") or []) != 3:
                raise ToolError("BAD_ARGUMENT", "offsets[%d] needs index 0..%d and offset [x,y,z]" % (i, nv - 1))
            kb.data[idx].co = Vector(kb.data[idx].co) + Vector(off["offset"])
        kb.value = a["value"]
    elif act == "set":
        need().value = a["value"]
    elif act == "remove":
        o.shape_key_remove(need())
    keys = o.data.shape_keys
    return {"object": o.name, "shape_keys": [{"name": k.name, "value": round(k.value, 4)} for k in keys.key_blocks] if keys else []}


@tool("constraint_add")
def constraint_add(a):
    o, base = _owner(a)
    types = [e.identifier for e in bpy.types.Constraint.bl_rna.properties["type"].enum_items]
    kind = a["type"].upper()
    if kind not in types:
        import difflib
        raise ToolError("BAD_ARGUMENT", "No constraint type %r" % a["type"], hint="Closest: %s" % difflib.get_close_matches(kind, types, 5))
    c = base.constraints.new(kind)
    if a.get("name"):
        c.name = a["name"]
    try:
        if a.get("target"):
            if not hasattr(c, "target"):
                raise ToolError("BAD_ARGUMENT", "A %s constraint takes no target" % kind)
            c.target = core.get_obj(a["target"])
            if a.get("subtarget"):
                c.subtarget = a["subtarget"]
        for key, value in (a.get("properties") or {}).items():
            p = c.bl_rna.properties.get(key)
            if p is None or p.is_readonly:
                import difflib
                names = [x.identifier for x in c.bl_rna.properties if not x.is_readonly]
                raise ToolError("NO_SUCH_PROPERTY", "A %s constraint has no settable property %r" % (kind, key),
                                hint="Closest: %s" % difflib.get_close_matches(key, names, 6))
            setattr(c, key, general.to_rna(p, value, "%s.%s" % (kind, key)))
    except Exception:
        base.constraints.remove(c)
        raise
    core.view_layer().update()
    return {"object": o.name, "bone": a.get("bone"), "constraint": c.name, "type": kind}


# --------------------------------------------------------------------------- rigging

@tool("armature_create")
def armature_create(a):
    ad = bpy.data.armatures.new(a["name"])
    o = bpy.data.objects.new(a["name"], ad)
    core.scene().collection.objects.link(o)
    for x in core.scene_objects():
        x.select_set(False)
    core.set_active(o)
    o.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        for i, b in enumerate(a["bones"]):
            if not b.get("name") or len(b.get("head") or []) != 3 or len(b.get("tail") or []) != 3:
                raise ToolError("BAD_ARGUMENT", "bones[%d] needs name, head [x,y,z] and tail [x,y,z]" % i)
            if (Vector(b["head"]) - Vector(b["tail"])).length < 1e-6:
                raise ToolError("BAD_ARGUMENT", "Bone %r has zero length; head and tail must differ" % b["name"])
            eb = ad.edit_bones.new(b["name"])
            eb.head, eb.tail = b["head"], b["tail"]
            if b.get("roll_deg"):
                eb.roll = math.radians(b["roll_deg"])
            if b.get("parent"):
                parent = ad.edit_bones.get(b["parent"])
                if parent is None:
                    raise ToolError("BAD_ARGUMENT", "Bone %r: parent %r is not defined before it" % (b["name"], b["parent"]))
                eb.parent = parent
                eb.use_connect = bool(b.get("connect"))
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    return {"object": o.name, "bones": [{"name": b.name, "parent": b.parent.name if b.parent else None, "length": round(b.length, 5)} for b in ad.bones]}


def _weights(o, bones):
    counts = {}
    weighted = np.zeros(len(o.data.vertices), dtype=bool)
    idx_to_name = {g.index: g.name for g in o.vertex_groups}
    for v in o.data.vertices:
        for g in v.groups:
            nm = idx_to_name.get(g.group)
            if g.weight > 1e-6:
                counts[nm] = counts.get(nm, 0) + 1
                if bones is None or nm in bones:
                    weighted[v.index] = True
    return counts, int((~weighted).sum())


@tool("armature_bind")
def armature_bind(a):
    o = core.get_obj(a, mesh=True)
    arm = core.get_obj(a["armature"])
    if arm.type != "ARMATURE":
        raise ToolError("NOT_AN_ARMATURE", "%r is not an armature" % arm.name)
    for x in core.scene_objects():
        x.select_set(False)
    core.set_active(arm)        # clears the selection, so select the mesh afterwards
    o.select_set(True)
    method = a["method"]
    islands, n_islands = _islands(o)
    if method == "automatic":
        sizes = np.bincount(islands, minlength=n_islands)
        # a figure assembled from separate simple blocks should move like jointed parts, not like one rubber skin
        method = "parts" if n_islands >= 3 and (sizes <= 150).mean() >= 0.8 else "smooth"
    kind = {"smooth": "ARMATURE_AUTO", "parts": "ARMATURE_NAME", "envelope": "ARMATURE_ENVELOPE", "empty": "ARMATURE_NAME"}[method]
    bpy.ops.object.parent_set(type=kind)
    bones = {b.name for b in arm.data.bones}
    counts, unweighted = _weights(o, bones)
    filled = 0
    parts = None
    if method == "parts":
        parts = _part_weights(o, arm, islands, n_islands)
    elif method == "smooth" and unweighted:
        filled = _nearest_bone_weights(o, arm)
    if method != "empty":
        _normalize_weights(o, bones)
        counts, unweighted = _weights(o, bones)
    out = {"object": o.name, "armature": arm.name, "method": method,
           "groups": {b: counts.get(b, 0) for b in sorted(bones)}, "unweighted_vertices": unweighted}
    if parts is not None:
        out["parts"] = parts
        out["note"] = ("The mesh is %d separate pieces, so each piece follows the bone that runs through it and bends only where a "
                       "joint crosses it (%d rigid, %d jointed). Use method=smooth for one continuous skin." % (n_islands, parts["rigid"], parts["jointed"]))
    if filled:
        # Blender's automatic weights give up on overlapping or non-manifold geometry and leave vertices unmoved.
        # Those were filled from the nearest bones instead, so the whole mesh follows the skeleton.
        out["note"] = ("Automatic weights left %d vertices unweighted (overlapping or non-manifold parts); they were weighted "
                       "to their nearest bones instead. Test a bend with pose_bone and look." % filled)
    return out


def _islands(o):
    """Connected piece index per vertex, and the number of pieces."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    island = [-1] * len(bm.verts)
    n = 0
    for v in bm.verts:
        if island[v.index] >= 0:
            continue
        stack = [v]
        island[v.index] = n
        while stack:
            x = stack.pop()
            for e in x.link_edges:
                y = e.other_vert(x)
                if island[y.index] < 0:
                    island[y.index] = n
                    stack.append(y)
        n += 1
    bm.free()
    return np.array(island, dtype=np.int64), n


def _part_weights(o, arm, island, n_islands):
    """Weights for a figure built from separate blocks: a piece is carried whole by the bone that runs through it, and a
    piece that spans a joint (a one-piece leg over thigh and shin) is split cleanly at that joint."""
    deform = [b for b in arm.data.bones if b.use_deform]
    if not deform:
        return {"rigid": 0, "jointed": 0}
    for g in [g for g in o.vertex_groups if g.name in {b.name for b in deform}]:
        o.vertex_groups.remove(g)
    groups = {b.name: o.vertex_groups.new(name=b.name) for b in deform}
    mw = np.array(o.matrix_world)
    co = np.empty(len(o.data.vertices) * 3, dtype=np.float64)
    o.data.vertices.foreach_get("co", co)
    P = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    A = np.array([list(arm.matrix_world @ b.head_local) for b in deform])
    B = np.array([list(arm.matrix_world @ b.tail_local) for b in deform])
    AB = B - A
    L2 = np.maximum((AB * AB).sum(axis=1), 1e-12)
    ts = np.linspace(0.05, 0.95, 10)
    samples = A[:, None, :] + AB[:, None, :] * ts[None, :, None]              # bones x samples x 3
    rigid = jointed = 0
    for k in range(n_islands):
        rows = np.where(island == k)[0]
        Q = P[rows]
        lo, hi = Q.min(axis=0), Q.max(axis=0)
        pad = 0.04 * float((hi - lo).max()) + 1e-6
        inside = np.all((samples >= lo - pad) & (samples <= hi + pad), axis=2).mean(axis=1)      # share of each bone inside the piece
        t = np.clip(((Q[:, None, :] - A[None]) * AB[None]).sum(axis=2) / L2[None], 0.0, 1.0)
        D = np.linalg.norm(Q[:, None, :] - (A[None] + AB[None] * t[..., None]), axis=2)
        cand = np.where(inside >= 0.25)[0]
        if len(cand) == 0:
            cand = np.array([int(np.argmin(D.mean(axis=0)))])
        if len(cand) == 1:
            groups[deform[int(cand[0])].name].add(rows.tolist(), 1.0, "REPLACE")
            rigid += 1
            continue
        jointed += 1
        Dc = D[:, cand]
        order = np.argsort(Dc, axis=1)
        for r, vi in enumerate(rows.tolist()):
            b0, b1 = order[r, 0], order[r, 1]
            d0, d1 = Dc[r, b0], Dc[r, b1]
            w1 = max(0.0, 0.5 - 0.5 * (d1 - d0) / max(1e-9, 0.2 * d1))            # shared only right at the joint
            groups[deform[int(cand[b0])].name].add([vi], 1.0 - w1, "REPLACE")
            if w1 > 0.01:
                groups[deform[int(cand[b1])].name].add([vi], w1, "REPLACE")
    return {"rigid": rigid, "jointed": jointed}


def _normalize_weights(o, bones):
    """Make each vertex's bone weights add up to 1, as game engines and clean deformation expect."""
    idx = {g.index: g for g in o.vertex_groups if g.name in bones}
    for v in o.data.vertices:
        ws = [(g.group, g.weight) for g in v.groups if g.group in idx]
        tot = sum(w for _g, w in ws)
        if tot > 1e-6 and abs(tot - 1.0) > 1e-4:
            for gi, w in ws:
                idx[gi].add([v.index], w / tot, "REPLACE")


def _nearest_bone_weights(o, arm):
    import numpy as np
    deform = [b for b in arm.data.bones if b.use_deform]
    if not deform:
        return 0
    groups = {g.name: g for g in o.vertex_groups}
    for b in deform:
        if b.name not in groups:
            groups[b.name] = o.vertex_groups.new(name=b.name)
    idx = {groups[b.name].index for b in deform}
    todo = [v.index for v in o.data.vertices if sum(g.weight for g in v.groups if g.group in idx) < 1e-4]
    if not todo:
        return 0
    P = np.array([list(o.matrix_world @ o.data.vertices[i].co) for i in todo])
    A = np.array([list(arm.matrix_world @ b.head_local) for b in deform])
    B = np.array([list(arm.matrix_world @ b.tail_local) for b in deform])
    AB = B - A
    L2 = np.maximum((AB * AB).sum(axis=1), 1e-12)
    t = np.clip(((P[:, None, :] - A[None]) * AB[None]).sum(axis=2) / L2[None], 0.0, 1.0)
    D = np.linalg.norm(P[:, None, :] - (A[None] + AB[None] * t[..., None]), axis=2)          # vertex to bone segment
    # A separate piece of the mesh (a head, a shoe) should follow the bone it sits on, not whichever bone happens to
    # pass close to one of its corners: limit each piece to the bone nearest its middle and that bone's neighbours.
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    island = [-1] * len(bm.verts)
    n_islands = 0
    for v in bm.verts:
        if island[v.index] >= 0:
            continue
        stack = [v]
        island[v.index] = n_islands
        while stack:
            x = stack.pop()
            for e in x.link_edges:
                y = e.other_vert(x)
                if island[y.index] < 0:
                    island[y.index] = n_islands
                    stack.append(y)
        n_islands += 1
    bm.free()
    if n_islands > 1:
        isl = np.array([island[i] for i in todo])
        names = [b.name for b in deform]
        for k in set(isl.tolist()):
            rows = np.where(isl == k)[0]
            b0 = int(np.argmin(D[rows].mean(axis=0)))
            near = {b0}
            if deform[b0].parent is not None and deform[b0].parent.name in names:
                near.add(names.index(deform[b0].parent.name))
            near |= {names.index(c.name) for c in deform[b0].children if c.name in names}
            block = np.ones(len(deform), dtype=bool)
            block[list(near)] = False
            D[np.ix_(rows, np.where(block)[0])] = 1e9
    order = np.argsort(D, axis=1)[:, :2]
    for row, vi in enumerate(todo):
        d0, d1 = D[row, order[row, 0]], D[row, order[row, 1]] if len(deform) > 1 else 1e9
        if d1 >= 1e8:
            d1 = 1e9
        # the second bone only shares the vertex near a joint, where both are about as close
        w1 = 0.0 if len(deform) < 2 or d1 >= 1e8 else max(0.0, 0.5 - 0.5 * (d1 - d0) / max(1e-9, 0.35 * d1))
        groups[deform[order[row, 0]].name].add([vi], 1.0 - w1, "REPLACE")
        if w1 > 0.01:
            groups[deform[order[row, 1]].name].add([vi], w1, "REPLACE")
    return len(todo)


@tool("pose_bone")
def pose_bone(a):
    arm = core.get_obj(a["armature"])
    if arm.type != "ARMATURE":
        raise ToolError("NOT_AN_ARMATURE", "%r is not an armature" % arm.name)
    if a["reset"] and not a.get("bone"):
        for pb in arm.pose.bones:
            pb.location, pb.scale = (0, 0, 0), (1, 1, 1)
            pb.rotation_euler, pb.rotation_quaternion = (0, 0, 0), (1, 0, 0, 0)
        core.view_layer().update()
        return {"armature": arm.name, "bone": None, "reset": len(arm.pose.bones)}
    if not a.get("bone"):
        raise ToolError("MISSING_ARGUMENT", "pose_bone needs bone (or reset with no bone to clear the whole pose)")
    pb = arm.pose.bones.get(a["bone"])
    if pb is None:
        raise ToolError("BONE_NOT_FOUND", "No bone %r" % a["bone"], hint="Bones: %s" % [b.name for b in arm.pose.bones])
    pb.rotation_mode = "XYZ"
    keyed = []
    if a["reset"]:
        pb.location, pb.scale, pb.rotation_euler = (0, 0, 0), (1, 1, 1), (0, 0, 0)
    if a.get("rotation_deg") is not None:
        pb.rotation_euler = [math.radians(x) for x in a["rotation_deg"]]
        keyed.append("rotation_euler")
    if a.get("location") is not None:
        pb.location = a["location"]
        keyed.append("location")
    if a.get("scale") is not None:
        pb.scale = a["scale"]
        keyed.append("scale")
    if a.get("frame") is not None:
        for path in keyed or ["rotation_euler", "location", "scale"]:
            pb.keyframe_insert(data_path=path, frame=a["frame"])
    core.view_layer().update()
    return {"armature": arm.name, "bone": pb.name, "rotation_deg": rnd([math.degrees(x) for x in pb.rotation_euler], 3),
            "location": rnd(pb.location), "scale": rnd(pb.scale), "keyed_frame": a.get("frame"),
            "tail_world": rnd(arm.matrix_world @ pb.tail)}


@tool("vertex_group")
def vertex_group(a):
    o = core.get_obj(a, mesh=True)
    act = a["action"]
    if act != "list" and not a.get("name"):
        raise ToolError("MISSING_ARGUMENT", "%s needs name" % act)
    if act == "assign":
        vg = o.vertex_groups.get(a["name"]) or o.vertex_groups.new(name=a["name"])
        nv = len(o.data.vertices)
        if a.get("indices") is not None:
            idx = a["indices"]
            bad = [i for i in idx if not 0 <= i < nv]
            if bad:
                raise ToolError("INDEX_OUT_OF_RANGE", "Vertex indices %s are outside 0..%d" % (bad[:10], nv - 1))
        elif a["vertices"] == "all":
            idx = list(range(nv))
        else:
            idx = [v.index for v in o.data.vertices if v.select]
            if not idx:
                raise ToolError("NOTHING_SELECTED", "No vertices are selected on %r" % o.name, hint="Use select_elements, or pass indices.")
        vg.add(idx, a["weight"], "REPLACE")
    elif act == "remove":
        vg = o.vertex_groups.get(a["name"])
        if vg is None:
            raise ToolError("NOT_FOUND", "No vertex group %r" % a["name"], hint="Groups: %s" % [g.name for g in o.vertex_groups])
        o.vertex_groups.remove(vg)
    counts, _un = _weights(o, None)
    return {"object": o.name, "groups": [{"name": g.name, "vertices": counts.get(g.name, 0)} for g in o.vertex_groups]}


# --------------------------------------------------------------------------- physics

def _apply_props(struct, props, label):
    import difflib
    for key, value in (props or {}).items():
        p = struct.bl_rna.properties.get(key)
        if p is None or p.is_readonly:
            names = [x.identifier for x in struct.bl_rna.properties if not x.is_readonly]
            raise ToolError("NO_SUCH_PROPERTY", "%s has no settable property %r" % (label, key),
                            hint="Closest: %s" % difflib.get_close_matches(key, names, 6))
        setattr(struct, key, general.to_rna(p, value, "%s.%s" % (label, key)))


@tool("physics_add")
def physics_add(a):
    o = core.get_obj(a, mesh=True)
    kind = a["type"]
    for x in core.scene_objects():
        x.select_set(False)
    core.set_active(o)
    o.select_set(True)
    if kind.startswith("rigid_body"):
        if o.rigid_body is None:
            bpy.ops.rigidbody.object_add(type="ACTIVE" if kind.endswith("active") else "PASSIVE")
        rb = o.rigid_body
        rb.type = "ACTIVE" if kind.endswith("active") else "PASSIVE"
        rb.mass, rb.friction, rb.restitution, rb.collision_shape = a["mass"], a["friction"], a["bounciness"], a["collision_shape"]
        _apply_props(rb, a.get("properties"), "rigid body")
        settings = {"type": rb.type, "mass": rb.mass, "friction": rb.friction, "bounciness": rb.restitution, "collision_shape": rb.collision_shape}
        lo, hi = core.world_bbox([o])
        off = ((lo + hi) / 2 - o.matrix_world.translation).length
        if rb.collision_shape in ("BOX", "SPHERE", "CAPSULE", "CYLINDER", "CONE") and off > 0.01 * max(1e-6, (hi - lo).length):
            settings["warning"] = ("Blender centres a %s collision shape on the object's origin, and this origin is %.3g m from the "
                                   "middle of the mesh, so it will collide in the wrong place. Call set_origin to=center first, or use "
                                   "collision_shape CONVEX_HULL." % (rb.collision_shape, off))
    elif kind == "cloth":
        mod = next((m for m in o.modifiers if m.type == "CLOTH"), None) or o.modifiers.new("Cloth", "CLOTH")
        mod.settings.mass = a["mass"]
        if a.get("pin_group"):
            if o.vertex_groups.get(a["pin_group"]) is None:
                raise ToolError("NOT_FOUND", "No vertex group %r to pin" % a["pin_group"], hint="Make it with vertex_group.")
            mod.settings.vertex_group_mass = a["pin_group"]
        _apply_props(mod.settings, a.get("properties"), "cloth")
        settings = {"modifier": mod.name, "mass": mod.settings.mass, "pin_group": mod.settings.vertex_group_mass or None}
    elif kind == "soft_body":
        mod = next((m for m in o.modifiers if m.type == "SOFT_BODY"), None) or o.modifiers.new("Softbody", "SOFT_BODY")
        mod.settings.mass = a["mass"]
        mod.settings.friction = a["friction"]
        _apply_props(mod.settings, a.get("properties"), "soft body")
        settings = {"modifier": mod.name, "mass": mod.settings.mass}
    else:
        mod = next((m for m in o.modifiers if m.type == "COLLISION"), None) or o.modifiers.new("Collision", "COLLISION")
        _apply_props(o.collision, a.get("properties"), "collision")
        settings = {"modifier": mod.name}
    return {"object": o.name, "type": kind, "settings": settings}


@tool("simulation_run")
def simulation_run(a):
    sc = core.scene()
    f0 = a.get("frame_start", sc.frame_start)
    f1 = a.get("frame_end", sc.frame_end)
    if f1 <= f0:
        raise ToolError("BAD_ARGUMENT", "frame_end must be after frame_start")
    if a.get("objects"):
        objs = [core.get_obj(n) for n in a["objects"]]
    else:
        objs = [o for o in core.scene_objects() if o.rigid_body is not None or any(m.type in ("CLOTH", "SOFT_BODY") for m in o.modifiers)]
    if not objs:
        raise ToolError("NO_PHYSICS", "No object has physics", hint="Call physics_add first.")
    if sc.rigidbody_world is not None:
        pc = sc.rigidbody_world.point_cache
        pc.frame_start, pc.frame_end = f0, max(f1, pc.frame_end)
    sc.frame_end = max(sc.frame_end, f1)
    n = a["samples"]
    sample_at = sorted({int(round(f0 + (f1 - f0) * i / (n - 1))) for i in range(n)})
    paths = {o.name: [] for o in objs}
    last = {}
    prev = {}
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        core.view_layer().update()
        for o in objs:
            lo, hi = core.world_bbox([o])
            center = (lo + hi) / 2
            prev[o.name] = last.get(o.name, center)
            last[o.name] = center
            if f in sample_at:
                paths[o.name].append({"frame": f, "location": rnd(o.matrix_world.translation), "center": rnd(center), "lowest_z": round(lo.z, 5)})
    out = {}
    for o in objs:
        p = paths[o.name]
        out[o.name] = {"path": p, "travelled": round((Vector(p[-1]["center"]) - Vector(p[0]["center"])).length, 5),
                       "at_rest": (last[o.name] - prev[o.name]).length < 1e-4}
    return {"frames": [f0, f1], "objects": out}
