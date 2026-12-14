"""Ready-made looks: realistic procedural materials in one call, and a detailed wheel.

A plain single-colour material is the commonest reason a finished model reads as primitive. material_preset builds a
node material with the variation a real surface has (grain, wear, fine bump, clearcoat), sized to the object.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

from . import checkpoints, core
from .core import ToolError, rnd, tool

# preset: (default colour as seen on screen, short description)
PRESETS = {
    "wood": ((0.45, 0.27, 0.13), "wood with grain along the part's long axis"),
    "car_paint": ((0.70, 0.05, 0.04), "glossy paint under a clear coat"),
    "painted_metal": ((0.85, 0.80, 0.66), "satin enamel paint with slight unevenness"),
    "chrome": ((0.92, 0.92, 0.93), "mirror-bright metal"),
    "brushed_metal": ((0.72, 0.72, 0.74), "metal with fine brushing lines"),
    "worn_metal": ((0.36, 0.35, 0.34), "dark iron or steel with patchy wear"),
    "brass": ((0.86, 0.66, 0.30), "warm yellow metal, slightly tarnished"),
    "rubber": ((0.17, 0.17, 0.17), "matte black rubber"),        # real black rubber is about sRGB 40-55, not 0
    "plastic": ((0.80, 0.80, 0.78), "smooth moulded plastic"),
    "bakelite": ((0.20, 0.10, 0.05), "dark glossy vintage plastic with faint marbling"),
    "glass": ((0.05, 0.08, 0.10), "dark tinted glass, glossy, as in car windows"),
    "clear_glass": ((0.95, 0.97, 0.98), "see-through glass"),
    "ceramic": ((0.92, 0.90, 0.84), "glazed ceramic"),
    "fabric": ((0.20, 0.32, 0.62), "woven cloth"),
    "leather": ((0.30, 0.16, 0.08), "leather with a pebbled surface"),
    "skin": ((0.90, 0.68, 0.54), "skin with soft light scattering"),
    "paper": ((0.88, 0.85, 0.76), "paper or card"),
    "stone": ((0.52, 0.50, 0.47), "rough stone"),
    "emissive": ((1.0, 0.92, 0.70), "a lamp or screen that glows"),
    # weapon finishes: a dielectric film over metal, worn through to steel in places (texturing handbook, page 76 and 83)
    "blued_steel": ((0.20, 0.21, 0.25), "blue-black oxide on steel, semi-gloss (wear it through with grime_paint kind=hand_wear)"),
    "parkerized": ((0.31, 0.31, 0.30), "matte charcoal phosphate on steel"),
    "anodized": ((0.20, 0.20, 0.21), "even matte black hardcoat on aluminium"),
    "polymer": ((0.23, 0.22, 0.21), "matte moulded polymer with a 1-2 mm stipple"),
    "blade_steel": ((0.85, 0.84, 0.82), "polished blade steel with grind lines along its length"),
    "blood": ((0.467, 0.0, 0.0), "wet blood: opaque, glossy, dark red (#770000)"),
    "dried_blood": ((0.24, 0.085, 0.045), "dried blood: brown-black, matte, cracked"),
}
# finish: (roughness of the film, bare metal colour, share of the surface worn through, roughness of the bare metal)
FINISHES = {"blued_steel": (0.28, (0.73, 0.73, 0.74), 0.06, 0.22), "parkerized": (0.52, (0.70, 0.70, 0.70), 0.05, 0.3),
            "anodized": (0.55, (0.91, 0.91, 0.92), 0.03, 0.25)}


def _set(bsdf, value, *names):
    for n in names:
        s = bsdf.inputs.get(n)
        if s is not None:
            try:
                s.default_value = value
            except Exception:  # noqa: BLE001
                continue
            return True
    return False


def _shade(c, k):
    """Colour c (as seen on screen) made darker (k < 1) or lighter (k > 1), returned linear RGBA."""
    return core.to_linear([max(0.0, min(1.0, v * k)) for v in list(c)[:3]] + [1.0])


class _Graph:
    def __init__(self, mat):
        mat.use_nodes = True
        self.nt = mat.node_tree
        self.nt.nodes.clear()
        self.out = self.nt.nodes.new("ShaderNodeOutputMaterial")
        self.bsdf = self.nt.nodes.new("ShaderNodeBsdfPrincipled")
        self.out.location, self.bsdf.location = (400, 0), (100, 0)
        self.nt.links.new(self.bsdf.outputs[0], self.out.inputs["Surface"])
        self.tc = self.nt.nodes.new("ShaderNodeTexCoord")
        self.tc.location = (-1500, 0)
        self.info = self.nt.nodes.new("ShaderNodeObjectInfo")
        self.info.location = (-1500, -300)
        self.heights = []
        self._n = 0

    def node(self, kind, **props):
        n = self.nt.nodes.new(kind)
        self._n += 1
        n.location = (-1250 + 230 * (self._n % 5), -220 * (self._n // 5) - 250)
        for k, v in props.items():
            setattr(n, k, v)
        return n

    def link(self, a, b):
        self.nt.links.new(a, b)

    def coords(self, scale, offset_per_object=True):
        """Object coordinates scaled per axis; each object gets its own offset so neighbours do not match."""
        mp = self.node("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = scale
        self.link(self.tc.outputs["Object"], mp.inputs["Vector"])
        if offset_per_object:
            m = self.node("ShaderNodeMath", operation="MULTIPLY")
            m.inputs[1].default_value = 37.0
            self.link(self.info.outputs["Random"], m.inputs[0])
            self.link(m.outputs[0], mp.inputs["Location"])
        return mp.outputs["Vector"]

    def noise(self, vec, detail=4.0, rough=0.55, distortion=0.0, scale=1.0):
        t = self.node("ShaderNodeTexNoise")
        t.inputs["Scale"].default_value = scale
        t.inputs["Detail"].default_value = detail
        t.inputs["Roughness"].default_value = rough
        t.inputs["Distortion"].default_value = distortion
        self.link(vec, t.inputs["Vector"])
        return t.outputs[0]

    def ramp(self, fac, stops):
        r = self.node("ShaderNodeValToRGB")
        els = r.color_ramp.elements
        while len(els) < len(stops):
            els.new(0.5)
        for e, (pos, col) in zip(els, stops):
            e.position, e.color = pos, col
        self.link(fac, r.inputs[0])
        return r.outputs["Color"]

    def remap(self, fac, lo, hi, from_lo=0.3, from_hi=0.7):
        m = self.node("ShaderNodeMapRange")
        m.inputs[1].default_value, m.inputs[2].default_value = from_lo, from_hi
        m.inputs[3].default_value, m.inputs[4].default_value = lo, hi
        self.link(fac, m.inputs[0])
        return m.outputs[0]

    def bump(self, height, strength, distance):
        self.heights.append((height, strength, distance))

    def finish(self):
        prev = None
        for height, strength, distance in self.heights:
            b = self.node("ShaderNodeBump")
            b.inputs["Strength"].default_value = strength
            b.inputs["Distance"].default_value = distance
            self.link(height, b.inputs["Height"])
            if prev is not None:
                self.link(prev, b.inputs["Normal"])
            prev = b.outputs["Normal"]
        if prev is not None:
            self.link(prev, self.bsdf.inputs["Normal"])


def _imperfect(g, preset, f, amount):
    """What makes a clean CG surface read as a real one: gloss that is smudged in patches (handling, wiping), fine
    scratches on metal and gloss, and a little grime where surfaces meet (ambient occlusion in the shader, so it
    follows the geometry with no masks to bake). amount 0 leaves the material as it was."""
    if amount <= 0 or preset in ("emissive", "clear_glass", "blood", "dried_blood"):
        return
    b = g.bsdf
    nt = g.nt
    glossy = preset in ("car_paint", "chrome", "plastic", "ceramic", "bakelite", "glass", "painted_metal", "brass", "brushed_metal",
                        "blued_steel", "blade_steel")
    # roughness: smudged patches about a fifth of the object across, plus fine scratches on glossy and metal parts
    smudge = g.noise(g.coords((f * 4.0,) * 3), detail=3, rough=0.6, distortion=0.4)
    sm = g.remap(smudge, 0.0, 1.0, 0.45, 0.75)
    r_in = b.inputs["Roughness"]
    src = r_in.links[0].from_socket if r_in.links else None
    add = g.node("ShaderNodeMath", operation="MULTIPLY_ADD")
    add.use_clamp = True
    if src is not None:
        g.link(src, add.inputs[0])
    else:
        add.inputs[0].default_value = r_in.default_value
    add.inputs[1].default_value = 1.0
    k = g.node("ShaderNodeMath", operation="MULTIPLY")
    g.link(sm, k.inputs[0])
    k.inputs[1].default_value = (0.16 if glossy else 0.08) * amount
    g.link(k.outputs[0], add.inputs[2])
    rough_out = add.outputs[0]
    if glossy or preset in ("worn_metal",):
        sc = g.node("ShaderNodeTexWave", wave_type="BANDS")
        sc.inputs["Scale"].default_value = 1.0
        sc.inputs["Distortion"].default_value = 14.0
        sc.inputs["Detail"].default_value = 2.0
        g.link(g.coords((f * 120, f * 9, f * 120)), sc.inputs["Vector"])
        lines = g.remap(sc.outputs[1], 0.0, 0.1 * amount, 0.92, 1.0)        # thin bright lines only
        mask = g.noise(g.coords((f * 7.0,) * 3), detail=2)
        mm = g.node("ShaderNodeMath", operation="MULTIPLY")
        g.link(lines, mm.inputs[0])
        g.link(g.remap(mask, 0.0, 1.0, 0.45, 0.65), mm.inputs[1])
        mx = g.node("ShaderNodeMath", operation="ADD")
        mx.use_clamp = True
        g.link(rough_out, mx.inputs[0])
        g.link(mm.outputs[0], mx.inputs[1])
        rough_out = mx.outputs[0]
    g.link(rough_out, r_in)
    # grime where surfaces meet
    ao = g.node("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.06 / max(f, 1e-6)
    c_in = b.inputs["Base Color"]
    csrc = c_in.links[0].from_socket if c_in.links else None
    mixn = g.node("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    if csrc is not None:
        g.link(csrc, mixn.inputs[6])
    else:
        mixn.inputs[6].default_value = c_in.default_value
    dirt = g.remap(ao.outputs["AO"], 1.0, 0.0, 0.0, 1.0)
    fac = g.node("ShaderNodeMath", operation="MULTIPLY")
    g.link(dirt, fac.inputs[0])
    fac.inputs[1].default_value = 0.55 * amount
    g.link(fac.outputs[0], mixn.inputs["Factor"])
    mixn.inputs[7].default_value = (0.42, 0.38, 0.33, 1.0)
    g.link(mixn.outputs[2], c_in)


def _build(mat, preset, col, f, axis, bump, rough_add, imperfections=1.0):
    """f: pattern repeats per meter for a feature the size of the whole object (1 / object size)."""
    g = _Graph(mat)
    b = g.bsdf
    lin = core.to_linear(list(col)[:3] + [1.0])
    b.inputs["Base Color"].default_value = lin

    def rough(v):
        return max(0.02, min(1.0, v + rough_add))

    def stretch(across, along):
        s = [across, across, across]
        s["xyz".index(axis)] = along
        return tuple(s)

    b.inputs["Roughness"].default_value = rough(0.5)
    if preset == "wood":
        v = g.coords(stretch(f * 26, f * 1.6))
        fine = g.noise(v, detail=9, rough=0.62, distortion=1.3, scale=1.0)
        rings = g.noise(v, detail=2, rough=0.5, distortion=0.4, scale=0.25)
        mix = g.node("ShaderNodeMath", operation="ADD")
        g.link(g.remap(fine, -0.3, 0.3), mix.inputs[0])
        g.link(rings, mix.inputs[1])
        g.link(g.ramp(mix.outputs[0], [(0.28, _shade(col, 0.55)), (0.47, _shade(col, 0.88)), (0.58, _shade(col, 1.0)), (0.75, _shade(col, 1.22))]), b.inputs["Base Color"])
        g.link(g.remap(fine, rough(0.42), rough(0.62)), b.inputs["Roughness"])
        g.bump(fine, 0.35 * bump, 0.004 / max(f, 1e-6) * 0.5)
        _set(b, 0.12, "Coat Weight")
        _set(b, 0.25, "Coat Roughness")
    elif preset in ("car_paint", "painted_metal", "plastic", "ceramic", "bakelite"):
        v = g.coords((f * 6,) * 3)
        n = g.noise(v, detail=3, rough=0.5)
        amount = {"car_paint": 0.04, "painted_metal": 0.035, "plastic": 0.04, "ceramic": 0.05, "bakelite": 0.35}[preset]
        g.link(g.ramp(n, [(0.3, _shade(col, 1 - amount)), (0.7, _shade(col, 1 + amount))]), b.inputs["Base Color"])
        r0 = {"car_paint": 0.30, "painted_metal": 0.34, "plastic": 0.32, "ceramic": 0.10, "bakelite": 0.16}[preset]
        g.link(g.remap(n, rough(r0 - 0.04), rough(r0 + 0.06)), b.inputs["Roughness"])
        if preset == "car_paint":
            b.inputs["Metallic"].default_value = 0.35
            _set(b, 1.0, "Coat Weight")
            _set(b, 0.03, "Coat Roughness")
        elif preset in ("ceramic", "bakelite"):
            _set(b, 0.6, "Coat Weight")
            _set(b, 0.05, "Coat Roughness")
        else:
            orange = g.noise(g.coords((f * 90,) * 3), detail=1, rough=0.4)
            g.bump(orange, 0.06 * bump, 0.002 / max(f, 1e-6) * 0.3)
    elif preset in ("chrome", "brushed_metal", "worn_metal", "brass"):
        b.inputs["Metallic"].default_value = 1.0
        if preset == "chrome":
            n = g.noise(g.coords((f * 5,) * 3), detail=2)
            g.link(g.remap(n, rough(0.04), rough(0.11)), b.inputs["Roughness"])
        elif preset == "brushed_metal":
            v = g.coords(stretch(f * 220, f * 3))
            n = g.noise(v, detail=6, rough=0.7)
            g.link(g.remap(n, rough(0.22), rough(0.42)), b.inputs["Roughness"])
            g.link(g.ramp(n, [(0.3, _shade(col, 0.9)), (0.7, _shade(col, 1.06))]), b.inputs["Base Color"])
            g.bump(n, 0.12 * bump, 0.001 / max(f, 1e-6) * 0.3)
        else:
            v = g.coords((f * 9,) * 3)
            n = g.noise(v, detail=8, rough=0.65, distortion=0.6)
            tint = (0.42, 0.24, 0.13) if preset == "worn_metal" else (0.45, 0.33, 0.14)
            if preset == "worn_metal":
                # dark iron is a dark oxide (a non-metal) over bright steel; wear shows the steel (real metal reflects sRGB 180+)
                bare = [max(0.72, v) for v in list(col)[:3]]
                g.link(g.ramp(n, [(0.30, core.to_linear(list(tint) + [1.0])), (0.46, _shade(col, 0.8)), (0.6, _shade(col, 1.0)),
                                  (0.68, _shade(bare, 1.0))]), b.inputs["Base Color"])
                g.link(g.ramp(n, [(0.6, (0.0, 0.0, 0.0, 1.0)), (0.68, (1.0, 1.0, 1.0, 1.0))]), b.inputs["Metallic"])
            else:
                g.link(g.ramp(n, [(0.30, core.to_linear(list(tint) + [1.0])), (0.46, _shade(col, 0.8)), (0.62, _shade(col, 1.0)), (0.8, _shade(col, 1.2))]), b.inputs["Base Color"])
            g.link(g.remap(n, rough(0.62), rough(0.30)), b.inputs["Roughness"])
            g.bump(n, 0.25 * bump, 0.004 / max(f, 1e-6) * 0.3)
    elif preset == "rubber":
        n = g.noise(g.coords((f * 160,) * 3), detail=2)
        g.link(g.ramp(n, [(0.3, _shade(col, 0.8)), (0.7, _shade(col, 1.5))]), b.inputs["Base Color"])
        g.link(g.remap(n, rough(0.68), rough(0.86)), b.inputs["Roughness"])
        g.bump(n, 0.2 * bump, 0.002 / max(f, 1e-6) * 0.3)
    elif preset in ("glass", "clear_glass"):
        b.inputs["Roughness"].default_value = rough(0.03)
        _set(b, 1.0, "Coat Weight")
        _set(b, 0.02, "Coat Roughness")
        if preset == "clear_glass":
            _set(b, 1.0, "Transmission Weight", "Transmission")
            _set(b, 1.45, "IOR")
            try:
                mat.surface_render_method = "DITHERED"
            except Exception:  # noqa: BLE001
                pass
        else:
            _set(b, 0.8, "Specular IOR Level")
    elif preset == "fabric":
        v = g.coords((f * 260,) * 3)
        w = g.node("ShaderNodeTexWave", wave_type="BANDS", bands_direction="X")
        w2 = g.node("ShaderNodeTexWave", wave_type="BANDS", bands_direction="Z")
        for t in (w, w2):
            t.inputs["Scale"].default_value = 1.0
            g.link(v, t.inputs["Vector"])
        mx = g.node("ShaderNodeMath", operation="MULTIPLY")
        g.link(w.outputs[1], mx.inputs[0])
        g.link(w2.outputs[1], mx.inputs[1])
        g.link(g.ramp(mx.outputs[0], [(0.0, _shade(col, 0.72)), (0.6, _shade(col, 1.08))]), b.inputs["Base Color"])
        b.inputs["Roughness"].default_value = rough(0.88)
        _set(b, 0.6, "Sheen Weight")
        g.bump(mx.outputs[0], 0.5 * bump, 0.002 / max(f, 1e-6) * 0.2)
    elif preset in ("leather", "stone", "paper", "skin"):
        k = {"leather": 140, "stone": 14, "paper": 200, "skin": 120}[preset]
        v = g.coords((f * k,) * 3)
        if preset == "leather":
            t = g.node("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE")
            t.inputs["Scale"].default_value = 1.0
            g.link(v, t.inputs["Vector"])
            h = g.remap(t.outputs[0], 0.0, 1.0, 0.0, 0.12)
        else:
            h = g.noise(v, detail=8 if preset == "stone" else 3, rough=0.7)
        broad = g.noise(g.coords((f * 5,) * 3), detail=4)
        amount = {"leather": 0.18, "stone": 0.3, "paper": 0.06, "skin": 0.08}[preset]
        g.link(g.ramp(broad, [(0.3, _shade(col, 1 - amount)), (0.7, _shade(col, 1 + amount * 0.6))]), b.inputs["Base Color"])
        r0 = {"leather": 0.45, "stone": 0.85, "paper": 0.85, "skin": 0.5}[preset]
        g.link(g.remap(broad, rough(r0 - 0.07), rough(r0 + 0.07)), b.inputs["Roughness"])
        g.bump(h, {"leather": 0.5, "stone": 0.6, "paper": 0.08, "skin": 0.1}[preset] * bump, 0.003 / max(f, 1e-6) * 0.3)
        if preset == "skin":
            _set(b, 0.6, "Subsurface Weight", "Subsurface")
            # red light travels about a millimetre in skin; a larger radius on a life-size body reads as wax
            _set(b, min(0.02 / max(f, 1e-6), 0.004), "Subsurface Scale")
            _set(b, 1.4, "IOR")                                     # skin: F0 0.028, not the 1.5 default
            if "Subsurface Radius" in b.inputs:                    # red light travels furthest in skin
                b.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.2)
    elif preset in FINISHES:
        # an even film with a soft mottle; random bare patches mid-face read as camouflage, so the wear-through to steel
        # is painted where hands and edges touch it (grime_paint kind=hand_wear, apply_wear)
        film_r, _bare, _worn, _bare_r = FINISHES[preset]
        n = g.noise(g.coords((f * 4,) * 3), detail=3, rough=0.5, distortion=0.2)
        g.link(g.ramp(n, [(0.3, _shade(col, 0.93)), (0.7, _shade(col, 1.05))]), b.inputs["Base Color"])
        b.inputs["Metallic"].default_value = 0.0
        g.link(g.remap(n, rough(film_r - 0.05), rough(film_r + 0.05)), b.inputs["Roughness"])
        grain = g.noise(g.coords((f * 260,) * 3), detail=2)
        g.bump(grain, (0.25 if preset == "parkerized" else 0.06) * bump, 0.001 / max(f, 1e-6) * 0.2)
    elif preset == "polymer":
        stip = g.node("ShaderNodeTexVoronoi", feature="F1")
        stip.inputs["Scale"].default_value = 1.0
        g.link(g.coords((1.0 / 0.0015,) * 3), stip.inputs["Vector"])           # a moulded stipple about 1.5 mm across
        broad = g.noise(g.coords((f * 5,) * 3), detail=3)
        g.link(g.ramp(broad, [(0.3, _shade(col, 0.94)), (0.7, _shade(col, 1.06))]), b.inputs["Base Color"])
        g.link(g.remap(broad, rough(0.74), rough(0.84)), b.inputs["Roughness"])
        g.bump(stip.outputs["Distance"], 0.35 * bump, 0.0004)
    elif preset == "blade_steel":
        b.inputs["Metallic"].default_value = 1.0
        v = g.coords(stretch(f * 600, f * 4))                                  # fine grind lines along the blade
        n = g.noise(v, detail=6, rough=0.65)
        g.link(g.remap(n, rough(0.06), rough(0.16)), b.inputs["Roughness"])
        cloud = g.noise(g.coords((f * 6,) * 3), detail=4)                      # the soft, cloudy variation of heat-treated steel
        g.link(g.ramp(cloud, [(0.3, _shade(col, 0.95)), (0.7, _shade(col, 1.03))]), b.inputs["Base Color"])
        g.bump(n, 0.05 * bump, 0.0005 / max(f, 1e-6) * 0.2)
    elif preset in ("blood", "dried_blood"):
        n = g.noise(g.coords((f * 10,) * 3), detail=5)
        if preset == "blood":
            g.link(g.ramp(n, [(0.3, _shade((0.467, 0.0, 0.0), 1.0)), (0.7, _shade((0.569, 0.0, 0.0), 1.0))]), b.inputs["Base Color"])
            g.link(g.remap(n, rough(0.06), rough(0.11)), b.inputs["Roughness"])
            _set(b, 0.15, "Subsurface Weight", "Subsurface")                  # thin edges glow red
            _set(b, 0.001, "Subsurface Scale")
        else:
            cr = g.node("ShaderNodeTexVoronoi", feature="DISTANCE_TO_EDGE")
            cr.inputs["Scale"].default_value = 1.0
            g.link(g.coords((f * 40,) * 3), cr.inputs["Vector"])
            g.link(g.ramp(n, [(0.3, _shade((0.155, 0.06, 0.04), 1.0)), (0.7, _shade((0.24, 0.085, 0.045), 1.0))]), b.inputs["Base Color"])
            g.link(g.remap(n, rough(0.5), rough(0.65)), b.inputs["Roughness"])
            g.bump(g.remap(cr.outputs[0], 0.0, 1.0, 0.0, 0.08), 0.4 * bump, 0.0005)
    elif preset == "emissive":
        _set(b, lin, "Emission Color", "Emission")
        _set(b, 1.0, "Emission Strength")
        b.inputs["Roughness"].default_value = rough(0.2)
    _imperfect(g, preset, f, imperfections)
    g.finish()
    mat.diffuse_color = (lin[0], lin[1], lin[2], 1.0)
    mat["mf_preset"] = preset


def _long_axis(o):
    bb = [Vector(c) for c in o.bound_box]
    ext = [max(p[i] for p in bb) - min(p[i] for p in bb) for i in range(3)]
    s = o.matrix_world.to_scale()
    ext = [ext[i] * abs(s[i]) for i in range(3)]
    return "xyz"[ext.index(max(ext))]


@tool("material_preset")
def material_preset(a):
    from .tools_surface import _assign
    preset = a["preset"]
    col = a.get("color") or PRESETS[preset][0]
    targets = a.get("assign_to")
    if isinstance(targets, str):
        targets = [targets]
    objs = [core.get_obj(n, mesh=True) for n in (targets or [])]
    if a.get("size"):
        size = float(a["size"])
    elif objs:
        lo, hi = core.world_bbox(objs)
        size = max(1e-4, max(hi[i] - lo[i] for i in range(3)))
    else:
        size = 1.0
    f = a["scale"] / size
    directional = preset in ("wood", "brushed_metal", "blade_steel")
    made, assigned = [], {}

    def get(name, axis):
        mat = bpy.data.materials.get(name)
        if mat is None:
            mat = bpy.data.materials.new(name)
            checkpoints.note_new("materials", mat.name)
        elif name not in made:
            checkpoints.save_material(mat)
        if name not in made:
            _build(mat, preset, col, f, axis, a["bump"], a["roughness_offset"], 0.0 if a.get("pristine") else 1.0)
            made.append(name)
        return mat

    grain = a["grain_axis"]
    slot = a.get("slot")
    if not objs:
        get(a["name"], "z" if grain == "auto" else grain)
    for o in objs:
        if directional and grain == "auto":
            ax = _long_axis(o)
            # one material per grain direction, so every plank has its grain running along its length
            name = a["name"] if ax == "z" else "%s_%s" % (a["name"], ax.upper())
        else:
            ax = "z" if grain == "auto" else grain
            name = a["name"]
        _assign(o, get(name, ax), slot, a["selected_faces"])
        assigned[o.name] = name
    return {"materials": made, "preset": preset, "look": PRESETS[preset][1], "color": rnd(col, 3), "pattern_size_m": rnd(size / a["scale"], 4),
            "assigned": assigned,
            "note": "The pattern is procedural: it shows in renders and studio_shot. Bake it with texture_bake (type color) before exporting to a game engine."}


# ------------------------------------------------------------------------------------------------------------ wheel
def _lathe(bm, prof, seg, mat_index):
    """Revolve (radius, y) points around the Y axis (the wheel's axle before orientation)."""
    rings = []
    for r, y in prof:
        if r <= 1e-9:
            rings.append([bm.verts.new((0.0, y, 0.0))])
        else:
            rings.append([bm.verts.new((r * math.cos(2 * math.pi * j / seg), y, r * math.sin(2 * math.pi * j / seg))) for j in range(seg)])
    for a, b in zip(rings, rings[1:]):
        for j in range(seg):
            k = (j + 1) % seg
            if len(a) == 1 and len(b) == 1:
                continue
            if len(a) == 1:
                vs = [a[0], b[k], b[j]]
            elif len(b) == 1:
                vs = [a[j], a[k], b[0]]
            else:
                vs = [a[j], a[k], b[k], b[j]]
            try:
                fc = bm.faces.new(vs)
                fc.material_index = mat_index
                fc.smooth = True
            except ValueError:
                pass


def _box(bm, m, mat_index, size):
    r = bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=size, verts=r["verts"])
    bmesh.ops.transform(bm, matrix=m, verts=r["verts"])
    for v in r["verts"]:
        for fc in v.link_faces:
            fc.material_index = mat_index


@tool("create_wheel")
def create_wheel(a):
    R = a["radius"]
    W = a["width"]
    rim_r = R * a["rim_ratio"]
    seg = a["segments"]
    hw = W / 2
    sh = min(hw * 0.45, (R - rim_r) * 0.45)        # shoulder rounding
    bm = bmesh.new()
    # tyre: sidewall bulge and rounded shoulders, open toward the rim
    tyre = [(rim_r, -hw * 0.82), (rim_r + (R - rim_r) * 0.35, -hw * 0.98), (R - sh, -hw)]
    for i in range(1, 5):
        t = math.pi / 2 * i / 4
        tyre.append((R - sh + sh * math.sin(t), -hw + sh - sh * math.cos(t)))
    tyre += [(r, -y) for r, y in reversed(tyre)]
    _lathe(bm, tyre, seg, 0)
    # tread: shallow blocks around the running surface
    n_tread = a["tread_blocks"]
    if n_tread:
        tw = W - 2 * sh
        for j in range(n_tread):
            ang = 2 * math.pi * j / n_tread
            for side in (-1, 1):
                m = Matrix.Rotation(-ang, 4, "Y") @ Matrix.Translation((R, side * tw * 0.26, 0)) @ Matrix.Rotation(side * 0.35, 4, "X")
                _box(bm, m, 0, (R * 0.035, tw * 0.44, 2 * math.pi * R / n_tread * 0.62))
    # rim: lip, barrel, dished face on the outer side (-Y), closed back
    lip = R * 0.03
    face_y = -hw * 0.55
    rim = [(rim_r * 0.30, hw * 0.5), (rim_r * 0.95, hw * 0.5), (rim_r, hw * 0.84), (rim_r + lip * 0.3, hw * 0.86), (rim_r + lip * 0.3, hw * 0.8),
           (rim_r - lip, hw * 0.7), (rim_r - lip, -hw * 0.7), (rim_r + lip * 0.3, -hw * 0.8), (rim_r + lip * 0.3, -hw * 0.86), (rim_r, -hw * 0.84),
           (rim_r - lip * 1.2, -hw * 0.80), (rim_r - lip * 2.0, face_y + hw * 0.1)]
    _lathe(bm, rim, seg, 1)
    hub_r = rim_r * 0.30
    style = a["style"]
    inner = rim_r - lip * 2.0
    if style == "disc":
        _lathe(bm, [(inner, face_y + hw * 0.1), (inner * 0.8, face_y), (hub_r * 1.3, face_y - hw * 0.12), (hub_r, face_y - hw * 0.2)], seg, 1)
    else:
        n = a["spokes"]
        for j in range(n):
            ang = 2 * math.pi * j / n
            length = inner - hub_r * 0.8
            m = Matrix.Rotation(-ang, 4, "Y") @ Matrix.Translation(((inner + hub_r * 0.8) / 2, face_y - hw * 0.05, 0))
            _box(bm, m, 1, (length, hw * 0.22, 2 * math.pi * rim_r / n * 0.34))
        _lathe(bm, [(inner, face_y + hw * 0.5), (0.0, face_y + hw * 0.5)], seg, 2)      # dark disc behind the spokes
    # hub cap and lug nuts
    _lathe(bm, [(hub_r, hw * 0.5), (hub_r, face_y - hw * 0.22), (hub_r * 0.8, face_y - hw * 0.30), (hub_r * 0.35, face_y - hw * 0.34), (0.0, face_y - hw * 0.34)], max(12, seg // 2), 1)
    for j in range(a["lug_nuts"]):
        ang = 2 * math.pi * (j + 0.5) / max(1, a["lug_nuts"])
        m = Matrix.Rotation(-ang, 4, "Y") @ Matrix.Translation((hub_r * 0.62, face_y - hw * 0.31, 0))
        r = bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=hub_r * 0.11, radius2=hub_r * 0.11, depth=hw * 0.14,
                                  matrix=m @ Matrix.Rotation(math.pi / 2, 4, "X"))
        for v in r["verts"]:
            for fc in v.link_faces:
                fc.material_index = 1
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # orient: built with the axle on Y and the outer face toward -Y
    axis, facing = a["axis"], a["facing"]
    if axis == "x":
        rot = Matrix.Rotation(math.pi / 2 if facing == "+" else -math.pi / 2, 4, "Z")
    elif axis == "y":
        rot = Matrix.Rotation(math.pi if facing == "+" else 0.0, 4, "Z")
    else:
        rot = Matrix.Rotation(math.pi / 2 if facing == "+" else -math.pi / 2, 4, "X")
    bmesh.ops.transform(bm, matrix=rot, verts=bm.verts)
    me = bpy.data.meshes.new(a["name"])
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(a["name"], me)
    core.scene().collection.objects.link(ob)
    ob.location = a["location"]
    f = 1.0 / (2 * R)
    names = []
    for suffix, preset, col in (("Tyre", "rubber", None), ("Rim", a["rim_material"], a.get("rim_color")), ("Dark", "rubber", (0.12, 0.12, 0.12))):
        name = "%s_%s" % (a["material_prefix"], suffix)
        mat = bpy.data.materials.get(name)
        if mat is None:
            mat = bpy.data.materials.new(name)
            checkpoints.note_new("materials", mat.name)
            _build(mat, preset, col or PRESETS[preset][0], f, "z", 1.0, 0.0)
        me.materials.append(mat)
        names.append(name)
    try:
        me.set_sharp_from_angle(angle=math.radians(35))
    except Exception:  # noqa: BLE001
        pass
    core.set_active(ob)
    dims = ob.dimensions
    return {"object": ob.name, "dimensions": rnd(list(dims), 4), "verts": len(me.vertices), "faces": len(me.polygons), "materials": names,
            "axis": axis, "outer_face": facing + axis,
            "note": "location is the wheel's center. The detailed face points along %s%s; put that side outward." % (facing, axis)}
