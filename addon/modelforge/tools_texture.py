"""Textures: images painted by 3D position, texture maps, procedural materials, projection, baking.

Every colour a tool takes or returns is "as seen on screen" (sRGB 0-1, a hex colour divided by 255).
Painting never goes through Blender's paint mode: each texel's world position is worked out from the
UV layout, so strokes, fills and projections are plain array maths and run in a background Blender.
"""
import math
import os
import time
import zlib

import bpy
import numpy as np
from mathutils import Vector

from . import core, checkpoints
from . import tools_eye as eye
from .core import ToolError, tool, rnd

NON_COLOR = ("roughness", "metallic", "normal", "ao")
_MAP_CACHE = {}
MAX_MAP_CACHE = 6


# --------------------------------------------------------------------------- images

def get_image(name):
    img = bpy.data.images.get(name)
    if img is None:
        names = [i.name for i in bpy.data.images if i.get("mf_texture")]
        raise ToolError("IMAGE_NOT_FOUND", "No image named %r" % name,
                        hint="Textures: %s. Create one with texture_create." % names)
    return img


def _bsdf(mat):
    from .tools_surface import _principled
    return _principled(mat)


def material_base_image(mat):
    """The image that drives one material's base colour, if any."""
    if mat is None or not mat.use_nodes:
        return None
    node = mat.node_tree.nodes.get("mf_base_color")
    if node is not None and node.image is not None:
        return node.image
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is not None:
        for link in bsdf.inputs["Base Color"].links:
            if link.from_node.type == "TEX_IMAGE" and link.from_node.image is not None:
                return link.from_node.image
    return None


def base_image(obj):
    """The image that drives the base colour of the object's material, if any."""
    for mat in obj.data.materials:
        img = material_base_image(mat)
        if img is not None:
            return img
    return None


def target_image(a, obj):
    if a.get("image"):
        return get_image(a["image"])
    img = base_image(obj)
    if img is None:
        raise ToolError("NO_TEXTURE", "%r has no base colour texture to paint on" % obj.name,
                        hint="Call texture_create with object=%r first, or pass image." % obj.name)
    return img


def read(img):
    return eye.image_to_array(img).copy()


def write(img, arr):
    img.pixels.foreach_set(np.ascontiguousarray(np.clip(arr, 0.0, 1.0)[::-1], dtype=np.float32).ravel())
    img.update()
    img["mf_texture"] = True


# --------------------------------------------------------------------------- texel map

def set_colorspace(img, name):
    """Change an image's colour space without losing unsaved pixels (Blender regenerates a generated image)."""
    if img.colorspace_settings.name == name:
        return
    keep = read(img) if (img.source == "GENERATED" and img.size[0]) else None
    try:
        img.colorspace_settings.name = name
    except TypeError:
        return
    if keep is not None:
        write(img, keep)


def texel_map(obj, w, h):
    """World position, normal and face index of every texel the UV layout covers (row 0 at the top)."""
    me = obj.data
    if not me.uv_layers:
        raise ToolError("NO_UVS", "%r has no UV map" % obj.name, hint="Call uv_unwrap on it first.")
    me.calc_loop_triangles()
    nt = len(me.loop_triangles)
    if nt == 0:
        raise ToolError("NO_FACES", "%r has no faces" % obj.name)
    tl = np.empty(nt * 3, dtype=np.int32)
    tv = np.empty(nt * 3, dtype=np.int32)
    tp = np.empty(nt, dtype=np.int32)
    me.loop_triangles.foreach_get("loops", tl)
    me.loop_triangles.foreach_get("vertices", tv)
    me.loop_triangles.foreach_get("polygon_index", tp)
    uv = np.empty(len(me.loops) * 2, dtype=np.float32)
    me.uv_layers.active.data.foreach_get("uv", uv)
    co = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    mw = np.array(obj.matrix_world, dtype=np.float64)
    key = (obj.name, w, h, nt, zlib.crc32(uv.tobytes()), zlib.crc32(co.tobytes()), zlib.crc32(mw.tobytes()))
    hit = _MAP_CACHE.get(key)
    if hit is not None:
        return hit
    world = co.reshape(-1, 3).astype(np.float64) @ mw[:3, :3].T + mw[:3, 3]
    P = world[tv.reshape(-1, 3)]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    ln = np.linalg.norm(n, axis=1)
    area3 = 0.5 * ln
    n = n / np.maximum(ln, 1e-20)[:, None]
    U = uv.reshape(-1, 2)[tl.reshape(-1, 3)].astype(np.float64)
    px = U[..., 0] * w
    py = (1.0 - U[..., 1]) * h
    vn = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertex_normals.foreach_get("vector", vn)
    vn = vn.reshape(-1, 3).astype(np.float64) @ np.linalg.inv(mw[:3, :3])        # normals transform by the inverse transpose
    vn /= np.maximum(np.linalg.norm(vn, axis=1), 1e-20)[:, None]
    VN = vn[tv.reshape(-1, 3)]
    pos = np.zeros((h, w, 3), dtype=np.float32)
    nrm = np.zeros((h, w, 3), dtype=np.float32)
    snrm = np.zeros((h, w, 3), dtype=np.float32)
    face = np.full((h, w), -1, dtype=np.int32)
    cover = np.zeros((h, w), dtype=np.uint8)
    x0s = np.clip(np.floor(px.min(axis=1)).astype(int), 0, w)
    x1s = np.clip(np.ceil(px.max(axis=1)).astype(int), 0, w)
    y0s = np.clip(np.floor(py.min(axis=1)).astype(int), 0, h)
    y1s = np.clip(np.ceil(py.max(axis=1)).astype(int), 0, h)
    for t in range(nt):
        x0, x1, y0, y1 = x0s[t], x1s[t], y0s[t], y1s[t]
        if x1 <= x0 or y1 <= y0:
            continue
        ax, ay, bx, by, cx, cy = px[t, 0], py[t, 0], px[t, 1], py[t, 1], px[t, 2], py[t, 2]
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        l0 = ((by - cy) * (gx - cx) + (cx - bx) * (gy - cy)) / den
        l1 = ((cy - ay) * (gx - cx) + (ax - cx) * (gy - cy)) / den
        l2 = 1.0 - l0 - l1
        inside = (l0 >= -1e-4) & (l1 >= -1e-4) & (l2 >= -1e-4)
        if not inside.any():
            continue
        strict = (l0 > 1e-4) & (l1 > 1e-4) & (l2 > 1e-4)
        sub = (slice(y0, y1), slice(x0, x1))
        cover[sub] = np.minimum(250, cover[sub] + strict)
        p = l0[..., None] * P[t, 0] + l1[..., None] * P[t, 1] + l2[..., None] * P[t, 2]
        pos[sub][inside] = p[inside]
        nrm[sub][inside] = n[t]
        sn = l0[..., None] * VN[t, 0] + l1[..., None] * VN[t, 1] + l2[..., None] * VN[t, 2]
        snrm[sub][inside] = sn[inside]
        face[sub][inside] = tp[t]
    ln2 = np.linalg.norm(snrm, axis=2, keepdims=True)
    snrm = np.where(ln2 > 1e-6, snrm / np.maximum(ln2, 1e-6), nrm)
    out = {"pos": pos, "nrm": nrm, "snrm": snrm.astype(np.float32), "face": face, "cover": cover, "valid": face >= 0,
           "tri_uv_area": 0.5 * np.abs((U[:, 1, 0] - U[:, 0, 0]) * (U[:, 2, 1] - U[:, 0, 1])
                                       - (U[:, 2, 0] - U[:, 0, 0]) * (U[:, 1, 1] - U[:, 0, 1])),
           "tri_area": area3, "uv": uv.reshape(-1, 2), "tri_loops": tl.reshape(-1, 3)}
    if len(_MAP_CACHE) >= MAX_MAP_CACHE:
        _MAP_CACHE.pop(next(iter(_MAP_CACHE)))
    _MAP_CACHE[key] = out
    return out


def bleed(arr, valid, px):
    """Grow painted texels into the empty space around UV islands so seams do not show."""
    v = valid.copy()
    for _ in range(int(px)):
        if v.all():
            break
        grown = v.copy()
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            take = np.roll(v, (dy, dx), (0, 1)) & ~grown
            if take.any():
                arr[take] = np.roll(arr, (dy, dx), (0, 1))[take]
                grown |= take
        v = grown
    return arr


def _finish(img, arr, tm, margin):
    if margin > 0:
        bleed(arr, tm["valid"], margin)
    write(img, arr)


def _blend(arr, ys, xs, col, wgt, mode):
    cur = arr[ys, xs, :3]
    col = np.broadcast_to(np.asarray(col, dtype=np.float32), cur.shape)
    wv = wgt[:, None].astype(np.float32)
    if mode == "multiply":
        new = cur * (1 - wv) + cur * col * wv
    elif mode == "add":
        new = cur + col * wv
    else:
        new = cur * (1 - wv) + col * wv
    arr[ys, xs, :3] = new
    arr[ys, xs, 3] = 1.0


def _texel_size(obj, tm, w, h):
    a_uv, a_3d = float(tm["tri_uv_area"].sum()), float(tm["tri_area"].sum())
    if a_uv <= 0 or a_3d <= 0:
        return 0.0
    return math.sqrt(a_3d / (a_uv * w * h))


def _hash3(ix, iy, iz):
    hv = (ix * 374761393 + iy * 668265263 + iz * 2147483647) & 0xFFFFFFFF
    hv = ((hv ^ (hv >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((hv ^ (hv >> 16)) & 0xFFFF) / 65535.0


def value_noise(p, octaves=3):
    """Smooth 3D noise in 0..1 for points p (N, 3). Deterministic."""
    total, amp, norm = np.zeros(len(p)), 1.0, 0.0
    for o in range(octaves):
        q = p * (2.0 ** o)
        i = np.floor(q).astype(np.int64)
        f = q - i
        f = f * f * (3 - 2 * f)
        val = np.zeros(len(p))
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    wgt = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                    val += wgt * _hash3(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz)
        total += amp * val
        norm += amp
        amp *= 0.5
    return total / norm


# --------------------------------------------------------------------------- material wiring

def _socket(sockets, *names, kind=None):
    for nm in names:
        s = sockets.get(nm)
        if s is not None:
            return s
    if kind:
        for s in sockets:
            if s.type == kind:
                return s
    return None


def _mix_node(nt):
    """A colour multiply node, across Blender versions."""
    try:
        node = nt.nodes.new("ShaderNodeMix")
        node.data_type = "RGBA"
        node.blend_type = "MULTIPLY"
        ins = [s for s in node.inputs if s.type == "RGBA"]
        fac = next(s for s in node.inputs if s.type == "VALUE")
        out = next(s for s in node.outputs if s.type == "RGBA")
        return node, fac, ins[0], ins[1], out
    except (RuntimeError, StopIteration):
        node = nt.nodes.new("ShaderNodeMixRGB")
        node.blend_type = "MULTIPLY"
        return node, node.inputs[0], node.inputs[1], node.inputs[2], node.outputs[0]


def connect(mat, channel, img, interpolation="linear", uv_scale=(1.0, 1.0), strength=1.0):
    """Plug an image into one channel of the material's Principled shader."""
    bsdf = _bsdf(mat)
    nt = mat.node_tree
    name = "mf_" + channel
    ao_mix = nt.nodes.get("mf_ao_aux")
    if channel == "ao" and ao_mix is not None:
        # put the colour back on the shader before the old multiply node goes, or the base colour is lost
        src = next((s.links[0].from_socket for s in ao_mix.inputs if s.type == "RGBA" and s.links
                    and s.links[0].from_node.name != "mf_ao"), None)
        if src is not None:
            nt.links.new(src, bsdf.inputs["Base Color"])
        ao_mix = None
    for extra in (name, name + "_aux", name + "_map"):
        old = nt.nodes.get(extra)
        if old is not None:
            nt.nodes.remove(old)
    node = nt.nodes.new("ShaderNodeTexImage")
    node.name = node.label = name
    node.image = img
    node.interpolation = "Closest" if interpolation == "closest" else "Linear"
    node.location = (bsdf.location.x - 600, bsdf.location.y - 280 * list(("base_color", "roughness", "metallic", "normal", "emission", "alpha", "ao")).index(channel))
    set_colorspace(img, "Non-Color" if channel in NON_COLOR else "sRGB")
    if tuple(uv_scale) != (1.0, 1.0):
        tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = nt.nodes.new("ShaderNodeMapping")
        tc.name, mp.name = name + "_aux", name + "_map"
        mp.inputs["Scale"].default_value = (uv_scale[0], uv_scale[1], 1.0)
        nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], node.inputs["Vector"])
    color = node.outputs["Color"]
    if channel == "base_color":
        if ao_mix is not None:      # keep the ambient-occlusion multiply between the colour and the shader
            nt.links.new(color, next(s for s in ao_mix.inputs if s.type == "RGBA"))
        else:
            nt.links.new(color, bsdf.inputs["Base Color"])
        for n2 in nt.nodes:
            n2.select = False
        node.select = True
        nt.nodes.active = node      # what Workbench texture mode and the albedo render show
    elif channel in ("roughness", "metallic"):
        nt.links.new(color, bsdf.inputs["Roughness" if channel == "roughness" else "Metallic"])
    elif channel == "normal":
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.name = name + "_aux"
        nm.inputs["Strength"].default_value = strength
        nm.location = (bsdf.location.x - 250, node.location.y)
        nt.links.new(color, nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    elif channel == "emission":
        em = _socket(bsdf.inputs, "Emission Color", "Emission")
        nt.links.new(color, em)
        if bsdf.inputs.get("Emission Strength") is not None:
            bsdf.inputs["Emission Strength"].default_value = strength
    elif channel == "alpha":
        nt.links.new(node.outputs["Alpha"], bsdf.inputs["Alpha"])
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"
        elif hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"
    elif channel == "ao":
        base = bsdf.inputs["Base Color"]
        mix, fac, in_a, in_b, out = _mix_node(nt)
        mix.name = name + "_aux"
        mix.location = (bsdf.location.x - 250, bsdf.location.y + 120)
        fac.default_value = strength
        if base.links:
            nt.links.new(base.links[0].from_socket, in_a)
        else:
            in_a.default_value = base.default_value
        nt.links.new(color, in_b)
        nt.links.new(out, base)
    return node


def _material_for(obj, create=True):
    mats = [m for m in obj.data.materials if m is not None]
    if mats:
        checkpoints.save_material(mats[0])
        return mats[0], False
    if not create:
        return None, False
    mat = bpy.data.materials.new(obj.name + "_Mat")
    checkpoints.note_new("materials", mat.name)
    _bsdf(mat)
    if obj.data.materials:
        obj.data.materials[0] = mat
    else:
        obj.data.materials.append(mat)
    return mat, True


# --------------------------------------------------------------------------- tools: create / wire

@tool("texture_create")
def texture_create(a):
    name = a["name"]
    if bpy.data.images.get(name) is not None:
        raise ToolError("NAME_TAKEN", "An image named %r already exists" % name, hint="Paint on it, or pick another name.")
    w = int(a["width"])
    h = int(a.get("height") or w)
    col = list(a["color"]) + [1.0] * (4 - len(a["color"]))
    img = bpy.data.images.new(name, w, h, alpha=True)
    checkpoints.note_new("images", img.name)
    arr = np.empty((h, w, 4), dtype=np.float32)
    arr[:] = col
    write(img, arr)
    out = {"image": img.name, "size": [w, h], "assigned": None, "notes": []}
    if a.get("object"):
        o = core.get_obj(a["object"], mesh=True)
        mat, made = _material_for(o)
        connect(mat, a["channel"], img, "closest" if a["pixel_art"] else "linear")
        out["assigned"] = {"object": o.name, "material": mat.name, "channel": a["channel"], "material_created": made}
        if not o.data.uv_layers:
            out["notes"].append("%s has no UV map yet: call uv_unwrap before painting." % o.name)
        else:
            tm = texel_map(o, w, h)
            ts = _texel_size(o, tm, w, h)
            out["texel_size_m"] = round(ts, 6)
            out["uv_coverage"] = round(float(tm["valid"].mean()), 4)
    elif a["channel"] in NON_COLOR:
        set_colorspace(img, "Non-Color")
    return out


@tool("material_set_texture")
def material_set_texture(a):
    mat = bpy.data.materials.get(a["material"])
    if mat is None:
        raise ToolError("MATERIAL_NOT_FOUND", "No material named %r" % a["material"],
                        hint="Materials: %s" % [m.name for m in bpy.data.materials if not m.name.startswith(core.SNAP_PREFIX)])
    if a.get("image"):
        img = get_image(a["image"])
    elif a.get("filepath"):
        path = os.path.abspath(bpy.path.abspath(a["filepath"]))
        if not os.path.isfile(path):
            raise ToolError("FILE_NOT_FOUND", "No image file at %s" % path)
        img = bpy.data.images.load(path, check_existing=True)
        checkpoints.note_new("images", img.name)
    else:
        raise ToolError("MISSING_ARGUMENT", "Pass image (a texture name) or filepath")
    checkpoints.save_material(mat)
    node = connect(mat, a["channel"], img, a["interpolation"], a["uv_scale"], a["strength"])
    return {"material": mat.name, "channel": a["channel"], "image": img.name, "size": list(img.size),
            "colorspace": img.colorspace_settings.name, "interpolation": node.interpolation}


_PATTERNS = {"noise": "ShaderNodeTexNoise", "voronoi": "ShaderNodeTexVoronoi", "wave": "ShaderNodeTexWave",
             "brick": "ShaderNodeTexBrick", "checker": "ShaderNodeTexChecker", "gradient": "ShaderNodeTexGradient",
             "magic": "ShaderNodeTexMagic"}


@tool("material_procedural")
def material_procedural(a):
    colors = a["colors"]
    if len(colors) < 2:
        raise ToolError("BAD_ARGUMENT", "colors needs at least two colours")
    mat = bpy.data.materials.get(a["material"])
    created = mat is None
    if created:
        mat = bpy.data.materials.new(a["material"])
        checkpoints.note_new("materials", mat.name)
    else:
        checkpoints.save_material(mat)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    out.location, bsdf.location = (300, 0), (0, 0)
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    tex = nt.nodes.new(_PATTERNS[a["pattern"]])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    tc.location, mp.location, tex.location, ramp.location = (-1100, 0), (-900, 0), (-700, 0), (-450, 0)
    coord = {"object": "Object", "uv": "UV", "generated": "Generated"}[a["coordinates"]]
    s = float(a["scale"])
    mp.inputs["Scale"].default_value = (s, s, s)
    nt.links.new(tc.outputs[coord], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    if tex.inputs.get("Scale") is not None:
        tex.inputs["Scale"].default_value = 1.0
    if tex.inputs.get("Detail") is not None:
        tex.inputs["Detail"].default_value = a["detail"]
    if tex.inputs.get("Distortion") is not None:
        tex.inputs["Distortion"].default_value = a["distortion"]
    if a["pattern"] == "brick":   # the factor output is the mortar mask; drive it with black and white bricks
        tex.inputs["Color1"].default_value = (1, 1, 1, 1)
        tex.inputs["Color2"].default_value = (0.75, 0.75, 0.75, 1)
        tex.inputs["Mortar"].default_value = (0, 0, 0, 1)
        fac = tex.outputs["Color"]
    elif a["pattern"] == "checker":
        tex.inputs["Color1"].default_value = (0, 0, 0, 1)
        tex.inputs["Color2"].default_value = (1, 1, 1, 1)
        fac = tex.outputs["Color"]
    else:
        fac = _socket(tex.outputs, "Fac", "Factor", "Distance", kind="VALUE")
    nt.links.new(fac, ramp.inputs[0])
    els = ramp.color_ramp.elements
    while len(els) < len(colors):
        els.new(0.5)
    for i, c in enumerate(colors):
        els[i].position = i / (len(colors) - 1)
        els[i].color = core.to_linear(list(c)[:3] + [1.0])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = a["metallic"]
    rr = a.get("roughness_range")
    if rr:
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.location = (-450, -280)
        mr.inputs[3].default_value, mr.inputs[4].default_value = rr[0], rr[1]
        nt.links.new(fac, mr.inputs[0])
        nt.links.new(mr.outputs[0], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = a["roughness"]
    if a["bump"] > 0:
        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (-250, -480)
        bump.inputs["Strength"].default_value = a["bump"]
        nt.links.new(fac, bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    mean = np.mean([core.to_linear(list(c)[:3]) for c in colors], axis=0)
    mat.diffuse_color = (float(mean[0]), float(mean[1]), float(mean[2]), 1.0)
    res = {"material": mat.name, "created": created, "pattern": a["pattern"], "assigned_to": None,
           "note": "Procedural patterns show in shaded renders. To paint over it, export it, or score it with "
                   "color_compare, bake it to an image with texture_bake (type color)."}
    if a.get("object"):
        from .tools_surface import _assign
        o = core.get_obj(a["object"], mesh=True)
        _assign(o, mat, None, False)
        res["assigned_to"] = o.name
    return res


# --------------------------------------------------------------------------- tools: paint / fill / project

def _stroke_weight(P, pts, radius, hardness):
    n = len(P)
    d2 = np.full(n, np.inf)
    near = np.zeros(n, dtype=np.int32)
    segs = [(pts[0], pts[0])] if len(pts) == 1 else list(zip(pts[:-1], pts[1:]))
    for i, (p0, p1) in enumerate(segs):
        ab = p1 - p0
        l2 = float(ab @ ab)
        t = np.clip(((P - p0) @ ab) / l2, 0.0, 1.0) if l2 > 1e-18 else np.zeros(n)
        q = p0 + t[:, None] * ab
        dd = ((P - q) ** 2).sum(axis=1)
        m = dd < d2
        d2[m] = dd[m]
        near[m] = i
    d = np.sqrt(d2) / radius
    wgt = np.clip((1.0 - d) / max(1e-6, 1.0 - hardness), 0.0, 1.0)
    return wgt * wgt * (3 - 2 * wgt), near


@tool("texture_paint")
def texture_paint(a):
    o = core.get_obj(a, mesh=True)
    img = target_image(a, o)
    w, h = img.size
    r = float(a["radius"])
    if r <= 0:
        raise ToolError("BAD_ARGUMENT", "radius must be positive")
    tm = texel_map(o, w, h)
    pts = np.array(a["points"], dtype=np.float64)
    P = tm["pos"]
    lo, hi = pts.min(axis=0) - r * 1.1, pts.max(axis=0) + r * 1.1
    box = tm["valid"] & np.all((P >= lo) & (P <= hi), axis=2)
    ys, xs = np.nonzero(box)
    ts = _texel_size(o, tm, w, h)
    bb = core.bbox_dict([o])
    miss = ToolError("PAINT_MISSED", "The stroke touched no texels of %r" % o.name,
                     hint="The object spans %s to %s. One texel is about %.4g m here, so use a radius of at least %.4g m. "
                          "Points must be on or near the surface." % (bb["min"], bb["max"], ts, ts * 1.5))
    if not len(ys):
        raise miss
    hardness, r_w = float(a["hardness"]), r
    limit = 1.0 - min(0.9, 1.5 * ts / (r + 0.75 * ts))
    if hardness > limit:                 # a hard edge still fades over 1.5 texels, centred on the radius, so it is not stepped
        hardness, r_w = limit, r + 0.75 * ts
    wgt, near = _stroke_weight(P[ys, xs].astype(np.float64), pts, r_w, hardness)
    if not a["through"]:
        inv = o.matrix_world.inverted()
        nmat = o.matrix_world.to_3x3().inverted_safe().transposed()
        sn = []
        for p in pts:
            ok, _loc, nrm, _i = o.closest_point_on_mesh(inv @ Vector(p))
            sn.append(np.array((nmat @ nrm).normalized()) if ok else np.zeros(3))
        sn = np.array(sn)
        segn = sn if len(sn) == 1 else sn[:-1] + sn[1:]
        wgt = wgt * ((tm["nrm"][ys, xs] * segn[near]).sum(axis=1) > 0.0)   # only the side the stroke is on
    wgt = wgt * float(a["strength"])
    hit = wgt > 1e-4
    if not hit.any():
        raise miss
    _need_something(a)
    has_color = a.get("color") is not None
    if has_color:
        checkpoints.save_image(img)
        arr = read(img)
        _blend(arr, ys[hit], xs[hit], a["color"][:3], wgt[hit], a["blend"])
        _finish(img, arr, tm, a["margin"])
    from . import tools_pbr
    channels = tools_pbr.paint_channels(a, o, img, tm, ys[hit], xs[hit], wgt[hit], None)
    pp = P[ys[hit], xs[hit]]
    return {"object": o.name, "image": img.name, "texels_painted": int(hit.sum()), "channels": (["color"] if has_color else []) + channels,
            "surface_fraction": round(float(hit.sum()) / max(1, int(tm["valid"].sum())), 5),
            "bbox_world": {"min": rnd(pp.min(axis=0)), "max": rnd(pp.max(axis=0))}}


def _need_something(a):
    if all(a.get(k) is None for k in ("color", "roughness", "metallic", "height")):
        raise ToolError("BAD_ARGUMENT", "Nothing to paint: give color, roughness, metallic or height",
                        hint="color paints the colour texture; the other three paint the PBR maps made by pbr_create.")


def _box_blur(x, r):
    for ax in (0, 1):
        c = np.cumsum(np.pad(x, [(r + 1, r) if i == ax else (0, 0) for i in (0, 1)], mode="edge"), axis=ax, dtype=np.float64)
        n = x.shape[ax]
        x = (np.take(c, np.arange(n) + 2 * r + 1, axis=ax) - np.take(c, np.arange(n), axis=ax)) / (2 * r + 1)
    return x


def soften(wgt, valid, px):
    """Feather a 0-1 texel mask by about px texels without bleeding across the empty space between UV islands."""
    r = int(round(px))
    if r < 1:
        return wgt
    v = valid.astype(np.float64)
    num, den = wgt * v, v
    for _ in range(2):
        num, den = _box_blur(num, r), _box_blur(den, r)
    return np.where(valid, num / np.maximum(den, 1e-9), 0.0)


def _where_mask(a, o, tm):
    """A 0-1 weight per texel. Edges are feathered so a filled region does not end in a jagged, pixel-stepped line."""
    where = a["where"]
    hard = _where_hard(a, o, tm, False)
    if where == "all":
        return hard.astype(np.float64)
    f = a.get("feather")
    px = float(f) if f is not None else max(1.0, hard.shape[1] / 256.0)
    if px <= 0:
        return hard.astype(np.float64)
    if where == "box":
        return soften(hard.astype(np.float64), tm["valid"], px)
    # Regions chosen by face: on a smooth surface the edge is feathered; where faces meet at a hard edge (a box's top
    # against its sides) the edge is the real boundary and stays exact.
    smooth = (tm["nrm"] * tm["snrm"]).sum(axis=2) > 0.97
    soft = soften(_where_hard(a, o, tm, True).astype(np.float64), tm["valid"] & smooth, px)
    return np.where(smooth, soft, hard.astype(np.float64))


def _where_hard(a, o, tm, smooth):
    valid, where = tm["valid"], a["where"]
    if where == "all":
        return valid
    if where == "selected_faces":
        sel = np.empty(len(o.data.polygons), dtype=bool)
        o.data.polygons.foreach_get("select", sel)
        if not sel.any():
            raise ToolError("NOTHING_SELECTED", "No faces are selected on %r" % o.name, hint="Call select_elements with domain FACE first.")
        return valid & sel[np.maximum(tm["face"], 0)]
    if where == "material_slot":
        mi = np.empty(len(o.data.polygons), dtype=np.int32)
        o.data.polygons.foreach_get("material_index", mi)
        return valid & (mi[np.maximum(tm["face"], 0)] == int(a.get("slot") or 0))
    if where == "normal_direction":
        d = np.array(a.get("direction") or (0, 0, 0), dtype=np.float64)
        if np.linalg.norm(d) < 1e-9:
            raise ToolError("MISSING_ARGUMENT", "where=normal_direction needs direction, e.g. [0, 0, 1] for faces pointing up")
        d /= np.linalg.norm(d)
        if not smooth:
            return valid & ((tm["nrm"] @ d) >= math.cos(math.radians(a["angle_deg"])))
        ang = np.degrees(np.arccos(np.clip(tm["snrm"] @ d, -1.0, 1.0)))            # smooth normals: no facet-shaped steps
        soft = min(8.0, a["angle_deg"] * 0.25)
        return np.where(valid, np.clip((a["angle_deg"] + soft - ang) / max(1e-6, 2 * soft), 0.0, 1.0), 0.0)
    if a.get("box_min") is None or a.get("box_max") is None:
        raise ToolError("MISSING_ARGUMENT", "where=box needs box_min and box_max in world space")
    return valid & np.all((tm["pos"] >= np.array(a["box_min"])) & (tm["pos"] <= np.array(a["box_max"])), axis=2)


@tool("texture_fill")
def texture_fill(a):
    o = core.get_obj(a, mesh=True)
    img = target_image(a, o)
    w, h = img.size
    tm = texel_map(o, w, h)
    mask = _where_mask(a, o, tm)
    ys, xs = np.nonzero(mask > 0.004)
    if not len(ys):
        raise ToolError("FILL_EMPTY", "No texels of %r match where=%s" % (o.name, a["where"]),
                        hint="Check the direction, box or selection; object_info shows the object's bounds.")
    P = tm["pos"][ys, xs].astype(np.float64)
    _need_something(a)
    has_color = a.get("color") is not None
    col = np.empty((len(ys), 3), dtype=np.float64)
    col[:] = a["color"][:3] if has_color else (0.5, 0.5, 0.5)
    if a.get("color_b") is not None:
        ax = "xyz".index(a["gradient_axis"])
        rng = a.get("gradient_range")
        g0, g1 = (rng[0], rng[1]) if rng else (float(P[:, ax].min()), float(P[:, ax].max()))
        t = np.clip((P[:, ax] - g0) / max(1e-12, g1 - g0), 0.0, 1.0)[:, None]
        col = col * (1 - t) + np.array(a["color_b"][:3]) * t
    vary = None
    if a["noise"] > 0:
        nz = value_noise(P / max(1e-9, float(a["noise_scale"])))
        vary = float(a["noise"]) * (nz - 0.5) * 2.0
        col = col * (1.0 + vary[:, None])
    wgt = mask[ys, xs] * float(a["opacity"])
    if has_color:
        checkpoints.save_image(img)
        arr = read(img)
        _blend(arr, ys, xs, np.clip(col, 0, 1), wgt, a["blend"])
        if a["where"] == "all" and a.get("color_b") is None and a["noise"] == 0 and a["opacity"] >= 1 and a["blend"] == "mix":
            arr[~tm["valid"], :3] = a["color"][:3]
            arr[..., 3] = 1.0
            write(img, arr)
        else:
            _finish(img, arr, tm, a["margin"])
    from . import tools_pbr
    channels = tools_pbr.paint_channels(a, o, img, tm, ys, xs, wgt, vary)
    return {"object": o.name, "image": img.name, "texels_filled": int(len(ys)), "channels": (["color"] if has_color else []) + channels,
            "surface_fraction": round(len(ys) / max(1, int(tm["valid"].sum())), 5),
            "bbox_world": {"min": rnd(P.min(axis=0)), "max": rnd(P.max(axis=0))}}


@tool("texture_project")
def texture_project(a):
    o = core.get_obj(a, mesh=True)
    img = target_image(a, o)
    w, h = img.size
    tm = texel_map(o, w, h)
    smask = None
    photo = None
    if a.get("reference"):
        from . import tools_photo as ph
        cand_obj = core.scene().objects.get(a["reference"])
        if ph.is_photo(cand_obj):
            photo = cand_obj
    if photo is not None:
        if not photo.get("mf_solved"):
            raise ToolError("CAMERA_NOT_SOLVED", "Solve the photo's camera before projecting it",
                        hint="photo_match_camera photo=%r, then check photo_compare." % photo.name)
        pr, pu, pb, ppos, plens, pshift, piw, pih = ph.photo_geometry(photo)
        pmask, pinfo, src = ph.photo_mask(photo)
        smask = pmask if (a["use_silhouette"] and pinfo.get("extractable")) else None
        source = photo.name
        right = up = d = center = None
        ww = wh = 1.0
    elif a.get("reference"):
        ref = eye.get_ref(a["reference"])
        right, up, d, center, ww, wh = eye.ref_geometry(ref)
        src = eye.image_to_array(ref.data)
        if a["use_silhouette"]:
            m, info = eye.ref_mask(ref)
            smask = m if info.get("extractable") else None
        source = ref.name
    elif a.get("filepath") and a.get("view"):
        path = os.path.abspath(bpy.path.abspath(a["filepath"]))
        if not os.path.isfile(path):
            raise ToolError("FILE_NOT_FOUND", "No image file at %s" % path)
        src = eye.read_png(path)
        right, up, d = eye.view_basis(a["view"])
        lo, hi = core.world_bbox([o])
        cs = eye._corners(lo, hi)
        rs, us = [c.dot(right) for c in cs], [c.dot(up) for c in cs]
        ww, wh = max(rs) - min(rs), max(us) - min(us)
        mid = (lo + hi) / 2
        center = mid + right * ((max(rs) + min(rs)) / 2 - mid.dot(right)) + up * ((max(us) + min(us)) / 2 - mid.dot(up))
        source = os.path.basename(path)
    else:
        raise ToolError("MISSING_ARGUMENT", "Pass reference (a loaded reference), or filepath together with view")
    limit = math.cos(math.radians(a["facing_limit_deg"]))
    P = tm["pos"].astype(np.float64)
    if photo is not None:        # perspective: every texel looks at the camera along its own direction
        toward = ppos[None, None, :] - P
        tdist = np.linalg.norm(toward, axis=-1)
        dirs = toward / np.maximum(tdist, 1e-9)[..., None]
        facing = (tm["nrm"] * dirs).sum(-1)
        qx, qy, qok, _ = ph.project(P.reshape(-1, 3), pr, pu, pb, ppos, plens, pshift, piw, pih)
        u = (qx / piw).reshape(P.shape[:2])
        v = (qy / pih).reshape(P.shape[:2])
        facing = np.where(qok.reshape(P.shape[:2]), facing, -1.0)
    else:
        dn = np.array(d, dtype=np.float64)
        rn, un, cn = np.array(right, dtype=np.float64), np.array(up, dtype=np.float64), np.array(center, dtype=np.float64)
        facing = tm["nrm"] @ dn
        rel = P - cn
        u = rel @ rn / ww + 0.5
        v = 0.5 - rel @ un / wh
    cand = tm["valid"] & (facing > limit) & (u >= 0) & (u <= 1) & (v >= 0) & (v <= 1)
    sh, sw = src.shape[:2]
    fx = np.clip(u * sw - 0.5, 0, sw - 1)
    fy = np.clip(v * sh - 0.5, 0, sh - 1)
    if smask is not None:
        cand &= smask[np.clip(np.round(fy).astype(int), 0, sh - 1), np.clip(np.round(fx).astype(int), 0, sw - 1)]
    ys, xs = np.nonzero(cand)
    if not len(ys):
        raise ToolError("PROJECT_EMPTY", "No part of %r faces the %s view inside the image" % (o.name, source),
                        hint="Check the reference is calibrated over the model (silhouette_compare), or raise facing_limit_deg.")
    if a["occlusion"]:
        sc = core.scene()
        dg = bpy.context.evaluated_depsgraph_get()
        lo, hi = core.world_bbox([o])
        eps = max(1e-5, (hi - lo).length * 2e-4)
        stride = max(1, int(math.ceil(math.sqrt(len(ys) / 120000.0))))
        vis = np.ones((h, w), dtype=bool)
        dv = Vector(d) if photo is None else None
        nrm = tm["nrm"]
        for y, x in zip(ys.tolist(), xs.tolist()):
            if (y % stride) or (x % stride):
                continue
            if photo is None:
                org = Vector(P[y, x]) + Vector(nrm[y, x]) * eps + dv * eps
                vis[y:y + stride, x:x + stride] = not sc.ray_cast(dg, org, dv)[0]
            else:
                dvp = Vector(dirs[y, x])
                org = Vector(P[y, x]) + Vector(nrm[y, x]) * eps + dvp * eps
                vis[y:y + stride, x:x + stride] = not sc.ray_cast(dg, org, dvp, distance=float(tdist[y, x]))[0]
        keep = vis[ys, xs]
        ys, xs = ys[keep], xs[keep]
        if not len(ys):
            raise ToolError("PROJECT_EMPTY", "Everything facing the %s view is hidden behind other geometry" % source)
    x0 = np.floor(fx[ys, xs]).astype(int)
    y0 = np.floor(fy[ys, xs]).astype(int)
    x1, y1 = np.minimum(x0 + 1, sw - 1), np.minimum(y0 + 1, sh - 1)
    tx, ty = (fx[ys, xs] - x0)[:, None], (fy[ys, xs] - y0)[:, None]
    s3 = src[..., :3].astype(np.float64)
    col = (s3[y0, x0] * (1 - tx) + s3[y0, x1] * tx) * (1 - ty) + (s3[y1, x0] * (1 - tx) + s3[y1, x1] * tx) * ty
    soft = np.clip((facing[ys, xs] - limit) / max(1e-6, min(0.25, 1 - limit)), 0.0, 1.0)
    checkpoints.save_image(img)
    arr = read(img)
    _blend(arr, ys, xs, col, soft * float(a["opacity"]), "mix")
    _finish(img, arr, tm, a["margin"])
    return {"object": o.name, "image": img.name, "source": source, "texels_projected": int(len(ys)),
            "surface_fraction": round(len(ys) / max(1, int(tm["valid"].sum())), 5),
            "note": "Only surfaces facing this view were painted. Project the other views, then fill what is left."}


# --------------------------------------------------------------------------- tools: adjust / inspect / save

def _rgb_to_hsv(c):
    mx, mn = c.max(axis=-1), c.min(axis=-1)
    df = mx - mn
    hch = np.zeros_like(mx)
    m = df > 1e-12
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    i = m & (mx == r)
    hch[i] = ((g[i] - b[i]) / df[i]) % 6
    i = m & (mx == g) & (mx != r)
    hch[i] = (b[i] - r[i]) / df[i] + 2
    i = m & (mx == b) & (mx != r) & (mx != g)
    hch[i] = (r[i] - g[i]) / df[i] + 4
    return hch / 6.0, np.where(mx > 1e-12, df / np.maximum(mx, 1e-12), 0.0), mx


def _hsv_to_rgb(hch, s, v):
    i = np.floor(hch * 6).astype(int) % 6
    f = hch * 6 - np.floor(hch * 6)
    p, q, t = v * (1 - s), v * (1 - f * s), v * (1 - (1 - f) * s)
    out = np.empty(hch.shape + (3,), dtype=np.float64)
    for k, (rr, gg, bb) in enumerate(((v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q))):
        m = i == k
        out[m, 0], out[m, 1], out[m, 2] = rr[m], gg[m], bb[m]
    return out


def _box_mean(c, b):
    hh, ww = c.shape[:2]
    iy, ix = np.arange(0, hh, b), np.arange(0, ww, b)
    sums = np.add.reduceat(np.add.reduceat(c, iy, axis=0), ix, axis=1)
    ny, nx = np.diff(np.append(iy, hh)), np.diff(np.append(ix, ww))
    return sums / (ny[:, None, None] * nx[None, :, None]), ny, nx


@tool("texture_adjust")
def texture_adjust(a):
    img = get_image(a["image"])
    checkpoints.save_image(img)
    arr = read(img)
    c = arr[..., :3].astype(np.float64)
    applied = []
    if a["invert"]:
        c = 1.0 - c
        applied.append("invert")
    if a["hue_shift_deg"] or a["saturation"] != 1:
        hch, s, v = _rgb_to_hsv(c)
        c = _hsv_to_rgb((hch + a["hue_shift_deg"] / 360.0) % 1.0, np.clip(s * a["saturation"], 0, 1), v)
        applied.append("hue/saturation")
    if a["contrast"] != 1 or a["brightness"]:
        c = (c - 0.5) * a["contrast"] + 0.5 + a["brightness"]
        applied.append("brightness/contrast")
    if a["gamma"] != 1:
        c = np.clip(c, 0, 1) ** (1.0 / a["gamma"])
        applied.append("gamma")
    if a["blur"] > 0:
        k = int(a["blur"])
        for axis in (0, 1):
            pad = [(0, 0)] * 3
            pad[axis] = (k + 1, k)
            cs = np.cumsum(np.pad(c, pad, mode="edge"), axis=axis)
            n = c.shape[axis]
            c = (np.take(cs, np.arange(2 * k + 1, 2 * k + 1 + n), axis=axis) - np.take(cs, np.arange(0, n), axis=axis)) / (2 * k + 1)
        applied.append("blur %d px" % k)
    if a["pixelate"] > 1:
        b = int(a["pixelate"])
        avg, ny, nx = _box_mean(c, b)
        c = np.repeat(np.repeat(avg, ny, axis=0), nx, axis=1)
        applied.append("pixelate %d px" % b)
    if a["palette"] > 1:
        k = int(a["palette"])
        flat = c.reshape(-1, 3)
        rng = np.random.default_rng(0)
        sample = flat[rng.choice(len(flat), size=min(len(flat), 20000), replace=False)]
        cent = sample[rng.choice(len(sample), size=k, replace=False)].copy()
        for _ in range(10):
            lab = ((sample[:, None, :] - cent[None]) ** 2).sum(axis=2).argmin(axis=1)
            for j in range(k):
                if (lab == j).any():
                    cent[j] = sample[lab == j].mean(axis=0)
        for s0 in range(0, len(flat), 200000):
            part = flat[s0:s0 + 200000]
            part[:] = cent[((part[:, None, :] - cent[None]) ** 2).sum(axis=2).argmin(axis=1)]
        applied.append("palette of %d colours" % k)
    if a["posterize"] > 1:
        lv = int(a["posterize"])
        c = np.round(np.clip(c, 0, 1) * (lv - 1)) / (lv - 1)
        applied.append("posterize %d levels" % lv)
    if not applied:
        raise ToolError("MISSING_ARGUMENT", "No adjustment was asked for",
                        hint="Set at least one of brightness, contrast, saturation, hue_shift_deg, gamma, blur, pixelate, palette, posterize, invert.")
    arr[..., :3] = np.clip(c, 0, 1)
    write(img, arr)
    return {"image": img.name, "applied": applied}


def uv_stats(o, tm, w, h):
    uv = tm["uv"]
    oob = int(((uv < -1e-4) | (uv > 1.0001)).any(axis=1).sum())
    valid = int(tm["valid"].sum())
    ok = (tm["tri_area"] > 1e-14) & (tm["tri_uv_area"] > 1e-14)
    dens = np.sqrt(tm["tri_uv_area"][ok] * w * h / tm["tri_area"][ok]) if ok.any() else np.zeros(1)
    return {"coverage": round(valid / float(w * h), 4),
            "overlap_fraction": round(float((tm["cover"] > 1).sum()) / max(1, valid), 4),
            "out_of_bounds_loops": oob,
            "texel_density_px_per_m": {"min": round(float(dens.min()), 1), "median": round(float(np.median(dens)), 1),
                                       "max": round(float(dens.max()), 1)},
            "stretch_ratio": round(float(dens.max() / max(1e-9, dens.min())), 2),
            "unmapped_triangles": int((~ok).sum())}


@tool("texture_inspect")
def texture_inspect(a):
    o = core.get_obj(a["object"], mesh=True) if a.get("object") else None
    if a.get("image"):
        img = get_image(a["image"])
    elif o is not None:
        img = target_image(a, o)
    else:
        raise ToolError("MISSING_ARGUMENT", "Pass image or object")
    w, h = img.size
    arr = read(img)
    c = arr[..., :3]
    q = (np.clip(c, 0, 1) * 31).astype(np.int32)
    out = {"image": img.name, "size": [w, h], "mean_color": rnd(c.reshape(-1, 3).mean(axis=0), 3),
           "distinct_colors": int(len(np.unique(q[..., 0] * 1024 + q[..., 1] * 32 + q[..., 2]))),
           "is_flat": bool(c.reshape(-1, 3).std(axis=0).max() < 0.01),
           "saved": bool(img.packed_file or (img.filepath and not img.is_dirty)),
           "colorspace": img.colorspace_settings.name}
    step = max(1, int(math.ceil(max(w, h) / float(a["resolution"]))))
    prev = arr[::step, ::step].copy()
    prev[..., 3] = 1.0
    if o is not None:
        tm = texel_map(o, w, h)
        out["object"] = o.name
        out["uv"] = uv_stats(o, tm, w, h)
        out["texel_size_m"] = round(_texel_size(o, tm, w, h), 6)
        if a["uv_overlay"]:
            me = o.data
            ph, pw = prev.shape[:2]
            ls = np.empty(len(me.polygons), dtype=np.int32)
            lt = np.empty(len(me.polygons), dtype=np.int32)
            me.polygons.foreach_get("loop_start", ls)
            me.polygons.foreach_get("loop_total", lt)
            idx = np.arange(len(me.loops))
            poly_of = np.repeat(np.arange(len(ls)), lt)
            nxt = np.where(idx + 1 < (ls + lt)[poly_of], idx + 1, ls[poly_of])
            p0, p1 = tm["uv"][idx], tm["uv"][nxt]
            steps = int(min(512, max(2, np.abs((p1 - p0) * (pw, ph)).max() + 1)))
            t = np.linspace(0, 1, steps)[None, :, None]
            pts = p0[:, None, :] * (1 - t) + p1[:, None, :] * t
            xx = np.clip((pts[..., 0] * pw).astype(int), 0, pw - 1).ravel()
            yy = np.clip(((1 - pts[..., 1]) * ph).astype(int), 0, ph - 1).ravel()
            lum = prev[yy, xx, :3].mean(axis=1, keepdims=True)
            prev[yy, xx, :3] = np.where(lum > 0.5, 0.0, 1.0)
    path = core.out_path(a.get("filepath"), "texture")
    eye.write_png(path, prev)
    out["filepath"] = path
    out["images"] = [path]
    return out


@tool("texture_save")
def texture_save(a):
    img = get_image(a["image"])
    if not a.get("filepath"):
        img.pack()
        return {"image": img.name, "filepath": None, "backup": None, "packed": True,
                "note": "Stored inside the .blend; it is written when the file is saved."}
    path = os.path.abspath(bpy.path.abspath(a["filepath"]))
    if not path.lower().endswith(".png"):
        path += ".png"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    backup = core.backup_existing(path)
    eye.write_png(path, read(img))
    if img.packed_file:
        img.unpack(method="REMOVE")
    img.filepath = path
    img.source = "FILE"
    img.reload()
    img["mf_texture"] = True
    return {"image": img.name, "filepath": path, "backup": backup, "packed": False, "size_bytes": os.path.getsize(path)}


def pack_unsaved():
    """Called before the scene is saved: painted textures that live only in memory would be lost."""
    packed = []
    for img in bpy.data.images:
        if img.get("mf_texture") and not img.packed_file and (img.is_dirty or not img.filepath):
            try:
                img.pack()
                packed.append(img.name)
            except RuntimeError:
                pass
    return packed


# --------------------------------------------------------------------------- tools: bake

_BAKE = {"color": ("DIFFUSE", "base_color"), "ao": ("AO", "ao"), "normal": ("NORMAL", "normal"),
         "roughness": ("ROUGHNESS", "roughness"), "emission": ("EMIT", "emission"), "combined": ("COMBINED", None)}


@tool("texture_bake")
def texture_bake(a):
    o = core.get_obj(a, mesh=True)
    if not o.data.uv_layers:
        raise ToolError("NO_UVS", "%r has no UV map" % o.name, hint="Call uv_unwrap first.")
    btype, channel = _BAKE[a["type"]]
    sc = core.scene()
    name = a.get("image")
    if not name:
        from . import tools_pbr       # an object with a PBR set bakes into the set's own map
        first = next((m for m in o.data.materials if m is not None), None)
        own = tools_pbr.pbr_set(first).get(channel) if channel in ("ao", "normal", "roughness") else None
        name = own.name if own is not None else "%s_%s" % (o.name, a["type"])
    img = bpy.data.images.get(name)
    if img is None:
        img = bpy.data.images.new(name, int(a["size"]), int(a["size"]), alpha=True)
        checkpoints.note_new("images", img.name)
    else:
        checkpoints.save_image(img)
    if channel in NON_COLOR:
        set_colorspace(img, "Non-Color")
    mat, _made = _material_for(o)
    mats = [m for m in o.data.materials if m is not None]
    for m in mats:
        checkpoints.save_material(m)
        _bsdf(m)
    high = [core.get_obj(n, mesh=True) for n in (a.get("high_poly") or [])]
    if base_image(o) is img and a["type"] == "color":
        raise ToolError("BAD_ARGUMENT", "%r is already the base colour of %r; baking colour into it would read and write the same image" % (img.name, o.name),
                        hint="Pass another image name.")
    targets = []
    for m in mats:
        nt = m.node_tree
        node = nt.nodes.new("ShaderNodeTexImage")
        node.name = "mf_bake_target"
        node.image = img
        for n2 in nt.nodes:
            n2.select = False
        node.select = True
        nt.nodes.active = node
        targets.append((nt, node))
    saved = (sc.render.engine, sc.cycles.samples, sc.cycles.device)
    t0 = time.time()
    try:
        sc.render.engine = "CYCLES"
        sc.cycles.samples = int(a["samples"])
        sc.cycles.device = "CPU"
        for x in core.scene_objects():
            x.select_set(False)
        core.set_active(o)          # clears the selection, so select the sources afterwards
        for hp in high:
            hp.select_set(True)
        kw = dict(type=btype, margin=int(a["margin"]), use_clear=True, use_selected_to_active=bool(high))
        if btype == "DIFFUSE":
            kw["pass_filter"] = {"COLOR"}
        if high:
            kw["cage_extrusion"] = float(a["cage_extrusion"])
            kw["max_ray_distance"] = float(a["cage_extrusion"]) * 4
        try:
            res = bpy.ops.object.bake(**kw)
        except RuntimeError as e:
            raise ToolError("BAKE_FAILED", "Blender could not bake: %s" % str(e).strip()[:300],
                            hint="The object needs a UV map and a material; for high_poly the objects must overlap in space.")
        if "FINISHED" not in res:
            raise ToolError("BAKE_FAILED", "Bake returned %s" % sorted(res))
    finally:
        for nt, node in targets:
            nt.nodes.remove(node)
        sc.render.engine, sc.cycles.samples, sc.cycles.device = saved
    img["mf_texture"] = True
    connected = None
    if a["connect"] and channel:
        for m in mats:
            if channel == "normal":
                connect(m, channel, img, "linear", (1.0, 1.0), float(a["strength"]))
            else:
                connect(m, channel, img)
        connected = channel
    arr = read(img)
    out = {"object": o.name, "image": img.name, "type": a["type"], "size": list(img.size), "connected": connected,
           "mean_color": rnd(arr[..., :3].reshape(-1, 3).mean(axis=0), 3)}
    if a["type"] == "normal":
        out.update(_normal_detail(a, o, img, arr, mats, bool(high)))
    out["seconds"] = round(time.time() - t0, 2)
    return out


def cavity_from_normal(arr, valid):
    """0-1 map of creases and grooves in a tangent-space normal map (row 0 at the top): where the surface folds inward."""
    nx, ny = arr[..., 0].astype(np.float64) * 2 - 1, arr[..., 1].astype(np.float64) * 2 - 1
    div = (np.roll(nx, -1, 1) - np.roll(nx, 1, 1)) * 0.5 + (np.roll(ny, 1, 0) - np.roll(ny, -1, 0)) * 0.5
    inner = valid.copy()
    for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        inner &= np.roll(valid, (dy, dx), (0, 1))                 # island borders are not creases
    div = np.where(inner, div, 0.0)
    scale = 512.0 / arr.shape[1]                                   # the same groove gives the same value at any resolution
    cav = np.clip((-div - 0.01 * scale) / (0.085 * scale), 0.0, 1.0)      # only where the surface really folds inward
    wide = soften(cav, valid, max(1, int(round(1.0 / scale))))
    return np.clip(0.5 * cav + 0.7 * wide, 0.0, 1.0)


def _normal_detail(a, o, img, arr, mats, from_high):
    """After a normal bake: say how much detail arrived, and darken the creases in the colour so the detail reads at
    render size (a normal map alone only changes how light falls; small grooves vanish under soft light)."""
    h, w = arr.shape[:2]
    tm = texel_map(o, w, h)
    valid = tm["valid"]
    xy = (arr[..., :2].astype(np.float64) * 2 - 1)[valid]
    detail = float(np.sqrt((xy ** 2).sum(axis=1).mean())) if len(xy) else 0.0
    out = {"detail": round(detail, 4)}
    if detail < 0.01:
        out["warning"] = ("The normal map is almost flat: the high-poly detail is too shallow, or the rays missed it. "
                          "Make the detail deeper, or raise cage_extrusion.")
    amount = a.get("cavity")
    if amount is None:
        amount = 0.6 if from_high else 0.0
    if amount <= 0 or detail < 0.01:
        return out
    cav = cavity_from_normal(arr, valid)
    from . import tools_pbr
    done = []
    for m in mats[:1]:
        s = tools_pbr.pbr_set(m)
        base = s.get("base_color") or base_image(o)
        for ch, im in (("base_color", base), ("roughness", s.get("roughness")), ("ao", s.get("ao"))):
            if im is None or im is img:
                continue
            checkpoints.save_image(im)
            cur = read(im)
            c = cav if cur.shape[:2] == cav.shape else _resize(cav[..., None], cur.shape[1], cur.shape[0])[..., 0]
            if ch == "base_color":
                cur[..., :3] *= (1.0 - 0.75 * amount * c)[..., None].astype(np.float32)
            elif ch == "roughness":
                cur[..., :3] = np.clip(cur[..., :3] + (0.25 * amount * c)[..., None], 0, 1).astype(np.float32)
            else:
                cur[..., :3] = np.minimum(cur[..., :3], (1.0 - amount * c)[..., None]).astype(np.float32)
            write(im, cur)
            done.append(ch)
    out["cavity"] = {"amount": amount, "covered_fraction": round(float((cav[valid] > 0.2).mean()), 4) if valid.any() else 0.0, "darkened": done}
    if not done:
        out["cavity"]["note"] = "No colour texture to darken yet: call pbr_create or texture_create first, then bake again."
    return out


# --------------------------------------------------------------------------- tools: colour comparison

def _resize(arr, w, h):
    sh, sw = arr.shape[:2]
    if (sh, sw) == (h, w):
        return arr
    b = max(1, int(min(sh // h, sw // w)))
    if b > 1:
        avg, _ny, _nx = _box_mean(arr.astype(np.float64), b)
        arr = avg
        sh, sw = arr.shape[:2]
    yi = np.minimum(sh - 1, ((np.arange(h) + 0.5) * sh / h).astype(int))
    xi = np.minimum(sw - 1, ((np.arange(w) + 0.5) * sw / w).astype(int))
    return arr[yi][:, xi]


@tool("color_compare")
def color_compare(a):
    ref = eye.get_ref(a["reference"])
    objs = core.get_objs(a.get("objects"))
    right, up, d, center, ww, wh = eye.ref_geometry(ref)
    res = a["resolution"]
    w = max(16, int(round(res * ww / max(ww, wh))))
    h = max(16, int(round(res * wh / max(ww, wh))))
    lo, hi = core.world_bbox(objs)
    reach = max((p - center).dot(d) for p in eye._corners(lo, hi)) + 1.0
    cam_m = eye.basis_matrix(right, up, d, center + d * reach)
    tmp = os.path.join(core.out_dir(), "_albedo.png")
    eye.render_to_file(tmp, cam_m, max(ww, wh), (w, h), "albedo", "auto", objs, True,
                       clip_end=reach * 2 + (hi - lo).length + 10)
    model = _resize(eye.read_png(tmp), w, h)
    os.remove(tmp)
    refc = _resize(eye.image_to_array(ref.data), w, h)
    full, info = eye.ref_mask(ref)
    refm = eye.resample_mask(full, w, h)
    both = (model[..., 3] > 0.5) & refm
    inner = both.copy()   # drop the one-pixel rim, where edges are blended with the background
    inner[1:] &= both[:-1]
    inner[:-1] &= both[1:]
    inner[:, 1:] &= both[:, :-1]
    inner[:, :-1] &= both[:, 1:]
    if inner.sum() < 16:
        raise ToolError("EMPTY_COMPARISON", "The model and the reference do not overlap in this view",
                        hint="Match the shape first: silhouette_compare should be above about 0.8 before colours are compared.")
    diff = np.abs(model[..., :3] - refc[..., :3]).mean(axis=2)
    mean = float(diff[inner].mean())
    ys, xs = np.nonzero(inner)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    g = int(a["grid"])
    cells = []
    dg = bpy.context.evaluated_depsgraph_get()
    sc = core.scene()
    names = {o.name for o in objs}
    for gy in range(g):
        for gx in range(g):
            cy0, cy1 = y0 + (y1 - y0) * gy // g, y0 + (y1 - y0) * (gy + 1) // g
            cx0, cx1 = x0 + (x1 - x0) * gx // g, x0 + (x1 - x0) * (gx + 1) // g
            m = inner[cy0:cy1, cx0:cx1]
            if m.sum() < max(4, 0.2 * m.size):
                continue
            rc = refc[cy0:cy1, cx0:cx1, :3][m].mean(axis=0)
            mc = model[cy0:cy1, cx0:cx1, :3][m].mean(axis=0)
            dd = float(diff[cy0:cy1, cx0:cx1][m].mean())
            my, mx = np.nonzero(m)
            px, py = cx0 + float(mx.mean()) + 0.5, cy0 + float(my.mean()) + 0.5
            plane = center + right * ((px / w - 0.5) * ww) + up * ((0.5 - py / h) * wh)
            hit, loc, _n, _i, hob, _m = sc.ray_cast(dg, plane + d * reach, -d)
            cell = {"difference": round(dd, 4), "reference_rgb": rnd(rc, 3), "model_rgb": rnd(mc, 3),
                    "plane_point": rnd(plane), "size_m": round(max(cx1 - cx0, cy1 - cy0) * ww / w, 4)}
            if hit and hob is not None and hob.name in names:
                cell["surface_point"] = rnd(loc)
                cell["object"] = hob.name
                cell["fix"] = "texture_paint on %s at %s with color %s and radius about %.3g" % (
                    hob.name, rnd(loc, 4), rnd(rc, 3), cell["size_m"] * 0.6)
            cells.append(cell)
    cells.sort(key=lambda c: -c["difference"])
    worst = [c for c in cells if c["difference"] > a["tolerance"]][:a["max_regions"]]
    heat = np.zeros((h, w, 3), dtype=np.float32)
    heat[..., 0] = np.clip(diff * 3, 0, 1) * inner
    heat[..., 1] = (1 - np.clip(diff * 3, 0, 1)) * inner * 0.6
    panel = np.concatenate([np.where(refm[..., None], refc[..., :3], 0.1), np.full((h, 4, 3), 0.3),
                            np.where((model[..., 3] > 0.5)[..., None], model[..., :3], 0.1), np.full((h, 4, 3), 0.3), heat], axis=1)
    path = core.out_path(a.get("filepath"), "color_%s" % ref.name)
    eye.write_png(path, panel.astype(np.float32))
    score = round(1.0 - mean, 4)
    log = core.STATE.setdefault("color_log", {}).setdefault(ref.name, [])
    entry = {"iteration": len(log) + 1, "score": score, "label": a.get("label"), "time": time.strftime("%H:%M:%S")}
    if a["log"]:
        log.append(entry)
    hist = log if a["log"] else log + [entry]
    flattened = len(hist) >= 4 and (score - hist[-4]["score"]) < eye.FLATTEN_DELTA
    out = {"reference": ref.name, "axis": ref["mf_axis"], "score": score, "mean_difference": round(mean, 4),
           "iteration": entry["iteration"], "history": [e["score"] for e in hist][-8:],
           "reached_threshold": score >= a["threshold"], "flattened": flattened, "done": score >= a["threshold"] or flattened,
           "compared_px": int(inner.sum()), "regions": worst, "overlay": path, "images": [path],
           "note": "Overlay panels: reference, model, difference (red = wrong colour). Colours are compared unlit."}
    if float(refc[..., :3][refm].std(axis=0).max()) < 0.02:
        out["warning"] = "This reference is one flat colour (a silhouette); it carries no colour information to match."
    return out
