"""Shape tools that take a model past assembled boxes and raw sculpts:

shape_section    gives a flat extruded part a real cross-section: rounded or chamfered edges on chosen sides, and taper.
surface_pattern  fine repeating surface detail (checkering, knurling, stippling, ribs) written into the normal map.
cut_details   windows, panels, door lines and holes cut into a part as real geometry, drawn in a view plane.
retopologize  a clean low-poly mesh from a dense sculpt, with the lost detail and colour baked into textures.
trace_outline (helper for create_profile_mesh) the outline of a reference silhouette as profile points.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector

from . import core
from . import tools_eye as eye
from .core import ToolError, rnd, tool

# view: (axis the cut travels along, which side of the object it starts from, the two world axes the shape is drawn in)
BLOCKOUT_IOU = 0.85
_DIRS = {"top": (0, 0, 1), "bottom": (0, 0, -1), "front": (0, -1, 0), "back": (0, 1, 0), "right": (1, 0, 0), "left": (-1, 0, 0)}
_SIDES = {"front": (1, -1, (0, 2)), "back": (1, 1, (0, 2)), "right": (0, 1, (1, 2)), "left": (0, -1, (1, 2)),
          "top": (2, 1, (0, 1)), "bottom": (2, -1, (0, 1))}


# ------------------------------------------------------------------------------------------- outlines
def _outline(shape, i):
    """The closed outline of one shape as a list of (u, v) in view-plane meters."""
    given = [k for k in ("rect", "circle", "points") if shape.get(k) is not None]
    if len(given) != 1:
        raise ToolError("BAD_ARGUMENT", "shapes[%d] needs exactly one of rect, circle or points" % i,
                        hint='{"kind": "recess", "rect": [u0, v0, u1, v1]} or {"circle": [u, v, radius]} or {"points": [[u, v], ...]}')
    if given[0] == "rect":
        r = shape["rect"]
        if len(r) != 4:
            raise ToolError("BAD_ARGUMENT", "shapes[%d].rect must be [u0, v0, u1, v1]" % i)
        u0, u1 = sorted((float(r[0]), float(r[2])))
        v0, v1 = sorted((float(r[1]), float(r[3])))
        if u1 - u0 < 1e-7 or v1 - v0 < 1e-7:
            raise ToolError("BAD_ARGUMENT", "shapes[%d].rect has no area" % i)
        pts = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
        rad = float(shape.get("corner_radius") or 0.0)
        if rad > 0:
            rad = min(rad, (u1 - u0) / 2.001, (v1 - v0) / 2.001)
            pts = []
            for cx, cy, a0 in ((u1 - rad, v0 + rad, -90), (u1 - rad, v1 - rad, 0), (u0 + rad, v1 - rad, 90), (u0 + rad, v0 + rad, 180)):
                for k in range(5):
                    t = math.radians(a0 + 90.0 * k / 4)
                    pts.append((cx + rad * math.cos(t), cy + rad * math.sin(t)))
        return pts
    if given[0] == "circle":
        c = shape["circle"]
        if len(c) != 3 or c[2] <= 0:
            raise ToolError("BAD_ARGUMENT", "shapes[%d].circle must be [u, v, radius]" % i)
        return [(c[0] + c[2] * math.cos(2 * math.pi * k / 32), c[1] + c[2] * math.sin(2 * math.pi * k / 32)) for k in range(32)]
    pts = [(float(p[0]), float(p[1])) for p in shape["points"]]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    if len(pts) < 3:
        raise ToolError("BAD_ARGUMENT", "shapes[%d].points needs at least 3 corners" % i)
    area = sum(pts[k][0] * pts[(k + 1) % len(pts)][1] - pts[(k + 1) % len(pts)][0] * pts[k][1] for k in range(len(pts)))
    return pts if area > 0 else pts[::-1]                       # counter-clockwise


def _offset(pts, d):
    """Move a counter-clockwise outline outward by d (inward when negative), keeping corners mitred."""
    n = len(pts)
    out = []
    for k in range(n):
        p0, p1, p2 = Vector(pts[k - 1]), Vector(pts[k]), Vector(pts[(k + 1) % n])
        e0, e1 = (p1 - p0), (p2 - p1)
        if e0.length < 1e-12 or e1.length < 1e-12:
            out.append(tuple(p1))
            continue
        n0 = Vector((e0.y, -e0.x)).normalized()
        n1 = Vector((e1.y, -e1.x)).normalized()
        m = n0 + n1
        if m.length < 1e-9:
            out.append(tuple(p1 + n0 * d))
            continue
        m.normalize()
        scale = d / max(0.35, m.dot(n0))
        out.append(tuple(p1 + m * scale))
    return out


def _prism(name, loops, axis, plane, a0, a1):
    """A closed solid from one outline (a prism) or two (a ring-shaped tube), spanning a0..a1 along axis."""
    bm = bmesh.new()

    def place(p, d):
        co = [0.0, 0.0, 0.0]
        co[plane[0]], co[plane[1]], co[axis] = p[0], p[1], d
        return co
    rings = [([bm.verts.new(place(p, a0)) for p in lp], [bm.verts.new(place(p, a1)) for p in lp]) for lp in loops]
    n = len(loops[0])
    for near, far in rings:
        for k in range(n):
            j = (k + 1) % n
            bm.faces.new((near[k], near[j], far[j], far[k]))
    if len(rings) == 1:
        bm.faces.new(rings[0][0])
        bm.faces.new(rings[0][1])
    else:
        for side in (0, 1):
            outer, inner = rings[0][side], rings[1][side]
            for k in range(n):
                j = (k + 1) % n
                bm.faces.new((outer[k], outer[j], inner[j], inner[k]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    core.scene().collection.objects.link(ob)
    return ob


def _boolean(target, cutter, op):
    m = target.modifiers.new("mf_cut", "BOOLEAN")
    m.operation = op
    m.object = cutter
    try:
        m.solver = "EXACT"
    except TypeError:
        pass
    while target.modifiers[0] != m:                            # cut the base mesh, under any modifiers already there
        target.modifiers.move(len(target.modifiers) - 1, 0)
    with bpy.context.temp_override(object=target, active_object=target, selected_objects=[target]):
        bpy.ops.object.modifier_apply(modifier=m.name)


def _drop(ob):
    me = ob.data
    bpy.data.objects.remove(ob, do_unlink=True)
    if me.users == 0:
        bpy.data.meshes.remove(me)


def _weld_and_count_open(o, size):
    """Merge the hair-width duplicates a boolean leaves, and count edges that are not shared by exactly two faces."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=size * 2e-5)      # booleans leave vertex pairs microns apart
    n = sum(1 for e in bm.edges if not e.is_manifold)
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    return n


def _volume(o):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    v = abs(bm.calc_volume(signed=True))
    bm.free()
    return v


def blockout_gate(a, what):
    """Detail comes after form. When a reference with a usable outline is loaded, detail tools wait until the block-out
    has been compared with it and is close."""
    if a.get("skip_blockout_check"):
        return
    refs = [r for r in core.scene_objects() if r.get("mf_ref") and eye.ref_mask(r)[1].get("extractable")]
    if not refs:
        return
    logs = core.STATE.get("compare_log", {})
    last = [logs[r.name][-1]["iou"] for r in refs if logs.get(r.name)]
    if not last:
        raise ToolError("BLOCKOUT_NOT_CHECKED", "%s adds detail, but the block-out has not been compared with the reference yet" % what,
                        hint="Finish the large forms first, then call silhouette_compare reference=%r. Detail tools open once it "
                             "scores %.2f or more. skip_blockout_check=true overrides this." % (refs[0].name, BLOCKOUT_IOU))
    if max(last) < BLOCKOUT_IOU:
        raise ToolError("BLOCKOUT_NOT_MATCHED", "%s adds detail, but the block-out only matches the reference at IoU %.2f (needs %.2f)"
                        % (what, max(last), BLOCKOUT_IOU),
                        hint="Fix the proportions first: silhouette_compare lists where the model is too big or missing. "
                             "skip_blockout_check=true overrides this.")


def _area(pts):
    """Signed-free area of a closed 2D outline."""
    s = 0.0
    for (x0, y0), (x1, y1) in zip(pts, list(pts[1:]) + [pts[0]]):
        s += x0 * y1 - x1 * y0
    return abs(s) / 2.0


@tool("cut_details")
def cut_details(a):
    o = core.get_obj(a, mesh=True)
    blockout_gate(a, "cut_details")
    if o.data.shape_keys:
        raise ToolError("HAS_SHAPE_KEYS", "%r has shape keys, which cutting would destroy" % o.name, hint="Cut the details before adding shape keys.")
    if o.data.users > 1:
        raise ToolError("SHARED_MESH", "%r shares its mesh with other objects" % o.name, hint="Use duplicate_object with linked=false first.")
    shapes = a["shapes"]
    if not shapes:
        raise ToolError("BAD_ARGUMENT", "shapes is empty", hint='Give at least one, e.g. {"kind": "recess", "rect": [-0.1, 0.2, 0.1, 0.4]}')
    axis, sign, plane = _SIDES[a["view"]]
    core.ensure_object_mode()
    core.set_active(o)
    core.view_layer().update()
    lo, hi = core.world_bbox([o])
    size = max(hi - lo)
    pad = size * 0.05 + 1e-4
    outside = (hi[axis] + pad) if sign > 0 else (lo[axis] - pad)
    beyond = (lo[axis] - pad) if sign > 0 else (hi[axis] + pad)
    inv = o.matrix_world.inverted()
    ray_dir = Vector((0, 0, 0))
    ray_dir[axis] = -sign
    ldir = (inv.to_3x3() @ ray_dir).normalized()
    names = "xyz"
    where = "The object spans %s %.4g to %.4g and %s %.4g to %.4g in this view." % (
        names[plane[0]], lo[plane[0]], hi[plane[0]], names[plane[1]], lo[plane[1]], hi[plane[1]])
    done = []
    temps = []
    try:
        for i, s in enumerate(shapes):
            kind = s.get("kind", "recess")
            if kind not in ("recess", "groove", "hole"):
                raise ToolError("BAD_ARGUMENT", "shapes[%d].kind %r is not one of recess, groove, hole" % (i, kind))
            pts = _outline(s, i)
            depth = float(s.get("depth") or size * 0.015)
            width = float(s.get("width") or size * 0.008)
            loops = [pts]
            if kind == "groove":
                loops = [_offset(pts, width / 2), _offset(pts, -width / 2)]
                # an outline narrower than the groove has no inside left: cut it as one solid slot
                span = [max(q[k] for q in pts) - min(q[k] for q in pts) for k in (0, 1)]
                if min(span) <= width * 1.05:
                    loops = [loops[0]]
            expected = abs(_area(loops[0]) - (_area(loops[1]) if len(loops) > 1 else 0.0)) * depth
            # where the surface is under this shape, seen from the chosen side
            probes = list(loops[0]) + list(loops[-1]) + [tuple(np.mean(np.array(pts), axis=0))]
            probes += [((p[0] + q[0]) / 2, (p[1] + q[1]) / 2) for p, q in zip(pts, pts[1:] + pts[:1])]
            hits = []
            for p in probes:
                start = Vector((0, 0, 0))
                start[plane[0]], start[plane[1]], start[axis] = p[0], p[1], outside
                ok, loc, _n, _f = o.ray_cast(inv @ start, ldir)
                if ok:
                    hits.append((o.matrix_world @ loc)[axis])
            if not hits:
                raise ToolError("SHAPE_MISSES_OBJECT", "shapes[%d] does not lie over %r seen from the %s" % (i, o.name, a["view"]),
                                hint=where + " Coordinates are world meters: front/back [x, z], left/right [y, z], top/bottom [x, y].")
            vol0, faces0 = _volume(o), len(o.data.polygons)
            slot = None
            if s.get("material"):
                mat = bpy.data.materials.get(s["material"])
                if mat is None:
                    raise ToolError("MATERIAL_NOT_FOUND", "No material named %r" % s["material"], hint="Create it with material_preset or material_create first.")
                if not o.data.materials:
                    o.data.materials.append(None)
                slot = next((k for k, m in enumerate(o.data.materials) if m == mat), None)
                if slot is None:
                    o.data.materials.append(mat)
                    slot = len(o.data.materials) - 1
            open0 = _weld_and_count_open(o, size)
            backup = o.data.copy()
            for attempt in (0, 1, 2):
                grow = attempt * size * 3e-4
                use = [_offset(lp, grow if k == 0 else -grow) for k, lp in enumerate(loops)] if attempt else loops
                dep = depth * (1.0 + 0.06 * attempt)
                if kind == "hole":
                    cutter = _prism("mf_cutter", use, axis, plane, outside, beyond)
                    temps.append(cutter)
                else:
                    deepest = min(hits) if sign > 0 else max(hits)
                    cutter = _prism("mf_cutter", use, axis, plane, outside, deepest - sign * dep * 1.5)
                    temps.append(cutter)
                    # keep only the layer of the cutter that lies within `depth` of the surface, so the cut follows a slope
                    shell = bpy.data.objects.new("mf_shell", o.data.copy())
                    core.scene().collection.objects.link(shell)
                    temps.append(shell)
                    shell.matrix_world = o.matrix_world.copy()
                    off = Vector((0, 0, 0))
                    off[axis] = -sign * dep
                    shell.matrix_world.translation = o.matrix_world.translation + off
                    core.view_layer().update()
                    _boolean(cutter, shell, "DIFFERENCE")
                cutter.data.materials.clear()
                for m in o.data.materials:
                    cutter.data.materials.append(m)
                if slot is None and len(o.data.polygons):             # no material asked for: the cut takes the part's main one
                    idx = np.empty(len(o.data.polygons), dtype=np.int32)
                    o.data.polygons.foreach_get("material_index", idx)
                    slot = int(np.bincount(idx).argmax())
                for poly in cutter.data.polygons:
                    poly.material_index = slot or 0
                if not cutter.data.polygons:
                    done.append({"shape": i, "kind": kind, "cut": False, "note": "nothing to cut here: the surface is further in than the cut reaches"})
                    break
                else:
                    _boolean(o, cutter, "DIFFERENCE")
                    open1 = _weld_and_count_open(o, size)
                    removed = vol0 - _volume(o)
                    # a recess or groove takes out about its area times its depth; far more means the boolean went wrong
                    wrecked = kind != "hole" and vol0 > 0 and removed > max(expected * 4.0, vol0 * 0.002) and removed > vol0 * 0.02
                    if open1 > open0 or wrecked:
                        # the cut met an earlier cut or an edge exactly and left a gap in the surface: undo it and try
                        # again a hair larger; if that fails too, leave the part whole and say so
                        old = o.data
                        keep = old.name
                        o.data = backup.copy()
                        bpy.data.meshes.remove(old)
                        o.data.name = keep
                        while temps:
                            _drop(temps.pop())
                        if attempt < 2:
                            continue
                        done.append({"shape": i, "kind": kind, "cut": False,
                                     "note": ("this cut would have removed far more of the part than its own size; it was left out. "
                                              "Make it smaller or shallower, or model the detail as a separate part") if wrecked else
                                             "this cut would leave a gap in the surface (it meets another cut or an edge exactly); "
                                             "move or resize it slightly"})
                        break
                    vol1 = _volume(o)
                    changed = len(o.data.polygons) != faces0 or abs(vol1 - vol0) > 1e-12
                    row = {"shape": i, "kind": kind, "cut": bool(changed), "volume_removed": float("%.4g" % max(0.0, vol0 - vol1))}
                    if kind != "hole":
                        row["depth"] = round(depth, 5)
                    if kind == "groove":
                        row["width"] = round(width, 5)
                    if not changed:
                        row["note"] = "the shape touched nothing: " + where
                    done.append(row)
                break
            bpy.data.meshes.remove(backup)
            while temps:
                _drop(temps.pop())
    finally:
        while temps:
            _drop(temps.pop())
    if not o.data.polygons:
        raise ToolError("CUT_REMOVED_EVERYTHING", "The cuts removed all of %r" % o.name, hint="Use smaller shapes or a smaller depth. restore brings the object back.")
    core.set_active(o)
    core.run("shade", object=o.name, mode="auto", angle_deg=30)
    made = sum(1 for d in done if d["cut"])
    out = {"object": o.name, "view": a["view"], "cuts_made": made, "shapes": done, "faces": len(o.data.polygons),
            "plane_axes": [names[plane[0]], names[plane[1]]]}
    if len(shapes) >= 8:
        out["advice"] = ("Many small cuts in one part: fine repeating texture (checkering, knurling, stippling, grip ribs) belongs in the "
                         "normal map. surface_pattern writes it there in one call and cannot break the mesh.")
    return out


# ------------------------------------------------------------------------------------------- tracing a reference
def _simplify(pts, tol):
    """Douglas-Peucker on a closed loop."""
    pts = np.asarray(pts, dtype=np.float64)
    n = len(pts)
    if n < 5:
        return pts
    far = int(np.argmax(((pts - pts[0]) ** 2).sum(axis=1)))
    keep = np.zeros(n + 1, dtype=bool)
    ring = np.vstack([pts, pts[:1]])
    keep[[0, far, n]] = True
    stack = [(0, far), (far, n)]
    while stack:
        i0, i1 = stack.pop()
        if i1 - i0 < 2:
            continue
        p0, p1 = ring[i0], ring[i1]
        seg = p1 - p0
        L = np.hypot(*seg)
        mid = ring[i0 + 1:i1]
        if L < 1e-12:
            d = np.hypot(*(mid - p0).T)
        else:
            d = np.abs(seg[0] * (mid[:, 1] - p0[1]) - seg[1] * (mid[:, 0] - p0[0])) / L
        k = int(np.argmax(d))
        if d[k] > tol:
            j = i0 + 1 + k
            keep[j] = True
            stack += [(i0, j), (j, i1)]
    return ring[:-1][keep[:-1]]


def trace_mask(mask):
    """Boundary loops of a boolean image as lists of pixel-corner (x, y), largest first."""
    m = np.pad(mask.astype(bool), 1)
    nxt = {}

    def add(sel, sx, sy, ex, ey):
        ys, xs = np.nonzero(sel)
        for y, x in zip(ys.tolist(), xs.tolist()):
            nxt.setdefault((x + sx, y + sy), []).append((x + ex, y + ey))
    c = m[1:-1, 1:-1]
    add(c & ~m[:-2, 1:-1], 0, 0, 1, 0)        # outside above: walk right along the top edge
    add(c & ~m[1:-1, 2:], 1, 0, 1, 1)         # outside to the right: walk down
    add(c & ~m[2:, 1:-1], 1, 1, 0, 1)         # outside below: walk left
    add(c & ~m[1:-1, :-2], 0, 1, 0, 0)        # outside to the left: walk up
    loops = []
    while nxt:
        start = next(iter(nxt))
        loop, cur = [], start
        while True:
            outs = nxt.get(cur)
            if not outs:
                break
            loop.append(cur)
            new = outs.pop()
            if not outs:
                del nxt[cur]
            cur = new
            if cur == start:
                break
        if len(loop) >= 4:
            arr = np.array(loop, dtype=np.float64)
            area = 0.5 * abs(float(np.dot(arr[:, 0], np.roll(arr[:, 1], -1)) - np.dot(arr[:, 1], np.roll(arr[:, 0], -1))))
            loops.append((area, arr))
    loops.sort(key=lambda t: -t[0])
    return [l for _a, l in loops]


def trace_outline(ref_name, region=None, detail=None):
    """Outline of a loaded reference's silhouette as create_profile_mesh points. Returns (view, points, info)."""
    ref = eye.get_ref(ref_name)
    mask, _info = eye.ref_mask(ref)
    right, up, d, center, ww, wh = eye.ref_geometry(ref)
    h, w = mask.shape
    step = max(1, int(math.ceil(max(w, h) / 1024)))
    if step > 1:
        mask = mask[::step, ::step]
        h, w = mask.shape
    view = {"front": "front", "back": "front", "right": "right", "left": "right", "top": "top", "bottom": "top"}.get(ref["mf_axis"])
    if view is None:
        raise ToolError("BAD_ARGUMENT", "Reference %r is an oblique view; an outline needs a front, side or top reference" % ref.name)
    ia, ib = {"front": (0, 2), "right": (1, 2), "top": (0, 1)}[view]

    def world(x, y):
        p = center + right * ((x / w - 0.5) * ww) + up * ((0.5 - y / h) * wh)
        return p[ia], p[ib]
    if region is not None:
        if len(region) != 4:
            raise ToolError("BAD_ARGUMENT", "region must be [u0, v0, u1, v1] in the view plane's meters")
        gx, gy = np.meshgrid(np.arange(w) + 0.5, np.arange(h) + 0.5)
        P = center[ia] + right[ia] * ((gx / w - 0.5) * ww) + up[ia] * ((0.5 - gy / h) * wh)
        Q = center[ib] + right[ib] * ((gx / w - 0.5) * ww) + up[ib] * ((0.5 - gy / h) * wh)
        u0, u1 = sorted((region[0], region[2]))
        v0, v1 = sorted((region[1], region[3]))
        mask = mask & (P >= u0) & (P <= u1) & (Q >= v0) & (Q <= v1)
    loops = trace_mask(mask)
    if not loops:
        c0, c1 = world(0, h), world(w, 0)
        raise ToolError("NOTHING_TO_TRACE", "The reference %r has no silhouette%s" % (ref.name, " inside that region" if region is not None else ""),
                        hint="The reference covers %s to %s in its plane. reference_list shows each reference's silhouette box." % (rnd(c0), rnd(c1)))
    px = ww / w
    tol = (float(detail) / px) if detail else 1.6
    pts = _simplify(loops[0], max(0.75, tol))
    out = [list(world(x, y)) for x, y in pts]
    area = sum(out[k][0] * out[(k + 1) % len(out)][1] - out[(k + 1) % len(out)][0] * out[k][1] for k in range(len(out)))
    if area < 0:
        out = out[::-1]
    return view, [[round(float(u), 5), round(float(v), 5)] for u, v in out], {"reference": ref.name, "other_outlines_ignored": len(loops) - 1}


# ------------------------------------------------------------------------------------------- retopology
def _deviation(low, high):
    inv = high.matrix_world.inverted()
    n = len(low.data.vertices)
    idx = range(n) if n <= 4000 else range(0, n, max(1, n // 4000))
    ds = []
    for i in idx:
        p = low.matrix_world @ low.data.vertices[i].co
        ok, loc, _n, _f = high.closest_point_on_mesh(inv @ p)
        if ok:
            ds.append((high.matrix_world @ loc - p).length)
    return (float(np.mean(ds)), float(np.max(ds))) if ds else (0.0, 0.0)


@tool("retopologize")
def retopologize(a):
    high = core.get_obj(a, mesh=True)
    core.ensure_object_mode()
    core.view_layer().update()
    name = high.name
    target = int(a["target_faces"])
    me = high.data
    me.calc_loop_triangles()
    tris0, faces0 = len(me.loop_triangles), len(me.polygons)
    if tris0 <= target * 2:
        raise ToolError("ALREADY_LOW", "%r has %d triangles, which is already at or under the target of %d faces" % (name, tris0, target),
                        hint="Pass a smaller target_faces, or skip this step.")
    low = bpy.data.objects.new(name + "_Low", me.copy())
    for c in high.users_collection:
        c.objects.link(low)
    low.matrix_world = high.matrix_world.copy()
    for m in list(low.modifiers):
        low.modifiers.remove(m)
    while low.data.uv_layers:
        low.data.uv_layers.remove(low.data.uv_layers[0])
    core.set_active(low)
    method, note = a["method"], None
    try:
        if method in ("auto", "quads"):
            try:
                with bpy.context.temp_override(object=low, active_object=low, selected_objects=[low]):
                    res = bpy.ops.object.quadriflow_remesh(mode="FACES", target_faces=target, use_mesh_symmetry=bool(a["symmetry"]),
                                                           use_preserve_sharp=False, use_preserve_boundary=False, smooth_normals=True)
                n = len(low.data.polygons)
                if "FINISHED" not in res or n < 4 or n > target * 3:
                    raise RuntimeError("returned %s with %d faces" % (sorted(res), n))
                method = "quads"
            except (RuntimeError, AttributeError) as e:
                if method == "quads":
                    raise ToolError("RETOPO_FAILED", "The quad remesher could not process %r: %s" % (name, str(e).strip()[:200]),
                                    hint="It needs a closed mesh: voxel_remesh first, or use method=decimate.")
                note = "the quad remesher could not process this mesh (%s), so it was reduced by decimation instead" % str(e).strip()[:120]
                low.data = me.copy()
                while low.data.uv_layers:
                    low.data.uv_layers.remove(low.data.uv_layers[0])
                method = "decimate"
        if method == "decimate":
            mod = low.modifiers.new("mf_decimate", "DECIMATE")
            mod.ratio = max(0.001, min(1.0, target * 2.0 / tris0))
            with bpy.context.temp_override(object=low, active_object=low, selected_objects=[low]):
                bpy.ops.object.modifier_apply(modifier=mod.name)
        # pull the new surface back onto the sculpt so the silhouette and volume are kept
        sw = low.modifiers.new("mf_wrap", "SHRINKWRAP")
        sw.target = high
        sw.wrap_method = "NEAREST_SURFACEPOINT"
        with bpy.context.temp_override(object=low, active_object=low, selected_objects=[low]):
            bpy.ops.object.modifier_apply(modifier=sw.name)
        low.data.polygons.foreach_set("use_smooth", [True] * len(low.data.polygons))
        low.data.update()
        mean_d, max_d = _deviation(low, high)
        size = max(high.dimensions) or 1.0
        maps = {}
        src_mats = [m for m in high.data.materials if m is not None]
        if a["bake_normal"] or (a["bake_color"] and src_mats):
            core.run("auto_uv", objects=[low.name], texture_size=int(a["texture_size"]))
            mat = bpy.data.materials.new(name)
            from . import checkpoints, tools_texture as tex
            checkpoints.note_new("materials", mat.name)
            bsdf = tex._bsdf(mat)
            src = next((n for m in src_mats[:1] if m.use_nodes for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if src is not None:
                for sock in ("Base Color", "Roughness", "Metallic"):
                    bsdf.inputs[sock].default_value = src.inputs[sock].default_value
                mat.diffuse_color = src_mats[0].diffuse_color
            low.data.materials.clear()
            low.data.materials.append(mat)
            cage = float(a.get("cage_extrusion") or max(size * 0.02, max_d * 1.5))
            common = dict(object=low.name, high_poly=[high.name], cage_extrusion=cage, size=int(a["texture_size"]), samples=4)
            if a["bake_color"] and src_mats:
                r = core.run("texture_bake", type="color", image=name + "_BaseColor", **common)
                maps["base_color"] = r["image"]
            if a["bake_normal"]:
                r = core.run("texture_bake", type="normal", image=name + "_Normal", cavity=0.0, **common)
                maps["normal"] = r["image"]
    except Exception:
        if low.name in bpy.data.objects:
            _drop(low)
        raise
    low.data.calc_loop_triangles()
    out = {"object": name, "method": method, "faces_before": faces0, "triangles_before": tris0, "faces": len(low.data.polygons),
           "triangles": len(low.data.loop_triangles), "reduction": "%.1f%%" % (100.0 * (1 - len(low.data.loop_triangles) / tris0)),
           "surface_deviation": {"mean": round(mean_d, 5), "max": round(max_d, 5), "relative_max": round(max_d / (max(high.dimensions) or 1.0), 4)},
           "maps": maps or None}
    if a["keep_original"]:
        high.name = name + "_High"
        high.data.name = name + "_High"
        high.hide_render = True
        high.hide_set(True)
        out["original"] = high.name
    else:
        _drop(high)
    low.name = name
    low.data.name = name
    core.set_active(low)
    if note:
        out["note"] = note
    if max_d > 0.03 * (max(low.dimensions) or 1.0):
        out["warning"] = ("Parts of the new surface sit up to %.4g m from the sculpt (thin parts such as fingers or ears lose shape at this "
                          "face count). Raise target_faces if the silhouette changed." % max_d)
    return out


# ------------------------------------------------------------------------------------------- cross-sections
@tool("shape_section")
def shape_section(a):
    o = core.get_obj(a, mesh=True)
    if o.data.shape_keys:
        raise ToolError("HAS_SHAPE_KEYS", "%r has shape keys, which reshaping would destroy" % o.name)
    if o.data.users > 1:
        raise ToolError("SHARED_MESH", "%r shares its mesh with other objects" % o.name, hint="Use duplicate_object with linked=false first.")
    core.ensure_object_mode()
    core.set_active(o)
    lo, hi = core.world_bbox([o], evaluated=False)
    dims = hi - lo
    if a["axis"] != "auto":
        axis = "xyz".index(a["axis"])
    elif o.get("mf_thickness_axis") in ("x", "y", "z"):               # an extruded outline remembers which way it was pushed
        axis = "xyz".index(o["mf_thickness_axis"])
    else:
        axis = min(range(3), key=lambda i: dims[i])
    sides = a.get("sides") or ["all"]
    for sd in sides:
        if sd != "all" and sd not in _DIRS:
            raise ToolError("BAD_ARGUMENT", "sides takes all, top, bottom, front, back, left, right; not %r" % sd)
        if sd != "all" and abs(_DIRS[sd][axis]) > 0:
            raise ToolError("BAD_ARGUMENT", "side %r lies along the thickness axis %s" % (sd, "xyz"[axis]),
                            hint="The thickness axis is the one the flat faces point along; sides are the rim around them.")
    width = float(a["width"]) if a.get("width") else float(dims[axis]) * 0.25
    if width <= 0:
        raise ToolError("BAD_ARGUMENT", "width must be positive")
    segs = 1 if a["shape"] == "chamfer" else max(2, int(a["segments"]))
    mw = o.matrix_world
    nmat = mw.to_3x3().inverted().transposed()
    ax = Vector((0, 0, 0))
    ax[axis] = 1.0
    bmin = Vector(a["box_min"]) if a.get("box_min") is not None else None
    bmax = Vector(a["box_max"]) if a.get("box_max") is not None else None
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.normal_update()
    tapered = False
    if a.get("taper_axis"):
        ta = "xyz".index(a["taper_axis"])
        if ta == axis:
            bm.free()
            raise ToolError("BAD_ARGUMENT", "taper_axis must differ from the thickness axis %s" % "xyz"[axis])
        s0, s1 = float(a["taper_start"]), float(a["taper_end"])
        if s0 <= 0 or s1 <= 0:
            bm.free()
            raise ToolError("BAD_ARGUMENT", "taper_start and taper_end must be positive")
        mid = (lo[axis] + hi[axis]) / 2.0
        inv = mw.inverted()
        span = max(1e-9, hi[ta] - lo[ta])
        for v in bm.verts:
            p = mw @ v.co
            f = s0 + (s1 - s0) * ((p[ta] - lo[ta]) / span)
            p[axis] = mid + (p[axis] - mid) * f
            v.co = inv @ p
        bm.normal_update()
        tapered = True
    edges = []
    for e in bm.edges:
        if len(e.link_faces) != 2:
            continue
        n0 = (nmat @ e.link_faces[0].normal).normalized()
        n1 = (nmat @ e.link_faces[1].normal).normalized()
        c0, c1 = abs(n0.dot(ax)), abs(n1.dot(ax))
        if c0 > 0.9 and c1 < 0.45:
            cap, side = n0, n1
        elif c1 > 0.9 and c0 < 0.45:
            cap, side = n1, n0
        else:
            continue
        if a["face"] == "plus" and cap.dot(ax) < 0 or a["face"] == "minus" and cap.dot(ax) > 0:
            continue
        if "all" not in sides and not any(side.dot(Vector(_DIRS[sd])) > 0.5 for sd in sides):
            continue
        if bmin is not None and bmax is not None:
            m = mw @ ((e.verts[0].co + e.verts[1].co) / 2.0)
            if not all(bmin[i] <= m[i] <= bmax[i] for i in range(3)):
                continue
        edges.append(e)
    if not edges and not tapered:
        bm.free()
        raise ToolError("NO_RIM_EDGES", "%r has no rim edges on sides %s around its %s faces" % (o.name, sides, "xyz"[axis]),
                        hint="shape_section works on a part with flat faces across its thickness, such as a create_profile_mesh "
                             "extrusion. Check axis (the thickness axis), sides and the box.")
    faces0 = len(bm.faces)
    asked = width
    if edges:
        # Shaping an edge only ever removes material and never moves the outline. A width too large for a thin part
        # (a bar narrower than twice the width) folds the surface over itself: that shows as volume gained, most of
        # the volume lost, or a changed bounding box. Then try again narrower instead of returning a wrecked part.
        idx = [e.index for e in edges]
        vol0 = abs(bm.calc_volume(signed=True))
        box0 = [(min(v.co[i] for v in bm.verts), max(v.co[i] for v in bm.verts)) for i in range(3)]
        tol = max(dims) * 1e-5
        for attempt in range(6):
            trial = bm.copy()
            trial.edges.ensure_lookup_table()
            bmesh.ops.bevel(trial, geom=[trial.edges[i] for i in idx], offset=width, offset_type="OFFSET", segments=segs, profile=0.5,
                            affect="EDGES", clamp_overlap=True)
            bmesh.ops.remove_doubles(trial, verts=trial.verts, dist=max(dims) * 1e-6)
            bmesh.ops.recalc_face_normals(trial, faces=trial.faces)
            vol1 = abs(trial.calc_volume(signed=True))
            box1 = [(min(v.co[i] for v in trial.verts), max(v.co[i] for v in trial.verts)) for i in range(3)]
            grew = any(b1[0] < b0[0] - tol or b1[1] > b0[1] + tol for b0, b1 in zip(box0, box1))
            # a face pushed past itself is a self-crossing polygon: its triangles add up to more than its own area
            tri_area = {}
            for lt in trial.calc_loop_triangles():
                f = lt[0].face
                if len(f.verts) > 3 and abs((nmat @ f.normal).normalized().dot(ax)) > 0.9:      # the flat faces only
                    tri_area[f] = tri_area.get(f, 0.0) + ((lt[1].vert.co - lt[0].vert.co).cross(lt[2].vert.co - lt[0].vert.co)).length / 2.0
            folded = any(t > f.calc_area() * 1.02 + 1e-14 for f, t in tri_area.items())
            if vol1 <= vol0 * 1.0001 and vol1 >= vol0 * 0.55 and not grew and not folded and all(e.is_manifold for e in trial.edges):
                bm.free()
                bm = trial
                break
            trial.free()
            width *= 0.6
        else:
            bm.free()
            raise ToolError("SECTION_TOO_WIDE", "No width from %.4g m down to %.4g m shapes %r without folding it over" % (asked, width / 0.6, o.name),
                            hint="The part is thinner than the shaping. Give a width under half of its narrowest bar, or fewer sides.")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    open_edges = sum(1 for e in bm.edges if not e.is_manifold)
    faces1 = len(bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    core.run("shade", object=o.name, mode="auto", angle_deg=35, weighted_normals=True)
    lo2, hi2 = core.world_bbox([o], evaluated=False)
    out = {"object": o.name, "thickness_axis": "xyz"[axis], "shape": a["shape"], "sides": sides, "width": round(width, 5),
           "edges_shaped": len(edges), "new_faces": faces1 - faces0, "tapered": tapered, "open_edges": open_edges,
           "dimensions": rnd(hi2 - lo2)}
    if width < asked * 0.999:
        out["width_asked"] = round(asked, 5)
        out["warning"] = ("width %.4g m would fold this part over itself (it is thinner than that); %.4g m was used instead."
                          % (asked, width))
    if open_edges:
        out["warning"] = "The shaping left %d open edges; restore the checkpoint and use a smaller width." % open_edges
    return out


# ------------------------------------------------------------------------------------------- fine surface detail
def _inside(u, v, pts):
    """Even-odd point-in-polygon for arrays u, v."""
    inside = np.zeros(u.shape, dtype=bool)
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        if y0 == y1:
            continue
        cross = ((y0 > v) != (y1 > v)) & (u < (x1 - x0) * (v - y0) / (y1 - y0) + x0)
        inside ^= cross
    return inside


def _pattern(kind, p, q, pitch):
    """Signed height -1..1 (0 = untouched surface level) and a 0..1 'how deep in a valley' value."""
    def tri(x):
        return 1.0 - np.abs(2.0 * (x - np.floor(x)) - 1.0)          # 0 at cell edges, 1 at the cell centre

    if kind == "diamond":                                             # checkering: rows of small pyramids
        hp = np.minimum(tri(p / pitch), tri(q / pitch))
        return hp * 2.0 - 1.0, 1.0 - hp
    if kind == "ribs":                                                # parallel raised ridges
        hp = np.clip(tri(p / pitch) * 1.6 - 0.3, 0.0, 1.0)
        return hp * 2.0 - 1.0, 1.0 - hp
    if kind == "dots":                                                # stippling: a grid of round bumps
        fp, fq = p / pitch - np.floor(p / pitch) - 0.5, q / pitch - np.floor(q / pitch) - 0.5
        hp = np.clip(1.0 - np.sqrt(fp * fp + fq * fq) / 0.38, 0.0, 1.0)
        hp = hp * hp * (3 - 2 * hp)
        return hp, 1.0 - hp
    # grooves: thin sunk lines, the surface between them untouched
    g = np.clip((0.22 - tri(p / pitch)) / 0.22, 0.0, 1.0)
    return -g, g


@tool("surface_pattern")
def surface_pattern(a):
    from . import checkpoints, tools_pbr as pbr, tools_texture as tex
    o = core.get_obj(a, mesh=True)
    blockout_gate(a, "surface_pattern")
    axis, sign, plane = _SIDES[a["view"]]
    outline = _outline(a, 0) if any(a.get(k) is not None for k in ("rect", "circle", "points")) else None
    pitch = float(a["pitch"])
    depth = float(a["depth"]) if a.get("depth") else pitch * 0.25
    if pitch <= 0 or depth <= 0:
        raise ToolError("BAD_ARGUMENT", "pitch and depth must be positive")
    core.ensure_object_mode()
    core.set_active(o)
    made_uv = False
    if not o.data.uv_layers:
        core.run("auto_uv", objects=[o.name], texture_size=int(a["size"]))
        made_uv = True
    mats = [m for m in o.data.materials if m is not None]
    have = pbr.pbr_set(mats[0]) if mats else {}
    made_set = False
    if "height" not in have or "normal" not in have:
        args = {"object": o.name, "size": int(a["size"])}
        if mats:
            bsdf = tex._bsdf(mats[0])
            try:
                args["color"] = [round(float(c), 4) for c in core.to_srgb(list(bsdf.inputs["Base Color"].default_value)[:3])]
                args["roughness"] = float(bsdf.inputs["Roughness"].default_value)
                args["metallic"] = float(round(bsdf.inputs["Metallic"].default_value))
            except (KeyError, AttributeError, TypeError):
                pass
        core.run("pbr_create", **args)
        made_set = True
        mats = [m for m in o.data.materials if m is not None]
        have = pbr.pbr_set(mats[0])
    himg = have["height"]
    n = int(himg.size[0])
    tm = tex.texel_map(o, n, n)
    pos = tm["pos"].astype(np.float64)
    u, v = pos[..., plane[0]], pos[..., plane[1]]
    facing = (tm["snrm"][..., axis] * sign) > a["facing"]
    mask = tm["valid"] & facing
    if outline is not None:
        mask &= _inside(u, v, outline)
    if len(mats) > 1:                                                 # only faces that show this material can show the pattern
        mi = np.empty(len(o.data.polygons), dtype=np.int32)
        o.data.polygons.foreach_get("material_index", mi)
        first = next(i for i, m in enumerate(o.data.materials) if m is not None)
        mask &= mi[np.maximum(tm["face"], 0)] == first
    count = int(mask.sum())
    if count == 0:
        lo, hi = core.world_bbox([o])
        raise ToolError("PATTERN_MISSES_OBJECT", "No part of %r seen from the %s lies inside the outline" % (o.name, a["view"]),
                        hint="The object spans %s %.4g to %.4g and %s %.4g to %.4g in this view." % (
                            "xyz"[plane[0]], lo[plane[0]], hi[plane[0]], "xyz"[plane[1]], lo[plane[1]], hi[plane[1]]))
    texel = tex._texel_size(o, tm, n, n)
    per_pitch = pitch / max(texel, 1e-12)
    wgt = tex.soften(mask.astype(np.float64), tm["valid"], max(1.0, float(a["feather"])))
    wgt = np.where(tm["valid"] & facing, wgt, 0.0)
    ang = math.radians(a["angle_deg"])
    p = u * math.cos(ang) + v * math.sin(ang)
    q = -u * math.sin(ang) + v * math.cos(ang)
    hs, valley = _pattern(a["pattern"], p, q, pitch)
    strength = float(mats[0].get("mf_normal_strength", 1.0)) * 4.0 * (n / 512.0)          # what normal_from_height multiplies by
    slope = {"diamond": 4.0, "ribs": 6.4, "dots": 5.3, "grooves": 9.0}[a["pattern"]] / pitch     # steepest d(hs)/d(meter)
    k = depth * 0.5 / max(texel * strength, 1e-12)                      # so the normal map's slope equals depth's real slope
    limited = k > 0.5
    k = min(k, 0.5)
    checkpoints.save_image(himg)
    harr = tex.read(himg)
    cur = harr[..., 0].astype(np.float64)
    new = cur * (1.0 - wgt) + (0.5 + k * hs) * wgt
    harr[..., 0] = harr[..., 1] = harr[..., 2] = new.astype(np.float32)
    harr[..., 3] = 1.0
    tex._finish(himg, harr, tm, 4)
    pbr.refresh_normal(mats[0])
    dark = float(a["darken"])
    base = have.get("base_color")
    if dark > 0 and base is not None and tuple(base.size) == (n, n):
        checkpoints.save_image(base)
        barr = tex.read(base)
        barr[..., :3] *= (1.0 - dark * wgt * valley)[..., None].astype(np.float32)
        tex._finish(base, barr, tm, 4)
    out = {"object": o.name, "pattern": a["pattern"], "view": a["view"], "texels": count, "texture_size": n,
           "surface_fraction": round(count / max(1, int(tm["valid"].sum())), 5), "pitch": pitch, "depth": depth,
           "texels_per_pitch": round(per_pitch, 2), "steepest_slope_deg": round(math.degrees(math.atan(depth * 0.5 * slope)), 1),
           "maps": {"height": himg.name, "normal": have["normal"].name}, "made_uvs": made_uv, "made_pbr_set": made_set,
           "note": "Lives in the normal map: it shows in shaded renders, studio_shot and render_final, not in clay or silhouette views."}
    warn = []
    if per_pitch < 6:
        warn.append("Only %.1f texels per repeat: the pattern will blur. Use a larger pitch or a larger texture (size)." % per_pitch)
    if limited:
        warn.append("depth was limited by the height map's range; the bumps are shallower than asked.")
    if warn:
        out["warning"] = " ".join(warn)
    return out
