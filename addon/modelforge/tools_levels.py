"""Modular kits and playable levels (0.17.0), from a Blender mastery handbook.

create_wall_kit builds a modular architecture kit on a grid: walls, a half wall, a door wall, a window wall, a corner
post, a floor tile, stairs and a pillar, each a closed solid with its origin on the floor corner and UVs at one texel
density. kit_check audits any kit against the modular rules (sizes on the grid, origins on a corner, 90-degree turns,
one wall thickness, one texel density, budgets). level_check walks a blockout with the player's capsule: headroom,
passage widths, doors, slopes and spawn markers.
"""
import math
import re

import bmesh
import bpy
import numpy as np
from mathutils import Vector

from . import core
from .core import ToolError, rnd, tool
from .tools_audit import _finish, _issues

STYLES = {   # module, wall height, thickness (handbook: interior 1/3/0.15, exterior 2/4/0.30, sci-fi 2/3/0.25)
    "interior": (1.0, 3.0, 0.15), "exterior": (2.0, 4.0, 0.30), "scifi": (2.0, 3.0, 0.25)}


def _panel(name, L, H, T, holes, uv_m):
    """A wall panel L x T x H with rectangular holes [(x0, x1, z0, z1)], as one closed solid. Origin at (0,0,0) floor corner,
    length along +X, thickness along +Y."""
    xs = sorted({0.0, L} | {h[0] for h in holes} | {h[1] for h in holes})
    zs = sorted({0.0, H} | {h[2] for h in holes} | {h[3] for h in holes})
    nx, nz = len(xs) - 1, len(zs) - 1

    def is_hole(i, k):
        cx, cz = (xs[i] + xs[i + 1]) / 2, (zs[k] + zs[k + 1]) / 2
        return any(h[0] < cx < h[1] and h[2] < cz < h[3] for h in holes)
    solid = [[not is_hole(i, k) for k in range(nz)] for i in range(nx)]
    bm = bmesh.new()
    F, B = {}, {}
    for i, x in enumerate(xs):
        for k, z in enumerate(zs):
            F[i, k] = bm.verts.new((x, 0.0, z))
            B[i, k] = bm.verts.new((x, T, z))
    for i in range(nx):
        for k in range(nz):
            if solid[i][k]:
                bm.faces.new((F[i, k], F[i + 1, k], F[i + 1, k + 1], F[i, k + 1]))
                bm.faces.new((B[i, k], B[i, k + 1], B[i + 1, k + 1], B[i + 1, k]))

    def cell(i, k):
        return 0 <= i < nx and 0 <= k < nz and solid[i][k]
    for i in range(nx):
        for k in range(nz):
            if not solid[i][k]:
                continue
            if not cell(i, k - 1):
                bm.faces.new((F[i, k], B[i, k], B[i + 1, k], F[i + 1, k]))
            if not cell(i, k + 1):
                bm.faces.new((F[i, k + 1], F[i + 1, k + 1], B[i + 1, k + 1], B[i, k + 1]))
            if not cell(i - 1, k):
                bm.faces.new((F[i, k], F[i, k + 1], B[i, k + 1], B[i, k]))
            if not cell(i + 1, k):
                bm.faces.new((F[i + 1, k], B[i + 1, k], B[i + 1, k + 1], F[i + 1, k + 1]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(1), verts=bm.verts, edges=bm.edges, delimit={"NORMAL"})
    for v in [v for v in bm.verts if not v.link_faces]:
        bm.verts.remove(v)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _finish_mesh(name, bm, uv_m)


def _box(name, x0, x1, y0, y1, z0, z1, uv_m):
    bm = bmesh.new()
    res = bmesh.ops.create_cube(bm, size=1.0)
    for v in res["verts"]:
        v.co = Vector((x0 if v.co.x < 0 else x1, y0 if v.co.y < 0 else y1, z0 if v.co.z < 0 else z1))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _finish_mesh(name, bm, uv_m)


def _stairs(name, W, H, rise, tread, uv_m, grid=0.25):
    steps = max(1, int(round(H / rise)))
    rise = H / steps
    run = math.ceil(steps * tread / grid - 1e-6) * grid          # keep the footprint on the grid
    tread = run / steps
    bm = bmesh.new()
    prof = [(0.0, 0.0)]
    for s in range(steps):
        prof.append((s * tread, (s + 1) * rise))
        prof.append(((s + 1) * tread, (s + 1) * rise))
    prof.append((steps * tread, 0.0))
    left = [bm.verts.new((0.0, y, z)) for y, z in prof]
    right = [bm.verts.new((W, y, z)) for y, z in prof]
    bm.faces.new(list(reversed(left)))
    bm.faces.new(right)
    n = len(prof)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((left[i], left[j], right[j], right[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _finish_mesh(name, bm, uv_m), steps, rise, tread


def _finish_mesh(name, bm, uv_m):
    me = bpy.data.meshes.new(name)
    uv = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        n = f.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        a_, b_ = [(1, 2), (0, 2), (0, 1)][ax]
        for l in f.loops:
            l[uv].uv = (l.vert.co[a_] / uv_m, l.vert.co[b_] / uv_m)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = False
    return me


@tool("create_wall_kit")
def create_wall_kit(a):
    style = a["style"]
    G, H, T = STYLES[style]
    if a.get("module"):
        G = a["module"]
    if a.get("height"):
        H = a["height"]
    if a.get("thickness"):
        T = a["thickness"]
    dw, dh = a["door"]
    ww, wh, sill = a["window"]
    density = a["texel_density"]
    uv_m = a["texture_size"] / float(density)          # metres covered by one UV tile
    W = max(G, 2.0) if G < 2 else G
    if dw > W - 0.2:
        W = math.ceil((dw + 0.4) / G) * G
    pre = a["name"]
    coll = bpy.data.collections.new(pre + "_Kit")
    core.scene().collection.children.link(coll)
    mat = bpy.data.materials.get(pre + "_Wall") or bpy.data.materials.new(pre + "_Wall")
    mat.use_nodes = True
    bs = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bs:
        bs.inputs["Base Color"].default_value = (0.42, 0.40, 0.37, 1)
        bs.inputs["Roughness"].default_value = 0.8
    pieces = []

    def put(me, label, dims):
        o = bpy.data.objects.new("%s_%s" % (pre, label), me)
        o.data.materials.append(mat)
        coll.objects.link(o)
        o["mf_kit_piece"] = label
        pieces.append((o, dims))
        return o
    put(_panel(pre + "_wall", W, H, T, [], uv_m), "Wall", (W, T, H))
    put(_panel(pre + "_wall_half", W / 2, H, T, [], uv_m), "Wall_Half", (W / 2, T, H))
    x0 = (W - dw) / 2
    put(_panel(pre + "_wall_door", W, H, T, [(x0, x0 + dw, 0.0, dh)], uv_m), "Wall_Door", (W, T, H))
    x0 = (W - ww) / 2
    put(_panel(pre + "_wall_window", W, H, T, [(x0, x0 + ww, sill, sill + wh)], uv_m), "Wall_Window", (W, T, H))
    put(_box(pre + "_corner", 0, T, 0, T, 0, H, uv_m), "Corner", (T, T, H))
    put(_box(pre + "_floor", 0, W, 0, W, -0.1, 0.0, uv_m), "Floor", (W, W, 0.1))
    st, steps, rise, tread = _stairs(pre + "_stairs", W / 2, H, a["stair_rise"], a["stair_tread"], uv_m, min(0.25, G / 2))
    put(st, "Stairs", (W / 2, steps * tread, H))
    put(_box(pre + "_pillar", 0, T * 2, 0, T * 2, 0, H, uv_m), "Pillar", (T * 2, T * 2, H))
    x = 0.0
    rows = []
    for o, dims in pieces:
        o.location = (x, 0, 0)
        x += max(dims[0], 1.0) + 1.0
        rows.append({"object": o.name, "size": [rnd(d, 3) for d in dims], "triangles": sum(len(p.vertices) - 2 for p in o.data.polygons)})
    if a["bevel"] > 0:
        for o, _ in pieces:
            m = o.modifiers.new("Bevel", "BEVEL")
            m.width = a["bevel"]
            m.segments = 1
            m.limit_method = "ANGLE"
            m.harden_normals = True
            wn = o.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
            wn.keep_sharp = True
            wn.weight = 50
    bpy.context.view_layer.update()
    return {"collection": coll.name, "style": style, "module": G, "piece_width": W, "height": H, "thickness": T,
            "door": [dw, dh], "window": [ww, wh, sill], "stairs": {"steps": steps, "rise": rnd(rise, 3), "tread": rnd(tread, 3)},
            "texel_density_px_per_m": density, "material": mat.name, "pieces": rows,
            "note": "Origins sit on each piece's floor corner; place pieces on a %g m grid and turn them in 90-degree steps. "
                    "Check the kit with kit_check." % G}


# ---------------------------------------------------------------- kit_check
def _bbox_local(o):
    co = np.array([v.co[:] for v in o.data.vertices]) if o.type == "MESH" and len(o.data.vertices) else np.zeros((1, 3))
    S = np.array(o.scale)
    return co.min(axis=0) * S, co.max(axis=0) * S


def _texel(o, size=1024):
    me = o.data
    if not me.uv_layers:
        return None
    uv = me.uv_layers.active.data
    area3 = area2 = 0.0
    for p in me.polygons:
        idx = list(p.loop_indices)
        pts = [uv[i].uv for i in idx]
        a2 = 0.0
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            a2 += x1 * y2 - x2 * y1
        area2 += abs(a2) / 2
        area3 += p.area
    sc = max(o.scale)
    if area3 <= 0 or area2 <= 0:
        return None
    return math.sqrt(area2 / (area3 * sc * sc)) * size


def _multiple(v, g, tol=0.002):
    return abs(v / g - round(v / g)) * g <= tol and round(v / g) >= 1


@tool("kit_check")
def kit_check(a):
    objs = [o for o in core.get_objs(a.get("objects")) if o.type == "MESH"]
    issues, add = _issues()
    g = a.get("grid")
    sizes = []
    for o in objs:
        lo, hi = _bbox_local(o)
        sizes.append(hi - lo)
    if not g:
        best = None
        for cand in (4.0, 2.0, 1.0, 0.5, 0.25):
            ok = sum(1 for d in sizes for v in sorted(d)[1:] if _multiple(v, cand))
            tot = sum(1 for d in sizes for v in sorted(d)[1:] if v > 0.3)
            if tot and ok / tot >= 0.8:
                best = cand
                break
        g = best or 1.0
    snap = a["snap"]
    rows = []
    thick = []
    texels = []
    tris_total = 0
    mats = set()
    for o, d in zip(objs, sizes):
        lo, hi = _bbox_local(o)
        row = {"object": o.name, "size": [rnd(v, 4) for v in d]}
        tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
        tris_total += tris
        row["triangles"] = tris
        for sl in o.material_slots:
            if sl.material:
                mats.add(sl.material.name)
        dims = sorted(range(3), key=lambda i: d[i])
        thin_i = dims[0]
        off = []
        for i in range(3):
            v = d[i]
            if v < 0.6:
                continue                          # thickness, posts, trims and slabs are free
            if not _multiple(v, snap, 0.002):
                off.append("%s %.3f" % ("XYZ"[i], v))
        if off:
            add("medium", "%s: size off the %g m snap grid (%s)" % (o.name, snap, ", ".join(off)), [o.name],
                "Make the piece an exact multiple of the grid (1.98 m is not 2 m).", "Pieces off the grid leave gaps or overlaps when snapped together.")
        corner = [any(abs(lo[i]) < 0.002 or abs(hi[i]) < 0.002 for _ in [0]) for i in range(3)]
        centred = all(abs((lo[i] + hi[i]) / 2) < 0.01 for i in range(3))
        floor_ok = abs(lo[2]) < 0.002 or abs(hi[2]) < 0.002
        if not (all(corner) and floor_ok):
            add("medium", "%s: origin is %s, not on a floor corner" % (o.name, "centred" if centred else "off the corner"), [o.name],
                "Put the origin on the bottom corner that snaps to the grid (set_origin to=point).",
                "Every piece must pivot from the same place or snapping and rotating in 90-degree steps breaks.")
        rot = [math.degrees(r) for r in o.rotation_euler]
        if any(abs(r / 90 - round(r / 90)) > 0.01 for r in rot):
            add("medium", "%s: rotation %s is not in 90-degree steps" % (o.name, [round(r, 1) for r in rot]), [o.name],
                "Rotate kit pieces only in 90-degree steps.", "Off-angle pieces never meet their neighbours cleanly.")
        if any(abs(s - 1) > 1e-4 for s in o.scale):
            add("medium", "%s: unapplied scale %s" % (o.name, tuple(round(s, 3) for s in o.scale)), [o.name],
                "Apply scale (apply_transforms).", "Scaled pieces export at a different size and stretch textures.")
        loc = o.location
        if any(abs(loc[i] / snap - round(loc[i] / snap)) * snap > 0.002 for i in range(3)):
            add("low", "%s is placed off the %g m snap grid at %s" % (o.name, snap, tuple(round(v, 3) for v in loc)), [o.name],
                "Snap its location to the grid.", "Off-grid placement is how the 1-2 cm gaps in a level appear.")
        horiz = max(d[i] for i in range(3) if i != 2)
        is_wall = d[2] >= 2.0 and d[thin_i] < 0.6 and thin_i != 2 and horiz >= max(0.9, 3 * d[thin_i])
        if is_wall:
            thick.append((o.name, d[thin_i]))
            if d[thin_i] < 0.1:
                add("low", "%s: wall %.0f mm thick" % (o.name, d[thin_i] * 1000), [o.name], "Walls read at 0.1-0.3 m (0.15 interior, 0.2-0.3 exterior).",
                    "A 5 cm wall reads as cardboard at every doorway.")
            if d[thin_i] < 0.005:
                add("medium", "%s is a single plane" % o.name, [o.name], "Give walls real thickness (closed boxes).",
                    "A plane wall has no reveal at doors and windows, shows backfaces and leaks light.")
            per_m = tris / max(1.0, d[0] if thin_i != 0 else d[1])
            if tris > 2000:
                add("low", "%s: %d triangles for a wall piece" % (o.name, tris), [o.name], "Plain walls run 300-900 triangles; move detail to trims and textures.",
                    "Kit pieces repeat dozens of times; every triangle is multiplied.")
        t = _texel(o)
        if t:
            texels.append((o.name, t))
            row["texel_px_per_m_at_1k"] = rnd(t, 1)
        rows.append(row)
    if thick:
        vals = [t for _, t in thick]
        if max(vals) - min(vals) > 0.002:
            add("medium", "Wall thickness differs across the kit (%s)" % ", ".join("%s %.3f" % (n, t) for n, t in thick[:5]), [n for n, _ in thick[:6]],
                "Use one wall thickness for every piece.", "Different thicknesses leave steps at every joint between pieces.")
    if len(texels) >= 2:
        ts = [t for _, t in texels]
        spread = max(ts) / max(1e-6, min(ts))
        if spread > 1.15:
            lo_n = min(texels, key=lambda x: x[1])[0]
            hi_n = max(texels, key=lambda x: x[1])[0]
            add("medium" if spread > 1.5 else "low", "Texel density varies %.1fx across the kit (%s %.0f vs %s %.0f px/m at 1K)" % (spread, lo_n, min(ts), hi_n, max(ts)),
                [lo_n, hi_n], "Unwrap every piece at one density (for example 512 px/m).",
                "Neighbouring pieces with different densities show a visible change in texture sharpness at the seam.")
    if tris_total > 10000:
        add("low", "The kit totals %d triangles" % tris_total, [], "A kit of 10-15 pieces usually stays under 10,000 triangles.", "Kits repeat; budget per piece.")
    if len(mats) > 2:
        add("low", "%d materials across the kit" % len(mats), [], "Use 1-2 materials (a shared trim sheet) for a whole kit.", "Every material is a draw call on every piece.")
    return _finish(issues, grid=g, snap=snap, pieces=rows, triangles=tris_total, materials=sorted(mats))


# ---------------------------------------------------------------- level_check
@tool("level_check")
def level_check(a):
    s = core.scene()
    dg = bpy.context.evaluated_depsgraph_get()
    H, R, step = a["player_height"], a["player_radius"], a["step_height"]
    spacing = a["spacing"]
    issues, add = _issues()
    floors = [o for o in core.get_objs(a.get("objects")) if o.type == "MESH"]
    samples = []
    for o in floors:
        M = o.matrix_world
        N = M.to_3x3().inverted_safe().transposed()
        for p in o.data.polygons:
            n = (N @ p.normal).normalized()
            if n.z < math.cos(math.radians(a["max_slope"] + 15)):
                continue
            area = p.area * abs(M.to_3x3().determinant()) ** (2 / 3)
            c = M @ p.center
            k = max(1, int(area / (spacing * spacing)))
            if k == 1:
                samples.append((c, n))
            else:
                vs = [M @ o.data.vertices[i].co for i in p.vertices]
                rng = np.random.default_rng(len(samples))
                for _ in range(min(k, 60)):
                    w = rng.random(len(vs))
                    w /= w.sum()
                    pt = sum((v * float(wi) for v, wi in zip(vs, w)), Vector())
                    samples.append((pt, n))
    if len(samples) > 3000:
        idx = np.linspace(0, len(samples) - 1, 3000).astype(int)
        samples = [samples[i] for i in idx]
    if not samples:
        raise ToolError("NO_FLOOR", "No walkable faces found", hint="Pass the floor and ramp objects, or build the blockout first.")
    low_head, tight, steep, blocked = [], [], [], []
    widths = []
    up = Vector((0, 0, 1))
    for p, n in samples:
        slope = math.degrees(math.acos(max(-1, min(1, n.z))))
        base = p + up * 0.05
        hit = s.ray_cast(dg, base, up, distance=6.0)
        head = (hit[1] - base).length if hit[0] else 99.0
        if head < H + 0.1:
            ob = hit[4]
            big = ob is not None and ob.dimensions.x * ob.dimensions.y >= 4.0
            if head > 0.15 and big:                 # under a ceiling or an arch; under a table or a crate is not a passage
                low_head.append((p, head))
            continue
        if slope > a["max_slope"]:
            steep.append((p, slope))
            continue
        h = base + up * 1.0
        best = 99.0
        for ang in (0, 45, 90, 135):
            d = Vector((math.cos(math.radians(ang)), math.sin(math.radians(ang)), 0))
            r1 = s.ray_cast(dg, h, d, distance=20)
            r2 = s.ray_cast(dg, h, -d, distance=20)
            w = ((r1[1] - h).length if r1[0] else 20) + ((r2[1] - h).length if r2[0] else 20)
            best = min(best, w)
        widths.append(best)
        if best < 2 * R + 0.1:
            blocked.append((p, best))
        elif best < a["min_passage"]:
            tight.append((p, best))
    out = {"samples": len(samples), "player": {"height": H, "radius": R, "step": step},
           "passage_width_m": {"min": rnd(min(widths), 2) if widths else None, "median": rnd(float(np.median(widths)), 2) if widths else None},
           "low_headroom": len(low_head), "tight": len(tight), "blocked": len(blocked), "too_steep": len(steep)}
    if low_head:
        worst = min(low_head, key=lambda x: x[1])
        add("high", "%d spot(s) with less than %.1f m of headroom (lowest %.2f m at %s)" % (len(low_head), H + 0.1, worst[1], rnd(worst[0], 2)), [],
            "Raise the ceiling: corridors at least 2.4 m, rooms 2.7 m, doors 2.1 m.", "The player capsule cannot pass under it.")
    if blocked:
        w = min(blocked, key=lambda x: x[1])
        add("high", "%d spot(s) narrower than the player (%.2f m at %s)" % (len(blocked), w[1], rnd(w[0], 2)), [],
            "Widen to at least 0.9 m (doors 1.0-1.2 m, corridors 1.5 m+).", "A %.1f m wide capsule gets stuck." % (2 * R))
    if tight:
        w = min(tight, key=lambda x: x[1])
        add("medium" if w[1] < 0.9 else "low", "%d spot(s) under %.1f m wide (narrowest %.2f m at %s)" % (len(tight), a["min_passage"], w[1], rnd(w[0], 2)), [],
            "Corridors read and play at 1.5 m+ (2.5-4 m is comfortable); keep doors 1.0-1.2 m.",
            "Under 0.9 m players snag on corners; under 1.5 m two players cannot pass.")
    if steep:
        add("medium", "%d walkable-looking spot(s) steeper than %d degrees" % (len(steep), a["max_slope"]), [],
            "Flatten ramps (1:12 is accessible, 45 degrees is the usual walkable limit) or block them.",
            "The player slides off or cannot climb; it looks walkable and is not.")
    # markers
    marks = [o for o in core.scene_objects() if o.type == "EMPTY" and re.match(r"^(PLAYER_START|SPAWN|SPAWN_.*)$", o.name, re.I)]
    out["markers"] = [o.name for o in marks]
    if not marks:
        add("low", "No PLAYER_START or SPAWN_ marker", [], "Add an empty named PLAYER_START where the player begins.",
            "Engines and level scripts find the start by name.")
    for m in marks:
        p = m.matrix_world.translation
        down = s.ray_cast(dg, p + up * 0.01, -up, distance=5)
        if not down[0] or not (0.0 <= (p - down[1]).length <= 0.3):
            add("medium", "%s is %s" % (m.name, "floating %.2f m above the floor" % (p - down[1]).length if down[0] else "over nothing"), [m.name],
                "Place it 0.1 m above the floor.", "Players spawn falling or inside the floor.")
        clear = min(((s.ray_cast(dg, p + up * 1.0, Vector((math.cos(t), math.sin(t), 0)), distance=5)[1] - (p + up * 1.0)).length
                     if s.ray_cast(dg, p + up * 1.0, Vector((math.cos(t), math.sin(t), 0)), distance=5)[0] else 5.0)
                    for t in np.linspace(0, 2 * math.pi, 8, endpoint=False))
        if clear < 2.0:
            add("low", "%s has only %.1f m clear around it" % (m.name, clear), [m.name], "Keep 2 m clear around spawns.",
                "Players spawning against a wall cannot see or turn.")
        if any(abs(v - 1) > 1e-3 for v in m.scale) or abs(m.rotation_euler.x) > 1e-3 or abs(m.rotation_euler.y) > 1e-3:
            add("low", "%s is scaled or tilted" % m.name, [m.name], "Keep markers at scale 1, rotated only around Z.",
                "Engines read the marker's transform as the player's.")
    lo, hi = core.world_bbox(floors, evaluated=False)
    out["extent_m"] = rnd(hi - lo, 1)
    return _finish(issues, **out)
