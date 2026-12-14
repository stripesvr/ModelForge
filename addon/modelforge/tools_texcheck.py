"""Texture review the way a studio runs it: memory on paper, the five review passes, and weapons checked against reality.

texture_budget counts video memory per map from its compressed format (the formula every artist should do on paper),
names the import settings each engine wants, and measures texel density against the camera. texture_review runs the
five passes in their fixed order (technical, material, scale, story, delivery) and fills the score sheet. weapon_check
holds a weapon to its real dimensions and to the material logic of steel, finish, polymer and wood.
"""
import math
import re

import numpy as np

from . import core
from .core import ToolError, rnd, tool
from .tools_audit import _finish, _issues, _meshes

LUMA = np.array([0.2126, 0.7152, 0.0722])
MIB = 1048576.0
MIP = 4.0 / 3.0

# bytes per pixel of each block format (BC1/BC4 4 bits, BC3/BC5/BC6H/BC7 8 bits; ASTC by block size)
BPP = {"BC1": 0.5, "BC4": 0.5, "BC3": 1.0, "BC5": 1.0, "BC6H": 1.0, "BC7": 1.0, "ASTC 4x4": 1.0, "ASTC 5x5": 0.64,
       "ASTC 6x6": 0.445, "ASTC 8x8": 0.25, "RGBA8": 4.0}
# texel density the camera needs, px per metre
CAMERA_TD = {"first_person": 1024, "third_person": 512, "top_down": 256, "hero": 2048, "background": 128}
PADDING = {256: 2, 512: 4, 1024: 8, 2048: 16, 4096: 32, 8192: 64}
ENGINE_MAX = {"unreal": 4096, "unity": 4096, "godot": 4096, "gltf": 4096, "generic": 4096}


def _role_detail(mat, img, role):
    """colour, colour_alpha, normal, grey, mask or hdr: what the map is, so it gets the right format."""
    nt = mat.node_tree
    for n in nt.nodes:
        if n.type == "TEX_IMAGE" and n.image == img:
            for l in n.outputs["Alpha"].links:
                if l.to_socket.name == "Alpha":
                    return "colour_alpha"
            todo = [l for s in n.outputs for l in s.links]
            seen = set()
            while todo:
                l = todo.pop()
                if id(l) in seen:
                    continue
                seen.add(id(l))
                tn = l.to_node
                if tn.type == "NORMAL_MAP":
                    return "normal"
                if tn.type == "SEPARATE_COLOR" or tn.type == "SEPRGB":
                    return "mask"
                if tn.type == "BSDF_PRINCIPLED" and l.to_socket.name.startswith("Emission") and img.is_float:
                    return "hdr"
                if tn.type in ("REROUTE", "MIX", "MIX_RGB", "MATH", "MAP_RANGE", "VALTORGB", "GAMMA", "INVERT", "HUE_SAT", "BRIGHTCONTRAST", "CURVE_RGB"):
                    todo += [l2 for s in tn.outputs for l2 in s.links]
    if role == "colour":
        return "colour"
    return "grey" if _is_grey(img) else "mask"


def _pixels(img, limit=250000):
    if not img or not img.size[0] or not img.size[1]:
        return None
    try:
        px = np.empty(img.size[0] * img.size[1] * img.channels, dtype=np.float32)
        img.pixels.foreach_get(px)
    except Exception:  # noqa: BLE001
        return None
    px = px.reshape(img.size[1], img.size[0], img.channels)[::-1]
    return px


def _is_grey(img):
    px = _pixels(img)
    if px is None or px.shape[2] < 3:
        return True
    s = px[::4, ::4, :3]
    return float(np.abs(s[..., 0] - s[..., 1]).max() + np.abs(s[..., 1] - s[..., 2]).max()) < 0.02


def _format(detail, platform, quality):
    if platform == "mobile":
        return {"colour": "ASTC 6x6", "colour_alpha": "ASTC 5x5", "normal": "ASTC 4x4", "grey": "ASTC 6x6", "mask": "ASTC 6x6",
                "hdr": "ASTC 4x4"}[detail]
    return {"colour": "BC7" if quality else "BC1", "colour_alpha": "BC7", "normal": "BC5", "grey": "BC4", "mask": "BC1",
            "hdr": "BC6H"}[detail]


def _import_settings(engine, detail):
    srgb = detail in ("colour", "colour_alpha")
    if engine == "unreal":
        comp = {"colour": "Default (BC1/BC7)", "colour_alpha": "Default (BC3/BC7)", "normal": "Normalmap (BC5), flip green: DirectX",
                "grey": "Grayscale or Masks", "mask": "Masks (no sRGB)", "hdr": "HDR (BC6H)"}[detail]
    elif engine == "unity":
        comp = {"colour": "Default, sRGB", "colour_alpha": "Default, sRGB, alpha is transparency", "normal": "Texture Type Normal map (OpenGL green)",
                "grey": "Default, sRGB off (single channel)", "mask": "Default, sRGB off (HDRP mask map: R metallic, G AO, B detail, A smoothness)",
                "hdr": "Default, HDR"}[detail]
    elif engine == "gltf":
        comp = {"colour": "baseColorTexture (sRGB)", "colour_alpha": "baseColorTexture with alpha", "normal": "normalTexture (OpenGL, Y+)",
                "grey": "pack into metallicRoughnessTexture (G roughness, B metallic) or occlusionTexture (R)",
                "mask": "metallicRoughnessTexture: R occlusion, G roughness, B metallic", "hdr": "emissiveTexture (+ KHR_materials_emissive_strength)"}[detail]
    else:
        comp = {"colour": "colour, sRGB", "colour_alpha": "colour with alpha, sRGB", "normal": "tangent normal, OpenGL green (Blender, Unity, Godot)",
                "grey": "linear, single channel", "mask": "linear, packed channels", "hdr": "linear, float"}[detail]
    return {"srgb": srgb, "mips": True, "streaming": True, "compression": comp}


def _images_of(objs):
    from .tools_judge import _image_roles
    out, mats = {}, {}
    for o in objs:
        for sl in o.material_slots:
            m = sl.material
            if not m or not m.use_nodes:
                continue
            mats.setdefault(m.name, (m, []))[1].append(o.name)
            for img, role in _image_roles(m).items():
                rec = out.setdefault(img.name, {"image": img, "materials": set(), "objects": set(), "role": role})
                rec["materials"].add(m.name)
                rec["objects"].add(o.name)
                if rec["role"] != role:
                    rec["role"] = "mixed"
    return out, mats


def budget(objs, engine="generic", platform="pc", camera="third_person", budget_mb=None):
    """The memory, format and density figures; shared by texture_budget and texture_review."""
    from .tools_judge import _is_linear, _pow2, _texel_density
    issues, add = _issues()
    images, mats = _images_of(objs)
    quality = camera in ("first_person", "hero")
    rows, total, raw_total = [], 0.0, 0.0
    max_size = ENGINE_MAX.get(engine, 4096) if platform != "mobile" else 2048
    wrong_cs, npot, huge = [], [], []
    for name, rec in sorted(images.items()):
        img = rec["image"]
        w, h = int(img.size[0]), int(img.size[1])
        if not w or not h:
            continue
        mat = core_material(rec)
        detail = _role_detail(mat, img, "colour" if rec["role"] == "colour" else "data") if mat else ("colour" if rec["role"] == "colour" else "mask")
        fmt = _format(detail, platform, quality)
        mb = w * h * BPP[fmt] * MIP / MIB
        raw = w * h * 4.0 * MIP / MIB
        total += mb
        raw_total += raw
        settings = _import_settings(engine, detail)
        lin = _is_linear(img)
        if settings["srgb"] == lin and (img.source == "FILE" or not settings["srgb"]):
            wrong_cs.append("%s (%s map %s)" % (name, detail, "marked Non-Color" if lin else "read as sRGB colour"))
        if not (_pow2(w) and _pow2(h)):
            npot.append("%s (%dx%d)" % (name, w, h))
        if max(w, h) > max_size:
            huge.append("%s (%dx%d)" % (name, w, h))
        rows.append({"image": name, "size": [w, h], "map": detail, "format": fmt, "mb": round(mb, 2), "mb_uncompressed": round(raw, 2),
                     "padding_px": PADDING.get(max(w, h), max(2, max(w, h) // 128)), "objects": sorted(rec["objects"])[:6], "import": settings})
    names = [o.name for o in objs]
    if wrong_cs:
        add("medium", "%d maps have the wrong colour space (%s)" % (len(wrong_cs), "; ".join(wrong_cs[:3])), names,
            "Colour and emission maps sRGB; roughness, metallic, AO, height, normal and masks Non-Color (data_set image colorspace_settings.name).",
            "A wrong sRGB flag shifts every value in the map; it is the first thing visible on import and the hardest to see in Blender.")
    if npot:
        add("low", "%d maps are not a power of two (%s)" % (len(npot), ", ".join(npot[:3])), names,
            "Resize to 512, 1024, 2048 or 4096.", "Mips, streaming and virtual textures need power-of-two sizes.")
    if huge:
        add("medium", "%d maps are larger than %d px (%s)" % (len(huge), max_size, ", ".join(huge[:3])), names,
            "Source textures stay at 4096 or less and ship at 2048 or less (Epic's Fortnite rules; 2048 on mobile).",
            "Larger maps cost four times the memory per step and are cut down by the streamer anyway.")
    # packing and sampler count per material
    samplers = {}
    for mname, (m, users) in mats.items():
        imgs = {n.image.name for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.image}
        samplers[mname] = len(imgs)
        greys = [r for r in rows if r["image"] in imgs and r["map"] == "grey"]
        if len(greys) >= 2:
            save = sum(r["mb"] for r in greys) - max(r["mb"] for r in greys) * (BPP["BC1"] / BPP[greys[0]["format"]] if greys[0]["format"] in BPP else 1)
            add("low", "%s: %d separate grey maps (%s)" % (mname, len(greys), ", ".join(r["image"] for r in greys[:4])), users,
                "Pack them into one ORM map: R occlusion, G roughness, B metallic (pbr_export packing=orm; Unity HDRP wants R metallic, G AO, B detail, A smoothness).",
                "Each map is a sampler and a texture fetch; packed, the set saves about %.1f MB and %d samplers." % (max(0.0, save), len(greys) - 1))
    lim = 6 if platform == "mobile" else 13 if engine == "unreal" else 16
    over = {k: v for k, v in samplers.items() if v > lim}
    if over:
        add("medium", "materials use more textures than the engine allows (%s; limit %d)" % (", ".join("%s %d" % kv for kv in list(over.items())[:3]), lim),
            [u for k in over for u in mats[k][1]][:12], "Pack grey maps into ORM, share one sampler, or split the material.",
            "Unreal has 16 samplers per material, about 13 usable after lightmaps and reflections; mobile has 6.")
    if budget_mb and total > float(budget_mb):
        order = {"grey": 0, "mask": 1, "hdr": 2, "colour_alpha": 3, "colour": 4, "normal": 5}
        cut = sorted(rows, key=lambda r: (order.get(r["map"], 3), -r["mb"]))
        plan, left = [], total
        for r in cut:
            if left <= float(budget_mb):
                break
            if max(r["size"]) <= 512:
                continue
            plan.append("%s %d -> %d (saves %.1f MB)" % (r["image"], max(r["size"]), max(r["size"]) // 2, r["mb"] * 0.75))
            left -= r["mb"] * 0.75
        add("medium", "textures need %.1f MB, over the budget of %.1f MB" % (total, float(budget_mb)), names,
            "Halve the maps whose loss shows least first: %s." % "; ".join(plan[:4]) if plan else "Pack maps and drop unseen ones.",
            "Count memory at the start, on paper; the profiler at the end is too late to change the plan.")
    # texel density against the camera
    target = CAMERA_TD[camera]
    if platform == "mobile":
        target = min(target, 512)
    dens = {}
    for o in objs:
        res = 0
        for sl in o.material_slots:
            if sl.material and sl.material.use_nodes:
                for n in sl.material.node_tree.nodes:
                    if n.type == "TEX_IMAGE" and n.image and n.image.size[0]:
                        res = max(res, int(max(n.image.size)))
        if res:
            d = _texel_density(o, res)
            if d:
                dens[o.name] = round(d)
    if dens:
        med = float(np.median(list(dens.values())))
        low = {k: v for k, v in dens.items() if v < 0.8 * target}
        if low:
            worst = min(low, key=low.get)
            add("medium" if low[worst] < 0.5 * target else "low",
                "texel density %d px/m on %s, under the %d px/m a %s camera needs" % (low[worst], worst, target, camera.replace("_", " ")), list(low),
                "Give it more UV space or a larger map: R = TD x sqrt(A / C) for surface area A and UV coverage C.",
                "Below the camera's density the texture blurs at the distance the player sees it.")
        high = {k: v for k, v in dens.items() if v > 2.5 * target}
        if high:
            add("low", "texel density %d px/m on %s, far above the %d px/m the camera needs" % (max(high.values()), max(high, key=high.get), target),
                list(high), "Shrink the map or the islands; spend the texels where the camera looks.", "Texels the camera never resolves are memory spent on nothing.")
        off = {k: v for k, v in dens.items() if abs(v - med) > 0.2 * med}
        if len(dens) >= 2 and off:
            add("low", "%d parts differ from the median density (%d px/m) by more than 20%% (%s)" % (len(off), med, ", ".join("%s %d" % kv for kv in list(off.items())[:3])),
                list(off), "Match neighbouring parts within 20% (auto_uv packs them at one density).",
                "Neighbours at different densities read as one sharp and one blurry part.")
    out = {"engine": engine, "platform": platform, "camera": camera, "maps": rows, "total_mb": round(total, 2),
           "uncompressed_mb": round(raw_total, 2), "budget_mb": budget_mb, "samplers": samplers, "texel_density_px_per_m": dens,
           "target_px_per_m": target}
    return out, issues


def core_material(rec):
    import bpy
    for mn in rec["materials"]:
        m = bpy.data.materials.get(mn)
        if m is not None:
            return m
    return None


@tool("texture_budget")
def texture_budget(a):
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to count")
    out, issues = budget(objs, a["engine"], a["platform"], a["camera"], a.get("budget_mb"))
    if not out["maps"]:
        raise ToolError("NO_TEXTURES", "None of the objects uses an image texture",
                        hint="Procedural materials have no texture memory until baked (texture_bake type=color, pbr_create).")
    out["formula"] = "MB = width x height x bytes per pixel x 1.33 (mips) / 1048576; BC1/BC4 0.5 B/px, BC5/BC7/BC6H 1, RGBA8 4"
    return _finish(issues, **out)


# --------------------------------------------------------------------------- review

def _blur(x, r):
    from .tools_texture import _box_blur
    r = int(max(1, round(r)))
    return _box_blur(_box_blur(x, r), r)


def _band_energy(lum, valid, t_m, lo_m, hi_m):
    """How much a map varies between two feature sizes (metres), from the difference of two blurs."""
    r_lo, r_hi = lo_m / t_m / 2.0, hi_m / t_m / 2.0
    if r_hi < 1.0:
        return None
    v = valid.astype(np.float64)
    def sm(r):
        if r < 1.0:
            return lum
        return _blur(lum * v, r) / np.maximum(_blur(v, r), 1e-6)
    d = sm(r_lo) - sm(r_hi)
    inner = valid & (_blur(v, max(1.0, r_hi)) > 0.98)
    if inner.sum() < 50:
        inner = valid
    return float(np.std(d[inner]))


def _concavity_texels(o, tm, w, h):
    from .tools_damage import _vertex_concavity
    from .tools_texture import soften
    conc = _vertex_concavity(o)
    cv = np.zeros((h, w))
    if len(conc):
        cv[tm["valid"]] = conc[tm["face"][tm["valid"]]]
    return soften(cv, tm["valid"], max(2.0, w / 256.0))


def _corr(a, b):
    if len(a) < 20 or np.std(a) < 1e-6 or np.std(b) < 1e-6:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


@tool("texture_review")
def texture_review(a):
    import bpy
    from . import tools_pbr as pbr
    from . import tools_texture as tex
    from .tools_wear import _wear_frame
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to review")
    names = [o.name for o in objs]
    passes = {k: [] for k in ("technical", "material", "scale", "story", "delivery")}

    def put(p, sev, problem, objects, fix, why):
        passes[p].append({"severity": sev, "problem": problem, "objects": list(objects)[:12], "fix": fix, "why": why})

    bud, bud_issues = budget(objs, a["engine"], a["platform"], a["camera"], a.get("budget_mb"))
    for i in bud_issues:
        p = "technical" if ("colour space" in i["problem"] or "power of two" in i["problem"]) else "scale" if "density" in i["problem"] else "delivery"
        passes[p].append(i)
    measured = {}
    # pass 1, technical: normal maps are tangent-space and follow the green convention; the gutter is padded
    for o in objs:
        for sl in o.material_slots:
            m = sl.material
            if not m or not m.use_nodes:
                continue
            for n in m.node_tree.nodes:
                if n.type != "NORMAL_MAP" or not n.inputs["Color"].is_linked:
                    continue
                src = n.inputs["Color"].links[0].from_node
                img = getattr(src, "image", None)
                px = _pixels(img) if img is not None else None
                if px is None:
                    continue
                mean = px[..., :3].reshape(-1, 3).mean(axis=0)
                if mean[2] < 0.6 or abs(mean[0] - 0.5) > 0.12 or abs(mean[1] - 0.5) > 0.12:
                    put("technical", "medium", "%s does not look like a tangent-space normal map (mean RGB %.2f %.2f %.2f; flat is 0.5 0.5 1.0)" % (img.name, *mean),
                        [o.name], "Bake it again as a tangent normal map (texture_bake type=normal), or plug the image into Bump instead if it is a height map.",
                        "Anything but a tangent normal map in the Normal Map node bends the light at random.")
                hs = pbr.pbr_set(m)
                if "height" in hs and hs.get("normal") is img:
                    h = _pixels(hs["height"])
                    if h is not None and h.shape[:2] == px.shape[:2]:
                        hh = h[..., 0].astype(np.float64)
                        dv = np.roll(hh, 1, 0) - np.roll(hh, -1, 0)
                        g = px[..., 1].astype(np.float64) - 0.5
                        mask = np.abs(dv) > 1e-4
                        if mask.sum() > 100:
                            c = _corr(-dv[mask], g[mask])
                            measured.setdefault("normal_green_vs_height", {})[img.name] = round(c, 2)
                            if c < -0.3:
                                put("technical", "medium", "%s has its green channel inverted (DirectX) inside Blender" % img.name, [o.name],
                                    "Flip the green channel (texture_adjust or re-export); Blender, Unity, Godot and glTF are OpenGL Y+, only Unreal is DirectX.",
                                    "An inverted green turns every bump into a dent under light from above.")
    try:
        uvr = core.run("uv_check", objects=names)
        for i in uvr.get("issues", []):
            if any(w in i["problem"] for w in ("padding", "gutter", "overlap", "collapsed", "outside", "stretch", "border")):
                passes["technical"].append(dict(i))
    except ToolError:
        pass
    # pass 2, material: values in range, roughness varied with a cause, metallic clean
    try:
        au = core.run("material_audit", objects=names)
        for i in au.get("issues", []):
            passes["material"].append(dict(i))
    except ToolError:
        au = {"materials": []}
    tex_stats = {}
    seen_mats = set()
    for o in objs:
        for sl in o.material_slots:
            m = sl.material
            if not m or m.name in seen_mats:
                continue
            seen_mats.add(m.name)
            hs = pbr.pbr_set(m)
            st = {}
            if "roughness" in hs:
                r = _pixels(hs["roughness"])
                if r is not None:
                    v = r[..., 0].ravel()
                    p5, p95 = np.percentile(v, [5, 95])
                    st["roughness_range"] = round(float(p95 - p5), 3)
                    if p95 - p5 < 0.15:
                        put("material", "low", "%s: roughness varies by only %.2f across the map" % (m.name, p95 - p5), [o.name],
                            "Vary it by at least 0.15, with a cause: polish where hands touch, rougher in crevices and on dust (grime_paint, apply_wear).",
                            "Uniform roughness is the first thing that reads as CG; the eye reads material from gloss before colour.")
            if "metallic" in hs:
                mm = _pixels(hs["metallic"])
                if mm is not None:
                    v = mm[..., 0].ravel()
                    mid = float(((v > 0.12) & (v < 0.88)).mean())
                    st["metallic_in_between"] = round(mid, 3)
                    if mid > 0.08:
                        put("material", "medium" if mid > 0.25 else "low", "%s: %.0f%% of the metallic map is neither metal nor non-metal" % (m.name, 100 * mid),
                            [o.name], "Metallic is 0 or 1; in between only on the thin transition where paint or rust meets bare metal.",
                            "Half-metal has no real counterpart; it reads as muddy, dull plastic.")
            if "ao" in hs and "base_color" in hs:
                ao, bc = _pixels(hs["ao"]), _pixels(hs["base_color"])
                if ao is not None and bc is not None and ao.shape[:2] == bc.shape[:2]:
                    av = ao[..., 0].ravel()
                    if np.std(av) > 0.03:
                        c = _corr(av, (bc[..., :3] @ LUMA).ravel())
                        st["albedo_follows_ao"] = round(c, 2)
                        if c > 0.65:
                            put("material", "low", "%s: the colour map darkens where the AO map does (correlation %.2f): AO painted into albedo" % (m.name, c),
                                [o.name], "Keep occlusion in its own channel (the AO or ORM map); the engine applies it under light. Stylised hand-painted work may keep it.",
                                "Baked shadow in albedo stays dark in direct light and doubles up with the engine's own occlusion.")
            if st:
                tex_stats[m.name] = st
    # pass 3, scale: detail at the sizes a real surface has (macro over 10 cm, meso 1-10 cm, micro 1-10 mm)
    scales = {}
    for o in objs:
        mats = [s.material for s in o.material_slots if s.material]
        if not mats or not o.data.uv_layers:
            continue
        hs = pbr.pbr_set(mats[0])
        base = hs.get("base_color") or tex.base_image(o)
        if base is None or not base.size[0]:
            continue
        w, h = int(base.size[0]), int(base.size[1])
        tm = tex.texel_map(o, w, h)
        t_m = tex._texel_size(o, tm, w, h)
        if t_m <= 0:
            continue
        bc = tex.read(base)[..., :3] @ LUMA
        rec = {}
        for band, lo_m, hi_m in (("macro", 0.1, 0.4), ("meso", 0.01, 0.1), ("micro", 0.001, 0.01)):
            e = [_band_energy(bc, tm["valid"], t_m, lo_m, hi_m)]
            for ch in ("roughness", "height"):
                if ch in hs and tuple(hs[ch].size) == (w, h):
                    e.append(_band_energy(tex.read(hs[ch])[..., 0].astype(np.float64), tm["valid"], t_m, lo_m, hi_m))
            e = [x for x in e if x is not None]
            rec[band] = round(max(e), 4) if e else None
        size = float(max(o.dimensions))
        scales[o.name] = rec
        judged = {k: v for k, v in rec.items() if v is not None and not (k == "macro" and size < 0.25)}
        empty = [k for k, v in judged.items() if v < 0.006]
        if len(judged) >= 2 and len(empty) >= 2:
            put("scale", "medium" if len(empty) == len(judged) else "low", "%s: no detail at the %s scale%s" % (o.name, " and ".join(empty), "s" if len(empty) > 1 else ""),
                [o.name], "Build detail at four scales, each from its own source: macro colour shifts and grime (grime_paint), meso wear and patches, "
                          "micro scratches and grain (surface_pattern, a tiled detail normal).",
                "One noise at one size reads as a filter; real surfaces have variation at every size the camera resolves.")
        if t_m > 0.004 and a["camera"] in ("first_person", "hero"):
            put("scale", "low", "%s: one texel is %.1f mm, too coarse for micro detail up close" % (o.name, t_m * 1000), [o.name],
                "Raise the density for the close camera (texture_budget gives the target).", "Micro detail of 1-10 mm needs texels well under a millimetre.")
    # pass 4, story: wear and dirt that agree with the form
    story = {}
    for o in objs:
        mats = [s.material for s in o.material_slots if s.material]
        if not mats:
            continue
        m = mats[0]
        hs = pbr.pbr_set(m) if m.use_nodes else {}
        procedural = m.use_nodes and (_wear_frame(m.node_tree) is not None or m.get("mf_preset"))
        rimg = hs.get("roughness")
        if rimg is None or not o.data.uv_layers:
            story[o.name] = "procedural wear" if procedural else "none"
            if not procedural and float(max(o.dimensions)) > 0.05:
                put("story", "low", "%s: nothing says how it was used (no wear, dirt or marks)" % o.name, [o.name],
                    "Add one or two stories: apply_wear for edges, grime_paint for dirt where gravity and hands put it.",
                    "Wear is the only part of a texture that says how the object is used; without it the object is a display piece.")
            continue
        w, h = int(rimg.size[0]), int(rimg.size[1])
        tm = tex.texel_map(o, w, h)
        rv = tex.read(rimg)[..., 0].astype(np.float64)[tm["valid"]]
        lum = (tex.read(hs["base_color"])[..., :3] @ LUMA)[tm["valid"]] if "base_color" in hs and tuple(hs["base_color"].size) == (w, h) else None
        varied = np.std(rv) > 0.03 or (lum is not None and np.std(lum) > 0.04)
        if not varied:
            story[o.name] = "none"
            if not procedural:
                put("story", "medium" if float(max(o.dimensions)) > 0.1 else "low", "%s: one flat surface, no wear, dirt or history" % o.name, [o.name],
                    "Paint where it was handled, where dirt collects and where edges wore (grime_paint kind=grime/dust/hand_wear, apply_wear).",
                    "A surface with no history reads as a new render, not an object.")
            continue
        cv = _concavity_texels(o, tm, w, h)[tm["valid"]]
        c1 = abs(_corr(rv, cv))
        c2 = abs(_corr(lum, cv)) if lum is not None else 0.0
        follows = max(c1, c2)
        story[o.name] = {"variation_follows_form": round(follows, 2)}
        if follows < 0.06 and np.std(cv) > 1e-4:
            put("story", "low", "%s: the variation ignores the form (correlation with edges and crevices %.2f)" % (o.name, follows), [o.name],
                "Drive wear from curvature and dirt from cavities and gravity, then refine by hand (grime_paint where=auto, apply_wear).",
                "Noise spread evenly reads as a filter; wear on the edges and dirt in the corners reads as a history.")
    # pass 5, delivery is the budget's remaining findings (already sorted in above)
    order = ("technical", "material", "scale", "story", "delivery")

    def score(items):
        med = sum(1 for i in items if i["severity"] in ("high", "medium"))
        lows = sum(1 for i in items if i["severity"] == "low")
        if any(i["severity"] == "high" for i in items):
            return 1
        return max(1, min(5, int(round(5 - med * 1.0 - lows * 0.4))))
    value_items = [i for i in passes["material"] if any(w in i["problem"] for w in ("albedo", "too dark", "brighter", "metal", "saturated"))]
    ident_items = [i for i in passes["material"] if i not in value_items]
    sheet = {"identity": score(ident_items), "value": score(value_items), "scale": score(passes["scale"]), "story": score(passes["story"]),
             "technical": score(passes["technical"]), "delivery": score(passes["delivery"])}
    fix_first = next((p for p in order if any(i["severity"] in ("high", "medium") for i in passes[p])), None)
    issues = [dict(i, review_pass=p) for p in order for i in passes[p]]
    out = _finish(issues, score_sheet=sheet, total=sum(sheet.values()), passes={p: {"score": score(passes[p]), "issues": len(passes[p])} for p in order},
                  fix_first=fix_first, texture_mb=bud["total_mb"], texel_density_px_per_m=bud["texel_density_px_per_m"],
                  target_px_per_m=bud["target_px_per_m"], detail_scales=scales, story=story, maps=tex_stats, measured=measured)
    if not scales:
        out["note"] = ("No object has image maps, so the scale and story passes read node values only. Bake or paint first "
                       "(texture_bake, pbr_create, grime_paint) for a measured review.")
    out["rule"] = "Fix the earliest failing pass first: a story fix on a broken normal map is wasted work."
    return out


# --------------------------------------------------------------------------- weapons

# overall length in metres (real examples from published specifications)
WEAPONS = {
    "pistol": ((0.17, 0.235), "Glock 17 204 mm, M1911A1 219 mm"),
    "smg": ((0.48, 0.72), "MP5 555-700 mm"),
    "rifle": ((0.80, 1.02), "AKM 869 mm, SCAR-L 889 mm, AR-15 (20 in) 991 mm"),
    "bolt_action": ((1.05, 1.28), "Mosin 91/30 1232 mm"),
    "shotgun": ((0.90, 1.28), "pump shotguns about 1 m"),
    "sword": ((0.80, 1.30), "arming swords about 0.9 m, longswords 1.1-1.3 m"),
    "katana": ((0.90, 1.08), "blade (nagasa) 0.6-0.73 m plus a 0.25-0.3 m grip"),
    "dagger": ((0.22, 0.45), "daggers and fighting knives"),
    "axe": ((0.35, 1.25), "hand axes 0.4-0.6 m; a Viking broadaxe haft about 1.1 m"),
    "spear": ((1.95, 3.10), "6.5-10 ft, head 8-24 in"),
    "shield": ((0.42, 0.95), "Anglo-Saxon round 42-92 cm, Viking 80-94 cm"),
}
WEAPON_WORDS = [
    ("bolt_action", ("bolt action", "bolt_action", "mosin", "kar98", "sniper")), ("smg", ("smg", "submachine", "mp5", "uzi", "mp7")),
    ("shotgun", ("shotgun",)), ("rifle", ("rifle", "ak47", "ak-47", "akm", "ar15", "ar-15", "m4", "m16", "carbine", "scar")),
    ("pistol", ("pistol", "handgun", "glock", "1911", "revolver", "gun")), ("katana", ("katana", "tachi")),
    ("dagger", ("dagger", "knife", "dirk", "tanto")), ("sword", ("sword", "sabre", "saber", "blade", "longsword", "rapier")),
    ("axe", ("axe", "hatchet")), ("spear", ("spear", "pike", "lance", "halberd")), ("shield", ("shield", "buckler")),
]
BRANDS = ("glock", "colt", "heckler", "h&k", "beretta", "sig sauer", "sig_sauer", "sigsauer", "smith & wesson", "smith&wesson", "remington",
          "winchester", "ruger", "fn herstal", "browning", "kalashnikov", "izhmash", "walther", "benelli", "mossberg", "springfield armory",
          "daniel defense", "steyr", "magpul", "eotech", "aimpoint", "trijicon")
METAL_PART = ("barrel", "slide", "receiver", "blade", "bolt", "hammer", "trigger", "spring", "pin", "screw", "steel", "metal", "iron", "guard", "pommel", "boss")
NONMETAL_PART = ("polymer", "plastic", "grip", "stock", "wood", "rubber", "paint", "rust", "leather", "cord", "wrap", "furniture", "handguard_polymer")
FILM = ("blued", "parker", "phosphate", "anodi", "cerakote", "paint", "coat", "finish", "enamel")


def weapon_kind(objs, given=None):
    from .tools_judge import _subject_text
    if given and given != "auto":
        return given
    for _src, text in _subject_text(objs, None):
        low = text.lower()
        for kind, ws in WEAPON_WORDS:
            if any(re.search(r"(^|[^a-z])%s([^a-z]|$)" % re.escape(w), low) for w in ws):
                return kind
    return None


def _mat_roughness(m):
    from . import tools_pbr as pbr
    from .tools_audit import _bsdf, _inp
    b = _bsdf(m)
    if b is None:
        return None, None, False
    r, met = _inp(b, "Roughness"), _inp(b, "Metallic")
    hs = pbr.pbr_set(m)
    rv = mv = None
    varied = False
    if not r.is_linked:
        rv = float(r.default_value)
    elif "roughness" in hs:
        px = _pixels(hs["roughness"])
        if px is not None:
            rv = float(np.median(px[..., 0]))
            varied = float(np.percentile(px[..., 0], 95) - np.percentile(px[..., 0], 5)) > 0.08
    else:
        varied = True
    if not met.is_linked:
        mv = float(met.default_value)
    elif "metallic" in hs:
        px = _pixels(hs["metallic"])
        if px is not None:
            mv = float(np.median(px[..., 0]))
    return rv, mv, varied


def _uv_mirrored_share(o):
    me = o.data
    if not me.uv_layers or not len(me.polygons):
        return 0.0
    uv = np.empty(len(me.loops) * 2)
    me.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    st = np.empty(len(me.polygons), dtype=np.int64)
    me.polygons.foreach_get("loop_start", st)
    tot = np.empty(len(me.polygons), dtype=np.int64)
    me.polygons.foreach_get("loop_total", tot)
    a0, a1, a2 = st, st + 1, st + 2
    ok = tot >= 3
    d1, d2 = uv[a1[ok]] - uv[a0[ok]], uv[a2[ok]] - uv[a0[ok]]
    cross = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    big = np.abs(cross) > 1e-12
    if not big.any():
        return 0.0
    return float((cross[big] < 0).mean())


@tool("weapon_check")
def weapon_check(a):
    import bpy
    from .tools_judge import _texel_density
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    kind = weapon_kind(objs, a["kind"])
    if kind is None:
        raise ToolError("NOT_A_WEAPON", "Could not tell which weapon this is from the names",
                        hint="Pass kind (pistol, smg, rifle, bolt_action, shotgun, sword, katana, dagger, axe, spear, shield).")
    issues, add = _issues()
    names = [o.name for o in objs]
    lo, hi = core.world_bbox(objs)
    ext = sorted([hi[i] - lo[i] for i in range(3)], reverse=True)
    rng, ref = WEAPONS[kind]
    length = ext[0]
    out = {"kind": kind, "length_m": rnd(length, 4), "real_length_m": list(rng), "reference": ref}
    if length < rng[0] * 0.9 or length > rng[1] * 1.1:
        add("high" if (length < rng[0] * 0.6 or length > rng[1] * 1.6) else "medium",
            "%s is %.3f m long; real ones are %.2f-%.2f m (%s)" % (kind.replace("_", " "), length, rng[0], rng[1], ref), names,
            "Scale it to the real length first (set_transform scale, then apply_transforms); every other size follows from it.",
            "A weapon is measured against the hand that holds it: 10% off reads as a toy or a cannon before any texture shows.")
    elif length < rng[0] or length > rng[1]:
        add("low", "%s is %.3f m long, just outside the real %.2f-%.2f m" % (kind.replace("_", " "), length, rng[0], rng[1]), names,
            "Check it against a published dimension table.", "Players know these objects; small scale errors are noticed.")
    if kind == "shield":
        board = [o for o in objs if "board" in o.name.lower()]
        if board:
            t = min(board[0].dimensions)
            out["board_mm"] = round(t * 1000, 1)
            if not 0.004 <= t <= 0.014:
                add("low", "shield board is %.1f mm thick; real boards are 5-12 mm (about 7)" % (t * 1000), [board[0].name],
                    "Thin it to about 7 mm at the centre, 3-4 mm at the rim.", "A thick board reads as a door, a thin one as a lid.")
    # grips sized to a real hand
    grips = [o for o in objs if any(w in o.name.lower() for w in ("grip", "handle", "hilt", "haft", "tsuka"))]
    for g in grips[:3]:
        d = sorted(g.dimensions, reverse=True)
        out.setdefault("grips", {})[g.name] = {"length_mm": round(d[0] * 1000), "thickness_mm": round(d[2] * 1000)}
        if kind not in ("axe", "spear") and not 0.018 <= d[2] <= 0.055:
            add("medium", "%s is %d mm thick; a hand closes around 20-50 mm" % (g.name, d[2] * 1000), [g.name],
                "Size the grip to a real hand: pistol grips about 30 mm wide, sword grips 25-35 mm across.",
                "The grip is the part every player compares with their own hand.")
        if kind in ("sword", "dagger", "katana") and d[0] < 0.08:
            add("low", "%s is %d mm long, shorter than a hand is wide (about 90 mm)" % (g.name, d[0] * 1000), [g.name],
                "One hand needs 90-140 mm, two hands 200-300 mm.", "A grip shorter than the palm cannot be held.")
    # rails at the real standard
    for r in [o for o in objs if any(w in o.name.lower() for w in ("rail", "picatinny"))][:3]:
        d = sorted(r.dimensions, reverse=True)
        width = d[1]
        out.setdefault("rails", {})[r.name] = {"width_mm": round(width * 1000, 1)}
        if abs(width - 0.0212) > 0.0025:
            add("low", "%s is %.1f mm wide; a Picatinny rail (MIL-STD-1913) is 21.2 mm" % (r.name, width * 1000), [r.name],
                "Picatinny: 21.2 mm wide, slots 5.23 mm wide every 10.01 mm, about 3 mm deep. M-LOK slots are 7 mm by 32 mm.",
                "An accessory on a wrong rail is the first thing a knowledgeable player sees.")
    # materials: finishes separated by roughness, metallic logic, emission
    mats = {}
    area = {}
    for o in objs:
        me = o.data
        if not len(me.polygons):
            continue
        ar = np.empty(len(me.polygons))
        me.polygons.foreach_get("area", ar)
        mi = np.empty(len(me.polygons), dtype=np.int64)
        me.polygons.foreach_get("material_index", mi)
        k = abs(np.linalg.det(np.array(o.matrix_world)[:3, :3])) ** (2 / 3)
        for idx in np.unique(mi):
            if idx < len(o.material_slots) and o.material_slots[idx].material:
                m = o.material_slots[idx].material
                mats.setdefault(m.name, (m, set()))[1].add(o.name)
                area[m.name] = area.get(m.name, 0.0) + float(ar[mi == idx].sum()) * k
    total_area = max(1e-12, sum(area.values()))
    rows, roughs = [], []
    any_wear = False
    from .tools_audit import _bsdf, _inp
    from .tools_wear import _wear_frame
    for name, (m, users) in mats.items():
        rv, mv, varied = _mat_roughness(m)
        low = (name + " " + " ".join(users)).lower()
        rows.append({"material": name, "roughness": None if rv is None else round(rv, 3), "metallic": None if mv is None else round(mv, 2),
                     "varied": varied, "area_share": round(area.get(name, 0) / total_area, 3)})
        if varied or (m.use_nodes and _wear_frame(m.node_tree) is not None):
            any_wear = True
        if rv is not None:
            roughs.append((name, rv))
        film = any(w in low for w in FILM)
        if mv is not None and mv < 0.5 and any(w in name.lower() for w in ("steel", "iron", "chrome", "metal", "blade")) and not film:
            add("medium", "%s: bare metal with metallic %.2f" % (name, mv), list(users),
                "Bare metal is metallic 1 with a bright base colour (steel about sRGB 190-200); a finish is a separate dielectric layer over it.",
                "Metal at metallic 0 reads as grey plastic.")
        if mv is not None and mv >= 0.5 and any(w in name.lower() for w in NONMETAL_PART):
            add("medium", "%s: metallic %.2f on a part that is not bare metal" % (name, mv), list(users),
                "Polymer, wood, rubber, paint and rust are metallic 0.", "Metallic on polymer or paint gives a chrome sheen nothing real has.")
        b = _bsdf(m)
        if b is not None:
            es, ec = _inp(b, "Emission Strength"), _inp(b, "Emission Color")
            if es is not None and ec is not None and not es.is_linked and es.default_value > 0.05 and (ec.is_linked or max(ec.default_value[:3]) > 0.02):
                share = area.get(name, 0) / total_area
                if share > 0.02 or es.default_value > 5:
                    add("low", "%s glows over %.1f%% of the surface at strength %.1f" % (name, 100 * share, es.default_value), list(users),
                        "Emissive parts are tiny and dim: tritium dots and red dots, strength 1-3, no bloom.",
                        "A bright glow turns a sight into a toy.")
    if len(roughs) >= 3:
        vals = [r for _n, r in roughs]
        out["roughness_spread"] = round(max(vals) - min(vals), 3)
        if max(vals) - min(vals) < 0.15:
            add("medium", "every part sits within %.2f roughness of the others: one grey" % (max(vals) - min(vals)), names,
                "Separate finishes by roughness: blued steel 0.20-0.35, phosphate 0.30-0.55, anodised aluminium 0.45-0.65, polymer 0.70-0.90, "
                "polished blade 0.05-0.15 (material_preset blued_steel, parkerized, anodized, polymer, blade_steel).",
                "Put every finish at one roughness and the weapon becomes a plastic model.")
    if not any_wear:
        add("low", "no wear anywhere: a display piece, not a used tool", names,
            "Wear where hands and edges go: grime_paint kind=hand_wear at the grip and controls, apply_wear for edges, carbon at the muzzle.",
            "Wear is the only part that says how the weapon is used.")
    # brands and markings
    texts = []
    for o in bpy.data.objects:
        if o.type == "FONT" and o.visible_get():
            texts.append((o, o.data.body))
    img_names = [n.image.name for mm, _u in mats.values() if mm.use_nodes for n in mm.node_tree.nodes if n.type == "TEX_IMAGE" and n.image]
    words = " ".join([o.name for o in objs] + list(mats) + [t for _o, t in texts] + img_names).lower()
    brand = [b for b in BRANDS if b in words]
    if brand:
        add("medium", "a real manufacturer's name appears (%s)" % ", ".join(brand[:3]), names,
            "Use an invented mark, a serial number, a proof mark or a calibre stamp; keep the shape exact.",
            "Most large studios stopped licensing firearm names around 2013; a baked-in logo is a legal problem, not a detail (ask the publisher).")
    for o, body in texts:
        d = sorted(o.dimensions, reverse=True)
        if d and d[1] > 0.008:
            add("low", "marking %r is %.0f mm tall; roll marks are 2-5 mm" % (body[:20], d[1] * 1000), [o.name],
                "Scale markings to 2-5 mm and put them in height, not albedo (cut groove, dirt inside, wear on the raised edge).",
                "A 10 mm stamp makes the weapon look like a toy.")
    # mirrored UVs where both sides are seen
    for o in objs:
        if any(w in o.name.lower() for w in ("sight", "scope", "optic", "rear")):
            ms = _uv_mirrored_share(o)
            if ms > 0.05:
                add("medium", "%s has mirrored UVs on %.0f%% of its faces" % (o.name, 100 * ms), [o.name],
                    "Unwrap sights and the rear of the weapon without mirroring (uv_unwrap); players see both sides up close.",
                    "Mirrored detail on a sight repeats in plain view.")
    # texel density for the camera
    target = (1200, 1700) if a["view"] == "first_person" else (512, 1024)
    dens = {}
    for o in objs:
        res = 0
        for sl in o.material_slots:
            if sl.material and sl.material.use_nodes:
                for n in sl.material.node_tree.nodes:
                    if n.type == "TEX_IMAGE" and n.image and n.image.size[0]:
                        res = max(res, int(max(n.image.size)))
        if res:
            d = _texel_density(o, res)
            if d:
                dens[o.name] = round(d)
    out["texel_density_px_per_m"] = dens
    out["target_px_per_m"] = list(target)
    if dens:
        lowd = {k: v for k, v in dens.items() if v < target[0]}
        if lowd:
            worst = min(lowd, key=lowd.get)
            add("medium" if lowd[worst] < 0.6 * target[0] else "low",
                "texel density %d px/m on %s; a %s weapon needs %d-%d" % (lowd[worst], worst, a["view"].replace("_", " "), target[0], target[1]), list(lowd),
                "Split the weapon into texture sets by importance (receiver and sights, barrel and handguard, stock and grip, magazine); "
                "a 4K map over a whole 0.9 m rifle gives only about 450 px/m.",
                "A first-person weapon is the highest-density asset most players ever see.")
    out["materials"] = rows
    return _finish(issues, **out)
