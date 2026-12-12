"""Sculpting tools.

Two brush engines:
  native - Blender's own sculpt brushes, driven through sculpt.brush_stroke inside a context
           override built from a real 3D view. Needs a window (GUI, or xvfb on Linux).
  numpy  - a small deterministic brush set that moves existing vertices directly. Works
           headless and in tests; pair it with voxel_remesh when more geometry is needed.
"""
import itertools
import math

import bpy
import numpy as np
from mathutils import Vector

from . import core
from .core import ToolError, rnd, tool

MASK_ATTR = ".sculpt_mask"
MAX_DABS = 4000

# brush preset -> names to try in the Essentials asset library (4.3+) / legacy tool ids
NATIVE_BRUSHES = {
    "clay_strips": ["Clay Strips"],
    "draw": ["Draw"],
    "inflate": ["Inflate/Deflate", "Inflate"],
    "grab": ["Grab"],
    "smooth": ["Smooth"],
    "crease": ["Crease Polish", "Crease Sharp", "Crease"],
    "pinch": ["Pinch/Magnify", "Pinch"],
    "flatten": ["Flatten/Contrast", "Flatten"],
    "snake_hook": ["Snake Hook"],
    "mask": ["Mask"],
}


# --------------------------------------------------------------------------- mode helpers

def _dyntopo_on():
    so = bpy.context.sculpt_object if hasattr(bpy.context, "sculpt_object") else None
    so = so or core.active_object()
    try:
        return bool(so and so.use_dynamic_topology_sculpting)
    except AttributeError:
        return False


def enter_sculpt(o):
    core.set_active(o)
    if o.mode != "SCULPT":
        bpy.ops.object.mode_set(mode="SCULPT")
    detail = float(o.get("mf_dyntopo", 0.0) or 0.0)
    if detail > 0:
        sc = core.scene().tool_settings.sculpt
        if not _dyntopo_on():
            bpy.ops.sculpt.dynamic_topology_toggle()
        try:
            sc.detail_type_method = "CONSTANT"
            scale = max(abs(s) for s in o.matrix_world.to_scale()) or 1.0
            sc.constant_detail_resolution = max(0.001, 1.0 / (detail / scale))
        except (AttributeError, TypeError):
            pass
    elif _dyntopo_on():
        bpy.ops.sculpt.dynamic_topology_toggle()


@tool("sculpt_mode")
def sculpt_mode(a):
    o = core.get_obj(a, mesh=True)
    if a["action"] == "enter":
        enter_sculpt(o)
    else:
        core.set_active(o)
        core.ensure_object_mode()
    return {"object": o.name, "mode": o.mode, "dyntopo": float(o.get("mf_dyntopo", 0.0) or 0.0) > 0}


@tool("sculpt_dyntopo")
def sculpt_dyntopo(a):
    o = core.get_obj(a, mesh=True)
    if a["enabled"]:
        if a["detail_size"] <= 0:
            raise ToolError("BAD_ARGUMENT", "detail_size must be positive")
        o["mf_dyntopo"] = float(a["detail_size"])
    else:
        o["mf_dyntopo"] = 0.0
    return {"object": o.name, "dyntopo": bool(a["enabled"]), "detail_size": a["detail_size"] if a["enabled"] else None,
            "note": "Recorded on the object. Blender switches dynamic topology on (and triangulates the mesh) when the next "
                    "native sculpt_stroke runs. The numpy engine ignores it."}


@tool("multires_setup")
def multires_setup(a):
    o = core.get_obj(a, mesh=True)
    core.set_active(o)
    mod = next((m for m in o.modifiers if m.type == "MULTIRES"), None)
    if mod is None:
        mod = o.modifiers.new("Multires", "MULTIRES")
    for _ in range(a["levels"]):
        with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]):
            bpy.ops.object.multires_subdivide(modifier=mod.name, mode="CATMULL_CLARK")
    mod.levels = mod.total_levels
    mod.sculpt_levels = mod.total_levels
    mod.render_levels = mod.total_levels
    return {"object": o.name, "modifier": mod.name, "total_levels": mod.total_levels, "sculpt_level": mod.sculpt_levels,
            "note": "Native sculpt strokes edit the highest level. The numpy engine moves the base cage only."}


@tool("voxel_remesh")
def voxel_remesh(a):
    o = core.get_obj(a, mesh=True)
    size = a["voxel_size"]
    if size <= 0:
        raise ToolError("BAD_ARGUMENT", "voxel_size must be positive")
    core.view_layer().update()
    dims = [max(d, size) for d in o.dimensions]
    cells = (dims[0] / size) * (dims[1] / size) * (dims[2] / size)
    est_faces = 2 * (dims[0] * dims[1] + dims[1] * dims[2] + dims[0] * dims[2]) / (size * size)
    if cells > 4e8 or est_faces > 6e6:
        raise ToolError("TOO_DENSE", "voxel_size %.5g on an object of size %s would create roughly %d faces" % (size, rnd(dims, 3), est_faces),
                        hint="Use a voxel size of about %.4g (1/100 of the largest dimension) or larger." % (max(dims) / 100.0))
    core.set_active(o)
    scale = max(abs(s) for s in o.matrix_world.to_scale()) or 1.0
    method = "voxel_remesh"
    try:
        o.data.remesh_voxel_size = size / scale
        with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]):
            res = bpy.ops.object.voxel_remesh()
        if "FINISHED" not in res or not o.data.polygons:
            raise RuntimeError("operator returned %s" % res)
    except (RuntimeError, AttributeError) as e:
        method = "remesh_modifier"
        mod = o.modifiers.new("mf_voxel", "REMESH")
        mod.mode = "VOXEL"
        mod.voxel_size = size / scale
        try:
            with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o]):
                bpy.ops.object.modifier_apply(modifier=mod.name)
        except RuntimeError as e2:
            raise ToolError("REMESH_FAILED", "Voxel remesh failed (%s) and the modifier fallback failed (%s)" % (e, e2))
    if not o.data.polygons:
        raise ToolError("REMESH_FAILED", "Voxel remesh produced no faces",
                        hint="The voxel size is larger than the object, or the mesh has no volume. Use a smaller voxel_size.")
    o.data.polygons.foreach_set("use_smooth", [a["smooth_shading"]] * len(o.data.polygons))
    o.data.update()
    return {"object": o.name, "voxel_size": size, "verts": len(o.data.vertices), "faces": len(o.data.polygons), "method": method}


def _mask_array(me, create=False):
    attr = me.attributes.get(MASK_ATTR)
    if attr is None:
        if not create:
            return None, np.zeros(len(me.vertices), dtype=np.float32)
        attr = me.attributes.new(MASK_ATTR, "FLOAT", "POINT")
    vals = np.empty(len(me.vertices), dtype=np.float32)
    attr.data.foreach_get("value", vals)
    return attr, vals


@tool("sculpt_mask")
def sculpt_mask(a):
    o = core.get_obj(a, mesh=True)
    me = o.data
    n = len(me.vertices)
    if a["action"] == "clear":
        attr = me.attributes.get(MASK_ATTR)
        if attr is not None:
            me.attributes.remove(attr)
        masked = 0
    else:
        attr, vals = _mask_array(me, create=True)
        vals = np.ones(n, dtype=np.float32) if a["action"] == "fill" else 1.0 - vals
        me.attributes[MASK_ATTR].data.foreach_set("value", vals)
        masked = int((vals > 0.5).sum())
    me.update()
    return {"object": o.name, "masked_verts": masked, "verts": n}


# --------------------------------------------------------------------------- stroke helpers

def _resample(points, pressures, spacing):
    """Dabs at even arc-length steps along the whole polyline, so how a stroke was split into points
    does not change how much it builds up."""
    pts = np.array(points, dtype=np.float64)
    prs = np.array(list(pressures) if pressures else [1.0] * len(pts), dtype=np.float64)
    if len(pts) == 1:
        return pts, prs
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    total = float(cum[-1])
    if total < 1e-12:
        return pts[:1], prs[:1]
    steps = max(1, int(math.ceil(total / spacing - 1e-9)))
    if steps + 1 > MAX_DABS:
        raise ToolError("STROKE_TOO_LONG", "Stroke would need %d dabs; the limit is %d" % (steps + 1, MAX_DABS),
                        hint="Use a larger radius or split the stroke.")
    at = np.linspace(0.0, total, steps + 1)
    out_p = np.stack([np.interp(at, cum, pts[:, k]) for k in range(3)], axis=1)
    return out_p, np.interp(at, cum, prs)


def _mirrored(o, points, axes):
    """World-space copies of a point list mirrored across the object's local axes."""
    mw = np.array(o.matrix_world, dtype=np.float64)
    inv = np.linalg.inv(mw)
    pts = np.array(points, dtype=np.float64)
    local = pts @ inv[:3, :3].T + inv[:3, 3]
    out = [pts]
    idx = ["XYZ".index(ax) for ax in sorted(set(axes))]
    for r in range(1, len(idx) + 1):
        for combo in itertools.combinations(idx, r):
            m = local.copy()
            for c in combo:
                m[:, c] *= -1
            out.append(m @ mw[:3, :3].T + mw[:3, 3])
    return out


def _numpy_stroke(o, a):
    me = o.data
    n = len(me.vertices)
    if n == 0:
        raise ToolError("NO_GEOMETRY", "%r has no vertices" % o.name)
    brush, radius, strength = a["brush"], a["radius"], a["strength"]
    sign = 1.0 if a["direction"] == "add" else -1.0
    mw = np.array(o.matrix_world, dtype=np.float64)
    rot, loc = mw[:3, :3], mw[:3, 3]
    co = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    P = co.reshape(-1, 3).astype(np.float64) @ rot.T + loc
    P0 = P.copy()
    nr = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("normal", nr)
    N = nr.reshape(-1, 3).astype(np.float64) @ np.linalg.inv(rot)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    ne = len(me.edges)
    ev = np.empty(ne * 2, dtype=np.int32)
    me.edges.foreach_get("vertices", ev)
    ev = ev.reshape(-1, 2)
    deg = np.maximum(np.bincount(ev.ravel(), minlength=n), 1).astype(np.float64)
    _attr, M = _mask_array(me)
    M = M.astype(np.float64)
    free = 1.0 - M

    def neighbor_avg(idx):
        acc = np.zeros((n, 3))
        np.add.at(acc, ev[:, 0], P[ev[:, 1]])
        np.add.at(acc, ev[:, 1], P[ev[:, 0]])
        return (acc / deg[:, None])[idx]

    def near(p, sharp=1.0):
        d2 = ((P - p) ** 2).sum(axis=1)
        idx = np.flatnonzero(d2 < radius * radius)
        w = (1.0 - d2[idx] / (radius * radius)) ** (2.0 * sharp)
        return idx, w

    def smooth(idx, w, amount):
        if len(idx) and amount > 0:
            P[idx] += (neighbor_avg(idx) - P[idx]) * (w * min(1.0, amount) * free[idx])[:, None]

    spacing = max(radius * 0.25, 1e-6)
    hits = 0
    for pts in _mirrored(o, a["points"], a["symmetry"]):
        if brush in ("grab", "snake_hook"):
            if len(pts) < 2:
                raise ToolError("BAD_ARGUMENT", "%s needs at least two points: where to grab and where to drag to" % brush)
            if brush == "grab":
                idx, w = near(pts[0])
                hits += len(idx)
                P[idx] += (pts[-1] - pts[0]) * (w * min(1.0, strength * 2.0) * free[idx])[:, None]
                smooth(idx, w, a["auto_smooth"])
            else:
                dabs, _pr = _resample(pts, None, spacing)
                for k in range(1, len(dabs)):
                    idx, w = near(dabs[k - 1], sharp=0.5)
                    hits += len(idx)
                    P[idx] += (dabs[k] - dabs[k - 1]) * (w * min(1.0, strength * 2.0) * free[idx])[:, None]
                    smooth(idx, w, a["auto_smooth"])
            continue
        dabs, prs = _resample(pts, a.get("pressures"), spacing)
        per_dab = strength * radius * 0.5 / max(1, min(len(dabs), 4))
        for p, pr in zip(dabs, prs):
            idx, w = near(p)
            if not len(idx):
                continue
            hits += len(idx)
            an = (N[idx] * w[:, None]).sum(axis=0)
            ln = np.linalg.norm(an)
            an = an / ln if ln > 1e-12 else np.array([0.0, 0.0, 1.0])
            f = free[idx]
            k = min(1.0, strength * pr)
            if brush == "draw":
                P[idx] += an * (sign * per_dab * pr * w * f)[:, None]
            elif brush == "clay_strips":
                P[idx] += an * (sign * per_dab * pr * np.sqrt(w) * f)[:, None]
                c = (P[idx] * w[:, None]).sum(axis=0) / w.sum()
                P[idx] -= an * (((P[idx] - c) @ an) * w * 0.3 * k * f)[:, None]
            elif brush == "inflate":
                P[idx] += N[idx] * (sign * per_dab * pr * w * f)[:, None]
            elif brush == "flatten":
                c = (P[idx] * w[:, None]).sum(axis=0) / w.sum()
                P[idx] -= an * (((P[idx] - c) @ an) * w * k * f)[:, None]
            elif brush == "smooth":
                smooth(idx, w, k)
            elif brush in ("pinch", "crease"):
                v = p - P[idx]
                v -= an * (v @ an)[:, None]
                P[idx] += v * (sign * w * k * 0.5 * f)[:, None]
                if brush == "crease":
                    P[idx] -= an * (sign * per_dab * pr * (w ** 2) * f)[:, None]
            elif brush == "mask":
                M[idx] = np.clip(M[idx] + sign * w * k, 0.0, 1.0)
            if a["auto_smooth"] > 0 and brush not in ("smooth", "mask"):
                smooth(idx, w, a["auto_smooth"])
    if hits == 0:
        lo, hi = P.min(axis=0), P.max(axis=0)
        raise ToolError("STROKE_MISSED", "No vertex lies within radius %.4g of any stroke point" % radius,
                        hint="The object spans %s to %s in world space. Put stroke points on its surface or increase radius." % (rnd(lo, 3), rnd(hi, 3)))
    if brush == "mask":
        attr, _ = _mask_array(me, create=True)
        me.attributes[MASK_ATTR].data.foreach_set("value", M.astype(np.float32))
    else:
        inv = np.linalg.inv(mw)
        local = P @ inv[:3, :3].T + inv[:3, 3]
        me.vertices.foreach_set("co", local.astype(np.float32).ravel())
    me.update()
    disp = np.linalg.norm(P - P0, axis=1)
    return {"moved_verts": int((disp > 1e-7).sum()), "max_displacement": round(float(disp.max()), 6),
            "masked_verts": int((M > 0.5).sum())}


def _activate_native_brush(key):
    sc = core.scene().tool_settings.sculpt
    tried = []
    if hasattr(bpy.ops.brush, "asset_activate"):
        for name in NATIVE_BRUSHES[key]:
            for sep in ("/", "\\"):
                ident = sep.join(["brushes", "essentials_brushes-mesh_sculpt.blend", "Brush", name])
                try:
                    bpy.ops.brush.asset_activate(asset_library_type="ESSENTIALS", relative_asset_identifier=ident)
                except (RuntimeError, TypeError) as e:
                    tried.append("%s: %s" % (ident, str(e).strip()[:80]))
                    continue
                if sc.brush is not None and sc.brush.name.split(".")[0] == name:
                    return sc.brush
                tried.append("%s: active brush is %r" % (ident, sc.brush.name if sc.brush else None))
    for name in NATIVE_BRUSHES[key]:
        try:
            bpy.ops.wm.tool_set_by_id(name="builtin_brush." + name.split("/")[0])
            if sc.brush is not None:
                return sc.brush
        except (RuntimeError, TypeError) as e:
            tried.append("tool %s: %s" % (name, str(e).strip()[:80]))
        b = bpy.data.brushes.get(name)
        if b is not None:
            try:
                sc.brush = b
                return b
            except AttributeError:
                pass
    raise ToolError("BRUSH_UNAVAILABLE", "Could not activate the %s brush" % key, tried=tried,
                    hint="Use engine=numpy for this stroke.")


def _unified(sc):
    ts = core.scene().tool_settings
    return getattr(sc, "unified_paint_settings", None) or getattr(ts, "unified_paint_settings", None)


def _eval_coords(o):
    """Local vertex positions of the object as displayed (modifiers and multires applied)."""
    core.view_layer().update()
    ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    ev.to_mesh_clear()
    return co.reshape(-1, 3).copy()


# Brush.size is a radius in pixels up to Blender 4.x and a diameter from 5.0 (measured in 5.1: a size of
# N px moved vertices within N/2 px of the stroke).
SIZE_FACTOR = 2.0 if bpy.app.version >= (5, 0, 0) else 1.0
NATIVE_SPACING = 0.5   # dab spacing as a fraction of the radius; sparser strokes intermittently moved nothing


def _drag_view(targets, normals):
    """View direction for grab-type strokes: square to the drag so the whole motion is on screen,
    and as front-facing as that allows. None when the drag runs along the surface normal."""
    span = targets[-1] - targets[0]
    if span.length < 1e-9:
        return None
    sdir = span.normalized()
    perp = normals[0] - sdir * normals[0].dot(sdir)
    return perp.normalized() if perp.length >= 0.35 else None


def _native_stroke(o, a, ctx):
    from bpy_extras import view3d_utils
    brush_key, radius = a["brush"], a["radius"]
    area, region = ctx["area"], ctx["region"]
    rv3d = area.spaces.active.region_3d
    inv = o.matrix_world.inverted()
    nmat = o.matrix_world.to_3x3().inverted_safe().transposed()
    surf, normals = [], []
    shown = o.evaluated_get(bpy.context.evaluated_depsgraph_get())  # the surface as displayed, modifiers included
    if a.get("pressures") and len(a["pressures"]) != len(a["points"]):
        raise ToolError("BAD_ARGUMENT", "pressures must have one value per point (%d), got %d" % (len(a["points"]), len(a["pressures"])))
    # one stroke sample is one dab: space them like a hand stroke so sparse input still gives a continuous mark
    in_pts, in_prs = _resample(a["points"], a.get("pressures"), max(radius * NATIVE_SPACING, 1e-6))
    in_pts = [Vector(p) for p in in_pts]
    for p in in_pts:
        ok, loc, nrm, _i = shown.closest_point_on_mesh(inv @ p)
        if not ok:
            raise ToolError("STROKE_MISSED", "Could not find the surface near stroke point %s" % rnd(p))
        surf.append(o.matrix_world @ loc)
        normals.append((nmat @ nrm).normalized())
    drag = brush_key in ("grab", "snake_hook")
    targets = in_pts if drag else surf
    if drag and len(a["points"]) < 2:
        raise ToolError("BAD_ARGUMENT", "%s needs at least two points: where to grab and where to drag to" % brush_key)
    if drag and _drag_view(targets, normals) is None:
        raise ToolError("DRAG_ALONG_NORMAL", "A native %s cannot pull straight along the surface normal: the drag has no "
                        "sideways motion for a 2D stroke to follow" % brush_key,
                        hint="Use engine=numpy (or auto) for this drag, or the draw / inflate brush to push the surface out.")
    before = _eval_coords(o)
    n0 = len(before)
    me = o.data
    for ax in "xyz":
        if hasattr(me, "use_mirror_" + ax):
            setattr(me, "use_mirror_" + ax, ax.upper() in a["symmetry"])
    enter_sculpt(o)
    sc = core.scene().tool_settings.sculpt
    brush = _activate_native_brush(brush_key)
    ups = _unified(sc)
    if ups is not None:
        for flag in ("use_unified_size", "use_unified_strength"):
            if hasattr(ups, flag):
                setattr(ups, flag, False)
    brush.strength = min(a["strength"], 10.0)
    if hasattr(brush, "auto_smooth_factor"):
        brush.auto_smooth_factor = a["auto_smooth"]
    if hasattr(brush, "direction"):
        try:
            brush.direction = "ADD" if a["direction"] == "add" else "SUBTRACT"
        except TypeError:
            pass
    saved = (rv3d.view_perspective, rv3d.view_rotation.copy(), rv3d.view_location.copy(), rv3d.view_distance)
    prs = [float(x) for x in in_prs]
    # split where the surface turns away so every chunk is seen from in front
    chunks, cur = [], [0]
    if drag:
        chunks = [list(range(len(targets)))]
    else:
        for i in range(1, len(targets)):
            if normals[i].dot(normals[cur[0]]) < 0.5:
                chunks.append(cur)
                cur = [i]
            else:
                cur.append(i)
        chunks.append(cur)
    strokes = 0
    try:
        for chunk in chunks:
            nrm = sum((normals[i] for i in chunk), Vector((0, 0, 0)))
            if drag:
                nrm = _drag_view(targets, normals)
            if nrm.length < 1e-6:
                nrm = normals[chunk[0]]
            nrm.normalize()
            pts = [targets[i] for i in chunk]
            center = sum(pts, Vector((0, 0, 0))) / len(pts)
            extent = max((p - center).length for p in pts) + radius
            right = nrm.orthogonal().normalized()
            up = nrm.cross(right).normalized()
            from .tools_eye import basis_matrix
            rv3d.view_perspective = "ORTHO"
            rv3d.view_rotation = basis_matrix(right, up, nrm, (0, 0, 0)).to_quaternion()
            rv3d.view_location = center
            rv3d.view_distance = extent * 4.0
            rv3d.update()
            c2 = view3d_utils.location_3d_to_region_2d(region, rv3d, center)
            r2 = view3d_utils.location_3d_to_region_2d(region, rv3d, center + right * radius)
            if c2 is None or r2 is None:
                raise ToolError("PROJECTION_FAILED", "Could not project the stroke into the 3D view")
            px = max(1, int(round((r2 - c2).length * SIZE_FACTOR)))
            brush.size = px
            if hasattr(brush, "use_locked_size"):
                brush.use_locked_size = "VIEW"
            elems = []
            for k, i in enumerate(chunk):  # "location" is in object space, "mouse" in region pixels
                m2 = view3d_utils.location_3d_to_region_2d(region, rv3d, targets[i])
                elems.append({"name": "", "location": tuple(inv @ targets[i]),  "mouse": (m2.x, m2.y), "mouse_event": (m2.x, m2.y),
                              "pressure": float(prs[i]), "size": float(px), "pen_flip": False, "x_tilt": 0.0, "y_tilt": 0.0,
                              "time": k * 0.02, "is_start": k == 0})
            if len(elems) == 1:  # a single dab still needs a second sample to register
                e2 = dict(elems[0])
                e2["is_start"], e2["time"] = False, 0.02
                elems.append(e2)
            for e in elems:
                e.pop("pen_flip", None)
            res = bpy.ops.sculpt.brush_stroke(stroke=elems, mode="NORMAL")
            if "FINISHED" not in res:
                raise ToolError("STROKE_FAILED", "sculpt.brush_stroke returned %s" % sorted(res))
            strokes += 1
    finally:
        rv3d.view_perspective, rv3d.view_rotation, rv3d.view_location, rv3d.view_distance = saved
        rv3d.update()
    bpy.ops.object.mode_set(mode="OBJECT")  # flush the sculpt session into the mesh
    after = _eval_coords(o)
    n1 = len(after)
    out = {"strokes": strokes, "brush_asset": brush.name}
    if n1 == n0:
        disp = np.linalg.norm(after - before, axis=1)
        scale = max(abs(s) for s in o.matrix_world.to_scale()) or 1.0
        out["moved_verts"] = int((disp > 1e-7).sum())
        out["max_displacement"] = round(float(disp.max()) * scale, 6) if n1 else 0.0
    else:
        out["moved_verts"] = None
        out["max_displacement"] = None
        out["topology_changed"] = {"verts_before": n0, "verts_after": n1}
    _attr, m = _mask_array(o.data)
    out["masked_verts"] = int((m > 0.5).sum())
    return out


@tool("sculpt_stroke")
def sculpt_stroke(a):
    o = core.get_obj(a, mesh=True)
    if a["radius"] <= 0:
        raise ToolError("BAD_ARGUMENT", "radius must be positive")
    if a.get("pressures") and len(a["pressures"]) != len(a["points"]):
        raise ToolError("BAD_ARGUMENT", "pressures must have one value per point (%d), got %d" % (len(a["points"]), len(a["pressures"])))
    engine = a["engine"]
    ctx = core.gui_context()
    notes = []
    if a["brush"] not in ("grab", "snake_hook") and len(o.data.polygons):
        # a point a little off the surface is still meant to be on it: move it to the nearest surface point
        inv, mw = o.matrix_world.inverted(), o.matrix_world
        reach = max(4.0 * a["radius"], 0.2 * max(o.dimensions))
        pts, moved, far = [], 0, 0.0
        for p in a["points"]:
            ok, loc, _n, _i = o.closest_point_on_mesh(inv @ Vector(p))
            w = mw @ loc if ok else None
            d = (w - Vector(p)).length if ok else None
            if ok and a["radius"] * 0.25 < d <= reach:
                pts.append(list(w))
                moved += 1
                far = max(far, d)
            else:
                pts.append(list(p))
        if moved:
            a = dict(a, points=pts)
            notes.append("%d stroke points were moved onto the surface (up to %.3g m)." % (moved, far))
    if engine == "native" and ctx is None:
        raise ToolError("NO_GUI", "Native sculpt brushes need a 3D view, and Blender is running without a window",
                        hint="Use engine=numpy (or auto), or start Blender with a window (xvfb-run on a headless Linux machine).")
    if engine == "auto":
        engine = "native" if ctx is not None else "numpy"
        if engine == "native" and a["brush"] in ("grab", "snake_hook") and len(a["points"]) >= 2:
            inv = o.matrix_world.inverted()
            ok, _loc, nrm, _i = o.closest_point_on_mesh(inv @ Vector(a["points"][0]))
            if ok:
                n0 = (o.matrix_world.to_3x3().inverted_safe().transposed() @ nrm).normalized()
                if _drag_view([Vector(p) for p in a["points"]], [n0]) is None:
                    engine = "numpy"
                    notes.append("Drag runs along the surface normal, which a native 2D stroke cannot follow; used the numpy engine.")
    if engine == "numpy":
        if any(m.type == "MULTIRES" for m in o.modifiers):
            notes.append("numpy engine moved the multires base cage only; the detail levels need engine=native.")
        if float(o.get("mf_dyntopo", 0.0) or 0.0) > 0:
            notes.append("numpy engine does not add geometry; dyntopo needs engine=native. Use voxel_remesh for more detail.")
        res = _numpy_stroke(o, a)
    else:
        res = _native_stroke(o, a, ctx)
        if res.get("moved_verts") == 0 and a["brush"] != "mask":
            raise ToolError("STROKE_MISSED", "The native stroke ran but moved nothing",
                            hint="Check that the points lie on the visible surface and the radius is not tiny; or retry with engine=numpy.")
    core.view_layer().update()
    bb = core.bbox_dict([o], evaluated=False)
    out = {"object": o.name, "engine": engine, "brush": a["brush"], "points": len(a["points"]),
           "verts": len(o.data.vertices), "bbox_world": {"min": bb["min"], "max": bb["max"]}}
    out.update(res)
    if notes:
        out["notes"] = notes
    return out
