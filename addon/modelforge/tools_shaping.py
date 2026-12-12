"""Shaping tools Blender has no one-call version of: profile deformation along an axis, and scattering with variation.

shape_along_axis is what artists do with loop cuts plus proportional editing (taper an anvil horn, flare a base, bulge a
barrel, bend a horn, twist a drill bit), driven by numbers instead of a mouse. scatter_on_surface is what they do with
hair particles and collection instances (grass, rocks, rooftop clutter, moss on the sun side), with the variation that
hides repetition built in.
"""
import colorsys
import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

from . import core
from .core import ToolError, rnd, tool

AXES = {"x": 0, "y": 1, "z": 2}
PRESETS = {
    "taper": lambda m: [[0, 1], [1, max(0.0, 1 - m)]],
    "bulge": lambda m: [[0, 1], [0.5, 1 + m], [1, 1]],
    "waist": lambda m: [[0, 1], [0.5, max(0.0, 1 - m)], [1, 1]],
    "flare": lambda m: [[0, 1 + m], [0.3, 1], [1, 1]],
    "point": lambda m: [[0, 1], [1 - min(0.9, m), 1], [1, 0.02]],
}


def _smooth_interp(ts, vs, t, smooth):
    """Through the points (ts, vs) at t (numpy): straight lines, or a monotone cubic (Fritsch-Carlson) when smooth.
    The cubic is a straight line for two points, never overshoots, and has no kink at the inner points."""
    ts = np.asarray(ts, dtype=np.float64)
    vs = np.asarray(vs, dtype=np.float64)
    i = np.clip(np.searchsorted(ts, t, side="right") - 1, 0, len(ts) - 2)
    h = np.maximum(1e-12, np.diff(ts))
    d = np.diff(vs) / h
    if not smooth or len(ts) == 2:
        u = np.clip((t - ts[i]) / h[i], 0, 1)
        out = vs[i] + (vs[i + 1] - vs[i]) * u
    else:
        m = np.empty(len(ts))
        m[0], m[-1] = d[0], d[-1]
        for k in range(1, len(ts) - 1):
            m[k] = 0.0 if d[k - 1] * d[k] <= 0 else 2.0 / (1.0 / d[k - 1] + 1.0 / d[k])
        u = np.clip((t - ts[i]) / h[i], 0, 1)
        h00 = 2 * u ** 3 - 3 * u ** 2 + 1
        h10 = u ** 3 - 2 * u ** 2 + u
        h01 = -2 * u ** 3 + 3 * u ** 2
        h11 = u ** 3 - u ** 2
        out = h00 * vs[i] + h10 * h[i] * m[i] + h01 * vs[i + 1] + h11 * h[i] * m[i + 1]
    out = np.where(t <= ts[0], vs[0], out)
    return np.where(t >= ts[-1], vs[-1], out)


def _parse_profile(pr, name, width):
    rows = []
    for p in pr:
        if not isinstance(p, (list, tuple)) or len(p) not in (2, width + 1):
            raise ToolError("BAD_ARGUMENT", "%s points are [t, value]%s" % (name, " or [t, a, b]" if width == 2 else ""),
                            hint="Example: [[0, 1], [0.5, 1.3], [1, 1]] for a bulge in the middle; t runs 0 to 1 along the axis.")
        vals = [float(x) for x in p[1:]]
        rows.append([float(p[0])] + (vals * width if len(vals) == 1 else vals))
    rows.sort(key=lambda r: r[0])
    if len(rows) < 2:
        rows = [[0.0] + rows[0][1:], [1.0] + rows[0][1:]]
    return np.array(rows)


@tool("shape_along_axis")
def shape_along_axis(a):
    o = core.get_obj(a, mesh=True)
    me = o.data
    if me.shape_keys:
        raise ToolError("HAS_SHAPE_KEYS", "%r has shape keys; this would only change the basis" % o.name, hint="Apply or remove the shape keys first (shape_key).")
    k = AXES[a["axis"]]
    i_, j_ = [x for x in range(3) if x != k]
    prof = a.get("profile")
    if not prof and a["preset"] != "none":
        prof = PRESETS[a["preset"]](a["amount"])
    added = 0
    # enough loops along the axis for the profile to show: a box with two rings cannot bulge
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    lo_k, hi_k = co[:, k].min(), co[:, k].max()
    length = hi_k - lo_k
    if length <= 1e-9:
        raise ToolError("FLAT", "%r has no extent along %s" % (o.name, a["axis"]), hint="Pick the axis the object is long along.")
    want = a.get("loops")
    if want is None:
        levels = len(np.unique(np.round((co[:, k] - lo_k) / length, 3)))
        need = 0
        if prof and len(prof) > 2 or a["bend_deg"] or a["twist_deg"] or a.get("offset"):
            need = 16
        elif prof:
            need = 4
        want = max(0, need - levels)
    if want:
        bm = bmesh.new()
        bm.from_mesh(me)
        no = Vector((0, 0, 0))
        no[k] = 1.0
        for c in range(1, want + 1):
            pt = Vector((0, 0, 0))
            pt[k] = lo_k + length * c / (want + 1)
            geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=pt, plane_no=no)
        bm.to_mesh(me)
        bm.free()
        me.update()
        added = want
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
    before = list(o.dimensions)
    lo, hi = co.min(0), co.max(0)
    ci = (lo[i_] + hi[i_]) / 2 if a["center"] == "bbox" else 0.0
    cj = (lo[j_] + hi[j_]) / 2 if a["center"] == "bbox" else 0.0
    t = (co[:, k] - lo_k) / length
    if a["reverse"]:
        t = 1 - t
    smooth = a["interpolation"] == "smooth"
    new = co.copy()
    if prof:
        P = _parse_profile(prof, "profile", 2)
        si = _smooth_interp(P[:, 0], P[:, 1], t, smooth)
        sj = _smooth_interp(P[:, 0], P[:, 2], t, smooth)
        new[:, i_] = ci + (co[:, i_] - ci) * si
        new[:, j_] = cj + (co[:, j_] - cj) * sj
    if a["twist_deg"]:
        ang = np.radians(a["twist_deg"]) * t
        di, dj = new[:, i_] - ci, new[:, j_] - cj
        new[:, i_] = ci + di * np.cos(ang) - dj * np.sin(ang)
        new[:, j_] = cj + di * np.sin(ang) + dj * np.cos(ang)
    if a.get("offset"):
        P = _parse_profile(a["offset"], "offset", 2)
        new[:, i_] += _smooth_interp(P[:, 0], P[:, 1], t, smooth)
        new[:, j_] += _smooth_interp(P[:, 0], P[:, 2], t, smooth)
    if a["bend_deg"]:
        d = a["bend_toward"]
        b = AXES[d[1]]
        if b == k:
            raise ToolError("BAD_ARGUMENT", "bend_toward must be across the axis, not along it", hint="For axis=z bend toward +x, -x, +y or -y.")
        sgn = 1.0 if d[0] == "+" else -1.0
        cb = ci if b == i_ else cj
        B = math.radians(abs(a["bend_deg"]))
        R = length / B
        l_ = t * length
        p = (new[:, b] - cb) * sgn
        r = R - p
        phi = l_ / R
        base = hi_k if a["reverse"] else lo_k
        dirk = -1.0 if a["reverse"] else 1.0
        new[:, k] = base + dirk * r * np.sin(phi)
        new[:, b] = cb + sgn * (R - r * np.cos(phi))
    me.vertices.foreach_set("co", new.ravel())
    me.update()
    core.view_layer().update()
    return {"object": o.name, "axis": a["axis"], "loops_added": added, "vertices": len(me.vertices),
            "dimensions_before": rnd(before), "dimensions": rnd(o.dimensions),
            "profile_used": [list(map(lambda x: round(float(x), 4), r)) for r in prof] if prof else None}


# ------------------------------------------------------------------------------------------- scatter
def _variants(src_mats, n, amount, rng, tag):
    """n colour variants of each material: base colour nudged in value and hue (a hue-sat node when it is textured)."""
    out = []
    for vi in range(n):
        row = []
        dv = rng.uniform(-amount, amount)
        dh = rng.uniform(-amount, amount) * 0.12
        for m in src_mats:
            if m is None or not m.use_nodes:
                row.append(m)
                continue
            c = m.copy()
            c.name = "%s_%s%d" % (m.name, tag, vi + 1)
            b = next((x for x in c.node_tree.nodes if x.type == "BSDF_PRINCIPLED"), None)
            if b is not None:
                sock = b.inputs["Base Color"]
                if sock.links:
                    hs = c.node_tree.nodes.new("ShaderNodeHueSaturation")
                    hs.inputs["Hue"].default_value = 0.5 + dh
                    hs.inputs["Value"].default_value = 1 + dv
                    src = sock.links[0].from_socket
                    c.node_tree.links.new(src, hs.inputs["Color"])
                    c.node_tree.links.new(hs.outputs["Color"], sock)
                else:
                    r, g, bl, al = sock.default_value
                    h, s, v = colorsys.rgb_to_hsv(r, g, bl)
                    r, g, bl = colorsys.hsv_to_rgb((h + dh) % 1, s, max(0, v * (1 + dv)))
                    sock.default_value = (r, g, bl, al)
            row.append(c)
        out.append(row)
    return out


@tool("scatter_on_surface")
def scatter_on_surface(a):
    target = core.get_obj(a["target"], mesh=True)
    srcs = [core.get_obj(n) for n in a["sources"]]
    if not srcs:
        raise ToolError("MISSING_ARGUMENT", "sources is empty", hint="Name one or more objects to scatter (several = picked at random).")
    if target in srcs:
        raise ToolError("BAD_ARGUMENT", "The target cannot also be a source")
    rng = random.Random(a["seed"])
    dg = bpy.context.evaluated_depsgraph_get()
    te = target.evaluated_get(dg)
    me = te.to_mesh()
    me.calc_loop_triangles()
    M = target.matrix_world
    N3 = M.to_3x3().inverted().transposed()
    vg = target.vertex_groups.get(a["vertex_group"]) if a.get("vertex_group") else None
    if a.get("vertex_group") and vg is None:
        target.evaluated_get(dg).to_mesh_clear()
        raise ToolError("NOT_FOUND", "%r has no vertex group %r" % (target.name, a["vertex_group"]), hint="Groups: %s" % [g.name for g in target.vertex_groups])
    weights = None
    if vg is not None:
        weights = np.zeros(len(me.vertices))
        for v in me.vertices:
            for g in v.groups:
                if g.group == vg.index:
                    weights[v.index] = g.weight
    tris = []
    for lt in me.loop_triangles:
        vs = [M @ me.vertices[i].co for i in lt.vertices]
        n = (N3 @ lt.normal).normalized()
        area = ((vs[1] - vs[0]).cross(vs[2] - vs[0])).length / 2
        if area <= 0:
            continue
        w = float(np.mean(weights[list(lt.vertices)])) if weights is not None else 1.0
        tris.append((vs, n, area, w))
    te.to_mesh_clear()
    up = Vector((0, 0, 1))
    facing = Vector(a["facing"]).normalized() if a.get("facing") else None
    keep = []
    for t in tris:
        vs, n, area, w = t
        if math.degrees(n.angle(up)) > a["max_slope_deg"]:
            continue
        if facing is not None and math.degrees(n.angle(facing)) > a["facing_angle_deg"]:
            continue
        if w <= 0:
            continue
        keep.append(t)
    if not keep:
        raise ToolError("NO_SURFACE", "No part of %r passes the slope, facing and vertex-group filters" % target.name,
                        hint="Raise max_slope_deg or facing_angle_deg, or check the vertex group.")
    areas = np.array([t[2] * t[3] for t in keep])
    total_area = float(sum(t[2] for t in keep))
    count = a.get("count")
    if count is None:
        count = int(round((a.get("density") or 20.0) * total_area))
    count = max(1, min(count, a["max_instances"]))
    cum = np.cumsum(areas) / areas.sum()
    # instance footprint for spacing and how far down its base point is
    info = []
    for s in srcs:
        sc = s.matrix_world.to_scale()
        bb = [Vector((c[0] * sc.x, c[1] * sc.y, c[2] * sc.z)) for c in s.bound_box]
        zmin = min(c.z for c in bb)
        rad = max(max(abs(c.x) for c in bb), max(abs(c.y) for c in bb))
        info.append((zmin, rad, max(c.z for c in bb) - zmin, Matrix.Diagonal(sc).to_4x4()))
    mind = a.get("min_distance")
    if mind is None:
        mind = 0.0
    avoid = []
    for n in a.get("avoid") or []:
        ob = core.get_obj(n)
        if ob.type == "MESH":
            v, f = _world_tris(ob, dg)
            if f:
                avoid.append(BVHTree.FromPolygons(v, f))
    fc = Vector(a["falloff_center"]) if a.get("falloff_center") else None
    fr = a.get("falloff_radius")
    coll_name = a.get("collection") or "%s_Scatter" % target.name
    coll = bpy.data.collections.get(coll_name)
    if coll is None:
        coll = bpy.data.collections.new(coll_name)
        core.scene().collection.children.link(coll)
    variants = {}
    if a["vary_color"] > 0:
        for s in srcs:
            if s.type == "MESH" and len(s.material_slots):
                variants[s.name] = _variants([sl.material for sl in s.material_slots], 4, a["vary_color"], rng, "v")
    placed, pts = [], []
    kd_pts = []
    rejected = {"too_close": 0, "falloff": 0, "avoid": 0}
    tries = 0
    while len(placed) < count and tries < count * 30:
        tries += 1
        ti = int(np.searchsorted(cum, rng.random()))
        vs, n, _area, _w = keep[min(ti, len(keep) - 1)]
        r1, r2 = rng.random(), rng.random()
        if r1 + r2 > 1:
            r1, r2 = 1 - r1, 1 - r2
        p = vs[0] + (vs[1] - vs[0]) * r1 + (vs[2] - vs[0]) * r2
        if fc is not None and fr:
            d = (p - fc).length
            if rng.random() > max(0.0, 1 - d / fr):
                rejected["falloff"] += 1
                continue
        si = rng.randrange(len(srcs))
        src = srcs[si]
        zmin, rad, height, own = info[si]
        s = rng.uniform(*a["scale_range"])
        if mind and any((p - q).length < mind for q in kd_pts[-4000:]):
            rejected["too_close"] += 1
            continue
        if avoid and any((t.find_nearest(p, rad * s + 1e-6)[0] is not None) for t in avoid):
            rejected["avoid"] += 1
            continue
        align = a["align_to_normal"]
        nz = (up.lerp(n, align)).normalized() if align < 1 else n
        q = Vector((0, 0, 1)).rotation_difference(nz)
        q = q @ Quaternion((0, 0, 1), math.radians(rng.uniform(-a["rotation_deg"] / 2, a["rotation_deg"] / 2)))
        if a["tilt_deg"]:
            ax = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), 0))
            if ax.length > 1e-6:
                q = q @ Quaternion(ax.normalized(), math.radians(rng.uniform(0, a["tilt_deg"])))
        ob = src.copy()
        if a["mode"] == "copy" and src.data is not None:
            ob.data = src.data.copy()
        ob.name = "%s_%s" % (a.get("name") or src.name, len(placed) + 1)
        ob.parent = None
        coll.objects.link(ob)
        rot = q.to_matrix().to_4x4()
        sink = a["sink"] * height * s
        base = p - nz * sink
        ob.matrix_world = Matrix.Translation(base) @ rot @ Matrix.Scale(s, 4) @ Matrix.Translation((0, 0, -zmin)) @ own
        if src.name in variants:
            row = variants[src.name][rng.randrange(4)]
            for k, m in enumerate(row):
                if k < len(ob.material_slots):
                    ob.material_slots[k].link = "OBJECT"
                    ob.material_slots[k].material = m
        placed.append(ob.name)
        kd_pts.append(p)
    core.view_layer().update()
    if a["hide_sources"]:
        for s in srcs:
            s.hide_render = True
            s.hide_set(True)
    res = {"collection": coll.name, "placed": len(placed), "asked": count, "surface_area": round(total_area, 4),
           "objects": placed[:20] + (["... %d more" % (len(placed) - 20)] if len(placed) > 20 else []), "rejected": rejected,
           "mode": a["mode"]}
    if len(placed) < count:
        res["note"] = "Placed %d of %d: the spacing, avoid list or falloff left no room for the rest." % (len(placed), count)
    if a["vary_color"] > 0:
        res["colour_variants"] = 4
    res["next"] = "Look with render_view mode=shaded from the camera's side. Too even? Lower count and add a second scatter of another source."
    return res


def _world_tris(o, dg):
    oe = o.evaluated_get(dg)
    me = oe.to_mesh()
    M = o.matrix_world
    v = [tuple(M @ x.co) for x in me.vertices]
    f = [tuple(p.vertices) for p in me.polygons]
    oe.to_mesh_clear()
    return v, f
