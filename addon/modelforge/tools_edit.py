"""Edit-mode operations as tools. They run on a BMesh in object mode, so they work headless
and never depend on the viewport. Selection is stored in the mesh's own select flags."""
import math

import bmesh
from mathutils import Matrix, Vector, Euler, kdtree

from . import core
from .core import ToolError, rnd, tool


def _elems(bm, domain):
    return {"VERT": bm.verts, "EDGE": bm.edges, "FACE": bm.faces}[domain]


def _center(e):
    if isinstance(e, bmesh.types.BMVert):
        return e.co
    if isinstance(e, bmesh.types.BMEdge):
        return (e.verts[0].co + e.verts[1].co) / 2
    return e.calc_center_median()


def _normal(e):
    if isinstance(e, bmesh.types.BMEdge):
        n = Vector((0, 0, 0))
        for f in e.link_faces:
            n += f.normal
        return n.normalized() if n.length > 1e-12 else n
    return e.normal


def _set_selection(bm, domain, chosen):
    for seq in (bm.verts, bm.edges, bm.faces):
        for x in seq:
            x.select = False
    for x in chosen:
        x.select_set(True)
    bm.select_mode = {domain}
    bm.select_flush_mode()
    core.scene().tool_settings.mesh_select_mode = (domain == "VERT", domain == "EDGE", domain == "FACE")


def _sel(bm, domain, what="elements"):
    out = [x for x in _elems(bm, domain) if x.select]
    if not out:
        raise ToolError("NOTHING_SELECTED", "No %s are selected" % what,
                        hint="Call select_elements first (for example by=normal_direction, box, indices or all).")
    return out


def _sel_bbox(obj, bm):
    pts = [obj.matrix_world @ v.co for v in bm.verts if v.select]
    if not pts:
        return None
    return {"min": rnd([min(p[i] for p in pts) for i in range(3)]), "max": rnd([max(p[i] for p in pts) for i in range(3)])}


def _counts(bm):
    return {"verts": len(bm.verts), "edges": len(bm.edges), "faces": len(bm.faces)}


def edge_loop(start):
    out, seen = [start], {start}
    for v0 in start.verts:
        e, v = start, v0
        while True:
            nxt = None
            if len(e.link_faces) == 1 or not e.link_faces:
                cands = [x for x in v.link_edges if x is not e and len(x.link_faces) == len(e.link_faces)]
                nxt = cands[0] if len(cands) == 1 else None
            elif len(v.link_edges) == 4:
                faces = set(e.link_faces)
                cands = [x for x in v.link_edges if x is not e and not (set(x.link_faces) & faces)]
                nxt = cands[0] if len(cands) == 1 else None
            if nxt is None or nxt in seen:
                break
            seen.add(nxt)
            out.append(nxt)
            v = nxt.other_vert(v)
            e = nxt
    return out


def edge_ring(start):
    """Ring of edges across quads, each with an orientation (start_vert, end_vert) consistent with start."""
    orient = {start: (start.verts[0], start.verts[1])}
    order, stack = [start], [start]
    while stack:
        e = stack.pop()
        s, _t = orient[e]
        for f in e.link_faces:
            if len(f.verts) != 4:
                continue
            ev = set(e.verts)
            opp = next((x for x in f.edges if not (set(x.verts) & ev)), None)
            if opp is None or opp in orient:
                continue
            a, b = opp.verts
            a_side = any(set(x.verts) == {s, a} for x in f.edges)
            orient[opp] = (a, b) if a_side else (b, a)
            order.append(opp)
            stack.append(opp)
    return order, orient


@tool("select_elements")
def select_elements(a):
    o = core.get_obj(a, mesh=True)
    by, domain, action = a["by"], a["domain"], a["action"]
    if by in ("sharp_edges", "edge_loop", "edge_ring"):
        domain = "EDGE"
    world = a["space"] == "world"
    mw = o.matrix_world if world else Matrix.Identity(4)
    nm = mw.to_3x3().inverted_safe().transposed()

    def need(*keys):
        for k in keys:
            if a.get(k) is None:
                raise ToolError("MISSING_ARGUMENT", "by=%s needs argument %r" % (by, k))

    with core.edit_bm(o) as bm:
        elems = list(_elems(bm, domain))
        current = {x for x in elems if x.select}
        if by == "all":
            chosen = set(elems)
        elif by == "none":
            chosen, action = set(), "replace"
        elif by == "invert":
            chosen, action = set(elems) - current, "replace"
        elif by in ("indices", "edge_loop", "edge_ring"):
            need("indices")
            n = len(elems)
            bad = [i for i in a["indices"] if i < 0 or i >= n]
            if bad:
                raise ToolError("INDEX_OUT_OF_RANGE", "%s indices out of range: %s (mesh has %d)" % (domain, bad[:10], n))
            chosen = {elems[i] for i in a["indices"]}
            if by == "edge_loop":
                chosen = {x for e in list(chosen) for x in edge_loop(e)}
            elif by == "edge_ring":
                chosen = {x for e in list(chosen) for x in edge_ring(e)[0]}
        elif by == "plane_side":
            need("plane_point", "plane_normal")
            p, nrm = Vector(a["plane_point"]), Vector(a["plane_normal"])
            if nrm.length < 1e-12:
                raise ToolError("BAD_ARGUMENT", "plane_normal must not be zero")
            chosen = {x for x in elems if (mw @ _center(x) - p).dot(nrm) > 1e-7}
        elif by == "normal_direction":
            need("direction")
            d = Vector(a["direction"])
            if d.length < 1e-12:
                raise ToolError("BAD_ARGUMENT", "direction must not be zero")
            d.normalize()
            cos = math.cos(math.radians(a["angle_deg"]))
            chosen = set()
            for x in elems:
                n_ = nm @ _normal(x)
                if n_.length > 1e-12 and n_.normalized().dot(d) >= cos - 1e-9:
                    chosen.add(x)
        elif by == "box":
            need("box_min", "box_max")
            lo, hi = a["box_min"], a["box_max"]
            chosen = {x for x in elems if all(lo[i] - 1e-7 <= (mw @ _center(x))[i] <= hi[i] + 1e-7 for i in range(3))}
        elif by == "radius":
            need("center", "radius")
            c = Vector(a["center"])
            chosen = {x for x in elems if (mw @ _center(x) - c).length <= a["radius"]}
        elif by == "boundary":
            if domain == "EDGE":
                chosen = {e for e in elems if len(e.link_faces) == 1}
            elif domain == "VERT":
                chosen = {v for v in elems if any(len(e.link_faces) == 1 for e in v.link_edges)}
            else:
                chosen = {f for f in elems if any(len(e.link_faces) == 1 for e in f.edges)}
        else:  # sharp_edges
            limit = math.radians(a["angle_deg"])
            chosen = {e for e in elems if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > limit}
        if action == "add":
            chosen = current | chosen
        elif action == "remove":
            chosen = current - chosen
        elif action == "intersect":
            chosen = current & chosen
        _set_selection(bm, domain, chosen)
        idx = sorted(x.index for x in chosen)
        return {"object": o.name, "domain": domain, "selected": core.sel_counts(bm), "indices": idx[:50],
                "indices_truncated": len(idx) > 50, "bbox_world": _sel_bbox(o, bm)}


def _scale_warning(o):
    if any(abs(s - 1.0) > 1e-4 for s in o.scale):
        return "Object has unapplied scale %s; distances are in local units. Run apply_transforms first for exact meters." % rnd(o.scale, 4)
    return None


def _finish(o, bm, out):
    w = _scale_warning(o)
    if w:
        out["warning"] = w
    out.update(_counts(bm))
    out["selected"] = core.sel_counts(bm)
    return out


@tool("edit_extrude")
def edit_extrude(a):
    o = core.get_obj(a, mesh=True)
    if a.get("vector") is None and a.get("distance") is None:
        raise ToolError("MISSING_ARGUMENT", "Give distance (along normals) or vector")
    inv = o.matrix_world.to_3x3().inverted_safe()
    with core.edit_bm(o) as bm:
        faces = _sel(bm, "FACE", "faces")
        vec = inv @ Vector(a["vector"]) if a.get("vector") is not None else None
        if a["individual"]:
            new_faces = bmesh.ops.extrude_discrete_faces(bm, faces=faces)["faces"]
            for f in new_faces:
                off = vec if vec is not None else f.normal * a["distance"]
                for v in f.verts:
                    v.co += off
        else:
            if vec is None:
                n = Vector((0, 0, 0))
                for f in faces:
                    n += f.normal * f.calc_area()
                if n.length < 1e-12:
                    raise ToolError("BAD_ARGUMENT", "Selected faces have no common direction; pass vector instead of distance")
                vec = n.normalized() * a["distance"]
            ret = bmesh.ops.extrude_face_region(bm, geom=faces)
            new_faces = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMFace)]
            bmesh.ops.translate(bm, vec=vec, verts=[g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)])
            stale = [f for f in faces if f.is_valid]
            if stale:
                bmesh.ops.delete(bm, geom=stale, context="FACES_ONLY")
        new_faces = [f for f in new_faces if f.is_valid]
        bm.normal_update()
        _set_selection(bm, "FACE", new_faces)
        return _finish(o, bm, {"new_faces": len(new_faces)})


@tool("edit_inset")
def edit_inset(a):
    o = core.get_obj(a, mesh=True)
    with core.edit_bm(o) as bm:
        faces = _sel(bm, "FACE", "faces")
        if a["individual"]:
            ret = bmesh.ops.inset_individual(bm, faces=faces, thickness=a["thickness"], depth=a["depth"], use_even_offset=True)
        else:
            ret = bmesh.ops.inset_region(bm, faces=faces, thickness=a["thickness"], depth=a["depth"],
                                         use_even_offset=True, use_boundary=True)
        _set_selection(bm, "FACE", [f for f in faces if f.is_valid])
        return _finish(o, bm, {"new_faces": len(ret["faces"])})


@tool("edit_bevel")
def edit_bevel(a):
    o = core.get_obj(a, mesh=True)
    with core.edit_bm(o) as bm:
        nf = len(bm.faces)
        if a["affect"] == "EDGES":
            geom = _sel(bm, "EDGE", "edges")
            geom = geom + list({v for e in geom for v in e.verts})
        else:
            geom = _sel(bm, "VERT", "vertices")
        ret = bmesh.ops.bevel(bm, geom=geom, offset=a["width"], offset_type="OFFSET", segments=a["segments"],
                              profile=a["profile"], affect=a["affect"], clamp_overlap=a["clamp_overlap"])
        _set_selection(bm, "FACE", [f for f in ret["faces"] if f.is_valid])
        return _finish(o, bm, {"new_faces": len(bm.faces) - nf})


@tool("edit_loop_cut")
def edit_loop_cut(a):
    o = core.get_obj(a, mesh=True)
    with core.edit_bm(o) as bm:
        if a["edge"] < 0 or a["edge"] >= len(bm.edges):
            raise ToolError("INDEX_OUT_OF_RANGE", "Edge %d is out of range; mesh has %d edges" % (a["edge"], len(bm.edges)))
        e0 = bm.edges[a["edge"]]
        ring, orient = edge_ring(e0)
        if len(ring) < 2:
            raise ToolError("NO_EDGE_RING", "Edge %d is not part of a ring of quads, so a loop cut cannot run through it" % a["edge"],
                            hint="Loop cuts need quad faces on at least one side of the edge.")
        flip = False
        if a.get("toward") is not None:
            s, t = orient[e0]
            d = o.matrix_world.to_3x3() @ (t.co - s.co)
            flip = d.dot(Vector(a["toward"])) < 0
        cuts = a["cuts"]
        fracs = [a["fraction"]] if cuts == 1 else [(k + 1) / (cuts + 1) for k in range(cuts)]
        loops = [[] for _ in fracs]
        for e in ring:
            s, t = orient[e]
            if flip:
                s, t = t, s
            cur, start, done = e, s, 0.0
            for k, f in enumerate(fracs):
                local = (f - done) / (1.0 - done)
                _new_edge, nv = bmesh.utils.edge_split(cur, start, local)
                loops[k].append(nv)
                done = f
                start = nv
                cur = next(x for x in nv.link_edges if x.other_vert(nv) is t)
        new_edges = []
        for verts in loops:
            new_edges += bmesh.ops.connect_verts(bm, verts=verts)["edges"]
        bm.verts.index_update()
        allv = [v for verts in loops for v in verts]
        _set_selection(bm, "EDGE", new_edges)
        c = Vector((0, 0, 0))
        for v in loops[0]:
            c += v.co
        return _finish(o, bm, {"ring_edges": len(ring), "new_verts": len(allv),
                               "loop_center": rnd(o.matrix_world @ (c / len(loops[0])))})


@tool("edit_subdivide")
def edit_subdivide(a):
    o = core.get_obj(a, mesh=True)
    with core.edit_bm(o) as bm:
        edges = _sel(bm, "EDGE", "edges")
        bmesh.ops.subdivide_edges(bm, edges=edges, cuts=a["cuts"], smooth=a["smoothness"], use_grid_fill=True)
        return _finish(o, bm, {})


@tool("edit_bridge")
def edit_bridge(a):
    o = core.get_obj(a, mesh=True)
    with core.edit_bm(o) as bm:
        edges = _sel(bm, "EDGE", "edges")
        try:
            ret = bmesh.ops.bridge_loops(bm, edges=edges)
        except RuntimeError as e:
            raise ToolError("BRIDGE_FAILED", "Could not bridge the selection: %s" % e,
                            hint="Select exactly two open edge loops (select_elements by=boundary selects all open edges).")
        if not ret["faces"]:
            raise ToolError("BRIDGE_FAILED", "Bridge created no faces", hint="Select exactly two open edge loops.")
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        return _finish(o, bm, {"new_faces": len(ret["faces"])})


@tool("edit_fill")
def edit_fill(a):
    o = core.get_obj(a, mesh=True)
    method = a["method"]
    with core.edit_bm(o) as bm:
        before = len(bm.faces)
        if method == "holes":
            bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if len(e.link_faces) == 1], sides=0)
        else:
            edges = _sel(bm, "EDGE", "edges")
            try:
                if method == "ngon":
                    bmesh.ops.edgeloop_fill(bm, edges=edges)
                elif method == "grid":
                    bmesh.ops.grid_fill(bm, edges=edges)
                else:
                    bmesh.ops.triangle_fill(bm, use_beauty=True, edges=edges)
            except RuntimeError as e:
                raise ToolError("FILL_FAILED", "Fill failed: %s" % e)
        made = len(bm.faces) - before
        if made <= 0:
            raise ToolError("FILL_FAILED", "Fill created no faces",
                            hint="Select a closed loop of boundary edges (select_elements by=boundary), or use method=holes.")
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        return _finish(o, bm, {"new_faces": made})


@tool("edit_merge_by_distance")
def edit_merge_by_distance(a):
    o = core.get_obj(a, mesh=True)
    with core.edit_bm(o) as bm:
        before = len(bm.verts)
        verts = [v for v in bm.verts if v.select] if a["selected_only"] else list(bm.verts)
        bmesh.ops.remove_doubles(bm, verts=verts, dist=a["distance"])
        return _finish(o, bm, {"removed_verts": before - len(bm.verts)})


@tool("edit_dissolve")
def edit_dissolve(a):
    o = core.get_obj(a, mesh=True)
    dom = a["domain"]
    with core.edit_bm(o) as bm:
        if dom == "VERT":
            bmesh.ops.dissolve_verts(bm, verts=_sel(bm, "VERT", "vertices"))
        elif dom == "EDGE":
            bmesh.ops.dissolve_edges(bm, edges=_sel(bm, "EDGE", "edges"), use_verts=True)
        elif dom == "FACE":
            bmesh.ops.dissolve_faces(bm, faces=_sel(bm, "FACE", "faces"))
        else:
            faces = _sel(bm, "FACE", "faces")
            bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(a["angle_deg"]),
                                     verts=list({v for f in faces for v in f.verts}),
                                     edges=list({e for f in faces for e in f.edges}))
        return _finish(o, bm, {})


@tool("edit_delete")
def edit_delete(a):
    o = core.get_obj(a, mesh=True)
    dom = a["domain"]
    with core.edit_bm(o) as bm:
        src = {"VERT": "VERT", "EDGE": "EDGE", "FACE": "FACE", "ONLY_FACE": "FACE"}[dom]
        geom = _sel(bm, src)
        bmesh.ops.delete(bm, geom=geom, context={"VERT": "VERTS", "EDGE": "EDGES", "FACE": "FACES", "ONLY_FACE": "FACES_ONLY"}[dom])
        return _finish(o, bm, {})


@tool("edit_transform")
def edit_transform(a):
    o = core.get_obj(a, mesh=True)
    if a.get("translate") is None and a.get("scale") is None and a.get("rotate_deg") is None:
        raise ToolError("MISSING_ARGUMENT", "Give at least one of translate, scale, rotate_deg")
    mw = o.matrix_world.copy() if a["space"] == "world" else Matrix.Identity(4)
    inv = mw.inverted_safe()
    with core.edit_bm(o) as bm:
        sel = _sel(bm, "VERT", "vertices")
        pts = [mw @ v.co for v in sel]
        if a["pivot"] == "origin":
            pivot = mw.translation.copy()
        elif a["pivot"] == "point":
            if a.get("pivot_point") is None:
                raise ToolError("MISSING_ARGUMENT", "pivot=point needs pivot_point")
            pivot = Vector(a["pivot_point"])
        else:
            pivot = sum(pts, Vector((0, 0, 0))) / len(pts)
        m = Matrix.Identity(4)
        if a.get("scale") is not None:
            m = Matrix.Diagonal((*a["scale"], 1.0)) @ m
        if a.get("rotate_deg") is not None:
            m = Euler([math.radians(x) for x in a["rotate_deg"]], "XYZ").to_matrix().to_4x4() @ m
        m = Matrix.Translation(pivot) @ m @ Matrix.Translation(-pivot)
        if a.get("translate") is not None:
            m = Matrix.Translation(Vector(a["translate"])) @ m
        moved = 0
        for v, p in zip(sel, pts):
            v.co = inv @ (m @ p)
            moved += 1
        r = a["falloff_radius"]
        if r > 0:
            kd = kdtree.KDTree(len(pts))
            for i, p in enumerate(pts):
                kd.insert(p, i)
            kd.balance()
            for v in bm.verts:
                if v.select:
                    continue
                p = mw @ v.co
                _co, _i, dist = kd.find(p)
                if dist < r:
                    w = 1.0 - dist / r
                    w = w * w * (3 - 2 * w)
                    v.co = inv @ p.lerp(m @ p, w)
                    moved += 1
        return {"object": o.name, "moved_verts": moved, "bbox_world": _sel_bbox(o, bm)}


@tool("edit_normals")
def edit_normals(a):
    o = core.get_obj(a, mesh=True)
    with core.edit_bm(o) as bm:
        faces = _sel(bm, "FACE", "faces") if a["selected_only"] else list(bm.faces)
        bm.normal_update()
        before = {f.index: f.normal.copy() for f in faces}
        if a["action"] == "flip":
            bmesh.ops.reverse_faces(bm, faces=faces)
        else:
            bmesh.ops.recalc_face_normals(bm, faces=faces)
            if a["action"] == "recalculate_inside":
                bmesh.ops.reverse_faces(bm, faces=faces)
        bm.normal_update()
        changed = sum(1 for f in faces if f.normal.dot(before[f.index]) < 0)
        return {"object": o.name, "faces_changed": changed, "faces": len(faces)}


@tool("edit_convert_faces")
def edit_convert_faces(a):
    o = core.get_obj(a, mesh=True)
    with core.edit_bm(o) as bm:
        faces = _sel(bm, "FACE", "faces") if a["selected_only"] else list(bm.faces)
        if a["to"] == "triangles":
            bmesh.ops.triangulate(bm, faces=faces)
        else:
            tris = [f for f in faces if len(f.verts) == 3]
            bmesh.ops.join_triangles(bm, faces=tris, angle_face_threshold=math.radians(40),
                                     angle_shape_threshold=math.radians(40))
        return {"object": o.name, "tris": sum(1 for f in bm.faces if len(f.verts) == 3),
                "quads": sum(1 for f in bm.faces if len(f.verts) == 4),
                "ngons": sum(1 for f in bm.faces if len(f.verts) > 4)}
