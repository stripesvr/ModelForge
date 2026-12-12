"""Nature tools: create_rock (boulders, stones, cliff chunks) and create_terrain (a landscape tile with erosion).

A rock is an icosphere pushed out by layered noise, cut by a few planes so it has flat faces, then set on the ground on
its flattest face. A terrain is a noise heightfield in the style chosen, eroded by talus (thermal) and drainage
(fluvial) passes, so valleys connect and scree forms at the foot of steep faces.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector

from . import checkpoints, core, geo
from .core import ToolError, rnd, tool

# axis proportions and default number of main cuts per rock shape
SHAPES = {
    "boulder": ((1.0, 0.85, 0.72), 3),
    "flat": ((1.0, 0.8, 0.45), 2),
    "tall": ((0.7, 0.7, 1.3), 2),
    "chunk": ((1.0, 0.75, 0.6), 4),
}
TERRAIN_STYLES = ("hills", "mountains", "plateau", "dunes")

_M = (1 << 32) - 1
# orthonormal matrix that rotates the noise domain between octaves (hides lattice alignment)
ROT = np.array([[0.36, 0.48, -0.80], [-0.80, 0.60, 0.00], [0.48, 0.64, 0.60]])
# rotation of the base terrain domain (about 30 degrees about z)
ROT_BASE = np.array([[0.866, -0.5, 0.0], [0.5, 0.866, 0.0], [0.0, 0.0, 1.0]])
# the 8 neighbours of a grid cell: (dy, dx, length in cells)
NEIGH = [(0, 1, 1.0), (0, -1, 1.0), (1, 0, 1.0), (-1, 0, 1.0),
         (1, 1, 2 ** 0.5), (1, -1, 2 ** 0.5), (-1, 1, 2 ** 0.5), (-1, -1, 2 ** 0.5)]


# --------------------------------------------------------------------------- noise (numpy, vectorised)
def _hash(ix, iy, iz, seed):
    """Integer lattice hash to [0, 1)."""
    h = (ix * 374761393 + iy * 668265263 + iz * 1442695041 + (seed + 1) * 1013904223) & _M
    h = ((h ^ (h >> 13)) * 1274126177) & _M
    h = (h ^ (h >> 16)) & _M
    return h / 4294967296.0


def _noise(p, seed, grad=False):
    """Value noise in [-1, 1] at points p (N, 3), quintic blend. With grad=True also the gradient (N, 3)."""
    i0 = np.floor(p).astype(np.int64)
    f = p - i0
    u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0)
    du = 30.0 * f * f * (f - 1.0) ** 2
    val = np.zeros(len(p))
    g = np.zeros((len(p), 3)) if grad else None
    for c in range(8):
        bits = (c & 1, (c >> 1) & 1, (c >> 2) & 1)
        h = _hash(i0[:, 0] + bits[0], i0[:, 1] + bits[1], i0[:, 2] + bits[2], seed) * 2.0 - 1.0
        w = [u[:, k] if bits[k] else 1.0 - u[:, k] for k in range(3)]
        val += h * w[0] * w[1] * w[2]
        if grad:
            dw = [du[:, k] if bits[k] else -du[:, k] for k in range(3)]
            g[:, 0] += h * dw[0] * w[1] * w[2]
            g[:, 1] += h * w[0] * dw[1] * w[2]
            g[:, 2] += h * w[0] * w[1] * dw[2]
    return (val, g) if grad else val


def _fbm(p, seed, octaves, gain=0.5):
    total = np.zeros(len(p))
    amp, norm, q = 1.0, 0.0, p
    for o in range(octaves):
        total += amp * _noise(q, seed + 17 * o)
        norm += amp
        amp *= gain
        q = (q * 2.01) @ ROT
    return total / norm


def _fbm_deriv(p, seed, octaves):
    """Derivative-weighted fBm (iq): octaves on steep ground add less, so valleys are smooth and slopes rough."""
    total = np.zeros(len(p))
    d = np.zeros((len(p), 3))
    b, freq, q = 0.5, 1.0, p
    for o in range(octaves):
        n, g = _noise(q, seed + 17 * o, grad=True)
        d += freq * g
        total += b * n / (1.0 + np.sum(d * d, axis=1))
        b *= 0.5
        freq *= 2.01
        q = (q * 2.01) @ ROT
    return total


def _ridged(p, seed, octaves):
    """Ridged multifractal: sharp crests, and the crest weight carries into the finer octaves."""
    total = np.zeros(len(p))
    w = np.ones(len(p))
    amp, q = 0.5, p
    for o in range(octaves):
        s = 1.0 - np.abs(_noise(q, seed + 17 * o))
        s = s * s
        total += amp * s * w
        w = np.clip(s * 2.0, 0.0, 1.0)
        amp *= 0.5
        q = (q * 2.03) @ ROT
    return total


def _unit(x):
    lo, hi = float(x.min()), float(x.max())
    return (x - lo) / max(hi - lo, 1e-12)


# --------------------------------------------------------------------------- materials
def _mix_rgba(nt, factor, a_col, b_col):
    """Mix (RGBA). factor is a socket to link, or None for a fixed factor of 1 (B wins)."""
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    if factor is not None:
        nt.links.new(factor, mix.inputs[0])
    else:
        mix.inputs[0].default_value = 1.0
    if a_col is not None:
        mix.inputs[6].default_value = core.to_linear(list(a_col) + [1.0])
    if b_col is not None:
        mix.inputs[7].default_value = core.to_linear(list(b_col) + [1.0])
    return mix


def _stone_material(name, base):
    """Stone: base colour varied +-12% and roughness 0.75-0.9, both from one noise."""
    mat = bpy.data.materials.new(name)
    checkpoints.note_new("materials", mat.name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.0
    noise.inputs["Detail"].default_value = 6.0
    tint = nt.nodes.new("ShaderNodeMapRange")
    tint.inputs[1].default_value, tint.inputs[2].default_value = 0.3, 0.7
    tint.inputs[3].default_value, tint.inputs[4].default_value = 0.88, 1.12
    tint.clamp = True
    comb = nt.nodes.new("ShaderNodeCombineColor")
    for k in range(3):
        nt.links.new(tint.outputs[0], comb.inputs[k])
    base_mix = _mix_rgba(nt, None, base, None)
    base_mix.blend_type = "MULTIPLY"
    nt.links.new(comb.outputs[0], base_mix.inputs[7])
    nt.links.new(base_mix.outputs[2], bsdf.inputs["Base Color"])
    rough = nt.nodes.new("ShaderNodeMapRange")
    rough.inputs[1].default_value, rough.inputs[2].default_value = 0.3, 0.7
    rough.inputs[3].default_value, rough.inputs[4].default_value = 0.75, 0.9
    rough.clamp = True
    nt.links.new(noise.outputs["Fac"], tint.inputs[0])
    nt.links.new(noise.outputs["Fac"], rough.inputs[0])
    nt.links.new(rough.outputs[0], bsdf.inputs["Roughness"])
    mat.diffuse_color = core.to_linear(list(base) + [1.0])
    return mat


def _ground_material(name, style, height, base_z, grass=(0.353, 0.412, 0.216), rock=(0.47, 0.43, 0.39)):
    """Grass on flat ground, rock on steeper slopes (transition broken up by noise), +-12% tint, and on mountains
    broad snow only on the top fifth of the height where the slope is under about 40 degrees."""
    mat = bpy.data.materials.new(name)
    checkpoints.note_new("materials", mat.name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    nrm = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Normal"], nrm.inputs[0])
    pos = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geom.outputs["Position"], pos.inputs[0])
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.5
    noise.inputs["Detail"].default_value = 5.0
    # flatness is the normal's z, broken up by noise: 1 = flat (grass), 0 = steep (rock). 35 degrees is cos 0.82.
    breakup = nt.nodes.new("ShaderNodeMath")
    breakup.operation = "MULTIPLY_ADD"
    breakup.inputs[1].default_value = 0.12
    nt.links.new(noise.outputs["Fac"], breakup.inputs[0])
    nt.links.new(nrm.outputs["Z"], breakup.inputs[2])
    flat = nt.nodes.new("ShaderNodeMapRange")
    flat.inputs[1].default_value, flat.inputs[2].default_value = 0.80, 0.93
    flat.clamp = True
    nt.links.new(breakup.outputs[0], flat.inputs[0])
    ground = _mix_rgba(nt, flat.outputs[0], rock, grass)
    # +-12% tint from the same noise, multiplied into the colour
    tint = nt.nodes.new("ShaderNodeMapRange")
    tint.inputs[1].default_value, tint.inputs[2].default_value = 0.3, 0.7
    tint.inputs[3].default_value, tint.inputs[4].default_value = 0.88, 1.12
    tint.clamp = True
    nt.links.new(noise.outputs["Fac"], tint.inputs[0])
    comb = nt.nodes.new("ShaderNodeCombineColor")
    for k in range(3):
        nt.links.new(tint.outputs[0], comb.inputs[k])
    tmix = _mix_rgba(nt, None, None, None)
    tmix.blend_type = "MULTIPLY"
    nt.links.new(ground.outputs[2], tmix.inputs[6])
    nt.links.new(comb.outputs[0], tmix.inputs[7])
    last = tmix
    if style == "mountains":
        snow_h = nt.nodes.new("ShaderNodeMath")
        snow_h.operation = "MULTIPLY_ADD"
        snow_h.inputs[1].default_value = height * 0.06
        nt.links.new(noise.outputs["Fac"], snow_h.inputs[0])
        nt.links.new(pos.outputs["Z"], snow_h.inputs[2])
        snow_line = nt.nodes.new("ShaderNodeMapRange")          # top fifth of the height
        snow_line.inputs[1].default_value = base_z + 0.80 * height
        snow_line.inputs[2].default_value = base_z + 0.88 * height
        snow_line.clamp = True
        nt.links.new(snow_h.outputs[0], snow_line.inputs[0])
        gentle = nt.nodes.new("ShaderNodeMapRange")              # under about 40 degrees: cos 0.74 to 0.80
        gentle.inputs[1].default_value, gentle.inputs[2].default_value = 0.74, 0.80
        gentle.clamp = True
        nt.links.new(breakup.outputs[0], gentle.inputs[0])
        gate = nt.nodes.new("ShaderNodeMath")
        gate.operation = "MULTIPLY"
        nt.links.new(snow_line.outputs[0], gate.inputs[0])
        nt.links.new(gentle.outputs[0], gate.inputs[1])
        snow = _mix_rgba(nt, gate.outputs[0], None, (0.90, 0.92, 0.94))
        nt.links.new(tmix.outputs[2], snow.inputs[6])
        last = snow
    nt.links.new(last.outputs[2], bsdf.inputs["Base Color"])
    rough = nt.nodes.new("ShaderNodeMapRange")
    rough.inputs[1].default_value, rough.inputs[2].default_value = 0.3, 0.7
    rough.inputs[3].default_value, rough.inputs[4].default_value = 0.80, 0.95
    rough.clamp = True
    nt.links.new(noise.outputs["Fac"], rough.inputs[0])
    nt.links.new(rough.outputs[0], bsdf.inputs["Roughness"])
    mat.diffuse_color = core.to_linear(list(grass) + [1.0])
    return mat


# --------------------------------------------------------------------------- rocks
def _cut_normal(rng, shape):
    v = rng.normal(size=3)
    if shape == "flat":                       # slabs: mostly top and bottom faces
        v = v * 0.3 + np.array([0.0, 0.0, 1.0 if rng.random() < 0.5 else -1.0])
    elif shape == "tall":                     # columns: mostly side faces
        v[2] *= 0.25
    return v / np.linalg.norm(v)


def _plane_cut(bm, n, frac, rng):
    """Cut the solid with a plane at frac of its reach in direction n, keep the inside, fill the opening and roughen
    the new face slightly so it is not a perfect flat."""
    nv = Vector(n.tolist())
    reach = max(float(v.co.dot(nv)) for v in bm.verts)
    geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
    bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-5, plane_co=nv * (reach * frac), plane_no=nv,
                           clear_outer=True, clear_inner=False)
    boundary = [e for e in bm.edges if len(e.link_faces) == 1]
    if not boundary:
        return
    cap = bmesh.ops.holes_fill(bm, edges=boundary, sides=0)["faces"]
    if cap:
        centres = bmesh.ops.poke(bm, faces=cap, offset=0.0)["verts"]
        for v in centres:
            v.co += nv * float(rng.uniform(-0.03, 0.03))
        for v in centres:                                    # micro-noise on the cut face
            v.co += nv * float(rng.uniform(-0.006, 0.006))


def _rock_bm(shape, rng, seed, roughness, cuts, detail, size):
    proportions, default_cuts = SHAPES[shape]
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=detail, radius=1.0)
    verts = list(bm.verts)
    d = np.array([tuple(v.co) for v in verts], dtype=np.float64)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    scale = np.array(proportions) * rng.uniform(0.8, 1.2, 3)     # shape proportions, then a random axis stretch
    r = np.ones(len(d))
    if roughness > 0:                                             # radial fBm: 4 octaves, frequency x2, amplitude /2
        amp, freq = 0.4 * roughness, 1.3
        disp = np.zeros(len(d))
        for o in range(4):
            disp += amp * _noise(d * freq, seed + 31 * o)
            amp *= 0.5
            freq *= 2.0
        r = np.clip(1.0 + disp, 0.4, None)
    pos = d * r[:, None] * scale
    for v, p in zip(verts, pos):
        v.co = Vector(p.tolist())
    n_main = default_cuts if cuts is None else cuts
    for _ in range(n_main):
        frac = rng.uniform(0.6, 0.74) if shape == "chunk" else rng.uniform(0.66, 0.8)
        _plane_cut(bm, _cut_normal(rng, shape), frac, rng)
    for _ in range(3 if shape == "chunk" else 2):                 # shallow chips at the corners
        _plane_cut(bm, _cut_normal(rng, "boulder"), rng.uniform(0.88, 0.95), rng)
    bm.normal_update()
    # rest on the face that supports the most vertices (a flat cut usually wins). Only faces already pointing
    # down (or straight down) are candidates, so a column stands and a slab lies flat, not on its side.
    faces = sorted(bm.faces, key=lambda f: -f.calc_area())
    cands = [np.array([0.0, 0.0, -1.0])]
    for f in faces[:80]:
        n = np.array(f.normal, dtype=np.float64)
        if np.linalg.norm(n) > 0.5 and n[2] < -0.5:
            cands.append(n / np.linalg.norm(n))
    bm.verts.ensure_lookup_table()
    V = np.array([tuple(v.co) for v in bm.verts], dtype=np.float64)
    fv = [[v.index for v in f.verts] for f in bm.faces]
    fa = np.array([f.calc_area() for f in bm.faces])
    best = None
    for n in cands:
        R = np.array([list(row) for row in Vector(n.tolist()).rotation_difference(Vector((0, 0, -1))).to_matrix()])
        Z = V @ R.T
        eps = 0.03 * float((Z.max(0) - Z.min(0)).max())
        low = Z[:, 2] < Z[:, 2].min() + eps
        # contact = area of the faces lying on the floor (a flat cut gives a big patch, a point or edge gives none)
        score = float(sum(fa[k] for k, idx in enumerate(fv) if all(low[i] for i in idx)))
        if best is None or score > best[0]:
            best = (score, Z)
    V = best[1]
    V[:, 2] -= V[:, 2].min()
    ext = V.max(0) - V.min(0)
    V *= size / float(ext.max())
    V[:, 0] -= (V[:, 0].max() + V[:, 0].min()) / 2
    V[:, 1] -= (V[:, 1].max() + V[:, 1].min()) / 2
    V[:, 2] -= V[:, 2].min()
    for v, p in zip(bm.verts, V):
        v.co = Vector(p.tolist())
    return bm


@tool("create_rock")
def create_rock(a):
    name = a.get("name") or "Rock"
    size = float(a["size"])
    if size <= 0:
        raise ToolError("BAD_ARGUMENT", "size must be positive, got %s" % size,
                        hint="Size is the longest side in metres: 0.3 for a pebble, 2 for a boulder.")
    count, shape, seed = int(a["count"]), a["shape"], int(a["seed"])
    roughness = float(a["roughness"])
    cuts = a.get("cuts")
    detail = int(a["detail"])
    loc = [float(x) for x in a["location"]]
    base = [float(c) for c in a["base_color"]]
    if any(c < 0 or c > 1 for c in base):
        raise ToolError("BAD_ARGUMENT", "base_color values must be 0 to 1, got %s" % base,
                        hint="Use sRGB values 0 to 1, e.g. [0.42, 0.40, 0.37] for grey stone.")
    coll = geo.kit_collection(name) if count > 1 else None
    mat = _stone_material(name + "_Stone", base) if a["material"] else None
    spacing = size * 1.6
    names, faces_total, dims0 = [], 0, None
    for i in range(count):
        rs = seed + 7919 * i                                       # each rock in a set gets its own seed offset
        rng = np.random.default_rng(rs)
        bm = _rock_bm(shape, rng, rs % 100000, roughness, cuts, detail, size)
        obj_name = name if count == 1 else "%s_%02d" % (name, i + 1)
        x = loc[0] + (i - (count - 1) / 2.0) * spacing
        obj = geo.make_object(obj_name, bm, [mat] if mat else [], location=(x, loc[1], loc[2]),
                              smooth_angle=38.0, collection=coll)
        names.append(obj.name)
        faces_total += len(obj.data.polygons)
        if dims0 is None:
            dims0 = [float(v) for v in obj.dimensions]
    tris = sum(len(p.vertices) - 2 for nm in names for p in bpy.data.objects[nm].data.polygons)
    out = {"dimensions": rnd(dims0), "lowest_z": 0.0, "shape": shape, "seed": seed, "faces": faces_total,
           "triangles": tris, "location": rnd(loc), "material": mat.name if mat else None}
    if count == 1:
        out["object"] = names[0]
    else:
        out["objects"] = names
        out["collection"] = coll.name
    return out


# --------------------------------------------------------------------------- terrain
def _base_field(style, X, Y, size, seed, rng):
    """Normalised 0..1 heightfield for a style, on the (N, N) grid X, Y (metres)."""
    shape = X.shape
    P = np.stack([((X / size + 0.5) * 4.0).ravel(), ((Y / size + 0.5) * 4.0).ravel(), np.full(X.size, 0.37)], axis=-1)
    P = P @ ROT_BASE                                             # ridges must not line up with the grid
    if style == "hills":
        h = 0.15 + 0.85 * _unit(_fbm(P * 0.8, seed, 5, gain=0.45))
    elif style == "mountains":
        a = _unit(_fbm_deriv(P * 0.6, seed, 6))
        r = _unit(_ridged(P * 0.6, seed + 101, 4))
        h = (0.45 * a + 0.55 * r) ** 1.6                            # sharp crests, broad low valleys
    elif style == "plateau":
        h = _unit(_fbm(P * 0.7, seed, 6))
        cap = 0.62
        over = np.clip((h - cap) / 0.2, 0.0, 1.0)
        over = over * over * (3 - 2 * over)                          # smooth step onto the plateau top
        flat = cap + (h - cap) * 0.12
        h = h * (1 - over) + flat * over
        h = 0.8 * h + 0.2 * np.floor(h * 6.0) / 6.0                 # faint terracing
    else:  # dunes: sine ridges with a skewed crest, warped and broken by fine noise
        ang = rng.uniform(0.0, math.pi)
        u = (X * math.cos(ang) + Y * math.sin(ang)).reshape(-1)
        warp = _unit(_fbm(P * 0.6, seed + 5, 3))
        theta = 2 * math.pi * (u / (size / 3.0) + 0.25 * warp)
        ridge = (0.5 + 0.5 * np.sin(theta)) ** 2.0
        h = 0.85 * ridge + 0.15 * _unit(_fbm(P * 1.5, seed + 9, 4))
    return _unit(h).reshape(shape)


def _thermal(h, cell, talus_deg, iters):
    """Talus: material above the talus slope moves to lower neighbours (pairwise, so it is conserved)."""
    t = math.tan(math.radians(talus_deg))
    n0, n1 = h.shape
    for _ in range(iters):
        P = np.pad(h, 1, mode="edge")
        net = np.zeros_like(h)
        for dy, dx, L in NEIGH:
            nb = P[1 + dy:1 + dy + n0, 1 + dx:1 + dx + n1]
            lim = t * cell * L
            out = np.maximum(0.0, (h - nb) - lim)
            inn = np.maximum(0.0, (nb - h) - lim)
            net += 0.2 * (inn - out)
        h = h + net
    return h


def _fluvial(h, cell, passes, relief):
    """Drainage: each cell drains to its steepest neighbour, flow accumulates downhill, and valleys are cut by
    dh = k * sqrt(drainage) * slope, never below the cell downstream. The tile edges are not outlets."""
    n0, n1 = h.shape
    ids = np.arange(n0 * n1).reshape(n0, n1)
    for _ in range(passes):
        P = np.pad(h, 1, mode="edge")                            # border cells erode like the interior
        IP = np.pad(ids, 1, mode="edge")
        best = np.zeros_like(h)
        recv = ids.copy()
        for dy, dx, L in NEIGH:
            nb = P[1 + dy:1 + dy + n0, 1 + dx:1 + dx + n1]
            s = (h - nb) / (cell * L)
            better = s > best
            best = np.where(better, s, best)
            recv = np.where(better, IP[1 + dy:1 + dy + n0, 1 + dx:1 + dx + n1], recv)
        order = np.argsort(-h.ravel(), kind="stable").tolist()     # high to low, so donors come before receivers
        rl = recv.ravel().tolist()
        D = [1.0] * (n0 * n1)
        for i in order:
            r = rl[i]
            if r != i and r >= 0:
                D[r] += D[i]
        Dn = np.array(D).reshape(n0, n1)
        Dn /= Dn.max()
        rh = h.ravel()[recv.ravel()].reshape(n0, n1)
        dh = 0.012 * relief * np.sqrt(Dn) * best
        h = np.maximum(h - dh, rh)
    return h


def _smooth(h, weight, passes):
    """3x3 binomial blur mixed in by weight, edge-clamped, to take the grid-scale roughness off after erosion."""
    for _ in range(passes):
        P = np.pad(h, 1, mode="edge")
        blur = (P[:-2, :-2] + 2 * P[:-2, 1:-1] + P[:-2, 2:] + 2 * P[1:-1, :-2] + 4 * P[1:-1, 1:-1]
                + 2 * P[1:-1, 2:] + P[2:, :-2] + 2 * P[2:, 1:-1] + P[2:, 2:]) / 16.0
        h = (1.0 - weight) * h + weight * blur
    return h


def _terrain_object(name, X, Y, h, loc):
    n1 = X.shape[0]
    n = n1 - 1
    verts = np.stack([X.ravel(), Y.ravel(), h.ravel()], axis=1)
    ii, jj = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    base = (ii * n1 + jj).ravel()
    faces = np.stack([base, base + 1, base + n1 + 1, base + n1], axis=1)
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts.tolist(), [], faces.tolist())
    me.update()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()
    obj = bpy.data.objects.new(name, me)
    core.scene().collection.objects.link(obj)
    obj.location = (loc[0], loc[1], loc[2])
    return obj


@tool("create_terrain")
def create_terrain(a):
    name = a.get("name") or "Terrain"
    size, height = float(a["size"]), float(a["height"])
    n, style, seed = int(a["resolution"]), a["style"], int(a["seed"])
    erosion, talus = int(a["erosion"]), float(a["talus_deg"])
    water = a.get("water_level")
    loc = [float(x) for x in a["location"]]
    if size <= 0 or height <= 0:
        raise ToolError("BAD_ARGUMENT", "size and height must be positive",
                        hint="size is the tile width in metres, height the relief in metres.")
    if water is not None and water > height:
        raise ToolError("BAD_ARGUMENT", "water_level %s is above the top of the terrain (%s m)" % (water, height),
                        hint="water_level is metres above the lowest point, between 0 and height.")
    rng = np.random.default_rng(seed)
    xs = np.linspace(-size / 2, size / 2, n + 1)
    Y, X = np.meshgrid(xs, xs, indexing="ij")
    cell = size / n
    h = _base_field(style, X, Y, size, seed, rng) * height
    if erosion > 0:
        h = _thermal(h, cell, talus, erosion)
        h = _fluvial(h, cell, 12, height)
        h = _smooth(h, 0.4, 2)
    h = h - h.min()
    h = h / max(float(h.max()), 1e-9) * height
    obj = _terrain_object(name, X, Y, h, loc)
    if a["material"]:
        obj.data.materials.append(_ground_material(name + "_Ground", style, height, loc[2]))
    out = {"object": obj.name, "dimensions": rnd([size, size, height]), "lowest_z": 0.0, "relief": rnd(height),
           "style": style, "seed": seed, "vertices": (n + 1) ** 2, "triangles": 2 * n * n, "location": rnd(loc),
           "water": None}
    if water is not None:
        wbm = bmesh.new()
        bmesh.ops.create_grid(wbm, x_segments=1, y_segments=1, size=size / 2)
        wmat = geo.flat_material(name + "_Water_Mat", (0.12, 0.36, 0.38), roughness=0.05)
        wobj = geo.make_object(name + "_Water", wbm, [wmat], location=(loc[0], loc[1], loc[2] + float(water)))
        out["water"] = wobj.name
    return out
