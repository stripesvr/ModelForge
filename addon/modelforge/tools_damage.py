"""Story on a surface: blood, wounds and grime painted into a PBR set the way texture artists build them.

Every mark writes colour, roughness, metallic and height together, because blood, wounds and dirt are changes of
material, not of colour: wet blood is glossy and raised, dry blood matte and cracked, a scar has no pores, rust is not
metal. Placement follows the cause (gravity, hands, heat, the weapon), so the marks read as evidence.

The numbers come from the texturing handbook: blood colour from haemoglobin absorption (#910000 fresh to #370000
fully deoxygenated), drops of 4-6 mm from bloodstain pattern analysis, wound layers and their thickness from
dermatology, the bruise colour sequence from forensic studies, and heat tint from steel tempering colours.
"""
import math

import numpy as np
import bpy
from mathutils import Vector
from mathutils.kdtree import KDTree

from . import checkpoints, core
from . import tools_pbr as pbr
from . import tools_texture as tex
from .core import ToolError, rnd, tool

LUMA = np.array([0.2126, 0.7152, 0.0722])

# blood colours as seen on screen (sRGB 0-1): three reds, one brown, one near-black (the handbook's palette rule)
BLOOD = {
    "red1": (0.569, 0.0, 0.0),        # #910000 fully oxygenated, fresh
    "red2": (0.467, 0.0, 0.0),        # #770000 85 % saturated, thicker and darker
    "red3": (0.34, 0.03, 0.015),      # dark red: tacky, minutes old
    "brown": (0.24, 0.085, 0.045),    # methaemoglobin: red-brown, hours old
    "black": (0.155, 0.06, 0.04),     # hemichrome: brown-black, kept above the albedo floor (sRGB 30)
}
# thin edge, thick centre, rim (solids collect at the boundary), roughness, film thickness in metres
STATES = {
    "wet": ("red1", "red2", "red3", 0.08, 0.0004),
    "tacky": ("red3", "brown", "black", 0.28, 0.0005),
    "dry": ("brown", "black", "black", 0.55, 0.00015),
}
# how each surface takes blood: edge softness (share of the size), edge breakup, roughness per state, film factor,
# darkening, ground mix-in, secondary droplets (rough surfaces throw them), beading (non-porous, glossy)
SURFACES = {
    "skin": dict(edge=0.12, breakup=0.18, rough=(0.12, 0.30, 0.60), film=1.0, darken=1.0, dust=0.0, satellites=False, beads=False),
    "cloth": dict(edge=0.45, breakup=0.55, rough=(0.45, 0.62, 0.82), film=0.0, darken=0.78, dust=0.0, satellites=False, beads=False),
    "metal": dict(edge=0.04, breakup=0.07, rough=(0.05, 0.25, 0.50), film=1.2, darken=1.0, dust=0.0, satellites=False, beads=True),
    "glass": dict(edge=0.04, breakup=0.05, rough=(0.04, 0.22, 0.45), film=0.6, darken=1.0, dust=0.0, satellites=False, beads=False),
    "stone": dict(edge=0.30, breakup=0.35, rough=(0.25, 0.55, 0.80), film=0.15, darken=0.85, dust=0.15, satellites=True, beads=False),
    "ground": dict(edge=0.25, breakup=0.40, rough=(0.30, 0.55, 0.78), film=0.3, darken=0.9, dust=0.45, satellites=True, beads=False),
    "wood": dict(edge=0.18, breakup=0.25, rough=(0.20, 0.45, 0.70), film=0.5, darken=0.9, dust=0.0, satellites=False, beads=False),
    "hard": dict(edge=0.06, breakup=0.10, rough=(0.06, 0.26, 0.50), film=1.0, darken=1.0, dust=0.0, satellites=False, beads=False),
}
# the widest a stain's soft edge gets, in metres: a big pool on stone still has an edge of millimetres, not a blur
EDGE_CAP = {"skin": 0.0015, "cloth": 0.008, "metal": 0.0004, "glass": 0.0004, "stone": 0.003, "ground": 0.004, "wood": 0.002, "hard": 0.0008}
SURFACE_WORDS = [
    ("skin", ("skin", "flesh", "face", "body", "head", "hand", "arm", "leg", "torso", "character", "human", "person")),
    ("cloth", ("cloth", "fabric", "cotton", "wool", "denim", "shirt", "jacket", "trouser", "pants", "coat", "cape", "canvas", "linen", "felt", "bandage")),
    ("glass", ("glass", "window", "lens", "mirror", "screen")),
    ("metal", ("metal", "steel", "iron", "blade", "chrome", "alumin", "brass", "bronze", "copper", "barrel", "knife", "sword", "axe")),
    ("stone", ("stone", "concrete", "brick", "rock", "tile", "marble", "granite", "plaster", "cement")),
    ("ground", ("ground", "floor", "soil", "dirt", "mud", "sand", "asphalt", "grass", "terrain", "road")),
    ("wood", ("wood", "plank", "oak", "pine", "timber", "table", "crate")),
]
DEFAULT_SIZE = {"drop": 0.0025, "drip": 0.003, "pool": 0.12, "spatter": 0.25, "spray": 0.004, "smear": 0.04, "wipe": 0.03, "trail": 0.006}


# --------------------------------------------------------------------------- the surface being painted

def _ensure_set(o, size):
    """The object's material with a full PBR set (UVs and maps are made if missing). Returns (mat, set, made_uv, made_set, note)."""
    core.ensure_object_mode()
    core.set_active(o)
    made_uv = False
    if not o.data.uv_layers:
        core.run("auto_uv", objects=[o.name], texture_size=int(size))
        made_uv = True
    mats = [m for m in o.data.materials if m is not None]
    have = pbr.pbr_set(mats[0]) if mats else {}
    note = None
    if not all(k in have for k in ("base_color", "roughness", "metallic", "height", "normal")):
        args = {"object": o.name, "size": int(size)}
        baked = {}
        if mats:
            b = tex._bsdf(mats[0])
            try:
                bc = b.inputs["Base Color"]
                args["color"] = [round(float(c), 4) for c in core.to_srgb(list(bc.default_value)[:3])]
                args["roughness"] = float(b.inputs["Roughness"].default_value)
                args["metallic"] = float(round(b.inputs["Metallic"].default_value))
            except (KeyError, AttributeError, TypeError):
                pass
            try:
                baked = _bake_look(o, mats[0], int(size))
            except (RuntimeError, ToolError, KeyError) as e:
                note = "%s's procedural look could not be baked (%s); the new maps start from its plain values." % (mats[0].name, str(e)[:120])
        core.run("pbr_create", **args)
        mats = [m for m in o.data.materials if m is not None]
        have = pbr.pbr_set(mats[0])
        if baked:
            _apply_baked(o, mats[0], have, baked)
            note = "%s's procedural look (%s) was baked into the new maps, so the marks sit on it." % (
                baked["source"], ", ".join(k for k in ("base_color", "roughness", "metallic", "height") if k in baked))
        return mats[0], have, made_uv, True, note
    return mats[0], have, made_uv, False, note


def _material_first(o, p):
    """Puts the material under world point p in slot 0 (faces follow, so nothing changes on screen): the PBR set and the
    painting go to the material the mark lands on."""
    inv = o.matrix_world.inverted()
    ok, _loc, _n, fi = o.closest_point_on_mesh(inv @ Vector([float(v) for v in p]))
    if not ok or fi < 0:
        return
    k = o.data.polygons[fi].material_index
    if k == 0 or k >= len(o.data.materials) or o.data.materials[k] is None:
        return
    mats = o.data.materials
    m0, mk = mats[0], mats[k]
    mats[0], mats[k] = mk, m0
    fm = np.empty(len(o.data.polygons), dtype=np.int64)
    o.data.polygons.foreach_get("material_index", fm)
    a0, ak = fm == 0, fm == k
    fm[a0], fm[ak] = k, 0
    o.data.polygons.foreach_set("material_index", fm)
    o.data.update()


def _bake_look(o, mat, size):
    """A procedural material's colour, roughness, metallic and bump height baked to arrays (row 0 at the top) through an
    emission shader, so painting on it keeps its look instead of flattening it to one value."""
    b = tex._bsdf(mat)
    nt = mat.node_tree
    src = {}
    for ch, name in (("base_color", "Base Color"), ("roughness", "Roughness"), ("metallic", "Metallic")):
        sk = b.inputs[name]
        if sk.is_linked:
            src[ch] = sk.links[0].from_socket
    bumps = []
    sk = b.inputs["Normal"]
    while sk.is_linked and sk.links[0].from_node.type == "BUMP":
        bn = sk.links[0].from_node
        if bn.inputs["Height"].is_linked:
            dist = bn.inputs["Distance"].default_value if "Distance" in bn.inputs else 1.0
            bumps.append((bn.inputs["Height"].links[0].from_socket, float(bn.inputs["Strength"].default_value) * float(dist)))
        sk = bn.inputs["Normal"]
    if not src and not bumps:
        return {}
    out_node = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None) or \
        next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if out_node is None:
        return {}
    surf = out_node.inputs["Surface"]
    old = surf.links[0].from_socket if surf.is_linked else None
    img = bpy.data.images.new("mf_bake_look", size, size, alpha=False, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    em = nt.nodes.new("ShaderNodeEmission")
    # Blender bakes every material of the object into that material's active image node: the others get a throwaway
    # image (their UVs may overlap this one's), or their own maps would be overwritten
    dummy = bpy.data.images.new("mf_bake_other", size, size, alpha=False)
    targets = []
    for m in {id(x): x for x in o.data.materials if x is not None and x.use_nodes}.values():
        tn_ = m.node_tree.nodes.new("ShaderNodeTexImage")
        tn_.image = img if m == mat else dummy
        for n in m.node_tree.nodes:
            n.select = False
        tn_.select = True
        m.node_tree.nodes.active = tn_
        targets.append((m.node_tree, tn_))
    nt.links.new(em.outputs[0], surf)
    sc = core.scene()
    saved = (sc.render.engine, sc.cycles.samples, sc.cycles.device)
    res = {"source": mat.name}
    try:
        sc.render.engine = "CYCLES"
        sc.cycles.samples = 1
        sc.cycles.device = "CPU"
        for x in core.scene_objects():
            x.select_set(False)
        core.set_active(o)
        jobs = list(src.items()) + [("bump%d" % i, s_) for i, (s_, _k) in enumerate(bumps)]
        for ch, sock in jobs:
            lk = nt.links.new(sock, em.inputs["Color"])
            bpy.ops.object.bake(type="EMIT", margin=4, use_clear=True)
            nt.links.remove(lk)
            res[ch] = tex.read(img)[..., :3].astype(np.float64).copy()
    finally:
        nt.nodes.remove(em)
        for tree, tn_ in targets:
            tree.nodes.remove(tn_)
        if old is not None:
            nt.links.new(old, surf)
        bpy.data.images.remove(img)
        bpy.data.images.remove(dummy)
        sc.render.engine, sc.cycles.samples, sc.cycles.device = saved
    if bumps:
        res["height"] = sum(res.pop("bump%d" % i)[..., 0] * k for i, (_s, k) in enumerate(bumps))
    return res


def _apply_baked(o, mat, have, baked):
    """Writes baked arrays into the new set's maps: colour as sRGB, height in the set's own encoding."""
    def srgb(c):
        c = np.clip(c, 0.0, 1.0)
        return np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(c, 1 / 2.4) - 0.055)
    for ch in ("base_color", "roughness", "metallic"):
        if ch in baked and ch in have:
            arr = tex.read(have[ch])
            v = srgb(baked[ch]) if ch == "base_color" else np.repeat(np.clip(baked[ch][..., :1], 0, 1), 3, axis=2)
            if v.shape[:2] == arr.shape[:2]:
                arr[..., :3] = v
                tex.write(have[ch], arr)
    if "height" in baked and "height" in have:
        arr = tex.read(have["height"])
        h, w = arr.shape[:2]
        if baked["height"].shape == (h, w):
            tm = tex.texel_map(o, w, h)
            texel = tex._texel_size(o, tm, w, h)
            s = float(mat.get("mf_normal_strength", 1.0)) * 4 * (w / 512.0)
            fm = np.empty(len(o.data.polygons), dtype=np.int64)
            o.data.polygons.foreach_get("material_index", fm)
            mine = tm["valid"] & (fm[np.clip(tm["face"], 0, len(fm) - 1)] == 0)
            H = baked["height"] - float(baked["height"][mine].mean() if mine.any() else 0.0)
            arr[..., :3] = np.clip(0.5 + H / max(texel * s, 1e-9), 0, 1)[..., None]
            tex.write(have["height"], arr)
            pbr.refresh_normal(mat)


def _edge_distance(o, P, reach):
    """Distance from each world point to the nearest sharp convex edge (over 25 degrees), capped at reach."""
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.transform(o.matrix_world)
    bm.normal_update()
    segs = [(e.verts[0].co.copy(), e.verts[1].co.copy()) for e in bm.edges
            if len(e.link_faces) == 2 and e.is_convex and e.calc_face_angle(0.0) > math.radians(25)]
    bm.free()
    d = np.full(len(P), float(reach))
    if not segs:
        return d
    total = sum((b_ - a_).length for a_, b_ in segs)
    step = max(reach / 4.0, total / 150000.0)
    kd = KDTree(int(total / step) + 2 * len(segs) + 1)
    i = 0
    for a_, b_ in segs:
        n = max(1, int((b_ - a_).length / step))
        for k in range(n + 1):
            kd.insert(a_.lerp(b_, k / n), i)
            i += 1
    kd.balance()
    for j, p in enumerate(P):
        _co, _idx, dist = kd.find(Vector(p))
        if dist < reach:
            d[j] = dist
    return d


def _surface_at(o, p):
    """Closest surface point and its normal, in world space."""
    inv = o.matrix_world.inverted()
    ok, loc, nrm, _i = o.closest_point_on_mesh(inv @ Vector([float(v) for v in p]))
    if not ok:
        raise ToolError("PAINT_MISSED", "No surface of %r near %s" % (o.name, rnd(list(p))))
    nm = o.matrix_world.to_3x3().inverted_safe().transposed()
    return np.array(o.matrix_world @ loc, dtype=np.float64), np.array((nm @ nrm).normalized(), dtype=np.float64)


def _frame(n, along=None):
    """Two tangent directions at a surface point: t1 downhill (or along the given direction), t2 across. Also the slope (0 flat, 1 vertical)."""
    g = np.array(along if along is not None else (0.0, 0.0, -1.0), dtype=np.float64)
    t1 = g - (g @ n) * n
    slope = float(np.linalg.norm(t1)) / max(1e-9, float(np.linalg.norm(g)))
    if np.linalg.norm(t1) < 1e-6:
        t1 = np.cross(n, (1.0, 0.0, 0.0) if abs(n[0]) < 0.9 else (0.0, 1.0, 0.0))
    t1 = t1 / np.linalg.norm(t1)
    return t1, np.cross(n, t1), slope


def _surface_kind(o, mat, given):
    if given and given != "auto":
        return given
    words = ("%s %s" % (o.name, mat.name if mat else "")).lower()
    for kind, ws in SURFACE_WORDS:
        if any(w in words for w in ws):
            return kind
    b = tex._bsdf(mat) if mat else None
    try:
        if b is not None and not b.inputs["Metallic"].is_linked and b.inputs["Metallic"].default_value >= 0.5:
            return "metal"
    except KeyError:
        pass
    return "hard"


class _Painter:
    """Reads the maps once, changes the texels a mark touches, writes them back with the gutter bled."""

    def __init__(self, o, size, near=None):
        self.o = o
        self.slots = len([m for m in o.data.materials if m is not None])
        if near is not None and self.slots > 1:
            _material_first(o, near)
        self.mat, self.have, self.made_uv, self.made_set, self.note = _ensure_set(o, size)
        base = self.have["base_color"]
        self.w, self.h = int(base.size[0]), int(base.size[1])
        for ch, img in self.have.items():
            if ch != "normal" and tuple(img.size) != (self.w, self.h):
                raise ToolError("SIZE_MISMATCH", "The %s map is %dx%d but the colour map is %dx%d" % (ch, img.size[0], img.size[1], self.w, self.h),
                                hint="Recreate the set with pbr_create so all maps share one size.")
        self.tm = tex.texel_map(o, self.w, self.h)
        self.texel = max(1e-9, tex._texel_size(o, self.tm, self.w, self.h))
        self.k = float(self.mat.get("mf_normal_strength", 1.0)) * 4.0 * (self.w / 512.0)
        self.P = self.tm["pos"].astype(np.float64)
        self.N = self.tm["snrm"].astype(np.float64)
        self.valid = self.tm["valid"]
        if self.slots > 1:                     # only the faces that wear this material show its maps
            fm = np.empty(len(o.data.polygons), dtype=np.int64)
            o.data.polygons.foreach_get("material_index", fm)
            self.valid = self.valid & (fm[np.clip(self.tm["face"], 0, len(fm) - 1)] == 0)
        self.arr = {}
        self.touched = np.zeros((self.h, self.w), dtype=bool)

    def get(self, ch):
        if ch not in self.arr:
            img = self.have[ch]
            checkpoints.save_image(img)
            self.arr[ch] = tex.read(img)
        return self.arr[ch]

    def region(self, lo, hi, normal=None, side=0.15):
        box = self.valid & np.all((self.P >= lo) & (self.P <= hi), axis=2)
        if normal is not None:
            box &= (self.N @ normal) > side
        return np.nonzero(box)

    def colour(self, ys, xs, target, w):
        arr = self.get("base_color")
        cur = arr[ys, xs, :3]
        arr[ys, xs, :3] = cur + (np.asarray(target, dtype=np.float32) - cur) * w[:, None].astype(np.float32)
        self.touched[ys, xs] |= w > 0.02

    def multiply(self, ys, xs, tint, w):
        arr = self.get("base_color")
        t = np.asarray(tint, dtype=np.float32)
        arr[ys, xs, :3] = arr[ys, xs, :3] * (1.0 - w[:, None].astype(np.float32) * (1.0 - t))
        self.touched[ys, xs] |= w > 0.02

    def scalar(self, ch, ys, xs, value, w):
        arr = self.get(ch)
        cur = arr[ys, xs, 0]
        new = np.clip(cur + (np.asarray(value, dtype=np.float32) - cur) * w.astype(np.float32), 0.0, 1.0)
        arr[ys, xs, 0] = arr[ys, xs, 1] = arr[ys, xs, 2] = new
        self.touched[ys, xs] |= w > 0.02

    def read_scalar(self, ch, ys, xs):
        return self.get(ch)[ys, xs, 0].astype(np.float64)

    def height(self, ys, xs, metres, w, mode="add"):
        """Raise (positive) or sink (negative) the surface by metres, through the height map the normal map is built from."""
        arr = self.get("height")
        cur = arr[ys, xs, 0].astype(np.float64)
        dh = np.asarray(metres, dtype=np.float64) / (self.texel * self.k)
        new = cur + dh * w if mode == "add" else cur + (0.5 + dh - cur) * w
        new = np.clip(new, 0.0, 1.0).astype(np.float32)
        arr[ys, xs, 0] = arr[ys, xs, 1] = arr[ys, xs, 2] = new
        self.touched[ys, xs] |= w > 0.02

    def commit(self, margin=4):
        for ch, arr in self.arr.items():
            arr[..., 3] = 1.0
            tex._finish(self.have[ch], arr, self.tm, margin)
        if "height" in self.arr:
            pbr.refresh_normal(self.mat)

    def report(self, **extra):
        n = int(self.touched.sum())
        out = {"object": self.o.name, "texels": n, "surface_fraction": round(n / max(1, int(self.valid.sum())), 5),
               "area_cm2": round(n * self.texel * self.texel * 1e4, 2), "texture_size": self.w,
               "texel_mm": round(self.texel * 1000, 3), "maps": {ch: img.name for ch, img in self.have.items()},
               "made_uvs": self.made_uv, "made_pbr_set": self.made_set, "material": self.mat.name}
        if self.note:
            out["note"] = self.note
        out.update(extra)
        return out


def _smooth01(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def _noise(P, freq, offset, octaves=3):
    return tex.value_noise(P * freq + offset, octaves)


def _path_coords(P, pts):
    """Distance to a polyline, arc length at the nearest point, the segment index and the offset from it."""
    pts = np.asarray(pts, dtype=np.float64)
    n = len(P)
    best = np.full(n, np.inf)
    along = np.zeros(n)
    seg = np.zeros(n, dtype=np.int64)
    off = np.zeros((n, 3))
    if len(pts) == 1:
        off = P - pts[0]
        return np.linalg.norm(off, axis=1), along, seg, off, 0.0
    lens = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(lens)])
    for i in range(len(pts) - 1):
        a, ab = pts[i], pts[i + 1] - pts[i]
        l2 = float(ab @ ab)
        t = np.clip(((P - a) @ ab) / l2, 0.0, 1.0) if l2 > 1e-18 else np.zeros(n)
        q = a + t[:, None] * ab
        d = np.linalg.norm(P - q, axis=1)
        m = d < best
        best[m] = d[m]
        along[m] = cum[i] + t[m] * math.sqrt(l2)
        seg[m] = i
        off[m] = (P - q)[m]
    return best, along, seg, off, float(cum[-1])


def _downhill(o, c, n, length, step):
    """A run of liquid: march down the surface along gravity, staying on it. Stops where the surface levels out."""
    pts, nrms, p, nm = [c], [n], c, n
    for _ in range(int(length / step) + 1):
        t1, _t2, slope = _frame(nm)
        if slope < 0.15:
            break
        q, nq = _surface_at(o, p + t1 * step)
        if np.linalg.norm(q - p) < step * 0.3:
            break
        pts.append(q)
        nrms.append(nq)
        p, nm = q, nq
        if sum(np.linalg.norm(np.diff(np.array(pts), axis=0), axis=1)) >= length:
            break
    return np.array(pts), np.array(nrms)


# --------------------------------------------------------------------------- shapes (F: 1 at the centre, 0 at the edge, below 0 outside)

class _Field:
    """Union of soft shapes over a set of texels."""

    def __init__(self, P, rng, breakup, wick=False, edge=None):
        self.P = P
        self.edge = edge                    # (soft edge as a share of the radius, its cap in metres)
        self.F = np.full(len(P), -1.0)
        self.rng = rng
        self.breakup = breakup
        self.wick = wick
        self.off = rng.uniform(0, 100, 3)
        self.count = 0

    def _edge_noise(self, idx, size):
        f = 1.0 / max(size * 0.7, 1e-5)
        q = self.P[idx]
        n = _noise(q, f, self.off, 3)
        if self.wick:                       # wicking runs along the weave: two stretched noises crossed
            n = np.maximum(n, _noise(q * np.array([3.0, 0.4, 1.0]), f, self.off + 7, 2))
        return n

    def ellipse(self, c, n, along, r, e=1.0, strength=1.0):
        """An ellipse on the surface at c: radius r across, r*e along the direction along."""
        t1, t2, _ = _frame(n, along)
        reach = r * max(1.0, e) * (1.0 + self.breakup) + 1e-6
        idx = np.nonzero(np.all(np.abs(self.P - c) <= reach, axis=1))[0]
        if not len(idx):
            return
        d = self.P[idx] - c
        u, v = d @ t1, d @ t2
        dist = np.sqrt((u / (r * e)) ** 2 + (v / r) ** 2)
        if self.breakup > 0:
            dist = dist * (1.0 + self.breakup * (self._edge_noise(idx, r) - 0.5) * 2.0)
        F = (1.0 - dist) * strength * self.sharpen(r)
        self.F[idx] = np.maximum(self.F[idx], F)
        self.count += 1

    def sharpen(self, r):
        """Scale for a shape of radius r so its soft edge is no wider than the surface's cap."""
        if not self.edge:
            return 1.0
        rel, cap = self.edge
        return max(1.0, rel * r / cap)

    def band(self, P_idx, F):
        self.F[P_idx] = np.maximum(self.F[P_idx], F)


def _coverage(F, edge):
    return _smooth01(F / max(edge, 1e-3))


# --------------------------------------------------------------------------- blood

def _shade_blood(pt, ys, xs, F, state, surf, opacity=1.0, cracks=None):
    """Colour, roughness, metallic and film height of blood from its shape field."""
    sf = SURFACES[surf]
    thin, thick, rim, _r, film = STATES[state]
    cov = _coverage(F, sf["edge"]) * opacity
    m = cov > 1e-3
    if not m.any():
        return 0
    ys, xs, F, cov = ys[m], xs[m], F[m], cov[m]
    thk = np.clip(F, 0.0, 1.0) ** 0.5
    ring = np.exp(-((np.clip(F, 0, 1) - 0.07) / 0.07) ** 2)                 # the drying edge: solids collect at the rim
    c0, c1, c2 = (np.array(BLOOD[k]) for k in (thin, thick, rim))
    col = c0 + (c1 - c0) * thk[:, None]
    col = col + (c2 - col) * (ring * (0.35 if state == "wet" else 0.8))[:, None]
    if sf["dust"] > 0:                                                      # ground: dust mixes in at once, browner and matte
        col = col + (np.array(BLOOD["brown"]) * 1.25 - col) * sf["dust"]
    col = col * sf["darken"]
    if surf == "cloth":                                                     # the weave shows through the stain
        cur = pt.get("base_color")[ys, xs, :3] @ LUMA
        col = col * np.clip(0.78 + 0.22 * cur / max(float(cur.mean()), 1e-3), 0.6, 1.25)[:, None]
    col = np.maximum(col, 0.0)
    pt.colour(ys, xs, col, cov)
    rough = sf["rough"][("wet", "tacky", "dry").index(state)]
    pt.scalar("roughness", ys, xs, rough + 0.06 * ring * (state != "wet"), cov)
    pt.scalar("metallic", ys, xs, 0.0, np.clip(cov * 1.25, 0.0, 1.0))      # blood is a dielectric film over anything
    f = film * sf["film"]
    if f > 0:
        h = f * (0.3 + 0.7 * thk) + f * 0.5 * ring                          # a thin film with a meniscus at the edge
        pt.height(ys, xs, h, cov)
    if cracks is not None and state == "dry":
        c = cracks[m] * cov
        pt.colour(ys, xs, np.array(BLOOD["black"]) * 0.9, c)
        pt.scalar("roughness", ys, xs, 0.8, c)
        if f > 0:
            pt.height(ys, xs, -f * 1.5, c)
    return int(m.sum())


def _cracks(P, freq, off):
    """Thin connected lines (ridged noise), 1 on a crack."""
    n = _noise(P, freq, off, 2)
    ridge = 1.0 - np.abs(2.0 * n - 1.0)
    return _smooth01((ridge - 0.9) / 0.06)


@tool("blood_paint")
def blood_paint(a):
    o = core.get_obj(a, mesh=True)
    pts = [np.array(p, dtype=np.float64) for p in a["points"]]
    if not pts:
        raise ToolError("MISSING_ARGUMENT", "points is empty", hint="Give at least one world position on the surface.")
    pattern, state = a["pattern"], a["state"]
    pt = _Painter(o, a["texture_size"], near=pts[0])
    surf = _surface_kind(o, pt.mat, a["surface"])
    sf = SURFACES[surf]
    size = float(a["size"]) if a.get("size") else DEFAULT_SIZE[pattern]
    if size <= 0:
        raise ToolError("BAD_ARGUMENT", "size must be positive")
    rng = np.random.default_rng(int(a["seed"]))
    snapped = [_surface_at(o, p) for p in pts]
    reach = {"drop": 3, "drip": 1.5, "pool": 1.6, "spatter": 1.4, "spray": 3, "smear": 1.6, "wipe": 1.6, "trail": 4}[pattern] * size
    length = float(a["length"])
    if pattern == "drip":
        reach = max(reach, length * 1.2 + size * 3)
    allp = np.array([c for c, _n in snapped])
    lo, hi = allp.min(axis=0) - reach - 0.002, allp.max(axis=0) + reach + 0.002
    ys, xs = pt.region(lo, hi)
    if not len(ys):
        raise ToolError("PAINT_MISSED", "The %s touched no texels of %r" % (pattern, o.name),
                        hint="points must be on or near the surface; the object spans %s." % core.bbox_dict([o]))
    P, N = pt.P[ys, xs], pt.N[ys, xs]
    fld = _Field(P, rng, sf["breakup"], wick=(surf == "cloth"), edge=(sf["edge"], EDGE_CAP[surf]))
    drops = 0
    direction = np.array(a["direction"], dtype=np.float64) if a.get("direction") else None
    extra = {}

    def drop(c, n, along, r, e=1.0, satellites=None):
        nonlocal drops
        fld.ellipse(c, n, along, r, e)
        drops += 1
        if satellites if satellites is not None else sf["satellites"]:
            t1, t2, _ = _frame(n, along)
            for _k in range(int(rng.integers(3, 7))):                       # a drop on rough stone throws small droplets
                ang = rng.uniform(0, 2 * math.pi)
                dd = r * rng.uniform(1.3, 2.3)
                fld.ellipse(c + (math.cos(ang) * t1 + math.sin(ang) * t2) * dd * e ** 0.5, n, along, r * rng.uniform(0.1, 0.25))

    if pattern == "drop":
        for c, n in snapped:
            drop(c, n, None, size * rng.uniform(0.9, 1.1))
    elif pattern == "pool":
        c, n = snapped[0]
        t1, t2, _ = _frame(n)
        d = P - c
        u, v = d @ t1, d @ t2
        ang = np.arctan2(v, u)
        lobes = 1.0 + 0.22 * (_noise(np.stack([np.cos(ang), np.sin(ang), np.zeros_like(ang)], axis=1), 1.6, fld.off, 3) - 0.5) * 2
        dist = np.sqrt(u * u + v * v) / (size * lobes)
        dist = dist * (1.0 + sf["breakup"] * 0.5 * (_noise(P, 1.0 / (size * 0.15), fld.off + 3, 3) - 0.5) * 2)
        fld.band(np.arange(len(P)), (1.0 - dist) * fld.sharpen(size) * ((N @ n) > 0.3))
        for k in range(1, len(snapped)):                                    # extra points grow the pool toward them
            ck, nk = snapped[k]
            fld.ellipse(ck, nk, None, size * 0.6)
        drops = 1
    elif pattern == "spatter":
        c, n = snapped[0]
        t1, t2, _ = _frame(n)
        radial = direction is None
        if not radial:
            dt = direction - (direction @ n) * n
            if np.linalg.norm(dt) < 1e-6:
                radial = True
            else:
                dt /= np.linalg.norm(dt)
                base_ang = math.atan2(dt @ t2, dt @ t1)
        count = int(a["count"])
        for _k in range(count):
            ang = rng.uniform(0, 2 * math.pi) if radial else base_ang + rng.normal(0, math.radians(22))
            rho = size * math.sqrt(rng.uniform(0.02, 1.0))
            # further out the drops arrive at a shallower angle, so they are longer: length/width = 1/sin(impact angle)
            alpha = math.radians(max(18.0, 88.0 - 62.0 * rho / size + rng.normal(0, 8)))
            e = min(4.0, 1.0 / math.sin(alpha))
            r = max(0.0004, rng.lognormal(math.log(0.0011), 0.45) * (1.15 - 0.5 * rho / size))
            dirv = math.cos(ang) * t1 + math.sin(ang) * t2
            q, nq = c + dirv * rho, n
            drop(q, nq, dirv, r, e, satellites=False)
            if e > 1.3:                                                     # the tail sits on the far side, in the direction of travel
                fld.ellipse(q + dirv * r * e * 1.45, nq, dirv, r * 0.32, 1.6)
        for _k in range(count * 2):                                         # mist: fine, separate from the drops, close to the source
            ang = rng.uniform(0, 2 * math.pi) if radial else base_ang + rng.normal(0, math.radians(35))
            rho = size * 0.45 * math.sqrt(rng.uniform(0, 1))
            fld.ellipse(c + (math.cos(ang) * t1 + math.sin(ang) * t2) * rho, n, None, rng.uniform(0.00012, 0.0003))
        extra["source"] = rnd(c)
    elif pattern == "drip":
        step = max(pt.texel * 2.0, length / 40.0)
        runs = 0
        for c, n in snapped:
            path, _nr = _downhill(o, c, n, length, step)
            drop(c, n, None, size * 1.25, satellites=False)                  # where it started
            if len(path) < 2:
                continue
            path = np.array(path, dtype=np.float64)
            for _it in range(3):                                             # the march steps face to face; a run is smooth
                if len(path) > 3:
                    path[1:-1] = (path[:-2] + 2.0 * path[1:-1] + path[2:]) / 4.0
            runs += 1
            dist, along, _seg, _off, L = _path_coords(P, path)
            s = along / max(L, 1e-9)
            wob = 1.0 + 0.25 * (_noise(P, 1.0 / (size * 3), fld.off + 11, 2) - 0.5) * 2
            half = size * 0.5 * (1.0 - 0.35 * s) * wob                    # thins as it runs, then beads at the end
            near = (N @ n) > -0.2
            fld.band(np.arange(len(P)), np.where(near & (along < L), 1.0 - dist / half, -1.0))
            drop(path[-1], _nr[-1], None, size * 0.75, satellites=False)
        extra["runs"] = runs
        if not runs:
            extra["note_drip"] = "The surface is level here, so the blood stays where it fell (a drop, not a run)."
    elif pattern in ("smear", "wipe", "spray", "trail"):
        if len(pts) < 2:
            raise ToolError("MISSING_ARGUMENT", "pattern=%s needs a path: two or more points along the motion" % pattern)
        path = np.array([c for c, _n in snapped])
        dist, along, seg, _off, L = _path_coords(P, path)
        s = along / max(L, 1e-9)
        if pattern in ("smear", "wipe"):
            segdir = np.diff(path, axis=0)
            segdir /= np.maximum(np.linalg.norm(segdir, axis=1, keepdims=True), 1e-12)
            lat = np.cross(N, segdir[seg])
            dlat = np.einsum("ij,ij->i", P - (path[seg] + segdir[seg] * np.einsum("ij,ij->i", P - path[seg], segdir[seg])[:, None]), lat)
            # streaks: noise stretched along the motion; it thins and fades toward the end, the edge is ragged
            q = np.stack([dlat / size * 7.0, along / size * 0.5, np.zeros_like(along)], axis=1)
            streak = tex.value_noise(q + fld.off, 3)
            half = size * 0.5 * (1.0 - 0.3 * s)
            F = (1.0 - np.abs(dlat) / half) * np.clip(0.35 + 1.3 * (streak - 0.25), 0.0, 1.0) * (1.0 - 0.65 * s)
            if pattern == "wipe":                                             # the cloth passed here: a clean band inside a thin film
                F = F * 0.45 * np.where(np.abs(dlat) < half * 0.35, 0.12, 1.0)
            F = np.where((s > 0) & (s < 1) | (dist < half), F, -1.0)
            fld.band(np.arange(len(P)), F)
            drops = 1
        else:
            spacing = float(a["spacing"]) if a.get("spacing") else ((0.7 if surf == "ground" else max(L / 12.0, size * 4)) if pattern == "trail" else size * 1.6)
            n_drops = max(2, int(L / spacing) + 1)
            for k in range(n_drops):
                t = min(L, k * spacing + (rng.uniform(-0.15, 0.15) * spacing if pattern == "trail" else 0.0))
                i = int(np.searchsorted(np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1)), t))
                i = min(i, len(path) - 2)
                seg_len = np.linalg.norm(path[i + 1] - path[i])
                before = float(np.sum(np.linalg.norm(np.diff(path[:i + 1], axis=0), axis=1))) if i else 0.0
                f = 0.0 if seg_len < 1e-12 else np.clip((t - before) / seg_len, 0, 1)
                q = path[i] + (path[i + 1] - path[i]) * f
                q, nq = _surface_at(o, q)
                dirv = path[i + 1] - path[i]
                if pattern == "spray":                                        # arterial: pulses of large drops along an arc
                    pulse = 0.5 + 0.5 * math.sin(2 * math.pi * t / max(L / 4.0, 1e-6))
                    if rng.uniform() > 0.25 + 0.75 * pulse:
                        continue
                    q = q + np.cross(nq, dirv / max(np.linalg.norm(dirv), 1e-9)) * rng.normal(0, size * 0.6)
                    drop(q, nq, dirv, size * rng.uniform(0.6, 1.2), rng.uniform(1.6, 3.0))
                else:
                    drop(q, nq, dirv, size * rng.uniform(0.75, 1.2), rng.uniform(1.1, 1.6))
            extra["spacing"] = round(spacing, 4)
    painted = _shade_blood(pt, ys, xs, fld.F, state, surf, float(a["amount"]),
                           _cracks(P, 1.0 / max(size * 0.12, 0.0015), fld.off + 5) if state == "dry" else None)
    if surf == "cloth":                                                     # plasma spreads further than the cells: a lighter halo
        halo = _coverage(fld.F + 0.6, 0.6) * (1.0 - _coverage(fld.F, sf["edge"])) * 0.5 * float(a["amount"])
        m = halo > 0.01
        pt.multiply(ys[m], xs[m], (0.86, 0.72, 0.66), halo[m])
    if not painted:
        raise ToolError("PAINT_MISSED", "The %s touched no texels of %r" % (pattern, o.name),
                        hint="Points must be on the surface; one texel is %.4g m here, so marks need a size of at least %.4g m." % (pt.texel, pt.texel * 2))
    pt.commit()
    out = pt.report(pattern=pattern, state=state, surface=surf, drops=drops if pattern not in ("pool", "smear", "wipe") else None, size=size,
                    roughness=sf["rough"][("wet", "tacky", "dry").index(state)], **extra)
    warn = []
    r_px = size / pt.texel
    if pattern in ("drop", "trail", "spray", "drip") and r_px < 2:
        warn.append("A drop is only %.1f texels across at this texture size: it blurs into a dot. Raise texture_size or use a larger size." % (2 * r_px))
    if pattern == "spatter" and 0.0011 / pt.texel < 1:
        warn.append("Spatter drops are about 2 mm; at %.1f mm per texel they will not read. Raise texture_size." % (pt.texel * 1000))
    if warn:
        out["warning"] = " ".join(warn)
    out["read_it"] = {"wet": "glossy and raised, bright to dark red", "tacky": "dark red-brown, semi-gloss",
                      "dry": "brown-black, matte, cracked with a dark tide mark"}[state]
    return {k: v for k, v in out.items() if v is not None}


# --------------------------------------------------------------------------- wounds

# what a cut passes through: name, thickness in metres (None: given), colour as seen on screen, roughness when exposed
LAYERS = [
    ("epidermis", 0.0010, (0.86, 0.72, 0.64), 0.55),
    ("dermis", 0.0025, (0.78, 0.36, 0.36), 0.22),
    ("fat", None, (0.91, 0.80, 0.52), 0.30),
    ("fascia", 0.0008, (0.90, 0.88, 0.84), 0.12),
    ("muscle", None, (0.46, 0.07, 0.07), 0.20),
    ("bone", 1.0, (0.88, 0.84, 0.72), 0.45),
]
# bruise colour by age in days (multiplied over skin): red-pink, dark blue-violet, blue-purple, green, yellow, fading
BRUISE = [(0, (0.86, 0.55, 0.58)), (2, (0.52, 0.42, 0.62)), (5, (0.58, 0.50, 0.70)), (8, (0.74, 0.80, 0.56)),
          (12, (0.92, 0.86, 0.55)), (17, (0.94, 0.90, 0.74)), (21, (1.0, 1.0, 1.0))]
SCAR_STAGES = [(2, "clot"), (5, "inflammation"), (20, "granulation"), (365, "remodelling"), (1e9, "mature")]


def _bruise_tint(days):
    days = max(0.0, float(days))
    for (d0, c0), (d1, c1) in zip(BRUISE[:-1], BRUISE[1:]):
        if days <= d1:
            t = (days - d0) / max(d1 - d0, 1e-6)
            return np.array(c0) + (np.array(c1) - np.array(c0)) * t
    return np.array(BRUISE[-1][1])


def _layer_at(depth, fat, muscle):
    """Colour and roughness of the tissue exposed at a depth below the skin surface."""
    th = [l[1] if l[1] is not None else (fat if l[0] == "fat" else muscle) for l in LAYERS]
    tops = np.concatenate([[0.0], np.cumsum(th)])
    col = np.zeros((len(depth), 3))
    rough = np.zeros(len(depth))
    names = np.empty(len(depth), dtype=object)
    for i, (name, _t, c, r) in enumerate(LAYERS):
        m = (depth >= tops[i]) & (depth < tops[i + 1])
        col[m] = c
        rough[m] = r
        names[m] = name
    # soften the boundary between layers by blending with the next one over the last fifth of each
    return col, rough, names, tops


def _bruise(pt, ys, xs, P, c, n, along, r, e, days, strength, rng_off):
    t1, t2, _ = _frame(n, along)
    d = P - c
    u, v = d @ t1, d @ t2
    rr = np.sqrt((u / (r * e)) ** 2 + (v / r) ** 2)
    rr = rr * (1.0 + 0.3 * (_noise(P, 1.0 / (r * 0.5), rng_off, 3) - 0.5) * 2)
    w = np.exp(-(rr ** 2) * 2.2) * strength * ((pt.N[ys, xs] @ n) > 0.1)      # no sharp line anywhere: bruises fade out
    tint = _bruise_tint(days)
    if days >= 6:                                                           # an older bruise keeps a violet centre and yellows at the fringe
        inner = _bruise_tint(max(2.0, days * 0.45))
        fr = np.clip((rr - 0.35) / 0.6, 0.0, 1.0)[:, None]
        tint = inner + (tint - inner) * fr
    else:
        tint = np.broadcast_to(tint, (len(P), 3))
    core_ = np.exp(-(rr ** 2) * 7.0)[:, None]                               # darker where the impact was
    tint = tint * (1.0 - 0.12 * core_ * (days < 12))
    m = w > 0.01
    pt.multiply(ys[m], xs[m], tint[m], w[m])
    if days < 3:
        pt.height(ys[m], xs[m], 0.0006 * w[m], np.ones(int(m.sum())))       # fresh: swollen
    return int(m.sum())


@tool("wound_paint")
def wound_paint(a):
    o = core.get_obj(a, mesh=True)
    kind = a["kind"]
    pts = [np.array(p, dtype=np.float64) for p in a["points"]]
    if not pts:
        raise ToolError("MISSING_ARGUMENT", "points is empty")
    pt = _Painter(o, a["texture_size"], near=pts[0])
    rng = np.random.default_rng(int(a["seed"]))
    off = rng.uniform(0, 100, 3)
    snapped = [_surface_at(o, p) for p in pts]
    c0, n0 = snapped[0]
    direction = np.array(a["direction"], dtype=np.float64) if a.get("direction") else None
    days = a.get("age_days")
    fat, muscle = float(a["fat_mm"]) / 1000.0, float(a["muscle_mm"]) / 1000.0
    out = {}
    if kind in ("cut", "chop", "tear", "graze", "stab", "scar") and len(pts) == 1:
        # one point: a short wound across it, along direction (or across the slope)
        t1, t2, _ = _frame(n0, direction)
        ln = float(a["width"] or 0.004) * 6 if kind != "stab" else 0.02
        if a.get("length"):
            ln = float(a["length"])
        ax = t1 if direction is not None else t2
        path = np.array([c0 - ax * ln / 2, c0 + ax * ln / 2])
    else:
        path = np.array([c for c, _n in snapped])
    defaults = {"cut": (0.005, 0.006), "chop": (0.012, 0.04), "tear": (0.009, 0.008), "stab": (0.004, 0.04), "graze": (0.03, 0.0006),
                "scar": (0.005, 0.0002), "bite": (0.045, 0.004), "bruise": (0.06, 0.0), "burn": (0.05, 0.0)}
    W = float(a["width"]) if a.get("width") else defaults[kind][0]
    D = float(a["depth"]) if a.get("depth") is not None else defaults[kind][1]
    L = float(np.sum(np.linalg.norm(np.diff(path, axis=0), axis=1))) if len(path) > 1 else 0.0
    reach = W * 2.2 + (0.05 if a["bleed"] else 0.0) + (W * 1.5 if kind in ("chop", "stab", "bite") else 0.0)
    lo, hi = path.min(axis=0) - reach, path.max(axis=0) + reach
    ys, xs = pt.region(lo, hi)
    if not len(ys):
        raise ToolError("PAINT_MISSED", "The wound touched no texels of %r" % o.name, hint="points must be on the surface: %s." % core.bbox_dict([o]))
    P, N = pt.P[ys, xs], pt.N[ys, xs]
    side = (N @ n0) > 0.1
    skin = pt.get("base_color")[ys, xs, :3].copy()
    bleed_pts = []

    if kind in ("bruise",):
        days = 1.0 if days is None else float(days)
        e = max(1.0, L / W) if L > 0 else 1.0
        along = (path[-1] - path[0]) if L > 0 else direction
        cnt = _bruise(pt, ys, xs, P, path.mean(axis=0) if L > 0 else c0, n0, along, W / 2, e, days, float(a["amount"]), off)
        out.update(age_days=days, colour_stage=_bruise_stage(days))
    elif kind == "burn":
        degree = int(a["burn_degree"])
        dist, along, _s, _o, _L = _path_coords(P, path)
        r = W / 2
        rr = dist / r * (1.0 + 0.35 * (_noise(P, 1.0 / (r * 0.4), off, 3) - 0.5) * 2)
        w = _smooth01((1.0 - rr) / 0.35) * side
        m = w > 0.01
        if degree >= 3:                                                     # soot: a fine black film around it, uneven, never a ring
            soot = _smooth01((1.6 - rr) / 0.6) * (1 - w) * _smooth01(_noise(P, 1.0 / (r * 0.3), off + 4, 3) * 1.6 - 0.35) * side
            ms = soot > 0.02
            pt.colour(ys[ms], xs[ms], (0.13, 0.12, 0.115), soot[ms] * 0.75)
            pt.scalar("roughness", ys[ms], xs[ms], 0.85, soot[ms])
        if degree == 1:
            pt.multiply(ys[m], xs[m], (0.97, 0.62, 0.55), w[m])
            pt.scalar("roughness", ys[m], xs[m], 0.55, w[m])
        elif degree == 2:
            pt.multiply(ys[m], xs[m], (0.98, 0.58, 0.55), w[m])
            fld = _Field(P, rng, 0.1)
            t1, t2, _ = _frame(n0)
            for _k in range(max(3, int(L / (r * 0.8)) * 3 if L else 6)):
                q = path[int(rng.integers(len(path)))] + (t1 * rng.normal(0, r * 0.45) + t2 * rng.normal(0, r * 0.45))
                fld.ellipse(q, n0, None, rng.uniform(0.002, 0.007))          # blisters: thin glossy domes with a dark rim
            b = _coverage(fld.F, 0.25) * w
            ring = np.exp(-((np.clip(fld.F, -1, 1) - 0.03) / 0.08) ** 2) * w
            mb = b > 0.01
            pt.colour(ys[mb], xs[mb], (0.93, 0.80, 0.70), b[mb] * 0.6)
            pt.scalar("roughness", ys[mb], xs[mb], 0.08, b[mb])
            pt.height(ys[mb], xs[mb], 0.0012 * np.clip(fld.F[mb], 0, 1) ** 0.5, b[mb])
            mr = ring > 0.05
            pt.multiply(ys[mr], xs[mr], (0.7, 0.45, 0.42), ring[mr] * 0.6)
        elif degree == 3:
            blot = _noise(P, 1.0 / (r * 0.25), off + 2, 3)
            col = np.where((blot > 0.52)[:, None], np.array([0.90, 0.86, 0.80]), np.array([0.74, 0.30, 0.27]))
            pt.colour(ys[m], xs[m], col[m], w[m] * 0.85)
            pt.scalar("roughness", ys[m], xs[m], 0.62, w[m])
        else:
            core_w = _smooth01((0.75 - rr) / 0.4) * side
            leather = w * (1 - core_w)
            ml = leather > 0.01
            pt.colour(ys[ml], xs[ml], (0.36, 0.22, 0.14), leather[ml])
            pt.scalar("roughness", ys[ml], xs[ml], 0.7, leather[ml])
            mc = core_w > 0.01
            pt.colour(ys[mc], xs[mc], (0.13, 0.11, 0.10), core_w[mc])          # char: matte black
            pt.scalar("roughness", ys[mc], xs[mc], 0.92, core_w[mc])
            pt.height(ys[mc], xs[mc], -0.0008, core_w[mc])
            cr = _cracks(P, 1.0 / max(r * 0.15, 0.002), off + 6) * core_w      # fine cracks, red beneath in the deepest
            mk = cr > 0.02
            pt.colour(ys[mk], xs[mk], (0.45, 0.08, 0.05), cr[mk])
            pt.height(ys[mk], xs[mk], -0.0006, cr[mk])
        out.update(burn_degree=degree, look={1: "red and dry", 2: "red with glossy blisters", 3: "blotchy red and white, dry",
                                             4: "black char with cracks, leathery edge, soot"}[degree])
    elif kind == "scar":
        days = 400.0 if days is None else float(days)
        stage = next(s for lim, s in SCAR_STAGES if days <= lim)
        dist, along, _s, _o, _L = _path_coords(P, path)
        s = along / max(L, 1e-9)
        half = W / 2 * np.clip(np.sin(np.pi * np.clip(s, 0, 1)) ** 0.35, 0.2, 1.0)
        rr = dist / half * (1.0 + 0.12 * (_noise(P, 1.0 / (W * 0.8), off, 2) - 0.5) * 2)
        w = _smooth01((1.0 - rr) / 0.4) * side
        m = w > 0.01
        lum = skin @ LUMA
        pale = np.clip(lum[:, None] * 1.08 + 0.06, 0, 1) * np.array([1.0, 0.95, 0.93])
        target = {"clot": np.array([0.40, 0.05, 0.04]), "inflammation": np.array([0.80, 0.38, 0.38]),
                  "granulation": np.array([0.88, 0.52, 0.54]), "remodelling": None, "mature": None}[stage]
        if target is None:
            target = pale if stage == "mature" else (pale * 0.6 + np.array([0.86, 0.55, 0.56]) * 0.4)
        else:
            target = np.broadcast_to(target, (len(P), 3))
        pt.colour(ys[m], xs[m], target[m], w[m] * 0.9)
        if stage in ("remodelling", "inflammation") or days < 120:          # a newer scar keeps a red-brown rim
            rim = np.exp(-((rr - 1.05) / 0.25) ** 2) * side
            mr = rim > 0.03
            pt.multiply(ys[mr], xs[mr], (0.92, 0.70, 0.66), rim[mr] * 0.6)
        h0 = pt.read_scalar("height", ys, xs)
        flat = float(np.median(h0[m])) if m.any() else 0.5                  # no pores or follicles inside: the surface goes smooth
        pt.height(ys[m], xs[m], 0.0, w[m] * 0.85, mode="mix")
        prof = {"clot": 0.0006, "inflammation": 0.0004, "granulation": 0.0003, "remodelling": 0.0, "mature": -D if D else 0.0}[stage]
        if a.get("depth") is not None and stage == "mature":
            prof = -float(a["depth"])                                       # positive depth: a depression; negative: a raised ridge
        if prof:
            pt.height(ys[m], xs[m], prof * np.clip(1 - rr[m], 0, 1) ** 0.7, w[m])
        pt.scalar("roughness", ys[m], xs[m], {"clot": 0.12, "inflammation": 0.35, "granulation": 0.2}.get(stage, 0.4), w[m] * 0.9)
        out.update(age_days=days, stage=stage, smoothed_from=round(flat, 3))
    else:
        # wounds with depth: cut, chop, tear, stab, graze, bite
        cuts = []
        if kind == "bite":
            t1, t2, _ = _frame(n0, direction)
            R = W / 2
            for jaw in (1, -1):                                             # two arcs facing each other, tooth marks along each
                for k in range(6):
                    ang = math.radians(-55 + 22 * k)
                    q = c0 + jaw * (t1 * math.cos(ang) * R * 0.55 + t2 * math.sin(ang) * R)
                    q = q + t1 * jaw * R * 0.15
                    qq, nq = _surface_at(o, q)
                    cuts.append(("puncture", qq, nq, rng.uniform(0.0012, 0.002), D * rng.uniform(0.6, 1.0)))
            _bruise(pt, ys, xs, P, c0, n0, t2, R * 0.8, 1.3, 1.0 if days is None else float(days), 0.8 * float(a["amount"]), off)
        dist, along, seg, offv, _L = _path_coords(P, path)
        s = np.clip(along / max(L, 1e-9), 0, 1)
        if kind in ("cut", "chop", "tear", "stab", "graze"):
            taper = {"cut": np.sin(np.pi * s) ** 0.55, "chop": np.clip(np.sin(np.pi * s) * 3.0, 0, 1),
                     "tear": np.clip(np.sin(np.pi * s) * 2.0, 0, 1), "stab": np.sin(np.pi * s) ** 0.3,
                     "graze": np.clip(np.sin(np.pi * s) * 2.5, 0, 1)}[kind]
            half = W / 2 * taper
            if kind == "tear":                                              # skin resists tearing: a ragged edge
                half = half * (1.0 + 0.7 * (_noise(P, 1.0 / (W * 0.6), off, 3) - 0.5) * 2)
            depth = D * taper * ((1.0 - 0.55 * s) if kind == "cut" else 1.0)  # a slash is deepest where the blade entered
            rr = dist / np.maximum(half, 1e-6)
            if kind != "tear":
                rr = rr * (1.0 + 0.06 * (_noise(P, 1.0 / max(W * 0.5, 0.001), off + 1, 2) - 0.5) * 2)
            inside = (rr < 1.0) & side
            z = depth * np.clip(1.0 - rr * rr, 0, 1) ** 0.6
            if kind == "graze":                                             # parallel scratches along the motion, epidermis gone
                segdir = np.diff(path, axis=0)
                segdir /= np.maximum(np.linalg.norm(segdir, axis=1, keepdims=True), 1e-12)
                lat = np.einsum("ij,ij->i", offv, np.cross(N, segdir[seg]))
                stri = tex.value_noise(np.stack([lat / W * 40, along / W * 0.6, np.zeros_like(lat)], axis=1) + off, 2)
                z = z * (0.35 + 0.9 * stri)
            if kind == "tear":
                for _k in range(int(rng.integers(2, 4))):                   # strands of skin bridge the gap
                    sb = rng.uniform(0.2, 0.8)
                    bw = rng.uniform(0.0008, 0.0018)
                    z = np.where(np.abs(along - sb * L) < bw, z * 0.05, z)
            cuts.append(("path", inside, z, rr, half))
        painted = 0
        for c in cuts:
            if c[0] == "path":
                _, inside, z, rr, half = c
            else:
                _, q, nq, r, dz = c
                dd = np.linalg.norm(P - q, axis=1)
                rr = dd / r
                inside = (rr < 1.0) & ((N @ nq) > 0.1)
                z = dz * np.clip(1.0 - rr * rr, 0, 1) ** 0.6
            # the rim: raised and reddened just outside the opening
            rim = np.exp(-((rr - 1.12) / 0.22) ** 2) * side * (rr > 0.85)
            mr = rim > 0.03
            pt.multiply(ys[mr], xs[mr], (0.93, 0.66, 0.64), rim[mr] * (0.8 if kind == "chop" else 0.55))
            pt.height(ys[mr], xs[mr], 0.00025, rim[mr])
            if kind == "chop":                                              # a chop crushes: bruising around the edges
                cr = np.exp(-((rr - 1.6) / 0.6) ** 2) * side
                mc = cr > 0.03
                pt.multiply(ys[mc], xs[mc], _bruise_tint(1.5), cr[mc] * 0.6)
            m = inside & (z > 0)
            if not m.any():
                continue
            col, rough, names, tops = _layer_at(z[m], fat, muscle)
            if kind == "tear" or kind == "chop":
                col = col * (0.9 + 0.2 * _noise(P[m], 1.0 / 0.003, off + 9, 2))[:, None]
            fatm = names == "fat"                                           # fat is lobulated, not a smooth band
            if fatm.any():
                lob = _noise(P[m][fatm], 1.0 / 0.0025, off + 3, 2)
                col[fatm] = col[fatm] * (0.9 + 0.18 * lob)[:, None]
            musm = names == "muscle"
            if musm.any():                                                  # muscle shows fibre direction
                q = P[m][musm]
                fib = tex.value_noise(np.stack([q @ _frame(n0)[1] * 2500.0, q @ _frame(n0)[0] * 120.0, q[:, 2] * 0], axis=1) + off, 2)
                col[musm] = col[musm] * (0.8 + 0.4 * fib)[:, None]
            edge_w = _smooth01((1.0 - rr[m]) / 0.12)
            pt.colour(ys[m], xs[m], col, edge_w)
            pt.scalar("roughness", ys[m], xs[m], rough, edge_w)
            pt.scalar("metallic", ys[m], xs[m], 0.0, edge_w)
            pt.height(ys[m], xs[m], -z[m], edge_w)
            painted += int(m.sum())
            if a["bleed"] and float(z.max()) > LAYERS[0][1] + 0.0005:
                # superficial cuts do not bleed until the dermis is reached; then blood collects at the lowest point
                low = np.nonzero(m)[0]
                lowest = low[np.argmin(P[low, 2])]
                bleed_pts.append((P[lowest], N[lowest], float(z.max())))
                # blood wells up along the whole floor of the cut, deepest and darkest at the low end; the walls stay visible
                floor_z = LAYERS[0][1] + LAYERS[1][1] + 0.0012
                low_end = np.clip((np.percentile(P[m, 2], 60) - P[:, 2]) / max(float(np.ptp(P[m, 2])), 1e-6) * 2.5, 0, 1)
                fill = m & (z > floor_z * (1.0 - 0.5 * low_end))
                bw = (0.75 + 0.2 * low_end[fill]) * _smooth01((z[fill] - floor_z * (1.0 - 0.5 * low_end[fill])) / 0.0008)
                pt.colour(ys[fill], xs[fill], np.array(BLOOD["red2"]) * 0.85, bw)
                pt.scalar("roughness", ys[fill], xs[fill], 0.06, bw)
        out.update(layers_reached=_reached(max([float(np.max(c[2])) if c[0] == "path" else c[4] for c in cuts] or [0.0]), fat, muscle),
                   depth=D, width=W, length=round(L, 4))
        if kind == "stab":                                                  # the guard hits the skin: a small bruise at the hilt line
            mid = path.mean(axis=0)
            _bruise(pt, ys, xs, P, mid, n0, (path[-1] - path[0]) if L else None, W * 2.2, max(1.0, L / (W * 4.4)), 1.0, 0.55, off + 1)
        if painted == 0:
            raise ToolError("PAINT_MISSED", "The wound touched no texels of %r" % o.name,
                            hint="One texel is %.4g m here; a wound needs a width of at least %.4g m. Raise texture_size for small wounds." % (pt.texel, pt.texel * 3))
    pt.commit()
    if bleed_pts:
        # a run of blood from the lowest point of the opening, longer the deeper the wound
        deepest = max(bleed_pts, key=lambda b: b[2])
        run_len = min(0.12, 0.015 + deepest[2] * 3.0)
        try:
            r = core.run("blood_paint", object=o.name, points=[[float(v) for v in deepest[0]]], pattern="drip",
                         state="wet" if (days or 0) < 0.05 else "tacky", surface="skin", size=max(pt.texel * 2.5, min(0.004, W * 0.5)),
                         length=run_len, seed=int(a["seed"]) + 1, texture_size=a["texture_size"])
            out["blood_run_m"] = round(run_len, 3)
            out["blood_texels"] = r["texels"]
        except ToolError:
            pass
    return pt.report(kind=kind, **out)


def _bruise_stage(days):
    for lim, name in ((1, "red-pink"), (3, "dark blue-violet"), (6, "blue-purple"), (10, "green"), (14, "yellow"), (20, "fading yellow-brown")):
        if days <= lim:
            return name
    return "gone"


def _reached(z, fat, muscle):
    tops = np.concatenate([[0.0], np.cumsum([l[1] if l[1] is not None else (fat if l[0] == "fat" else muscle) for l in LAYERS])])
    return [LAYERS[i][0] for i in range(len(LAYERS)) if z > tops[i] + 1e-6]


# --------------------------------------------------------------------------- grime

HEAT_BANDS = [  # (outer edge as a share of the radius, colour as seen on screen): hottest at the centre
    (0.15, (0.62, 0.63, 0.65)),   # grey, 332 C and up
    (0.30, (0.62, 0.74, 0.86)),   # light blue, about 321 C
    (0.45, (0.38, 0.50, 0.80)),   # blue, 280-300 C
    (0.60, (0.60, 0.42, 0.64)),   # purple, 260-280 C
    (0.78, (0.68, 0.50, 0.34)),   # brown, 240-270 C
    (1.00, (0.87, 0.75, 0.50)),   # straw, 200-240 C
]
FILM_WORDS = ("blued", "parker", "phosphate", "anodi", "cerakote", "paint", "coat", "finish", "enamel", "lacquer")


def _vertex_concavity(o):
    """Per face: positive where the surface is concave (crevices, inside corners), negative on convex edges."""
    me = o.data
    nv = len(me.vertices)
    co = np.empty(nv * 3)
    me.vertices.foreach_get("co", co)
    M = np.array(o.matrix_world)
    co = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    vn = np.empty(nv * 3)
    me.vertex_normals.foreach_get("vector", vn)
    vn = vn.reshape(-1, 3) @ np.linalg.inv(M[:3, :3])
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    ev = np.empty(len(me.edges) * 2, dtype=np.int64)
    me.edges.foreach_get("vertices", ev)
    ev = ev.reshape(-1, 2)
    d = co[ev[:, 1]] - co[ev[:, 0]]
    ln = np.maximum(np.linalg.norm(d, axis=1), 1e-12)
    acc, cnt = np.zeros(nv), np.zeros(nv)
    np.add.at(acc, ev[:, 0], np.einsum("ij,ij->i", d, vn[ev[:, 0]]) / ln)
    np.add.at(acc, ev[:, 1], np.einsum("ij,ij->i", -d, vn[ev[:, 1]]) / ln)
    np.add.at(cnt, ev[:, 0], 1)
    np.add.at(cnt, ev[:, 1], 1)
    cv = acc / np.maximum(cnt, 1)
    lv = np.empty(len(me.loops), dtype=np.int64)
    me.loops.foreach_get("vertex_index", lv)
    st = np.empty(len(me.polygons), dtype=np.int64)
    me.polygons.foreach_get("loop_start", st)
    tot = np.empty(len(me.polygons), dtype=np.int64)
    me.polygons.foreach_get("loop_total", tot)
    if not len(st):
        return np.zeros(0)
    return np.add.reduceat(cv[lv], st) / np.maximum(tot, 1)


@tool("grime_paint")
def grime_paint(a):
    o = core.get_obj(a, mesh=True)
    kind, where = a["kind"], a["where"]
    pt = _Painter(o, a["texture_size"], near=(a.get("points") or [None])[0])
    rng = np.random.default_rng(int(a["seed"]))
    off = rng.uniform(0, 100, 3)
    amount = float(a["amount"])
    pts = [np.array(p, dtype=np.float64) for p in (a.get("points") or [])]
    needs_points = kind in ("carbon", "soot", "heat_tint", "sweat", "oil", "hand_wear")
    if needs_points or (pts and where == "auto"):
        where = "points"
    if where == "points" and not pts:
        raise ToolError("MISSING_ARGUMENT", "%s needs points: where it comes from (%s)" % (kind, {
            "carbon": "the muzzle, gas block, ejection port", "soot": "the fire or the burn", "heat_tint": "the hottest spot: muzzle, chamber",
            "sweat": "forehead, upper lip, temples", "oil": "contact points and moving parts", "hand_wear": "where the hands hold it"}.get(kind, "positions on the surface")))
    lo_b, hi_b = core.world_bbox([o])
    lo_b, hi_b = np.array(lo_b), np.array(hi_b)
    size_obj = float(np.max(hi_b - lo_b))
    radius = float(a["radius"]) if a.get("radius") else max(0.02, size_obj * 0.15)
    if where == "points":
        allp = np.array([_surface_at(o, p)[0] for p in pts])
        ys, xs = pt.region(allp.min(axis=0) - radius * 1.3, allp.max(axis=0) + radius * 1.3)
    else:
        ys, xs = np.nonzero(pt.valid)
    if not len(ys):
        raise ToolError("PAINT_MISSED", "No texels of %r near the points" % o.name, hint="The object spans %s." % core.bbox_dict([o]))
    P, N = pt.P[ys, xs], pt.N[ys, xs]
    # where it collects
    if where == "points":
        d = np.min(np.stack([np.linalg.norm(P - p, axis=1) for p in allp]), axis=0)
        place = _smooth01((1.0 - d / radius) / 0.6)
    elif where == "all":
        place = np.ones(len(P))
    else:
        up = np.clip(N[:, 2], 0.0, 1.0)
        low = 1.0 - (P[:, 2] - lo_b[2]) / max(hi_b[2] - lo_b[2], 1e-9)
        conc = _vertex_concavity(o)
        cv = np.zeros((pt.h, pt.w))
        cv[pt.valid] = conc[pt.tm["face"][pt.valid]] if len(conc) else 0.0
        cv = tex.soften(cv, pt.valid, max(2.0, pt.w / 256.0))[ys, xs]
        s = max(1e-6, float(np.percentile(np.abs(cv), 90)))
        concave = np.clip(cv / s, 0.0, 1.0)
        convex = np.clip(-cv / s, 0.0, 1.0)
        place = {"dust": up ** 1.5 * (0.7 + 0.6 * concave), "mud": np.clip(low ** 2.2 * 1.3 + concave * 0.5, 0, 1) * (low > 0.35),
                 "grime": np.clip(concave * 1.2 + low * 0.35, 0, 1), "rust": np.clip(concave * 1.1 + low ** 2 * 0.6 + convex * 0.3, 0, 1),
                 "wet": np.clip(low * 0.8 + up * 0.4, 0, 1)}.get(kind, np.ones(len(P)))
    big = _noise(P, 1.0 / max(radius * 0.5, 0.004), off, 4)
    fine = _noise(P, 1.0 / max(radius * 0.08, 0.0015), off + 13, 3)
    breakup = np.clip((big - 0.5) * 2.2 + 0.5 + (fine - 0.5) * 0.6, 0.0, 1.0)  # never uniform: patches at two scales
    w = np.clip(place * (0.35 + 0.9 * breakup) * amount * 1.4 - 0.15, 0.0, 1.0)
    out = {}
    if kind == "dust":
        pt.colour(ys, xs, (0.62, 0.58, 0.52), w * 0.75)
        pt.scalar("roughness", ys, xs, 0.95, w)
        pt.scalar("metallic", ys, xs, 0.0, np.clip(w * 1.4, 0, 1) * 0.8)
    elif kind == "mud":
        wet = bool(a["wet"])
        if where == "auto":
            # thrown up from the ground: solid below a ragged line, then flecks above it that thin out with height
            reach = 0.18 + 0.3 * amount
            ragged = (big - 0.5) * 0.12 + (fine - 0.5) * 0.04
            lvl = low - (1.0 - reach) + ragged
            solid = np.clip(lvl / 0.04, 0, 1)
            fleck = _noise(P, 1.0 / max(radius * 0.035, 0.002), off + 21, 2)
            spots = (fleck > 0.70 + 0.25 * np.clip(-lvl / 0.2, 0, 1)) & (lvl > -0.2)
            w = np.clip(solid * (0.8 + 0.2 * fine) + spots * 0.9, 0, 1) * (1.0 - 0.7 * up ** 4)
        thick = np.clip(w * 1.3 - 0.3, 0, 1)
        pt.colour(ys, xs, (0.25, 0.19, 0.13) if wet else (0.43, 0.35, 0.26), w)
        pt.scalar("roughness", ys, xs, 0.32 if wet else 0.92, w)
        pt.scalar("metallic", ys, xs, 0.0, np.clip(w * 1.5, 0, 1))
        pt.height(ys, xs, 0.0008 * thick, w)
        if not wet:                                                         # dries light grey-brown and cracks where thick
            cr = _cracks(P, 1.0 / max(radius * 0.12, 0.004), off + 2) * (thick > 0.5)
            pt.colour(ys, xs, (0.27, 0.21, 0.15), cr * 0.8)
            pt.height(ys, xs, -0.0008, cr)
    elif kind == "grime":
        pt.multiply(ys, xs, (0.62, 0.55, 0.47), w)                          # browner than a shadow
        cur = pt.read_scalar("roughness", ys, xs)
        pt.scalar("roughness", ys, xs, np.clip(cur + 0.15, 0, 1), w)
    elif kind in ("carbon", "soot"):
        streak = _noise(P * np.array([1.0, 1.0, 0.25]), 1.0 / max(radius * 0.15, 0.002), off + 4, 3)
        ww = np.clip(w * (0.6 + 0.8 * streak), 0, 1)
        pt.colour(ys, xs, (0.13, 0.12, 0.115), ww * 0.9)
        pt.scalar("roughness", ys, xs, 0.55 if kind == "carbon" else 0.9, ww)    # carbon fouling is greasy, soot dry
        pt.scalar("metallic", ys, xs, 0.0, np.clip(ww * 1.3 - 0.3, 0, 1))
    elif kind == "heat_tint":
        d = np.min(np.stack([np.linalg.norm(P - p, axis=1) for p in allp]), axis=0) / radius
        d = d * (1.0 + 0.12 * (big - 0.5) * 2)
        col = np.zeros((len(P), 3))
        wt = np.zeros(len(P))
        prev = 0.0
        for edge, c in HEAT_BANDS:                                          # colours in order along the temperature gradient: bands
            m = (d >= prev) & (d < edge)
            col[m] = c
            wt[m] = 1.0
            prev = edge
        wt = wt * _smooth01((1.0 - d) / 0.2) * amount
        k = 3
        col = np.stack([tex.soften(_scatter(pt, ys, xs, col[:, i]), pt.valid, k)[ys, xs] for i in range(3)], axis=1)
        pt.colour(ys, xs, col, wt * 0.8)
        out["bands"] = ["grey 332 C+", "light blue 321 C", "blue 280-300 C", "purple 260-280 C", "brown 240-270 C", "straw 200-240 C"]
    elif kind == "wet":
        dark = 0.62 + 0.2 * fine
        pt.multiply(ys, xs, np.stack([dark] * 3, axis=1), w)                # darker, unevenly
        pt.scalar("roughness", ys, xs, 0.2, w)
    elif kind == "sweat":
        fld = _Field(P, rng, 0.08)
        area = float(len(P)) * pt.texel ** 2
        for _k in range(int(min(400, area / (math.pi * 0.0025 ** 2) * amount))):
            i = int(rng.integers(len(P)))
            if place[i] < 0.3:
                continue
            fld.ellipse(P[i], N[i], None, rng.uniform(0.00015, 0.0015))     # beads 0.3-3 mm
        b = _coverage(fld.F, 0.4)
        ring = np.exp(-((np.clip(fld.F, -1, 1) - 0.05) / 0.08) ** 2)
        cur = pt.read_scalar("roughness", ys, xs)
        pt.scalar("roughness", ys, xs, np.clip(cur - 0.15, 0.08, 1), place * 0.8)  # a thin oily film around the beads
        pt.scalar("roughness", ys, xs, 0.05, b)
        pt.height(ys, xs, 0.0003 * np.clip(fld.F, 0, 1) ** 0.5, b)
        pt.multiply(ys, xs, (0.85, 0.82, 0.8), ring * 0.5)
        out["beads"] = fld.count
    elif kind == "oil":
        pt.multiply(ys, xs, (0.80, 0.78, 0.74), w)
        pt.scalar("roughness", ys, xs, 0.22, w)
    elif kind == "rust":
        drip = _noise(P * np.array([1.0, 1.0, 0.18]), 1.0 / max(radius * 0.2, 0.003), off + 7, 3)   # rust runs down with water
        wr = np.clip(w * (0.6 + 0.7 * drip), 0, 1)
        core_ = _smooth01((wr - 0.55) / 0.25)
        mid = _smooth01((wr - 0.3) / 0.2) * (1 - core_)
        halo = _smooth01((wr - 0.1) / 0.2) * (1 - mid - core_)
        pt.colour(ys, xs, (0.62, 0.36, 0.20), halo * 0.45)                 # a thin orange stain, the metal still shows
        pt.colour(ys, xs, (0.55, 0.27, 0.11), mid)
        pt.colour(ys, xs, (0.29, 0.14, 0.07), core_)
        pt.scalar("metallic", ys, xs, 0.0, np.clip(mid + core_ + halo * 0.3, 0, 1))   # rust is not metal
        pt.scalar("roughness", ys, xs, 0.72, mid)
        pt.scalar("roughness", ys, xs, 0.88, core_)
        pt.height(ys, xs, 0.0004 * core_ * (0.6 + 0.8 * fine), core_)
        out["zones"] = {"stain": int((halo > 0.1).sum()), "rust": int((mid > 0.1).sum()), "crust": int((core_ > 0.1).sum())}
    elif kind == "hand_wear":
        # a hand touches one side more than the other and the thumb sits in one place: never an even band
        lop = np.clip(0.25 + 1.1 * big, 0, 1)
        ww = np.clip(place * lop * amount * 1.2, 0, 1)
        cur = pt.read_scalar("roughness", ys, xs)
        pt.scalar("roughness", ys, xs, np.clip(cur - 0.17, 0.06, 1), ww)    # polished: roughness drops 0.1-0.2
        pt.multiply(ys, xs, (0.9, 0.89, 0.87), ww * 0.6)                    # and darkened by skin oil
        band = max(0.002, 0.012 * radius / 0.1)                            # the finish goes first within a few mm of an edge
        ed = _edge_distance(o, pt.tm["pos"][ys, xs], band)
        convex = np.clip(1.0 - ed / band, 0, 1) ** 1.5 * (0.5 + 1.0 * fine)
        filmed = any(wd in pt.mat.name.lower() for wd in FILM_WORDS) or float(pt.read_scalar("metallic", ys, xs).mean()) < 0.5 and any(
            wd in (o.name + pt.mat.name).lower() for wd in ("steel", "metal", "gun", "slide", "receiver", "barrel", "rail"))
        if filmed:                                                          # the finish wears through to bright steel at the high points
            bare = np.clip(ww * convex * 1.6 - 0.35, 0, 1)
            pt.colour(ys, xs, (0.73, 0.73, 0.74), bare)
            pt.scalar("metallic", ys, xs, 1.0, bare)
            pt.scalar("roughness", ys, xs, 0.25, bare)
            out["bare_metal_texels"] = int((bare > 0.2).sum())
    painted = int((pt.touched[ys, xs]).sum())
    if not painted:
        raise ToolError("NOTHING_PAINTED", "Nothing collected: the %s placement found no place on %r" % (kind, o.name),
                        hint="Raise amount, or use where=points with points and radius, or where=all.")
    pt.commit()
    return pt.report(kind=kind, where=where, radius=round(radius, 4), **out)


def _scatter(pt, ys, xs, vals):
    full = np.zeros((pt.h, pt.w))
    full[ys, xs] = vals
    return full
