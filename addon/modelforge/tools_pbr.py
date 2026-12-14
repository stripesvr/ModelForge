"""PBR texture sets: base colour, roughness, metallic, height, normal and ambient occlusion that belong together.

A set is a group of images wired into one material. The height map is the source of the normal map: whenever
height changes, the normal map is recomputed from it, so the two never disagree. Sets are either generated
(tileable procedural surfaces) or created blank for an object and painted with texture_fill / texture_paint,
which can write colour, roughness, metallic and height in one call.
"""
import math
import os

import bpy
import numpy as np

from . import core, checkpoints
from . import tools_eye as eye
from . import tools_texture as tex
from .core import ToolError, tool, rnd

CHANNELS = ("base_color", "roughness", "metallic", "normal", "ao", "height")
SUFFIX = {"base_color": "BaseColor", "roughness": "Roughness", "metallic": "Metallic", "normal": "Normal", "ao": "AO", "height": "Height"}


# --------------------------------------------------------------------------- the set

def pbr_set(mat):
    """{channel: image} for the maps this material uses."""
    out = {}
    if mat is None or not mat.use_nodes:
        return out
    for ch in ("base_color", "roughness", "metallic", "normal", "ao"):
        node = mat.node_tree.nodes.get("mf_" + ch)
        if node is not None and node.image is not None:
            out[ch] = node.image
    h = bpy.data.images.get(mat.get("mf_height", ""))
    if h is not None:
        out["height"] = h
    return out


def material_of(a):
    if a.get("material"):
        mat = bpy.data.materials.get(a["material"])
        if mat is None:
            raise ToolError("MATERIAL_NOT_FOUND", "No material named %r" % a["material"],
                            hint="Materials: %s" % [m.name for m in bpy.data.materials if not m.name.startswith(core.SNAP_PREFIX)])
        return mat
    o = core.get_obj(a, mesh=True)
    mats = [m for m in o.data.materials if m is not None]
    if not mats:
        raise ToolError("NO_MATERIAL", "%r has no material" % o.name, hint="Call pbr_create or pbr_generate with object=%r first." % o.name)
    return mats[0]


def normal_from_height(h, strength=1.0, wrap=True):
    """Tangent-space normal map (OpenGL convention, +Y up) from a height field with row 0 at the top."""
    if wrap:
        dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5
        dv = (np.roll(h, 1, 0) - np.roll(h, -1, 0)) * 0.5        # v grows upward, rows grow downward
    else:
        p = np.pad(h, 1, mode="edge")
        dx = (p[1:-1, 2:] - p[1:-1, :-2]) * 0.5
        dv = (p[:-2, 1:-1] - p[2:, 1:-1]) * 0.5
    s = float(strength) * 4.0 * (h.shape[1] / 512.0)             # the same bump looks the same at any resolution
    n = np.stack([-dx * s, -dv * s, np.ones_like(h)], axis=2)
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    out = np.ones(h.shape + (4,), dtype=np.float32)
    out[..., :3] = n * 0.5 + 0.5
    return out


def _image(name, size, colorspace):
    img = bpy.data.images.get(name)
    if img is not None and tuple(img.size) != (size, size):
        checkpoints.save_image(img)
        img.scale(size, size)
    elif img is not None:
        checkpoints.save_image(img)
    else:
        img = bpy.data.images.new(name, size, size, alpha=True)
        checkpoints.note_new("images", img.name)
    tex.set_colorspace(img, colorspace)
    return img


def _store(name, size, maps):
    """Write {channel: array} into images named <name>_<Channel>. Arrays are (h, w) or (h, w, 3)."""
    images = {}
    for ch, arr in maps.items():
        img = _image("%s_%s" % (name, SUFFIX[ch]), size, "sRGB" if ch == "base_color" else "Non-Color")
        full = np.ones((size, size, 4), dtype=np.float32)
        full[..., :3] = arr if arr.ndim == 3 else arr[..., None]
        tex.write(img, full)
        tex.set_colorspace(img, "sRGB" if ch == "base_color" else "Non-Color")
        images[ch] = img
    return images


def _wire(mat, images, uv_scale=(1.0, 1.0), normal_strength=1.0, interpolation="linear"):
    for ch in ("base_color", "roughness", "metallic", "normal", "ao"):
        if ch in images:
            tex.connect(mat, ch, images[ch], interpolation, uv_scale, 1.0)
    if "height" in images:
        mat["mf_height"] = images["height"].name
    mat["mf_normal_strength"] = float(normal_strength)
    base = images.get("base_color")
    if base is not None:
        mean = tex.read(base)[..., :3].reshape(-1, 3).mean(axis=0)
        mat.diffuse_color = core.to_linear([float(x) for x in mean]) + [1.0]


def refresh_normal(mat, wrap=False):
    s = pbr_set(mat)
    if "height" in s and "normal" in s:
        checkpoints.save_image(s["normal"])
        h = tex.read(s["height"])[..., 0].astype(np.float64)
        tex.write(s["normal"], normal_from_height(h, mat.get("mf_normal_strength", 1.0), wrap))
        return True
    return False


def paint_channels(a, o, base, tm, ys, xs, wgt, vary=None):
    """Called by texture_fill / texture_paint: write roughness, metallic and height where the colour went."""
    vals = {c: a.get(c) for c in ("roughness", "metallic", "height") if a.get(c) is not None}
    if not vals:
        return []
    mats = [m for m in o.data.materials if m is not None]
    s = pbr_set(mats[0]) if mats else {}
    for ch, v in vals.items():
        img = s.get(ch)
        if img is None:
            raise ToolError("NO_PBR_SET", "%r has no %s map to paint on" % (o.name, ch),
                            hint="Call pbr_create with object=%r first; it keeps the colour texture and adds the other maps." % o.name)
        if tuple(img.size) != tuple(base.size):
            raise ToolError("SIZE_MISMATCH", "The %s map is %dx%d but the colour texture is %dx%d" % (ch, img.size[0], img.size[1], base.size[0], base.size[1]),
                            hint="Recreate the set with pbr_create so all maps share one size.")
        checkpoints.save_image(img)
        arr = tex.read(img)
        col = np.empty((len(ys), 3))
        col[:] = v
        if vary is not None and ch != "metallic":                     # metal is either on or off
            col = np.clip(col + (vary[:, None] * (0.5 if ch == "roughness" else 0.25)), 0.0, 1.0)
        tex._blend(arr, ys, xs, col, wgt, "mix")
        tex._finish(img, arr, tm, a["margin"])
    if "height" in vals:
        refresh_normal(mats[0])
    return sorted(vals)


# --------------------------------------------------------------------------- procedural building blocks

def tile_noise(n, cells, rng, octaves=4):
    """Seamlessly tiling smooth noise in 0..1."""
    out, amp, tot = np.zeros((n, n)), 1.0, 0.0
    for o in range(octaves):
        c = max(1, int(round(cells * 2 ** o)))
        if c > n // 2:
            if o:
                break
            c = n // 2
        g = rng.random((c, c))
        t = np.arange(n) * c / n
        i0 = np.floor(t).astype(int)
        f = t - i0
        f = f * f * (3 - 2 * f)
        i1 = (i0 + 1) % c
        fx, fy = f[None, :], f[:, None]
        out += amp * ((g[i0][:, i0] * (1 - fx) + g[i0][:, i1] * fx) * (1 - fy) + (g[i1][:, i0] * (1 - fx) + g[i1][:, i1] * fx) * fy)
        tot += amp
        amp *= 0.5
    out /= max(tot, 1e-9)
    lo, hi = out.min(), out.max()
    return (out - lo) / max(hi - lo, 1e-9)


def _smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _blur_wrap(h, r):
    acc = np.zeros_like(h)
    for axis in (0, 1):
        acc = np.zeros_like(h)
        for k in range(-r, r + 1):
            acc += np.roll(h, k, axis)
        h = acc / (2 * r + 1)
    return h


def _mix(c0, c1, t):
    return np.asarray(c0)[None, None, :] * (1 - t[..., None]) + np.asarray(c1)[None, None, :] * t[..., None]


def _grid(n):
    y, x = np.mgrid[0:n, 0:n]
    return (x + 0.5) / n, (y + 0.5) / n


def _cells(n, cols, rows, offset, rng):
    """Brick-like layout: per-texel distance to the cell edge (in cell heights), and a random value per cell."""
    u, v = _grid(n)
    v = v * rows
    row = np.floor(v).astype(int) % rows
    u = u * cols + offset * (row % 2)
    col = np.floor(u).astype(int) % cols
    fu, fv = u - np.floor(u), v - np.floor(v)
    aspect = rows / cols                                  # cell width in units of cell height
    dist = np.minimum(np.minimum(fu, 1 - fu) * aspect, np.minimum(fv, 1 - fv))
    return dist, rng.random((rows, cols))[row, col], fu, fv


def gen_bricks(n, scale, c, rng):
    cols, rows = scale, scale * 2
    dist, rid, _fu, _fv = _cells(n, cols, rows, 0.5, rng)
    fine, coarse = tile_noise(n, scale * 12, rng, 3), tile_noise(n, scale * 2, rng, 3)
    brick = _smooth(0.06, 0.13, dist)
    height = brick * (0.7 + 0.18 * rid + 0.1 * fine) + (1 - brick) * (0.22 + 0.1 * fine)
    col = _mix(c[1], c[0], brick) * (1 + (brick * ((rid - 0.5) * 0.45 + (coarse - 0.5) * 0.25) + (fine - 0.5) * 0.12))[..., None]
    rough = brick * (0.82 + 0.1 * fine) + (1 - brick) * 0.95
    return height, col, rough, np.zeros((n, n))


def gen_tiles(n, scale, c, rng):
    dist, rid, _fu, _fv = _cells(n, scale, scale, 0.0, rng)
    fine = tile_noise(n, scale * 10, rng, 3)
    tile = _smooth(0.02, 0.05, dist)
    height = tile * (0.8 + 0.03 * rid) + (1 - tile) * 0.4
    col = _mix(c[1], c[0], tile) * (1 + tile * (rid - 0.5) * 0.12 + (fine - 0.5) * 0.04)[..., None]
    rough = tile * (0.12 + 0.1 * fine) + (1 - tile) * 0.85
    return height, col, rough, np.zeros((n, n))


def gen_planks(n, scale, c, rng):
    u, v = _grid(n)
    plank = np.floor(u * scale).astype(int) % scale
    fu = u * scale - np.floor(u * scale)
    shift = rng.random(scale)[plank]
    vv = (v * 2 + shift) % 1.0                                         # two boards per tile along the length, staggered
    board = (np.floor(v * 2 + shift).astype(int) % 2) + plank * 2
    rid = rng.random(scale * 2)[board]
    gap = np.minimum(np.minimum(fu, 1 - fu), np.minimum(vv, 1 - vv) * (0.5 * scale))
    wood = _smooth(0.015, 0.04, gap)
    streak = tile_noise(n, scale * 10, rng, 3)
    grain = _blur_wrap(streak, 1)
    for _ in range(3):                                                 # stretch the noise along the boards
        acc = np.zeros_like(grain)
        for k in range(-6, 7):
            acc += np.roll(grain, k * max(1, n // 256), 0)
        grain = acc / 13.0
    grain = (grain - grain.min()) / max(1e-9, grain.max() - grain.min())
    height = wood * (0.7 + 0.12 * grain + 0.06 * rid) + (1 - wood) * 0.2
    col = _mix(c[1], c[0], grain) * (0.85 + 0.3 * rid)[..., None] * (0.35 + 0.65 * wood)[..., None]
    rough = wood * (0.55 + 0.2 * grain) + (1 - wood) * 0.9
    return height, col, rough, np.zeros((n, n))


def gen_stone(n, scale, c, rng):
    big, mid, fine = tile_noise(n, scale, rng, 5), tile_noise(n, scale * 3, rng, 4), tile_noise(n, scale * 16, rng, 3)
    crack = 1 - np.abs(2 * tile_noise(n, scale * 2, rng, 4) - 1)
    crack = _smooth(0.9, 0.99, crack)
    height = np.clip(0.2 + 0.6 * big + 0.15 * mid + 0.05 * fine - 0.35 * crack, 0, 1)
    col = _mix(c[0], c[1], big * 0.7 + mid * 0.3) * (1 - 0.5 * crack + (fine - 0.5) * 0.15)[..., None]
    rough = np.clip(0.78 + 0.15 * mid + 0.07 * crack, 0, 1)
    return height, col, rough, np.zeros((n, n))


def gen_concrete(n, scale, c, rng):
    big, fine = tile_noise(n, scale, rng, 4), tile_noise(n, scale * 24, rng, 3)
    pits = _smooth(0.78, 0.86, tile_noise(n, scale * 14, rng, 2))
    height = np.clip(0.6 + 0.12 * big + 0.06 * fine - 0.4 * pits, 0, 1)
    col = _mix(c[0], c[1], big) * (1 + (fine - 0.5) * 0.12 - 0.3 * pits)[..., None]
    rough = np.clip(0.8 + 0.12 * fine, 0, 1)
    return height, col, rough, np.zeros((n, n))


def gen_metal_plates(n, scale, c, rng):
    dist, rid, fu, fv = _cells(n, scale, scale, 0.0, rng)
    plate = _smooth(0.015, 0.035, dist)
    r = np.sqrt((np.minimum(fu, 1 - fu) - 0.1) ** 2 + (np.minimum(fv, 1 - fv) - 0.1) ** 2)
    rivet = 1 - _smooth(0.03, 0.045, r)
    streak = tile_noise(n, scale * 20, rng, 2)
    brushed = _blur_wrap(streak, 1)
    acc = np.zeros_like(brushed)
    for k in range(-10, 11):
        acc += np.roll(brushed, k * max(1, n // 256), 1)
    brushed = acc / 21.0
    brushed = (brushed - brushed.min()) / max(1e-9, brushed.max() - brushed.min())
    height = np.clip(plate * (0.55 + 0.03 * rid) + (1 - plate) * 0.25 + rivet * 0.3, 0, 1)
    col = _mix(c[1], c[0], plate) * (0.92 + 0.12 * rid + (brushed - 0.5) * 0.1)[..., None]
    rough = np.clip(plate * (0.28 + 0.25 * brushed) + (1 - plate) * 0.6 - rivet * 0.05, 0, 1)
    return height, col, rough, np.ones((n, n))


def gen_rusty_metal(n, scale, c, rng):
    big, fine = tile_noise(n, scale, rng, 5), tile_noise(n, scale * 16, rng, 3)
    rust = _smooth(0.47, 0.58, big * 0.8 + fine * 0.2)
    pits = tile_noise(n, scale * 8, rng, 2)
    height = np.clip(0.45 + rust * (0.1 + 0.25 * fine + 0.15 * pits) + (1 - rust) * 0.02 * fine, 0, 1)
    col = _mix(c[0], c[1], rust) * (1 + rust * (fine - 0.5) * 0.6 + (1 - rust) * (fine - 0.5) * 0.06)[..., None]
    rough = (1 - rust) * (0.3 + 0.1 * fine) + rust * (0.85 + 0.1 * fine)
    return height, col, rough, 1.0 - rust


def gen_fabric(n, scale, c, rng):
    u, v = _grid(n)
    t = scale * 12
    over = (np.floor(u * t) + np.floor(v * t)) % 2
    warp, weft = np.abs(np.sin(np.pi * u * t)), np.abs(np.sin(np.pi * v * t))
    fine = tile_noise(n, scale * 20, rng, 2)
    height = np.clip(np.where(over > 0, 0.45 + 0.5 * weft * (0.6 + 0.4 * warp), 0.45 + 0.5 * warp * (0.6 + 0.4 * weft)) + (fine - 0.5) * 0.08, 0, 1)
    col = _mix(c[1], c[0], height) * (1 + (fine - 0.5) * 0.15)[..., None]
    rough = np.clip(0.88 + 0.08 * fine, 0, 1)
    return height, col, rough, np.zeros((n, n))


PATTERNS = {
    # name: (generator, default colours [main, secondary], default scale, normal strength)
    "bricks": (gen_bricks, [[0.60, 0.25, 0.18], [0.62, 0.60, 0.56]], 4, 1.0),
    "tiles": (gen_tiles, [[0.85, 0.86, 0.84], [0.35, 0.35, 0.36]], 4, 0.8),
    "planks": (gen_planks, [[0.36, 0.22, 0.12], [0.62, 0.43, 0.25]], 6, 0.8),
    "stone": (gen_stone, [[0.33, 0.32, 0.31], [0.62, 0.60, 0.56]], 3, 1.2),
    "concrete": (gen_concrete, [[0.52, 0.52, 0.51], [0.66, 0.65, 0.63]], 3, 0.6),
    "metal_plates": (gen_metal_plates, [[0.62, 0.63, 0.65], [0.25, 0.25, 0.26]], 3, 0.8),
    "rusty_metal": (gen_rusty_metal, [[0.60, 0.61, 0.63], [0.45, 0.20, 0.08]], 3, 1.5),
    "fabric": (gen_fabric, [[0.25, 0.35, 0.60], [0.12, 0.18, 0.33]], 3, 0.6),
}


def _ao_from_height(h):
    r = max(1, h.shape[0] // 64)
    return np.clip(1.0 - 2.2 * np.clip(_blur_wrap(h, r) - h, 0, 1), 0.0, 1.0)


# --------------------------------------------------------------------------- tools

@tool("pbr_generate")
def pbr_generate(a):
    gen, colors, scale, nstr = PATTERNS[a["pattern"]]
    name = a.get("name") or a["pattern"].title().replace("_", "")
    n = int(a["size"])
    given = a.get("colors") or []
    c = [list(given[i])[:3] if i < len(given) else colors[i] for i in range(2)]
    rng = np.random.default_rng(int(a["seed"]))
    height, col, rough, metal = gen(n, int(a.get("scale") or scale), c, rng)
    if a.get("roughness_offset"):
        rough = rough + a["roughness_offset"]
    strength = a.get("normal_strength") or nstr
    maps = {"base_color": np.clip(col, 0, 1), "roughness": np.clip(rough, 0.02, 1), "metallic": np.clip(metal, 0, 1),
            "height": np.clip(height, 0, 1), "ao": _ao_from_height(height),
            "normal": normal_from_height(height, strength, True)[..., :3]}
    images = _store(name, n, maps)
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        checkpoints.note_new("materials", mat.name)
    else:
        checkpoints.save_material(mat)
    tex._bsdf(mat)
    _wire(mat, images, a["uv_scale"], strength, "closest" if a["pixel_art"] else "linear")
    mat["mf_tileable"] = True
    out = {"material": mat.name, "pattern": a["pattern"], "size": [n, n], "tileable": True, "seed": a["seed"],
           "maps": {ch: img.name for ch, img in images.items()}, "assigned_to": None,
           "stats": {"roughness_mean": round(float(maps["roughness"].mean()), 3), "metallic_mean": round(float(maps["metallic"].mean()), 3),
                     "base_color_mean": rnd(maps["base_color"].reshape(-1, 3).mean(axis=0), 3)}}
    if a.get("object"):
        from .tools_surface import _assign
        o = core.get_obj(a["object"], mesh=True)
        _assign(o, mat, None, False)
        out["assigned_to"] = o.name
        if not o.data.uv_layers:
            o.data.uv_layers.new(name="UVMap")
            core.set_active(o)
            bpy.ops.object.mode_set(mode="EDIT")
            try:
                bpy.ops.mesh.select_all(action="SELECT")
                bpy.ops.uv.cube_project(scale_to_bounds=True)
            finally:
                bpy.ops.object.mode_set(mode="OBJECT")
            out["note"] = ("%s had no UV map, so one was made by box projection: each side shows the texture uv_scale times. "
                           "Call uv_unwrap for a different layout (sphere, cylinder, smart_project)." % o.name)
    return out


@tool("pbr_create")
def pbr_create(a):
    o = core.get_obj(a, mesh=True)
    got = tex._material_for(o)
    mat = got[0] if isinstance(got, tuple) else got
    # one set per material: on an object with several materials, maps named after the object would overwrite each other
    name = a.get("name") or (o.name if len([m for m in o.data.materials if m is not None]) <= 1 else mat.name)
    checkpoints.save_material(mat)
    have = pbr_set(mat)
    base = have.get("base_color") or tex.material_base_image(mat)     # this material's own, never another slot's
    n = int(base.size[0]) if base is not None else int(a["size"])
    if base is not None and base.size[0] != base.size[1]:
        raise ToolError("BAD_ARGUMENT", "The existing colour texture %r is not square" % base.name, hint="Pass a new name to start a fresh set.")
    maps = {}
    if base is None:
        maps["base_color"] = np.broadcast_to(np.asarray(a["color"][:3], dtype=np.float64), (n, n, 3)).copy()
    for ch, v in (("roughness", a["roughness"]), ("metallic", a["metallic"]), ("height", 0.5), ("ao", 1.0)):
        if ch not in have:
            maps[ch] = np.full((n, n), float(v))
    if "normal" not in have:
        maps["normal"] = normal_from_height(np.full((n, n), 0.5), 1.0, False)[..., :3]
    images = dict(have)
    if base is not None:
        images["base_color"] = base
    images.update(_store(name, n, maps))
    _wire(mat, images, (1.0, 1.0), a["normal_strength"], "closest" if a["pixel_art"] else "linear")
    out = {"object": o.name, "material": mat.name, "size": [n, n], "maps": {ch: img.name for ch, img in images.items()},
           "kept": sorted(have) + (["base_color"] if base is not None and "base_color" not in have else []), "created": sorted(maps),
           "paint_with": "texture_fill and texture_paint take roughness, metallic and height as well as color; the normal map follows height."}
    if not o.data.uv_layers:
        out["note"] = "%s has no UV map yet: call uv_unwrap before painting." % o.name
    return out


@tool("texture_height_to_normal")
def texture_height_to_normal(a):
    src = tex.get_image(a["height"])
    w, h = src.size
    if w != h:
        raise ToolError("BAD_ARGUMENT", "The height image must be square, got %dx%d" % (w, h))
    arr = tex.read(src)[..., :3].mean(axis=2).astype(np.float64)
    name = a.get("normal") or (src.name[:-len("Height")] + "Normal" if src.name.endswith("Height") else src.name + "_Normal")
    img = _image(name, w, "Non-Color")
    nm = normal_from_height(arr, a["strength"], a["tileable"])
    if a["invert"]:
        nm[..., :2] = 1.0 - nm[..., :2]
    tex.write(img, nm)
    tex.set_colorspace(img, "Non-Color")
    out = {"height": src.name, "normal": img.name, "size": [w, h], "connected": None,
           "flatness": round(float(nm[..., 2].mean()), 4)}
    if a.get("material"):
        mat = material_of(a)
        checkpoints.save_material(mat)
        tex.connect(mat, "normal", img)
        mat["mf_height"] = src.name
        mat["mf_normal_strength"] = float(a["strength"])
        out["connected"] = mat.name
    return out


def _seam(arr):
    """Wrap-around step at the image edges, relative to the sharpest step between neighbouring rows or columns inside
    the image. At or below 1 the edges join no worse than the pattern's own lines; a texture that does not tile is far above."""
    g = arr.astype(np.float64)
    cols = np.abs(np.diff(g, axis=1)).mean(axis=0)
    rows = np.abs(np.diff(g, axis=0)).mean(axis=1)
    return max(np.abs(g[:, 0] - g[:, -1]).mean() / max(cols.max(), 1e-4), np.abs(g[0] - g[-1]).mean() / max(rows.max(), 1e-4))


@tool("pbr_inspect")
def pbr_inspect(a):
    mat = material_of(a)
    s = pbr_set(mat)
    if not s:
        raise ToolError("NO_PBR_SET", "Material %r has no texture maps" % mat.name, hint="Create them with pbr_generate or pbr_create.")
    checks = []

    def add(name, status, detail, fix=None):
        checks.append({"check": name, "status": status, "detail": detail, "fix": fix})

    data = {ch: tex.read(img) for ch, img in s.items()}
    for ch in ("base_color", "roughness", "metallic", "normal"):
        if ch not in s:
            add(ch, "warn", "No %s map; the material uses one value for the whole surface" % ch, "pbr_create adds the missing maps")
    sizes = {tuple(img.size) for img in s.values()}
    add("sizes", "pass" if len(sizes) == 1 else "warn", "All maps are %dx%d" % next(iter(sizes)) if len(sizes) == 1 else "Maps differ in size: %s" % sorted(sizes))
    for ch, img in s.items():
        want = "sRGB" if ch == "base_color" else "Non-Color"
        if img.colorspace_settings.name != want:
            add("colorspace", "fail", "%s map %r is %s, should be %s" % (ch, img.name, img.colorspace_settings.name, want),
                "material_set_texture with channel=%s sets it" % ch)
    if "base_color" in data:
        lum = data["base_color"][..., :3].mean(axis=2)
        dark, bright = float((lum < 0.04).mean()), float((lum > 0.95).mean())
        if dark > 0.2 or bright > 0.2:
            add("base_color_range", "warn", "%.0f%% of the colour is nearly black and %.0f%% nearly white; real surfaces sit between about 0.04 and 0.95" % (dark * 100, bright * 100),
                "texture_adjust brightness / contrast")
        else:
            add("base_color_range", "pass", "Colours are within a physically plausible range")
    if "roughness" in data:
        r = data["roughness"][..., 0]
        if float(r.std()) < 0.005:
            add("roughness_variation", "warn", "Roughness is one flat value (%.2f); surfaces look more real with some variation" % float(r.mean()),
                "texture_fill with roughness and noise, or paint worn areas smoother")
        else:
            add("roughness_variation", "pass", "Roughness ranges %.2f to %.2f" % (float(r.min()), float(r.max())))
    if "metallic" in data:
        m = data["metallic"][..., 0]
        mid = float(((m > 0.15) & (m < 0.85)).mean())
        add("metallic_binary", "warn" if mid > 0.25 else "pass",
            "%.0f%% of the metallic map is in between metal and non-metal; it should be nearly all 0 or 1" % (mid * 100) if mid > 0.25
            else "Metallic is %.0f%% metal, with clean transitions" % (float((m > 0.5).mean()) * 100))
    if "normal" in data:
        nrm = data["normal"][..., :3] * 2 - 1
        length = np.linalg.norm(nrm, axis=2)
        if float(nrm[..., 2].mean()) < 0.3 or abs(float(length.mean()) - 1) > 0.1:
            add("normal_valid", "fail", "The normal map does not look like a tangent-space normal map (mean blue %.2f, mean length %.2f)" % (float(nrm[..., 2].mean()), float(length.mean())),
                "texture_height_to_normal rebuilds it from the height map")
        else:
            add("normal_valid", "pass", "Normals are unit length and face outward; %s" % ("flat (no surface detail yet)" if float(nrm[..., 2].mean()) > 0.9995 else "they carry surface detail"))
    seam = None
    if mat.get("mf_tileable") or a["tileable"]:
        seam = max(_seam(data[ch][..., :3].mean(axis=2)) for ch in data if ch != "normal")
        add("tileable", "pass" if seam < 1.5 else "fail", "Seam ratio %.2f (up to 1 means the edges join as cleanly as the pattern's own lines)" % seam,
            None if seam < 1.5 else "pbr_generate makes seamless sets; painted sets are not meant to tile")
    # ---- picture: the maps in a row, then the material on a lit sphere
    t = int(a["tile"])
    tiles = []
    for ch in CHANNELS:
        if ch in data:
            tiles.append(np.asarray(tex._resize(data[ch][..., :3], t, t), dtype=np.float32))
    preview = None
    lights = [o for o in core.scene_objects() if o.type == "LIGHT" and not o.hide_render]
    tmp_path = os.path.join(core.out_dir(), "_pbr_preview.png")
    keep_active = core.active_object()
    keep_sel = [o for o in core.scene_objects() if o.select_get()]
    sphere = None
    users = [o for o in core.scene_objects() if o.type == "MESH" and any(m == mat for m in o.data.materials)]
    subject = core.get_obj(a["object"], mesh=True) if a.get("object") else (users[0] if users and not mat.get("mf_tileable") else None)
    shown = "the material on a lit sphere"
    try:
        for li in lights:
            li.hide_render = True
        if subject is not None and not mat.get("mf_tileable"):
            # a set painted for one object only makes sense on that object
            cs = eye.camera_setup("three_quarter", [subject])
            eye.render_to_file(tmp_path, cs["matrix"], cs["ortho_scale"], (t * 2, t * 2), "shaded", "auto", [subject], True, clip_end=cs["clip_end"])
            preview = eye.read_png(tmp_path)
            preview = preview[..., :3] * preview[..., 3:4] + 0.18 * (1 - preview[..., 3:4])
            shown = "%s, lit, from the three-quarter view" % subject.name
        else:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=1.0, location=(0, 0, 0))
            sphere = core.active_object()
            me = sphere.data
            uvs = np.empty(len(me.loops) * 2, dtype=np.float32)
            me.uv_layers.active.data.foreach_get("uv", uvs)
            uvs[0::2] *= 2.0 * a["repeat"]
            uvs[1::2] *= 1.0 * a["repeat"]
            me.uv_layers.active.data.foreach_set("uv", uvs)
            for p_ in me.polygons:
                p_.use_smooth = True
            me.materials.append(mat)
            right, up, d = eye.view_basis("front")
            cam = eye.basis_matrix(right, up, d, d * 10)
            eye.render_to_file(tmp_path, cam, 2.3, (t * 2, t * 2), "shaded", "auto", [sphere], True, clip_end=50)
            preview = eye.read_png(tmp_path)[..., :3]
        os.remove(tmp_path)
    finally:
        if sphere is not None:
            me = sphere.data
            bpy.data.objects.remove(sphere, do_unlink=True)
            bpy.data.meshes.remove(me)
        for li in lights:
            li.hide_render = False
        for o in keep_sel:
            o.select_set(True)
        if keep_active is not None:
            core.view_layer().objects.active = keep_active
    gap = 4
    width = max(len(tiles) * t + (len(tiles) - 1) * gap, t * 2)
    sheet = np.full((t + gap + t * 2, width, 3), 0.18, dtype=np.float32)
    for i, tile in enumerate(tiles):
        sheet[:t, i * (t + gap):i * (t + gap) + t] = tile
    x0 = (width - t * 2) // 2
    sheet[t + gap:, x0:x0 + t * 2] = preview
    path = core.out_path(a.get("filepath"), "pbr_%s" % mat.name)
    eye.write_png(path, sheet)
    fails = [c for c in checks if c["status"] == "fail"]
    return {"material": mat.name, "maps": {ch: img.name for ch, img in s.items()}, "size": list(next(iter(s.values())).size),
            "ok": not fails, "checks": checks, "seam_ratio": round(seam, 3) if seam is not None else None,
            "sheet_order": [ch for ch in CHANNELS if ch in data], "filepath": path, "images": [path],
            "note": "Top row: the maps in sheet_order. Below: %s." % shown}


@tool("pbr_export")
def pbr_export(a):
    mat = material_of(a)
    s = pbr_set(mat)
    if not s:
        raise ToolError("NO_PBR_SET", "Material %r has no texture maps" % mat.name, hint="Create them with pbr_generate or pbr_create.")
    folder = os.path.abspath(bpy.path.abspath(a["directory"]))
    os.makedirs(folder, exist_ok=True)
    prefix = a.get("prefix") or mat.name
    data = {ch: tex.read(img) for ch, img in s.items()}
    out, backups = {}, []

    def save(label, arr):
        path = os.path.join(folder, "%s_%s.png" % (prefix, label))
        b = core.backup_existing(path)
        if b:
            backups.append(b)
        full = np.ones(arr.shape[:2] + (4,), dtype=np.float32)
        full[..., :3] = arr[..., :3]
        eye.write_png(path, full)
        out[label] = path

    packing = a["packing"]
    packed = ("ao", "roughness", "metallic") if packing == "orm" else ()
    for ch in CHANNELS:
        if ch not in data or ch in packed:
            continue
        arr = data[ch].copy()
        if ch == "normal" and a["normal_format"] == "directx":
            arr[..., 1] = 1.0 - arr[..., 1]
        save(SUFFIX[ch], arr)
    if packing == "orm":
        ref = data.get("roughness", next(iter(data.values())))
        h, w = ref.shape[:2]
        orm = np.ones((h, w, 3), dtype=np.float32)
        defaults = {"ao": 1.0, "roughness": 0.5, "metallic": 0.0}
        for i, ch in enumerate(("ao", "roughness", "metallic")):
            if ch in data and data[ch].shape[:2] == (h, w):
                orm[..., i] = data[ch][..., 0]
            else:
                orm[..., i] = defaults[ch]
        save("ORM", orm)
    return {"material": mat.name, "directory": folder, "files": out, "backups": backups, "packing": packing,
            "normal_format": a["normal_format"],
            "note": "ORM packs ambient occlusion in red, roughness in green, metallic in blue (glTF and Unreal layout)." if packing == "orm" else None}
