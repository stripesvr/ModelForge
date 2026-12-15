"""Modifier stacks, bakes, LOD sets and simulations (0.17.0), from a Blender mastery handbook.

modifier_audit reads every modifier the way the handbook's stack chapters do: what each subdivision level costs,
a mirror without clipping or with geometry across the plane, a curve or bend deform with too few loops to bend,
a shrinkwrap so close it z-fights, a boolean cutter that is open, inside out, coplanar with the base or visible in
the render, a deform that runs after subdivision. bake_check measures the gap between a low and a high mesh and gives
the cage distance that catches every ray. lod_check verifies an LOD chain and collision set made elsewhere.
simulation_check reads rigid body, cloth, fluid and hair setups for the settings that make them explode or tunnel.
"""
import math
import re

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import core
from .core import ToolError, rnd, tool
from .tools_audit import _finish, _issues

HELPER_WORDS = ("cutter", "cut_", "_cut", "bool", "_ref", "lattice")


def _world_co(o, evaluated=False):
    if evaluated:
        dg = bpy.context.evaluated_depsgraph_get()
        oe = o.evaluated_get(dg)
        me = oe.to_mesh()
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        oe.to_mesh_clear()
    else:
        me = o.data
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    M = np.array(o.matrix_world)
    return co @ M[:3, :3].T + M[:3, 3]


def _bvh(o, evaluated=True):
    dg = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    if evaluated:
        oe = o.evaluated_get(dg)
        me = oe.to_mesh()
        bm.from_mesh(me)
        oe.to_mesh_clear()
    else:
        bm.from_mesh(o.data)
    bm.transform(o.matrix_world)
    t = BVHTree.FromBMesh(bm)
    return t, bm


def _closed_and_volume(o):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.transform(o.matrix_world)
    open_edges = sum(1 for e in bm.edges if not e.is_manifold)
    vol = bm.calc_volume(signed=True)
    nf = len(bm.faces)
    bm.free()
    return open_edges, vol, nf


def _distinct_along(co, axis, tol):
    v = np.sort(co[:, axis])
    if len(v) == 0:
        return 0
    return int(1 + np.sum(np.diff(v) > tol))


@tool("modifier_audit")
def modifier_audit(a):
    objs = core.get_objs(a.get("objects"))
    game = a["target"] == "game"
    issues, add = _issues()
    rows = []
    for o in objs:
        if o.type != "MESH":
            continue
        me = o.data
        base_faces = len(me.polygons)
        faces = base_faces
        stack = []
        dims = [d / max(1e-9, abs(s)) for d, s in zip(o.dimensions, o.scale)]     # local size
        thin = max(1e-6, min(d for d in dims if d > 1e-6) if any(d > 1e-6 for d in dims) else 1e-6)
        co = None
        seen_types = []
        bevel_widths = []
        for i, m in enumerate(o.modifiers):
            stack.append(m.type)
            if m.show_viewport != m.show_render:
                add("low", "%s: modifier %s is %s in the viewport but %s in renders" % (o.name, m.name, "on" if m.show_viewport else "off", "on" if m.show_render else "off"),
                    [o.name], "Match the two toggles unless the difference is deliberate.",
                    "What you check in the viewport is not what renders or exports.")
            if m.type == "SUBSURF":
                faces *= 4 ** max(m.levels, m.render_levels)
                if m.render_levels > 3:
                    add("medium", "%s: subdivision render level %d makes %s faces" % (o.name, m.render_levels, "{:,}".format(base_faces * 4 ** m.render_levels)),
                        [o.name], "Render at level 2 (3 for close-ups) and bake finer detail to a normal map.",
                        "Each level multiplies faces by 4: level 1 x4, level 2 x16, level 3 x64.")
                if m.levels > 2:
                    add("low", "%s: viewport subdivision level %d" % (o.name, m.levels), [o.name], "Keep the viewport at 1 and render at 2.",
                        "The viewport level is what you work against; at level 3+ every edit drags.")
                if game:
                    add("low", "%s: live Subdivision Surface on a game asset" % o.name, [o.name],
                        "Apply it at the level you budgeted for (or remove it) before export.", "Engines get whatever the exporter evaluates; the triangle budget is decided here.")
                if any(t in ("ARMATURE",) for t in seen_types) is False and any(mm.type == "ARMATURE" for mm in list(o.modifiers)[i + 1:]):
                    add("medium", "%s: Subdivision runs before the Armature deform" % o.name, [o.name],
                        "Move the Armature modifier above Subdivision (modifier_reorder).",
                        "Deforming the subdivided mesh is slow and bends a smoothed cage; deform first, then subdivide.")
            elif m.type == "MULTIRES":
                faces *= 4 ** m.render_levels
            elif m.type == "MIRROR":
                if co is None:
                    co = np.array([v.co[:] for v in me.vertices]) if len(me.vertices) else np.zeros((0, 3))
                for ax in range(3):
                    if not m.use_axis[ax] or m.mirror_object is not None or not len(co):
                        continue
                    side = co[:, ax]
                    pos, neg = np.sum(side > m.merge_threshold), np.sum(side < -m.merge_threshold)
                    if pos and neg and not m.use_bisect_axis[ax]:
                        add("medium", "%s: mirror on %s but %d vertices sit on the mirrored side" % (o.name, "XYZ"[ax], min(pos, neg)), [o.name],
                            "Delete the half on the mirrored side, or turn on Bisect for that axis.",
                            "Geometry on both sides doubles where the mirror copies it: overlapping faces and z-fighting.")
                if not m.use_clip:
                    add("low", "%s: Mirror clipping is off" % o.name, [o.name], "Turn on Clipping so centre vertices cannot cross the plane.",
                        "Without clipping a centre vertex nudged across the plane opens a gap or a fold at the seam.")
                if m.merge_threshold > 0.01:
                    add("low", "%s: mirror merge distance %.3f m" % (o.name, m.merge_threshold), [o.name], "Use 0.001 m (up to 0.01 if the seam cracks).",
                        "A large merge distance welds vertices that should stay apart.")
                if game and (me.shape_keys or any(mm.type == "ARMATURE" for mm in o.modifiers)):
                    add("low", "%s: Mirror still live on a skinned or shape-keyed mesh" % o.name, [o.name],
                        "Apply the mirror before rigging and shape keys (shape keys block applying it later).",
                        "Weights and shape keys must be painted on the final, mirrored topology.")
                faces *= 2 ** sum(m.use_axis)
            elif m.type == "BEVEL":
                w = m.width
                bevel_widths.append(round(w, 5))
                if m.offset_type == "OFFSET" and w > 0.4 * thin:
                    add("medium", "%s: bevel width %.4f m is %.0f%% of the thinnest side" % (o.name, w, 100 * w / thin), [o.name],
                        "Keep bevels under 40% of the thinnest dimension (about 1% of it for metal, 3% plastic, 8% rubber).",
                        "A bevel that wide eats the part and collapses thin edges.")
            elif m.type == "SHRINKWRAP":
                if m.wrap_mode in ("OUTSIDE_SURFACE", "ABOVE_SURFACE", "OUTSIDE", "ON_SURFACE") and abs(m.offset) < 0.002:
                    add("low", "%s: shrinkwrap offset %.4f m" % (o.name, m.offset), [o.name], "Offset 0.002-0.01 m off the target.",
                        "A layer that sits on the surface z-fights with it.")
            elif m.type == "DISPLACE":
                if len(me.vertices) < 2500:
                    add("low", "%s: Displace on %d vertices" % (o.name, len(me.vertices)), [o.name],
                        "Subdivide first (at least 50x50 for terrain) or use the texture as a bump.",
                        "A sparse mesh samples the texture at too few points; the displacement is blocky.")
            elif m.type in ("CURVE", "SIMPLE_DEFORM"):
                bend = m.type == "CURVE" or m.deform_method in ("BEND", "TWIST")
                if not bend:
                    continue
                if co is None:
                    co = np.array([v.co[:] for v in me.vertices]) if len(me.vertices) else np.zeros((0, 3))
                ax = {"POS_X": 0, "NEG_X": 0, "POS_Y": 1, "NEG_Y": 1, "POS_Z": 2, "NEG_Z": 2}.get(getattr(m, "deform_axis", "POS_X"), 0) \
                    if m.type == "CURVE" else {"X": 0, "Y": 1, "Z": 2}[m.deform_axis]
                if len(co):
                    span = float(co[:, ax].max() - co[:, ax].min())
                    n = _distinct_along(co, ax, max(1e-5, span * 1e-3))
                    need = 10 if m.type == "CURVE" else 6
                    if n < need:
                        add("medium", "%s: %s along %s over only %d loops" % (o.name, m.type.replace("_", " ").title(), "XYZ"[ax], n), [o.name],
                            "Add loop cuts along the deform axis (%d+; the handbook says 10-30 for a curve, 4-6 minimum for a bend)." % need,
                            "A deform can only bend at vertices; too few loops bend in visible facets.")
            elif m.type == "SCREW":
                if min(m.steps, m.render_steps) < 24:
                    add("low", "%s: Screw with %d steps" % (o.name, min(m.steps, m.render_steps)), [o.name], "Use 24-64 steps.",
                        "Fewer steps show the lathe as flat facets on the silhouette.")
                faces *= max(1, m.render_steps)
            elif m.type == "WIREFRAME":
                if len(me.edges) > 20000:
                    add("medium", "%s: Wireframe on %s edges" % (o.name, "{:,}".format(len(me.edges))), [o.name],
                        "Decimate or use a lower-density copy before the wireframe.",
                        "Wireframe turns every edge into a beam of about 10 faces: 20,000 edges become 200,000 faces.")
                faces = len(me.edges) * 10
            elif m.type == "ARRAY" and m.fit_type == "FIXED_COUNT":
                faces *= max(1, m.count)
            elif m.type == "LATTICE" and m.object:
                lat = m.object
                moves = o.parent is not None or (o.animation_data and o.animation_data.action)
                if moves and lat.parent is None:
                    add("low", "%s: lattice %s is not parented" % (o.name, lat.name), [o.name, lat.name],
                        "Parent the lattice to the object (or the same parent) so they move together.",
                        "When the object moves the lattice stays behind and the deformation changes.")
            elif m.type == "SOLIDIFY":
                if any(mm.type == "CLOTH" for mm in list(o.modifiers)[i + 1:]):
                    add("medium", "%s: Solidify runs before Cloth" % o.name, [o.name], "Put Cloth first and Solidify after it.",
                        "The simulation then works on a doubled shell: slow and self-colliding.")
            elif m.type == "WEIGHTED_NORMAL":
                if m.weight >= 90 and any(w < 0.002 for w in bevel_widths):
                    add("low", "%s: Weighted Normal at weight %d over tiny bevels" % (o.name, m.weight), [o.name],
                        "Use Face Area mode at weight 50-60.", "At 100 a sub-2 mm bevel turns into a dark line instead of a highlight.")
            elif m.type == "BOOLEAN":
                cutters = [m.object] if m.operand_type == "OBJECT" and m.object else \
                    (list(m.collection.all_objects) if m.operand_type == "COLLECTION" and m.collection else [])
                if not cutters:
                    add("medium", "%s: Boolean %s has no cutter" % (o.name, m.name), [o.name], "Set the cutter object or remove the modifier.",
                        "An empty boolean does nothing but still evaluates.")
                for c in cutters:
                    if c.type != "MESH":
                        continue
                    open_e, vol, nf = _closed_and_volume(c)
                    if open_e:
                        add("high", "%s: cutter %s is open (%d non-manifold edges)" % (o.name, c.name, open_e), [c.name, o.name],
                            "Close the cutter (edit_fill) so it is a watertight solid.",
                            "Booleans decide inside and outside from a closed volume; an open cutter cuts unpredictably.")
                    elif vol < 0:
                        add("medium", "%s: cutter %s is inside out" % (o.name, c.name), [c.name],
                            "Recalculate its normals outward (edit_normals).", "An inverted cutter adds where it should cut.")
                    cop = _coplanar(o, c)
                    if cop:
                        add("high" if m.solver == "FAST" else "medium",
                            "%s: cutter %s has %d face(s) coplanar with the base" % (o.name, c.name, cop), [c.name, o.name],
                            "Push the cutter 1-2 cm through the surface (nudge 0.001-0.002 m off any shared plane).",
                            "Coplanar faces leave slivers, flicker and holes; the Fast solver fails on them outright.")
                    if not c.hide_render and c.display_type not in ("WIRE", "BOUNDS"):
                        add("medium", "%s: cutter %s is visible in renders" % (o.name, c.name), [c.name],
                            "Set the cutter to display as Wire and hide it from renders (data_set hide_render).",
                            "A visible cutter renders and exports as a solid block.")
                    elif not c.hide_render:
                        add("low", "%s: cutter %s is hidden in the viewport only" % (o.name, c.name), [c.name],
                            "Turn off its render visibility too.", "Display type does not hide it from renders or exports.")
                    if nf > 1000:
                        add("low", "%s: cutter %s has %d faces" % (o.name, c.name, nf), [c.name],
                            "Use 24-32 segments for round cutters in games, 64 for close-ups.",
                            "Every cutter face becomes faces on the base; a 64-sided hole used 40 times is 2,560 extra quads.")
            elif m.type == "DECIMATE" and game:
                add("low", "%s: live Decimate on a game asset" % o.name, [o.name], "Apply it and check the result with topology_report.",
                    "A live decimate re-evaluates differently as the mesh changes; the engine gets a snapshot.")
            seen_types.append(m.type)
        widths = [w for w in bevel_widths]
        if len(widths) != len(set(widths)):
            add("low", "%s: two Bevel modifiers with the same width" % o.name, [o.name], "Merge them or give each a role (corner, plate, micro).",
                "Two identical bevels double the cost for no visible difference.")
        rows.append({"object": o.name, "stack": stack, "base_faces": base_faces, "render_faces_est": int(faces)})
    return _finish(issues, objects=rows)


def _coplanar(base, cutter):
    """Count cutter faces lying on a face plane of the base (within 0.05 mm and 0.5 degrees)."""
    if base.type != "MESH" or len(base.data.polygons) > 20000:
        return 0
    Mb, Mc = base.matrix_world, cutter.matrix_world
    Nb, Nc = Mb.to_3x3().inverted_safe().transposed(), Mc.to_3x3().inverted_safe().transposed()
    planes = []
    for p in base.data.polygons:
        n = (Nb @ p.normal).normalized()
        c = Mb @ p.center
        planes.append((n, n.dot(c)))
    if not planes:
        return 0
    P = np.array([[*n, d] for n, d in planes])
    hits = 0
    for p in cutter.data.polygons:
        n = (Nc @ p.normal).normalized()
        c = Mc @ p.center
        par = np.abs(P[:, :3] @ np.array(n)) > 0.99996
        if not par.any():
            continue
        dist = np.abs(P[par, :3] @ np.array(c) - P[par, 3])
        if (dist < 5e-5).any():
            hits += 1
    return hits


# ---------------------------------------------------------------- bake_check
@tool("bake_check")
def bake_check(a):
    low = core.get_obj(a, "low", mesh=True, required=True)
    highs = [core.get_obj(n, mesh=True) for n in a["high"]]
    issues, add = _issues()
    for o in [low] + highs:
        s = o.scale
        if max(abs(abs(s.x) - 1), abs(abs(s.y) - 1), abs(abs(s.z) - 1)) > 1e-4:
            add("medium", "%s has unapplied scale %s" % (o.name, tuple(round(v, 3) for v in s)), [o.name],
                "Apply transforms on the low and high meshes (apply_transforms).",
                "Bakes measure distances in object space; unapplied scale stretches the cage and misses rays.")
    if not low.data.uv_layers:
        add("high", "%s has no UV map" % low.name, [low.name], "Unwrap it first (auto_uv or uv_unwrap).", "A bake writes into UV space.")
    trees = []
    for h in highs:
        t, bm = _bvh(h)
        trees.append(t)
        bm.free()
    dg = bpy.context.evaluated_depsgraph_get()
    le = low.evaluated_get(dg)
    me = le.to_mesh()
    M = low.matrix_world
    N = M.to_3x3().inverted_safe().transposed()
    size = max(low.dimensions) or 1.0
    reach = size * 0.25
    d_out, d_in, miss = [], [], 0
    verts = list(me.vertices)
    step = max(1, len(verts) // 6000)
    for v in verts[::step]:
        p = M @ v.co
        n = (N @ v.normal).normalized()
        best_o = best_i = None
        for t in trees:
            h = t.ray_cast(p, n, reach)
            if h[0] is not None and (best_o is None or h[3] < best_o):
                best_o = h[3]
            h = t.ray_cast(p, -n, reach)
            if h[0] is not None and (best_i is None or h[3] < best_i):
                best_i = h[3]
        if best_o is None and best_i is None:
            miss += 1
            continue
        if best_o is not None and (best_i is None or best_o <= best_i):
            d_out.append(best_o)
        else:
            d_in.append(best_i)
    le.to_mesh_clear()
    sampled = len(verts[::step])
    allv = np.array(d_out + d_in) if (d_out or d_in) else np.zeros(1)
    outv = np.array(d_out) if d_out else np.zeros(1)
    p95 = float(np.percentile(allv, 95))
    p99 = float(np.percentile(allv, 99))
    rec_ext = max(0.002, round(p95 * 1.15, 4))
    rec_ray = max(rec_ext * 1.5, round(p99 * 1.5, 4))
    out = {"low": low.name, "high": [h.name for h in highs], "sampled_vertices": sampled,
           "gap_mm": {"median": rnd(float(np.median(allv)) * 1000, 2), "p95": rnd(p95 * 1000, 2), "p99": rnd(p99 * 1000, 2),
                      "max": rnd(float(allv.max()) * 1000, 2)},
           "high_outside_share": rnd(len(d_out) / max(1, sampled), 3), "high_inside_share": rnd(len(d_in) / max(1, sampled), 3),
           "no_hit_share": rnd(miss / max(1, sampled), 3),
           "recommended": {"cage_extrusion": rec_ext, "max_ray_distance": rec_ray, "margin_px": 16, "samples_normal": 1, "samples_ao": 128},
           "triangles": {"low": sum(len(p.vertices) - 2 for p in low.data.polygons),
                         "high": sum(sum(len(p.vertices) - 2 for p in h.data.polygons) for h in highs)}}
    if miss / max(1, sampled) > 0.02:
        add("high" if miss / max(1, sampled) > 0.1 else "medium",
            "%.0f%% of low-poly vertices find no high-poly surface within %.2f m" % (100 * miss / max(1, sampled), reach), [low.name],
            "Make the high mesh cover the whole low mesh (same position, no missing parts), or move them together.",
            "Rays that hit nothing bake flat or white patches and black spots.")
    if p99 > 0.1 * size:
        add("medium", "Low and high are far apart in places (p99 gap %.1f mm, %.0f%% of the size)" % (p99 * 1000, 100 * p99 / size), [low.name],
            "Shrinkwrap or reshape the low mesh closer to the high one before baking.",
            "Large gaps need a large cage, which catches the wrong surfaces on thin parts and in concave areas.")
    if rec_ext > 0.05:
        add("low", "The cage must reach %.3f m, beyond texture_bake's default 0.05" % rec_ext, [low.name],
            "Pass cage_extrusion=%.3f to texture_bake." % rec_ext, "Rays shorter than the gap miss the high surface.")
    if out["high_inside_share"] > 0.3:
        add("low", "%.0f%% of the high mesh sits inside the low mesh" % (100 * out["high_inside_share"]), [low.name],
            "That is fine for a cage bake if the extrusion covers it; otherwise inflate the low mesh slightly.",
            "Rays cast outward from the low surface miss detail that lies below it.")
    return _finish(issues, **out)


# ---------------------------------------------------------------- lod_check
LOD_RE = re.compile(r"^(.*?)[_.-]?LOD(\d+)$", re.I)


def _tris(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons) if o.type == "MESH" else 0


def _hull_ratio(o):
    """Mesh volume over convex hull volume: 1.0 for a convex solid."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    vol = abs(bm.calc_volume())
    pts = [v.co.copy() for v in bm.verts]
    bm.free()
    hull = bmesh.new()
    for p in pts:
        hull.verts.new(p)
    bmesh.ops.convex_hull(hull, input=hull.verts[:])
    for v in [v for v in hull.verts if not v.link_faces]:
        hull.verts.remove(v)
    hv = abs(hull.calc_volume())
    hull.free()
    return vol / hv if hv > 1e-12 else 0.0


@tool("lod_check")
def lod_check(a):
    names = a.get("objects")
    pool = [o for o in core.scene_objects() if o.type == "MESH"]
    chains = {}
    for o in pool:
        m = LOD_RE.match(o.name)
        if m:
            chains.setdefault(m.group(1), {})[int(m.group(2))] = o
    if names:
        wanted = set()
        for n in names:
            m = LOD_RE.match(n)
            wanted.add(m.group(1) if m else n)
        chains = {k: v for k, v in chains.items() if k in wanted}
        for k in wanted:
            if k not in chains and bpy.data.objects.get(k):
                chains[k] = {0: bpy.data.objects[k]}
    if not chains:
        raise ToolError("NO_LODS", "No objects named <name>_LOD0, _LOD1 ... found",
                        hint="Name the levels Crate_LOD0, Crate_LOD1, ... (lod_generate does), or pass objects.")
    issues, add = _issues()
    rows = []
    vr = a["platform"] == "vr"
    for base, levels in sorted(chains.items()):
        ids = sorted(levels)
        lv = [levels[i] for i in ids]
        row = {"asset": base, "levels": [{"name": o.name, "triangles": _tris(o)} for o in lv]}
        if len(lv) == 1:
            add("low", "%s has no LOD chain" % base, [lv[0].name], "Make LODs with lod_generate (about 50/25/10%).",
                "Without LODs the full mesh renders at every distance.")
        l0 = lv[0]
        o0 = l0.matrix_world.translation
        dims0 = Vector(l0.dimensions)
        slots0 = [sl.material.name if sl.material else None for sl in l0.material_slots]
        for prev, o in zip(lv, lv[1:]):
            t0, t1 = _tris(prev), _tris(o)
            ratio = t1 / t0 if t0 else 0
            if ratio > 0.75:
                add("medium", "%s keeps %.0f%% of %s's triangles" % (o.name, 100 * ratio, prev.name), [o.name],
                    "Cut each level by 40-60% (ratios near 50/25/10% of LOD0).", "A level that saves little costs memory and a switch for nothing.")
            elif ratio < 0.15 and t1 > 0:
                add("low", "%s drops to %.0f%% of %s" % (o.name, 100 * ratio, prev.name), [o.name],
                    "Add an intermediate level or switch it farther away.", "A big drop pops visibly at the switch distance.")
            if (o.matrix_world.translation - o0).length > 0.001:
                add("medium", "%s origin is %.1f mm from LOD0's" % (o.name, 1000 * (o.matrix_world.translation - o0).length), [o.name],
                    "Put every level's origin at the same point (set_origin).", "Engines swap levels in place; a shifted origin jumps.")
            d = Vector(o.dimensions)
            if dims0.length and (d - dims0).length / dims0.length > 0.05:
                add("medium", "%s bounds differ from LOD0 by %.0f%%" % (o.name, 100 * (d - dims0).length / dims0.length), [o.name],
                    "Keep the silhouette and bounds; decimate inside the shape.", "A level that shrinks or grows pops when it switches.")
            slots = [sl.material.name if sl.material else None for sl in o.material_slots]
            if slots != slots0 and not (len(slots) == 1 and ids[lv.index(o)] >= 2):
                add("medium", "%s material slots %s differ from LOD0 %s" % (o.name, slots, slots0), [o.name],
                    "Keep the same slots in the same order (or one merged material from LOD2 down).",
                    "Engines map materials by slot index; a changed order paints the wrong material.")
            if len(o.data.uv_layers) != len(l0.data.uv_layers):
                add("low", "%s has %d UV maps, LOD0 has %d" % (o.name, len(o.data.uv_layers), len(l0.data.uv_layers)), [o.name],
                    "Keep the UV layout (decimate, never re-unwrap an LOD) and the lightmap UV.", "Re-unwrapped LODs swim when they switch.")
        if vr and len(lv) > 1 and max(dims0) < 0.5:
            add("low", "%s is a small VR prop with LODs" % base, [l0.name],
                "In VR keep LOD0 within 2 m; hand-held props rarely need more than LOD0-LOD1.", "Players inspect props up close in VR; LOD pops are obvious.")
        if max(dims0) < 0.3 and len(lv) > 3:
            add("low", "%s is small (%.0f cm) but has %d levels" % (base, 100 * max(dims0), len(lv)), [l0.name],
                "Two levels are enough for a prop around 20 cm.", "Small props leave the screen before deep LODs pay off.")
        # collision
        ucx = [o for o in pool if re.match(r"^(UCX|UBX|USP|UCP)_%s(_\d+)?$" % re.escape(base), o.name)]
        row["collision"] = [o.name for o in ucx]
        if ucx:
            t, bm = _bvh(l0, evaluated=False)
            Ninv = None
            for c in ucx:
                tri = _tris(c)
                if c.name.startswith("UCX") and _hull_ratio(c) < 0.97:
                    add("high", "%s is not convex" % c.name, [c.name], "Rebuild it as convex hulls (collision_generate).",
                        "Engines treat UCX meshes as convex; a concave one is replaced by its hull or rejected.")
                if tri > 255:
                    add("medium", "%s has %d triangles" % (c.name, tri), [c.name], "Keep each hull under 255 triangles (Unity's limit; Unreal keeps 32 vertices a hull).",
                        "Over the limit the engine simplifies the hull itself, badly.")
                co = _world_co(c)
                outside = []
                for p in co[:: max(1, len(co) // 400)]:
                    loc, nrm, idx, dist = t.find_nearest(Vector(p))
                    if loc is not None and (Vector(p) - loc).dot(nrm) > 0:
                        outside.append(dist)
                if outside and max(outside) > 0.03:
                    add("medium", "%s sticks out up to %.1f cm past the render mesh" % (c.name, 100 * max(outside)), [c.name],
                        "Inset collision 1-3 cm inside the visible surface.", "Players and bullets stop on air in front of the mesh.")
            bm.free()
            if len(ucx) > 32:
                add("medium", "%s uses %d collision hulls" % (base, len(ucx)), [u.name for u in ucx[:5]],
                    "Use 10 or fewer (32 is Unity's limit).", "Each hull is a physics shape the engine tests every frame.")
        rows.append(row)
    return _finish(issues, assets=rows)


# ---------------------------------------------------------------- simulation_check
@tool("simulation_check")
def simulation_check(a):
    s = core.scene()
    issues, add = _issues()
    out = {}
    objs = core.scene_objects()
    rw = s.rigidbody_world
    actives, passives = [], []
    for o in objs:
        rb = o.rigid_body
        if rb is None:
            continue
        (actives if rb.type == "ACTIVE" else passives).append(o)
    if rw and (actives or passives):
        out["rigid_body"] = {"substeps_per_frame": rw.substeps_per_frame, "solver_iterations": rw.solver_iterations,
                             "active": len(actives), "passive": len(passives)}
        stacked = _stacked(actives)
        if stacked >= 3 and rw.solver_iterations < 20:
            add("medium", "%d stacked active bodies with %d solver iterations" % (stacked, rw.solver_iterations), [o.name for o in actives[:6]],
                "Raise solver iterations to 20-30 for stacks.", "With the default 10 iterations stacks jitter, slide and collapse on their own.")
        for o in actives:
            rb = o.rigid_body
            d = sorted(o.dimensions)
            if rb.collision_shape == "MESH":
                add("medium", "%s: active body uses the Mesh collision shape" % o.name, [o.name],
                    "Use Convex Hull (or a box/sphere/capsule) for moving bodies; Mesh is for passive concave ground.",
                    "Mesh shapes on moving bodies are slow and fall through each other.")
            margin = rb.collision_margin if rb.use_margin or rb.collision_shape in ("CONVEX_HULL", "MESH") else 0.04
            if d[0] < 2 * max(margin, 0.001) * 2 and d[0] > 0:
                add("medium", "%s: %.1f cm thin with a %.2f m collision margin" % (o.name, d[0] * 100, margin), [o.name],
                    "Lower the margin (0.001-0.005 m for small objects) or raise steps per second to 120-240.",
                    "Small or thin bodies tunnel through or float on the margin; the default 0.04 m is sized for metre-scale objects.")
            vol = d[0] * d[1] * d[2]
            if abs(rb.mass - 1.0) < 1e-6 and vol > 0.05:
                add("low", "%s: default mass 1 kg for a %.2f m^3 object" % (o.name, vol), [o.name],
                    "Set a real mass (a 0.5 m wooden crate is 5-10 kg; wood about 500 kg/m^3, stone about 2,500).",
                    "Every body at 1 kg reacts the same; heavy and light things stop reading as different materials.")
        ov = _overlaps(actives + passives)
        if ov:
            add("high", "%d pair(s) of rigid bodies overlap at the start frame" % len(ov), list({n for p in ov for n in p})[:8],
                "Separate them by a few millimetres before frame 1.", "Overlapping bodies push apart violently and the scene explodes at frame 1.")
        for o in passives:
            if o.animation_data and o.animation_data.action and not o.rigid_body.kinematic:
                add("medium", "%s: passive body is animated but not marked Animated" % o.name, [o.name],
                    "Tick Animated (kinematic) so the solver follows the keys.", "Without it the collider stays where it started.")
        if any(max(o.dimensions) < 0.1 for o in actives) and rw.substeps_per_frame < 4:
            add("low", "Small bodies with %d substeps per frame" % rw.substeps_per_frame, [],
                "Raise substeps (about 120-240 steps per second) for small or fast objects.", "Fast small bodies pass through walls between steps.")
    # cloth
    cloths = []
    colliders = [o for o in objs if any(m.type == "COLLISION" for m in o.modifiers)]
    for o in objs:
        for m in o.modifiers:
            if m.type != "CLOTH":
                continue
            st, cs = m.settings, m.collision_settings
            el = _median_edge(o)
            row = {"object": o.name, "quality": st.quality, "mass_kg": rnd(st.mass, 3), "collision_distance": rnd(cs.distance_min, 4),
                   "self_collision": cs.use_self_collision, "median_edge_cm": rnd(el * 100, 2), "vertices": len(o.data.vertices)}
            cloths.append(row)
            if st.quality < 5:
                add("medium", "%s: cloth quality %d" % (o.name, st.quality), [o.name], "Use 5-10 steps (10-15 for layered or fast cloth).",
                    "Low quality steps jitter and let cloth pass through colliders.")
            if not colliders:
                add("medium", "%s: cloth but nothing in the scene has a Collision modifier" % o.name, [o.name],
                    "Add physics_add type=collision to the body or ground it should rest on.", "The cloth falls through everything.")
            if cs.distance_min < 0.002 or cs.distance_min > 0.03:
                add("low", "%s: collision distance %.3f m" % (o.name, cs.distance_min), [o.name],
                    "Use about 0.005-0.015 m (0.02-0.03 m if it pokes through).", "Too small pokes through, too large floats off the body.")
            if el > 0 and max(o.dimensions) > 0.5 and el > 0.1:
                add("medium", "%s: cloth edges are %.0f cm long" % (o.name, el * 100), [o.name],
                    "Subdivide to 2-4 cm spacing for a cape (10 cm for a flag, 1.5-2.5 cm at skirt folds).",
                    "Cloth folds at vertices; a sparse mesh folds in big triangles.")
            elif el > 0 and el < 0.008 and len(o.data.vertices) > 20000:
                add("low", "%s: %d vertices at %.1f cm spacing" % (o.name, len(o.data.vertices), el * 100), [o.name],
                    "Simulate a coarser proxy and drive the detailed mesh with Surface Deform.", "Dense cloth bakes slowly and stores large caches.")
            pin = st.vertex_group_mass
            if pin:
                vg = o.vertex_groups.get(pin)
                if vg is None or not any(g.group == vg.index and g.weight > 0 for v in o.data.vertices for g in v.groups):
                    add("medium", "%s: pin group %r is missing or empty" % (o.name, pin), [o.name],
                        "Paint weight 1 where the cloth attaches.", "Nothing holds the cloth; it falls off.")
            pc = m.point_cache
            if pc.frame_start >= s.frame_start:
                add("low", "%s: the cloth starts simulating on the first rendered frame" % o.name, [o.name],
                    "Start the cache 20+ frames before the shot so the cloth settles (pre-roll).",
                    "Cloth starts in its modelled shape and visibly drops into place during the shot.")
    if cloths:
        out["cloth"] = cloths
    # fluid
    fluids = []
    for o in objs:
        for m in o.modifiers:
            if m.type == "FLUID" and m.fluid_type == "DOMAIN":
                ds = m.domain_settings
                res = ds.resolution_max
                cell = max(o.dimensions) / max(1, res)
                row = {"domain": o.name, "type": ds.domain_type, "resolution": res, "cell_cm": rnd(cell * 100, 2)}
                fluids.append(row)
                if res < 64:
                    add("low", "%s: domain resolution %d" % (o.name, res), [o.name], "64 to test, 128 to deliver, 256+ for close-ups.",
                        "Each doubling costs about 8x the bake time; below 64 detail is gone.")
                lo, hi = core.world_bbox([o], evaluated=False)
                flows = [f for f in objs if f is not o and any(mm.type == "FLUID" and mm.fluid_type in ("FLOW", "EFFECTOR") for mm in f.modifiers)]
                for f in flows:
                    flo, fhi = core.world_bbox([f], evaluated=False)
                    gap = min(min(flo[i] - lo[i], hi[i] - fhi[i]) for i in range(3))
                    if gap < 2 * cell:
                        add("medium", "%s: %s is within 2 cells of the domain wall" % (o.name, f.name), [f.name, o.name],
                            "Keep 2+ cells of clearance between flows/obstacles and the domain boundary.", "Fluid sticks to or leaks at the wall.")
                if flows:
                    fl, fh = core.world_bbox(flows, evaluated=False)
                    fv = max(1e-6, (fh - fl).x * (fh - fl).y * max(1e-3, (fh - fl).z))
                    dv = o.dimensions.x * o.dimensions.y * o.dimensions.z
                    if dv / fv > 30:
                        add("low", "%s: the domain is %.0f times the volume of its flows" % (o.name, dv / fv), [o.name],
                            "Shrink the domain around where the fluid goes (or use adaptive domain for gas).", "Empty cells cost bake time and disk.")
                if ds.domain_type == "GAS":
                    mats = [sl.material for sl in o.material_slots if sl.material]
                    if not any(mm.use_nodes and any(n.type in ("PRINCIPLED_VOLUME", "VOLUME_SCATTER") for n in mm.node_tree.nodes) for mm in mats):
                        add("medium", "%s: gas domain without a volume material" % o.name, [o.name],
                            "Give the domain a Principled Volume material.", "Smoke without a volume shader renders as nothing.")
    if fluids:
        out["fluid"] = fluids
    # hair dynamics
    for o in objs:
        for ps in getattr(o, "particle_systems", []):
            if ps.settings.type == "HAIR" and ps.settings.use_hair_dynamics and not any(m.type == "COLLISION" for m in o.modifiers):
                add("low", "%s: hair dynamics with no collision on the emitter" % o.name, [o.name],
                    "Add a Collision modifier to the head so strands rest on it.", "Simulated hair falls through the scalp.")
    if not out and not issues:
        out["note"] = "No simulations in the scene."
    return _finish(issues, **out)


def _median_edge(o):
    me = o.data
    if not me.edges:
        return 0.0
    co = _world_co(o)
    ev = np.empty(len(me.edges) * 2, dtype=np.int64)
    me.edges.foreach_get("vertices", ev)
    ev = ev.reshape(-1, 2)
    return float(np.median(np.linalg.norm(co[ev[:, 0]] - co[ev[:, 1]], axis=1)))


def _stacked(actives):
    if len(actives) < 3:
        return 0
    boxes = [core.world_bbox([o], evaluated=False) for o in actives]
    n = 0
    for i, (lo, hi) in enumerate(boxes):
        for j, (lo2, hi2) in enumerate(boxes):
            if i != j and abs(lo.z - hi2.z) < 0.02 and lo.x < hi2.x and lo2.x < hi.x and lo.y < hi2.y and lo2.y < hi.y:
                n += 1
                break
    return n


def _inside(points, tree, depth=0.002):
    for p in points:
        loc, nrm, idx, dist = tree.find_nearest(Vector(p))
        if loc is not None and dist > depth and (Vector(p) - loc).dot(nrm) < 0:
            return True
    return False


def _overlaps(bodies):
    """Pairs that interpenetrate by more than 2 mm (resting contact does not count)."""
    bodies = [o for o in bodies if o.type == "MESH"][:60]
    trees, pts = [], []
    for o in bodies:
        t, bm = _bvh(o, evaluated=False)
        bm.free()
        trees.append(t)
        co = _world_co(o)
        M = o.matrix_world
        polys = o.data.polygons
        cen = np.array([list(M @ polys[i].center) for i in range(0, len(polys), max(1, len(polys) // 300))]).reshape(-1, 3)
        pts.append(np.vstack([co[:: max(1, len(co) // 300)], cen]))   # face centres catch box-in-box overlaps
    pairs = []
    for i in range(len(bodies)):
        for j in range(i + 1, len(bodies)):
            if bodies[i].rigid_body.type == "PASSIVE" and bodies[j].rigid_body.type == "PASSIVE":
                continue
            if trees[i].overlap(trees[j]) and (_inside(pts[i], trees[j]) or _inside(pts[j], trees[i])):
                pairs.append((bodies[i].name, bodies[j].name))
    return pairs
