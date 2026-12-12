"""critique: an automatic art review that finds the flaws reviewers mark down most often, each with the tool call that
fixes it. It measures, so it catches what a quick look misses: parts floating a few millimetres off what they belong
to, a model hovering above the ground, knife-sharp unbevelled primitives, flat untextured materials, one colour
everywhere, faceted curves, too little detail, and a beauty shot where the subject is small or off-centre.
"""
import math

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import core
from .core import rnd, tool

SEV = {"high": 3, "medium": 2, "low": 1}


def _mesh_data(o, dg):
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    mw = o.matrix_world
    verts = [mw @ v.co for v in me.vertices]
    polys = [tuple(p.vertices) for p in me.polygons]
    smooth = sum(1 for p in me.polygons if p.use_smooth)
    mats = [p.material_index for p in me.polygons]
    areas = [p.area for p in me.polygons]
    ev.to_mesh_clear()
    return verts, polys, smooth, mats, areas


def _islands(n_verts, polys):
    parent = list(range(n_verts))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for p in polys:
        r = find(p[0])
        for v in p[1:]:
            rv = find(v)
            if rv != r:
                parent[rv] = r
    return [find(i) for i in range(n_verts)]


def _is_flat_material(m):
    if m is None:
        return True
    if not m.use_nodes:
        return True
    nodes = m.node_tree.nodes
    b = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    if b is None:
        return False
    if b.inputs["Base Color"].links or b.inputs["Roughness"].links or b.inputs["Normal"].links:
        return False
    if any(n.type in ("TEX_IMAGE", "TEX_NOISE", "TEX_VORONOI", "TEX_WAVE", "TEX_MUSGRAVE", "BUMP") for n in nodes):
        return False
    if (b.inputs["Emission Strength"].default_value if "Emission Strength" in b.inputs else 0) > 0.5:
        return False
    return True


@tool("critique")
def critique(a):
    from .tools_craft import subjects
    objs = [o for o in subjects(a.get("objects")) if o.type == "MESH" and o.visible_get()]
    if not objs:
        return {"score": 0, "issues": [{"severity": "high", "problem": "There is no visible mesh to review.", "fix": None}], "passed": []}
    dg = bpy.context.evaluated_depsgraph_get()
    lo, hi = core.world_bbox(objs)
    size = hi - lo
    diag = max(1e-6, size.length)
    tol = a.get("contact_tolerance") or max(0.0015, diag * 0.004)
    issues, passed = [], []

    def issue(sev, problem, objects=None, fix=None, why=None):
        d = {"severity": sev, "problem": problem}
        if objects:
            d["objects"] = objects[:12] + (["... %d more" % (len(objects) - 12)] if len(objects) > 12 else [])
        if why:
            d["why"] = why
        d["fix"] = fix
        issues.append(d)

    # ---------------------------------------------------------------- gather geometry
    all_verts, all_polys, owner = [], [], []
    per = {}
    for oi, o in enumerate(objs):
        verts, polys, smooth, mats, areas = _mesh_data(o, dg)
        if not polys:
            continue
        isl = _islands(len(verts), polys)
        base = len(all_verts)
        all_verts += verts
        for p in polys:
            all_polys.append(tuple(base + v for v in p))
            owner.append((oi, isl[p[0]]))
        per[o.name] = dict(verts=verts, polys=polys, smooth=smooth, mats=mats, areas=areas, isl=isl, oi=oi)
    if not all_polys:
        return {"score": 0, "issues": [{"severity": "high", "problem": "The meshes have no faces.", "fix": None}], "passed": []}
    bvh = BVHTree.FromPolygons(all_verts, all_polys)

    # ---------------------------------------------------------------- ground
    ground_ok = abs(lo.z) <= max(tol, size.z * 0.01)
    if a["expect_ground"]:
        if lo.z > max(tol, size.z * 0.01):
            issue("high", "The model floats %.1f mm above the ground (lowest point z = %.4g)." % (lo.z * 1000, lo.z), None,
                  {"tool": "snap_to_surface", "args": {"object": "<the root object>"}, "or": {"tool": "finalize_asset", "args": {"ground": True}}},
                  "A model that hovers casts a detached shadow and reads as unfinished.")
        elif lo.z < -max(tol, size.z * 0.01):
            issue("high", "The model sinks %.1f mm below the ground (lowest point z = %.4g)." % (-lo.z * 1000, lo.z), None,
                  {"tool": "finalize_asset", "args": {"ground": True}})
        else:
            passed.append("sits on the ground")

    # ---------------------------------------------------------------- floating parts and detached pieces
    # every piece must connect to the ground through pieces that touch: union-find over contacts
    floating = []
    checked = 0
    parent = {"G": "G"}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x, y):
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[rx] = ry

    pieces = {}
    for name, d in per.items():
        groups = {}
        for i, r in enumerate(d["isl"]):
            groups.setdefault(r, []).append(i)
        if len(groups) > a["max_islands_per_object"]:
            union((d["oi"], "all"), "G")
            for r in groups:
                union((d["oi"], r), "G")
            continue
        for r, idx in groups.items():
            key = (d["oi"], r)
            find(key)
            checked += 1
            pts = [d["verts"][i] for i in idx]
            pieces[key] = (name, pts, len(groups) > 1)
            if min(p.z for p in pts) - lo.z <= tol:
                union(key, "G")
            step = max(1, len(pts) // 120)
            seen = set()
            reach = max(tol * 4, diag * 0.06)
            for p in pts[::step]:
                best = {}
                for hit in bvh.find_nearest_range(p, reach):
                    other = owner[hit[2]]
                    if other == key:
                        continue
                    if other not in best or hit[3] < best[other][3]:
                        best[other] = hit
                for other, hit in best.items():
                    if other in seen:
                        continue
                    # touching, or sunk inside the other piece (behind its nearest face)
                    if hit[3] <= tol or (p - hit[0]).dot(hit[1]) < 0:
                        seen.add(other)
                        union(key, other)
    g = find("G")
    for key, (name, pts, many) in pieces.items():
        if find(key) != g:
            gap = None
            for p in pts[::max(1, len(pts) // 30)]:
                for hit in bvh.find_nearest_range(p, diag * 0.25):
                    if find(owner[hit[2]]) != find(key):
                        gap = hit[3] if gap is None else min(gap, hit[3])
            floating.append((name, many, gap))
    if floating:
        objs_f = sorted({n for n, _many, _g in floating})
        gaps = [g for _n, _m, g in floating if g is not None]
        piece = "part" if all(not m for _n, m, _g in floating) else "piece"
        issue("high", "%d %ss float free: they touch nothing that leads down to the ground%s." % (len(floating), piece,
              " (gaps up to %.1f mm)" % (max(gaps) * 1000) if gaps else ""), objs_f,
              {"tool": "snap_to_surface", "args": {"object": objs_f[0], "target": "<what it belongs on>", "embed": round(tol, 4)}},
              "Gaps between parts are the most common reason reviewers call a model 'a pile of parts'.")
    else:
        passed.append("every part touches the rest (%d pieces checked)" % checked)

    # ---------------------------------------------------------------- raw primitives and hard edges
    raw = []
    for o in objs:
        d = per.get(o.name)
        if d is None:
            continue
        if any(m.type in ("BEVEL", "SUBSURF") for m in o.modifiers):
            continue
        if len(d["verts"]) <= 64:
            me = o.data
            bm = bmesh.new()
            bm.from_mesh(me)
            sharp = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(60)]
            if len(sharp) >= 4:
                raw.append(o.name)
            bm.free()
    if raw:
        issue("medium", "%d parts are raw primitives with knife-sharp edges (no bevel), which look like untouched cubes and cylinders." % len(raw), raw,
              {"tool": "bevel_hard_edges", "args": {"objects": raw[:20]}},
              "Real objects have rounded edges that catch a highlight. Better still, rebuild such parts with a kit (create_housing, create_knob, create_handle).")
    else:
        passed.append("no raw primitives")

    # ---------------------------------------------------------------- faceting
    faceted = []
    for o in objs:
        d = per.get(o.name)
        if d is None or len(d["polys"]) < 60:
            continue
        if d["smooth"] / len(d["polys"]) < 0.2:
            me = o.data
            bm = bmesh.new()
            bm.from_mesh(me)
            gentle = sum(1 for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) < math.radians(25))
            total = max(1, len(bm.edges))
            bm.free()
            if gentle / total > 0.6:
                faceted.append(o.name)
    if faceted and not a["low_poly_style"]:
        issue("medium", "%d curved meshes are flat shaded, so they show facets." % len(faceted), faceted,
              {"tool": "shade", "args": {"object": faceted[0], "mode": "auto"}})
    elif not faceted:
        passed.append("curved surfaces are smooth shaded")

    # ---------------------------------------------------------------- materials
    mats_used = {}
    area_by_mat = {}
    for o in objs:
        d = per.get(o.name)
        if d is None:
            continue
        slots = o.data.materials
        for mi, ar in zip(d["mats"], d["areas"]):
            m = slots[mi] if mi < len(slots) else None
            key = m.name if m else "<none>"
            mats_used[key] = m
            area_by_mat[key] = area_by_mat.get(key, 0.0) + ar
    total_area = max(1e-12, sum(area_by_mat.values()))
    if "<none>" in mats_used and area_by_mat["<none>"] / total_area > 0.02:
        nm = [o.name for o in objs if o.name in per and (not o.data.materials or None in list(o.data.materials))]
        issue("high", "%.0f%% of the surface has no material (renders plain white-grey)." % (100 * area_by_mat["<none>"] / total_area), nm,
              {"tool": "material_preset", "args": {"name": "<name>", "preset": "<look>", "assign_to": nm[:1]}})
    flat = [k for k, m in mats_used.items() if m is not None and _is_flat_material(m)]
    flat_area = sum(area_by_mat[k] for k in flat) / total_area
    if flat_area > 0.4:
        issue("medium", "%.0f%% of the surface uses flat colour-only materials (%s): no grain, wear or roughness variation, so it reads as plastic CG." % (100 * flat_area, ", ".join(flat[:6])),
              None, {"tool": "material_preset", "args": {"name": flat[0], "preset": "<wood|painted_metal|fabric|...>", "assign_to": "<objects>"}},
              "Finished looks (material_preset, or the kits, which bring their own) add grain, bump and roughness detail.")
    elif any(m is not None for m in mats_used.values()):
        passed.append("materials have surface detail (%d%% flat)" % round(100 * flat_area))
    top = max(area_by_mat.items(), key=lambda kv: kv[1]) if area_by_mat else None
    if top and top[0] != "<none>" and len(per) >= 3 and top[1] / total_area > 0.85 and len(mats_used) < 3:
        issue("medium", "One material (%s) covers %.0f%% of the model: parts don't separate visually." % (top[0], 100 * top[1] / total_area), None,
              {"tool": "material_preset", "args": {"name": "<accent>", "preset": "<a contrasting look>", "assign_to": "<the parts that should differ>"}})

    # ---------------------------------------------------------------- detail
    tris = sum(len(p) - 2 for p in all_polys)
    n_parts = len(per)
    if tris < a["min_triangles"] and not a["low_poly_style"]:
        issue("medium", "Only %d triangles: the model is likely too simple to read as finished." % tris, None,
              {"tool": "guide", "args": {"topic": "common_flaws"}}, "Add the secondary parts a viewer expects (trim, fasteners, panels, feet, handles).")
    else:
        passed.append("%d triangles over %d objects" % (tris, n_parts))

    # ---------------------------------------------------------------- beauty framing
    cam = core.scene().camera
    framing = None
    if cam is not None and a["check_camera"]:
        from bpy_extras.object_utils import world_to_camera_view
        sc = core.scene()
        corners = [Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
        pts = [world_to_camera_view(sc, cam, c) for c in corners]
        if all(p.z > 0 for p in pts):
            xs = [p.x for p in pts]
            ys = [p.y for p in pts]
            w = min(1.0, max(xs)) - max(0.0, min(xs))
            h = min(1.0, max(ys)) - max(0.0, min(ys))
            fill = max(w, h)
            cx = (max(0.0, min(xs)) + min(1.0, max(xs))) / 2 - 0.5
            cy = (max(0.0, min(ys)) + min(1.0, max(ys))) / 2 - 0.5
            cut = min(xs) < -0.02 or max(xs) > 1.02 or min(ys) < -0.02 or max(ys) > 1.02
            framing = {"camera": cam.name, "fill": round(fill, 3), "offset": [round(cx, 3), round(cy, 3)], "cut_off": cut}
            if cut:
                issue("high", "The camera %r cuts the model off at the frame edge." % cam.name, None,
                      {"tool": "studio_shot", "args": {"filepath": "<RUN>/beauty.png"}}, "studio_shot frames the whole model and lights it.")
            elif fill < 0.5 or abs(cx) > 0.15 or abs(cy) > 0.15:
                issue("high", "In camera %r the model fills only %.0f%% of the frame%s." % (cam.name, fill * 100, " and sits off-centre" if abs(cx) > 0.15 or abs(cy) > 0.15 else ""), None,
                      {"tool": "studio_shot", "args": {"filepath": "<RUN>/beauty.png"}}, "A small subject in a big empty frame is marked down for appeal and lighting.")
            else:
                passed.append("camera frames the model (%.0f%% fill)" % (fill * 100))
        else:
            issue("medium", "Part of the model is behind the camera %r." % cam.name, None, {"tool": "studio_shot", "args": {"filepath": "<RUN>/beauty.png"}})
    # ---------------------------------------------------------------- requirements
    try:
        from .tools_craft import _reqs
        req = _reqs()
        open_items = [x for x in req["items"] if x.get("status") in ("not met", "partly", "open")]
        if open_items:
            issue("high" if any(x.get("status") == "not met" for x in open_items) else "low",
                  "%d of %d requirements are not met yet: %s" % (len(open_items), len(req["items"]), "; ".join("%s %s (%s)" % (x["id"], x["text"], x["status"]) for x in open_items[:6])),
                  None, {"tool": "requirements", "args": {"action": "check"}})
        elif req["items"]:
            passed.append("all %d requirements met" % len(req["items"]))
    except Exception:
        pass
    issues.sort(key=lambda d: -SEV[d["severity"]])
    score = max(0, 100 - sum({"high": 18, "medium": 8, "low": 3}[d["severity"]] for d in issues))
    out = {"score": score, "issues": issues, "passed": passed, "dimensions": rnd(size), "triangles": tris, "objects": n_parts}
    if framing:
        out["framing"] = framing
    out["next"] = ("Fix the issues from the top (each has a fix call), then call critique again." if issues
                   else "No measurable flaws. Look at a studio_shot and judge form and appeal by eye.")
    return out
