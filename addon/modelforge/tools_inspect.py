"""Scene and mesh inspection tools. None of these change the scene."""
import math

import bpy
import bmesh
from mathutils import Vector

from . import core
from .core import ToolError, rnd, tool


def mod_settings(mod):
    """Editable properties of a modifier as plain JSON values."""
    out = {}
    for p in mod.bl_rna.properties:
        ident = p.identifier
        if ident in ("rna_type", "name", "type") or p.is_readonly:
            continue
        try:
            v = getattr(mod, ident)
        except Exception:
            continue
        if p.type == "POINTER":
            v = v.name if v is not None and hasattr(v, "name") else None
        elif p.type == "COLLECTION":
            continue
        elif p.type == "ENUM":
            v = sorted(v) if p.is_enum_flag else v
        elif p.type in ("FLOAT", "INT", "BOOLEAN") and getattr(p, "array_length", 0) > 0:
            v = [round(x, 6) if isinstance(x, float) else x for x in v]
        elif p.type == "FLOAT":
            v = round(v, 6)
        elif p.type not in ("INT", "BOOLEAN", "STRING"):
            continue
        out[ident] = v
    return out


def mesh_stats(me):
    tris = quads = ngons = 0
    for p in me.polygons:
        n = p.loop_total
        if n == 3:
            tris += 1
        elif n == 4:
            quads += 1
        else:
            ngons += 1
    return {"verts": len(me.vertices), "edges": len(me.edges), "faces": len(me.polygons),
            "tris": tris, "quads": quads, "ngons": ngons}


def unapplied(obj):
    return {"scale": any(abs(s - 1.0) > 1e-5 for s in obj.scale),
            "rotation": any(abs(a) > 1e-5 for a in obj.rotation_euler)}


@tool("scene_summary")
def scene_summary(a):
    sc = core.scene()
    us = sc.unit_settings
    objs = []
    for o in core.scene_objects():
        e = {"name": o.name, "type": o.type, "parent": o.parent.name if o.parent else None,
             "collections": [c.name for c in o.users_collection], "location": rnd(o.location, 4),
             "dimensions": rnd(o.dimensions, 4), "visible": not o.hide_viewport and not o.hide_get()}
        if o.type == "MESH":
            e["verts"] = len(o.data.vertices)
            e["faces"] = len(o.data.polygons)
        if o.get("mf_ref"):
            e["reference_axis"] = o.get("mf_axis")
        objs.append(e)

    cols = []

    def walk(col, parent):
        cols.append({"name": col.name, "parent": parent, "objects": [o.name for o in col.objects]})
        for ch in col.children:
            walk(ch, col.name)
    walk(sc.collection, None)
    ao = core.active_object()
    sm = sc.tool_settings.mesh_select_mode
    return {"units": us.system, "length_unit": us.length_unit, "unit_scale": us.scale_length,
            "mode": core.current_mode(), "active_object": ao.name if ao else None,
            "mesh_select_mode": [n for n, on in zip(("VERT", "EDGE", "FACE"), sm) if on],
            "object_count": len(objs), "objects": objs, "collections": cols,
            "references": [o.name for o in core.scene_objects() if o.get("mf_ref")],
            "blender_version": ".".join(map(str, bpy.app.version)), "background": bpy.app.background,
            "file": bpy.data.filepath or None}


@tool("object_info")
def object_info(a):
    o = core.get_obj(a)
    core.view_layer().update()
    out = {"name": o.name, "type": o.type, "location": rnd(o.location), "rotation_deg": rnd([math.degrees(x) for x in o.rotation_euler], 4),
           "scale": rnd(o.scale), "dimensions": rnd(o.dimensions), "bbox_world": core.bbox_dict([o]),
           "unapplied": unapplied(o), "parent": o.parent.name if o.parent else None,
           "children": [c.name for c in o.children if not c.name.startswith(core.SNAP_PREFIX)],
           "collections": [c.name for c in o.users_collection],
           "modifiers": [{"name": m.name, "type": m.type, "settings": mod_settings(m)} for m in o.modifiers]}
    if o.type == "MESH":
        me = o.data
        st = mesh_stats(me)
        st["uv_layers"] = [uv.name for uv in me.uv_layers]
        st["selected"] = {"verts": sum(1 for v in me.vertices if v.select), "edges": sum(1 for e in me.edges if e.select),
                          "faces": sum(1 for p in me.polygons if p.select)}
        st["mesh_users"] = me.users
        out["mesh"] = st
        out["materials"] = [m.name if m else None for m in me.materials]
        out["bbox_world_base"] = core.bbox_dict([o], evaluated=False)
    return out


def _components(bm):
    seen, comps = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        stack, comp = [f], []
        seen.add(f.index)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.edges:
                for g in e.link_faces:
                    if g.index not in seen:
                        seen.add(g.index)
                        stack.append(g)
        comps.append(comp)
    return comps


def _flipped_faces(bm):
    """Faces whose winding disagrees with a consistent outward orientation."""
    bm2 = bm.copy()
    bm2.faces.ensure_lookup_table()
    bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces)
    bm2.normal_update()
    flip = {f.index for f, g in zip(bm.faces, bm2.faces) if f.normal.length > 1e-9 and f.normal.dot(g.normal) < 0}
    bm2.free()
    out = set()
    for comp in _components(bm):
        idx = {f.index for f in comp}
        bad = idx & flip
        is_open = any(len(e.link_faces) == 1 for f in comp for e in f.edges)
        if is_open and len(bad) * 2 > len(idx):
            bad = idx - bad  # on an open surface "outside" is arbitrary: report the minority
        out |= bad
    return sorted(out)


@tool("validate_mesh")
def validate_mesh(a):
    o = core.get_obj(a, mesh=True)
    mw = o.matrix_world
    cap = a["max_report"]
    with core.edit_bm(o, write=False) as bm:
        bm.normal_update()
        problems = {}

        def add(kind, elems, pos):
            elems = list(elems)
            problems[kind] = {"count": len(elems),
                              "items": [{"index": e.index, "co": rnd(mw @ pos(e), 5)} for e in elems[:cap]]}

        mid = lambda e: (e.verts[0].co + e.verts[1].co) / 2  # noqa: E731
        cen = lambda f: f.calc_center_median()               # noqa: E731
        add("non_manifold_edges", [e for e in bm.edges if len(e.link_faces) > 2], mid)
        add("boundary_edges", [e for e in bm.edges if len(e.link_faces) == 1], mid)
        add("loose_edges", [e for e in bm.edges if not e.link_faces], mid)
        add("loose_verts", [v for v in bm.verts if not v.link_edges], lambda v: v.co)
        zero = [f for f in bm.faces if f.calc_area() < 1e-10]
        add("zero_area_faces", zero, cen)
        zero_idx = {f.index for f in zero}
        slivers = []
        for f in bm.faces:
            if len(f.verts) == 3 and f.index not in zero_idx:
                longest = max(e.calc_length() for e in f.edges)
                if longest > 0 and f.calc_area() / (longest * longest) < 1e-3:
                    slivers.append(f)
        add("degenerate_tris", slivers, cen)
        flipped = _flipped_faces(bm)
        add("flipped_normals", [bm.faces[i] for i in flipped], cen)
        doubles = bmesh.ops.find_doubles(bm, verts=bm.verts, dist=a["merge_distance"])["targetmap"]
        add("duplicate_verts", sorted(doubles.keys(), key=lambda v: v.index), lambda v: v.co)
        add("ngons", [f for f in bm.faces if len(f.verts) > 4], cen)
        nf = len(bm.faces)
        tris = sum(1 for f in bm.faces if len(f.verts) == 3)
        quads = sum(1 for f in bm.faces if len(f.verts) == 4)
        stats = {"verts": len(bm.verts), "edges": len(bm.edges), "faces": nf, "tris": tris, "quads": quads,
                 "ngons": problems["ngons"]["count"], "quad_ratio": round(quads / nf, 4) if nf else 0.0}
    un = unapplied(o)
    c = {k: v["count"] for k, v in problems.items()}
    score = 100.0
    score -= min(40, 10 * c["non_manifold_edges"])
    score -= min(15, 5 * (c["loose_verts"] + c["loose_edges"]))
    score -= min(15, 5 * c["zero_area_faces"])
    score -= min(10, 3 * c["degenerate_tris"])
    score -= min(15, 15.0 * c["flipped_normals"] / nf) if nf and c["flipped_normals"] else 0
    score -= min(10, 2 * c["duplicate_verts"])
    if nf:
        score -= 15.0 * c["ngons"] / nf
        score -= 10.0 * tris / nf
    else:
        score = 0.0
    if un["scale"]:
        score -= 5
    notes = []
    if c["non_manifold_edges"]:
        notes.append("Edges shared by more than two faces: delete the inner faces (select_elements by indices, then edit_delete).")
    if c["boundary_edges"]:
        notes.append("The mesh is open (%d boundary edges). Fine for planes and cards; for a solid, close it with edit_fill or edit_bridge." % c["boundary_edges"])
    if c["loose_verts"] or c["loose_edges"]:
        notes.append("Loose vertices or edges: select them by indices and edit_delete with domain VERT or EDGE.")
    if c["duplicate_verts"]:
        notes.append("Duplicate vertices: run edit_merge_by_distance.")
    if c["flipped_normals"]:
        notes.append("Inconsistent normals: run edit_normals with action recalculate_outside.")
    if c["zero_area_faces"] or c["degenerate_tris"]:
        notes.append("Degenerate faces: edit_merge_by_distance usually removes them; otherwise edit_dissolve them.")
    if c["ngons"]:
        notes.append("N-gons present: fine on flat caps that never deform; otherwise edit_convert_faces or cut them into quads.")
    if un["scale"] or un["rotation"]:
        notes.append("Unapplied scale or rotation: run apply_transforms.")
    blocking = ("non_manifold_edges", "loose_verts", "loose_edges", "zero_area_faces", "degenerate_tris",
                "flipped_normals", "duplicate_verts")
    return {"object": o.name, "ok": not any(c[k] for k in blocking) and not un["scale"],
            "watertight": c["boundary_edges"] == 0 and c["non_manifold_edges"] == 0 and nf > 0,
            "score": round(max(0.0, score), 1), "stats": stats, "problems": problems, "unapplied": un, "notes": notes}


def _point(spec):
    if not isinstance(spec, dict):
        raise ToolError("BAD_ARGUMENT", "Each point must be an object like {\"object\": name}, {\"object\": name, \"vertex\": i} or {\"point\": [x,y,z]}")
    if "point" in spec:
        p = spec["point"]
        if not isinstance(p, (list, tuple)) or len(p) != 3:
            raise ToolError("BAD_ARGUMENT", "point must be [x, y, z]")
        return Vector(p)
    o = core.get_obj(spec.get("object"), required=True) if spec.get("object") else None
    if o is None:
        raise ToolError("BAD_ARGUMENT", "Point spec needs \"object\" or \"point\": %r" % spec)
    if spec.get("vertex") is not None:
        if o.type != "MESH":
            raise ToolError("NOT_A_MESH", "%r has no vertices" % o.name)
        i = spec["vertex"]
        if not isinstance(i, int) or i < 0 or i >= len(o.data.vertices):
            raise ToolError("INDEX_OUT_OF_RANGE", "Vertex %r is out of range; %r has %d vertices" % (i, o.name, len(o.data.vertices)))
        return o.matrix_world @ o.data.vertices[i].co
    return o.matrix_world.translation.copy()


@tool("measure")
def measure(a):
    core.view_layer().update()
    kind = a["kind"]
    if kind in ("distance", "angle"):
        need = 2 if kind == "distance" else 3
        pts = [_point(p) for p in a.get("points") or []]
        if len(pts) != need:
            raise ToolError("BAD_ARGUMENT", "%s needs exactly %d points, got %d" % (kind, need, len(pts)))
        if kind == "distance":
            d = pts[1] - pts[0]
            return {"distance": round(d.length, 6), "delta": rnd(d, 6), "points": [rnd(p, 6) for p in pts]}
        v1, v2 = pts[0] - pts[1], pts[2] - pts[1]
        if v1.length < 1e-12 or v2.length < 1e-12:
            raise ToolError("BAD_ARGUMENT", "Angle is undefined: two of the points coincide")
        return {"angle_deg": round(math.degrees(v1.angle(v2)), 4), "points": [rnd(p, 6) for p in pts]}
    if a.get("objects"):
        objs = core.get_objs(a["objects"])
        label = {"objects": [x.name for x in objs]}
    else:
        o = core.get_obj(a)
        objs, label = [o], {"object": o.name}
    bb = core.bbox_dict(objs)
    if kind == "bounds":
        bb.update(label)
        return bb
    target = a.get("target_dimensions") or {}
    if not target:
        raise ToolError("MISSING_ARGUMENT", "bounds_vs_target needs target_dimensions, e.g. {\"z\": 0.9}")
    axes, worst = {}, 0.0
    for i, ax in enumerate("xyz"):
        if target.get(ax) is None:
            continue
        actual, tgt = bb["dimensions"][i], float(target[ax])
        err = actual - tgt
        worst = max(worst, abs(err))
        axes[ax] = {"actual": round(actual, 5), "target": tgt, "error": round(err, 5),
                    "ratio": round(actual / tgt, 5) if tgt else None,
                    "scale_to_fix": round(tgt / actual, 5) if actual else None}
    if not axes:
        raise ToolError("BAD_ARGUMENT", "target_dimensions must have at least one of x, y, z")
    return dict(label, axes=axes, max_abs_error=round(worst, 5))
