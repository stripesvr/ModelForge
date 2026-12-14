"""Part kits: finished, correctly built parts in one call, mounted where they belong on another object.

The commonest marks against a model are primitive-looking parts (plain cubes and cylinders), parts floating next to
the thing they belong to, and flat colours. Each kit here makes a part the way an artist would (rounded edges, real
grooves, a lip, a bezel, knurling), with finished materials, and `on` + `side` + `at` put it on the real surface of
another object with no gap.
"""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

from . import core, geo
from .core import ToolError, rnd, tool


def run_tool(name, args):
    """Call another tool's handler with a plain dict (core.run takes keywords, which clash with a 'name' argument)."""
    core.ensure_object_mode()
    return core.HANDLERS[name](core.validate(core.TOOLS[name], args)) or {}


def _placement(a, default_side="front"):
    """(matrix, target) for a mounted part: on/side/at onto a surface, or location + side as a free placement."""
    tgt = core.get_obj(a["on"]) if a.get("on") else None
    side = a.get("side") or default_side
    if tgt is not None:
        _loc, m, _n = geo.mount(tgt, side, a.get("at") or (0.5, 0.5), offset=-a.get("embed", 0.0005))
        return m, tgt
    loc = Vector(a.get("location") or (0, 0, 0))
    return Matrix.Translation(loc) @ geo.frame_from_normal(geo.SIDES[side]).to_4x4(), None


def _finish(ob, a, coll=None):
    core.set_active(ob)
    return ob


def _mount_note(tgt, a):
    return ("mounted on %s, %s side" % (tgt.name, a.get("side"))) if tgt is not None else "placed freely at location"


# ------------------------------------------------------------------------------------------------------------ housing
@tool("create_housing")
def create_housing(a):
    w, d, h = a["size"]
    feet = a["feet"]
    fh = a["foot_height"] if feet else 0.0
    r = a["corner_radius"] if a.get("corner_radius") is not None else min(w, d) * 0.12
    er = a["edge_radius"] if a.get("edge_radius") is not None else min(w, d, h) * 0.08
    base = Vector(a["location"])
    name = a["name"]
    coll = geo.kit_collection(name) if a["collection"] else None
    made = []
    bm = bmesh.new()
    geo.rounded_box(bm, (w, d, h), radius=r, edge_radius=er, segments=a["segments"], taper=a["taper"], mat=0,
                    m=Matrix.Translation((0, 0, fh + h / 2)))
    body = geo.make_object(name, bm, [geo.material(name + "_Body", a["preset"], a.get("color"), max(w, d, h))], base, collection=coll)
    made.append(body)
    if a["trim"]:
        # a thin metal band round the front face, just inside its rounded edge
        bm = bmesh.new()
        t = max(0.0015, min(w, h) * 0.012)
        outer = geo.rounded_rect(w - 2 * er * 0.6, h - 2 * er * 0.6, max(0.0, r * 0.6), 6)
        inner = geo.rounded_rect(w - 2 * er * 0.6 - 2 * t * 2.2, h - 2 * er * 0.6 - 2 * t * 2.2, max(0.0, r * 0.6 - t * 2.2), 6)
        with geo.Track(bm, 0, True) as tr:
            vo = [bm.verts.new((x, 0, y)) for x, y in outer]
            vi = [bm.verts.new((x, 0, y)) for x, y in inner]
            vo2 = [bm.verts.new((x, -t, y)) for x, y in outer]
            vi2 = [bm.verts.new((x, -t, y)) for x, y in inner]
            n = len(outer)
            for j in range(n):
                k = (j + 1) % n
                for q in ((vo[j], vo[k], vo2[k], vo2[j]), (vi2[j], vi2[k], vi[k], vi[j]), (vo2[j], vo2[k], vi2[k], vi2[j])):
                    bm.faces.new(q)
        geo.transform(bm, tr.verts, Matrix.Translation((0, -d / 2 * (1 - a["taper"] * 0.5) + 0.0005, fh + h / 2)))
        trim = geo.make_object(name + "_Trim", bm, [geo.material(name + "_Trim", a["trim_preset"], None, w)], base, collection=coll)
        geo.soften(trim, t * 0.12)
        made.append(trim)
    if feet:
        bm = bmesh.new()
        fr = a.get("foot_radius") or min(w, d) * 0.06
        ix = max(fr * 1.5, w / 2 - max(r * 0.7, er) - fr * 1.3)
        iy = max(fr * 1.5, d / 2 - max(r * 0.7, er) - fr * 1.3)
        top = fh + max(0.002, er * 0.6)            # sink into the rounded underside so the feet touch the shell
        prof = [(0, 0), (fr * 0.82, 0), (fr, fh * 0.25), (fr, fh * 0.9), (fr * 0.9, top), (0, top + 0.001)]
        for sx in (-1, 1):
            for sy in (-1, 1):
                geo.lathe(bm, prof, 20, m=Matrix.Translation((sx * ix, sy * iy, 0)), mat=0)
        made.append(geo.make_object(name + "_Feet", bm, [geo.material(name + "_Feet", "rubber", None, fr * 4)], base, collection=coll))
    for o in made[1:]:
        o.parent = body
        o.matrix_parent_inverse = body.matrix_world.inverted()
    core.set_active(body)
    lo, hi = core.world_bbox(made)
    return {"objects": [o.name for o in made], "body": body.name, "dimensions": rnd(hi - lo), "lowest_z": round(lo.z, 5),
            "front_y": round(base.y - d / 2, 5), "top_z": round(base.z + fh + h, 5),
            "note": "Mount parts on it with on=%r: create_grille, create_knob (knob or dial), create_handle side=top, surface_panel." % body.name}


# ------------------------------------------------------------------------------------------------------------ grille
@tool("create_grille")
def create_grille(a):
    w, h = a["size"]
    depth = a["depth"]
    fw = a["frame_width"] if a.get("frame_width") is not None else min(w, h) * 0.07
    style = a["style"]
    m, tgt = _placement(a)
    bm = bmesh.new()
    # 0 frame, 1 slats or plate, 2 dark backing
    rr = min(w, h) * a["corner_ratio"]
    outer = geo.rounded_rect(w, h, rr, 6)
    inner = geo.rounded_rect(w - 2 * fw, h - 2 * fw, max(0.0, rr - fw), 6)
    if fw > 1e-5:
        with geo.Track(bm, 0, True) as tr:
            n = len(outer)
            vo = [bm.verts.new((x, y, 0)) for x, y in outer]
            vot = [bm.verts.new((x, y, depth)) for x, y in outer]
            vi = [bm.verts.new((x, y, 0)) for x, y in inner]
            vit = [bm.verts.new((x, y, depth)) for x, y in inner]
            for j in range(n):
                k = (j + 1) % n
                for q in ((vo[j], vo[k], vot[k], vot[j]), (vit[j], vit[k], vi[k], vi[j]), (vot[j], vot[k], vit[k], vit[j]), (vi[j], vi[k], vo[k], vo[j])):
                    bm.faces.new(q)
        bev = [e for e in {e for v in vot + vit for e in v.link_edges} if all(abs(vv.co.z - depth) < 1e-9 for vv in e.verts)]
        bmesh.ops.bevel(bm, geom=bev, offset=min(fw, depth) * 0.3, offset_type="OFFSET", segments=2, profile=0.5, affect="EDGES", clamp_overlap=True)
    iw, ih = w - 2 * fw, h - 2 * fw
    with geo.Track(bm, 2, False) as tb:
        # the dark backing reaches a little into the frame wall, so the two never share an edge
        back = geo.rounded_rect(w - 2 * fw * 0.6, h - 2 * fw * 0.6, max(0.0, rr - fw * 0.6), 6) if fw > 1e-5 else inner
        geo.prism(bm, back, depth * 0.15, mat=2)
    for v in tb.verts:
        v.co.z += depth * 0.02
    count = a["count"]
    if style in ("slats_horizontal", "slats_vertical"):
        horiz = style == "slats_horizontal"
        span = ih if horiz else iw
        pitch = span / count
        th = pitch * a["fill"]
        for i in range(count):
            c = -span / 2 + pitch * (i + 0.5)
            if horiz:
                geo.rounded_box(bm, (iw + fw * 0.6, th, depth * 0.7), radius=0.0, edge_radius=th * 0.45, segments=3,
                                m=Matrix.Translation((0, c, depth * 0.5)) @ Matrix.Rotation(math.radians(a["slat_angle_deg"]), 4, "X"), mat=1)
            else:
                geo.rounded_box(bm, (th, ih + fw * 0.6, depth * 0.7), radius=0.0, edge_radius=th * 0.45, segments=3,
                                m=Matrix.Translation((c, 0, depth * 0.5)) @ Matrix.Rotation(math.radians(a["slat_angle_deg"]), 4, "Y"), mat=1)
    elif style == "bars":
        pitch = ih / count
        rad = pitch * a["fill"] / 2
        for i in range(count):
            c = -ih / 2 + pitch * (i + 0.5)
            geo.tube(bm, [(-iw / 2 - fw * 0.3, c, depth * 0.55), (iw / 2 + fw * 0.3, c, depth * 0.55)], rad, 10, mat=1)
    elif style == "holes":
        # a perforated plate: a solid plate with a grid of dark round holes sunk into it (each hole a closed solid,
        # so the mesh stays manifold however fine the grid)
        nx = max(2, count)
        ny = max(2, int(round(count * ih / max(1e-6, iw))))
        pz = depth * 0.6
        pt = depth * 0.2
        geo.rounded_box(bm, (iw + fw * 0.6, ih + fw * 0.6, pt), radius=max(0.0, rr - fw * 0.7), edge_radius=0.0, segments=4,
                        m=Matrix.Translation((0, 0, pz)), mat=1)
        cell = min(iw / nx, ih / ny)
        hr = cell * a["fill"] * 0.5
        circ = [(hr * math.cos(2 * math.pi * s / 12), hr * math.sin(2 * math.pi * s / 12)) for s in range(12)]
        for i in range(nx):
            for j in range(ny):
                cx = -iw / 2 + iw * (i + 0.5) / nx
                cy = -ih / 2 + ih * (j + 0.5) / ny
                geo.prism(bm, circ, pt * 1.04, m=Matrix.Translation((cx, cy, pz - pt * 0.52)), mat=2)
    else:
        raise ToolError("BAD_ARGUMENT", "unknown style %r" % style)
    geo.transform(bm, bm.verts, m)
    name = a["name"]
    mats = [geo.material(name + "_Frame", a["frame_preset"], a.get("frame_color"), max(w, h)),
            geo.material(name + "_Slats", a["slat_preset"], a.get("slat_color"), max(w, h)),
            geo.flat_material(name + "_Back", a["backing_color"], 0.85)]
    ob = geo.make_object(name, bm, mats, (0, 0, 0), smooth_angle=40)
    if tgt is not None and a["parent"]:
        ob.parent = tgt
        ob.matrix_parent_inverse = tgt.matrix_world.inverted()
    core.set_active(ob)
    lo, hi = core.world_bbox([ob])
    return {"object": ob.name, "style": style, "count": count, "dimensions": rnd(hi - lo), "placement": _mount_note(tgt, a),
            "center": rnd((lo + hi) / 2)}


# ------------------------------------------------------------------------------------------------------------ knob / dial
@tool("create_knob")
def create_knob(a):
    R = a["radius"]
    H = a["height"] if a.get("height") is not None else R * (0.25 if a["style"] == "dial" else 0.9)
    style = a["style"]
    m, tgt = _placement(a)
    bm = bmesh.new()
    seg = a["segments"]
    if style == "knob":
        # skirt flange, knurled body, slightly domed cap, pointer groove
        flutes = a["flutes"]
        geo.lathe(bm, [(0, 0), (R * 1.18, 0), (R * 1.2, H * 0.08), (R * 1.15, H * 0.16), (R * 0.98, H * 0.2)], seg, mat=0)
        geo.lathe(bm, [(R, H * 0.18), (R, H * 0.82), (R * 0.96, H * 0.92)], max(seg, flutes * 2), mat=0, cap=False,
                  wobble=(lambda th: 1.0 + 0.035 * math.cos(flutes * th)) if flutes else None)
        geo.lathe(bm, [(R * 0.96, H * 0.92), (R * 0.88, H * 0.98), (R * 0.5, H * 1.01), (0, H * 1.02)], seg, mat=0, cap=False)
        geo.rounded_box(bm, (R * 0.12, R * 0.75, H * 0.05), radius=0, edge_radius=R * 0.02, segments=2,
                        m=Matrix.Translation((0, R * 0.42, H * 1.01)), mat=1)
    elif style == "dial":
        # bezel ring, recessed face with tick marks, needle, glass
        geo.lathe(bm, [(R * 0.86, 0), (R, 0), (R * 1.02, H * 0.5), (R * 0.97, H), (R * 0.88, H * 0.95), (R * 0.86, H * 0.6), (R * 0.86, 0)], seg, mat=0, cap=False)
        geo.lathe(bm, [(0, H * 0.3), (R * 0.87, H * 0.3)], seg, mat=2)
        ticks = a["ticks"]
        for i in range(ticks):
            ang = math.radians(-135 + 270 * i / max(1, ticks - 1))
            big = i % 5 == 0
            ln = R * (0.17 if big else 0.1)
            rr = R * 0.76 - ln / 2
            geo.rounded_box(bm, (R * (0.035 if big else 0.02), ln, H * 0.06), radius=0, segments=1,
                            m=Matrix.Translation((math.sin(ang) * rr, math.cos(ang) * rr, H * 0.33)) @ Matrix.Rotation(-ang, 4, "Z"), mat=1)
        nang = math.radians(a["needle_deg"])
        geo.rounded_box(bm, (R * 0.04, R * 0.72, H * 0.05), radius=0, segments=1,
                        m=Matrix.Translation((math.sin(nang) * R * 0.3, math.cos(nang) * R * 0.3, H * 0.4)) @ Matrix.Rotation(-nang, 4, "Z"), mat=3)
        geo.lathe(bm, [(0, H * 0.38), (R * 0.12, H * 0.38), (R * 0.1, H * 0.46), (0, H * 0.47)], 16, mat=0)
        if a["glass"]:
            geo.lathe(bm, [(R * 0.88, H * 0.8), (R * 0.6, H * 0.88), (0, H * 0.9)], seg, mat=4, cap=False)
    elif style == "button":
        geo.lathe(bm, [(0, 0), (R * 1.15, 0), (R * 1.15, H * 0.25), (R, H * 0.3), (R, H * 0.75), (R * 0.85, H * 0.95), (0, H)], seg, mat=0)
    elif style == "toggle":
        geo.lathe(bm, [(0, 0), (R, 0), (R, H * 0.15), (R * 0.55, H * 0.2), (R * 0.45, H * 0.35), (0, H * 0.36)], seg, mat=1)
        geo.tube(bm, [(0, 0, H * 0.3), (0, R * 0.5, H * 1.0)], R * 0.16, 10, mat=0, radii=[R * 0.16, R * 0.1])
        geo.lathe(bm, [(0, -R * 0.12), (R * 0.2, -R * 0.1), (R * 0.2, R * 0.1), (0, R * 0.12)], 12, mat=0,
                  m=Matrix.Translation((0, R * 0.5, H * 1.0)))
    else:
        raise ToolError("BAD_ARGUMENT", "unknown style %r" % style)
    geo.transform(bm, bm.verts, m)
    name = a["name"]
    mats = [geo.material(name + "_Body", a["preset"], a.get("color"), R * 4),
            geo.material(name + "_Accent", a["accent_preset"], a.get("accent_color"), R * 4)]
    if style == "dial":
        mats += [geo.material(name + "_Face", "paper", a.get("face_color") or (0.93, 0.88, 0.74), R * 2),
                 geo.flat_material(name + "_Needle", (0.75, 0.08, 0.04), 0.4),
                 geo.material(name + "_Glass", "clear_glass", None, R * 2)]
    ob = geo.make_object(name, bm, mats, smooth_angle=40)
    geo.soften(ob, min(R, H) * 0.025)
    if tgt is not None and a["parent"]:
        ob.parent = tgt
        ob.matrix_parent_inverse = tgt.matrix_world.inverted()
    core.set_active(ob)
    lo, hi = core.world_bbox([ob])
    return {"object": ob.name, "style": style, "dimensions": rnd(hi - lo), "placement": _mount_note(tgt, a), "center": rnd((lo + hi) / 2)}


# ------------------------------------------------------------------------------------------------------------ handle
@tool("create_handle")
def create_handle(a):
    span, H, R = a["span"], a["height"], a["radius"]
    style = a["style"]
    a.setdefault("side", "top")
    m, tgt = _placement(a, "top")
    bm = bmesh.new()
    n = 24
    if style == "arc":
        pts = [(-span / 2 * math.cos(math.pi * i / n), 0, H * math.sin(math.pi * i / n) ** 0.8) for i in range(n + 1)]
        pts[0] = (-span / 2, 0, -R * 0.3)
        pts[-1] = (span / 2, 0, -R * 0.3)
        geo.tube(bm, pts, R, 14, mat=0)
    elif style == "bar":
        f = min(H * 0.45, span * 0.2)
        pts = [(-span / 2, 0, -R * 0.3), (-span / 2, 0, H - f)]
        for i in range(1, 7):
            t = math.pi / 2 * i / 6
            pts.append((-span / 2 + f - f * math.cos(t), 0, H - f + f * math.sin(t)))
        mid = list(reversed([(-x, y, z) for x, y, z in pts]))
        geo.tube(bm, pts + mid, R, 14, mat=0)
    elif style == "strap":
        pts = [(-span / 2 * math.cos(math.pi * i / n), 0, H * math.sin(math.pi * i / n) ** 0.8) for i in range(n + 1)]
        sec = [(u, v) for u, v in geo.rounded_rect(0.5, 2.6, 0.2, 2)]
        geo.tube(bm, pts, R, mat=0, section=[(v, u) for u, v in sec])
    else:
        raise ToolError("BAD_ARGUMENT", "unknown style %r" % style)
    if a["mounts"]:
        for sx in (-1, 1):
            geo.rounded_box(bm, (R * 3.2, R * 3.2, R * 2.0), radius=R * 0.8, edge_radius=R * 0.5, segments=2,
                            m=Matrix.Translation((sx * span / 2, 0, R * 0.7)), mat=1)
    geo.transform(bm, bm.verts, m)
    name = a["name"]
    mats = [geo.material(name + "_Grip", a["preset"], a.get("color"), span),
            geo.material(name + "_Mount", a["mount_preset"], a.get("mount_color"), span)]
    ob = geo.make_object(name, bm, mats, smooth_angle=50)
    if tgt is not None and a["parent"]:
        ob.parent = tgt
        ob.matrix_parent_inverse = tgt.matrix_world.inverted()
    core.set_active(ob)
    lo, hi = core.world_bbox([ob])
    return {"object": ob.name, "style": style, "dimensions": rnd(hi - lo), "placement": _mount_note(tgt, a)}


# ------------------------------------------------------------------------------------------------------------ panel
def _inside(x, y, poly):
    c = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            c = not c
        j = i
    return c


def conform_panel(bvh, frame, poly, offset, res=28, thickness=0.0, mat=0, bm=None, min_facing=0.25):
    """A thin panel whose outline is poly (2D, meters, in frame's x/y plane) laid onto the surface under it.

    frame is a 4x4 matrix whose +Z points out of the surface; points are cast back along -Z onto the surface."""
    bm = bm or bmesh.new()
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    # res cells along the longer side, square cells: a thin tall strip (a shut line) must not become a 1000-row grid
    long_ = max(1e-9, x1 - x0, y1 - y0)
    nx = max(2, int(round(res * (x1 - x0) / long_)))
    ny = max(2, int(round(res * (y1 - y0) / long_)))
    nz = frame.to_3x3() @ Vector((0, 0, 1))
    far = (x1 - x0 + y1 - y0) * 4 + 1.0

    def place(x, y):
        p = frame @ Vector((x, y, 0))
        hit, n, _i, _d = bvh.ray_cast(p + nz * far, -nz, far * 2)
        if hit is None:
            return None
        if n.dot(nz) < 0:
            n = -n
        if n.dot(nz) < min_facing:
            return None
        return hit + n * offset, n

    grid = {}
    with geo.Track(bm, mat, True) as t:
        for i in range(nx + 1):
            for j in range(ny + 1):
                x = x0 + (x1 - x0) * i / nx
                y = y0 + (y1 - y0) * j / ny
                if _inside(x, y, poly):
                    r = place(x, y)
                    if r:
                        grid[(i, j)] = bm.verts.new(r[0])
        for i in range(nx):
            for j in range(ny):
                q = [grid.get(k) for k in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))]
                if all(q):
                    try:
                        bm.faces.new(q)
                    except ValueError:
                        pass
    # snap the outermost ring of vertices out to the true outline so the edge is clean, not stepped
    mine = set(t.verts)
    bnd = {v for e in bm.edges if e.is_boundary for v in e.verts if v in mine}
    inv = frame.inverted()
    if True:
        for v in bnd:
            lp = inv @ v.co
            best, bd = None, 1e9
            for k in range(len(poly)):
                ax, ay = poly[k]
                bx, by = poly[(k + 1) % len(poly)]
                dx, dy = bx - ax, by - ay
                tt = max(0.0, min(1.0, ((lp.x - ax) * dx + (lp.y - ay) * dy) / (dx * dx + dy * dy + 1e-12)))
                px, py = ax + dx * tt, ay + dy * tt
                dd = (px - lp.x) ** 2 + (py - lp.y) ** 2
                if dd < bd:
                    best, bd = (px, py), dd
            if best and bd < ((x1 - x0) / nx) ** 2 * 2.2:
                r = place(*best)
                if r:
                    v.co = r[0]
    loose = [v for v in t.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    tf = set(t.faces)
    faces = [f for f in bm.faces if f in tf]
    if thickness > 0 and faces:
        # extrude toward the surface along each vertex normal (no solidify: it divides by angles and explodes on slivers)
        bm.normal_update()
        nrm = {v: v.normal.copy() for f in faces for v in f.verts}
        r = bmesh.ops.extrude_face_region(bm, geom=faces)
        moved = [g for g in r["geom"] if isinstance(g, bmesh.types.BMVert)]
        # the new verts are the outer copy: push the originals (still on faces) inward instead
        for v in nrm:
            v.co -= nrm[v] * thickness
        bmesh.ops.recalc_face_normals(bm, faces=list({f for v in moved for f in v.link_faces} | set(faces)))
        for v in moved:
            for f in v.link_faces:
                f.material_index = mat
    return bm


@tool("surface_panel")
def surface_panel(a):
    tgt = core.get_obj(a["on"], mesh=True)
    w, h = a["size"]
    _loc, m, n = geo.mount(tgt, a["side"], a["at"], 0.0, normal_mode=a["normal"])
    if a.get("outline"):
        poly = [tuple(p) for p in a["outline"]]
        if len(poly) < 3:
            raise ToolError("BAD_ARGUMENT", "outline needs at least 3 points")
    else:
        poly = geo.rounded_rect(w, h, a["corner_radius"], 6)
    bvh = geo.bvh_of(tgt)
    bm = conform_panel(bvh, m, poly, a["offset"], a["resolution"], a["thickness"], 0)
    if not bm.faces:
        bm.free()
        raise ToolError("MISSED_SURFACE", "None of the panel lies on %r there" % tgt.name, hint="Move at toward the middle of that side, or make the panel smaller.")
    name = a["name"]
    preset = a["preset"]
    if preset == "flat":
        mt = geo.flat_material(name, a.get("color") or (0.05, 0.05, 0.05), a["roughness"], emission=a["emission"])
    else:
        mt = geo.material(name, preset, a.get("color"), max(w, h))
    ob = geo.make_object(name, bm, [mt], smooth_angle=60)
    if a["parent"]:
        ob.parent = tgt
        ob.matrix_parent_inverse = tgt.matrix_world.inverted()
    core.set_active(ob)
    lo, hi = core.world_bbox([ob])
    return {"object": ob.name, "faces": len(ob.data.polygons), "dimensions": rnd(hi - lo), "normal": rnd(n, 3),
            "note": "The panel follows the surface %.1f mm above it." % (a["offset"] * 1000)}


# ------------------------------------------------------------------------------------------------------------ snap
@tool("snap_to_surface")
def snap_to_surface(a):
    o = core.get_obj(a, mesh=False, required=True)
    objs = [o] + [c for c in o.children_recursive if c.type == "MESH"] if a["with_children"] else [o]
    meshes = [x for x in objs if x.type == "MESH"]
    if not meshes:
        raise ToolError("NOT_A_MESH", "%r has no mesh to snap" % o.name)
    tgt = core.get_obj(a["target"], mesh=True) if a.get("target") else None
    pts = [p for x in meshes for p in geo.world_verts(x)]
    if len(pts) > 6000:
        random.seed(1)
        pts = random.sample(pts, 6000)
    if tgt is not None:
        d = Vector(a["direction"]) if a.get("direction") else None
        if d is None:
            lo_t, hi_t = core.world_bbox([tgt])
            lo_o, hi_o = core.world_bbox(meshes)
            d = ((lo_t + hi_t) / 2 - (lo_o + hi_o) / 2)
        if d.length < 1e-9:
            raise ToolError("BAD_ARGUMENT", "direction is zero: the object and target share a centre", hint="Pass direction, e.g. [0, 0, -1].")
        d.normalize()
        bvh = geo.bvh_of(tgt)
        best = None
        for p in pts:
            hit, _n, _i, dist = bvh.ray_cast(p, d, 1e6)
            if hit is not None and (best is None or dist < best):
                best = dist
        if best is None:
            # already inside or touching: back out along -d until clear
            back = None
            for p in pts:
                hit, _n, _i, dist = bvh.ray_cast(p, -d, 1e6)
                if hit is not None:
                    back = max(back or 0.0, dist)
            if back is None:
                raise ToolError("MISSED_SURFACE", "Moving %r along %s never meets %r" % (o.name, rnd(d, 3), tgt.name),
                                hint="Give a direction that points from the object toward the target.")
            best = -back
        move = d * (best + a["embed"])
        where = tgt.name
    else:
        lo = min(p.z for p in pts)
        move = Vector((0, 0, -lo - a["embed"]))
        where = "the ground (z = 0)"
    o.location += move
    core.view_layer().update()
    return {"object": o.name, "moved": rnd(move), "distance": round(move.length, 5), "onto": where,
            "note": "Now touching %s%s." % (where, ", sunk %.1f mm into it" % (a["embed"] * 1000) if a["embed"] > 0 else "")}


# ------------------------------------------------------------------------------------------------------------ containers
@tool("create_container")
def create_container(a):
    kind = a["kind"]
    name = a["name"]
    base = Vector(a["location"])
    H = a["height"]
    R = a["radius"]
    made = []
    coll = geo.kit_collection(name) if a["collection"] else None
    rng = random.Random(a["seed"])
    if kind == "barrel":
        n = a["staves"]
        bulge = a["bulge"]
        gap = math.radians(a["stave_gap_deg"])
        bm = bmesh.new()
        rings = 16
        mats_n = 3
        for s in range(n):
            a0 = 2 * math.pi * s / n + gap / 2
            a1 = 2 * math.pi * (s + 1) / n - gap / 2
            cols = 4
            idx = s % mats_n
            with geo.Track(bm, idx, True) as tr:
                grid = []
                for i in range(rings + 1):
                    z = H * i / rings
                    t = 2 * z / H - 1
                    r = R * (1 + (bulge - 1) * (1 - t * t))
                    row = []
                    for c in range(cols + 1):
                        th = a0 + (a1 - a0) * c / cols
                        row.append([bm.verts.new((r * math.cos(th), r * math.sin(th), z)),
                                    bm.verts.new(((r - R * 0.06) * math.cos(th), (r - R * 0.06) * math.sin(th), z))])
                    grid.append(row)
                for i in range(rings):
                    for c in range(cols):
                        bm.faces.new([grid[i][c][0], grid[i][c + 1][0], grid[i + 1][c + 1][0], grid[i + 1][c][0]])
                        bm.faces.new([grid[i + 1][c][1], grid[i + 1][c + 1][1], grid[i][c + 1][1], grid[i][c][1]])
                    bm.faces.new([grid[i][0][1], grid[i][0][0], grid[i + 1][0][0], grid[i + 1][0][1]])
                    bm.faces.new([grid[i + 1][cols][1], grid[i + 1][cols][0], grid[i][cols][0], grid[i][cols][1]])
                for i in (0, rings):
                    for c in range(cols):
                        q = [grid[i][c][0], grid[i][c + 1][0], grid[i][c + 1][1], grid[i][c][1]]
                        bm.faces.new(q if i == rings else list(reversed(q)))
            # each stave a little different: tiny tilt in radius
            k = 1 + rng.uniform(-0.006, 0.006)
            for v in tr.verts:
                v.co.x *= k
                v.co.y *= k
        # dark core so the gaps read as grooves, not holes
        lathe_prof = []
        for i in range(rings + 1):
            z = H * i / rings
            t = 2 * z / H - 1
            lathe_prof.append((R * (1 + (bulge - 1) * (1 - t * t)) - R * 0.08, z))     # just inside the staves
        inset = H * 0.035
        core_prof = [p for p in lathe_prof if inset + H * 0.012 < p[1] < H - inset - H * 0.012]
        geo.lathe(bm, [(0, inset + H * 0.012)] + core_prof + [(0, H - inset - H * 0.012)], 48, mat=3, cap=False)
        # heads: recessed lid boards inside the chime
        hr = R * 0.94 - R * 0.06
        for z, up in ((H - inset, True), (inset, False)):
            boards = 5
            for b in range(boards):
                y0 = -hr + 2 * hr * b / boards + 0.0015
                y1 = -hr + 2 * hr * (b + 1) / boards - 0.0015
                ym = (y0 + y1) / 2
                half = math.sqrt(max(0.0, hr * hr - ym * ym))
                geo.rounded_box(bm, (2 * half, y1 - y0, H * 0.02), radius=0, edge_radius=0.002, segments=1,
                                m=Matrix.Translation((0, ym, z - H * 0.01)), mat=b % mats_n)
        bm_w = bm
        wood = [geo.material("%s_Wood%d" % (name, i), "wood", [max(0, min(1, c * f)) for c in (a.get("color") or (0.42, 0.25, 0.12))], H)
                for i, f in enumerate((1.0, 0.86, 1.1))]
        staves = geo.make_object(name, bm_w, wood + [geo.flat_material(name + "_Core", (0.17, 0.11, 0.07), 0.9)], base, collection=coll)
        geo.soften(staves, R * 0.004)
        made.append(staves)
        # hoops: raised metal bands following the bulge
        bm = bmesh.new()
        hoops = a["hoops"]
        zs = {2: [0.12, 0.88], 3: [0.1, 0.5, 0.9], 4: [0.08, 0.3, 0.7, 0.92], 6: [0.06, 0.16, 0.38, 0.62, 0.84, 0.94]}.get(hoops) or \
            [0.08 + 0.84 * i / max(1, hoops - 1) for i in range(hoops)]
        bw = H * 0.045
        for zf in zs:
            prof = []
            for i in range(5):
                z = H * zf - bw / 2 + bw * i / 4
                t = 2 * z / H - 1
                r = R * (1 + (bulge - 1) * (1 - t * t))
                prof.append((r + R * 0.012, z))
            inner = [(r - R * 0.004, z) for r, z in reversed(prof)]
            geo.lathe(bm, prof + inner + [prof[0]], 64, mat=0, cap=False)
            # rivets
            for j in range(6):
                th = 2 * math.pi * j / 6 + 0.3
                t = 2 * zf - 1
                r = R * (1 + (bulge - 1) * (1 - t * t)) + R * 0.014
                geo.lathe(bm, [(0, 0), (bw * 0.12, 0), (bw * 0.1, bw * 0.06), (0, bw * 0.08)], 8, mat=0,
                          m=Matrix.Translation((r * math.cos(th), r * math.sin(th), H * zf)) @ geo.frame_from_normal((math.cos(th), math.sin(th), 0)).to_4x4())
        hoop = geo.make_object(name + "_Hoops", bm, [geo.material(name + "_Metal", a["metal_preset"], a.get("metal_color"), H)], base, collection=coll)
        geo.soften(hoop, R * 0.0015)
        made.append(hoop)
    elif kind == "crate":
        W = R * 2
        D = a.get("depth") or W
        t = a.get("board") or W * 0.035
        bm = bmesh.new()
        planks = a["planks"]
        gap = t * 0.25
        ph = (H - gap * (planks - 1)) / planks
        for side in range(4):
            ang = math.pi / 2 * side
            m_side = Matrix.Rotation(ang, 4, "Z")
            span = W if side % 2 == 0 else D
            off = (D if side % 2 == 0 else W) / 2 - t / 2
            for i in range(planks):
                z = ph / 2 + i * (ph + gap)
                idx = rng.randrange(3)
                geo.rounded_box(bm, (span - 2 * t, t, ph), radius=0, edge_radius=t * 0.12, segments=1,
                                m=m_side @ Matrix.Translation((0, -off, z)) @ Matrix.Rotation(rng.uniform(-0.004, 0.004), 4, "Y"), mat=idx)
            # diagonal brace on the outside
            L = math.hypot(span - 4 * t, H - 2 * t)
            geo.rounded_box(bm, (L, t * 0.8, t * 2.2), radius=0, edge_radius=t * 0.12, segments=1,
                            m=m_side @ Matrix.Translation((0, -off - t * 0.85, H / 2)) @ Matrix.Rotation(math.atan2(H - 2 * t, span - 4 * t), 4, "Y"), mat=1)
        for sx in (-1, 1):
            for sy in (-1, 1):
                geo.rounded_box(bm, (t * 2, t * 2, H), radius=t * 0.2, edge_radius=t * 0.15, segments=1,
                                m=Matrix.Translation((sx * (W / 2 - t), sy * (D / 2 - t), H / 2)), mat=2)
        geo.rounded_box(bm, (W - 2 * t, D - 2 * t, t), radius=0, edge_radius=t * 0.1, segments=1, m=Matrix.Translation((0, 0, t / 2)), mat=0)
        wood = [geo.material("%s_Wood%d" % (name, i), "wood", [max(0, min(1, c * f)) for c in (a.get("color") or (0.62, 0.45, 0.27))], H)
                for i, f in enumerate((1.0, 0.88, 0.78))]
        made.append(geo.make_object(name, bm, wood, base, collection=coll))
    else:
        raise ToolError("BAD_ARGUMENT", "unknown kind %r" % kind)
    lo, _hi = core.world_bbox(made)
    for o in made:
        o.location.z += base.z - lo.z
    core.view_layer().update()
    core.set_active(made[0])
    for o in made[1:]:
        o.parent = made[0]
        o.matrix_parent_inverse = made[0].matrix_world.inverted()
    lo, hi = core.world_bbox(made)
    return {"objects": [o.name for o in made], "kind": kind, "dimensions": rnd(hi - lo), "lowest_z": round(lo.z, 5),
            "note": "Materials are procedural; auto_uv then texture_bake if the model must leave Blender."}


# ------------------------------------------------------------------------------------------------------------ furniture
_CROWNS = {
    # (outward step, height) pairs from the top of the carcass upward, as fractions of the crown height
    "stepped": [(0.0, 0.0), (0.25, 0.0), (0.25, 0.3), (0.5, 0.3), (0.5, 0.65), (0.8, 0.65), (0.8, 1.0), (0.0, 1.0)],
    "cove": [(0.0, 0.0), (0.12, 0.0), (0.12, 0.15)] + [(0.12 + 0.6 * (1 - math.cos(math.pi / 2 * i / 6)), 0.15 + 0.6 * math.sin(math.pi / 2 * i / 6)) for i in range(1, 7)]
            + [(0.85, 0.75), (0.85, 1.0), (0.0, 1.0)],
    "ogee": [(0.0, 0.0), (0.1, 0.0), (0.1, 0.12)] + [(0.1 + 0.35 * (1 - math.cos(math.pi * i / 6)) + 0.0, 0.12 + 0.55 * i / 6 - 0.08 * math.sin(math.pi * i / 6)) for i in range(1, 7)]
            + [(0.8, 0.67), (0.8, 0.8), (0.9, 0.8), (0.9, 1.0), (0.0, 1.0)],
}


def _moulding(bm, w, d, z0, height, depth, profile, mat, back_flush=True):
    """Sweep a profile round the front and both sides of a w x d top (front at -Y), mitred at the corners."""
    pts = [(o * depth, z0 + h * height) for o, h in profile]
    loops = []
    for o, z in pts:
        X = w / 2 + o
        Y = d / 2 + o
        loops.append([(-X, d / 2, z), (-X, -Y, z), (X, -Y, z), (X, d / 2, z)])
    with geo.Track(bm, mat, False) as t:
        rings = [[bm.verts.new(p) for p in lp] for lp in loops]
        for ra, rb in zip(rings, rings[1:] + rings[:1]):
            for j in range(3):
                try:
                    bm.faces.new([ra[j], ra[j + 1], rb[j + 1], rb[j]])
                except ValueError:
                    pass
        for j in (0, 3):
            try:
                bm.faces.new([r[j] for r in rings])
            except ValueError:
                pass
    bmesh.ops.recalc_face_normals(bm, faces=t.faces)
    return t


_BOOK_COLOURS = [(0.55, 0.08, 0.07), (0.08, 0.2, 0.42), (0.12, 0.32, 0.16), (0.62, 0.48, 0.18), (0.28, 0.12, 0.3),
                 (0.82, 0.78, 0.66), (0.1, 0.1, 0.12), (0.7, 0.3, 0.1)]


def _books(bm, rng, x0, x1, z, depth, max_h, y_front, first_mat, density):
    x = x0 + rng.uniform(0, 0.02)
    placed = 0
    while x < x1 - 0.02:
        if rng.random() > density:
            x += rng.uniform(0.04, 0.12)
            continue
        run = rng.randint(3, 9)
        for _ in range(run):
            t = rng.uniform(0.018, 0.045)
            if x + t > x1 - 0.004:
                break
            h = max_h * rng.uniform(0.62, 0.92)
            dd = depth * rng.uniform(0.7, 0.92)
            ci = rng.randrange(len(_BOOK_COLOURS))
            cy = y_front + dd / 2 + rng.uniform(0.0, 0.015)
            geo.rounded_box(bm, (t, dd, h), radius=t * 0.18, edge_radius=0.0, segments=2,
                            m=Matrix.Translation((x + t / 2, cy, z + h / 2)), mat=first_mat + ci)
            geo.rounded_box(bm, (t * 0.82, dd * 1.005, h * 0.96), radius=0, segments=1,
                            m=Matrix.Translation((x + t / 2, cy + 0.0015, z + h / 2)), mat=first_mat + len(_BOOK_COLOURS))
            x += t + rng.uniform(0.0, 0.002)
            placed += 1
        if rng.random() < 0.35 and x < x1 - 0.06:
            # a leaning book closes the run
            t = rng.uniform(0.02, 0.035)
            h = max_h * rng.uniform(0.62, 0.85)
            ang = math.radians(rng.uniform(10, 22))
            ci = rng.randrange(len(_BOOK_COLOURS))
            px = x + math.sin(ang) * h / 2 + t / 2
            geo.rounded_box(bm, (t, depth * 0.8, h), radius=t * 0.18, edge_radius=0.0, segments=2,
                            m=Matrix.Translation((px, y_front + depth * 0.42, z + math.cos(ang) * h / 2 + math.sin(ang) * t / 2)) @ Matrix.Rotation(-ang, 4, "Y"),
                            mat=first_mat + ci)
            x = px + math.sin(ang) * h / 2 + t
            placed += 1
        x += rng.uniform(0.03, 0.1)
    return placed


@tool("create_furniture")
def create_furniture(a):
    kind = a["kind"]
    W, D, Hh = a["size"]
    t = a["board"]
    name = a["name"]
    base = Vector(a["location"])
    coll = geo.kit_collection(name) if a["collection"] else None
    rng = random.Random(a["seed"])
    wood_col = a.get("color") or (0.45, 0.27, 0.13)
    made = []
    plinth = a["plinth_height"] if kind != "table" else 0.0
    crown_h = a["crown_height"] if a["crown"] != "none" and kind != "table" else 0.0
    eb = min(0.003, t * 0.15)
    GRAIN = 0.45

    def board(nm, size, loc, grain="auto", preset="wood", col=None):
        bm = bmesh.new()
        geo.rounded_box(bm, size, radius=eb, edge_radius=eb, segments=2, mat=0)
        ax = "xyz"[list(size).index(max(size))] if grain == "auto" else grain
        mat = geo.material("%s_Wood_%s" % (name, ax.upper()), preset, col or wood_col, GRAIN, axis=ax)
        ob = geo.make_object("%s_%s" % (name, nm), bm, [mat], base + Vector(loc), collection=coll)
        made.append(ob)
        return ob

    if kind == "table":
        top_t = t * 1.4
        board("Top", (W, D, top_t), (0, 0, Hh - top_t / 2))
        leg = a.get("leg_size") or min(W, D) * 0.06
        apron = min(0.1, Hh * 0.13)
        for sx in (-1, 1):
            for sy in (-1, 1):
                bm = bmesh.new()
                lh = Hh - top_t
                prof = [(0, 0), (leg * 0.36, 0), (leg * 0.36, lh * 0.04), (leg * 0.5, lh * 0.75), (leg * 0.5, lh), (0, lh)]
                # a square tapered leg: lathe with 4 sides, turned 45 degrees
                geo.lathe(bm, prof, 4, mat=0, m=Matrix.Rotation(math.pi / 4, 4, "Z"))
                mat = geo.material("%s_Wood_Z" % name, "wood", wood_col, GRAIN, axis="z")
                made.append(geo.soften(geo.make_object("%s_Leg_%s%s" % (name, "L" if sx < 0 else "R", "F" if sy < 0 else "B"), bm, [mat],
                                            base + Vector((sx * (W / 2 - leg * 0.9), sy * (D / 2 - leg * 0.9), 0)), collection=coll),
                                            min(0.002, leg * 0.04)))
        for sy in (-1, 1):
            board("Apron_%s" % ("F" if sy < 0 else "B"), (W - leg * 2.6, t * 0.9, apron), (0, sy * (D / 2 - leg * 0.9), Hh - top_t - apron / 2))
        for sx in (-1, 1):
            board("Apron_%s" % ("L" if sx < 0 else "R"), (t * 0.9, D - leg * 2.6, apron), (sx * (W / 2 - leg * 0.9), 0, Hh - top_t - apron / 2))
    else:
        body_top = Hh - crown_h
        inner_w = W - 2 * t
        # carcass
        # sides and back stop 0.5 mm into the top board: ending flush with its top would put two coplanar faces on each corner (flicker)
        side_h = body_top - t + 0.0005
        board("Side_L", (t, D, side_h), (-W / 2 + t / 2, 0, side_h / 2))
        board("Side_R", (t, D, side_h), (W / 2 - t / 2, 0, side_h / 2))
        board("Back", (inner_w, t * 0.5, side_h - plinth), (0, D / 2 - t * 0.25, plinth + (side_h - plinth) / 2), grain="z")
        board("Top", (W, D, t), (0, 0, body_top - t / 2))
        board("Bottom", (inner_w, D - t * 0.5, t), (0, -t * 0.25, plinth + t / 2))
        if plinth > 0:
            board("Plinth", (W + 0.004, t, plinth), (0, -D / 2 + t / 2 - 0.002, plinth / 2))
            # a small step moulding on the plinth
            bm = bmesh.new()
            _moulding(bm, W, D, plinth - 0.002, min(0.03, plinth * 0.35), min(0.012, t * 0.6), [(0, 0), (0.6, 0), (1.0, 0.4), (1.0, 0.7), (0.4, 1.0), (0, 1.0)], 0)
            made.append(geo.soften(geo.make_object(name + "_PlinthMoulding", bm, [geo.material("%s_Wood_X" % name, "wood", wood_col, GRAIN, axis="x")], base, collection=coll), eb))
        n_sh = a["shelves"]
        clear = body_top - t - plinth - t
        gaps = n_sh + 1 if kind == "bookcase" else n_sh + 1
        pitch = clear / gaps
        shelf_z = [plinth + t + pitch * (i + 1) for i in range(n_sh)]
        for i, z in enumerate(shelf_z):
            board("Shelf_%d" % (i + 1), (inner_w - 0.002, D - t * 0.5 - t * (0.6 if kind == "bookcase" else 0.0), t),
                  (0, -t * 0.25 + (t * 0.3 if kind == "bookcase" else 0.0), z + t / 2))
            if kind == "bookcase":
                board("ShelfLip_%d" % (i + 1), (inner_w - 0.002, t * 0.6, t * 1.6), (0, -D / 2 + t * 0.3, z + t * 0.2))
        if crown_h > 0:
            bm = bmesh.new()
            prof = _CROWNS[a["crown"]]
            _moulding(bm, W, D, body_top, crown_h, a.get("crown_depth") or crown_h * 0.9, prof, 0)
            made.append(geo.soften(geo.make_object(name + "_Crown", bm, [geo.material("%s_Wood_X" % name, "wood", wood_col, GRAIN, axis="x")], base, collection=coll), eb))
            od = (a.get("crown_depth") or crown_h * 0.9) * max(o for o, h in prof if h >= 0.999)
            ct = min(0.012, crown_h * 0.25)
            # 1 mm proud of the moulding on every side and 0.4 mm above it, so no face of the two lies in the same plane
            board("CrownTop", (W + 2 * od + 0.002, D + od + 0.002, ct), (0, -od / 2, Hh - ct / 2 + 0.0006))
        if kind == "bookcase" and a["fill"] == "books":
            bm = bmesh.new()
            levels = [plinth + t] + [z + t for z in shelf_z]
            tops = [z for z in shelf_z] + [body_top - t]
            placed = 0
            for z0, z1 in zip(levels, tops):
                placed += _books(bm, rng, -inner_w / 2 + 0.01, inner_w / 2 - 0.01, z0, D - t * 1.6, z1 - z0 - 0.02, -D / 2 + t * 1.1, 0, a["fill_density"])
            mats = [geo.material("%s_Book%d" % (name, i), "fabric" if i % 3 else "leather", c, 0.3) for i, c in enumerate(_BOOK_COLOURS)]
            mats.append(geo.material(name + "_Pages", "paper", (0.9, 0.86, 0.74), 0.3))
            if bm.verts:
                made.append(geo.soften(geo.make_object(name + "_Books", bm, mats, base, collection=coll), 0.0008))
            else:
                bm.free()
        if kind in ("cupboard", "drawers"):
            fronts = []
            if kind == "cupboard":
                n_d = a["doors"]
                dw = (inner_w - 0.004 * (n_d - 1)) / n_d
                dz0, dz1 = plinth + t * 0.5, body_top - t * 0.5
                for i in range(n_d):
                    x = -inner_w / 2 + dw / 2 + i * (dw + 0.004)
                    fronts.append(("Door_%d" % (i + 1), x, dw, (dz0 + dz1) / 2, dz1 - dz0, 0.85 if i % 2 == 0 else 0.15))
            else:
                n_dr = a["drawers"]
                dz0, dz1 = plinth + t * 0.5, body_top - t * 0.5
                dh = (dz1 - dz0 - 0.004 * (n_dr - 1)) / n_dr
                for i in range(n_dr):
                    z = dz0 + dh / 2 + i * (dh + 0.004)
                    fronts.append(("Drawer_%d" % (i + 1), 0.0, inner_w, z, dh, 0.5))
            for nm, x, fw, z, fh, hu in fronts:
                bm = bmesh.new()
                geo.rounded_box(bm, (fw, t, fh), radius=eb, edge_radius=eb, segments=2, mat=0)
                # raised centre panel: inset the front face and push it out
                front = [f for f in bm.faces if f.normal.y < -0.99 and f.calc_area() > fw * fh * 0.5]
                if front:
                    r = bmesh.ops.inset_region(bm, faces=front, thickness=min(fw, fh) * 0.12, depth=0.0)
                    r2 = bmesh.ops.inset_region(bm, faces=front, thickness=min(fw, fh) * 0.03, depth=-t * 0.25)
                gax = "z" if kind == "cupboard" else "x"
                ob = geo.make_object("%s_%s" % (name, nm), bm, [geo.material("%s_Wood_%s" % (name, gax.upper()), "wood", wood_col, GRAIN, axis=gax)],
                                     base + Vector((x, -D / 2 - t / 2, z)), collection=coll)
                made.append(ob)
                kr = min(0.018, fh * 0.06, fw * 0.06)
                hx = (hu - 0.5) * fw * 0.8
                run_tool("create_knob", {"name": "%s_%s_Knob" % (name, nm), "style": "button", "radius": kr, "height": kr * 1.6, "on": ob.name,
                                         "side": "front", "at": [hu if kind == "cupboard" else 0.5, 0.5], "preset": a["handle_preset"], "parent": True})
                made.append(bpy.data.objects["%s_%s_Knob" % (name, nm)])
    lo, hi = core.world_bbox(made)
    lead = made[0]
    core.set_active(lead)
    return {"objects": [o.name for o in made], "kind": kind, "dimensions": rnd(hi - lo), "lowest_z": round(lo.z, 5),
            "collection": coll.name if coll else None,
            "note": "Each board is its own object with its grain along its length."}
