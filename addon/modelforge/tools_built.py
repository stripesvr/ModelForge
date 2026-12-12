"""0.9.0 tools (built): a building made with a facade grammar (real recessed windows, plinth, cornice, bays, variation),
and hanging cables, ropes and chains of lights (catenaries through two ends, swept tubes).

A building is four joined meshes in a collection named after it: the walls (with the window reveals and glass),
trim (sills, frames, bands, cornice, balconies), the roof, and details (shutters, AC units, awnings, clutter).
"""
import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import checkpoints, core, geo
from .core import ToolError, rnd, tool

UP = Vector((0.0, 0.0, 1.0))

STYLES = {
    "house": dict(floors=2, width=9.0, depth=8.0, fl=3.2, roof="gable", wall="plaster", wall_rgb=(0.86, 0.81, 0.69),
                  plinth=0.45, pier=0.6, bay=3.0, frames=(0.9, 0.9, 0.87), door=(0.27, 0.14, 0.08),
                  roof_rgb=(0.42, 0.18, 0.12), shutter=(0.1, 0.24, 0.19), awning=(0.1, 0.3, 0.2), sign=(0.1, 0.2, 0.3),
                  balconies=False),
    "apartment": dict(floors=5, width=14.0, depth=12.0, fl=3.2, roof="flat", wall="brick", wall_rgb=(0.6, 0.27, 0.18),
                      plinth=0.6, pier=0.7, bay=3.0, frames=(0.86, 0.86, 0.84), door=(0.18, 0.18, 0.2),
                      roof_rgb=(0.12, 0.12, 0.13), shutter=(0.16, 0.18, 0.2), awning=(0.3, 0.3, 0.3),
                      sign=(0.3, 0.3, 0.3), balconies=True),
    "shop": dict(floors=2, width=10.0, depth=9.0, fl=3.2, roof="flat", wall="plaster", wall_rgb=(0.78, 0.76, 0.72),
                 plinth=0.5, pier=0.6, bay=3.0, frames=(0.08, 0.08, 0.09), door=(0.1, 0.1, 0.11),
                 roof_rgb=(0.1, 0.1, 0.11), shutter=(0.2, 0.2, 0.22), awning=(0.1, 0.3, 0.2), sign=(0.55, 0.1, 0.08),
                 balconies=False),
    "tower": dict(floors=14, width=18.0, depth=18.0, fl=3.2, roof="flat", wall="plaster", wall_rgb=(0.66, 0.68, 0.7),
                  plinth=0.8, pier=0.8, bay=3.4, frames=(0.12, 0.12, 0.13), door=(0.1, 0.1, 0.11),
                  roof_rgb=(0.1, 0.1, 0.11), shutter=(0.2, 0.2, 0.22), awning=(0.3, 0.3, 0.3), sign=(0.3, 0.3, 0.3),
                  balconies=True),
    "warehouse": dict(floors=1, width=24.0, depth=30.0, fl=6.0, roof="flat", wall="concrete", wall_rgb=(0.6, 0.6, 0.58),
                      plinth=0.4, pier=1.0, bay=3.2, frames=(0.3, 0.31, 0.33), door=(0.35, 0.36, 0.38),
                      roof_rgb=(0.3, 0.31, 0.33), shutter=(0.2, 0.2, 0.2), awning=(0.3, 0.3, 0.3),
                      sign=(0.3, 0.3, 0.3), balconies=False),
}

CABLE_MATS = {
    "cable": dict(rgb=(0.03, 0.03, 0.035), rough=0.55),
    "rope": dict(rgb=(0.5, 0.38, 0.22), rough=0.85, var=0.08, noise=True, bump=0.1),
    "wire": dict(rgb=(0.05, 0.05, 0.055), rough=0.5),
    "bulb": dict(rgb=(1.0, 0.92, 0.75), rough=0.3, emit=((1.0, 0.82, 0.5), 8.0)),
}


# ------------------------------------------------------------------------------------------------------------ materials
def _sock(node, name, value):
    if name in node.inputs:
        node.inputs[name].default_value = value


def _make_material(name, spec):
    """A Principled material, reused by name if it exists. Textured kinds get noise-driven roughness and a bump."""
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    checkpoints.note_new("materials", mat.name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    rgb = [float(c) for c in spec["rgb"]][:3]
    lin = core.to_linear(rgb + [1.0])
    mat.diffuse_color = lin
    glass = spec.get("glass", False)
    coords = nodes.new("ShaderNodeTexCoord")
    bsdf.inputs["Base Color"].default_value = lin
    rough = spec["rough"]
    var = spec.get("var", 0.0)
    if spec.get("noise") and not glass:
        nz = nodes.new("ShaderNodeTexNoise")
        _sock(nz, "Scale", 8.0)
        _sock(nz, "Detail", 6.0)
        links.new(coords.outputs["Object"], nz.inputs["Vector"])
        if var > 0:
            ramp = nodes.new("ShaderNodeValToRGB")
            e = ramp.color_ramp.elements
            lo, hi = max(0.02, rough - var), min(1.0, rough + var)
            e[0].position, e[0].color = 0.3, (lo, lo, lo, 1.0)
            e[1].position, e[1].color = 0.7, (hi, hi, hi, 1.0)
            links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
            links.new(ramp.outputs["Color"], bsdf.inputs["Roughness"])
        else:
            bsdf.inputs["Roughness"].default_value = rough
        if spec.get("bump"):
            bp = nodes.new("ShaderNodeBump")
            _sock(bp, "Strength", spec["bump"])
            links.new(nz.outputs["Fac"], bp.inputs["Height"])
            links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        bsdf.inputs["Roughness"].default_value = rough
    _sock(bsdf, "Metallic", spec.get("metal", 0.0))
    if glass:
        _sock(bsdf, "IOR", 1.5)
    if spec.get("emit"):
        ec, es = spec["emit"]
        _sock(bsdf, "Emission Color", core.to_linear(list(ec)[:3] + [1.0]))
        _sock(bsdf, "Emission Strength", float(es))
    return mat


class _Part:
    """One mesh being built, with its material slots in the order they were first used."""

    def __init__(self):
        self.bm = bmesh.new()
        self.keys = []

    def idx(self, key):
        if key not in self.keys:
            self.keys.append(key)
        return self.keys.index(key)

    def face(self, verts, key):
        try:
            f = self.bm.faces.new(verts)
        except ValueError:
            return None
        f.material_index = self.idx(key)
        return f

    def quad(self, pts, key):
        return self.face([self.bm.verts.new(Vector(p)) for p in pts], key)

    def box(self, lo, hi, key):
        lo, hi = Vector(lo), Vector(hi)
        c = (lo + hi) * 0.5
        e = hi - lo
        mi = self.idx(key)
        r = bmesh.ops.create_cube(self.bm, size=1.0)
        for v in r["verts"]:
            v.co = Vector((c.x + v.co.x * e.x, c.y + v.co.y * e.y, c.z + v.co.z * e.z))
        _tag(r["verts"], mi, False)

    def cylinder(self, center, radius, depth, key, segments=14):
        mi = self.idx(key)
        r = bmesh.ops.create_cone(self.bm, cap_ends=True, cap_tris=False, segments=segments, radius1=radius,
                                  radius2=radius, depth=depth, matrix=Matrix.Translation(Vector(center)))
        _tag(r["verts"], mi, True)


def _tag(verts, mi, smooth):
    """Material index and shading for every face that uses one of these (new) vertices."""
    seen = set()
    for v in verts:
        for f in v.link_faces:
            if f not in seen:
                seen.add(f)
                f.material_index = mi
                f.smooth = smooth


def _palette(cfg, wall_rgb):
    kind = cfg["wall"]
    if kind == "brick":
        plinth, trim = (0.32, 0.31, 0.3), (0.8, 0.78, 0.74)
    elif kind == "concrete":
        plinth, trim = tuple(c * 0.75 for c in wall_rgb), (0.78, 0.78, 0.76)
    else:
        plinth, trim = tuple(c * 0.6 for c in wall_rgb), tuple(min(1.0, c * 1.08 + 0.03) for c in wall_rgb)
    return {
        "wall": dict(rgb=wall_rgb, rough=0.88, var=0.06, noise=True, bump=0.25 if kind == "brick" else 0.04, kind=kind),
        "plinth": dict(rgb=plinth, rough=0.9, var=0.05, noise=True, bump=0.04),
        "trim": dict(rgb=trim, rough=0.6),
        "frame": dict(rgb=cfg["frames"], rough=0.45),
        "glass": dict(rgb=(0.05, 0.07, 0.09), rough=0.04, glass=True),
        "glass_lit": dict(rgb=(0.12, 0.09, 0.05), rough=0.04, glass=True, emit=((1.0, 0.72, 0.38), 2.5)),
        "glass_dark": dict(rgb=(0.012, 0.015, 0.02), rough=0.04, glass=True),
        "door": dict(rgb=cfg["door"], rough=0.5),
        "roller": dict(rgb=(0.38, 0.39, 0.41), rough=0.45, metal=0.6),
        "roof": dict(rgb=cfg["roof_rgb"], rough=0.85, var=0.06, noise=True, bump=0.05),
        "metal": dict(rgb=(0.6, 0.6, 0.62), rough=0.35, metal=0.8),
        "shutter": dict(rgb=cfg["shutter"], rough=0.6),
        "awning": dict(rgb=cfg["awning"], rough=0.8),
        "sign": dict(rgb=cfg["sign"], rough=0.5),
    }


# ------------------------------------------------------------------------------------------------------------ facades
def _sides(w, d):
    """Each facade: (origin, u direction as seen when facing it, outward normal, length). P = origin + u*U + z*up + n*N."""
    return {
        "front": (Vector((-w / 2, -d / 2, 0.0)), Vector((1.0, 0.0, 0.0)), Vector((0.0, -1.0, 0.0)), w),
        "back": (Vector((w / 2, d / 2, 0.0)), Vector((-1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0)), w),
        "left": (Vector((-w / 2, d / 2, 0.0)), Vector((0.0, -1.0, 0.0)), Vector((-1.0, 0.0, 0.0)), d),
        "right": (Vector((w / 2, -d / 2, 0.0)), Vector((0.0, 1.0, 0.0)), Vector((1.0, 0.0, 0.0)), d),
    }


def _at(fc, u, v, n=0.0):
    o, uu, nn, _ = fc
    return o + uu * u + UP * v + nn * n


def _fbox(fc, u0, u1, v0, v1, n0, n1):
    """Axis-aligned box in world space from facade coordinates (u, height v, out-distance n)."""
    pts = [_at(fc, u, v, n) for u in (u0, u1) for v in (v0, v1) for n in (n0, n1)]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def _runs(lo, hi, skips):
    """[lo, hi] with the skipped intervals removed."""
    runs = [(lo, hi)]
    for s0, s1 in sorted(skips):
        nxt = []
        for a0, a1 in runs:
            if s1 <= a0 or s0 >= a1:
                nxt.append((a0, a1))
                continue
            if s0 > a0:
                nxt.append((a0, s0))
            if s1 < a1:
                nxt.append((s1, a1))
        runs = nxt
    return [r for r in runs if r[1] - r[0] > 0.05]


def _bay_count(avail, target):
    """Bays along a facade so each is 2.4 to 3.6 m wide when the length allows, near the target width."""
    lo = max(1, math.ceil(avail / 3.6))
    hi = max(lo, math.floor(avail / 2.4))
    return min(hi, max(lo, round(avail / target)))


def _window_trim(trim, fc, o):
    """Sill that sticks out, a small head moulding, and a frame set back in the reveal (mullions for wide openings)."""
    u0, u1, v0, v1, dg = o["u0"], o["u1"], o["v0"], o["v1"], o["depth"]
    trim.box(*_fbox(fc, u0 - 0.05, u1 + 0.05, v0 - 0.06, v0, -0.01, 0.05), "trim")
    trim.box(*_fbox(fc, u0 - 0.04, u1 + 0.04, v1, v1 + 0.06, -0.01, 0.03), "trim")
    fw = 0.05
    n0, n1 = -dg + 0.005, -dg + 0.05
    panels = max(1, math.ceil((u1 - u0) / 1.3))
    bars = [(u0, u1, v1 - fw, v1), (u0, u1, v0, v0 + fw), (u0, u0 + fw, v0, v1), (u1 - fw, u1, v0, v1)]
    for k in range(1, panels):
        uc = u0 + (u1 - u0) * k / panels
        bars.append((uc - fw / 2, uc + fw / 2, v0, v1))
    for a0, a1, b0, b1 in bars:
        trim.box(*_fbox(fc, a0, a1, b0, b1, n0, n1), "frame")


def _shutters(details, fc, o, rng):
    sw = (o["u1"] - o["u0"]) * 0.42
    opened = rng.random() < 0.5
    n1 = 0.09 if opened else 0.03
    shift = 0.08 if opened else 0.0
    details.box(*_fbox(fc, o["u0"] - sw - 0.01 - shift, o["u0"] - 0.01 - shift, o["v0"], o["v1"], -0.01, n1), "shutter")
    details.box(*_fbox(fc, o["u1"] + 0.01 + shift, o["u1"] + sw + 0.01 + shift, o["v0"], o["v1"], -0.01, n1), "shutter")


def _ac_unit(details, fc, o):
    uc = (o["u0"] + o["u1"]) / 2
    details.box(*_fbox(fc, uc - 0.32, uc + 0.32, o["v0"] - 0.6, o["v0"] - 0.25, -0.01, 0.4), "metal")


def _balcony(details, trim, fc, o):
    v = o["v0"]
    u0, u1 = o["u0"] - 0.25, o["u1"] + 0.25
    trim.box(*_fbox(fc, u0, u1, v - 0.32, v - 0.17, -0.01, 0.9), "trim")
    details.box(*_fbox(fc, u0, u1, v - 0.12, v - 0.08, 0.84, 0.9), "metal")
    details.box(*_fbox(fc, u0, u1, v + 0.5, v + 0.55, 0.84, 0.9), "metal")
    for uu in (u0, u1 - 0.05):
        details.box(*_fbox(fc, uu, uu + 0.05, v - 0.12, v + 0.55, 0.0, 0.9), "metal")


def _facade(name, fc, P, parts, rng, stats):
    """Plan the openings of one facade (windows, doors, shop displays), add their trim and details, and return them."""
    _o, _u, _n, L = fc
    cfg, style = P["cfg"], P["style"]
    fh, fl, floors = P["fh"], P["fl"], P["floors"]
    pier = cfg["pier"]
    avail = max(1.0, L - 2 * pier)
    nb = _bay_count(avail, cfg["bay"])
    bw = avail / nb
    centers = [pier + bw * (i + 0.5) for i in range(nb)]
    ww = min(max(bw * 0.42, 0.9), 1.4, bw - 0.8)
    trim, details = parts["trim"], parts["details"]

    doors = []
    if name == "front":
        if style == "warehouse":
            doors.append(dict(u0=L / 2 - 2.2, u1=L / 2 + 2.2, v0=0.0, v1=4.2, depth=0.1, glass="roller", kind="door"))
        elif style == "shop":
            doors.append(dict(u0=pier, u1=pier + 1.0, v0=0.0, v1=2.4, depth=0.1, glass="door", kind="door"))
        else:
            doors.append(dict(u0=L / 2 - 0.5, u1=L / 2 + 0.5, v0=0.0, v1=2.3, depth=0.1, glass="door", kind="door"))

    if style == "warehouse":
        rows = [(0, 5.0, 1.2)]
    else:
        rows = [(f, (0.0 if f == 0 else fh + (f - 1) * fl) + 0.9, P["wh"]) for f in range(floors)]
    ops = []
    for f, sill, hgt in rows:
        if name == "front" and style == "shop" and f == 0:
            continue
        for uc in centers:
            u0, u1 = uc - ww / 2, uc + ww / 2
            if any(d["u0"] - 0.35 < u1 and u0 < d["u1"] + 0.35 and sill < d["v1"] + 0.4 for d in doors):
                continue
            ops.append(dict(u0=u0, u1=u1, v0=sill, v1=sill + hgt, depth=rng.uniform(0.13, 0.2), glass="glass",
                            kind="window", f=f))

    displays = []
    if name == "front" and style == "shop":
        d0, d1 = pier + 1.3, L - pier
        if d1 - d0 > 1.0:
            displays.append(dict(u0=d0, u1=d1, v0=0.6, v1=fh - 1.5, depth=0.12, glass="glass", kind="display", f=0))

    altered = 0
    for o in ops:
        if rng.random() >= P["variation"]:
            continue
        choices = ["lit", "dark"] if style == "warehouse" else ["shutters", "ac", "lit", "dark"]
        if cfg["balconies"] and o["f"] > 0:
            choices.append("balcony")
        pick = rng.choice(choices)
        altered += 1
        if pick == "lit":
            o["glass"] = "glass_lit"
        elif pick == "dark":
            o["glass"] = "glass_dark"
        elif pick == "shutters":
            _shutters(details, fc, o, rng)
        elif pick == "ac":
            _ac_unit(details, fc, o)
        else:
            _balcony(details, trim, fc, o)
    stats["windows"] += len(ops)
    stats["altered"] += altered

    for o in ops + displays:
        _window_trim(trim, fc, o)

    if name == "front" and style in ("house", "apartment", "tower"):
        uc = (doors[0]["u0"] + doors[0]["u1"]) / 2
        trim.box(*_fbox(fc, uc - 0.7, uc + 0.7, 2.5, 2.58, -0.01, 0.6), "trim")
    if name == "front" and style == "shop":
        vt = fh - 0.6
        u0, u1 = pier + 0.3, L - pier - 0.3
        details.quad([_at(fc, u0, vt), _at(fc, u1, vt), _at(fc, u1, vt - 0.45, 0.65), _at(fc, u0, vt - 0.45, 0.65)], "awning")
        details.box(*_fbox(fc, pier, L - pier, fh - 0.6, fh - 0.1, -0.01, 0.12), "sign")

    for k in range(floors - 1):
        zf = fh + k * fl
        trim.box(*_fbox(fc, 0.0, L, zf - 0.05, zf + 0.05, -0.01, 0.035), "trim")
    # the plinth ledge stops at the doors, which go down to the ground
    skips = [(d["u0"] - 0.06, d["u1"] + 0.06) for d in doors]
    for u0, u1 in _runs(0.0, L, skips):
        trim.box(*_fbox(fc, u0, u1, P["ph"] - 0.02, P["ph"] + 0.05, -0.01, 0.03), "trim")
    return ops + displays + doors


def _walls(part, fc, P, ops):
    """The wall skin of one facade: a grid of quads with the openings cut out, each opening lined by its reveal
    (inset by its depth) and closed by its glass or door at the back of the reveal."""
    _o, _u, _n, L = fc
    U = sorted({0.0, L} | {o[k] for o in ops for k in ("u0", "u1")})
    V = {0.0, P["ph"], P["H"]} | {P["fh"] + k * P["fl"] for k in range(P["floors"])}
    V |= {o[k] for o in ops for k in ("v0", "v1")}
    V = sorted(v for v in V if 0.0 <= v <= P["H"] + 1e-9)
    gv = {}

    def vert(i, j):
        if (i, j) not in gv:
            gv[(i, j)] = part.bm.verts.new(_at(fc, U[i], V[j]))
        return gv[(i, j)]

    for i in range(len(U) - 1):
        for j in range(len(V) - 1):
            uc, vc = (U[i] + U[i + 1]) / 2, (V[j] + V[j + 1]) / 2
            if any(o["u0"] < uc < o["u1"] and o["v0"] < vc < o["v1"] for o in ops):
                continue
            part.face([vert(i, j), vert(i + 1, j), vert(i + 1, j + 1), vert(i, j + 1)],
                      "plinth" if vc < P["ph"] else "wall")
    ui = {u: i for i, u in enumerate(U)}
    vi = {v: j for j, v in enumerate(V)}
    for o in ops:
        i0, i1, j0, j1 = ui[o["u0"]], ui[o["u1"]], vi[o["v0"]], vi[o["v1"]]
        outer = [vert(i0, j0), vert(i1, j0), vert(i1, j1), vert(i0, j1)]
        corners = [(o["u0"], o["v0"]), (o["u1"], o["v0"]), (o["u1"], o["v1"]), (o["u0"], o["v1"])]
        inner = [part.bm.verts.new(_at(fc, u, v, -o["depth"])) for u, v in corners]
        for k in range(4):
            part.face([outer[k], outer[(k + 1) % 4], inner[(k + 1) % 4], inner[k]], "wall")
        part.face(inner, o["glass"])


def _flat_facade(fc, L, H, parapet_h, parts):
    """Cornice band under the top, a parapet with a coping cap."""
    parts["trim"].box(*_fbox(fc, -0.2, L + 0.2, H - 0.5, H, -0.01, 0.2), "trim")
    parts["walls"].box(*_fbox(fc, 0.0, L, H, H + parapet_h, -0.22, 0.0), "wall")
    parts["trim"].box(*_fbox(fc, -0.02, L + 0.02, H + parapet_h, H + parapet_h + 0.06, -0.25, 0.04), "trim")


def _flat_roof(W, D, H, style, parts, rng):
    """Roof deck and rooftop clutter: AC boxes, a stair housing, and a water tank on legs for towers."""
    walls, details = parts["walls"], parts["details"]
    parts["roof"].box(Vector((-W / 2 + 0.22, -D / 2 + 0.22, H - 0.2)), Vector((W / 2 - 0.22, D / 2 - 0.22, H)), "roof")
    if style not in ("apartment", "tower"):
        return
    for _ in range(2 if style == "apartment" else 3):
        x = rng.uniform(-W / 2 + 1.5, W / 2 - 1.5)
        y = rng.uniform(-D / 2 + 1.5, D / 2 - 1.5)
        details.box(Vector((x - 0.5, y - 0.4, H)), Vector((x + 0.5, y + 0.4, H + 0.7)), "metal")
    sx, sy = W / 2 - 2.4 + rng.uniform(-0.3, 0.3), -D / 2 + 2.4 + rng.uniform(-0.3, 0.3)
    walls.box(Vector((sx - 1.2, sy - 1.0, H)), Vector((sx + 1.2, sy + 1.0, H + 2.6)), "wall")
    if style == "tower":
        tx, ty = rng.uniform(-W / 4, W / 4), rng.uniform(-D / 4, D / 4)
        for lx in (-0.8, 0.8):
            for ly in (-0.8, 0.8):
                details.box(Vector((tx + lx - 0.06, ty + ly - 0.06, H)), Vector((tx + lx + 0.06, ty + ly + 0.06, H + 1.0)), "metal")
        details.cylinder((tx, ty, H + 1.8), 1.1, 1.6, "metal")


def _pitched_roof(kind, W, D, H, o, parts):
    """Gable (ridge along the width, triangles on the side walls) or hip roof with an overhang all round."""
    roof, walls, trim = parts["roof"], parts["walls"], parts["trim"]
    pitch = math.radians(35.0 if kind == "gable" else 30.0)
    if kind == "gable":
        Dh = D / 2 + o
        rh = Dh * math.tan(pitch)
        r0, r1 = Vector((-W / 2, 0.0, H + rh)), Vector((W / 2, 0.0, H + rh))
        roof.quad([Vector((-W / 2, -Dh, H)), Vector((W / 2, -Dh, H)), r1, r0], "roof")
        roof.quad([Vector((-W / 2, Dh, H)), Vector((W / 2, Dh, H)), r1, r0], "roof")
        for sx in (-W / 2, W / 2):
            walls.quad([Vector((sx, -Dh, H)), Vector((sx, Dh, H)), Vector((sx, 0.0, H + rh))], "wall")
        for sy in (-Dh, Dh):
            trim.box(Vector((-W / 2, sy - 0.03, H - 0.24)), Vector((W / 2, sy + 0.03, H)), "trim")
        xc, yc = W / 4, D / 4
        roof_y = H + rh * (1 - abs(yc) / Dh)
        walls.box(Vector((xc - 0.3, yc - 0.3, H - 0.5)), Vector((xc + 0.3, yc + 0.3, roof_y + 0.9)), "wall")
        return
    Wo, Do = W + 2 * o, D + 2 * o
    rh = (Do / 2) * math.tan(pitch)
    rl = max(0.0, Wo - Do)
    A, B = Vector((-Wo / 2, -Do / 2, H)), Vector((Wo / 2, -Do / 2, H))
    C, Dd = Vector((Wo / 2, Do / 2, H)), Vector((-Wo / 2, Do / 2, H))
    if rl > 0.05:
        R0, R1 = Vector((-rl / 2, 0.0, H + rh)), Vector((rl / 2, 0.0, H + rh))
        roof.quad([A, B, R1, R0], "roof")
        roof.quad([B, C, R1], "roof")
        roof.quad([C, Dd, R0, R1], "roof")
        roof.quad([Dd, A, R0], "roof")
    else:
        R = Vector((0.0, 0.0, H + rh))
        for p, q in ((A, B), (B, C), (C, Dd), (Dd, A)):
            roof.quad([p, q, R], "roof")
    for sy in (-Do / 2, Do / 2):
        trim.box(Vector((-Wo / 2, sy - 0.03, H - 0.24)), Vector((Wo / 2, sy + 0.03, H)), "trim")
    for sx in (-Wo / 2, Wo / 2):
        trim.box(Vector((sx - 0.03, -Do / 2, H - 0.24)), Vector((sx + 0.03, Do / 2, H)), "trim")


# ------------------------------------------------------------------------------------------------------------ building
@tool("create_building")
def create_building(a):
    style = a["style"]
    cfg = STYLES[style]
    floors = int(a.get("floors") or cfg["floors"])
    if floors < 1:
        raise ToolError("BAD_ARGUMENT", "floors must be at least 1")
    W = float(a.get("width") or cfg["width"])
    D = float(a.get("depth") or cfg["depth"])
    fl = float(a.get("floor_height") or cfg["fl"])
    fh = fl * 1.25
    H = fh + (floors - 1) * fl
    roof = a.get("roof") or cfg["roof"]
    parapet_h = 0.5 if style == "warehouse" else 0.9
    rng = random.Random(int(a["seed"]) * 1000003 + 17)
    overhang = rng.uniform(0.3, 0.5)
    o = overhang if roof != "flat" else 0.0
    wh = rng.uniform(1.4, 1.6)
    wall_rgb = tuple(float(c) for c in a["wall_color"]) if a.get("wall_color") else tuple(cfg["wall_rgb"])
    P = dict(style=style, cfg=cfg, floors=floors, fh=fh, fl=fl, H=H, ph=cfg["plinth"], wh=wh,
             variation=float(a["variation"]))
    parts = {k: _Part() for k in ("walls", "trim", "roof", "details")}
    stats = dict(windows=0, altered=0)
    for name, fc in _sides(W, D).items():
        ops = _facade(name, fc, P, parts, rng, stats)
        _walls(parts["walls"], fc, P, ops)
        if roof == "flat":
            _flat_facade(fc, fc[3], H, parapet_h, parts)
    if roof == "flat":
        _flat_roof(W, D, H, style, parts, rng)
    else:
        _pitched_roof(roof, W, D, H, o, parts)

    base = Vector(a["location"])
    coll = geo.kit_collection(a["name"])
    palette = _palette(cfg, wall_rgb)
    mat_cache = {}

    def mat_of(key):
        if key not in mat_cache:
            mat_cache[key] = _make_material("%s_%s" % (a["name"], key), palette[key])
        return mat_cache[key]

    objs = []
    for suffix, pk in (("", "walls"), ("_Trim", "trim"), ("_Roof", "roof"), ("_Details", "details")):
        part = parts[pk]
        if not part.bm.faces:
            part.bm.free()
            continue
        mats = [mat_of(k) for k in part.keys] if a["material"] else []
        objs.append(geo.make_object(a["name"] + suffix, part.bm, mats, location=tuple(base), collection=coll))
    lo = [math.inf] * 3
    hi = [-math.inf] * 3
    tris = 0
    faces = 0
    for ob in objs:
        for c in ob.bound_box:
            w = ob.matrix_world @ Vector(c)
            for k in range(3):
                lo[k] = min(lo[k], w[k])
                hi[k] = max(hi[k], w[k])
        faces += len(ob.data.polygons)
        tris += sum(len(p.vertices) - 2 for p in ob.data.polygons)
    names = [ob.name for ob in objs]
    return {
        "object": names[0],
        "objects": names,
        "collection": coll.name,
        "style": style,
        "floors": floors,
        "roof": roof,
        "dimensions": rnd([hi[k] - lo[k] for k in range(3)], 3),
        "height": rnd(hi[2], 3),
        "windows": stats["windows"],
        "altered_windows": stats["altered"],
        "faces": faces,
        "triangles": tris,
        "note": "Walls, trim, roof and details are separate meshes; window reveals are real depth and the glass sits at the back of each reveal.",
    }


# ------------------------------------------------------------------------------------------------------------ cables
def _smooth01(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def _catenary_scale(Ls, X):
    """a with 2a sinh(X / 2a) = Ls, for a span X shorter than the stretched length Ls (bisection in log space)."""
    lo, hi = X * 1e-4, X * 1e6
    for _ in range(200):
        mid = math.sqrt(lo * hi)
        x = X / (2.0 * mid)
        g = 2.0 * mid * math.sinh(x) - Ls if x < 300.0 else 1.0
        if g > 0:
            lo = mid
        else:
            hi = mid
    return math.sqrt(lo * hi)


def _curve(X, dh, L, t):
    """Height of the catenary above the start at t (0 to 1 along the horizontal span X), for a cable of length L whose
    far end is dh higher. Uses the sum-to-product form so flat cables (large a) stay accurate."""
    Ls = math.sqrt(max(L * L - dh * dh, 1e-12))
    a = _catenary_scale(Ls, X)
    k = X / a
    pa = math.asinh(dh / Ls) - k / 2.0
    return 2.0 * a * np.sinh(pa + t * k / 2.0) * np.sinh(t * k / 2.0)


def _max_sag(X, dh, L):
    t = np.linspace(0.0, 1.0, 401)
    return float(np.max(t * dh - _curve(X, dh, L, t)))


def _length_for_sag(X, dh, f):
    c = math.hypot(X, dh)
    lo = c * (1.0 + 1e-9)
    hi = c + max(2.0 * f, 1e-3)
    while _max_sag(X, dh, hi) < f:
        hi = c + (hi - c) * 2.0
        if hi - c > 1e7:
            raise ToolError("BAD_ARGUMENT", "A sag of %.2f m is not reachable with these ends" % f)
    for _ in range(80):
        mid = (lo + hi) / 2.0
        if _max_sag(X, dh, mid) < f:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def _anchor(a, key, obj_key):
    if a.get(obj_key):
        o = core.get_obj(a, key=obj_key)
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        if o.type == "MESH":
            cx = sum(p.x for p in pts) / 8.0
            cy = sum(p.y for p in pts) / 8.0
            return Vector((cx, cy, max(p.z for p in pts)))
        return o.matrix_world.translation.copy()
    v = a.get(key)
    if v is None:
        raise ToolError("MISSING_ARGUMENT", "create_cable needs %r or %r" % (key, obj_key),
                        hint="Give the two ends as start and end, or the names of the two objects to hang between.")
    return Vector(v)


def _cable_curve(A, hu, pp, X, dh, L, t, sway_amp):
    Y = _curve(X, dh, L, t)
    base = np.array(tuple(A))
    sway = sway_amp * np.sin(np.pi * t)
    return (base[None, :] + np.outer(t * X, np.array(tuple(hu))) + np.outer(sway, np.array(tuple(pp)))
            + np.outer(Y, np.array(tuple(UP))))


def _polyline(P):
    return float(np.sum(np.linalg.norm(np.diff(P, axis=0), axis=1)))


def _vecs(P):
    return [Vector(tuple(p)) for p in P]


@tool("create_cable")
def create_cable(a):
    name = a["name"]
    A = _anchor(a, "start", "start_object")
    B = _anchor(a, "end", "end_object")
    d = B - A
    X = math.hypot(d.x, d.y)
    dh = d.z
    c = d.length
    if X < 1e-3:
        raise ToolError("BAD_ARGUMENT", "The two ends are directly above each other",
                        hint="Move one end sideways: a cable needs a horizontal span.")
    hu = Vector((d.x, d.y, 0.0)) / X
    pp = Vector((-hu.y, hu.x, 0.0))
    rad = float(a["radius"])
    count = int(a["count"])
    seg = int(a["segments"])
    kind = a["kind"]
    spacing = float(a["spacing"])
    rng = random.Random(int(a["seed"]) * 7919 + 5)
    if a.get("sag") is not None:
        sag_main = float(a["sag"])
        if sag_main <= 0:
            raise ToolError("BAD_ARGUMENT", "sag must be more than 0")
        L_main = _length_for_sag(X, dh, sag_main)
    else:
        L_main = float(a.get("length") or c * 1.03)
        if L_main <= c * 1.0001:
            raise ToolError("TOO_SHORT", "length %.3f m is not longer than the %.3f m between the ends" % (L_main, c),
                            hint="Give a length a little longer than the distance, or a sag instead.")
        sag_main = _max_sag(X, dh, L_main)

    coll = geo.kit_collection(name)
    mat_cache = {}

    def mat_of(key):
        if key not in mat_cache:
            mat_cache[key] = _make_material("%s_%s" % (name, key), CABLE_MATS[key])
        return mat_cache[key]

    names, lengths, sags, pts_all = [], [], [], []
    tris = faces = 0
    for i in range(count):
        factor = rng.uniform(0.9, 1.1) if count > 1 else 1.0
        sway_amp = rng.uniform(-0.01, 0.01) * X
        L_i = _length_for_sag(X, dh, sag_main * factor) if (count > 1 and sag_main > 1e-4) else L_main
        A_i = A + pp * ((i - (count - 1) / 2.0) * spacing)
        t = np.linspace(0.0, 1.0, seg + 1)
        P = _cable_curve(A_i, hu, pp, X, dh, L_i, t, sway_amp)
        taper = rad * (0.8 + 0.2 * _smooth01(np.minimum(t, 1.0 - t) / 0.04))
        bm = bmesh.new()
        if kind == "rope":
            keys = ["rope"]
            td = np.linspace(0.0, 1.0, int(min(1200, max(seg + 1, L_i / (rad * 1.2)))))
            Pd = _cable_curve(A_i, hu, pp, X, dh, L_i, td, sway_amp)
            lay = max(0.08, 12.0 * rad)
            fr = geo.frames_along(_vecs(Pd))
            Na = np.array([tuple(f[1]) for f in fr])
            Ba = np.array([tuple(f[2]) for f in fr])
            cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(Pd, axis=0), axis=1))])
            theta = 2.0 * np.pi * cum / lay
            for j in range(3):
                ph = 2.0 * np.pi * j / 3.0
                off = rad * 0.5 * (np.cos(theta + ph)[:, None] * Na + np.sin(theta + ph)[:, None] * Ba)
                geo.tube(bm, _vecs(Pd + off), rad * 0.55, seg=6, mat=0)
            P = Pd
        elif kind == "chain_lights":
            keys = ["wire", "bulb"]
            geo.tube(bm, _vecs(P), rad * 0.8, seg=6, mat=0, radii=list(taper * 0.8))
            td = np.linspace(0.0, 1.0, 400)
            Pd = _cable_curve(A_i, hu, pp, X, dh, L_i, td, sway_amp)
            cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(Pd, axis=0), axis=1))])
            nb = max(4, int(round(L_i / 0.35)))
            targets = (np.arange(nb) + 0.5) / nb * cum[-1]
            bulbs = np.stack([np.interp(targets, cum, Pd[:, k]) for k in range(3)], axis=1)
            br = max(0.04, rad * 2.5)
            for bp in bulbs:
                r = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=br,
                                              matrix=Matrix.Translation(Vector(tuple(bp)) - UP * br * 0.7))
                _tag(r["verts"], 1, True)
        else:
            keys = ["cable"]
            geo.tube(bm, _vecs(P), rad, seg=8, mat=0, radii=list(taper))
        mats = [mat_of(k) for k in keys] if a["material"] else []
        obj_name = name if count == 1 else "%s_%02d" % (name, i + 1)
        ob = geo.make_object(obj_name, bm, mats, collection=coll)
        names.append(ob.name)
        faces += len(ob.data.polygons)
        tris += sum(len(p.vertices) - 2 for p in ob.data.polygons)
        lengths.append(_polyline(P))
        sags.append(_max_sag(X, dh, L_i))
        pts_all.append(P)

    allp = np.concatenate(pts_all)
    lo = allp.min(axis=0) - rad
    hi = allp.max(axis=0) + rad
    return {
        "object": names[0],
        "objects": names,
        "collection": coll.name,
        "kind": kind,
        "span": rnd(c, 3),
        "length": rnd(lengths[0], 3),
        "sag": rnd(sags[0], 3),
        "lengths": rnd(lengths, 3),
        "sags": rnd(sags, 3),
        "dimensions": rnd(list(hi - lo), 3),
        "faces": faces,
        "triangles": tris,
        "start": rnd(list(A), 3),
        "end": rnd(list(B), 3),
    }
