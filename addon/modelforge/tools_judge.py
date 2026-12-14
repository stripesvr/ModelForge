"""0.13.0 craft checks: what experienced modellers look for, measured.

scale_check       real-world size by category, part sizes (grips, seats, tabletops), fasteners, door heads, stairs
thickness_check   wall thickness by ray casting: single-sided surfaces, paper-thin walls, uneven or cartoon-thick shells
stability_check   centre of mass over the footprint (with material densities), ground contact, legs that miss the floor
silhouette_read   the outline from eight sides and at thumbnail size: negative space, the best hero angle
palette_check     colour and value structure: competing hues, toy saturation, neighbouring parts that run together
delivery_check    what a buyer or a game engine trips over: scale, names, modifier order, shading, origins, units
shot_check        the camera and lights of the final picture: lens for the subject, angle, focus, tilt, colour, samples
anatomy_check     figures: mirror-perfect symmetry, tube limbs, hands and feet, balance, shoulders, eyes
craft_review      everything above plus the 0.9 audits, scored on one rubric with the fixes that matter most first

The numbers come from the 0.13.0 research (building codes, ISO hardware tables, moulding and sheet-metal design
guides, anthropometry, portfolio and lookdev practice) and are in realworld.py and the guide topic craft.
"""
import math
import os

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

from . import core
from . import realworld as rw
from .core import ToolError, rnd, tool
from .tools_audit import LUMA, _finish, _issues, _meshes, _obb, _to_srgb

TOY = ("toy", "miniature", "stylized", "stylised", "cartoon", "chibi", "lowpoly", "low poly", "figurine", "model kit", "doll")
GROUND_WORDS = ("ground", "floor", "backdrop", "terrain", "plane", "sweep", "stage")
FLAT_OK = GROUND_WORDS + ("leaf", "leaves", "label", "decal", "sticker", "hair", "card", "paper", "page", "grass", "petal",
                          "flag", "sign", "poster", "screen", "water", "shadow", "cloth", "sail", "curtain")
DENSITY = {"sheet_metal": 7.8, "cast_metal": 7.2, "glass": 2.5, "ceramic": 2.3, "wood_panel": 0.65, "plastic": 1.1,
           "rubber": 1.2, "fabric": 0.3, "leather": 0.9, "paper": 0.8, None: 1.0}


# ----------------------------------------------------------------------------------------------- shared helpers
def _world(o, dg):
    from .tools_analysis import world_mesh
    return world_mesh(o, dg)


def _tris(faces):
    out = []
    for f in faces:
        for i in range(1, len(f) - 1):
            out.append((f[0], f[i], f[i + 1]))
    return np.array(out, dtype=np.int64) if out else np.zeros((0, 3), dtype=np.int64)


def _face_islands(nv, faces):
    """Connected shell id of every face (faces that share vertices belong to one shell)."""
    if not faces:
        return np.zeros(0, dtype=np.int64)
    pairs = [(f[i], f[(i + 1) % len(f)]) for f in faces for i in range(len(f))]
    E = np.array(pairs, dtype=np.int64)
    lab = np.arange(nv)
    for _ in range(200):
        m = np.minimum(lab[E[:, 0]], lab[E[:, 1]])
        new = lab.copy()
        np.minimum.at(new, E[:, 0], m)
        np.minimum.at(new, E[:, 1], m)
        for _ in range(4):
            new = new[new]
        if np.array_equal(new, lab):
            break
        lab = new
    return lab[np.array([f[0] for f in faces], dtype=np.int64)]


def _subject_text(objs, given=None):
    """Words that say what the model is: the given category, subject facts, the request, collections, object names."""
    from .tools_eye import facts
    from .tools_craft import _reqs
    out = []
    if given:
        out.append(("category argument", given))
    f = facts()
    if f.get("name"):
        out.append(("subject_facts", f["name"]))
    req = _reqs().get("request")
    if req:
        out.append(("requirements", req))
    cols = []
    for o in objs:
        for c in o.users_collection:
            if c.name not in cols and c.name not in ("Collection", "Scene Collection") and not c.name.startswith("MF_"):
                cols.append(c.name)
    for c in cols[:4]:
        out.append(("collection", c))
    big = sorted(objs, key=lambda o: -max(o.dimensions))
    for o in big[:3]:
        out.append(("object name", o.name))
    return out


def _category(objs, given=None):
    for source, text in _subject_text(objs, given):
        k, dims, z = rw.category(text)
        if k:
            return k, dims, z, source, text
    return None, None, None, None, None


def _is_toy(objs, given=None):
    text = " ".join(t for _, t in _subject_text(objs, given)).lower()
    return any(w in text for w in TOY)


def _gather(objs, dg, limit=80):
    parts = []
    for o in objs[:limit]:
        co, faces = _world(o, dg)
        if len(co) and faces:
            parts.append((o, co, faces))
    return parts


def _ground_z(objs):
    """Top of a floor, ground or backdrop under the model, else 0."""
    names = {o.name for o in objs}
    best = None
    lo, hi = core.world_bbox(objs)
    for o in core.scene_objects():
        if o.type != "MESH" or o.name in names or not o.visible_get():
            continue
        low = o.name.lower()
        if not any(w in low for w in GROUND_WORDS):
            continue
        blo, bhi = core.world_bbox([o])
        if blo.x <= hi.x and bhi.x >= lo.x and blo.y <= hi.y and bhi.y >= lo.y and bhi.z <= lo.z + 0.05 * max(1e-6, hi.z - lo.z) + 0.01:
            best = bhi.z if best is None else max(best, bhi.z)
    return 0.0 if best is None else float(best)


def _hull2d(pts):
    """Convex hull (counter-clockwise) of 2D points, monotone chain."""
    pts = np.unique(np.round(np.asarray(pts, dtype=np.float64), 9), axis=0)
    if len(pts) < 3:
        return pts
    pts = pts[np.lexsort((pts[:, 1], pts[:, 0]))]

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(tuple(p))
    for p in pts[::-1]:
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(tuple(p))
    return np.array(lower[:-1] + upper[:-1])


def _poly_area(h):
    if len(h) < 3:
        return 0.0
    x, y = h[:, 0], h[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def _inside_margin(h, p):
    """Signed distance from p to the hull boundary: positive inside."""
    if len(h) < 3:
        return -float(np.min(np.linalg.norm(h - p, axis=1))) if len(h) else -1.0
    d = []
    inside = True
    n = len(h)
    for i in range(n):
        a, b = h[i], h[(i + 1) % n]
        e = b - a
        L = float(np.linalg.norm(e))
        if L < 1e-12:
            continue
        c = (e[0] * (p[1] - a[1]) - e[1] * (p[0] - a[0])) / L     # > 0: left of edge (inside for a CCW hull)
        if c < 0:
            inside = False
        t = float(np.clip(np.dot(p - a, e) / (L * L), 0, 1))
        d.append(float(np.linalg.norm(p - (a + t * e))))
    m = min(d) if d else 0.0
    return m if inside else -m


def _mass_centre(parts):
    """Centre of mass of the parts, each solid at its material's density (open shells count as 2 mm sheets)."""
    total, acc, used = 0.0, np.zeros(3), []
    for o, co, faces in parts:
        T = _tris(faces)
        if not len(T):
            continue
        a, b, c = co[T[:, 0]], co[T[:, 1]], co[T[:, 2]]
        vol6 = np.einsum("ij,ij->i", a, np.cross(b, c))
        V = vol6.sum() / 6.0
        fam = rw.material_family(o)
        rho = DENSITY.get(fam, 1.0)
        area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        if abs(V) > 1e-12 and abs(V) > 1e-4 * area.sum() * 0.002:
            cen = (vol6[:, None] * (a + b + c)).sum(axis=0) / (4.0 * vol6.sum())
            m = abs(V) * rho
        else:
            cen = (area[:, None] * (a + b + c) / 3.0).sum(axis=0) / max(1e-12, area.sum())
            m = area.sum() * 0.002 * rho
        total += m
        acc += m * cen
        used.append({"object": o.name, "material": fam, "mass_share": m})
    if total <= 0:
        return None, []
    for u in used:
        u["mass_share"] = round(u["mass_share"] / total, 3)
    return acc / total, used


def surface_points(parts, n=20000, seed=5):
    """Points spread evenly over the surfaces (area-weighted), so long faces with no inner vertices still count."""
    tri_pts, areas = [], []
    for o, co, faces in parts:
        T = _tris(faces)
        if not len(T):
            continue
        A, B, C = co[T[:, 0]], co[T[:, 1]], co[T[:, 2]]
        tri_pts.append((A, B, C))
        areas.append(0.5 * np.linalg.norm(np.cross(B - A, C - A), axis=1))
    if not areas:
        return np.zeros((0, 3))
    A = np.concatenate([t[0] for t in tri_pts])
    B = np.concatenate([t[1] for t in tri_pts])
    C = np.concatenate([t[2] for t in tri_pts])
    ar = np.concatenate(areas)
    if ar.sum() <= 0:
        return A
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(ar), size=n, p=ar / ar.sum())
    r1, r2 = rng.random(n), rng.random(n)
    s = np.sqrt(r1)
    return (1 - s)[:, None] * A[pick] + (s * (1 - r2))[:, None] * B[pick] + (s * r2)[:, None] * C[pick]


# ----------------------------------------------------------------------------------------------- scale_check
def _ext_verdict(v, rng):
    lo, hi = rng
    if lo <= v <= hi:
        return 1.0
    return v / hi if v > hi else lo / max(v, 1e-9)


UNIT_GUESSES = ((100.0, "centimetres (scale 0.01)"), (1000.0, "millimetres (scale 0.001)"), (0.01, "metres read as centimetres (scale 100)"),
                (39.37, "inches (scale 0.0254)"), (0.001, "a thousandth of the size (scale 1000)"), (10.0, "ten times too big (scale 0.1)"),
                (0.1, "ten times too small (scale 10)"))


@tool("scale_check")
def scale_check(a):
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    dg = bpy.context.evaluated_depsgraph_get()
    parts = _gather(objs, dg)
    if not parts:
        raise ToolError("NO_FACES", "Nothing with faces to check")
    V = np.concatenate([p[1] for p in parts])
    lo, hi = V.min(axis=0), V.max(axis=0)
    dims = hi - lo
    ext = sorted(dims.tolist(), reverse=True)
    issues, add = _issues()
    names = [o.name for o in objs]
    toy = _is_toy(objs, a.get("category"))
    cat, rng, zr, source, text = _category(objs, a.get("category"))
    out = {"dimensions": [rnd(x, 4) for x in dims.tolist()], "sorted_extents": [rnd(x, 4) for x in ext], "category": cat,
           "category_from": ("%s (%s)" % (source, text[:60])) if cat else None, "toy_or_stylised": toy}
    if cat and not toy:
        rows, worst = [], 1.0
        for i, label in enumerate(("longest", "middle", "shortest")):
            if rng[i] is None:
                continue
            f = _ext_verdict(ext[i], rng[i])
            worst = max(worst, f)
            rows.append({"extent": label, "value": rnd(ext[i], 4), "expected": list(rng[i]), "off_by": round(f, 2)})
        if zr is not None:
            f = _ext_verdict(float(dims[2]), zr)
            rows.append({"extent": "height (Z)", "value": rnd(float(dims[2]), 4), "expected": list(zr), "off_by": round(f, 2)})
            worst = max(worst, f)
        out["expected"] = rows
        if worst > 1.15:
            # a whole-model unit mistake shows as every extent off by the same factor
            mids = [((r["expected"][0] + r["expected"][1]) / 2) / max(r["value"], 1e-9) for r in rows]
            ratio = float(np.exp(np.mean(np.log(np.maximum(mids, 1e-9)))))
            hint = None
            for k, label in UNIT_GUESSES:
                if 0.6 < (1.0 / ratio) / k < 1.6:
                    hint = label
            bad = [r for r in rows if r["off_by"] > 1.15]
            what = ", ".join("%s %.3f m (expected %.3g-%.3g)" % (r["extent"], r["value"], r["expected"][0], r["expected"][1]) for r in bad[:3])
            sev = "high" if worst > 4 else "medium" if worst > 1.5 else "low"
            fix = ("Scale the whole model by about %.3g (set_transform on the parts or a parent, then apply_transforms)" % ratio
                   if worst > 1.5 else "Adjust the parts that are off; real %ss sit inside these ranges." % cat)
            if hint:
                fix += "; it looks built in %s." % hint
            add(sev, "a %s this size is not real: %s" % (cat, what), names, fix,
                "Wrong scale is the most common reason a model looks fake: lights, depth of field, textures and anything placed "
                "next to it all go wrong. A door 5%% too wide already reads as off.", scale_factor=round(ratio, 4))
    elif not cat:
        out["note"] = ("No category recognised from the names, request or subject_facts; pass category (chair, mug, car...) "
                       "to compare with real sizes.")
        if ext[0] > 1000 or ext[0] < 0.0005:
            add("high", "the model is %.4g m long: a unit mix-up" % ext[0], names,
                "Real objects are between a millimetre and a few hundred metres; scale it (set_transform, apply_transforms).",
                "A model off by 100x or 1000x breaks lighting, physics and every tool that measures.")
    sc = core.scene()
    us = sc.unit_settings
    if us.system != "METRIC" or abs(us.scale_length - 1.0) > 1e-6:
        add("medium", "scene units are %s with unit scale %.3g (metric, 1.0 expected)" % (us.system.lower(), us.scale_length), [],
            "data_set path=scene.unit_settings.system value=METRIC and scale_length 1.0.",
            "Engines and other apps read metres; a unit scale other than 1 makes every exported size wrong.")
    # parts found by name, judged only at real scale
    part_rows = []
    zmin = float(lo[2])
    if not toy:
        for o, co, faces in parts:
            words = rw.tokens(o.name)
            for word, measure, plo, phi, why in rw.PARTS:
                if word not in words:
                    continue
                if word == "door" and cat not in (None, "door") and not any(w in words for w in ("leaf", "panel")):
                    continue
                c, axes, e, proj = _obb(co)
                if measure == "cross_section":
                    v = float(e[2]) if e[2] > 1e-6 else float(e[1])
                elif measure == "thickness":
                    v = float(e[2])
                elif measure == "top_height":
                    if cat not in ("chair", "armchair", "sofa", "bench", "dining table"):
                        continue       # stools, bars and car seats sit at other heights
                    v = float(co[:, 2].max()) - zmin
                else:
                    v = float(e[0])
                ok = plo <= v <= phi
                part_rows.append({"object": o.name, "part": word, "measure": measure, "value": rnd(v, 4), "expected": [plo, phi], "ok": ok})
                if not ok:
                    f = _ext_verdict(v, (plo, phi))
                    add("medium" if f > 1.5 else "low", "%s %s is %.1f mm (real: %.0f-%.0f mm)" % (o.name, measure.replace("_", " "), v * 1000, plo * 1000, phi * 1000),
                        [o.name], "Resize it toward the range (edit_transform or set_transform), keeping the rest.", why)
                break
        # fasteners: compare heads with ISO sizes and with the model
        from .tools_analysis import _islands
        heads = []
        for o, co, faces in parts:
            words = rw.tokens(o.name)
            if not any(w in words for w in ("screw", "screws", "bolt", "bolts", "rivet", "rivets", "nut", "nuts", "fastener", "fasteners")):
                continue
            isl = np.array(_islands(len(co), faces))
            for r in list(np.unique(isl))[:40]:
                vid = np.unique(np.concatenate([np.array(faces[i]) for i in np.nonzero(isl == r)[0]]))
                if len(vid) < 4:
                    continue
                _, _, e, _ = _obb(co[vid])
                heads.append((o.name, float(e[1])))
        if heads:
            hd = np.array([h[1] for h in heads])
            med = float(np.median(hd))
            size, ratio = rw.nearest_fastener(med)
            part_rows.append({"part": "fastener heads", "count": len(heads), "median_head_mm": round(med * 1000, 2), "nearest_iso": size})
            if med > 0.06 * ext[0] and med > 0.012:
                add("medium", "fastener heads are %.0f mm across: %.0f%% of the whole model" % (med * 1000, 100 * med / ext[0]),
                    sorted({h[0] for h in heads}), "Use real sizes: M3 heads are 5.5 mm, M5 8.5 mm, M8 13 mm (add_fasteners size=auto).",
                    "Screws the size of coins make the whole object read as a toy.")
            elif med < 0.0015:
                add("low", "fastener heads are %.1f mm across: too small to see" % (med * 1000), sorted({h[0] for h in heads}),
                    "Use M2.5-M4 for small devices (heads 4.5-7 mm), or leave them out.", "Details below a pixel cost geometry and add nothing.")
        # doors and windows: head heights line up
        for word in ("door", "window"):
            tops = [(o.name, float(co[:, 2].max())) for o, co, f in parts if word in rw.tokens(o.name) and len(rw.tokens(o.name)) <= 3
                    and not any(w in rw.tokens(o.name) for w in ("handle", "knob", "hinge", "frame", "glass", "sill"))]
            if len(tops) >= 2:
                zs = np.array([t[1] for t in tops])
                if zs.max() - zs.min() > 0.05:
                    add("low", "%s heads are at different heights (%.2f-%.2f m)" % (word, zs.min(), zs.max()), [t[0] for t in tops],
                        "Line the tops up (usually 2.0-2.1 m) unless the design breaks the line on purpose.",
                        "Architects align door and window heads for the lintels; a ragged line reads as careless.")
        # stairs
        stair = [(o, co, f) for o, co, f in parts if any(w in rw.tokens(o.name) for w in ("stair", "stairs", "step", "steps", "staircase"))]
        if stair:
            st = _stairs(stair)
            if st:
                part_rows.append(dict(st, part="stairs"))
                r0, r1 = rw.STAIRS["riser"]
                t0, t1 = rw.STAIRS["tread"]
                sn = [s[0].name for s in stair]
                if not r0 <= st["riser"] <= r1:
                    add("medium", "stair risers are %.0f mm (comfortable 150-197 mm)" % (st["riser"] * 1000), sn,
                        "Recut the steps to 160-180 mm rise.", "Building codes cap risers at 196 mm; steeper or shallower steps look wrong at once.")
                if st.get("tread") and not t0 <= st["tread"] <= t1:
                    add("medium", "stair treads are %.0f mm deep (comfortable 250-330 mm)" % (st["tread"] * 1000), sn,
                        "Make each tread 270-300 mm deep.", "A foot needs at least 254 mm of tread.")
                if st["riser_variation"] > rw.STAIRS["riser_variation"]:
                    add("low", "stair risers vary by %.0f mm" % (st["riser_variation"] * 1000), sn,
                        "Make every riser the same height (within 10 mm).", "Uneven steps are what people trip on; codes allow 9.5 mm.")
    out["parts"] = part_rows
    return _finish(issues, **out)


def _stairs(stair):
    zs, ws, cs = [], [], []
    for o, co, faces in stair:
        T = _tris(faces)
        if not len(T):
            continue
        a, b, c = co[T[:, 0]], co[T[:, 1]], co[T[:, 2]]
        n = np.cross(b - a, c - a)
        area = 0.5 * np.linalg.norm(n, axis=1)
        nz = n[:, 2] / np.maximum(1e-12, 2 * area)
        up = (nz > 0.95) & (area > 0)
        zs.append(((a + b + c) / 3)[up][:, 2])
        cs.append(((a + b + c) / 3)[up][:, :2])
        ws.append(area[up])
    if not zs:
        return None
    z, w, cxy = np.concatenate(zs), np.concatenate(ws), np.concatenate(cs)
    if len(z) < 3:
        return None
    key = np.round(z / 0.005).astype(np.int64)
    levels = []
    for k in np.unique(key):
        m = key == k
        if w[m].sum() > 0.02 * w.sum() / max(1, len(np.unique(key))):
            levels.append((float(np.average(z[m], weights=w[m])), np.average(cxy[m], axis=0, weights=w[m]), m))
    levels.sort(key=lambda t: t[0])
    if len(levels) < 3:
        return None
    risers = np.diff([l[0] for l in levels])
    risers = risers[risers > 0.05]
    if len(risers) < 2:
        return None
    d = levels[-1][1] - levels[0][1]
    run = float(np.linalg.norm(d))
    tread = run / max(1, len(levels) - 1) if run > 1e-6 else None
    return {"steps": len(levels), "riser": round(float(np.median(risers)), 4), "riser_variation": round(float(np.ptp(risers)), 4),
            "tread": round(tread, 4) if tread else None,
            "two_risers_plus_tread": round(2 * float(np.median(risers)) + tread, 3) if tread else None}


# ----------------------------------------------------------------------------------------------- thickness_check
@tool("thickness_check")
def thickness_check(a):
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    dg = bpy.context.evaluated_depsgraph_get()
    parts = _gather(objs, dg)
    if not parts:
        raise ToolError("NO_FACES", "Nothing with faces to check")
    V = np.concatenate([p[1] for p in parts])
    diag = float(np.linalg.norm(V.max(axis=0) - V.min(axis=0)))
    real = bool(a.get("real_scale", True)) and not _is_toy(objs, a.get("category"))
    n_samples = a["samples"]
    rng = np.random.default_rng(3)
    allf, off, allv = [], 0, []
    for o, co, faces in parts:
        allv.append(co)
        allf += [tuple(int(i) + off for i in f) for f in faces]
        off += len(co)
    whole = BVHTree.FromPolygons([tuple(v) for v in np.concatenate(allv).tolist()], allf, epsilon=0.0) if len(parts) > 1 else None
    issues, add = _issues()
    rows = []
    for o, co, faces in parts:
        T = _tris(faces)
        if not len(T):
            continue
        A, B, C = co[T[:, 0]], co[T[:, 1]], co[T[:, 2]]
        nrm = np.cross(B - A, C - A)
        area = 0.5 * np.linalg.norm(nrm, axis=1)
        ok = area > 1e-14
        if not ok.any():
            continue
        nrm[ok] /= (2 * area[ok])[:, None]
        p = area / area.sum()
        pick = rng.choice(len(T), size=min(n_samples, len(T) * 3), p=p)
        # a random point inside each picked triangle
        r1, r2 = rng.random(len(pick)), rng.random(len(pick))
        s = np.sqrt(r1)
        pts = (1 - s)[:, None] * A[pick] + (s * (1 - r2))[:, None] * B[pick] + (s * r2)[:, None] * C[pick]
        dirs = -nrm[pick]
        flist = [tuple(int(i) for i in f) for f in faces]
        bvh = BVHTree.FromPolygons([tuple(v) for v in co.tolist()], flist, epsilon=0.0)
        isl = _face_islands(len(co), flist)
        tri_face = np.repeat(np.arange(len(flist)), [max(0, len(f) - 2) for f in flist])
        src = isl[tri_face[pick]]
        size = float(np.linalg.norm(co.max(axis=0) - co.min(axis=0)))
        eps = max(1e-6, size * 1e-5)
        dist, open_n, front_hits = [], 0, 0
        for q, dvec, own in zip(pts.tolist(), dirs.tolist(), src.tolist()):
            dv = Vector(dvec)
            # wall thickness is measured inside one shell: a ray that meets another shell of the same object first
            # (a backing plate behind a frame, a lens in a bezel) passes through it
            origin, gone, other, hit = Vector(q) + dv * eps, 0.0, False, None
            for _ in range(6):
                h = bvh.ray_cast(origin, dv, size * 2)
                if h[0] is None:
                    break
                if isl[h[2]] == own:
                    hit = h
                    break
                other = True
                gone += h[3] + eps
                origin = h[0] + dv * eps
            if hit is None:
                # parts mounted flush often leave out the face that touches: what is behind it is another part
                if not other and (whole is None or whole.ray_cast(Vector(q) + dv * eps, dv, diag)[0] is None):
                    open_n += 1
                continue
            if hit[1].dot(dv) < 0:
                front_hits += 1      # an inner surface facing back: a part inside a part
            dist.append(gone + hit[3] + eps)
        nfam = rw.material_family(o)
        _, _, e, _ = _obb(co)
        row = {"object": o.name, "material": nfam, "samples": len(pts), "open_share": round(open_n / max(1, len(pts)), 3)}
        if dist:
            d = np.array(dist)
            row.update({"thin_p10": rnd(float(np.percentile(d, 10)), 5), "median": rnd(float(np.median(d)), 5),
                        "thick_p90": rnd(float(np.percentile(d, 90)), 5)})
            row["shell"] = bool(np.median(d) < 0.25 * float(e[2]))
        rows.append(row)
        low = o.name.lower()
        flat_ok = any(w in low for w in FLAT_OK)
        if row["open_share"] > 0.3 and not flat_ok:
            want = rw.WALLS.get(nfam, (0, 0.002))[1] if real else max(1e-4, 0.004 * size)
            add("medium", "%s is a single-sided surface: %d%% of it has no back" % (o.name, round(100 * row["open_share"])), [o.name],
                "modifier_add type=SOLIDIFY on %s with thickness about %.4g m (real %s)." % (o.name, want, nfam or "parts"),
                "Paper-thin surfaces show as missing walls from behind, render black at grazing angles and cannot be printed or baked.")
            continue
        if not dist:
            continue
        thin = float(np.percentile(dist, 10))
        if real and nfam and nfam in rw.WALLS:
            mn, tlo, thi, mx = rw.WALLS[nfam]
            if thin < mn and not flat_ok:
                add("medium", "%s is %.2f mm thick in places: thinner than any real %s part (%.1f mm minimum)" % (o.name, thin * 1000, nfam.replace("_", " "), mn * 1000),
                    [o.name], "Thicken it (modifier_add SOLIDIFY, or move the inner surface): %s walls are usually %.1f-%.1f mm." % (nfam.replace("_", " "), tlo * 1000, thi * 1000),
                    "Walls thinner than the material allows look like paper at a close-up and break in a print.")
            elif row.get("shell") and float(np.median(dist)) > mx * 1.5 and nfam not in ("rubber", "wood_panel"):
                add("low", "%s has %.1f mm walls: cartoon-thick for %s (usually %.1f-%.1f mm)" % (o.name, np.median(dist) * 1000, nfam.replace("_", " "), tlo * 1000, thi * 1000),
                    [o.name], "Thin the walls toward the real range, unless the style is chunky on purpose.",
                    "Over-thick rims and walls are what make a model read as a toy.")
        elif not real and thin < 0.0008 * diag and not flat_ok:
            add("low", "%s is very thin in places (%.2f%% of the model's size)" % (o.name, 100 * thin / diag), [o.name],
                "Give it some thickness (modifier_add SOLIDIFY).", "Very thin parts flicker and vanish at a distance.")
        if row.get("shell") and nfam in ("plastic", "cast_metal", "ceramic") and len(dist) > 30:
            r = float(np.percentile(dist, 90)) / max(1e-9, float(np.percentile(dist, 10)))
            row["wall_ratio"] = round(r, 2)
            if r > 2.5:
                add("low", "%s walls vary %.1fx in thickness" % (o.name, r), [o.name],
                    "Keep shell walls even (within 25%%; up to 2x at transitions).", "Moulded and cast parts have even walls; uneven ones warp and sink.")
        if front_hits > 0.25 * len(pts):
            add("low", "%s has surfaces inside it (%d%% of inward rays hit a face turned the wrong way)" % (o.name, round(100 * front_hits / len(pts))), [o.name],
                "Remove hidden inner faces or overlapping shells (edit_delete, or voxel_remesh for a sculpt).",
                "Hidden inner faces waste polygons and cause shading and baking errors.")
    return _finish(issues, objects=rows, real_scale=real)


# ----------------------------------------------------------------------------------------------- stability_check
@tool("stability_check")
def stability_check(a):
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    dg = bpy.context.evaluated_depsgraph_get()
    parts = _gather(objs, dg)
    if not parts:
        raise ToolError("NO_FACES", "Nothing with faces to check")
    V = np.concatenate([p[1] for p in parts])
    zmin, zmax = float(V[:, 2].min()), float(V[:, 2].max())
    H = max(1e-6, zmax - zmin)
    ground = a.get("ground_z")
    ground = _ground_z(objs) if ground is None else float(ground)
    issues, add = _issues()
    names = [o.name for o in objs]
    com, masses = _mass_centre(parts)
    out = {"ground_z": rnd(ground, 4), "lowest_z": rnd(zmin, 4), "height": rnd(H, 4),
           "centre_of_mass": [rnd(x, 4) for x in com.tolist()] if com is not None else None, "mass_shares": masses[:12]}
    gap = zmin - ground
    tol = max(0.001, 0.002 * H)
    if gap > 0.05 * H + 0.01:
        out["resting"] = False
        out["note"] = "The model is held %.3f m above the ground, so it is treated as hanging or flying; stability not judged." % gap
        return _finish(issues, **out)
    out["resting"] = True
    if gap > tol:
        add("medium", "the model floats %.1f mm above the ground" % (gap * 1000), names,
            "Move it down by %.4f m (set_transform), or snap the lowest point to the ground." % gap,
            "Without contact there is no contact shadow, and the eye reads the object as pasted in.")
    elif gap < -max(0.002, 0.004 * H):
        add("low", "the model sinks %.1f mm into the ground" % (-gap * 1000), names, "Raise it by %.4f m." % -gap,
            "Rigid objects rest on the floor; only soft ones (cushions, sacks) sink in.")
    base_tol = max(0.003, 0.012 * H)      # rounded feet and soft pads: what they stand on, not the single lowest ring
    feet = V[V[:, 2] < zmin + base_tol][:, :2]
    hull = _hull2d(feet)
    area = _poly_area(hull)
    out["footprint_area"] = rnd(area, 5)
    if com is not None:
        m = _inside_margin(hull, com[:2]) if len(hull) else -1.0
        span = math.sqrt(max(area, 1e-12))
        out["margin"] = rnd(m, 4)
        out["margin_share"] = round(m / span, 3) if span > 1e-6 else None
        hgt = max(1e-6, float(com[2]) - zmin)
        tip = math.degrees(math.atan2(max(m, 0.0), hgt)) if m > 0 else 0.0
        out["tip_angle_deg"] = round(tip, 1)
        if area < 1e-8 and H > 0.3 * float(np.ptp(V[:, 0]) + np.ptp(V[:, 1])):
            add("low", "the model stands on a point or a line", names, "Give it a base or feet, unless it is meant to roll.",
                "A standing object needs a footprint to look like it would stay up.")
        elif m < 0:
            lo2, hi2 = V[:, :2].min(axis=0), V[:, :2].max(axis=0)
            far = not (lo2[0] <= com[0] <= hi2[0] and lo2[1] <= com[1] <= hi2[1])
            add("high" if far else "medium", "the model would tip over: its centre of mass is %.0f mm outside what it stands on" % (-m * 1000), names,
                "Widen or move the base under the heavy part, add a foot or a counterweight, or lean the top back over the base.",
                "People judge balance at a glance; an object that could not stand looks wrong even when they cannot say why.")
        elif out["margin_share"] is not None and out["margin_share"] < 0.12 and H > span:
            add("low", "the model is tippy (tips at %.0f degrees)" % tip, names,
                "Widen the base or lower the heavy parts; furniture should take a 15 degree tilt.",
                "A narrow base under a tall, heavy top reads as unstable.")
    # legs, wheels and feet that miss the floor
    if gap <= tol:
        for o, co, faces in parts:
            words = rw.tokens(o.name)
            if any(w in words for w in ("leg", "legs", "foot", "feet", "wheel", "caster", "castor", "tyre", "tire")):
                lz = float(co[:, 2].min())
                if lz - ground > max(0.003, 0.01 * H) and lz < zmin + 0.25 * H:
                    add("medium", "%s stops %.0f mm above the floor" % (o.name, (lz - ground) * 1000), [o.name],
                        "Extend or move it down to the ground (set_transform or edit_transform).",
                        "A leg that misses the floor makes the piece wobble; all supports should touch.")
    return _finish(issues, **out)


# ----------------------------------------------------------------------------------------------- silhouette_read
BOXY = ("fridge", "refrigerator", "washing machine", "dishwasher", "microwave", "book", "smartphone", "phone", "laptop", "monitor",
        "television", "tv", "shipping container", "pallet", "plate", "door", "wardrobe", "bookshelf", "bookcase", "toaster",
        "kitchen counter", "countertop", "can", "soda can", "bottle", "wine bottle", "barrel", "drum", "mug", "cup", "bowl", "tyre", "tire")


def _view_dir(az_deg, el_deg):
    az, el = math.radians(az_deg), math.radians(el_deg)
    d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))).normalized()
    if abs(d.z) > 0.999:
        right = Vector((1, 0, 0))
    else:
        right = Vector((0, 0, 1)).cross(d).normalized()
    return right, d.cross(right).normalized(), d


def render_mask(objs, pts, az_deg, el_deg, res, path, mode="silhouette", margin=1.08):
    """Orthographic render of the objects from a direction; returns the RGBA array and the matrix used."""
    from . import tools_eye as eye
    right, up, d = _view_dir(az_deg, el_deg)
    P = np.asarray(pts)
    R, U, D = np.array(right), np.array(up), np.array(d)
    us, vs, ws = P @ R, P @ U, P @ D
    c = R * (us.min() + us.max()) / 2 + U * (vs.min() + vs.max()) / 2 + D * (ws.min() + ws.max()) / 2
    w, h = max(1e-4, np.ptp(us)) * margin, max(1e-4, np.ptp(vs)) * margin
    long_side = max(w, h)
    rx, ry = max(16, int(round(res * w / long_side))), max(16, int(round(res * h / long_side)))
    dist = float(np.ptp(ws)) + long_side + 1.0
    m = eye.basis_matrix(right, up, d, Vector(c.tolist()) + d * dist)
    eye.render_to_file(path, m, long_side, (rx, ry), mode, "auto", objs, True, clip_end=dist * 3 + 10)
    return eye.read_png(path), m


def _mask_metrics(M):
    from .tools_eye import label_regions
    A = int(M.sum())
    if A < 20:
        return None
    pad = np.pad(M, 1)
    inner = pad[1:-1, 1:-1] & pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:]
    edge = M & ~inner
    ys, xs = np.nonzero(edge)
    pts = np.stack([xs, ys], axis=1).astype(np.float64)
    hull = _hull2d(pts)
    hull_area = _poly_area(hull) + 0.5 * len(hull)
    solidity = min(1.0, A / max(1.0, hull_area))
    perim = float(len(xs)) * 0.95
    complexity = perim / (2 * math.sqrt(math.pi * A))
    holes = [r for r in label_regions(~M) if not r["border"] and r["area"] > 0.002 * A]
    regions = [r for r in label_regions(M) if r["area"] > 0.001 * A]
    # thumbnail: the outline at 24 px on its long side, scaled back up
    h, w = M.shape
    k = max(1, int(math.ceil(max(h, w) / 24.0)))
    hh, ww = h // k * k, w // k * k
    small = M[:hh, :ww].reshape(hh // k, k, ww // k, k).mean(axis=(1, 3)) > 0.5
    big = np.kron(small, np.ones((k, k), dtype=bool))
    Mc = M[:hh, :ww]
    union = (big | Mc).sum()
    thumb_iou = float((big & Mc).sum() / union) if union else 0.0
    interest = 0.45 * min(1.0, (1 - solidity) / 0.4) + 0.35 * min(1.0, max(0.0, complexity - 1.1) / 1.4) + 0.2 * min(1.0, len(holes) / 2.0)
    return {"area_px": A, "solidity": round(solidity, 3), "complexity": round(complexity, 2), "holes": len(holes),
            "pieces": len(regions), "thumbnail_iou": round(thumb_iou, 3), "interest": round(interest, 3)}


@tool("silhouette_read")
def silhouette_read(a):
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to read")
    dg = bpy.context.evaluated_depsgraph_get()
    parts = _gather(objs, dg)
    if not parts:
        raise ToolError("NO_FACES", "Nothing with faces to read")
    V = np.concatenate([p[1] for p in parts])
    if len(V) > 20000:
        V = V[np.random.default_rng(0).choice(len(V), 20000, replace=False)]
    res = a["resolution"]
    tmp = os.path.join(core.out_dir(), "_sil_read.png")
    views = []
    try:
        for az in range(0, 360, 45):
            arr, _ = render_mask(objs, V, az, a["elevation_deg"], res, tmp)
            m = _mask_metrics(arr[..., 3] > 0.5)
            if m:
                views.append(dict(m, azimuth_deg=az))
        arr, _ = render_mask(objs, V, 0, 89.9, res, tmp)
        top = _mask_metrics(arr[..., 3] > 0.5)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    if not views:
        raise ToolError("RENDER_FAILED", "The silhouettes came out empty")
    issues, add = _issues()
    names = [o.name for o in objs]
    best = max(views, key=lambda v: v["interest"])
    worst = min(views, key=lambda v: v["interest"])
    cat = _category(objs, a.get("category"))[0]
    out = {"views": views, "top": top, "best_view": {"azimuth_deg": best["azimuth_deg"], "interest": best["interest"]},
           "flattest_view": {"azimuth_deg": worst["azimuth_deg"], "interest": worst["interest"]},
           "score": None, "category": cat}
    side = [v for v in views]
    if all(v["solidity"] > 0.92 for v in side) and best["interest"] < 0.12 and cat not in BOXY:
        add("low", "the outline is a plain blob from every side (solidity %.2f-%.2f, nothing sticks out, no gaps)" %
            (min(v["solidity"] for v in side), max(v["solidity"] for v in side)), names,
            "Break the outline: a part that sticks out (handle, spout, fin, ear), a gap or a waist, a change of width along the length.",
            "Good designs read from their shadow alone; a blob outline says nothing about what the object is.")
    lost = [v for v in side if v["thumbnail_iou"] < 0.72]
    if len(lost) >= 4:
        add("low", "at thumbnail size the outline falls apart (it keeps only %d%% of its shape)" % round(100 * min(v["thumbnail_iou"] for v in lost)), names,
            "Thicken the thin parts that define it, or group small parts into bigger masses.",
            "Galleries, games and stores show models small first; the big shapes have to carry it.")
    oblique = [v for v in views if v["azimuth_deg"] % 90 == 45]
    hero = max(oblique, key=lambda v: v["interest"]) if oblique else best
    out["hero_view"] = {"azimuth_deg": hero["azimuth_deg"], "interest": hero["interest"]}
    if best["interest"] - worst["interest"] > 0.1:
        out["hero_hint"] = ("Of the three-quarter views the outline reads best from azimuth %d (studio_shot azimuth_deg=%d); the "
                            "flattest side is %d. Put the hero camera where the shape says most." % (hero["azimuth_deg"], hero["azimuth_deg"], worst["azimuth_deg"]))
    out["score"] = int(round(100 * min(1.0, 0.35 + best["interest"] * 1.6)))
    return _finish(issues, **out)


# ----------------------------------------------------------------------------------------------- palette_check
def _hsv(rgb):
    mx, mn = rgb.max(axis=1), rgb.min(axis=1)
    d = mx - mn
    s = np.where(mx > 1e-6, d / np.maximum(mx, 1e-6), 0)
    r, g, b = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    h = np.zeros(len(rgb))
    nz = d > 1e-6
    rm = nz & (mx == r)
    gm = nz & (mx == g) & ~rm
    bm = nz & ~rm & ~gm
    h[rm] = ((g - b)[rm] / d[rm]) % 6
    h[gm] = (b - r)[gm] / d[gm] + 2
    h[bm] = (r - g)[bm] / d[bm] + 4
    return h * 60.0, s, mx


def _mat_props(o):
    from .tools_audit import _bsdf, _inp
    out = []
    for s in o.material_slots:
        m = s.material
        b = _bsdf(m)
        if not b:
            continue
        col = _inp(b, "Base Color")
        rough = _inp(b, "Roughness")
        c = _to_srgb(list(col.default_value)[:3]) if col and not col.is_linked else None
        if c is None and m.get("mf_color"):
            try:
                c = np.array(list(m["mf_color"])[:3])
            except Exception:  # noqa: BLE001
                c = None
        if c is None:
            c = np.array(list(m.diffuse_color)[:3])
            c = _to_srgb(c)
        rv = rough.default_value if rough and not rough.is_linked else None
        out.append({"material": m.name, "color": np.asarray(c, dtype=np.float64), "roughness": rv,
                    "metallic": _inp(b, "Metallic").default_value if _inp(b, "Metallic") else 0.0})
    return out


@tool("palette_check")
def palette_check(a):
    from . import tools_eye as eye
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    tmp = os.path.join(core.out_dir(), "_palette.png")
    try:
        dg = bpy.context.evaluated_depsgraph_get()
        V = np.concatenate([p[1] for p in _gather(objs, dg)])
        arr, _ = render_mask(objs, V[:: max(1, len(V) // 20000)], 35, 25, a["resolution"], tmp, mode="albedo")
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    m = arr[..., 3] > 0.5
    px = arr[..., :3][m].astype(np.float64)
    if len(px) < 50:
        raise ToolError("RENDER_FAILED", "Too little of the model in the colour render")
    lum = px @ LUMA
    h, s, v = _hsv(px)
    issues, add = _issues()
    names = [o.name for o in objs]
    nmat = len({sl.material.name for o in objs for sl in o.material_slots if sl.material})
    spread = float(np.percentile(lum, 95) - np.percentile(lum, 5))
    chroma = (s > 0.2) & (v > 0.15)
    hist = np.zeros(24)
    if chroma.any():
        np.add.at(hist, (h[chroma] / 15.0).astype(int) % 24, 1)
    hist = hist / max(1, len(px))
    # hue families: runs of neighbouring bins holding colour
    fams = []
    on = hist > 0.01
    if on.any():
        start = int(np.argmin(on)) if not on.all() else 0
        cur = 0.0
        for k in range(24):
            i = (start + k) % 24
            if on[i]:
                cur += hist[i]
            elif cur:
                fams.append(cur)
                cur = 0.0
        if cur:
            fams.append(cur)
    fams = sorted([f for f in fams if f > 0.03], reverse=True)
    pure = float(((s > 0.85) & (v > 0.7)).mean())
    out = {"value_spread": round(spread, 3), "hue_families": [round(f, 3) for f in fams], "neutral_share": round(1 - float(chroma.mean()), 3),
           "saturated_share": round(pure, 3), "materials": nmat}
    q, qn = np.unique(np.round(px / 0.06).astype(np.int32), axis=0, return_counts=True)
    ncol = int((qn / len(px) > 0.03).sum())     # colours that cover real area (several materials of one wood count once)
    out["distinct_colours"] = ncol
    if nmat >= 2 and len(objs) >= 2 and ncol >= 2 and spread < 0.2:
        add("medium" if spread < 0.08 else "low", "all the parts are one tone (values span only %.2f of the range)" % spread, names,
            "Give the parts a light, a middle and a dark value (at least 0.4 apart), e.g. a darker base or trim.",
            "Shape reads through value; parts of one value merge into a single mass in any light and in greyscale.")
    if len(fams) > 4:
        add("low", "%d competing hue families" % len(fams), names,
            "Pick one main colour, one secondary and one accent (about 60/30/10); make the rest neutral.",
            "Too many hues fight for attention and read as noise; real products use 2-3 colours plus neutrals.")
    elif len(fams) >= 2 and fams[1] > 0.35 * (fams[0] + fams[1]) and fams[1] > 0.25:
        add("low", "two colours split the model evenly (%d%% and %d%%)" % (round(100 * fams[0]), round(100 * fams[1])), names,
            "Let one colour lead and keep the other to a trim or an accent (under about 10-30%).",
            "An even split has no focus; a clear main colour with an accent reads as designed.")
    if pure > 0.3:
        add("low", "%d%% of the surface is a fully saturated colour" % round(100 * pure), names,
            "Pull saturation down (most real paints and plastics are below 0.85 saturation, most below 0.6), or keep pure colour to small accents.",
            "Pure, bright colours over big areas read as a toy or a placeholder.")
    # neighbouring parts that run together: same tone and the same shine
    props = {o.name: _mat_props(o) for o in objs}
    boxes = {o.name: core.world_bbox([o]) for o in objs}
    lo, hi = core.world_bbox(objs)
    tol = 0.01 * (hi - lo).length
    pairs = []
    ol = list(objs)[:40]
    for i in range(len(ol)):
        for j in range(i + 1, len(ol)):
            A, B = boxes[ol[i].name], boxes[ol[j].name]
            if any(A[0][k] > B[1][k] + tol or B[0][k] > A[1][k] + tol for k in range(3)):
                continue
            pa, pb = props.get(ol[i].name), props.get(ol[j].name)
            if not pa or not pb or pa[0]["material"] == pb[0]["material"]:
                continue
            ca, cb = pa[0]["color"], pb[0]["color"]
            dl = abs(float(ca @ LUMA) - float(cb @ LUMA))
            dc = float(np.linalg.norm(ca - cb))
            ra, rb = pa[0]["roughness"], pb[0]["roughness"]
            dr = abs(ra - rb) if ra is not None and rb is not None else 1.0
            if dl < 0.05 and dc < 0.08 and dr < 0.1 and abs(pa[0]["metallic"] - pb[0]["metallic"]) < 0.5:
                pairs.append((ol[i].name, ol[j].name))
    if pairs:
        add("low", "%d pairs of touching parts with different materials look the same (same tone and shine), e.g. %s and %s" % (len(pairs), pairs[0][0], pairs[0][1]),
            sorted({n for p in pairs[:4] for n in p}),
            "Separate them: one 15%% lighter or darker, or a clear change of roughness (matte against satin).",
            "Neighbouring materials are told apart by value and shine; when both match, the joint and the design disappear.")
    out["similar_neighbours"] = [list(p) for p in pairs[:8]]
    return _finish(issues, **out)


# ----------------------------------------------------------------------------------------------- delivery_check
GEOMETRY_MODS = ("BOOLEAN", "BEVEL", "MIRROR", "ARRAY", "SOLIDIFY", "SUBSURF", "MULTIRES", "TRIANGULATE", "WEIGHTED_NORMAL",
                 "DECIMATE", "REMESH", "SCREW", "SKIN", "WIREFRAME", "NODES", "SMOOTH", "DISPLACE", "SHRINKWRAP", "WELD")


def _smooth_by_angle(m):
    return m.type == "NODES" and m.node_group is not None and "smooth by angle" in m.node_group.name.lower()


def _flat_face_gradient(o, dg):
    """Share of the area of large flat faces whose shading normals lean away from the face (smooth-shading gradients)."""
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        if not len(me.polygons) or not hasattr(me, "corner_normals"):
            return 0.0, 0.0
        n = len(me.polygons)
        fn = np.empty(n * 3)
        me.polygons.foreach_get("normal", fn)
        fn = fn.reshape(-1, 3)
        ar = np.empty(n)
        me.polygons.foreach_get("area", ar)
        sm = np.empty(n, dtype=bool)
        me.polygons.foreach_get("use_smooth", sm)
        st = np.empty(n, dtype=np.int64)
        me.polygons.foreach_get("loop_start", st)
        tot = np.empty(n, dtype=np.int64)
        me.polygons.foreach_get("loop_total", tot)
        cn = np.empty(len(me.loops) * 3)
        me.corner_normals.foreach_get("vector", cn)
        cn = cn.reshape(-1, 3)
        face_of = np.repeat(np.arange(n), tot)
        dots = np.einsum("ij,ij->i", cn, fn[face_of])
        worst = np.full(n, 1.0)
        np.minimum.at(worst, face_of, dots)
        big = ar > np.percentile(ar, 70) if n > 10 else ar > 0
        # faces on a curved surface (a cove, a cylinder) have gently angled neighbours of similar size: smooth
        # shading is right there. A flat face's gentle neighbours are bevel strips, much smaller than it.
        le = np.empty(len(me.loops), dtype=np.int64)
        me.loops.foreach_get("edge_index", le)
        order = np.argsort(le, kind="stable")
        les, fs = le[order], face_of[order]
        same = np.nonzero(les[:-1] == les[1:])[0]
        f1, f2 = fs[same], fs[same + 1]
        dih = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", fn[f1], fn[f2]), -1, 1)))
        gentle = (dih > 2.0) & (dih < 45.0)
        curved = np.zeros(n, dtype=bool)
        m1 = gentle & (ar[f2] > 0.25 * ar[f1])
        m2 = gentle & (ar[f1] > 0.25 * ar[f2])
        curved[f1[m1]] = True
        curved[f2[m2]] = True
        big = big & ~curved
        if not big.any():
            return 0.0, float(ar[sm].sum() / max(1e-12, ar.sum()))
        bad = big & (worst < math.cos(math.radians(8)))
        smooth_share = float(ar[sm].sum() / max(1e-12, ar.sum()))
        return float(ar[bad].sum() / max(1e-12, ar[big].sum())), smooth_share
    finally:
        ev.to_mesh_clear()


# what each image texture feeds: colour (base colour, emission) or data (roughness, metallic, normal, height...)
COLOUR_INPUTS = {"Base Color", "Emission Color", "Emission", "Color", "Subsurface Color", "Coat Tint", "Sheen Tint", "Specular Tint"}
PASS_NODES = {"MATH", "MAP_RANGE", "VALTORGB", "MIX", "MIX_RGB", "INVERT", "CLAMP", "GAMMA", "HUE_SAT", "BRIGHTCONTRAST",
              "RGBTOBW", "SEPCOLOR", "SEPRGB", "SEPARATE_COLOR", "REROUTE", "CURVE_RGB", "CURVE_FLOAT"}
# triangle budgets (PC or console, upper end of studio practice) per asset class
BUDGETS = {"small prop": (500, 5000), "medium prop": (2000, 15000), "large prop": (10000, 50000),
           "vehicle": (10000, 50000), "character": (30000, 100000)}


def _image_roles(mat):
    """{image: "colour" | "data" | "mixed"} for the image textures of a node material."""
    out = {}
    if not (mat and mat.use_nodes and mat.node_tree):
        return out
    for n in mat.node_tree.nodes:
        if n.type != "TEX_IMAGE" or n.image is None:
            continue
        roles, seen, todo = set(), set(), [(l, None) for s in n.outputs for l in s.links]
        while todo:
            l, forced = todo.pop()
            if l in seen:
                continue
            seen.add(l)
            tn = l.to_node
            if tn.type in ("NORMAL_MAP", "BUMP", "DISPLACEMENT", "VECTOR_DISPLACEMENT"):
                roles.add("data")
            elif tn.type in PASS_NODES:
                todo += [(l2, forced) for s in tn.outputs for l2 in s.links]
            elif tn.type == "OUTPUT_MATERIAL":
                roles.add("data" if l.to_socket.name != "Surface" else "colour")
            else:
                roles.add("colour" if l.to_socket.name in COLOUR_INPUTS else "data")
        if roles:
            r = roles.pop() if len(roles) == 1 else "mixed"
            prev = out.get(n.image)
            out[n.image] = r if prev in (None, r) else "mixed"
    return out


def _is_linear(img):
    cs = img.colorspace_settings
    name = (cs.name or "").lower()
    return bool(getattr(cs, "is_data", False)) or "non-color" in name or "linear" in name or "raw" in name or "data" in name


def _pow2(n):
    return n > 0 and (n & (n - 1)) == 0


def _texel_density(o, res):
    """Texels per metre on the surface of o for a texture of res pixels (UV area against world area)."""
    me = o.data
    uv = me.uv_layers.active
    if uv is None or not len(me.polygons):
        return None
    n = len(me.loops)
    uvs = np.empty(n * 2)
    uv.data.foreach_get("uv", uvs)
    uvs = uvs.reshape(-1, 2)
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    M = np.array(o.matrix_world)
    co = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    lv = np.empty(n, dtype=np.int64)
    me.loops.foreach_get("vertex_index", lv)
    st = np.empty(len(me.polygons), dtype=np.int64)
    me.polygons.foreach_get("loop_start", st)
    tot = np.empty(len(me.polygons), dtype=np.int64)
    me.polygons.foreach_get("loop_total", tot)
    a0, a1, a2 = [], [], []
    for s_, t_ in zip(st.tolist(), tot.tolist()):
        for k in range(1, t_ - 1):
            a0.append(s_)
            a1.append(s_ + k)
            a2.append(s_ + k + 1)
    a0, a1, a2 = np.array(a0), np.array(a1), np.array(a2)
    if not len(a0):
        return None
    w = 0.5 * np.linalg.norm(np.cross(co[lv[a1]] - co[lv[a0]], co[lv[a2]] - co[lv[a0]]), axis=1).sum()
    d1, d2 = uvs[a1] - uvs[a0], uvs[a2] - uvs[a0]
    u = 0.5 * np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]).sum()
    if w <= 1e-12 or u <= 1e-12:
        return None
    return float(res * math.sqrt(u / w))


def _concave(o, poly):
    vs = [o.data.vertices[i].co for i in poly.vertices]
    nrm = poly.normal
    k = len(vs)
    # a real reflex corner, not a vertex sitting on a nearly straight edge (those triangulate the same everywhere)
    for i in range(k):
        e1 = vs[(i + 1) % k] - vs[i]
        e2 = vs[(i + 2) % k] - vs[(i + 1) % k]
        if e1.cross(e2).dot(nrm) < -0.087 * e1.length * e2.length:      # turns inward by more than 5 degrees
            return True
    return False


def _hard_without_seam(o):
    """(hard edges, hard edges whose UVs are continuous) on the base mesh."""
    import bmesh
    me = o.data
    if me.uv_layers.active is None:
        return 0, 0
    bm = bmesh.new()
    bm.from_mesh(me)
    try:
        uvl = bm.loops.layers.uv.active
        hard = bad = 0
        for e in bm.edges:
            if len(e.link_faces) != 2:
                continue
            f1, f2 = e.link_faces
            if e.smooth and f1.smooth and f2.smooth:
                continue
            if not f1.smooth and not f2.smooth and f1.normal.angle(f2.normal, 0.0) < math.radians(1):
                continue          # a flat-shaded flat area is not a split worth a seam
            hard += 1
            same = True
            for v in e.verts:
                u1 = next(l[uvl].uv for l in v.link_loops if l.face == f1)
                u2 = next(l[uvl].uv for l in v.link_loops if l.face == f2)
                if (u1 - u2).length > 1e-5:
                    same = False
            if same:
                bad += 1
        return hard, bad
    finally:
        bm.free()


@tool("delivery_check")
def delivery_check(a):
    from .tools_craft import DEFAULT_NAME
    from .tools_audit import _dihedral, _sharp_share
    from .tools_game import COLLISION_PREFIX, LOD_RE
    # collision hulls and LOD copies are checked as part of the mesh they belong to, not as render meshes
    objs = [o for o in _meshes(a.get("objects")) if not o.name.startswith(COLLISION_PREFIX) and not LOD_RE.match(o.name)]
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    target = a["target"]
    dg = bpy.context.evaluated_depsgraph_get()
    issues, add = _issues()
    rows = []
    defaults, unapplied, gradients, order_bad, origins, empty_slots, nouv = [], [], [], [], [], [], []
    for o in objs:
        row = {"object": o.name, "modifiers": [m.type for m in o.modifiers]}
        if DEFAULT_NAME.match(o.name):
            defaults.append(o.name)
        s = o.scale
        mods = [m for m in o.modifiers if m.show_render]
        sized = [m for m in mods if m.type in ("BEVEL", "SOLIDIFY", "ARRAY", "WELD", "REMESH", "DISPLACE", "WIREFRAME")]
        if min(s) < 0:
            add("medium", "%s has negative scale (%.2f, %.2f, %.2f)" % (o.name, s.x, s.y, s.z), [o.name],
                "apply_transforms object=%s (then check the normals)." % o.name,
                "Negative scale flips the normals in engines and breaks mirroring, physics and exports.")
        elif max(abs(s.x - 1), abs(s.y - 1), abs(s.z - 1)) > 1e-4:
            unapplied.append(o.name)
            if sized and (max(s) / max(1e-9, min(s)) > 1.05):
                add("medium", "%s has uneven unapplied scale under %s" % (o.name, ", ".join(m.type.lower() for m in sized)), [o.name],
                    "apply_transforms object=%s, then retune the modifier widths." % o.name,
                    "Bevel, solidify and array widths are stretched by unapplied scale: bevels come out oval and walls uneven.")
        # modifier order: booleans before bevels, weighted normals last, subdivision after the bevel that supports it
        types = [m.type for m in mods]
        why = []
        if "BEVEL" in types and "BOOLEAN" in types and types.index("BEVEL") < max(i for i, t in enumerate(types) if t == "BOOLEAN"):
            why.append("bevel comes before a boolean, so the cut edges stay razor-sharp")
        if "WEIGHTED_NORMAL" in types:
            wi = types.index("WEIGHTED_NORMAL")
            after = [t for t in types[wi + 1:] if t in GEOMETRY_MODS and t != "NODES"]
            if after:
                why.append("weighted normal is not last (followed by %s), so its normals are recomputed away" % ", ".join(t.lower() for t in after))
        if "SUBSURF" in types and "BEVEL" in types and types.index("SUBSURF") < types.index("BEVEL"):
            why.append("subdivision comes before the bevel (bevel first, so it holds the edges)")
        if "TRIANGULATE" in types and "WEIGHTED_NORMAL" in types and types.index("TRIANGULATE") > types.index("WEIGHTED_NORMAL"):
            why.append("triangulate after weighted normal")
        if why:
            order_bad.append((o.name, why))
        # shading strategy on hard surfaces: smooth shading needs sharp edges or weighted normals
        try:
            me = o.data
            ang, ln = _dihedral(me, np.array(o.matrix_world))
            ss, fs = _sharp_share(ang, ln) if len(ang) else (0.0, 0.0)
            hard = bool(len(ang)) and bool((ang > 30).any()) and (ss > 0.3 or fs > 0.35)
        except Exception:  # noqa: BLE001
            hard = False
        if hard:
            grad, smooth_share = _flat_face_gradient(o, dg)
            row["smooth_shaded_share"] = round(smooth_share, 2)
            row["flat_face_gradient_share"] = round(grad, 3)
            if smooth_share > 0.5 and grad > 0.2:
                gradients.append((o.name, grad))
        # origin: props rest on their origin
        if target in ("game", "marketplace"):
            lo, hi = core.world_bbox([o])
            base = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
            org = o.matrix_world.translation
            size = max(1e-6, (hi - lo).length)
            if (org - base).length > 0.15 * size and (org - (lo + hi) / 2).length > 0.15 * size and o.parent is None:
                origins.append(o.name)
        if any(sl.material is None for sl in o.material_slots):
            empty_slots.append(o.name)
        if o.data.uv_layers.active is None and o.material_slots and any(
                sl.material and sl.material.use_nodes and any(n.type == "TEX_IMAGE" for n in sl.material.node_tree.nodes) for sl in o.material_slots):
            nouv.append(o.name)
        rows.append(row)
    for name, why in order_bad:
        add("medium" if any("weighted" in w or "boolean" in w for w in why) else "low", "%s modifier order: %s" % (name, "; ".join(why)), [name],
            "modifier_reorder (or clean_stack object=%s): booleans, then bevels, then mirror/array, subdivision, triangulate, weighted normal last." % name,
            "Modifiers run top to bottom; the wrong order gives sharp cut edges, wrong normals or melted corners.")
    if gradients:
        add("medium" if max(g[1] for g in gradients) > 0.5 else "low", "%d hard-surface parts show smooth-shading gradients across flat faces (e.g. %s, %d%% of the big faces)" % (len(gradients), gradients[0][0], round(100 * gradients[0][1])),
            [g[0] for g in gradients], "clean_stack (smooth by angle 30 degrees and a weighted-normal modifier last), or shade mode=auto weighted_normals=true.",
            "Plain smooth shading on a hard-surface mesh bends the light across flat panels: dark smudges and wobbly highlights.")
    if defaults:
        add("low" if target == "render" else "medium", "%d objects still have default names (%s)" % (len(defaults), ", ".join(defaults[:4])), defaults,
            "rename_object each one for what it is (Body, Lid, Handle_L).", "Buyers, riggers and engines navigate by name; Cube.004 says nothing.")
    if unapplied and target in ("game", "marketplace"):
        add("low", "%d objects have unapplied scale (%s)" % (len(unapplied), ", ".join(unapplied[:4])), unapplied,
            "apply_transforms on them before export.", "Engines expect scale 1; unapplied scale breaks physics, lightmaps and anything placed next to it.")
    if origins:
        add("low", "%d objects have their origin away from both the base and the centre (%s)" % (len(origins), ", ".join(origins[:4])), origins,
            "set_origin to the bottom centre for props (so they drop onto the floor) or to the pivot for moving parts.",
            "Props placed in an engine snap by their origin; a stray origin makes every placement fiddly.")
    if empty_slots:
        add("low", "%d objects have empty material slots" % len(empty_slots), empty_slots, "Assign a material or remove the slot.",
            "Empty slots render as the default grey or pink in engines.")
    if nouv:
        add("medium", "%d objects use image textures but have no UV map" % len(nouv), nouv, "auto_uv on them.",
            "Without UVs an image texture smears into a single colour.")
    sc = core.scene()
    if sc.unit_settings.system != "METRIC" or abs(sc.unit_settings.scale_length - 1) > 1e-6:
        add("medium", "scene units are not metric with scale 1", [], "data_set scene.unit_settings.system=METRIC, scale_length=1.",
            "Every exporter reads metres; another unit scale makes the sizes wrong elsewhere.")
    missing = [img.name for img in bpy.data.images if img.source == "FILE" and img.users and not img.packed_file
               and img.filepath and not os.path.exists(bpy.path.abspath(img.filepath))]
    if missing:
        add("medium", "%d image files are missing (%s)" % (len(missing), ", ".join(missing[:3])), [],
            "Relink or repack them (save the textures with texture_save).", "Missing images render pink and are lost on export.")
    tris = 0
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        try:
            tris += sum(len(p.vertices) - 2 for p in me.polygons)
        finally:
            ev.to_mesh_clear()
    out = {"target": target, "objects": rows, "triangles": tris}
    names = [o.name for o in objs]
    strict = target in ("game", "marketplace", "web")
    # textures: what each feeds, its colour space, its size
    images, mats = {}, set()
    per_obj_res = {}
    normal_mapped = set()
    for o in objs:
        for sl in o.material_slots:
            if not sl.material:
                continue
            mats.add(sl.material.name)
            for img, role in _image_roles(sl.material).items():
                images.setdefault(img, set()).add(role)
                if img.size[0] and img.size[1]:
                    per_obj_res[o.name] = max(per_obj_res.get(o.name, 0), max(img.size))
            if any(n.type == "NORMAL_MAP" and n.inputs["Color"].is_linked for n in sl.material.node_tree.nodes) if sl.material.use_nodes else False:
                normal_mapped.add(o.name)
    wrong_cs, npot, huge = [], [], []
    tex_max = 2048 if target == "web" else 4096
    for img, roles in images.items():
        role = roles.pop() if len(roles) == 1 else "mixed"
        if role == "data" and not _is_linear(img):
            wrong_cs.append((img.name, "data map read as sRGB colour"))
        elif role == "colour" and _is_linear(img) and img.source == "FILE":
            wrong_cs.append((img.name, "colour map marked Non-Color"))
        w, h = img.size[:]
        if strict and w and h and not (_pow2(w) and _pow2(h)):
            npot.append("%s (%dx%d)" % (img.name, w, h))
        if strict and max(w, h) > tex_max:
            huge.append("%s (%dx%d)" % (img.name, w, h))
    out["textures"] = len(images)
    out["materials"] = len(mats)
    if wrong_cs:
        add("medium", "%d textures have the wrong colour space (%s: %s)" % (len(wrong_cs), wrong_cs[0][0], wrong_cs[0][1]), names,
            "Set roughness, metallic, normal, height and mask images to Non-Color, and base colour and emission to sRGB "
            "(data_set image colorspace_settings.name).",
            "Data maps read as colour shade too dark and glossy and flatten normal maps; it is the hardest error to see by eye.")
    if npot:
        add("low", "%d textures are not a power of two (%s)" % (len(npot), ", ".join(npot[:3])), names,
            "Resize to 512, 1024, 2048 or 4096 (texture_adjust or texture_bake at that size).",
            "Engines only build mipmaps for power-of-two sizes; without them distant textures shimmer.")
    if huge:
        add("medium", "%d textures are larger than %d px for %s (%s)" % (len(huge), tex_max, target, ", ".join(huge[:3])), names,
            "Bake or scale them down to %d; pack roughness, metallic and occlusion into one ORM map." % tex_max,
            "Texture memory runs out before triangles do; AR viewers and mobile reject or downscale bigger maps.")
    # texel density: even across the parts
    dens = {}
    for o in objs:
        if o.name in per_obj_res:
            d = _texel_density(o, per_obj_res[o.name])
            if d:
                dens[o.name] = d
    if dens:
        out["texel_density_px_per_m"] = {k: round(v) for k, v in dens.items()}
        lo_d, hi_d = min(dens.values()), max(dens.values())
        if len(dens) >= 2 and hi_d > 2.0 * lo_d:
            lo_n = min(dens, key=dens.get)
            hi_n = max(dens, key=dens.get)
            add("medium" if hi_d > 4 * lo_d else "low", "texel density varies %.1fx across the parts (%s %d px/m, %s %d px/m)" % (hi_d / lo_d, lo_n, lo_d, hi_n, hi_d),
                list(dens), "Scale the UV islands so every part has about the same density (pack them together with auto_uv).",
                "Parts at different densities read as two products: one crisp, one blurry.")
        if strict and float(np.median(list(dens.values()))) < 256:
            add("low", "texel density is only %d px per metre" % round(float(np.median(list(dens.values())))), list(dens),
                "Aim for 512 px/m on props seen up close (1024 for first-person), 256 for scenery.",
                "Below that, textures blur at normal viewing distance.")
    # n-gons and hard edges without UV seams
    if strict:
        ngons = concave = 0
        for o in objs:
            for p in o.data.polygons:
                if p.loop_total > 4:
                    ngons += 1
                    if _concave(o, p):
                        concave += 1
        out["ngons"] = ngons
        if concave:
            add("medium", "%d concave n-gons" % concave, names, "Triangulate or cut them into quads yourself (edit_convert_faces).",
                "Each engine triangulates a concave n-gon its own way; it folds and shades wrong.")
        elif ngons:
            add("low", "%d n-gons in the delivery mesh" % ngons, names, "Triangulate or quad them before export.",
                "Automatic triangulation differs between engines, so shading can change on import.")
        seams = []
        for o in objs:
            if o.name in normal_mapped:
                hard, bad = _hard_without_seam(o)
                if hard >= 8 and bad > 0.2 * hard and o.name in normal_mapped:
                    seams.append((o.name, bad, hard))
        if seams:
            add("medium", "%s: %d of %d hard edges have no UV seam" % seams[0], [x[0] for x in seams],
                "Mark seams on the hard edges and unwrap again (auto_uv splits by angle).",
                "Every smoothing split needs a UV split, or the baked normal map shows black seams along it.")
        bad_names = [o.name for o in objs if " " in o.name or not o.name.isascii()]
        if bad_names:
            add("low", "%d names have spaces or non-ASCII letters (%s)" % (len(bad_names), ", ".join(bad_names[:3])), bad_names,
                "Rename with letters, digits and underscores (Body_Lid, not 'Body lid').",
                "Engines, USD and batch scripts read names; spaces and accents break references.")
        keep = set(names)
        stray = [o.name for o in core.scene().objects if o.type == "MESH" and o.name not in keep and not o.visible_get()
                 and not o.name.startswith(("MF_", "UCX_", "UBX_", "USP_")) and not o.name.endswith(".mfck") and "_LOD" not in o.name]
        if stray:
            add("low", "%d hidden meshes are still in the file (%s)" % (len(stray), ", ".join(stray[:3])), stray,
                "Delete leftovers, or move them to a collection excluded from export.",
                "Hidden reference meshes and old copies export with the asset and confuse importers.")
    # budgets for the destination
    budget = a.get("budget")
    big = max((core.world_bbox(objs)[1] - core.world_bbox(objs)[0])[:])
    cat = _category(objs, a.get("category"))[0]
    rigged = any(m.type == "ARMATURE" for o in objs for m in o.modifiers)
    klass = ("character" if rigged or cat in ("human", "person", "man", "woman", "character") else
             "vehicle" if cat in ("car", "suv", "pickup", "bus", "truck", "van", "motorcycle", "tractor") else
             "small prop" if big < 0.6 else "medium prop" if big < 3.0 else "large prop")
    out["asset_class"] = klass
    if budget and tris > budget:
        add("medium", "%d triangles, over the budget of %d" % (tris, budget), names,
            "lod_generate for lighter copies, or decimate flat areas; keep the silhouette edges.", "Budgets are set by the platform; over it, the asset is rejected or slows the scene.")
    elif not budget and target == "game":
        lo_b, hi_b = BUDGETS[klass]
        out["usual_budget"] = [lo_b, hi_b]
        if tris > hi_b:
            add("medium" if tris > 2 * hi_b else "low", "%d triangles, above the usual %d-%d for a %s on PC (mobile: far less)" % (tris, lo_b, hi_b, klass), names,
                "Spend triangles on the silhouette: decimate flat areas, bake small detail into the normal map, lod_generate.",
                "Faces that do not change the outline cost frame time and buy nothing.")
    if target == "web":
        parts = len(objs)
        size_mb = 0.0
        for img in images:
            try:
                size_mb += (img.packed_file.size if img.packed_file else os.path.getsize(bpy.path.abspath(img.filepath))) / 1e6
            except (OSError, AttributeError):
                size_mb += img.size[0] * img.size[1] * 1.0 / 1e6
        verts = sum(len(o.data.vertices) for o in objs)
        size_mb += verts * 40 / 1e6
        out["estimated_mb"] = round(size_mb, 2)
        if tris > 100000:
            add("medium", "%d triangles; AR viewers want under 100k (30-50k is ideal)" % tris, names,
                "Decimate or lod_generate and ship the lighter copy.", "Google Scene Viewer and phones slow down or refuse heavier models.")
        elif tris > 50000:
            add("low", "%d triangles; 30-50k is ideal for web and AR" % tris, names, "Decimate flat areas.", "Lighter files load faster on phones.")
        if len(mats) > 10:
            add("medium", "%d materials; web viewers recommend at most 10" % len(mats), names, "Merge materials into an atlas or trim sheet.",
                "Every material is a draw call; Scene Viewer recommends 10.")
        if parts > 200:
            add("medium", "%d separate parts; Quick Look wants under 200" % parts, names, "join_objects the parts that share a material.",
                "Each part is a draw call on the phone.")
        multi = [o.name for o in objs if len(o.data.uv_layers) > 1]
        if multi:
            add("low", "%d meshes have more than one UV map" % len(multi), multi, "Keep one UV map for glTF and AR.",
                "AR viewers read one UV set; extra ones are dropped or cost memory.")
        if size_mb > 10:
            add("medium", "the export will be about %.0f MB; Scene Viewer allows 10 MB" % size_mb, names,
                "Use 1024-2048 textures, JPEG for colour, KTX2 or Draco compression in export_model.", "Big files load slowly or not at all on phones.")
        elif size_mb > 5:
            add("low", "the export will be about %.1f MB; web hero assets aim for 2-5 MB" % size_mb, names,
                "Smaller textures and compression.", "Every megabyte is load time on a phone.")
    if a.get("engine"):
        from .tools_game import engine_checks
        engine_checks(objs, mats, a["engine"], target, add, out)
    return _finish(issues, **out)


# ----------------------------------------------------------------------------------------------- shot_check
def _subject_class(objs, cat, size):
    if cat in ("human", "person", "man", "woman", "character"):
        return "character"
    if cat in ("car", "suv", "pickup", "bus", "motorcycle", "bicycle"):
        return "vehicle"
    if size > 8.0:
        return "environment"
    return "product"


LENS = {"product": (70, 135, 50), "character": (50, 105, 35), "vehicle": (50, 200, 35), "environment": (18, 50, 14)}


@tool("shot_check")
def shot_check(a):
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    sc = core.scene()
    cam = core.get_obj(a["camera"]) if a.get("camera") else sc.camera
    if cam is None or cam.type != "CAMERA":
        raise ToolError("NO_CAMERA", "No camera to check", hint="studio_shot or camera_create first.")
    issues, add = _issues()
    names = [o.name for o in objs]
    lo, hi = core.world_bbox(objs)
    centre = (lo + hi) / 2
    size = (hi - lo).length
    cat = _category(objs, a.get("category"))[0]
    kind = a.get("subject") or _subject_class(objs, cat, max(hi - lo))
    cd = cam.data
    M = cam.matrix_world
    pos = M.translation
    fwd = -(M.to_3x3() @ Vector((0, 0, 1))).normalized()
    to_c = centre - pos
    dist = to_c.length
    out = {"camera": cam.name, "subject": kind, "distance": rnd(dist, 3)}
    if cd.type == "PERSP":
        sensor = cd.sensor_width if cd.sensor_fit != "VERTICAL" else cd.sensor_height
        eq = cd.lens * 36.0 / max(1e-6, sensor)
        out["lens_35mm_equivalent"] = round(eq, 1)
        lo_l, hi_l, floor = LENS[kind]
        if eq < floor:
            add("medium", "a %.0f mm lens on a %s distorts it (bulging near parts)" % (eq, kind), [cam.name],
                "Use %d-%d mm and step back (studio_shot lens=%d)." % (lo_l, hi_l, (lo_l + hi_l) // 2),
                "Wide lenses close up exaggerate whatever is nearest; product and portrait photographers use long lenses for true proportions.")
        elif eq < lo_l:
            add("low", "%.0f mm is on the wide side for a %s (%d-%d mm is usual)" % (eq, kind, lo_l, hi_l), [cam.name],
                "A longer lens from further away flattens distortion.", "Proportions read truest through a moderate telephoto.")
        elif eq > hi_l * 1.6 and kind != "vehicle":
            add("low", "%.0f mm is very long for a %s: the depth flattens out" % (eq, kind), [cam.name],
                "Try %d-%d mm." % (lo_l, hi_l), "Extreme telephoto compresses the form until it reads like a cut-out.")
    else:
        out["orthographic"] = True
        if a.get("final", True):
            add("low", "the final camera is orthographic", [cam.name], "Use a perspective camera (studio_shot) for the beauty render.",
                "Orthographic views look technical and flat; reviewers expect a perspective hero shot.")
    # angle: straight-on views look flat
    flat = Vector((to_c.x, to_c.y, 0))
    if flat.length > 1e-6:
        yaw = math.degrees(math.atan2(flat.x, flat.y)) % 90.0
        yaw = min(yaw, 90 - yaw)
        pitch = math.degrees(math.asin(max(-1, min(1, -to_c.z / dist))))
        out["yaw_off_axis_deg"] = round(yaw, 1)
        out["camera_elevation_deg"] = round(pitch, 1)
        if kind == "environment":
            tilt = abs(math.degrees(math.asin(max(-1, min(1, fwd.z)))))
            out["tilt_deg"] = round(tilt, 1)
            if tilt > 3 and abs(cd.shift_y) < 1e-4:
                add("medium", "the camera is tilted %.0f degrees: vertical lines converge" % tilt, [cam.name],
                    "Level the camera (pitch 0) and use shift_y to frame up or down.",
                    "Architecture photographers keep verticals vertical; converging walls read as a snapshot.")
        elif yaw < 5 and abs(pitch) < 5 and a.get("final", True):
            add("low", "the camera looks straight at one side at eye level", [cam.name],
                "Turn it 30-45 degrees round the subject and raise it 10-25 degrees (studio_shot azimuth_deg=35 elevation_deg=18).",
                "A three-quarter view shows two sides and the depth; a straight-on view flattens the form.")
    # focus
    if cd.dof.use_dof:
        fd = (cd.dof.focus_object.matrix_world.translation - pos).length if cd.dof.focus_object else cd.dof.focus_distance
        out["focus_distance"] = rnd(fd, 3)
        near = dist - size / 2
        far = dist + size / 2
        if not (near * 0.9 <= fd <= far * 1.1):
            add("medium", "the focus is at %.2f m but the subject is %.2f-%.2f m away" % (fd, max(0, near), far), [cam.name],
                "Set the focus distance to %.2f m (or a focus object on the subject)." % dist, "Out-of-focus subjects read as a mistake, not as style.")
    # colour management and render quality
    vt = sc.view_settings.view_transform
    out["view_transform"] = vt
    lights = [o for o in core.scene_objects() if o.type == "LIGHT" and not o.hide_render]
    if vt == "Standard" and sc.render.engine == "CYCLES" and lights:
        add("low", "the view transform is Standard: bright highlights clip hard", [],
            "Use AgX (or Khronos PBR Neutral for exact product colour): data_set scene.view_settings.view_transform.",
            "AgX rolls highlights off like film; Standard clips them to flat white.")
    if sc.render.engine == "CYCLES":
        cy = sc.cycles
        out["max_bounces"] = cy.max_bounces
        if cy.max_bounces < 4:
            add("medium", "only %d light bounces: shadows and interiors go black" % cy.max_bounces, [],
                "Raise max_bounces to 8+ (render_settings).", "Missing bounce light is one of the strongest CG tells.")
        glass = any(rw.material_family(o) == "glass" for o in objs)
        if glass and getattr(cy, "transmission_bounces", 12) < 8:
            add("low", "glass with %d transmission bounces renders dark" % cy.transmission_bounces, [],
                "Set transmission_bounces to 12.", "Each glass surface uses a bounce; too few and glass turns black.")
        if not getattr(cy, "use_denoising", True) and cy.samples < 256:
            add("low", "%d samples without denoising will be noisy" % cy.samples, [], "Turn denoising on (OpenImageDenoise) or raise samples.",
                "Visible noise reads as unfinished.")
    rx = sc.render.resolution_x * sc.render.resolution_percentage / 100
    ry = sc.render.resolution_y * sc.render.resolution_percentage / 100
    out["resolution"] = [int(rx), int(ry)]
    if max(rx, ry) < 1280 and a.get("final", True):
        add("low", "the render is only %dx%d" % (rx, ry), [], "Render at 1920x1080 or larger for a portfolio image.",
            "Galleries show 1920 px; smaller images look soft when shown.")
    # light ratios at the subject
    rows = []
    for L in lights:
        ld = L.data
        p = L.matrix_world.translation
        dv = centre - p
        dd = max(1e-3, dv.length)
        if ld.type == "SUN":
            irr = ld.energy * 300.0
            dirv = (L.matrix_world.to_3x3() @ Vector((0, 0, -1))).normalized()
        else:
            irr = ld.energy / (4 * math.pi * dd * dd)
            dirv = dv.normalized()
        ang = math.degrees(math.acos(max(-1, min(1, dirv.dot(fwd)))))
        rows.append({"light": L.name, "type": ld.type, "strength_at_subject": round(irr, 3), "angle_from_camera_deg": round(ang, 0)})
    rows.sort(key=lambda r: -r["strength_at_subject"])
    out["lights"] = rows[:6]
    front = [r for r in rows if r["angle_from_camera_deg"] < 90]
    if front:
        key = front[0]
        out["key"] = key["light"]
        fill = next((r for r in front[1:]), None)
        if key["angle_from_camera_deg"] < 15 and (not fill or key["strength_at_subject"] > 3 * fill["strength_at_subject"]):
            add("low", "the main light comes from the camera: flat, shapeless lighting", [key["light"]],
                "Move the key 30-45 degrees to the side and above, keep a fill on the other side at a third to a half of its strength.",
                "Light from the camera removes the shading that shows form; it is the most cited flat-CG look.")
        if fill:
            ratio = key["strength_at_subject"] / max(1e-9, fill["strength_at_subject"])
            out["key_fill_ratio"] = round(ratio, 1)
            if ratio < 1.3:
                add("low", "key and fill are equal (%.1f:1): the light has no direction" % ratio, [key["light"], fill["light"]],
                    "Make the fill 1-2 stops under the key (2:1 to 4:1).", "Equal lights cancel each other's shadows and the form goes flat.")
    if not any(r["angle_from_camera_deg"] > 110 for r in rows) and lights and kind in ("product", "vehicle"):
        out["rim"] = False
    return _finish(issues, **out)


# ----------------------------------------------------------------------------------------------- anatomy_check
@tool("anatomy_check")
def anatomy_check(a):
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    dg = bpy.context.evaluated_depsgraph_get()
    parts = _gather(objs, dg)
    if not parts:
        raise ToolError("NO_FACES", "Nothing with faces to check")
    V = np.concatenate([p[1] for p in parts])
    zmin, zmax = float(V[:, 2].min()), float(V[:, 2].max())
    H = max(1e-6, zmax - zmin)
    style = a["style"]
    pr = core.run("proportion_check", objects=[o.name for o in objs], style=style, **({"head": a["head"]} if a.get("head") else {}))
    hh = float(pr["head_height"])
    issues, add = _issues()
    for i in pr["issues"]:
        add(i["severity"], i["problem"], i.get("objects", []), i.get("fix"), i.get("why", ""))
    names = [o.name for o in objs]
    cx = float((V[:, 0].min() + V[:, 0].max()) / 2)
    out = {"height": rnd(H, 4), "head_height": rnd(hh, 4), "heads_tall": pr["heads_tall"], "style": style}
    S = V if len(V) <= 8000 else V[np.random.default_rng(1).choice(len(V), 8000, replace=False)]
    V = np.concatenate([V, surface_points(parts, 30000)])       # slices need points along long faces too
    # symmetry: perfectly mirrored figures look like mannequins
    kd = KDTree(len(S))
    for i, p in enumerate(S.tolist()):
        kd.insert(p, i)
    kd.balance()
    mir = S.copy()
    mir[:, 0] = 2 * cx - mir[:, 0]
    dmean = float(np.mean([kd.find(p)[2] for p in mir[:: max(1, len(mir) // 1500)].tolist()]))
    out["asymmetry_share_of_head"] = round(dmean / hh, 4)
    live_mirror = [o.name for o in objs if any(m.type == "MIRROR" and m.show_render for m in o.modifiers)]
    if dmean < 0.002 * hh and style in ("realistic", "heroic"):
        add("low", "the figure is mirror-perfect (left and right match to %.2f%% of the head)" % (100 * dmean / hh), names,
            "After the mirror is applied, break symmetry a little: tilt the head, shift a shoulder, vary the hair and clothes (0.5-3% of the head).",
            "Real bodies and faces are slightly asymmetric; perfect symmetry reads as a mannequin.")
    if live_mirror:
        out["live_mirror"] = live_mirror
    # legs: a real leg narrows at the knee and bulges at the calf and thigh
    legs = V[(V[:, 2] > zmin + 0.06 * H) & (V[:, 2] < zmin + 0.40 * H) & (V[:, 0] > cx + 0.01 * H)]   # ankle to below the crotch
    if len(legs) > 60:
        edges = np.linspace(zmin + 0.06 * H, zmin + 0.40 * H, 11)
        depth = []
        for i in range(10):
            sl = legs[(legs[:, 2] >= edges[i]) & (legs[:, 2] < edges[i + 1])]
            if len(sl) > 4:
                depth.append(float(np.ptp(sl[:, 1])))
        if len(depth) >= 7:
            dep = np.array(depth)
            cv = float(dep.std() / max(1e-9, dep.mean()))
            out["leg_profile_variation"] = round(cv, 3)
            if cv < 0.06:
                add("medium" if style == "realistic" else "low", "the legs are straight tubes (their depth varies only %d%% from ankle to thigh)" % round(100 * cv), names,
                    "Shape the leg: a narrow ankle, the calf bulging at the back a third of the way up, a slimmer knee, a fuller thigh (sculpt_stroke inflate/grab or shape_along_axis).",
                    "Limbs that are plain cylinders are the clearest sign of a beginner figure; muscle shapes the outline.")
    # feet and hands against the head
    feet = V[V[:, 2] < zmin + 0.04 * H]
    if len(feet) > 10:
        right = feet[feet[:, 0] > cx]
        side = right if len(right) > 5 else feet
        fl = float(np.ptp(side[:, 1]))
        out["foot_length_heads"] = round(fl / hh, 2)
        if style in ("realistic", "heroic") and not 0.75 <= fl / hh <= 1.4:
            add("low", "the feet are %.2f heads long (about 1-1.2 for a real adult)" % (fl / hh), names,
                "Resize the feet; small feet make a figure look unstable, huge ones cartoonish.", "Feet carry the weight visually.")
    for o, co, faces in parts:
        words = rw.tokens(o.name)
        if "hand" in words or "hands" in words:
            _, _, e, _ = _obb(co)
            r = float(e[0]) / hh
            out.setdefault("hand_length_heads", {})[o.name] = round(r, 2)
            if style in ("realistic", "heroic") and not 0.6 <= r <= 1.05:
                add("low", "%s is %.2f heads long (a real hand is about 0.8, as long as the face)" % (o.name, r), [o.name],
                    "Scale the hand toward 0.75-0.9 of the head height.", "Hands that are too small are a common figure mistake; they are as long as the face.")
        if ("eye" in words or "eyeball" in words) and len(co) > 20:
            c = co.mean(axis=0)
            rad = np.linalg.norm(co - c, axis=1)
            if rad.std() / max(1e-9, rad.mean()) < 0.01:
                add("low", "%s is a plain sphere" % o.name, [o.name],
                    "Add the cornea: a clear dome over the iris that stands about 0.5 mm proud (a smaller sphere, or pull the front verts out), and lids that wrap the ball.",
                    "The cornea bulge catches the highlight that makes eyes look alive.")
    # balance: centre of mass over the feet
    com, _ = _mass_centre(parts)
    if com is not None and len(feet) > 3:
        hull = _hull2d(feet[:, :2])
        m = _inside_margin(hull, com[:2])
        out["balance_margin"] = rnd(m, 4)
        if m < -0.02 * H:
            add("medium", "the figure would fall: its centre of mass is %.0f mm outside its feet" % (-m * 1000), names,
                "Shift the hips over the standing foot, or widen the stance; in contrapposto the weight-bearing foot sits under the head.",
                "People read balance instantly; an off-balance pose looks like a frozen fall.")
    # shoulders, when the arms hang down
    sl = V[(V[:, 2] > zmax - 1.6 * hh) & (V[:, 2] < zmax - 1.25 * hh)]
    if len(sl) > 10:
        wid = float(np.ptp(sl[:, 0]))
        if wid <= 3.2 * hh:
            out["shoulder_width_heads"] = round(wid / hh, 2)
            if style in ("realistic", "heroic") and not 1.4 <= wid / hh <= 2.6:
                add("low", "the shoulders are %.1f heads wide (about 1.7 for women, 2 for men)" % (wid / hh), names,
                    "Widen or narrow the shoulder line.", "Shoulder width sets the build: too narrow reads as a child, too wide as a cartoon.")
        else:
            out["shoulder_note"] = "Arms out (T or A pose): shoulder width not judged."
    return _finish(issues, **out)


# ----------------------------------------------------------------------------------------------- craft_review
RUBRIC = [("silhouette", 15, ("silhouette_read",)), ("proportion and scale", 15, ("scale_check", "anatomy_check", "figure_check", "species_check")),
          ("edges", 10, ("bevel_audit",)), ("detail", 15, ("detail_hierarchy", "part_read_check")),
          ("materials", 15, ("material_audit", "palette_check")), ("construction", 10, ("thickness_check", "stability_check", "print_check")),
          ("topology and delivery", 10, ("topology_report", "delivery_check", "uv_check", "rig_check")), ("presentation", 10, ("shot_check", "render_audit"))]
FORM = ("silhouette", "proportion and scale")
PENALTY = {"high": 40, "medium": 15, "low": 5}


@tool("craft_review")
def craft_review(a):
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to review")
    names = [o.name for o in objs]
    cat = _category(objs, a.get("category"))[0]
    figure = a.get("figure")
    if figure is None:
        figure = cat in ("human", "person", "man", "woman", "character")
    cam = core.scene().camera
    rigged = any(m.type == "ARMATURE" and m.object is not None for o in objs for m in o.modifiers)
    from .tools_bodies import _species_of
    species = _species_of(objs, None) if not figure else None
    if species is None and cat:
        from . import realworld as _rw
        species = cat if cat in _rw.SPECIES else None
    cats, fixes, ran, skipped = [], [], {}, []
    seen = set()
    for label, weight, tools in RUBRIC:
        score, cat_issues, used = 100, [], []
        for t in tools:
            if t == "anatomy_check" and not figure:
                continue
            if t == "figure_check" and not (figure and a["style"] in ("realistic", "heroic")):
                continue
            if t == "species_check" and not species:
                continue
            if t in ("shot_check", "render_audit") and cam is None:
                continue
            if t == "print_check" and a["target"] != "print":
                continue
            if t == "rig_check" and not rigged:
                continue
            if t == "uv_check" and a["target"] not in ("game", "marketplace", "web"):
                continue                    # renders with procedural materials need no UV layout
            extra = {}
            if t in ("scale_check", "thickness_check", "silhouette_read") and a.get("category"):
                extra["category"] = a["category"]
            if t == "render_audit":
                extra["max_size"] = 320
            if t == "delivery_check":
                extra["target"] = {"print": "render"}.get(a["target"], a["target"])
                if a.get("engine"):
                    extra["engine"] = a["engine"]
                if a.get("category"):
                    extra["category"] = a["category"]
            if t == "rig_check":
                extra["target"] = {"marketplace": "game", "print": "render"}.get(a["target"], a["target"])
            if t == "print_check" and a.get("process"):
                extra["process"] = a["process"]
            if t in ("anatomy_check", "figure_check"):
                extra["style"] = a["style"]
            if t == "species_check":
                extra["species"] = species
                extra["style"] = "realistic" if a["style"] in ("realistic", "heroic") else "stylized"
            try:
                r = core.run(t, objects=names, **extra)
            except ToolError as e:
                skipped.append({"check": t, "why": e.message})
                continue
            used.append(t)
            ran[t] = r.get("score")
            for i in r.get("issues", []):
                if i["problem"] in seen:            # figure_check repeats the head count anatomy_check already gave
                    continue
                seen.add(i["problem"])
                score -= PENALTY[i["severity"]]
                cat_issues.append(dict(i, check=t))
        if not used:
            cats.append({"category": label, "weight": weight, "score": None, "checks": []})
            continue
        score = max(0, score)
        if label == "silhouette" and ran.get("silhouette_read") is not None:
            score = min(score, ran["silhouette_read"] + 20)
        cats.append({"category": label, "weight": weight, "score": score, "checks": used, "issues": len(cat_issues)})
        for i in cat_issues:
            fixes.append({"category": label, "weight": weight, "severity": i["severity"], "problem": i["problem"], "fix": i.get("fix"), "check": i["check"]})
    judged = [c for c in cats if c["score"] is not None]
    wsum = sum(c["weight"] for c in judged)
    total = round(sum(c["score"] * c["weight"] for c in judged) / wsum) if wsum else 0
    order = {"high": 0, "medium": 1, "low": 2}
    fixes.sort(key=lambda f: (order[f["severity"]], -f["weight"]))
    gates = [f for f in fixes if f["severity"] == "high"]
    # each axis also on the 1-5 scale reviewers use: below 3 on any axis is not done, below 3 on form means rebuild
    for c in judged:
        sc_ = c["score"]
        c["rating"] = 5 if sc_ >= 95 else 4 if sc_ >= 85 else 3 if sc_ >= 70 else 2 if sc_ >= 50 else 1
    weak = [c["category"] for c in judged if c["rating"] < 3]
    form_weak = [c for c in weak if c in FORM]
    grade = "A" if total >= 90 else "B" if total >= 80 else "C" if total >= 65 else "D" if total >= 50 else "E"
    if (gates or weak) and grade in ("A", "B"):
        grade = "C"
    shippable = not gates and not weak
    verdict = ("start again from the blockout: the form (%s) is below 3 of 5, and detail will not rescue it" % ", ".join(form_weak) if form_weak else
               "rework: %s below 3 of 5" % ", ".join(weak) if weak else
               "rework: %d high findings" % len(gates) if gates else
               "ships with small notes" if any(f["severity"] == "medium" for f in fixes) else "ships")
    out = {"score": total, "grade": grade, "shippable": shippable, "verdict": verdict, "target": a["target"], "categories": cats,
           "fix_first": fixes[:a["max_fixes"]], "all_issues": len(fixes), "category_guess": cat, "figure": bool(figure)}
    if fixes:
        out["focus"] = ("Fix only this, then run craft_review again: %s (%s)" % (fixes[0]["problem"], fixes[0]["fix"] or fixes[0]["check"]))
    if skipped:
        out["skipped"] = skipped
    if cam is None:
        out["note"] = "No scene camera, so presentation was not judged: studio_shot, then run craft_review again."
    return out
