"""0.9.0 tools (wear): apply_wear makes a clean model look used by putting wear where it naturally happens.

Masks come from the geometry (convex edges, cavities, upward faces, low ground) and are written as colour attributes.
The materials then read those attributes through noise, so wear appears in patches: paint lifts on edges (to bare
metal for painted metal), dirt collects in creases and near the ground, dust sits on upward faces, rust grows in
cavities and streaks down metal, scratches are thin lines that polish the surface.
"""
import random
import re

import bmesh
import bpy
import numpy as np

from . import core
from .core import ToolError, rnd, tool

FRAME = "MF Wear"
ATTRS = {"edge": "mf_edge", "cavity": "mf_cavity", "up": "mf_up", "low": "mf_low"}
CHANNELS = ("Base Color", "Roughness", "Metallic")
BARE_METAL = (0.6, 0.6, 0.62)                 # linear: bright metal under paint (in the F0 band of raw metal)
DUST_SRGB = (190, 184, 172)
RUST_SRGB = (120, 60, 30)
DIRT_SRGB = (70, 62, 52)
METAL_WORDS = {"metal", "metallic", "steel", "iron", "alumin", "aluminium", "aluminum", "car", "vehicle", "armor", "armour"}
PAINT_WORDS = {"paint", "painted", "enamel"}
PAINTED_PRESETS = ("painted_metal", "car_paint")


# --------------------------------------------------------------------------- targets and geometry

def _targets(names):
    if names:
        return [core.get_obj(n, mesh=True) for n in names]
    vl = core.view_layer()
    sel = [o for o in core.scene_objects() if o.type == "MESH" and not o.hide_render and o.select_get(view_layer=vl)]
    return sel or core.get_objs(None)


def _coords(me):
    nv = len(me.vertices)
    buf = np.empty(nv * 3, dtype=np.float32)
    me.vertices.foreach_get("co", buf)
    return buf.reshape(nv, 3).astype(np.float64)


def _edge_quantile(me, co, q):
    """Edge length at quantile q. The 75th percentile, not the median: a bevelled box has mostly short bevel edges,
    and its median would hide the big flat faces that smear the masks."""
    ne = len(me.edges)
    if ne == 0:
        return 0.0
    ev = np.empty(ne * 2, dtype=np.int32)
    me.edges.foreach_get("vertices", ev)
    ev = ev.reshape(-1, 2)
    return float(np.percentile(np.linalg.norm(co[ev[:, 0]] - co[ev[:, 1]], axis=1), q))


def _cuts_for(me, median, size):
    """Cuts per edge so the typical edge becomes about 1% of the object's size (capped at 150k faces)."""
    target = 0.01 * size
    if median <= target or median <= 0:
        return 0
    cuts = int(np.ceil(median / target)) - 1
    while cuts > 1 and len(me.polygons) * (cuts + 1) ** 2 > 150000:
        cuts -= 1
    return cuts


def _subdivide(me, cuts):
    """Add edge cuts with no smoothing: the surface stays exactly where it is."""
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=cuts, use_grid_fill=True)
    bm.to_mesh(me)
    bm.free()
    me.update()


def _norm_pos(x):
    """Scale by the 95th percentile of the real (not noise) positive values, clamp to 0..1."""
    # below 0.02 is numerical noise on flat faces (or a shallow bend); the floor keeps noise from scaling up
    x = np.where(x > 0.02, x, 0.0)
    pos = x[x > 0.0]
    if pos.size == 0:
        return np.zeros_like(x)
    scale = max(float(np.percentile(pos, 95)), 0.1)
    return np.clip(x / scale, 0.0, 1.0)


def _soft(x):
    """Only the strongest features reach full strength; the rest fades out (a smoothstep from 0.3 to 1)."""
    t = np.clip((x - 0.3) / 0.7, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def smooth_mask(m, neighbour_mean):
    return 0.5 * m + 0.5 * neighbour_mean(m)


def _analyse(obj, me, co):
    """Per-vertex masks from the base mesh (numpy). Returns the arrays plus the coarse flag."""
    nv = len(co)
    ne = len(me.edges)
    ev = np.empty(ne * 2, dtype=np.int32)
    if ne:
        me.edges.foreach_get("vertices", ev)
    ev = ev.reshape(-1, 2)
    deg = np.bincount(ev.ravel(), minlength=nv).astype(np.float64) if ne else np.zeros(nv)
    degc = np.maximum(deg, 1.0)

    def neighbour_mean(vals):
        acc = np.zeros((nv,) + vals.shape[1:])
        if ne:
            np.add.at(acc, ev[:, 0], vals[ev[:, 1]])
            np.add.at(acc, ev[:, 1], vals[ev[:, 0]])
        return acc / degc.reshape((nv,) + (1,) * (vals.ndim - 1))

    nrm = np.empty(nv * 3, dtype=np.float32)
    me.vertex_normals.foreach_get("vector", nrm)
    nrm = nrm.reshape(nv, 3).astype(np.float64)

    # curvature: where the neighbours sit relative to the surface normal (per vertex, so it is scale free).
    # Positive = cavity (neighbours lie above the surface), negative = convex edge or corner.
    mean_nb = neighbour_mean(co)
    elen = np.linalg.norm(co[ev[:, 0]] - co[ev[:, 1]], axis=1) if ne else np.zeros(0)
    esum = np.zeros(nv)
    if ne:
        np.add.at(esum, ev[:, 0], elen)
        np.add.at(esum, ev[:, 1], elen)
    mean_el = np.maximum(esum / degc, 1e-9)
    curv = np.einsum("ij,ij->i", mean_nb - co, nrm) / mean_el
    curv[deg == 0] = 0.0

    def neighbour_max(vals):
        acc = vals.copy()
        if ne:
            np.maximum.at(acc, ev[:, 0], vals[ev[:, 1]])
            np.maximum.at(acc, ev[:, 1], vals[ev[:, 0]])
        return acc

    # dilate by one ring: a line one vertex wide becomes about 2-3% of the object, not a sub-pixel thread
    edge = _soft(neighbour_max(_norm_pos(-curv)))
    cavity = _soft(neighbour_max(_norm_pos(curv)))

    # world space: facing up, and height above the lowest point of the object
    mw = np.array(obj.matrix_world, dtype=np.float64)
    try:
        nmat = np.linalg.inv(mw[:3, :3]).T
    except np.linalg.LinAlgError:
        nmat = np.eye(3)
    nw = nrm @ nmat.T
    nw /= np.maximum(np.linalg.norm(nw, axis=1, keepdims=True), 1e-9)
    up = np.clip(nw[:, 2], 0.0, 1.0)
    wz = (co @ mw[:3, :3].T + mw[:3, 3])[:, 2]
    span = float(wz.max() - wz.min()) if nv else 0.0
    t = (wz - wz.min()) / span if span > 1e-9 else np.zeros(nv)
    low = np.clip((0.3 - t) / 0.15, 0.0, 1.0)     # full in the bottom 15%, gone by 30% of the height

    maxdim = float((co.max(axis=0) - co.min(axis=0)).max()) if nv else 0.0
    return {"edge": edge, "cavity": cavity, "up": up, "low": low, "maxdim": maxdim}


def _write_masks(me, arrs):
    nv = len(me.vertices)
    for key, name in ATTRS.items():
        if name in me.color_attributes:
            me.color_attributes.remove(me.color_attributes[name])
        at = me.color_attributes.new(name=name, type="FLOAT_COLOR", domain="POINT")
        rgba = np.ones((nv, 4), dtype=np.float32)
        rgba[:, 0:3] = arrs[key].astype(np.float32)[:, None]      # grey, so Factor, Color and any channel agree
        at.data.foreach_set("color", rgba.ravel())


def _drop_masks(me):
    for name in ATTRS.values():
        if name in me.color_attributes:
            me.color_attributes.remove(me.color_attributes[name])


# --------------------------------------------------------------------------- material network

def _tokens(s):
    return set(re.findall(r"[a-z]+", s.lower()))


def _painted_metal(mat):
    if mat.get("mf_preset") in PAINTED_PRESETS:
        return True
    toks = _tokens(mat.name)
    return bool(toks & PAINT_WORDS) and bool(toks & METAL_WORDS)


def _used_outside(mat, names):
    """True when a mesh object that is not being worn also uses this material (checkpoints do not count)."""
    for ob in bpy.data.objects:
        if ob.name.startswith(core.SNAP_PREFIX) or ob.name in names:
            continue                                  # checkpoint snapshots hold references too
        if ob.type == "MESH" and any(s.material is mat for s in ob.material_slots):
            return True
    return False


def _principled(nt):
    return next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)


def _wear_frame(nt):
    return next((n for n in nt.nodes if n.type == "FRAME" and (n.name == FRAME or n.label == FRAME)), None)


class _Net:
    """Builds the wear nodes inside one labelled frame, so a second call finds and replaces them."""

    def __init__(self, nt, frame, x0, y0, rng):
        self.nt, self.frame, self.x0, self.y0 = nt, frame, x0, y0
        self.count = 0
        self.rng = rng

    def new(self, kind):
        n = self.nt.nodes.new(kind)
        n.parent = self.frame
        n.location = (self.x0 - 210 * (self.count // 7), self.y0 - 130 * (self.count % 7))
        self.count += 1
        return n

    def rgb(self, c):
        n = self.new("ShaderNodeRGB")
        n.outputs[0].default_value = (float(c[0]), float(c[1]), float(c[2]), 1.0)
        return n.outputs[0]

    def value(self, v):
        n = self.new("ShaderNodeValue")
        n.outputs[0].default_value = float(v)
        return n.outputs[0]

    def math(self, op, *args):
        n = self.new("ShaderNodeMath")
        n.operation = op
        for i, a in enumerate(args):
            if isinstance(a, (int, float)):
                n.inputs[i].default_value = float(a)
            else:
                self.nt.links.new(a, n.inputs[i])
        return n.outputs[0]

    def mix_float(self, a, b, t):
        """a + (b - a) * t"""
        return self.math("ADD", a, self.math("MULTIPLY", self.math("SUBTRACT", b, a), t))

    def mix_color(self, a, b, t):
        n = self.new("ShaderNodeMixRGB")
        n.blend_type = "MIX"
        n.use_clamp = True
        if isinstance(t, (int, float)):
            n.inputs[0].default_value = float(t)
        else:
            self.nt.links.new(t, n.inputs[0])
        for idx, v in ((1, a), (2, b)):
            if isinstance(v, tuple):
                n.inputs[idx].default_value = (v[0], v[1], v[2], 1.0)
            else:
                self.nt.links.new(v, n.inputs[idx])
        return n.outputs[0]

    def clamp01(self, x):
        return self.ramp(x, 0.0, 1.0)

    def attribute(self, name):
        n = self.new("ShaderNodeAttribute")
        n.attribute_type = "GEOMETRY"
        n.attribute_name = name
        return n.outputs["Factor"]

    def ramp(self, x, lo, hi):
        mr = self.new("ShaderNodeMapRange")
        mr.clamp = True
        self.nt.links.new(x, mr.inputs[0])
        mr.inputs[1].default_value = lo
        mr.inputs[2].default_value = hi
        mr.inputs[3].default_value = 0.0
        mr.inputs[4].default_value = 1.0
        return mr.outputs[0]

    def noise_patch(self, coords, scale, lo, hi):
        """Object-space noise through a ramp: 0 where the noise is low, 1 inside the patches where it is high.
        Each patch gets its own offset in the noise field (drawn from the seed), so the layers do not line up."""
        mp = self.new("ShaderNodeMapping")
        mp.inputs["Location"].default_value = tuple(self.rng.uniform(0.0, 40.0) for _ in range(3))
        mp.inputs["Scale"].default_value = tuple(float(x) for x in scale)
        self.nt.links.new(coords, mp.inputs["Vector"])
        nz = self.new("ShaderNodeTexNoise")
        nz.inputs["Detail"].default_value = 6.0
        nz.inputs["Roughness"].default_value = 0.55
        self.nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
        return self.ramp(nz.outputs[0], lo, hi)


def _remove_wear(nt, P):
    """Take the MF Wear network out and put back the links it replaced."""
    frame = _wear_frame(nt)
    if frame is None:
        for ch in CHANNELS:
            P.pop("mf_src %s" % ch, None)
        return False
    mine = [n for n in nt.nodes if n.parent == frame]
    kept = {}
    for ch in CHANNELS:
        key = "mf_src %s" % ch
        sock = P.inputs[ch]
        if sock.is_linked and sock.links[0].from_node in mine and key in P:
            kept[ch] = P[key]
        P.pop(key, None)
    for n in mine:
        nt.nodes.remove(n)
    nt.nodes.remove(frame)
    for ch, ref in kept.items():
        sock = P.inputs[ch]
        if sock.is_linked:
            continue
        node_name, ident = ref.split("|", 1)
        src = nt.nodes.get(node_name)
        out = next((o for o in src.outputs if o.identifier == ident), None) if src else None
        if out is not None:
            nt.links.new(out, sock)
    return True


def _rebuild_material(mat, opts):
    """Replace the MF Wear network of one material. Returns what was done."""
    if not mat.use_nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    P = _principled(nt)
    if P is None:
        return {"material": mat.name, "changed": False, "note": "no Principled BSDF, left alone"}
    had = _remove_wear(nt, P)
    active = {k: v for k, v in opts["layers"].items() if v > 0}
    if not active:
        return {"material": mat.name, "changed": had, "layers": []}

    painted = _painted_metal(mat)
    metal_default = float(P.inputs["Metallic"].default_value)
    metal_linked = P.inputs["Metallic"].is_linked
    metal_ok = metal_default >= 0.5 or metal_linked or painted
    # paint over metal: edges lift to bare metal (only for a dielectric paint with no explicit edge colour)
    reveal = painted and opts["edge_rgb"] is None and "edge" in active and not metal_linked and metal_default < 0.5
    rust = active.get("rust", 0.0) if metal_ok else 0.0
    skipped = ["rust"] if ("rust" in active and not metal_ok) else []

    # remember where each channel comes from, so the next call can restore it
    for ch in CHANNELS:
        sock = P.inputs[ch]
        if sock.is_linked:
            lk = sock.links[0]
            P["mf_src %s" % ch] = "%s|%s" % (lk.from_node.name, lk.from_socket.identifier)

    frame = nt.nodes.new("NodeFrame")
    frame.name = FRAME
    frame.label = FRAME
    net = _Net(nt, frame, P.location.x - 260, P.location.y + 200, opts["rng"])

    def start(ch):
        sock = P.inputs[ch]
        if sock.is_linked:
            return sock.links[0].from_socket
        if ch == "Base Color":
            return net.rgb(sock.default_value[:3])
        return net.value(sock.default_value)

    s = opts["noise"]                       # noise frequency per metre of this object
    coords = net.new("ShaderNodeTexCoord").outputs["Object"]
    col = start("Base Color")
    rough = start("Roughness")
    metal = start("Metallic") if (reveal or rust > 0) else None
    lay = []

    if "edge" in active:
        m = net.attribute(ATTRS["edge"])
        patch = net.noise_patch(coords, (s * 1.5,) * 3, 0.38, 0.62)
        f = net.math("MULTIPLY", net.math("MULTIPLY", m, patch), active["edge"])
        if opts["edge_rgb"] is not None:
            edge_col = net.rgb(opts["edge_rgb"])
        elif reveal:
            edge_col = net.rgb(BARE_METAL)
        else:
            hs = net.new("ShaderNodeHueSaturation")
            hs.inputs["Saturation"].default_value = 0.35
            hs.inputs["Value"].default_value = 1.3
            nt.links.new(col, hs.inputs["Color"])
            edge_col = hs.outputs["Color"]
        col = net.mix_color(col, edge_col, f)
        if reveal:
            metal = net.mix_float(metal, 1.0, f)
            rough = net.mix_float(rough, 0.3, f)
        else:
            rough = net.math("ADD", rough, net.math("MULTIPLY", f, -0.12))
        lay.append("edge")

    if "scratches" in active:
        line = net.noise_patch(coords, (s * 0.7, s * 16.0, s * 0.7), 0.62, 0.68)
        f = net.math("MULTIPLY", line, active["scratches"])
        rough = net.math("ADD", rough, net.math("MULTIPLY", f, -0.25))
        lay.append("scratches")

    if "dirt" in active:
        m = net.clamp01(net.math("ADD", net.attribute(ATTRS["cavity"]), net.attribute(ATTRS["low"])))
        patch = net.noise_patch(coords, (s * 0.9,) * 3, 0.2, 0.8)
        f = net.math("MULTIPLY", net.math("MULTIPLY", m, net.math("ADD", net.math("MULTIPLY", patch, 0.5), 0.5)),
                     active["dirt"])
        col = net.mix_color(col, opts["dirt_rgb"], f)
        rough = net.math("ADD", rough, net.math("MULTIPLY", f, 0.15))
        lay.append("dirt")

    if "dust" in active:
        up = net.ramp(net.attribute(ATTRS["up"]), 0.55, 0.95)
        patch = net.noise_patch(coords, (s * 0.5,) * 3, 0.3, 0.7)
        f = net.math("MULTIPLY", net.math("MULTIPLY", up, patch), active["dust"])
        col = net.mix_color(col, opts["dust_rgb"], f)
        rough = net.math("ADD", rough, net.math("MULTIPLY", f, 0.1))
        lay.append("dust")

    if rust > 0:
        m = net.clamp01(net.math("ADD", net.math("ADD", net.math("MULTIPLY", net.attribute(ATTRS["cavity"]), 0.6),
                                                net.math("MULTIPLY", net.attribute(ATTRS["low"]), 0.6)),
                                net.math("MULTIPLY", net.attribute(ATTRS["edge"]), 0.4)))
        # scale stretched along z: long downward streaks
        streak = net.noise_patch(coords, (s * 1.5, s * 1.5, s * 0.25), 0.36, 0.66)
        f = net.math("MULTIPLY", net.math("MULTIPLY", m, streak), rust * 0.85)
        col = net.mix_color(col, opts["rust_rgb"], f)
        rough = net.mix_float(rough, 0.9, f)
        metal = net.mix_float(metal, 0.0, f)
        lay.append("rust")

    rough = net.clamp01(rough)
    for lk in list(P.inputs["Base Color"].links):
        nt.links.remove(lk)
    nt.links.new(col, P.inputs["Base Color"])
    for lk in list(P.inputs["Roughness"].links):
        nt.links.remove(lk)
    nt.links.new(rough, P.inputs["Roughness"])
    if metal is not None:
        metal = net.clamp01(metal)
        for lk in list(P.inputs["Metallic"].links):
            nt.links.remove(lk)
        nt.links.new(metal, P.inputs["Metallic"])
    return {"material": mat.name, "changed": True, "layers": lay, "reveal_metal": reveal,
            "rust_on": rust > 0, "skipped": skipped}


# --------------------------------------------------------------------------- the tool

def _linear(c):
    return tuple(core.to_linear([float(v) for v in list(c)[:3]] + [1.0])[:3])


@tool("apply_wear")
def apply_wear(a):
    objs = _targets(a.get("objects"))
    mode = a["subdivide_for_masks"]
    raw = {"edge": float(a["edge_wear"]), "dirt": float(a["dirt"]), "dust": float(a["dust"]),
           "rust": float(a["rust"]), "scratches": float(a["scratches"])}
    # the amount is the share of the full effect; edge and dirt get a gain so the default reads at a glance
    gain = {"edge": 2.0, "dirt": 1.5, "dust": 1.0, "rust": 1.0, "scratches": 1.0}
    layers = {k: min(1.0, v * gain[k]) for k, v in raw.items()}
    any_active = any(v > 0 for v in raw.values())
    edge_rgb = _linear(a["edge_color"]) if a.get("edge_color") else None
    dirt_rgb = _linear(a["dirt_color"]) if a.get("dirt_color") else _linear([v / 255.0 for v in DIRT_SRGB])
    dust_rgb = _linear([v / 255.0 for v in DUST_SRGB])
    rust_rgb = _linear([v / 255.0 for v in RUST_SRGB])
    seed = int(a.get("seed", 0))
    names = {o.name for o in objs}
    results = []
    for o in objs:
        me = o.data
        if len(me.vertices) == 0:
            raise ToolError("NO_GEOMETRY", "%r has no vertices" % o.name, hint="Build the mesh first.")
        co = _coords(me)
        size = float((co.max(axis=0) - co.min(axis=0)).max()) or 1e-6
        before_n = len(me.vertices)
        ratio = _edge_quantile(me, co, 75) / size
        coarse = ratio > 0.03
        cuts = 0
        if mode == "always" or (mode == "auto" and coarse):
            cuts = _cuts_for(me, ratio * size, size)
            if cuts > 0:
                _subdivide(me, cuts)
                co = _coords(me)
        subdivided = cuts > 0
        arrs = _analyse(o, me, co)
        if any_active:
            _write_masks(me, arrs)
        else:
            _drop_masks(me)
        s = 5.0 / max(arrs["maxdim"], 1e-6)
        opts = {"layers": layers, "edge_rgb": edge_rgb, "dirt_rgb": dirt_rgb, "dust_rgb": dust_rgb,
                "rust_rgb": rust_rgb, "noise": s, "rng": random.Random(seed)}
        changed, info, done = 0, [], {}
        for slot in o.material_slots:
            m = slot.material
            if m is None:
                continue
            if m.name in done:
                slot.material = done[m.name]
                continue
            shared_wear = bool(m.node_tree) and _wear_frame(m.node_tree) is not None
            if (any_active or shared_wear) and _used_outside(m, names):
                copy = m.copy()
                copy.name = "%s_%s" % (m.name, o.name)
                done[m.name] = copy
                slot.material = copy
                m = copy
            else:
                done[m.name] = m
            r = _rebuild_material(m, opts)
            changed += 1 if r.get("changed") else 0
            info.append(r)
        results.append({
            "object": o.name, "vertices": len(me.vertices), "vertices_before": before_n,
            "subdivided": subdivided, "coarse": coarse, "edge_ratio": rnd(ratio, 4),
            "masks": list(ATTRS.values()) if any_active else [], "materials_changed": changed,
            "mask_means": {name: rnd(float(arrs[k].mean())) for k, name in ATTRS.items()},
            "materials": info})
    if not results:
        raise ToolError("NO_OBJECTS", "No mesh objects to wear", hint="Pass objects, or create a mesh first.")
    note = ("Masks come from the base mesh, not the modifier result. subdivide_for_masks=auto adds edge cuts (surface "
            "unchanged) to coarse meshes, so wear follows every edge; never keeps the vertex count and masks smear "
            "across big faces.")
    return {"objects": results, "layers": {k: rnd(v) for k, v in raw.items()},
            "subdivide_for_masks": mode, "seed": seed, "note": note}
