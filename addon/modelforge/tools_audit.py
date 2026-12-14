"""0.9.0 audits: what a senior artist checks before signing a model off, measured instead of eyeballed.

topology_report   edge flow for the use (poles on curved areas, triangles under subdivision, stretched faces, density jumps)
material_audit    physically plausible materials (albedo range, metal reflectance, half-metals, default and uniform roughness)
bevel_audit       edge treatment (razor-sharp corners, bevels too small or too big for the size, melted subdivision)
render_audit      the final picture (framing, clipping, crushed shadows, exposure, subject against background, lighting ratio)
detail_hierarchy  big, medium and small forms, and whether calm areas are left between the details
proportion_check  head count and eye placement of a figure

Thresholds come from the research behind 0.9.0 (Substance PBR guide, topology rules for subdivision, product
photography lighting ratios); every finding says why it matters and which tool fixes it.
"""
import math
import os

import bpy
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

from . import core
from .core import ToolError, rnd, tool

SEV = {"high": 25, "medium": 10, "low": 3}


def _meshes(names):
    from .tools_craft import subjects
    return [o for o in subjects(names) if o.type == "MESH" and o.visible_get()]


def _issues():
    out = []

    def add(sev, problem, objects, fix, why, **extra):
        d = {"severity": sev, "problem": problem, "objects": list(objects)[:12], "fix": fix, "why": why}
        d.update(extra)
        out.append(d)
    return out, add


def _finish(issues, **rest):
    order = {"high": 0, "medium": 1, "low": 2}
    issues.sort(key=lambda i: order[i["severity"]])
    score = max(0, 100 - sum(SEV[i["severity"]] for i in issues))
    rest.update({"score": score, "passed": not any(i["severity"] in ("high", "medium") for i in issues), "issues": issues})
    return rest


def _arrays(me, M):
    """World vertices, polygon starts/totals, loop vertices and edges, edge vertices as numpy arrays."""
    nv, np_, nl, ne = len(me.vertices), len(me.polygons), len(me.loops), len(me.edges)
    co = np.empty(nv * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    st = np.empty(np_, dtype=np.int64)
    tot = np.empty(np_, dtype=np.int64)
    me.polygons.foreach_get("loop_start", st)
    me.polygons.foreach_get("loop_total", tot)
    lv = np.empty(nl, dtype=np.int64)
    le = np.empty(nl, dtype=np.int64)
    me.loops.foreach_get("vertex_index", lv)
    me.loops.foreach_get("edge_index", le)
    ev = np.empty(ne * 2, dtype=np.int64)
    me.edges.foreach_get("vertices", ev)
    return co, st, tot, lv, le, ev.reshape(-1, 2)


def _poly_normals_areas(co, st, tot, lv):
    """Newell normals (unit) and areas per polygon, in world space; also loop->polygon index."""
    lp = np.repeat(np.arange(len(st)), tot)
    nxt = np.arange(len(lv)) + 1
    nxt[st + tot - 1] = st
    cr = np.cross(co[lv], co[lv[nxt]])
    n = np.zeros((len(st), 3))
    np.add.at(n, lp, cr)
    ln = np.linalg.norm(n, axis=1)
    return n / np.maximum(1e-20, ln)[:, None], ln * 0.5, lp


def _edge_pairs(le, lp, efc):
    """For edges shared by exactly two faces: (edge index, face a, face b)."""
    order = np.argsort(le, kind="stable")
    les, lps = le[order], lp[order]
    two = efc[les] == 2
    les, lps = les[two], lps[two]
    return les[0::2], lps[0::2], lps[1::2]


# ----------------------------------------------------------------------------------------------- topology
@tool("topology_report")
def topology_report(a):
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    issues, add = _issues()
    per = []
    nrep = a["max_report"]
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        me = o.data
        if not len(me.polygons):
            continue
        use = a["purpose"]
        if use == "auto":
            use = "subdivision" if any(m.type == "SUBSURF" and m.show_render for m in o.modifiers) else "render"
        co, st, tot, lv, le, ev = _arrays(me, np.array(o.matrix_world))
        nn, area, lp = _poly_normals_areas(co, st, tot, lv)
        nv, nf = len(co), len(tot)
        tris, quads, ngons = int((tot == 3).sum()), int((tot == 4).sum()), int((tot > 4).sum())
        efc = np.bincount(le, minlength=len(ev))
        open_v = np.zeros(nv, dtype=bool)
        open_v[ev[efc != 2].ravel()] = True
        valence = np.bincount(ev.ravel(), minlength=nv)
        inner = ~open_v & (valence > 0)
        # curvature at a vertex: the largest angle between its normal and the normals of the faces around it
        vsum = np.zeros((nv, 3))
        np.add.at(vsum, lv, nn[lp])
        vn = vsum / np.maximum(1e-20, np.linalg.norm(vsum, axis=1))[:, None]
        mind = np.ones(nv)
        np.minimum.at(mind, lv, np.einsum("ij,ij->i", vn[lv], nn[lp]))
        theta = np.arccos(np.clip(mind, -1, 1))
        elen = np.linalg.norm(co[ev[:, 0]] - co[ev[:, 1]], axis=1)
        esum = np.zeros(nv)
        np.add.at(esum, ev[:, 0], elen)
        np.add.at(esum, ev[:, 1], elen)
        # local radius of curvature ~ edge length / bend angle; curved when it is smaller than the object (density-independent)
        radius = (esum / np.maximum(1, valence)) / np.maximum(1e-9, theta)
        size = float(np.linalg.norm(co.max(axis=0) - co.min(axis=0))) or 1.0
        curved = radius < a["curve_radius"] * size
        p3, p5, p6 = inner & (valence == 3), inner & (valence == 5), inner & (valence >= 6)
        p6c, p35c = p6 & curved, (p3 | p5) & curved
        fl = elen[le]
        aspect = np.maximum.reduceat(fl, st) / np.maximum(1e-12, np.minimum.reduceat(fl, st))
        stretched = float(((aspect > 6) & (tot == 4)).sum()) / max(1, quads)
        _, fa, fb = _edge_pairs(le, lp, efc)
        ratio = np.maximum(area[fa], area[fb]) / np.maximum(1e-20, np.minimum(area[fa], area[fb]))
        jumps = float((ratio > 10).sum()) / max(1, len(ratio))
        warped = 0
        for fi in np.nonzero(tot > 4)[0][:5000]:
            pts = co[lv[st[fi]:st[fi] + tot[fi]]]
            span = np.linalg.norm(pts.max(axis=0) - pts.min(axis=0))
            if span > 0 and np.abs((pts - pts.mean(axis=0)) @ nn[fi]).max() / span > 0.02:
                warped += 1
        nonman, holes = int((efc > 2).sum()), int((efc == 1).sum())
        eo = o.evaluated_get(dg)
        em = eo.to_mesh()
        try:
            em.calc_loop_triangles()
            render_tris = len(em.loop_triangles)
        finally:
            eo.to_mesh_clear()

        def where(mask):
            return [rnd(list(co[i]), 4) for i in np.nonzero(mask)[0][:nrep]]
        per.append({"object": o.name, "purpose": use, "faces": nf, "quads": quads, "triangles": tris, "ngons": ngons,
                    "quad_share": round(quads / nf, 3), "poles": {"3": int(p3.sum()), "5": int(p5.sum()), "6_plus": int(p6.sum())},
                    "poles_on_curves": int(p35c.sum() + p6c.sum()), "stretched_quad_share": round(stretched, 3),
                    "density_jump_share": round(jumps, 3), "warped_ngons": warped, "non_manifold_edges": nonman,
                    "open_edges": holes, "render_triangles": render_tris})
        n = o.name
        if use in ("subdivision", "animation"):
            if p6c.any():
                add("medium", "%d poles with 6 or more edges on curved areas of %s" % (int(p6c.sum()), n), [n],
                    "Reroute the edge flow so the 6+ edge vertices go (dissolve an edge into each, or retopologize the area); "
                    "keep poles on flat or hidden parts.", "Under subdivision a 6+ pole on a curve makes a pinch and a wobbly highlight.",
                    where=where(p6c))
            elif p6.any():
                add("low", "%d poles with 6 or more edges on %s (on flat areas)" % (int(p6.sum()), n), [n],
                    "Fine on flat parts that never bend; move them off anything that bends or catches a highlight.",
                    "6+ poles are the usual source of subdivision pinching.", where=where(p6))
            if tris / nf > 0.1:
                add("medium", "%d%% triangles on a subdivided mesh (%s)" % (round(100 * tris / nf), n), [n],
                    "Turn triangle pairs into quads (edit_convert_faces) or retopologize; aim for over 90% quads.",
                    "Triangles under subdivision become 6-pole stars and dent smooth surfaces.")
            if warped:
                add("medium", "%d warped n-gons on a subdivided mesh (%s)" % (warped, n), [n],
                    "Split them into quads (edit_convert_faces) or flatten them.", "A bent n-gon subdivides into a crease or a dimple.")
            elif ngons:
                add("low", "%d n-gons on a subdivided mesh (%s)" % (ngons, n), [n],
                    "Keep n-gons only on flat areas away from edges; use quads elsewhere.", "N-gons subdivide into poles.")
            if use == "animation" and p35c.sum() > max(8, 0.02 * nv):
                add("low", "many 3- and 5-edge poles on curved areas of %s" % n, [n],
                    "Keep poles away from joints, eyelids and mouth corners.", "Poles on bending areas pinch when the mesh deforms.")
        if stretched > 0.15 and use in ("subdivision", "animation"):
            add("low", "%d%% of the quads on %s are long and thin (over 6:1)" % (round(100 * stretched), n), [n],
                "Add loops across the long direction (edit_loop_cut) or remesh.", "Long thin faces shade unevenly and bend badly.")
        if jumps > 0.05 and use in ("subdivision", "animation"):
            add("low", "abrupt changes of face size on %s (%d%% of edges join faces 10x different in area)" % (n, round(100 * jumps)), [n],
                "Spread extra loops out gradually instead of packing them in one place.",
                "Density jumps show as shading ripples and stretch textures.")
        if use == "print" and (nonman or holes):
            add("high", "%s is not a closed solid (%d open, %d non-manifold edges)" % (n, holes, nonman), [n],
                "edit_fill the holes, edit_merge_by_distance, then validate_mesh.", "A slicer needs a watertight solid.")
        if use == "game" and a.get("budget") and render_tris > a["budget"]:
            add("medium", "%s has %d triangles, over the budget of %d" % (n, render_tris, a["budget"]), [n],
                "retopologize with a face target, or decimate, then bake the detail to a normal map.",
                "Game assets have a triangle budget; extra triangles cost frame time.")
    if not per:
        raise ToolError("NO_FACES", "The objects have no faces")
    return _finish(issues, objects=per)


# ----------------------------------------------------------------------------------------------- materials
ROUGH_BY_NAME = [
    # the texturing handbook's ranges; the more specific words come first because the first match wins
    (("dried_blood", "dry_blood", "blood_dry", "dried blood"), (0.4, 0.7)), (("blood",), (0.04, 0.2)), (("cornea",), (0.0, 0.1)),
    (("rust",), (0.65, 0.95)), (("blued",), (0.18, 0.4)), (("parker", "phosphate"), (0.3, 0.6)), (("anodi",), (0.4, 0.7)),
    (("polymer",), (0.65, 0.92)), (("silk", "satin"), (0.15, 0.45)), (("wool", "felt"), (0.75, 0.98)), (("denim",), (0.6, 0.88)),
    (("cotton", "jersey"), (0.55, 0.95)),
    (("chrome", "mirror"), (0.0, 0.15)), (("glass", "window", "lens"), (0.0, 0.1)), (("water", "liquid"), (0.0, 0.1)),
    (("gold", "brass", "copper", "bronze", "silver"), (0.12, 0.45)), (("steel", "iron", "metal", "alumin"), (0.15, 0.6)),
    (("rubber", "tire", "tyre"), (0.5, 0.9)), (("fabric", "cloth", "cotton", "wool", "felt", "denim", "canvas"), (0.7, 1.0)),
    (("skin",), (0.25, 0.7)), (("wood", "oak", "pine", "walnut"), (0.35, 0.9)), (("stone", "rock", "concrete", "brick", "plaster"), (0.6, 1.0)),
    (("plastic", "bakelite", "vinyl"), (0.08, 0.6)), (("paint", "lacquer", "enamel"), (0.15, 0.6)), (("leather",), (0.3, 0.75)),
    (("bark", "soil", "dirt", "mud", "sand"), (0.75, 1.0)), (("leaf", "leaves", "grass"), (0.4, 0.8)),
]
DARK_OK = ("pupil", "hole", "interior", "inside", "cavity", "socket", "void", "opening", "slot", "shadow", "black_hole")
SOFT_WORDS = ("hair", "fur", "leaf", "leaves", "grass", "cloth", "fabric", "feather", "fringe")
METAL_WORDS = ("chrome", "gold", "brass", "copper", "bronze", "silver", "steel", "iron", "alumin", "metal")
NOT_METAL_WORDS = ("painted", "paint", "plastic", "rust")
LUMA = np.array([0.2126, 0.7152, 0.0722])
# measured linear reflectance of bare metals (physicallybased.info, Epic): their colour is their reflectance
METAL_COLOURS = [("stainless", (0.669, 0.639, 0.598)), ("steel", (0.669, 0.639, 0.598)), ("iron", (0.530, 0.513, 0.494)),
                 ("alumin", (0.916, 0.923, 0.924)), ("copper", (0.932, 0.623, 0.522)), ("brass", (0.910, 0.778, 0.423)),
                 ("gold", (1.0, 0.773, 0.307)), ("chrom", (0.654, 0.685, 0.701)), ("nickel", (0.697, 0.641, 0.563))]


def _to_srgb(c):
    c = np.clip(np.asarray(c, dtype=np.float64), 0, None)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def _to_linear(s):
    s = np.clip(np.asarray(s, dtype=np.float64), 0, 1)
    return np.where(s <= 0.04045, s / 12.92, np.power((s + 0.055) / 1.055, 2.4))


def _bsdf(mat):
    if not mat or not mat.use_nodes or not mat.node_tree:
        return None
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def _inp(node, ident):
    return next((s for s in node.inputs if s.identifier == ident), None)


def _upstream(sock):
    """Nodes feeding a socket, nearest first (a few levels)."""
    out, todo, seen = [], [s for s in [sock]], set()
    for _ in range(6):
        nxt = []
        for s in todo:
            for l in s.links:
                n = l.from_node
                if n.name in seen:
                    continue
                seen.add(n.name)
                out.append(n)
                nxt += [i for i in n.inputs if i.is_linked]
        todo = nxt
        if not todo:
            break
    return out


def _image_range(img):
    """Spread of an image's colours as shown (sRGB 0-1), from a sample of pixels."""
    if not img or not img.size[0] or not img.has_data and not img.filepath:
        return None
    try:
        px = np.empty(img.size[0] * img.size[1] * img.channels, dtype=np.float32)
        img.pixels.foreach_get(px)
    except Exception:
        return None
    px = px.reshape(-1, img.channels)[:, :3]
    if len(px) > 60000:
        px = px[:: len(px) // 60000]
    if img.is_float and img.colorspace_settings.name != "sRGB":
        px = _to_srgb(px)
    mx = px.max(axis=1)
    return {"low": float(np.percentile(px @ LUMA, 2)), "high": float(np.percentile(px @ LUMA, 98)),
            "max_channel_98": float(np.percentile(mx, 98)), "max_channel_2": float(np.percentile(mx, 2))}


def _expected_rough(name):
    low = name.lower()
    for words, rng in ROUGH_BY_NAME:
        if any(w in low for w in words):
            return words[0], rng
    return None, None


def _vary_roughness(mat, bsdf, base, amount=0.08):
    """Replace a constant roughness by a gentle noise around it (macro variation)."""
    nt = mat.node_tree
    sock = _inp(bsdf, "Roughness")
    if sock.is_linked:
        return False
    coord = nt.nodes.new("ShaderNodeTexCoord")
    tex = nt.nodes.new("ShaderNodeTexNoise")
    mr = nt.nodes.new("ShaderNodeMapRange")
    for nd in (coord, tex, mr):
        nd.label = "MF roughness variation"
    tex.inputs["Scale"].default_value = 6.0
    tex.inputs["Detail"].default_value = 6.0
    mr.inputs["From Min"].default_value = 0.3
    mr.inputs["From Max"].default_value = 0.7
    mr.inputs["To Min"].default_value = max(0.0, base - amount)
    mr.inputs["To Max"].default_value = min(1.0, base + amount)
    nt.links.new(coord.outputs["Object"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], sock)
    x, y = bsdf.location
    coord.location, tex.location, mr.location = (x - 700, y - 300), (x - 500, y - 300), (x - 250, y - 300)
    return True


@tool("material_audit")
def material_audit(a):
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    fix = a["fix"]
    dark = 50 if a["strict"] else 30
    issues, add = _issues()
    mats = {}
    for o in objs:
        for s in o.material_slots:
            if s.material:
                mats.setdefault(s.material.name, (s.material, []))[1].append(o.name)
    if not mats:
        raise ToolError("NO_MATERIALS", "None of the objects has a material", hint="material_create or material_preset first")
    report, fixed = [], []
    area_by_mat, total_area = {}, 0.0
    for o in objs:
        me = o.data
        if not len(me.polygons) or not o.material_slots:
            continue
        ar = np.empty(len(me.polygons))
        me.polygons.foreach_get("area", ar)
        mi_ = np.empty(len(me.polygons), dtype=np.int64)
        me.polygons.foreach_get("material_index", mi_)
        k = abs(np.linalg.det(np.array(o.matrix_world)[:3, :3])) ** (2 / 3)
        for idx in np.unique(mi_):
            if idx < len(o.material_slots) and o.material_slots[idx].material:
                nm = o.material_slots[idx].material.name
                area_by_mat[nm] = area_by_mat.get(nm, 0.0) + float(ar[mi_ == idx].sum()) * k
        total_area += float(ar.sum()) * k
    for name, (mat, users) in sorted(mats.items()):
        b = _bsdf(mat)
        rec = {"material": name, "objects": users[:8]}
        if b is None:
            rec["checked"] = False
            report.append(rec)
            continue
        bc, met, rough = _inp(b, "Base Color"), _inp(b, "Metallic"), _inp(b, "Roughness")
        metallic = None if met.is_linked else float(met.default_value)
        r = None if rough.is_linked else float(rough.default_value)
        rec.update({"metallic": "texture" if metallic is None else round(metallic, 3), "roughness": "varied" if r is None else round(r, 3)})
        is_metal = metallic is not None and metallic >= 0.5
        low = name.lower()
        tw = _inp(b, "Transmission Weight")
        ew, ecol = _inp(b, "Emission Strength"), _inp(b, "Emission Color")
        clear = (tw is not None and (tw.is_linked or tw.default_value > 0.3)) or any(w in low for w in ("glass", "window", "lens", "water"))
        glowing = ew is not None and (ew.is_linked or ew.default_value > 0.05) and ecol is not None and (ecol.is_linked or max(ecol.default_value[:3]) > 0.02)
        deliberate_dark = any(w in low for w in DARK_OK)
        share = area_by_mat.get(name, 0.0) / max(1e-12, total_area)
        rec["area_share"] = round(share, 3)
        srgb = rng = None
        if not bc.is_linked:
            srgb = _to_srgb(bc.default_value[:3]) * 255
            rec["base_color_srgb"] = [int(round(v)) for v in srgb]
        else:
            ups = _upstream(bc)
            img = next((n.image for n in ups if n.type == "TEX_IMAGE" and n.image), None)
            ramp = next((n for n in ups if n.type == "VALTORGB"), None)
            if img is not None:
                rng = _image_range(img)
            elif ramp is not None:
                s = _to_srgb(np.array([e.color[:3] for e in ramp.color_ramp.elements]))
                mx = s.max(axis=1)
                rng = {"low": float((s @ LUMA).min()), "high": float((s @ LUMA).max()), "max_channel_98": float(mx.max()),
                       "max_channel_2": float(mx.min())}
            if rng:
                rec["base_color_range"] = {k: int(round(v * 255)) for k, v in rng.items()}
        mi = []

        def flag(sev, problem, fx, why):
            mi.append(problem)
            add(sev, "%s: %s" % (name, problem), users, fx, why)
        if is_metal:
            top = srgb.max() if srgb is not None else (rng["max_channel_98"] * 255 if rng else None)
            if top is not None and top < 180:
                flag("medium", "metal is too dark (brightest channel %d of 255; real metals reflect 180-255)" % top,
                     "Raise the base colour: steel ~[0.75,0.76,0.77], aluminium ~[0.91,0.92,0.92], gold ~[1.0,0.86,0.57] (sRGB 0-1); or fix=safe.",
                     "Dark metal reads as black plastic: a metal's base colour is its reflectance, not a paint colour.")
        elif not clear and not glowing:
            if srgb is not None:
                if srgb.max() < dark and not deliberate_dark:
                    flag("medium", "albedo darker than anything real (brightest channel %d of 255, floor %d)" % (srgb.max(), dark),
                         "Lift it to at least %d (charcoal is about 50, black rubber 40-55); or fix=safe." % dark,
                         "Pure black albedo swallows light: the part reads as a hole and kills bounce light.")
                if srgb.max() > 243:
                    flag("medium", "albedo brighter than snow (channel %d of 255, ceiling 240)" % srgb.max(),
                         "Lower it to 240 or less (fresh snow ~235, white paint 220-230); or fix=safe.",
                         "Albedo near 255 reflects more light than any real paint, so it blows out and loses its shading.")
                if srgb.max() - srgb.min() > 200 and not any(w in low for w in ("emiss", "light", "led", "neon", "glow")):
                    flag("low", "fully saturated colour (spread %d of 255)" % (srgb.max() - srgb.min()),
                         "Real paints and plastics stay below about 150; pull it toward its own grey a little unless the look is a cartoon.",
                         "Pure RGB primaries look computer-made.")
            elif rng:
                if rng["max_channel_98"] * 255 < dark and not deliberate_dark:
                    flag("medium", "texture albedo almost all below %d of 255" % dark, "Brighten the texture (texture_adjust).",
                         "Too-dark albedo swallows light.")
                if rng["high"] * 255 > 245:
                    flag("low", "texture albedo has areas over 245 of 255", "Lower the brightest values (texture_adjust).",
                         "Albedo near white blows out.")
            if any(w in low for w in METAL_WORDS) and not any(w in low for w in NOT_METAL_WORDS) and metallic is not None and metallic < 0.5:
                flag("medium", "named like a metal but metallic is %.2f" % metallic,
                     "Set metallic 1 with a bright base colour, or rename it if it is painted.",
                     "A grey dielectric looks like grey plastic, not metal.")
        if metallic is not None and 0.15 < metallic < 0.85 and (any(w in low for w in ("paint", "flake", "pearl")) or clear):
            flag("low", "metallic %.2f on a %s" % (metallic, "clear material" if clear else "paint"),
                 "Better: metallic 0 with a Coat layer (coat_weight 1, coat_roughness 0.03) for lacquer, or real transmission for glass.",
                 "A uniform half-metal is a shortcut for a layered material; a coat layer gives the same sparkle correctly.")
        elif metallic is not None and 0.15 < metallic < 0.85:
            flag("medium", "half-metal (metallic %.2f)" % metallic, "Use 0 (non-metal) or 1 (metal); in-between values are only for "
                 "thin dust, rust or paint over metal, painted on by a mask; or fix=safe.",
                 "A surface is a metal or it is not; a uniform half value has no real counterpart and looks muddy.")
        kind, want = _expected_rough(name)
        if r is not None:
            if abs(r - 0.5) < 1e-4:
                flag("low", "roughness left at the default 0.5",
                     "Pick it for the material%s." % (" (%s: %.2f-%.2f)" % (kind, want[0], want[1]) if want else
                                                     " (gloss plastic 0.1-0.3, paint 0.3-0.5, wood 0.5-0.8, fabric 0.8-1)"),
                     "Every material at 0.5 looks like the same satin plastic.")
            elif want and not (want[0] - 0.05 <= r <= want[1] + 0.05):
                flag("low", "roughness %.2f is unusual for %s (%.2f-%.2f)" % (r, kind, want[0], want[1]),
                     "Move it into the range unless the look is deliberate.", "Roughness is what tells materials apart at a glance.")
            elif share >= 0.12 and not clear and not glowing:
                flag("low", "roughness is one constant value over %d%% of the surface" % round(100 * share), "material_audit fix=safe adds a gentle variation; apply_wear adds "
                     "wear-driven variation.", "Real surfaces vary in gloss; a uniform value is one of the first things that reads as CG.")
        _handbook_values(b, name, low, users, is_metal, metallic, flag, objs)
        rec["issues"] = mi
        if fix == "safe":
            done = []
            if not bc.is_linked:
                lin = np.array(bc.default_value[:3])
                s = _to_srgb(lin) * 255
                if is_metal and s.max() < 180:
                    s = s * (200.0 / max(1.0, s.max())) if s.max() > 1 else np.full(3, 200.0)
                elif not is_metal and s.max() < dark:
                    s = s * (dark / s.max()) if s.max() > 1 else np.full(3, float(dark))
                elif not is_metal and s.max() > 240:
                    s = s * (240.0 / s.max())
                new = _to_linear(np.clip(s, 0, 255) / 255)
                if np.abs(new - lin).max() > 1e-4:
                    bc.default_value = (float(new[0]), float(new[1]), float(new[2]), bc.default_value[3])
                    done.append("base colour")
            if metallic is not None and 0.15 < metallic < 0.85:
                met.default_value = 1.0 if metallic >= 0.5 else 0.0
                done.append("metallic")
            elif metallic is not None and metallic >= 0.5 and any(w in low for w in ("rust", "blood")):
                met.default_value = 0.0
                done.append("metallic")
            ior = _inp(b, "IOR")
            if "skin" in low and ior is not None and not ior.is_linked and abs(ior.default_value - 1.4) > 0.06:
                ior.default_value = 1.4
                done.append("IOR")
            if r is not None:
                base = r
                if abs(r - 0.5) < 1e-4 and want:
                    base = (want[0] + want[1]) / 2
                elif want and not (want[0] - 0.05 <= r <= want[1] + 0.05):
                    base = min(max(r, want[0]), want[1])
                rough.default_value = base
                if _vary_roughness(mat, b, base):
                    done.append("roughness variation")
            if done:
                fixed.append({"material": name, "changed": done})
        report.append(rec)
    out = _finish(issues, materials=report)
    if fix == "safe":
        out["fixed"] = fixed
    return out


def _handbook_values(b, name, low, users, is_metal, metallic, flag, objs):
    """The texturing handbook's measured values for skin, named metals, blood, rust and eyes."""
    bc = _inp(b, "Base Color")
    srgb = None if bc.is_linked else _to_srgb(bc.default_value[:3])
    lin = None if bc.is_linked else np.array(bc.default_value[:3], dtype=np.float64)
    if "skin" in low:
        ior = _inp(b, "IOR")
        if ior is not None and not ior.is_linked and abs(ior.default_value - 1.4) > 0.06:
            flag("low", "skin at IOR %.2f; skin is 1.4 (F0 0.028, not the 0.04 of IOR 1.5)" % ior.default_value,
                 "Set IOR 1.4 (fix=safe does).", "Skin reflects less at facing angles than plastic; the default makes it look oiled.")
        sw, ss, sr = _inp(b, "Subsurface Weight"), _inp(b, "Subsurface Scale"), _inp(b, "Subsurface Radius")
        big = max((max(o.dimensions) for o in objs if o.name in users), default=0.0)
        if sw is not None and ss is not None and sr is not None and not sw.is_linked and sw.default_value > 0.05 and big > 0.15:
            reach = float(ss.default_value) * max(sr.default_value[:3])
            if reach > 0.01:
                flag("low", "skin light scatters %.0f mm; real skin scatters about 1 mm (red 1.0, green 0.35, blue 0.2)" % (reach * 1000),
                     "Set Subsurface Scale near 0.001-0.004 m with radius (1.0, 0.35, 0.2) at life size.",
                     "A centimetre of scatter on a life-size body reads as wax, not skin.")
    if is_metal and lin is not None and not any(w in low for w in ("paint", "rust", "blood")):
        for key, ref in METAL_COLOURS:
            if key in low:
                r = np.array(ref)
                a_n, r_n = lin / max(lin.max(), 1e-6), r / r.max()
                if np.abs(a_n - r_n).max() > 0.2:
                    want = [round(float(v), 2) for v in _to_srgb(r)]
                    flag("low", "named %s but not %s-coloured (measured linear %.2f/%.2f/%.2f)" % (key, key, *ref),
                         "Use the measured colour: sRGB %s." % want, "A metal's colour is its reflectance; the wrong tint reads as a different metal.")
                break
    if "blood" in low:
        if metallic is not None and metallic >= 0.5:
            flag("medium", "blood at metallic %.2f" % metallic, "Blood is metallic 0 (fix=safe).", "Blood is a liquid film, a dielectric.")
        if srgb is not None and not (srgb[0] > 2.2 * srgb[1] and srgb[0] > 2.2 * srgb[2]):
            flag("medium", "blood colour sRGB %s is not blood red" % [int(round(v * 255)) for v in srgb],
                 "Fresh #910000, venous #770000, dried toward brown-black #370000 (material_preset blood, dried_blood).",
                 "Blood is red at every oxygen level; pink or orange reads as paint or juice.")
        al, tw = _inp(b, "Alpha"), _inp(b, "Transmission Weight")
        if (al is not None and not al.is_linked and al.default_value < 0.85) or (tw is not None and not tw.is_linked and tw.default_value > 0.2):
            flag("medium", "blood is see-through", "Blood is opaque: alpha 0.9-1.0, no transmission.", "A transparent red decal reads as juice.")
    if "rust" in low and metallic is not None and metallic >= 0.5:
        flag("medium", "rust at metallic %.2f" % metallic, "Rust is metallic 0, roughness 0.65-0.90 (fix=safe).",
             "Rust is an oxide, a dielectric: metallic rust shines like a polished metal.")
    if "cornea" in low:
        ior, tw = _inp(b, "IOR"), _inp(b, "Transmission Weight")
        if ior is not None and not ior.is_linked and abs(ior.default_value - 1.376) > 0.06:
            flag("low", "cornea at IOR %.2f; the cornea is 1.376" % ior.default_value, "Set IOR 1.376, roughness about 0.05, transmission 1.",
                 "The cornea is a clear wet layer over the iris; its highlight is what makes the eye look alive.")
        if tw is not None and not tw.is_linked and tw.default_value < 0.5:
            flag("low", "cornea is not transparent", "Transmission 1 (or alpha) so the iris shows through.", "The cornea has no colour of its own.")
    if "sclera" in low and srgb is not None and srgb.min() > 0.9 and srgb.max() - srgb.min() < 0.03:
        flag("low", "sclera is pure white", "Warm white (about sRGB 225/215/205) with fine red vessels toward the corners.",
             "A pure white eyeball looks painted.")


# ----------------------------------------------------------------------------------------------- bevels
def _dihedral(me, M):
    co, st, tot, lv, le, ev = _arrays(me, M)
    nn, _, lp = _poly_normals_areas(co, st, tot, lv)
    efc = np.bincount(le, minlength=len(ev))
    e2, fa, fb = _edge_pairs(le, lp, efc)
    ang = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", nn[fa], nn[fb]), -1, 1)))
    ln = np.linalg.norm(co[ev[e2, 0]] - co[ev[e2, 1]], axis=1)
    return ang, ln


def _sharp_share(ang, ln, sharp_deg=75):
    bent = ln[ang > 20].sum()
    return float(ln[ang >= sharp_deg].sum() / bent) if bent > 0 else 0.0, float(ln[ang < 5].sum() / max(1e-12, ln.sum()))


def _face_areas(o, dg):
    """Face areas of the evaluated mesh as shares of its total area (a few big flat faces = a hard-surface panel object)."""
    eo = o.evaluated_get(dg)
    me = eo.to_mesh()
    try:
        ar = np.empty(len(me.polygons))
        me.polygons.foreach_get("area", ar)
    finally:
        eo.to_mesh_clear()
    return ar / max(1e-20, ar.sum()) if len(ar) else np.zeros(1)


@tool("bevel_audit")
def bevel_audit(a):
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    issues, add = _issues()
    dg = bpy.context.evaluated_depsgraph_get()
    per, widths = [], []
    lo_, hi_ = core.world_bbox(objs)
    whole = max(1e-9, (hi_ - lo_).length)
    for o in objs:
        eo = o.evaluated_get(dg)
        me = eo.to_mesh()
        try:
            if not len(me.polygons):
                continue
            ang, ln = _dihedral(me, np.array(o.matrix_world))
        finally:
            eo.to_mesh_clear()
        dims = [d for d in o.dimensions if d > 1e-6]
        if not dims:
            continue
        L, small = max(dims), min(dims)
        sharp_share, flat_share = _sharp_share(ang, ln)
        big_faces = float(np.sort(_face_areas(o, dg))[::-1][:24].sum())
        hard = flat_share > 0.5 or sharp_share > 0.4 or big_faces > 0.55
        soft = any(w in (o.name + " " + " ".join(s.material.name for s in o.material_slots if s.material)).lower() for w in SOFT_WORDS)
        kind = a["kind"] if a["kind"] != "auto" else ("hard_surface" if hard and not soft else "organic")
        bevels = [m for m in o.modifiers if m.type == "BEVEL" and m.show_render]
        subs = [m for m in o.modifiers if m.type == "SUBSURF" and m.show_render]
        scaled = any(abs(s - 1) > 1e-3 for s in o.scale)
        rec = {"object": o.name, "kind": kind, "size": rnd(L, 4), "sharp_edge_share": round(sharp_share, 3),
               "bevel_modifiers": [], "subdivision": bool(subs)}
        n = o.name
        for m in bevels:
            if m.offset_type == "PERCENT":
                rec["bevel_modifiers"].append({"name": m.name, "percent": m.width_pct, "segments": m.segments})
                continue
            ws = m.width * max(abs(s) for s in o.scale)
            widths.append((n, ws))
            ratio = ws / L
            rec["bevel_modifiers"].append({"name": m.name, "width": rnd(ws, 5), "share_of_size": round(ratio, 5), "segments": m.segments,
                                           "harden_normals": m.harden_normals})
            if ws > 0.25 * small:
                add("high", "bevel on %s (%.4f m) eats over a quarter of its thinnest side (%.4f m)" % (n, ws, small), [n],
                    "modifier_configure the bevel width down to 1-5% of the thin side.",
                    "An oversized bevel rounds the whole part into a pill and destroys the silhouette.")
            elif kind == "hard_surface" and ratio > 0.03:
                add("medium", "bevel on %s is %.1f%% of its size" % (n, 100 * ratio), [n],
                    "Use about 0.2-1.5% of the longest side for a real object (a 30 cm radio: 1-3 mm).",
                    "Big bevels make a real object read as a soft toy or a miniature.")
            elif ratio < 0.0005:
                add("low", "bevel on %s is only %.3f%% of its size" % (n, 100 * ratio), [n],
                    "Raise it to about 0.2-1% of the longest side so the edge catches a highlight.",
                    "A bevel smaller than a pixel at the camera distance does nothing.")
            if m.segments == 1 and not m.harden_normals and not any(x.type == "WEIGHTED_NORMAL" for x in o.modifiers):
                add("low", "single-segment bevel on %s without hardened or weighted normals" % n, [n],
                    "Set segments 2-3, or harden_normals=true with a WeightedNormal modifier after it.",
                    "A one-segment chamfer with smooth shading leaves dark gradients across the big faces.")
        if scaled and bevels:
            add("medium", "%s has unapplied scale under a bevel" % n, [n], "apply_transforms before bevelling.",
                "Bevel width is measured before the object scale, so the edges come out uneven and the wrong size.")
        if kind == "hard_surface" and not bevels and sharp_share > 0.5:
            add("medium" if L >= 0.2 * whole else "low", "%s has razor-sharp edges (%d%% of its corner length is unbevelled)" % (n, round(100 * sharp_share)), [n],
                "bevel_hard_edges objects=[\"%s\"], or edge_analysis mark=bevel_weight add_modifiers=true." % n,
                "Nothing real has a perfectly sharp edge; a small bevel catches the light that defines the form.")
        if subs and len(o.data.polygons) and len(o.data.polygons) < 4000:
            me0 = o.data
            ang0, ln0 = _dihedral(me0, np.array(o.matrix_world))
            cage_sharp, _ = _sharp_share(ang0, ln0, 60)
            attr = me0.attributes.get("crease_edge")
            has_crease = False
            if attr is not None and len(me0.edges):
                cv = np.empty(len(me0.edges))
                attr.data.foreach_get("value", cv)
                has_crease = bool(cv.max() > 0.5)
            if not has_crease and cage_sharp > 0.5:
                add("medium", "subdivision melts the corners of %s (no creases or support loops)" % n, [n],
                    "edge_analysis object=\"%s\" mark=crease add_modifiers=true, or add support loops next to each hard edge." % n,
                    "Subdivision rounds every unsupported corner into a blob.")
        per.append(rec)
    if len(widths) >= 2:
        ws = [w for _, w in widths]
        if max(ws) / max(1e-9, min(ws)) > 4:
            add("low", "bevel sizes vary %.0fx across the parts" % (max(ws) / min(ws)), [n for n, _ in widths],
                "Use one bevel size for parts of the same material and scale (larger only for big cast parts).",
                "Consistent edge sizes make an assembly read as one manufactured object.")
    return _finish(issues, objects=per)


# ----------------------------------------------------------------------------------------------- render
def _dilate(mask, r):
    out = mask.copy()
    for _ in range(r):
        m = out.copy()
        m[1:, :] |= out[:-1, :]
        m[:-1, :] |= out[1:, :]
        m[:, 1:] |= out[:, :-1]
        m[:, :-1] |= out[:, 1:]
        out = m
    return out


@tool("render_audit")
def render_audit(a):
    from . import tools_eye as eye
    sc = core.scene()
    cam = bpy.data.objects.get(a["camera"]) if a.get("camera") else sc.camera
    if cam is None or cam.type != "CAMERA":
        raise ToolError("NO_CAMERA", "No camera to audit through", hint="camera_create objects=[...] or studio_shot first")
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to look for in the picture")
    d = os.path.join(core.out_dir(), "audit")
    os.makedirs(d, exist_ok=True)
    path = a.get("image")
    rendered = False
    if path:
        if not os.path.isfile(path):
            raise ToolError("NOT_FOUND", "No image at %s" % path)
    else:
        path = os.path.join(d, "render_audit.png")
        r = sc.render
        keep = r.resolution_percentage
        r.resolution_percentage = max(5, min(100, int(100 * 800 / max(1, r.resolution_x))))
        try:
            core.run("render_final", filepath=path, camera=cam.name)
        finally:
            r.resolution_percentage = keep
        rendered = True
    img = eye.read_png(path)
    h, w = img.shape[:2]
    step = max(1, int(math.ceil(max(w, h) / a["max_size"])))
    img = img[::step, ::step]
    h, w = img.shape[:2]
    cd = cam.data
    lens, ortho = None, 1.0
    if cd.type == "ORTHO":
        ortho = cd.ortho_scale
    else:
        fit = cd.sensor_fit if cd.sensor_fit != "AUTO" else ("HORIZONTAL" if w >= h else "VERTICAL")
        sensor = cd.sensor_height if (fit == "VERTICAL" and cd.sensor_fit == "VERTICAL") else cd.sensor_width
        lens = cd.lens * 36.0 / max(1e-6, sensor)
    sil = os.path.join(d, "_mask.png")
    eye.render_to_file(sil, cam.matrix_world.copy(), ortho, (w, h), "silhouette", "auto", objs, True, perspective_lens=lens)
    mask = eye.read_png(sil)[..., 3] > 0.5
    os.remove(sil)
    if mask.shape != (h, w):
        raise ToolError("MASK_MISMATCH", "The picture is %dx%d but the mask came out %dx%d" % (w, h, mask.shape[1], mask.shape[0]),
                        hint="Pass a picture rendered from the scene camera, or leave image empty to render one.")
    issues, add = _issues()
    names = [o.name for o in objs]
    rgb = np.clip(img[..., :3], 0, 1)
    lum = rgb @ LUMA
    m = {"image": path, "rendered": rendered, "size": [w, h]}
    if mask.sum() < 20:
        add("high", "the subject is not visible from the camera", names, "camera_create objects=[...] view=three_quarter, or studio_shot.",
            "Nothing to judge: the camera does not see the model.")
        return _finish(issues, **m)
    ys, xs = np.nonzero(mask)
    fill_w, fill_h = (xs.max() - xs.min() + 1) / w, (ys.max() - ys.min() + 1) / h
    border = bool(mask[0, :].any() or mask[-1, :].any() or mask[:, 0].any() or mask[:, -1].any())
    subj, bg = lum[mask], lum[~mask]
    lin = _to_linear(subj)
    p10, p90, med = np.percentile(lin, 10), np.percentile(lin, 90), float(np.median(subj))
    ratio = float(p90 / max(1e-4, p10))
    clipped = float((rgb[mask].max(axis=1) >= 0.995).mean())
    crushed = float((subj < 0.02).mean())
    ring_out = _dilate(mask, 4) & ~mask
    ring_in = mask & _dilate(~mask, 4)
    t = max(8, min(h, w) // 10)
    diffs = []
    for y0 in range(0, h, t):
        for x0 in range(0, w, t):
            ri, ro = ring_in[y0:y0 + t, x0:x0 + t], ring_out[y0:y0 + t, x0:x0 + t]
            if ri.sum() >= 4 and ro.sum() >= 4:
                L_ = lum[y0:y0 + t, x0:x0 + t]
                diffs.append(abs(float(L_[ri].mean()) - float(L_[ro].mean())))
    diffs = np.array(diffs) if diffs else np.array([1.0])
    edge_contrast = float(np.median(diffs))
    weak_outline = float((diffs < 0.04).mean())
    m.update({"subject_fill": [round(float(fill_w), 3), round(float(fill_h), 3)], "subject_area": round(float(mask.mean()), 3),
              "touches_frame": border, "subject_median": round(med, 3), "background_mean": round(float(bg.mean()), 3) if bg.size else None,
              "clipped_share": round(clipped, 4), "crushed_share": round(crushed, 4), "light_ratio": round(ratio, 2),
              "edge_contrast": round(edge_contrast, 3), "weak_outline_share": round(weak_outline, 3)})
    if border:
        add("high", "the subject is cut off by the frame", names, "studio_shot margin=1.2, or camera_create objects=[...] to frame it whole.",
            "A cropped subject reads as a mistake unless it is a deliberate close-up.")
    big = max(fill_w, fill_h)
    if big < 0.45:
        add("medium", "the subject fills only %d%% of the frame" % round(100 * big), names,
            "Move the camera closer or use a longer lens; studio_shot frames it at about 70-85%.",
            "A small subject in a big empty frame hides every detail you modelled.")
    elif big > 0.97 and not border:
        add("low", "no breathing room around the subject", names, "Pull back a little (studio_shot margin=1.15).",
            "A subject touching the frame edges looks cramped.")
    if clipped > 0.08:
        add("medium", "%d%% of the subject is blown out to white" % round(100 * clipped), names,
            "render_settings exposure=%.1f (or lower the key light), and view_transform AgX." % -max(0.5, round(math.log2(1 + 10 * clipped), 1)),
            "Clipped highlights lose all shape and colour.")
    if crushed > 0.2:
        add("medium", "%d%% of the subject is crushed to black" % round(100 * crushed), names,
            "Raise the fill light or the world strength (lighting_preset preset=three_point), or raise exposure.",
            "Shadows with no detail hide the form; a fill at a half to a quarter of the key keeps it readable.")
    if med < 0.18:
        add("medium", "the subject is underexposed (median brightness %.2f)" % med, names,
            "render_settings exposure=%.1f" % min(3.0, round(math.log2(0.45 / max(0.02, med)), 1)),
            "A dark render hides the modelling and materials.")
    elif med > 0.85:
        add("medium", "the subject is washed out (median brightness %.2f)" % med, names,
            "render_settings exposure=%.1f" % max(-3.0, round(math.log2(0.55 / med), 1)), "A washed-out render loses contrast and colour.")
    if weak_outline > 0.6:
        add("medium", "the subject blends into the background along %d%% of its outline" % round(100 * weak_outline), names,
            "Make the backdrop clearly lighter or darker than the subject (studio_shot backdrop=...), or add a rim light.",
            "Without separation the silhouette, the strongest read of a model, disappears.")
    if ratio < 1.6:
        add("low", "flat lighting (bright to dark ratio %.1f:1)" % ratio, names,
            "lighting_preset preset=three_point: key about 2-4x the fill, 15-45 degrees off the camera and above it.",
            "Shape comes from light falling off across the form; even light flattens it.")
    return _finish(issues, **m)


# ----------------------------------------------------------------------------------------------- detail hierarchy
@tool("detail_hierarchy")
def detail_hierarchy(a):
    from .tools_analysis import _islands, world_mesh
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    dg = bpy.context.evaluated_depsgraph_get()
    parts = []      # (label, world verts)
    for o in objs:
        co, faces = world_mesh(o, dg)
        if not faces:
            continue
        isl = np.array(_islands(len(co), faces))
        fv = {}
        for f, r in zip(faces, isl):
            fv.setdefault(r, set()).update(f)
        groups = sorted(fv.values(), key=len, reverse=True)[:400]
        for k, vs in enumerate(groups):
            parts.append(("%s#%d" % (o.name, k) if len(groups) > 1 else o.name, co[np.fromiter(vs, dtype=np.int64)]))
    if not parts:
        raise ToolError("NO_FACES", "Nothing with faces to measure")
    allv = np.concatenate([p[1] for p in parts])
    D = float(np.linalg.norm(allv.max(axis=0) - allv.min(axis=0)))
    # a part's visual size is its second-largest extent: a long thin board is a secondary form, not a primary mass
    sizes = [float(np.sort(p[1].max(axis=0) - p[1].min(axis=0))[1]) for p in parts]
    tiers = {"big": [], "medium": [], "small": []}
    for (label, _), s in zip(parts, sizes):
        tiers["big" if s >= 0.35 * D else ("medium" if s >= 0.1 * D else "small")].append((label, s))
    issues, add = _issues()
    names = [o.name for o in objs]
    counts = {k: len(v) for k, v in tiers.items()}
    if counts["medium"] == 0 and counts["small"] == 0:
        add("medium", "only primary shapes (%d big part%s, nothing medium or small)" % (counts["big"], "" if counts["big"] == 1 else "s"), names,
            "Add secondary forms (panels, trims, a base, a lid: 10-35% of the size), then small details (screws, buttons, vents: under 10%) "
            "with cut_details, surface_panel, create_knob, create_grille.",
            "Viewers read a model big, then medium, then small; with only big shapes it still looks like a blockout.")
    elif counts["medium"] == 0:
        add("low", "no medium-sized forms between the big shapes and the small details", names,
            "Add secondary forms (10-35% of the size) for the details to sit on.", "Details jumping straight from big to tiny look scattered.")
    if len(sizes) >= 4 and max(sizes) / max(1e-9, min(sizes)) < 2:
        add("low", "every part is about the same size", names, "Vary the scale of parts: a few big, some medium, many small.",
            "Same-sized parts give the eye nowhere to rest and nothing to follow.")
    coverage = None
    big = [p[1] for p, s in zip(parts, sizes) if s >= 0.35 * D]
    det = [p[1] for p, s in zip(parts, sizes) if s < 0.35 * D]
    if big and det:
        pts = np.concatenate(big)
        if len(pts) > 4000:
            pts = pts[np.random.default_rng(0).choice(len(pts), 4000, replace=False)]
        dv = np.concatenate(det)
        kd = KDTree(len(dv))
        for i, v in enumerate(dv):
            kd.insert(v, i)
        kd.balance()
        r = 0.06 * D
        coverage = sum(1 for p in pts if kd.find(Vector(p))[2] <= r) / len(pts)
        if coverage > 0.7 and counts["small"] >= 6:
            add("low", "details cover %d%% of the main surfaces: no calm areas left" % round(100 * coverage), names,
                "Cluster details where the object works (controls, joints, openings) and leave some large surfaces plain.",
                "Rest areas are what make the detailed areas read; detail everywhere becomes noise.")
    return _finish(issues, assembly_size=rnd(D, 4), counts=counts,
                   tiers={k: [{"part": lbl, "size": rnd(s, 4)} for lbl, s in sorted(v, key=lambda x: -x[1])[:12]] for k, v in tiers.items()},
                   detail_coverage=None if coverage is None else round(coverage, 3))


# ----------------------------------------------------------------------------------------------- proportions
STYLE_HEADS = {"realistic": (6.8, 8.0), "heroic": (7.8, 9.0), "stylized": (4.0, 6.5), "chibi": (2.0, 3.6)}


@tool("proportion_check")
def proportion_check(a):
    from .tools_analysis import world_mesh
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to measure")
    dg = bpy.context.evaluated_depsgraph_get()
    allv = np.concatenate([world_mesh(o, dg)[0] for o in objs])
    zmin, zmax = float(allv[:, 2].min()), float(allv[:, 2].max())
    H = zmax - zmin
    if H <= 1e-6:
        raise ToolError("FLAT", "The figure has no height")
    head_obj = bpy.data.objects.get(a["head"]) if a.get("head") else None
    if a.get("head") and head_obj is None:
        raise ToolError("NOT_FOUND", "No object named %r" % a["head"])
    if head_obj is None and len(objs) > 1:
        head_obj = next((o for o in objs if "head" in o.name.lower()), None)
    if head_obj is not None:
        method = "head object %s" % head_obj.name
        hv = world_mesh(head_obj, dg)[0]
        head_top, chin = float(hv[:, 2].max()), float(hv[:, 2].min())
    else:
        # the neck is the narrowest horizontal slice in the top third of the figure; the chin sits a little above it
        method = "narrowest slice (the neck) in the top of the figure"
        z0 = zmax - H * 0.4
        top = allv[allv[:, 2] > z0]
        bins = 40
        edges = np.linspace(z0, zmax, bins + 1)
        widths = np.full(bins, np.inf)
        for i in range(bins):
            s = top[(top[:, 2] >= edges[i]) & (top[:, 2] < edges[i + 1])]
            if len(s) > 3:
                widths[i] = np.ptp(s[:, 0]) + np.ptp(s[:, 1])
        lo_i = int(np.argmin(widths[2:bins - 4]) + 2)
        head_top, chin = zmax, float(edges[lo_i + 1])
    head_h = max(1e-6, head_top - chin)
    heads = H / head_h
    style = a["style"]
    lo, hi = STYLE_HEADS[style]
    issues, add = _issues()
    names = [o.name for o in objs]
    out = {"height": rnd(H, 4), "head_height": rnd(head_h, 4), "heads_tall": round(heads, 2), "style": style,
           "expected_heads": [lo, hi], "head_measured_by": method}
    if heads < lo - 0.25:
        add("medium", "the head is too big for a %s figure (%.1f heads tall, expected %.1f-%.1f)" % (style, heads, lo, hi), names,
            "Scale the head down or lengthen the legs (most extra height belongs in the legs).",
            "Head count is the first proportion anyone reads in a figure.")
    elif heads > hi + 0.25:
        add("medium", "the head is too small for a %s figure (%.1f heads tall, expected %.1f-%.1f)" % (style, heads, lo, hi), names,
            "Scale the head up, or pick the style that matches.", "Head count is the first proportion anyone reads in a figure.")
    eye_objs = [bpy.data.objects[n] for n in (a.get("eyes") or []) if n in bpy.data.objects]
    if not eye_objs:
        eye_objs = [o for o in core.scene_objects() if o.type == "MESH" and "eye" in o.name.lower()
                    and not any(w in o.name.lower() for w in ("brow", "lash", "lid", "socket"))][:2]
    if len(eye_objs) >= 2:
        ec = []
        for o in eye_objs[:2]:
            ev_ = world_mesh(o, dg)[0]
            ec.append((ev_.max(axis=0) + ev_.min(axis=0)) / 2 if len(ev_) else np.array(o.matrix_world.translation))
        ew = float(np.mean([max(min(o.dimensions[0], o.dimensions[1]), 1e-6) for o in eye_objs[:2]]))
        ez = float(np.mean([c[2] for c in ec]))
        eye_line = (head_top - ez) / head_h
        gap = float(np.linalg.norm(ec[0][:2] - ec[1][:2]) - ew)
        out.update({"eye_line_from_top": round(eye_line, 3), "eye_gap_in_eye_widths": round(gap / ew, 2)})
        want = (0.42, 0.56) if style in ("realistic", "heroic") else (0.45, 0.7)
        if eye_line < want[0]:
            add("medium", "the eyes sit too high on the head (%d%% down from the top, expected %d-%d%%)" % (100 * eye_line, 100 * want[0], 100 * want[1]),
                names, "Move the eyes down toward the middle of the head (top of the skull to the chin).",
                "Eyes too high are the most common face mistake: the skull above them looks missing.")
        elif eye_line > want[1]:
            add("low", "the eyes sit low on the head (%d%% down from the top)" % (100 * eye_line), names,
                "Move them up toward the middle unless the style is a baby-faced cartoon.", "Low eyes read as a baby or a very stylised face.")
        gw = (0.7, 1.4) if style in ("realistic", "heroic") else (0.3, 1.8)
        if not gw[0] <= gap / ew <= gw[1]:
            add("low", "the gap between the eyes is %.1f eye widths (expected %.1f-%.1f)" % (gap / ew, gw[0], gw[1]), names,
                "Space the eyes about one eye width apart.", "Eye spacing sets the face: too close looks mean, too wide looks odd.")
    return _finish(issues, **out)


# ----------------------------------------------------------------------------------------------- part read
# words that name a part whose shape a viewer expects; a part can match several
THIN_OK = ("cable", "wire", "cord", "rope", "string", "rod", "antenna", "aerial", "spring", "coil", "hair", "whisker",
           "needle", "straw", "stem", "twig", "branch", "spoke", "line", "strap", "lace", "thread", "pin", "axle", "pole", "rail",
           "lip", "edge", "rim", "bar", "slat", "leg", "arm", "spindle", "baluster", "post", "tube", "bead", "moulding", "molding", "crown", "trim", "seam", "groove", "handle")
FLAT_OK = ("panel", "plate", "board", "shelf", "sheet", "glass", "window", "screen", "door", "lid", "page", "leaf", "label",
           "paper", "card", "top", "base", "floor", "wall", "roof", "tray", "decal", "sticker", "badge", "display", "mirror",
           "blade", "fin", "wing", "sole", "trim", "strip", "plinth", "mat", "rug", "book", "cover", "back", "side", "seat")
HIDDEN_OK = ("foot", "feet", "pad", "socket", "bulb", "inner", "inside", "interior", "core", "under", "bottom", "chassis",
             "frame", "axle", "hub", "mount", "bracket", "spring", "filament", "hidden", "liner", "lining", "detail", "shelf", "shelves", "drawer")
KINDS = {
    "lever": ("lever", "handle", "grip", "trigger", "crank"),
    "knob": ("knob", "dial"),
    "hinge": ("hinge", "joint", "pivot", "elbow", "knuckle"),
    "wheel": ("wheel", "tyre", "tire"),
    "stack": ("stack", "exhaust", "chimney", "smokestack", "funnel", "muffler"),
}


def _kind(name):
    low = name.lower()
    return [k for k, words in KINDS.items() if any(w in low for w in words)]


def _obb(co):
    """Principal axes (rows, longest first) and extents along them."""
    c = co.mean(axis=0)
    X = co - c
    if len(X) > 6000:
        X = X[np.random.default_rng(0).choice(len(X), 6000, replace=False)]
    w, V = np.linalg.eigh(X.T @ X / max(1, len(X)))
    axes = V.T[::-1]
    proj = (co - c) @ axes.T
    ext = proj.max(axis=0) - proj.min(axis=0)
    order = np.argsort(-ext)
    return c, axes[order], ext[order], proj[:, order]


def _face_vectors(co, faces):
    """Doubled-area normals and centres per face (quads exact, triangles exact, n-gons from their first four corners)."""
    f = np.array([(t[0], t[1], t[2], t[3] if len(t) > 3 else t[0]) for t in faces if len(t) >= 3], dtype=np.int64)
    if not len(f):
        return np.zeros((0, 3)), np.zeros(0), np.zeros((0, 3))
    n = np.cross(co[f[:, 2]] - co[f[:, 0]], co[f[:, 3]] - co[f[:, 1]])
    a = np.linalg.norm(n, axis=1)
    ctr = co[f].mean(axis=1)
    return n / np.maximum(1e-20, a)[:, None], a * 0.5, ctr


def _box_share(nrm, areas, axes):
    """Share of the surface whose normal lies along one of the part's own axes: 1.0 for a plain box."""
    tot = areas.sum()
    if tot <= 0:
        return 0.0
    al = np.max(np.abs(nrm @ axes.T), axis=1) > 0.996
    return float(areas[al].sum() / tot)


def _profile_variation(proj):
    """How much a long part's thickness changes along its length (0 = a uniform pole) and how far it bends."""
    t = proj[:, 0]
    lo, hi = t.min(), t.max()
    if hi - lo <= 0:
        return 0.0, 0.0
    edges = np.linspace(lo, hi, 9)
    rad, cen = [], []
    for i in range(8):
        m = (t >= edges[i]) & (t <= edges[i + 1])
        if m.sum() < 3:
            continue
        yz = proj[m][:, 1:]
        cc = (yz.max(axis=0) + yz.min(axis=0)) / 2
        rad.append(float(np.max(np.linalg.norm(yz - cc, axis=1))))
        cen.append(cc)
    if len(rad) < 3:
        return 0.0, 0.0
    rad = np.array(rad)
    cen = np.array(cen)
    var = float((rad.max() - rad.min()) / max(1e-9, rad.max()))
    bend = float(np.max(np.linalg.norm(cen - cen.mean(axis=0), axis=1)) / max(1e-9, hi - lo))
    return var, bend


@tool("part_read_check")
def part_read_check(a):
    """Does each part read as what it is? Measured per part, from its own axes and from seven views."""
    from mathutils.bvhtree import BVHTree
    from .tools_analysis import world_mesh, _islands
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    dg = bpy.context.evaluated_depsgraph_get()
    parts = []
    allv, allf, off = [], [], 0
    for o in objs[:80]:
        co, faces = world_mesh(o, dg)
        if not faces or len(co) < 4:
            continue
        parts.append({"name": o.name, "co": co, "faces": faces, "start": off})
        allv.append(co)
        allf.extend(tuple(i + off for i in f) for f in faces)
        off += len(co)
    if not parts:
        raise ToolError("NO_FACES", "Nothing with faces to check")
    V = np.concatenate(allv)
    lo, hi = V.min(axis=0), V.max(axis=0)
    D = float(np.linalg.norm(hi - lo))
    length = float(max(hi[0] - lo[0], hi[1] - lo[1]))
    bvh = BVHTree.FromPolygons([tuple(v) for v in V.tolist()], allf, epsilon=0.0)
    views = [Vector(v).normalized() for v in ((1, 0, 0.15), (-1, 0, 0.15), (0, 1, 0.15), (0, -1, 0.15),
                                              (1, -1, 0.8), (-1, 1, 0.8), (0.2, -0.3, 1))]
    rng = np.random.default_rng(1)
    issues, add = _issues()
    rows = []
    for p in parts:
        co, faces = p["co"], p["faces"]
        c, axes, ext, proj = _obb(co)
        kinds = _kind(p["name"])
        low = p["name"].lower()
        size = float(ext[0])
        rel = size / max(1e-9, D)
        nrm, areas, ctrs = _face_vectors(co, faces)
        box = _box_share(nrm, areas, axes)
        seen = None
        if areas.sum() > 0 and rel >= 0.02:
            # per view: how much of what this part shows towards the camera is not covered by something else
            best = 0.0
            for v in views:
                vv = np.array(v)
                w = areas * np.clip(nrm @ vv, 0, None)
                if w.sum() <= 0:
                    continue
                pick = rng.choice(len(areas), size=60, replace=True, p=w / w.sum())
                vis = sum(1 for i in pick if bvh.ray_cast(Vector(ctrs[i]) + v * (1e-4 * D), v, 4 * D)[0] is None)
                best = max(best, vis / 60)
                if best >= 0.9:
                    break
            seen = best
        row = {"part": p["name"], "kinds": kinds, "extents": [rnd(x, 4) for x in ext], "box_share": round(float(box), 2),
               "visible_share": None if seen is None else round(seen, 2)}
        rows.append(row)
        nm = [p["name"]]
        thin_ok = any(w in low for w in THIN_OK)
        flat_ok = any(w in low for w in FLAT_OK)
        if seen is not None and seen < 0.3 and (kinds or rel >= 0.15) and not any(w in low for w in HIDDEN_OK):
            add("medium" if kinds else "low", "%s is mostly hidden: at best %d%% of it shows from any side" % (p["name"], round(100 * seen)), nm,
                "Move it out or make the part covering it smaller (wheels sit in arches cut into the body: cut_details).",
                "A part nobody can see adds nothing; a part half-buried reads as a mistake.", visible_share=round(seen, 2))
        stick = ext[0] / max(1e-9, ext[1]) > 12 and ext[1] < 0.03 * D
        if "stack" in kinds and box > 0.6:
            add("medium", "%s is a square block: an exhaust stack or chimney is a pipe" % p["name"], nm,
                "A round pipe (create_primitive cylinder, or curve_create with a bevel) with a cap or flare at the top, a bend near the base and a bracket to the body.",
                "A block on the roof reads as a mistake; a pipe with a cap reads as an exhaust.", box_share=round(float(box), 2))
        elif "stack" in kinds and ext[0] / max(1e-9, ext[1]) > 4:
            var, bend = _profile_variation(proj)
            row["profile_variation"], row["bend"] = round(var, 2), round(bend, 3)
            if var < 0.12 and bend < 0.02:
                add("medium", "%s is a plain pole: an exhaust stack or chimney needs a cap, a flare or a bend and a mount" % p["name"], nm,
                    "shape_along_axis profile=flare at the top (or a separate cap), a bend near the base, and a bracket where it meets the body.",
                    "A uniform cylinder reads as a stick someone left there, not as a pipe that does a job.")
        elif stick and not thin_ok and not kinds and rel >= 0.1:
            add("low", "%s reads as a thin stick (%.0f to 1)" % (p["name"], ext[0] / max(1e-9, ext[1])), nm,
                "Thicken it, or give it ends (caps, joints, a mount) so it reads as a made part.", "Very thin parts vanish or look like stray lines at picture size.")
        if "lever" in kinds and box > 0.85:
            add("medium", "%s is a plain block: a lever or handle needs a shaped grip" % p["name"], nm,
                "create_handle, or create_profile_mesh with a rounded outline and shape_section round, then a stem joining it to the body.",
                "A box reads as a slab glued on; the hand-shaped outline is what says 'lever'.", box_share=round(box, 2))
        if "knob" in kinds and box > 0.85:
            add("medium", "%s is a block: knobs and dials are round" % p["name"], nm,
                "create_knob kind=knob or dial on the surface.", "A square knob reads as a button or a stray cube.")
        if not kinds and not flat_ok and rel >= 0.12 and box > 0.92 and ext[2] / max(1e-9, ext[1]) < 0.08:
            add("low", "%s is a flat slab" % p["name"], nm, "Give it thickness, a bevel and a shaped outline (create_profile_mesh), or name it for what it is if a flat panel is right.",
                "Flat untreated boxes read as placeholders.")
        p.update(c=c, axes=axes, ext=ext, kinds=kinds, seen=seen)
    # relations: hinges against what they join, wheels against the body
    pts = {p["name"]: p["co"][::max(1, len(p["co"]) // 400)] for p in parts}
    for p in parts:
        if "hinge" in p["kinds"]:
            near = []
            for q in parts:
                if q is p or "hinge" in q["kinds"] or q["ext"][0] / max(1e-9, q["ext"][1]) < 3:
                    continue        # only arms and rods: the thickness of a shade or a base says nothing about a joint
                d = np.min(np.linalg.norm(pts[q["name"]][:, None, :] - pts[p["name"]][None, :, :], axis=2))
                if d < 0.02 * D:
                    near.append(q)
            if near:
                arm = max(float(q["ext"][1]) for q in near)
                if p["ext"][0] < 1.4 * arm:
                    add("medium", "%s is too small for what it joins (%.3f m across against %.3f m thick parts)" % (p["name"], p["ext"][0], arm),
                        [p["name"]] + [q["name"] for q in near][:3],
                        "Make the joint about 1.5-2x the thickness of the parts it joins, with a visible pin or bolt head on each side.",
                        "Joints carry the load; when they are thinner than the arms the mechanism stops reading as one.")
        if "wheel" in p["kinds"] and length > 0:
            isl = np.array(_islands(len(p["co"]), p["faces"]))
            groups = {}
            for f, r in zip(p["faces"], isl):
                groups.setdefault(r, set()).update(f)
            dias = []
            for vs in groups.values():
                g = p["co"][np.fromiter(vs, dtype=np.int64)]
                e = np.sort(g.max(axis=0) - g.min(axis=0))
                dias.append(float(e[-1]))
            dias = [x for x in dias if x >= 0.6 * max(dias)] if dias else []      # tyres, not the bolts and spokes
            if dias:
                dia = float(np.median(dias))
                p["wheel_ratio"] = dia / length
    small = [p for p in parts if p.get("wheel_ratio") is not None and p["wheel_ratio"] < 0.095]
    if small:
        ratio = float(np.median([p["wheel_ratio"] for p in small]))
        add("medium", "the wheels are small for the body: %.0f%% of its length (cars 12-20%%, trucks and toys larger)" % (100 * ratio),
            [p["name"] for p in small], "Scale the wheels up (or the body down) and cut arches so they sit half inside.",
            "Small wheels make a vehicle read as a box on castors.", ratio=round(ratio, 3))
    wheels = [p for p in parts if "wheel" in p["kinds"] and p.get("seen") is not None]
    if wheels:
        ws = float(np.mean([p["seen"] for p in wheels]))
        if ws < 0.6 and not any("mostly hidden" in i["problem"] and i["objects"][0] in [p["name"] for p in wheels] for i in issues):
            add("medium", "the wheels are half buried: on average %d%% of each wheel shows from its best side (real vehicles 65-80%%)" % round(100 * ws),
                [p["name"] for p in wheels], "Cut wheel arches into the body (cut_details) and lower the body less over the wheels, or move the wheels outward.",
                "Wheels tucked under the body make a vehicle read as a box sliding on the ground.", visible_share=round(ws, 2))
    return _finish(issues, parts=rows[:40], assembly_size=rnd(D, 4))
