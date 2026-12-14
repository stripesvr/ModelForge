"""Readiness for a destination: 3D printing (print_check) and animation rigs (rig_check).

The numbers come from printing service guides (Protolabs Network, Formlabs, Prusa, HP), the 3MF specification and the
engine and glTF rules for skinning (four influences, weights that sum to one), as gathered in the 0.13.0 research.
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
from .tools_audit import _finish, _issues, _meshes, _obb
from .tools_judge import _face_islands

# ------------------------------------------------------------------------------------------------- print_check
# process: (supported wall, free-standing wall, smallest feature, clearance between parts printed together, needs
# supports, escape hole for hollow parts) in mm
PROCESS = {
    "fdm": (0.8, 1.0, 0.4, 0.3, True, None),
    "sla": (0.5, 1.0, 0.2, 0.2, True, 3.5),
    "sls": (0.8, 1.0, 0.76, 0.3, False, 3.5),
    "mjf": (0.7, 1.0, 0.5, 0.7, False, 3.0),
}
BED_MM = 250.0


def _world_bm(o, dg):
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        bm = bmesh.new()
        bm.from_mesh(me)
    finally:
        ev.to_mesh_clear()
    bm.transform(o.matrix_world)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bm.normal_update()
    return bm


def _walls(bm, isl, n, rng):
    """Wall thickness at points spread over the surface: inward rays that stay inside their own shell."""
    faces = list(bm.faces)
    if not faces:
        return np.zeros(0)
    area = np.array([f.calc_area() for f in faces])
    if area.sum() <= 0:
        return np.zeros(0)
    bvh = BVHTree.FromBMesh(bm, epsilon=0.0)
    pick = rng.choice(len(faces), size=min(n, len(faces) * 4), p=area / area.sum())
    size = max(1e-6, max((v.co for v in bm.verts), key=lambda c: c.length).length)
    eps = 1e-7
    out = []
    for i in pick.tolist():
        f = faces[i]
        if f.calc_area() <= 0:
            continue
        p = f.calc_center_median()
        d = -f.normal
        origin, gone = p + d * eps, 0.0
        for _ in range(6):
            h = bvh.ray_cast(origin, d, size * 4)
            if h[0] is None:
                break
            if isl[h[2]] == isl[i]:
                out.append(gone + h[3] + eps)
                break
            gone += h[3] + eps
            origin = h[0] + d * eps
    return np.array(out)


@tool("print_check")
def print_check(a):
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    proc = a["process"]
    wall_sup, wall_free, feature, clear, supports, escape = PROCESS[proc]
    mm = float(a["scale_mm"])           # millimetres per Blender unit (1000: modelled in metres)
    dg = bpy.context.evaluated_depsgraph_get()
    issues, add = _issues()
    rng = np.random.default_rng(11)
    rows, shells = [], []
    all_lo, all_hi = None, None
    for o in objs:
        bm = _world_bm(o, dg)
        try:
            if not bm.faces:
                continue
            flist = [tuple(v.index for v in f.verts) for f in bm.faces]
            isl = _face_islands(len(bm.verts), flist)
            boundary = sum(1 for e in bm.edges if e.is_boundary)
            nonman_e = sum(1 for e in bm.edges if len(e.link_faces) > 2)
            nonman_v = sum(1 for v in bm.verts if v.link_faces and not v.is_manifold and not any(e.is_boundary for e in v.link_edges))
            flipped = sum(1 for e in bm.edges if len(e.link_faces) == 2 and not e.is_contiguous)
            # collapsed faces: next to no area for their size (a sliver or a fan with two corners on one point)
            degenerate = 0
            for f in bm.faces:
                e = max(x.calc_length() for x in f.edges)
                if f.calc_area() < max(1e-6 * e * e, (1e-4 / mm) ** 2):
                    degenerate += 1
            # self-intersection: triangles that cross without sharing a vertex
            tree = BVHTree.FromBMesh(bm, epsilon=0.0)
            crossing = 0
            for i, j in tree.overlap(tree):
                if i < j and not (set(bm.faces[i].verts) & set(bm.faces[j].verts)):
                    crossing += 1
            # shells: closed ones with a negative volume are cavities (a hollow part)
            vols = {}
            for k, f in enumerate(bm.faces):
                c = f.calc_center_median()
                vols[isl[k]] = vols.get(isl[k], 0.0) + f.calc_area() * c.dot(f.normal) / 3.0
            cavities = [s for s, v in vols.items() if v < 0] if boundary == 0 and flipped == 0 else []
            walls = _walls(bm, isl, a["samples"], rng) * mm
            # each shell's smallest size
            co = np.array([v.co[:] for v in bm.verts])
            for s in set(isl.tolist()):
                vi = sorted({v.index for k in np.nonzero(isl == s)[0].tolist() for v in bm.faces[k].verts})
                if len(vi) >= 4:
                    _, _, e, _ = _obb(co[vi])
                    shells.append((o.name, s, float(e[2]) * mm, co[vi]))
            lo, hi = co.min(axis=0), co.max(axis=0)
            all_lo = lo if all_lo is None else np.minimum(all_lo, lo)
            all_hi = hi if all_hi is None else np.maximum(all_hi, hi)
            normals = np.array([f.normal[:] for f in bm.faces])
            areas = np.array([f.calc_area() for f in bm.faces])
            centres = np.array([f.calc_center_median()[:] for f in bm.faces])
            row = {"object": o.name, "open_edges": boundary, "non_manifold_edges": nonman_e, "non_manifold_vertices": nonman_v,
                   "flipped_neighbours": flipped, "degenerate_faces": degenerate, "self_intersections": crossing,
                   "volume_mm3": rnd(float(bm.calc_volume(signed=True)) * mm ** 3, 1), "cavities": len(cavities)}
            if len(walls):
                row.update({"wall_min_mm": rnd(float(np.percentile(walls, 2)), 3), "wall_median_mm": rnd(float(np.median(walls)), 3)})
            rows.append((o, row, walls, normals, areas, centres))
        finally:
            bm.free()
    if not rows:
        raise ToolError("NO_FACES", "Nothing with faces to check")
    for o, row, walls, normals, areas, centres in rows:
        n = o.name
        if row["open_edges"]:
            add("high", "%s is not watertight: %d open edges (holes)" % (n, row["open_edges"]), [n],
                "edit_fill the holes (or a Solidify modifier for a surface meant as a wall), then validate_mesh.",
                "A slicer must tell inside from outside everywhere; one pinhole leaves the volume undefined and slices as a shell with a void.")
        if row["non_manifold_edges"] or row["non_manifold_vertices"]:
            add("high", "%s has %d edges shared by three or more faces and %d pinched vertices" % (n, row["non_manifold_edges"], row["non_manifold_vertices"]), [n],
                "Delete the inner walls, split pinched vertices, then edit_merge_by_distance.",
                "Internal walls and bow-tie vertices give the slicer two answers for inside; layers come out with gaps or extra walls.")
        if row["flipped_neighbours"] or row["volume_mm3"] < 0:
            add("high", "%s has faces turned inside out (%d edges between opposite windings%s)" % (n, row["flipped_neighbours"], ", negative volume" if row["volume_mm3"] < 0 else ""), [n],
                "edit_normals action=recalculate_outside.", "A flipped patch slices as a cavity or vanishes from the print.")
        if row["degenerate_faces"]:
            add("medium", "%s has %d zero-area faces" % (n, row["degenerate_faces"]), [n], "edit_merge_by_distance, then delete loose and degenerate geometry.",
                "Degenerate faces break normal computation and leave slicing artefacts.")
        if row["self_intersections"]:
            add("medium", "%s intersects itself (%d crossing face pairs)" % (n, row["self_intersections"]), [n],
                "Join overlapping pieces with a boolean union (modifier_add type=BOOLEAN operation=UNION), or voxel_remesh for a print copy.",
                "STL has no rule for overlapping volumes; some slicers fill them, others leave gaps or double walls.")
        if len(walls):
            thin = float(np.percentile(walls, 2))
            if thin < wall_sup:
                add("high", "%s has walls %.2f mm thick, under the %.1f mm %s can print" % (n, thin, wall_sup, proc.upper()), [n],
                    "Thicken to at least %.1f mm (%.1f mm for free-standing walls, plus 20%% margin): a Solidify modifier, or scale the thin part." % (wall_sup * 1.2, wall_free * 1.2),
                    "Walls under the process minimum print broken, warp or are missing altogether.")
            elif thin < wall_free * 1.2:
                add("low", "%s has walls of %.2f mm: fine where supported, risky free-standing (%.1f mm with margin)" % (n, thin, wall_free * 1.2), [n],
                    "Thicken free-standing walls and fins to %.1f mm." % (wall_free * 1.2), "A wall at exactly the minimum is a coin flip; design 20% above it.")
        if row["cavities"]:
            if escape:
                add("medium", "%s is hollow with an enclosed cavity: %s cannot drain it" % (n, proc.upper()), [n],
                    "Cut two escape holes of at least %.1f mm into the cavity, at opposite ends." % escape,
                    "Trapped resin or powder stays inside, adds weight and can crack the part.")
            else:
                add("low", "%s has an enclosed cavity" % n, [n], "Fine for FDM (the slicer fills or skips it); check the slicer preview.",
                    "A modelled void inside a closed part prints as an empty pocket.")
    # features too small to print
    small = [(on, mn) for on, s, mn, _ in shells if mn < feature]
    if small:
        add("high", "%d pieces are thinner than the %.2f mm %s resolves (e.g. %s at %.2f mm)" % (len(small), feature, proc.upper(), small[0][0], small[0][1]),
            sorted({s[0] for s in small}), "Make them at least %.2f mm across, or leave them out of the print." % (feature * 1.5),
            "Detail smaller than the process resolution disappears or snaps off.")
    # parts printed together: they need a gap to move, or must overlap to fuse
    if len(shells) >= 2 and len(shells) <= 40:
        pts_all = [(on, s, P) for on, s, _, P in shells]
        close = []
        for i, (on, s, P) in enumerate(pts_all):
            others = [Q for j, (_, _, Q) in enumerate(pts_all) if j != i]
            Qs = np.concatenate(others)
            from mathutils.kdtree import KDTree
            kd = KDTree(len(Qs))
            for k, q in enumerate(Qs.tolist()):
                kd.insert(q, k)
            kd.balance()
            sel = P if len(P) <= 400 else P[rng.choice(len(P), 400, replace=False)]
            d = min(kd.find(p)[2] for p in sel.tolist()) * mm
            if 1e-3 < d < clear:
                close.append((on, d))
        if close and a["assembled"]:
            add("medium", "%d parts sit %.2f mm from a neighbour, under the %.1f mm %s needs to stay apart" % (len(close), min(c[1] for c in close), clear, proc.upper()),
                sorted({c[0] for c in close}), "Open the gap to at least %.1f mm (snap fits %.1f mm), or join the parts if they should be one." % (clear, 0.5 if proc == "fdm" else 0.3),
                "Gaps under the printer's accuracy fuse; a moving part printed in place then cannot move.")
        elif close:
            add("low", "%d separate pieces nearly touch (%.2f mm): they will fuse or print as loose bits" % (len(close), min(c[1] for c in close)),
                sorted({c[0] for c in close}), "Join them (boolean union) or open the gap; set assembled=true if they must move.",
                "Nearly touching shells print as a weak joint, neither apart nor properly one.")
    # supports and orientation
    allN = np.concatenate([r[3] for r in rows])
    allA = np.concatenate([r[4] for r in rows])
    allC = np.concatenate([r[5] for r in rows])
    best, bed_tol = None, 0.2 / mm
    trials = {"as modelled (Z up)": np.eye(3)}
    for name, axis in (("on its back (+Y down)", (1, 0, 0, 90)), ("on its front (-Y down)", (1, 0, 0, -90)),
                       ("on its left side", (0, 1, 0, 90)), ("on its right side", (0, 1, 0, -90)), ("upside down", (1, 0, 0, 180))):
        ax = np.array(axis[:3], dtype=float)
        t = math.radians(axis[3])
        K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
        trials[name] = np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K
    support = {}
    for name, R in trials.items():
        nz = allN @ R.T
        cz = allC @ R.T
        floor = cz[:, 2].min()
        over = (nz[:, 2] < -math.cos(math.radians(45))) & (cz[:, 2] > floor + bed_tol)
        support[name] = float(allA[over].sum() / max(1e-12, allA.sum()))
        if best is None or support[name] < support[best] - 0.01:
            best = name
    share = support["as modelled (Z up)"]
    if supports and share > 0.05:
        better = best != "as modelled (Z up)" and support[best] < share * 0.6
        add("medium" if share > 0.25 else "low", "%d%% of the surface overhangs more than 45 degrees and needs support" % round(100 * share), [o.name for o in objs],
            ("Print it %s (%d%% needs support) or " % (best, round(100 * support[best])) if better else "") +
            "add chamfers under the overhangs, turn round holes into teardrops, or split the part.",
            "Surfaces printed into air sag and leave scars where supports are removed; orientation is a design decision.")
    # size and units
    size_mm = (all_hi - all_lo) * mm
    big = float(size_mm.max())
    if big > BED_MM * 1.2:
        add("low", "the model is %.0f mm long, bigger than most printer beds (about 250 mm)" % big, [o.name for o in objs],
            "Split it into parts with pins or a dovetail, or check your printer's build volume.", "A part larger than the build volume cannot print in one piece.")
    if big < 5:
        add("medium", "the whole model is only %.1f mm across" % big, [o.name for o in objs],
            "Check the units: model in metres and pass scale_mm=1000, or set the real size with set_transform.",
            "STL carries no units; a model this small is usually a unit mix-up (25.4x or 1000x).")
    sc = core.scene()
    out = {"process": proc, "scale_mm": mm, "size_mm": [rnd(float(x), 2) for x in size_mm], "support_share": rnd(share, 3),
           "best_orientation": best, "support_by_orientation": {k: rnd(v, 3) for k, v in support.items()},
           "objects": [r[1] for r in rows], "pieces": len(shells),
           "note": "Export with export_model format=stl (or 3mf, which records millimetres). STL has no units: the slicer assumes mm, "
                   "so export at %g mm per Blender unit." % mm}
    if abs(sc.unit_settings.scale_length - 1) > 1e-6:
        out["note"] += " The scene unit scale is %g, which some exporters apply." % sc.unit_settings.scale_length
    return _finish(issues, **out)


# --------------------------------------------------------------------------------------------------- rig_check
SIDE_L = (".l", "_l", "-l", ".left", "_left", "left")
SIDE_R = (".r", "_r", "-r", ".right", "_right", "right")
HELPER_WORDS = ("ik", "pole", "target", "ctrl", "control", "root", "mch", "helper")


def _side(name):
    low = name.lower()
    if low.endswith(SIDE_L) or low.startswith(("left", "l_")):
        return "L"
    if low.endswith(SIDE_R) or low.startswith(("right", "r_")):
        return "R"
    return None


def _mirror_name(name):
    for a_, b_ in ((".L", ".R"), ("_L", "_R"), (".l", ".r"), ("_l", "_r"), ("Left", "Right"), ("left", "right")):
        if name.endswith(a_):
            return name[: -len(a_)] + b_
        if name.endswith(b_):
            return name[: -len(b_)] + a_
    return None


def _limit_and_normalise(o, deform, limit):
    """Keep the strongest `limit` deform weights per vertex and make them sum to one."""
    vgs = o.vertex_groups
    changed = 0
    for v in o.data.vertices:
        ws = [(g.group, g.weight) for g in v.groups if g.group < len(vgs) and vgs[g.group].name in deform and g.weight > 1e-6]
        if not ws:
            continue
        ws.sort(key=lambda t: -t[1])
        keep, drop = ws[:limit], ws[limit:]
        tot = sum(w for _, w in keep)
        if not drop and abs(tot - 1) < 1e-3:
            continue
        for gi, _ in drop:
            vgs[gi].remove([v.index])
        for gi, w in keep:
            vgs[gi].add([v.index], w / tot, "REPLACE")
        changed += 1
    return changed


def _clean_sides(o, arm, deform):
    """Remove weights a vertex clearly on one side takes from a bone clearly on the other (one thigh following the other)."""
    vgs = o.vertex_groups
    inv = arm.matrix_world.inverted()
    mw = o.matrix_world
    bone_x = {b.name: b.head_local.x for b in arm.data.bones}
    margin = 0.02 * max(1e-6, max(arm.dimensions.z, o.dimensions.z))
    changed = 0
    for v in o.data.vertices:
        x = (inv @ (mw @ v.co)).x
        if abs(x) <= margin:
            continue
        ws = [(g.group, g.weight) for g in v.groups if g.group < len(vgs) and vgs[g.group].name in deform and g.weight > 1e-6]
        far = [gi for gi, _ in ws if _side(vgs[gi].name) == ("R" if x > 0 else "L")
               and (bone_x.get(vgs[gi].name, 0) < -margin if x > 0 else bone_x.get(vgs[gi].name, 0) > margin)]
        if far and len(far) < len(ws):
            for gi in far:
                vgs[gi].remove([v.index])
            changed += 1
    return changed


def fix_skin(o, arm, limit=4):
    """What a game-ready skin needs after automatic weights: no cross-side weights, at most `limit` influences, sums of 1."""
    deform = {b.name for b in arm.data.bones if b.use_deform}
    n = _clean_sides(o, arm, deform)
    return n + _limit_and_normalise(o, deform, limit)


def _outside(bvh, q, scale):
    """A point is outside a closed body when rays from it escape in several directions (robust where shells overlap)."""
    from mathutils import Vector
    escaped = 0
    for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1), (0.577, 0.577, 0.577), (-0.577, -0.577, 0.577)):
        if bvh.ray_cast(q, Vector(d), scale * 20)[0] is None:
            escaped += 1
    return escaped >= 2


@tool("rig_check")
def rig_check(a):
    objs = _meshes(a.get("objects"))
    skinned = [(o, m.object) for o in objs for m in o.modifiers if m.type == "ARMATURE" and m.object is not None]
    if not skinned:
        raise ToolError("NO_RIG", "None of these meshes is skinned to an armature",
                        hint="armature_create, then armature_bind; or pass the skinned meshes in objects.")
    limit = a["max_influences"]
    target = a["target"]
    issues, add = _issues()
    rows, fixed = [], 0
    arms = []
    for o, arm in skinned:
        if arm not in arms:
            arms.append(arm)
        deform = {b.name for b in arm.data.bones if b.use_deform}
        if a["fix"]:
            fixed += _clean_sides(o, arm, deform) + _limit_and_normalise(o, deform, limit)
        vgs = o.vertex_groups
        names = [g.name for g in vgs]
        inv = arm.matrix_world.inverted()
        bone_x = {b.name: b.head_local.x for b in arm.data.bones}
        height = max(1e-6, max(arm.dimensions.z, o.dimensions.z))
        margin = 0.02 * height
        unweighted = over = unnorm = leaks = 0
        most = 0
        mw = o.matrix_world
        for v in o.data.vertices:
            ws = [(names[g.group], g.weight) for g in v.groups if g.group < len(names) and names[g.group] in deform and g.weight > 1e-3]
            tot = sum(w for _, w in ws)
            if tot <= 1e-6:
                unweighted += 1
                continue
            most = max(most, len(ws))
            if len(ws) > limit:
                over += 1
            if abs(tot - 1) > 0.01:
                unnorm += 1
            x = (inv @ (mw @ v.co)).x
            if abs(x) > margin:
                for bn, w in ws:
                    s = _side(bn)
                    if w > 0.1 and s and ((x > 0 and s == "R" and bone_x.get(bn, 0) < -margin) or (x < 0 and s == "L" and bone_x.get(bn, 0) > margin)):
                        leaks += 1
                        break
        nv = max(1, len(o.data.vertices))
        row = {"object": o.name, "armature": arm.name, "vertices": len(o.data.vertices), "unweighted": unweighted,
               "over_limit": over, "max_influences": most, "not_normalised": unnorm, "leaks_across": leaks}
        rows.append(row)
        if unweighted:
            add("high" if unweighted > 0.002 * nv else "medium", "%s: %d vertices have no bone weight and stay behind when the rig moves" % (o.name, unweighted), [o.name],
                "armature_bind again, or paint the missing area onto the nearest bone.", "Unweighted vertices stretch into spikes as soon as a bone moves.")
        if over:
            add("medium" if target in ("game", "web") else "low", "%s: %d vertices have more than %d bone influences (up to %d)" % (o.name, over, limit, most), [o.name],
                "rig_check fix=true keeps the %d strongest and renormalises." % limit,
                "glTF and most engines use 4 influences; extra ones are dropped on import and the skin moves differently from Blender.")
        if unnorm:
            add("low", "%s: %d vertices have weights that do not sum to 1" % (o.name, unnorm), [o.name], "rig_check fix=true normalises them.",
                "Blender normalises on the fly; glTF requires sums of 1 and some engines do not fix them, so the vertex lags or overshoots.")
        if leaks > 0.002 * nv:
            add("medium", "%s: %d vertices on one side follow a bone on the other side" % (o.name, leaks), [o.name],
                "rig_check fix=true removes the far-side bones from them.",
                "Weights that leak across a gap (one thigh following the other) tear the mesh when the legs move apart.")
        if max(abs(s) for s in o.scale) and max(abs(o.scale[i] - 1) for i in range(3)) > 1e-4:
            add("low", "%s has unapplied scale under its armature" % o.name, [o.name], "apply_transforms before binding.",
                "Scale under a skin distorts it in engines that read the bind matrices.")
    bones_out = []
    for arm in arms:
        s = arm.scale
        if min(s) < 0:
            add("high", "%s has negative scale" % arm.name, [arm.name], "apply_transforms on the armature and the mesh.",
                "Negative scale flips the skin inside out in engines.")
        elif max(abs(s.x - 1), abs(s.y - 1), abs(s.z - 1)) > 1e-4:
            uneven = max(s) / max(1e-9, min(s)) > 1.001
            add("medium" if uneven else "low", "%s has %s unapplied scale (%.3f, %.3f, %.3f)" % (arm.name, "uneven" if uneven else "", s.x, s.y, s.z), [arm.name],
                "apply_transforms on the armature (rotation and scale), then check the rest pose.",
                "Engines expect bones at scale 1; uneven scale on a parent becomes shear on its children, which Unreal does not support.")
        bones = arm.data.bones
        # mesh for inside tests: every mesh skinned to this armature
        meshes = [o for o, ar in skinned if ar == arm]
        was = arm.data.pose_position
        arm.data.pose_position = "REST"            # joints are judged against the mesh in its rest pose, not mid-animation
        core.view_layer().update()
        dg = bpy.context.evaluated_depsgraph_get()
        verts, polys, off = [], [], 0
        try:
            for o in meshes:
                ev = o.evaluated_get(dg)
                me = ev.to_mesh()
                try:
                    M = o.matrix_world
                    verts += [(M @ v.co)[:] for v in me.vertices]
                    polys += [tuple(i + off for i in p.vertices) for p in me.polygons]
                    off += len(me.vertices)
                finally:
                    ev.to_mesh_clear()
        finally:
            arm.data.pose_position = was
            core.view_layer().update()
        bvh = BVHTree.FromPolygons(verts, polys, epsilon=0.0) if polys else None
        Mw = arm.matrix_world
        for b in bones:
            low = b.name.lower()
            if not b.use_deform or any(w in low.replace(".", "_").split("_") for w in HELPER_WORDS):
                continue
            if bvh is None:
                break
            if b.parent is None:            # the root sits wherever the rig is placed, often on the ground
                continue
            q = Mw @ b.head_local             # the joint is the head; a leaf bone's tail is no pivot
            loc, nrm, _, dist = bvh.find_nearest(q)
            if loc is not None and dist > 0.15 * max(b.parent.length, 1e-6) and _outside(bvh, q, max(arm.dimensions)):
                bones_out.append((b.name, "head", dist))
        # IK chains drawn dead straight have no bend direction
        for pb in arm.pose.bones:
            for c in pb.constraints:
                if c.type != "IK":
                    continue
                chain, cur = [], pb
                n = c.chain_count or 32
                while cur is not None and len(chain) < n:
                    chain.append(cur.bone)
                    cur = cur.parent
                ang = 0.0
                for b1, b2 in zip(chain, chain[1:]):
                    v1, v2 = b1.tail_local - b1.head_local, b2.tail_local - b2.head_local      # armature space
                    if v1.length > 1e-9 and v2.length > 1e-9:
                        ang = max(ang, math.degrees(v1.angle(v2)))
                if len(chain) >= 2 and ang < 1.5:
                    add("medium", "the IK chain ending at %s is perfectly straight (%.1f degrees)" % (pb.name, ang), [arm.name],
                        "Give the rest pose a slight bend (a few degrees) at the elbow or knee, in the direction it should fold.",
                        "A straight chain has no bend direction; the solver snaps to either side.")
        # left and right bones should mirror
        unmatched = []
        for b in bones:
            if _side(b.name) != "L":
                continue
            m = _mirror_name(b.name)
            o2 = bones.get(m) if m else None
            if o2 is None:
                unmatched.append(b.name)
                continue
            h1, h2 = b.head_local, o2.head_local
            if abs(h1.x + h2.x) > 0.05 * max(b.length, 1e-6) + 1e-4 or abs(h1.y - h2.y) > 0.05 * max(b.length, 1e-6) + 1e-4 or abs(h1.z - h2.z) > 0.05 * max(b.length, 1e-6) + 1e-4:
                unmatched.append(b.name)
        if unmatched:
            add("low", "%d left bones do not mirror a right bone (%s)" % (len(unmatched), ", ".join(unmatched[:4])), [arm.name],
                "Symmetrize the armature in edit mode, or rename to the .L/.R pattern.",
                "Animation mirroring and retargeting pair bones by name and place; a mismatch makes mirrored poses lopsided.")
        # what the handbook's rigging chapter asks of a body rig
        names_l = [b.name.lower() for b in bones]
        four_legs = any(re.search(r"(front_?paw|front_?foot|fore_?foot|hoof)", n) for n in names_l)
        two_legs = not four_legs and sum(1 for n in names_l if re.search(r"(thigh|upper_?leg|upleg)", n)) == 2
        roots = [b for b in bones if b.parent is None]
        floor = min((v[2] for v in verts), default=None)
        if target == "game" and floor is not None and (two_legs or four_legs) and len(roots) == 1:
            height = max(v[2] for v in verts) - floor
            rz = (Mw @ roots[0].head_local).z
            if height > 0 and rz - floor > 0.2 * height:
                add("low", "the root bone (%s) sits %.0f%% up the body, not on the floor" % (roots[0].name, 100 * (rz - floor) / height), [arm.name],
                    "Add a root bone at the floor under the body (not deforming) and parent the hips to it.",
                    "Engines move a character by its root bone (root motion); a root at the hips bobs the capsule with every step.")
        if four_legs and not any("scapula" in n or "shoulder_blade" in n for n in names_l):
            add("low", "no shoulder-blade bones on a four-legged rig", [arm.name],
                "Add a scapula bone between the chest and each upper arm.",
                "A four-legged animal has no collarbone: the blade slides over the ribs, and the front leg looks stiff without it.")
        deforming = [b for b in bones if b.use_deform]
        if target == "game" and two_legs and len(deforming) < 15:
            add("low", "%d deforming bones: Unity's Humanoid avatar needs at least 15 (hips, spine, chest, neck, head, and upper arm, forearm, hand, thigh, shin, foot on each side)" % len(deforming),
                [arm.name], "Add the missing bones before retargeting.", "Humanoid retargeting refuses a skeleton without them.")
        if target == "game" and len(deforming) > 75:
            add("low", "%d deforming bones: mobile GPUs skin about 75 bones per draw call" % len(deforming), [arm.name],
                "Leave face and finger bones out of mobile exports, or split the mesh by section.", "Over the limit the engine splits the mesh, or drops bones.")
        if target == "web" and len(bones) > 254:
            add("medium", "%s has %d bones; AR viewers take at most 254" % (arm.name, len(bones)), [arm.name],
                "Remove helper bones from the export or bake them out.", "Scene Viewer rejects skins with more bones.")
    if bones_out:
        add("medium", "%d bone joints sit outside the mesh (e.g. %s %s, %.3f m out)" % (len(bones_out), bones_out[0][0], bones_out[0][1], bones_out[0][2]),
            [a_.name for a_ in arms], "Move the joints inside the body, at the real centre of rotation (the elbow at the crease, checked from the side too).",
            "A joint outside the limb bends it around the wrong point: elbows that slide and knees that fold through the skin.")
    out = {"meshes": rows, "armatures": [ar.name for ar in arms], "bones": sum(len(ar.data.bones) for ar in arms),
           "joints_outside": [{"bone": b, "end": w, "distance": rnd(d, 4)} for b, w, d in bones_out[:10]]}
    if a["fix"]:
        out["vertices_fixed"] = fixed
    return _finish(issues, **out)
