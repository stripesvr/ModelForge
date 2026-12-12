"""Checks Blender itself does not have: symmetry, shading-artifact scan, hard-edge analysis and repetition.

Each one measures something an artist judges by eye (tutorials: "check the mirror halves", "look for pinches", "crease
the hard rings", "vary the clumps so the pattern hides") and returns numbers, where it is wrong and the call that fixes it.
"""
import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

from . import core
from .core import ToolError, rnd, tool

SEV = {"high": 3, "medium": 2, "low": 1}
AXES = {"x": 0, "y": 1, "z": 2}


def _subjects(names):
    from .tools_craft import subjects
    return [o for o in subjects(names) if o.type == "MESH" and o.visible_get()]


def world_mesh(o, dg=None, evaluated=True):
    """(verts Nx3 world, faces list of vertex-index tuples, mesh-is-evaluated) for what renders."""
    dg = dg or bpy.context.evaluated_depsgraph_get()
    src = o.evaluated_get(dg) if evaluated else o
    me = src.to_mesh()
    try:
        n = len(me.vertices)
        co = np.empty(n * 3, dtype=np.float64)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        M = np.array(o.matrix_world)
        co = co @ M[:3, :3].T + M[:3, 3]
        starts = np.empty(len(me.polygons), dtype=np.int64)
        totals = np.empty(len(me.polygons), dtype=np.int64)
        me.polygons.foreach_get("loop_start", starts)
        me.polygons.foreach_get("loop_total", totals)
        lv = np.empty(len(me.loops), dtype=np.int64)
        me.loops.foreach_get("vertex_index", lv)
        faces = [tuple(lv[s:s + t]) for s, t in zip(starts.tolist(), totals.tolist())]
    finally:
        src.to_mesh_clear()
    return co, faces


def _plane(a, lo, hi, k):
    if a.get("plane_offset") is not None:
        return float(a["plane_offset"]), "given"
    mid = (lo[k] + hi[k]) / 2
    ext = max(1e-9, hi[k] - lo[k])
    if a["plane"] == "world" or (a["plane"] == "auto" and abs(mid) < 0.05 * ext):
        return 0.0, "world"
    return float(mid), "bounding-box centre"


# ------------------------------------------------------------------------------------------- symmetry
@tool("symmetry_check")
def symmetry_check(a):
    objs = _subjects(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check", hint="Build or name the objects to check.")
    k = AXES[a["axis"]]
    dg = bpy.context.evaluated_depsgraph_get()
    allv, allf, owner = [], [], []
    for oi, o in enumerate(objs):
        v, f = world_mesh(o, dg)
        base = sum(len(x) for x in allv)
        allv.append(v)
        allf += [tuple(base + i for i in p) for p in f]
        owner += [oi] * len(v)
    V = np.concatenate(allv) if allv else np.zeros((0, 3))
    owner = np.array(owner)
    if not len(allf):
        raise ToolError("NO_FACES", "The objects have no faces")
    lo, hi = V.min(0), V.max(0)
    diag = float(np.linalg.norm(hi - lo))
    tol = a.get("tolerance") or diag * 0.005
    p0, plane_kind = _plane(a, lo, hi, k)
    bvh = BVHTree.FromPolygons([tuple(x) for x in V], allf)
    # sample at most 30k points; each one's mirror image must lie on the surface
    idx = np.arange(len(V))
    if len(idx) > 30000:
        idx = np.random.default_rng(0).choice(idx, 30000, replace=False)
    M = V[idx].copy()
    M[:, k] = 2 * p0 - M[:, k]
    dist = np.empty(len(idx))
    for i, m in enumerate(M):
        hit = bvh.find_nearest(Vector(m), diag)
        dist[i] = hit[3] if hit[0] is not None else diag
    off = dist > tol
    per = []
    for oi, o in enumerate(objs):
        sel = owner[idx] == oi
        if not sel.any():
            continue
        d = dist[sel]
        per.append({"object": o.name, "max_deviation": round(float(d.max()), 5), "fraction_off": round(float((d > tol).mean()), 4)})
    per.sort(key=lambda r: -r["fraction_off"])
    worst = []
    order = np.argsort(-dist)
    taken = []
    for i in order:
        if dist[i] <= tol or len(worst) >= a["max_locations"]:
            break
        p = V[idx[i]]
        if any(np.linalg.norm(p - q) < diag * 0.08 for q in taken):
            continue
        taken.append(p)
        side = "+" if p[k] > p0 else "-"
        worst.append({"at": rnd(p.tolist(), 4), "object": objs[owner[idx[i]]].name, "deviation": round(float(dist[i]), 5),
                      "meaning": "this point on the %s%s side has no matching surface on the other side" % (side, a["axis"])})
    frac = float(off.mean())
    symmetric = frac <= a["max_fraction_off"]
    res = {"symmetric": symmetric, "axis": a["axis"], "plane": round(p0, 6), "plane_from": plane_kind, "tolerance": round(tol, 6),
           "fraction_off": round(frac, 4), "max_deviation": round(float(dist.max()), 5), "mean_deviation": round(float(dist.mean()), 6),
           "objects": per[:20], "worst": worst}
    fixed = []
    if a["fix"] == "snap":
        for o in objs:
            if o.data.users > 1 or o.data.shape_keys:
                continue
            Mw = o.matrix_world
            inv = Mw.inverted()
            me = o.data
            n = len(me.vertices)
            co = np.empty(n * 3)
            me.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3)
            Wm = np.array(Mw)
            W = co @ Wm[:3, :3].T + Wm[:3, 3]
            kd = KDTree(n)
            for i, p in enumerate(W):
                kd.insert(Vector(p), i)
            kd.balance()
            moved = 0
            out = W.copy()
            for i, p in enumerate(W):
                if abs(p[k] - p0) < tol:
                    out[i, k] = p0
                    moved += 1
                    continue
                m = p.copy()
                m[k] = 2 * p0 - m[k]
                q, j, d = kd.find(Vector(m))
                if d <= tol * 3 and j != i:
                    mq = np.array(q)
                    mq[k] = 2 * p0 - mq[k]
                    out[i] = (p + mq) / 2
                    moved += 1
            if moved:
                Il = np.array(inv)
                loc = out @ Il[:3, :3].T + Il[:3, 3]
                me.vertices.foreach_set("co", loc.ravel())
                me.update()
                fixed.append({"object": o.name, "vertices_snapped": moved, "of": n})
        res["fixed"] = fixed
        res["note"] = "Snapped vertices that had a mirror partner within 3 x tolerance to the average of the pair; call again to see what is left."
    res["next"] = ("Symmetric within tolerance." if symmetric else
                   "Look at each worst location: a one-sided part on purpose (a knob, a handle) is fine. Otherwise fix it "
                   "(symmetry_check fix=snap for small drift, or rebuild one half and add modifier_add type=MIRROR).")
    return res


# ------------------------------------------------------------------------------------------- surface scan
def _islands(nv, faces):
    parent = list(range(nv))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for f in faces:
        r = find(f[0])
        for v in f[1:]:
            s = find(v)
            if s != r:
                parent[s] = r
    return [find(f[0]) for f in faces]


@tool("surface_scan")
def surface_scan(a):
    objs = _subjects(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to scan")
    dg = bpy.context.evaluated_depsgraph_get()
    issues, passed, skipped = [], [], []
    lo, hi = core.world_bbox(objs)
    diag = max(1e-6, (hi - lo).length)
    nloc = a["max_locations"]

    def issue(sev, problem, objects, where, fix, why):
        issues.append({"severity": sev, "problem": problem, "objects": objects[:10], "where": where[:nloc], "fix": fix, "why": why})

    sliver_o, ngon_o, smear_o, spike_o, pole_o, fold_o = {}, {}, {}, {}, {}, {}
    sliver_w, ngon_w, smear_w, spike_w, pole_w, fold_w = [], [], [], [], [], []
    bvhs = []
    total_faces = 0
    for o in objs:
        bm = bmesh.new()
        bm.from_object(o, dg)
        bm.transform(o.matrix_world)
        bm.faces.ensure_lookup_table()
        bm.verts.ensure_lookup_table()
        nf = len(bm.faces)
        total_faces += nf
        if not nf:
            bm.free()
            continue
        subsurf = any(m.type in ("SUBSURF", "MULTIRES") and m.show_viewport for m in o.modifiers)
        size = max(1e-9, max(o.dimensions))
        # slivers: needle triangles shade as streaks, and pinch under subdivision
        sl = 0
        for f in bm.faces:
            ar = f.calc_area()
            if ar <= 0:
                continue
            e2 = max(e.calc_length() for e in f.edges) ** 2
            if len(f.verts) == 3 and e2 / ar > 60:
                sl += 1
                if len(sliver_w) < nloc:
                    sliver_w.append(rnd(f.calc_center_median(), 4))
        if sl / nf > 0.03:
            sliver_o[o.name] = (sl, nf, subsurf)
        # warped n-gons: shading creases across them when smooth shaded
        ng = 0
        for f in bm.faces:
            if len(f.verts) > 4 and f.smooth:
                c = f.calc_center_median()
                n = f.normal
                dev = max(abs((v.co - c).dot(n)) for v in f.verts)
                span = max((v.co - c).length for v in f.verts)
                if span > 0 and dev / span > 0.03:
                    ng += 1
                    if len(ngon_w) < nloc:
                        ngon_w.append(rnd(c, 4))
        if ng:
            ngon_o[o.name] = ng
        # smooth shading stretched over a hard edge: dark smears along the edge (custom normals decide shading themselves)
        sm = 0
        custom = o.data.has_custom_normals or any(m.type in ("WEIGHTED_NORMAL", "NORMAL_EDIT", "DATA_TRANSFER") for m in o.modifiers)
        for e in ([] if custom else bm.edges):
            if len(e.link_faces) == 2 and e.smooth and all(f.smooth for f in e.link_faces):
                if e.calc_face_angle(0) > math.radians(a["hard_angle_deg"]):
                    sm += 1
                    if len(smear_w) < nloc:
                        smear_w.append(rnd((e.verts[0].co + e.verts[1].co) / 2, 4))
        if sm:
            smear_o[o.name] = sm
        # spikes: a vertex far out of its neighbourhood (sculpt or remesh noise)
        sp = 0
        for v in bm.verts:
            if len(v.link_edges) < 3:
                continue
            nb = [e.other_vert(v).co for e in v.link_edges]
            avg = sum(nb, Vector()) / len(nb)
            ln = sum(e.calc_length() for e in v.link_edges) / len(nb)
            if ln > 0 and (v.co - avg).length > 1.6 * ln and abs((v.co - avg).normalized().dot(v.normal)) > 0.8:
                sp += 1
                if len(spike_w) < nloc:
                    spike_w.append(rnd(v.co, 4))
        if sp:
            spike_o[o.name] = sp
        # poles of 6+ edges on a subdivided cage pinch
        if subsurf:
            cage = o.data
            val = np.zeros(len(cage.vertices), dtype=np.int64)
            ev = np.empty(len(cage.edges) * 2, dtype=np.int64)
            cage.edges.foreach_get("vertices", ev)
            np.add.at(val, ev, 1)
            bad = np.nonzero(val >= 6)[0]
            if len(bad):
                pole_o[o.name] = int(len(bad))
                for i in bad[:nloc - len(pole_w)]:
                    pole_w.append(rnd(o.matrix_world @ cage.vertices[int(i)].co, 4))
        # folds: a surface passing through itself (same connected piece)
        if nf <= a["max_faces_for_intersections"]:
            faces = [tuple(v.index for v in f.verts) for f in bm.faces]
            isl = _islands(len(bm.verts), faces)
            tree = BVHTree.FromBMesh(bm)
            pairs = tree.overlap(tree)
            fo = 0
            for i, j in pairs:
                if i >= j or isl[i] != isl[j]:
                    continue
                if set(faces[i]) & set(faces[j]):
                    continue
                fo += 1
                if len(fold_w) < nloc:
                    fold_w.append(rnd(bm.faces[i].calc_center_median(), 4))
            if fo:
                fold_o[o.name] = fo
            bvhs.append((o.name, tree, bm, size))
        else:
            skipped.append("%s: %d faces, intersection checks skipped (raise max_faces_for_intersections)" % (o.name, nf))
            bm.free()
    # z-fighting: coplanar faces of two different objects (or pieces) overlapping
    zf, zf_w = {}, []
    eps = max(1e-6, diag * a["coplanar_tolerance"])
    for ai in range(len(bvhs)):
        for bi in range(ai + 1, len(bvhs)):
            na, ta, bma, _ = bvhs[ai]
            nb_, tb, bmb, _ = bvhs[bi]
            n = 0
            # a face centre lying on the other object's surface, facing the same plane (tri-tri overlap misses coplanar faces)
            for bm1, t2, bm2 in ((bma, tb, bmb), (bmb, ta, bma)):
                for f in bm1.faces:
                    c = f.calc_center_median()
                    hit = t2.find_nearest(c, eps * 4)
                    if hit[0] is None or hit[3] > eps:
                        continue
                    # same direction only: faces pressed together back to back are hidden contact, not flicker
                    if f.normal.dot(bm2.faces[hit[2]].normal) < 0.999:
                        continue
                    n += 1
                    if len(zf_w) < nloc:
                        zf_w.append(rnd(c, 4))
            if n:
                zf["%s / %s" % (na, nb_)] = n
    for _n, _t, bm, _s in bvhs:
        bm.free()

    if zf:
        issue("high", "Coplanar overlapping faces between %d object pairs: they flicker (z-fight) in renders." % len(zf), list(zf), zf_w,
              {"tool": "set_transform", "note": "move one part 0.5-2 mm out of the other, or delete the hidden face (edit_delete)"},
              "Two surfaces in the same place render as a striped flicker.")
    else:
        passed.append("no z-fighting between objects")
    if fold_o:
        issue("low", "%d places where a surface passes through itself (invisible in most renders; matters for 3D printing, UVs and bakes)." % sum(fold_o.values()), list(fold_o), fold_w,
              {"tool": "sculpt_stroke", "args": {"brush": "smooth"}, "or": "voxel_remesh to rebuild a clean single surface"},
              "Self-intersections show as hard seams and break UVs, bakes and 3D prints.")
    elif bvhs:
        passed.append("no self-intersections")
    if smear_o:
        issue("medium", "%d hard edges are smooth shaded, which smears dark gradients across flat faces." % sum(smear_o.values()), list(smear_o), smear_w,
              {"tool": "shade", "args": {"object": list(smear_o)[0], "mode": "auto"}, "or": {"tool": "bevel_hard_edges", "args": {"objects": list(smear_o)}}},
              "Smooth shading over a corner sharper than %d degrees looks like a dirty smudge; mark it sharp or bevel it." % a["hard_angle_deg"])
    else:
        passed.append("no smooth shading over hard edges")
    if ngon_o:
        issue("medium", "%d warped n-gons on smooth-shaded surfaces (shading creases across them)." % sum(ngon_o.values()), list(ngon_o), ngon_w,
              {"tool": "edit_convert_faces", "args": {"object": list(ngon_o)[0], "to": "quads"}}, "Curved areas need quads or triangles.")
    else:
        passed.append("no warped n-gons")
    if pole_o:
        issue("medium", "%d vertices with 6 or more edges under subdivision: they pinch." % sum(pole_o.values()), list(pole_o), pole_w,
              {"note": "re-route the edge loops (edit_dissolve the extra edges), or bevel_hard_edges instead of subdivision for hard parts"},
              "Subdivision smooths a many-edged pole into a dimple or a star-shaped pinch.")
    else:
        passed.append("no pinching poles under subdivision")
    if spike_o:
        sev = "medium" if sum(spike_o.values()) > max(3, total_faces * 0.0005) else "low"
        issue(sev, "%d spike vertices stick out of their surroundings." % sum(spike_o.values()), list(spike_o), spike_w,
              {"tool": "sculpt_stroke", "args": {"brush": "smooth"}}, "Spikes catch the light as specks.")
    else:
        passed.append("no spikes")
    if sliver_o:
        subd = [n for n, (_s, _f, sub) in sliver_o.items() if sub]
        issue("medium" if subd else "low", "Needle-thin triangles make up %s." % ", ".join("%d%% of %s" % (round(100 * s / f), n) for n, (s, f, _sub) in sliver_o.items()),
              list(sliver_o), sliver_w,
              {"tool": "retopologize", "args": {"object": list(sliver_o)[0]}} if subd else {"note": "fine for a static decimated model with custom normals; for subdivision or deformation retopologize"},
              "Slivers shade as streaks and pinch under subdivision and deformation.")
    else:
        passed.append("no needle triangles")
    issues.sort(key=lambda d: -SEV[d["severity"]])
    score = max(0, 100 - sum({"high": 25, "medium": 10, "low": 3}[d["severity"]] for d in issues))
    res = {"clean": not [i for i in issues if i["severity"] != "low"], "score": score, "issues": issues, "passed": passed,
           "faces_scanned": total_faces}
    if skipped:
        res["skipped"] = skipped
    res["next"] = "Fix from the top, then scan again. render_view mode=normals shows shading problems as colour jumps." if issues else \
        "No shading artifacts measured. render_view mode=shaded and look anyway."
    return res


# ------------------------------------------------------------------------------------------- edges
def _suggest_angle(hist):
    """Threshold in the quietest gap between the curved (small angle) and hard (large angle) edge populations."""
    best, best_w = 30, None
    for t in range(20, 81, 5):
        w = sum(hist[b] for b in range(max(0, t // 5 - 1), min(36, t // 5 + 1)))
        w += 1e-9 * abs(t - 30)
        if best_w is None or w < best_w:
            best, best_w = t, w
    return best


@tool("edge_analysis")
def edge_analysis(a):
    o = core.get_obj(a, mesh=True)
    me = o.data
    bm = bmesh.new()
    bm.from_mesh(me)
    sc = Vector(o.matrix_world.to_scale())
    hist = [0.0] * 36
    data = []
    boundary = 0
    for e in bm.edges:
        ln = ((e.verts[0].co - e.verts[1].co) * sc).length
        if len(e.link_faces) != 2:
            boundary += len(e.link_faces) < 2
            continue
        ang = math.degrees(e.calc_face_angle(0))
        hist[min(35, int(ang // 5))] += ln
        data.append((e.index, ang, ln))
    total = sum(hist) or 1.0
    angle = a.get("angle_deg") or _suggest_angle(hist)
    hard = [d for d in data if d[1] >= angle]
    curved = sum(ln for _i, ang, ln in data if 1 < ang < angle)
    flat = sum(ln for _i, ang, ln in data if ang <= 1)
    hard_share = sum(d[2] for d in hard) / total
    kind = ("hard surface (flat panels meeting at corners)" if flat / total > 0.6 or hard_share > 0.4 else
            "organic or curved (smooth surface, few corners)" if curved / total > 0.6 else "mixed (curved panels with hard corners)")
    res = {"object": o.name, "edges": len(bm.edges), "boundary_edges": boundary, "suggested_angle_deg": angle, "kind": kind,
           "hard_edges": len(hard), "hard_edge_length": round(sum(d[2] for d in hard), 4),
           "share_by_length": {"flat": round(flat / total, 3), "curved": round(curved / total, 3), "hard": round(sum(d[2] for d in hard) / total, 3)},
           "histogram_deg": {"%d-%d" % (i * 5, i * 5 + 5): round(hist[i] / total, 3) for i in range(36) if hist[i] / total >= 0.005}}
    if boundary:
        res["open_edges_note"] = "%d edges border a hole; a closed solid has none (validate_mesh lists them)." % boundary
    mark = a["mark"]
    if mark != "none":
        hard_ids = {d[0] for d in hard}
        val = float(a["value"])
        if mark == "sharp":
            for e in bm.edges:
                if e.index in hard_ids:
                    e.smooth = False
                elif a["clear_others"]:
                    e.smooth = True
            bm.to_mesh(me)
        elif mark == "seam":
            for e in bm.edges:
                if e.index in hard_ids:
                    e.seam = True
                elif a["clear_others"]:
                    e.seam = False
            bm.to_mesh(me)
        else:
            bm.to_mesh(me)
            name = "crease_edge" if mark == "crease" else "bevel_weight_edge"
            att = me.attributes.get(name) or me.attributes.new(name, "FLOAT", "EDGE")
            vals = np.zeros(len(me.edges), dtype=np.float32)
            if not a["clear_others"]:
                att.data.foreach_get("value", vals)
            for i in hard_ids:
                vals[i] = val
            att.data.foreach_set("value", vals)
        me.update()
        res["marked"] = {"as": mark, "edges": len(hard_ids), "value": val if mark in ("crease", "bevel_weight") else None}
        if a["add_modifiers"]:
            added = []
            dims = [d for d in o.dimensions if d > 1e-6] or [1.0]
            if mark == "bevel_weight":
                m = o.modifiers.new("MF_Bevel", "BEVEL")
                m.limit_method = "WEIGHT"
                m.width = a.get("bevel_width") or min(dims) * 0.02
                m.segments = 3
                m.harden_normals = True
                w = o.modifiers.new("MF_WeightedNormal", "WEIGHTED_NORMAL")
                w.keep_sharp = True
                added += [m.name, w.name]
            elif mark == "crease":
                m = o.modifiers.new("MF_Subdivision", "SUBSURF")
                m.levels, m.render_levels = 2, 3
                m.use_creases = True
                added.append(m.name)
            elif mark == "sharp":
                core.run("shade", object=o.name, mode="smooth")
                added.append("smooth shading (sharp edges stay hard)")
            for p in o.data.polygons:
                p.use_smooth = True
            res["modifiers_added"] = added
    bm.free()
    res["next"] = {"none": "To use it: mark=crease with add_modifiers=true (subdivision keeps the hard rings sharp), mark=bevel_weight "
                           "with add_modifiers=true (only the hard edges get rounded), or mark=sharp for flat shading on corners.",
                   "crease": "render_view mode=clay: hard rings stay crisp under subdivision. Too pinched? Lower value to 0.7-0.9.",
                   "bevel_weight": "render_view mode=shaded: every hard edge now catches a highlight.",
                   "sharp": "render_view mode=shaded.", "seam": "uv_unwrap method=unwrap uses these seams."}[mark]
    return res


# ------------------------------------------------------------------------------------------- repetition
def _signature(o):
    me = o.data
    d = o.dimensions
    sc = o.matrix_world.to_scale()
    local = [round(d[i] / max(1e-9, abs(sc[i])), 3) for i in range(3)]
    return (me.name if me.users > 1 else None) or (len(me.vertices), len(me.polygons), tuple(local))


@tool("repetition_check")
def repetition_check(a):
    objs = _subjects(a.get("objects"))
    groups = {}
    for o in objs:
        groups.setdefault(_signature(o), []).append(o)
    found = []
    rng = random.Random(a["seed"])
    for key, grp in groups.items():
        if len(grp) < a["min_copies"]:
            continue
        rots = [o.matrix_world.to_euler() for o in grp]
        zr = np.array([r.z for r in rots])
        # circular spread of the turn about the vertical, in degrees
        spread = math.degrees(math.sqrt(-2 * math.log(max(1e-9, abs(np.mean(np.exp(1j * zr)))))))
        sc = np.array([o.matrix_world.to_scale().length for o in grp])
        scale_var = float(sc.std() / max(1e-9, sc.mean()))
        mats = {tuple(s.material.name if s.material else "" for s in o.material_slots) for o in grp}
        stamped = spread < a["min_turn_deg"] and scale_var < a["min_scale_variation"] and len(mats) == 1
        entry = {"copies": len(grp), "objects": [o.name for o in grp[:12]], "turn_spread_deg": round(spread, 1),
                 "scale_variation": round(scale_var, 4), "material_sets": len(mats), "stamped": stamped}
        if stamped and a["fix"] == "vary":
            for o in grp:
                if a["turn"]:
                    o.rotation_euler.z += math.radians(rng.uniform(-180, 180))
                if a["scale_jitter"] > 0:
                    f = 1 + rng.uniform(-a["scale_jitter"], a["scale_jitter"])
                    o.scale = (o.scale[0] * f, o.scale[1] * f, o.scale[2] * f)
            entry["varied"] = True
        found.append(entry)
    found.sort(key=lambda e: (-e["stamped"], -e["copies"]))
    stamped = [e for e in found if e["stamped"]]
    res = {"groups": found[:30], "stamped_groups": len(stamped), "objects_checked": len(objs)}
    if stamped and a["fix"] != "vary":
        res["next"] = ("%d groups of identical copies all face the same way at the same size, which reads as a repeated stamp. "
                       "repetition_check fix=vary turns and resizes them; for new copies use scatter_on_surface, which varies them."
                       % len(stamped))
    elif not stamped:
        res["next"] = "No stamped repetition found."
    else:
        res["next"] = "Varied. Mechanical parts that must line up (bolts on a flange, wheels) should not be turned: restore if needed."
    return res
