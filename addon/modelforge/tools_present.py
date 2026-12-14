"""0.13.0 craft tools: what a finished, professional asset is made of and shown with.

add_fasteners       real ISO screws, bolts and rivets on a surface (socket cap, button, hex bolt, rivet), sized to the part
clean_stack         the modifier order and shading a hard-surface artist uses: booleans, bevel, mirror/array, subdivision,
                    smooth by angle, weighted normals last; applies scale first
turntable           a seamless 360 loop (linear, no repeated frame), with an optional preview strip
breakdown_sheet     the portfolio sheet reviewers expect: beauty, clay, wireframe, colour flats, a detail crop, a scale
                    reference and the numbers (triangles, materials, size)
lookdev             the model under three lights (studio, overcast, sun) with a grey and a chrome ball: materials that
                    clip, go black or lose shape in one light show up
lod_generate        lighter copies (50/25/10%) with their silhouette error measured
collision_generate  convex collision hulls named for game engines (UCX_)
"""
import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from . import core
from . import realworld as rw
from . import tools_eye as eye
from .core import ToolError, rnd, tool
from .tools_judge import _gather, _view_dir, render_mask

# ----------------------------------------------------------------------------------------------- tiny bitmap font
_GLYPHS = {
    "A": "0E 11 11 1F 11 11 11", "B": "1E 11 11 1E 11 11 1E", "C": "0E 11 10 10 10 11 0E", "D": "1E 11 11 11 11 11 1E",
    "E": "1F 10 10 1E 10 10 1F", "F": "1F 10 10 1E 10 10 10", "G": "0E 11 10 17 11 11 0F", "H": "11 11 11 1F 11 11 11",
    "I": "0E 04 04 04 04 04 0E", "J": "07 02 02 02 02 12 0C", "K": "11 12 14 18 14 12 11", "L": "10 10 10 10 10 10 1F",
    "M": "11 1B 15 15 11 11 11", "N": "11 11 19 15 13 11 11", "O": "0E 11 11 11 11 11 0E", "P": "1E 11 11 1E 10 10 10",
    "Q": "0E 11 11 11 15 12 0D", "R": "1E 11 11 1E 14 12 11", "S": "0F 10 10 0E 01 01 1E", "T": "1F 04 04 04 04 04 04",
    "U": "11 11 11 11 11 11 0E", "V": "11 11 11 11 11 0A 04", "W": "11 11 11 15 15 15 0A", "X": "11 11 0A 04 0A 11 11",
    "Y": "11 11 0A 04 04 04 04", "Z": "1F 01 02 04 08 10 1F", "0": "0E 11 13 15 19 11 0E", "1": "04 0C 04 04 04 04 0E",
    "2": "0E 11 01 02 04 08 1F", "3": "1F 02 04 02 01 11 0E", "4": "02 06 0A 12 1F 02 02", "5": "1F 10 1E 01 01 11 0E",
    "6": "06 08 10 1E 11 11 0E", "7": "1F 01 02 04 08 08 08", "8": "0E 11 11 0E 11 11 0E", "9": "0E 11 11 0F 01 02 0C",
    ".": "00 00 00 00 00 0C 0C", ",": "00 00 00 00 0C 04 08", ":": "00 0C 0C 00 0C 0C 00", "-": "00 00 00 1F 00 00 00",
    "/": "01 01 02 04 08 10 10", "%": "18 19 02 04 08 13 03", "(": "02 04 08 08 08 04 02", ")": "08 04 02 02 02 04 08",
    "+": "00 04 04 1F 04 04 00", "_": "00 00 00 00 00 00 1F", " ": "00 00 00 00 00 00 00",
}


def draw_text(img, text, x, y, scale=2, color=(0.92, 0.92, 0.92), backing=True):
    """Write text into an RGBA float image (row 0 at the top), clipped to the image, on a dark plate so it reads
    on any background."""
    h, w = img.shape[:2]
    if backing:
        x0, y0 = max(0, x - scale * 2), max(0, y - scale * 2)
        x1, y1 = min(w, x + len(str(text)) * 6 * scale + scale), min(h, y + 9 * scale)
        img[y0:y1, x0:x1, :3] = img[y0:y1, x0:x1, :3] * 0.25 + 0.04
    cx = x
    for ch in str(text).upper():
        g = _GLYPHS.get(ch, _GLYPHS[" "])
        rows = [int(r, 16) for r in g.split()]
        for ry, bits in enumerate(rows):
            for rx in range(5):
                if bits & (1 << (4 - rx)):
                    y0, x0 = y + ry * scale, cx + rx * scale
                    if 0 <= y0 < h and 0 <= x0 < w:
                        img[y0:min(h, y0 + scale), x0:min(w, x0 + scale), :3] = color
        cx += 6 * scale
    return cx


def _fit(tile, size, bg=0.1):
    """Scale an RGBA image into a size x size square (nearest-neighbour or area average), centred on bg."""
    out = np.full((size, size, 4), bg, dtype=np.float32)
    out[..., 3] = 1
    if tile is None:
        return out
    h, w = tile.shape[:2]
    s = min(size / w, size / h)
    nw, nh = max(1, int(w * s)), max(1, int(h * s))
    yi = np.minimum((np.arange(nh) / s).astype(int), h - 1)
    xi = np.minimum((np.arange(nw) / s).astype(int), w - 1)
    if s < 1:
        k = int(round(1 / s))
        if k > 1:
            pad_h, pad_w = (-h) % k, (-w) % k
            t = np.pad(tile, ((0, pad_h), (0, pad_w), (0, 0)), mode="edge")
            t = t.reshape(t.shape[0] // k, k, t.shape[1] // k, k, 4).mean(axis=(1, 3))
            yi = np.minimum((np.arange(nh) * t.shape[0] / nh).astype(int), t.shape[0] - 1)
            xi = np.minimum((np.arange(nw) * t.shape[1] / nw).astype(int), t.shape[1] - 1)
            tile = t
    small = tile[yi][:, xi]
    y0, x0 = (size - nh) // 2, (size - nw) // 2
    al = small[..., 3:4]
    out[y0:y0 + nh, x0:x0 + nw, :3] = small[..., :3] * al + out[y0:y0 + nh, x0:x0 + nw, :3] * (1 - al)
    return out


# ----------------------------------------------------------------------------------------------- add_fasteners
def _head_mesh(bm, kind, d, h, seg=20):
    """A fastener head of diameter d and height h, base on z=0, in bm. Returns its verts."""
    before = set(bm.verts)
    if kind == "hex_bolt":
        r = d / 2.0
        ret = bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=r, radius2=r, depth=h,
                                    matrix=Matrix.Translation((0, 0, h / 2)) @ Matrix.Rotation(math.radians(30), 4, "Z"))
        # washer face under the head
        bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=d * 0.48, radius2=d * 0.48, depth=h * 0.12,
                              matrix=Matrix.Translation((0, 0, h * 0.06)))
        top = [v for v in ret["verts"] if v.co.z > h * 0.75]
        for v in top:          # chamfer the top corners a little
            v.co.xy *= 0.94
        return [v for v in bm.verts if v not in before]
    if kind in ("rivet", "button"):
        prof = []
        for i in range(7):
            t = i / 6.0
            ang = t * math.pi / 2
            prof.append((math.cos(ang) * d / 2, math.sin(ang) * h))
    else:   # socket cap: a short cylinder with a softly rounded top edge
        prof = [(d / 2, 0.0), (d / 2, h * 0.82), (d * 0.47, h * 0.96), (d * 0.42, h)]
    rings = []
    for (r, z) in prof:
        ring = []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            ring.append(bm.verts.new((math.cos(a) * max(r, 1e-6), math.sin(a) * max(r, 1e-6), z)))
        rings.append(ring)
    for i in range(len(rings) - 1):
        for k in range(seg):
            bm.faces.new((rings[i][k], rings[i][(k + 1) % seg], rings[i + 1][(k + 1) % seg], rings[i + 1][k]))
    bm.faces.new(list(reversed(rings[0])))
    top_ring = rings[-1]
    if kind in ("socket_cap", "button"):
        # hex key socket: the top cap inset to a hexagon and pushed down
        key = d * (0.45 if kind == "socket_cap" else 0.38)
        centre = bm.verts.new((0, 0, prof[-1][1]))
        inner = []
        for k in range(seg):
            a = 2 * math.pi * k / seg
            sector = (a % (math.pi / 3)) - math.pi / 6
            rr = (key / 2) / math.cos(sector)
            inner.append(bm.verts.new((math.cos(a) * rr, math.sin(a) * rr, prof[-1][1])))
        for k in range(seg):
            bm.faces.new((top_ring[k], top_ring[(k + 1) % seg], inner[(k + 1) % seg], inner[k]))
        deep = h * 0.55
        bottom = [bm.verts.new((v.co.x, v.co.y, v.co.z - deep)) for v in inner]
        for k in range(seg):
            bm.faces.new((inner[k], inner[(k + 1) % seg], bottom[(k + 1) % seg], bottom[k]))
        centre.co.z -= deep
        for k in range(seg):
            bm.faces.new((bottom[k], bottom[(k + 1) % seg], centre))
    else:
        bm.faces.new(top_ring)
    return [v for v in bm.verts if v not in before]


_SIDE = {"front": (1, -1), "back": (1, 1), "left": (0, -1), "right": (0, 1), "top": (2, 1), "bottom": (2, -1)}


@tool("add_fasteners")
def add_fasteners(a):
    o = core.get_obj(a["object"], mesh=True)
    kind = a["kind"]
    lo, hi = core.world_bbox([o])
    ax, sign = _SIDE[a["side"]]
    others = [i for i in range(3) if i != ax]
    span = [hi[i] - lo[i] for i in others]
    size = a["size"]
    if size == "auto":
        target = max(0.0035, min(span) * 0.035)
        table = rw.HEX_BOLT if kind == "hex_bolt" else rw.SOCKET_CAP
        size = rw.pick_size(target, table)
    size = size.upper()
    if kind in ("socket_cap",) and size not in rw.SOCKET_CAP or kind == "hex_bolt" and size not in rw.HEX_BOLT \
            or kind == "button" and size not in rw.BUTTON:
        raise ToolError("BAD_ARGUMENT", "No %s size %s" % (kind, size), hint="Sizes: %s" % ", ".join(
            (rw.HEX_BOLT if kind == "hex_bolt" else rw.BUTTON if kind == "button" else rw.SOCKET_CAP)))
    d = rw.head_diameter(kind, size) if kind != "rivet" else max(0.004, min(span) * 0.02)
    if kind == "rivet":
        h = d * 0.38
    elif kind == "hex_bolt":
        h = rw.HEX_BOLT[size][1]
    elif kind == "button":
        h = d * 0.29
    else:
        h = rw.SOCKET_CAP[size][1] * 0.35       # a socket cap usually sits in a counterbore: only the top shows
    # positions in the side's plane (u, v from 0 to 1)
    inset = a.get("inset")
    if inset is None:
        inset = max(1.6 * d, 0.06 * min(span))
    pts = []
    pattern = a["pattern"]
    if a.get("points"):
        pts = [tuple(p) for p in a["points"]]
    else:
        iu, iv = min(0.45, inset / max(span[0], 1e-9)), min(0.45, inset / max(span[1], 1e-9))
        if pattern == "corners":
            pts = [(iu, iv), (1 - iu, iv), (1 - iu, 1 - iv), (iu, 1 - iv)]
        elif pattern in ("edges", "perimeter"):
            spacing = a.get("spacing") or max(0.04, min(0.1, max(span) / 6))
            nu = max(2, int(round((span[0] - 2 * inset) / spacing)) + 1)
            nv = max(2, int(round((span[1] - 2 * inset) / spacing)) + 1)
            for i in range(nu):
                u = iu + (1 - 2 * iu) * i / (nu - 1)
                pts += [(u, iv), (u, 1 - iv)]
            for j in range(1, nv - 1):
                v = iv + (1 - 2 * iv) * j / (nv - 1)
                pts += [(iu, v), (1 - iu, v)]
        elif pattern == "row":
            n = a.get("count") or 4
            pts = [(iu + (1 - 2 * iu) * i / max(1, n - 1), 0.5) for i in range(n)]
        else:
            pts = [(0.5, 0.5)]
    dg = bpy.context.evaluated_depsgraph_get()
    ev = o.evaluated_get(dg)
    Minv = o.matrix_world.inverted()
    normal = Vector((0, 0, 0))
    normal[ax] = sign
    bm = bmesh.new()
    placed, missed = 0, 0
    for (u, v) in pts:
        p = Vector((0, 0, 0))
        p[others[0]] = lo[others[0]] + u * span[0]
        p[others[1]] = lo[others[1]] + v * span[1]
        p[ax] = (hi[ax] if sign > 0 else lo[ax]) + sign * 0.05 * (hi - lo).length
        origin = Minv @ p
        dirl = (Minv.to_3x3() @ (-normal)).normalized()
        hit, loc, nrm, _ = ev.ray_cast(origin, dirl)
        if not hit:
            missed += 1
            continue
        wloc = o.matrix_world @ loc
        wn = (o.matrix_world.to_3x3().inverted().transposed() @ nrm).normalized()
        if wn.dot(normal) < 0.3:
            missed += 1
            continue
        verts = _head_mesh(bm, kind, d, h)
        rot = Vector((0, 0, 1)).rotation_difference(wn).to_matrix().to_4x4()
        T = Matrix.Translation(wloc - wn * (a["embed"] * h)) @ rot
        bmesh.ops.transform(bm, matrix=T, verts=verts)
        placed += 1
    if not placed:
        bm.free()
        raise ToolError("NO_SURFACE", "No surface found on the %s side of %s at the fastener positions" % (a["side"], o.name),
                        hint="Pick the side the screws go on (front is -Y), or pass points as [u, v] pairs from 0 to 1.")
    name = a.get("name") or "%s_Fasteners" % o.name
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    fo = bpy.data.objects.new(name, me)
    for c in o.users_collection:
        c.objects.link(fo)
    core.run("shade", object=fo.name, mode="auto", angle_deg=35)
    margs = {"name": "Fastener_%s" % a["material"], "preset": a["material"], "assign_to": fo.name}
    if a.get("color"):
        margs["color"] = a["color"]
    core.HANDLERS["material_preset"](core.validate(core.TOOLS["material_preset"], margs))
    fo.parent = o
    fo.matrix_parent_inverse = o.matrix_world.inverted()
    out = {"object": fo.name, "kind": kind, "size": size if kind != "rivet" else None, "head_diameter_mm": round(d * 1000, 2),
           "visible_height_mm": round(h * 1000, 2), "count": placed, "side": a["side"]}
    if missed:
        out["missed"] = missed
        out["note"] = "%d positions found no surface facing that side (holes or edges); they were skipped." % missed
    return out


# ----------------------------------------------------------------------------------------------- clean_stack
RANK = {"ARMATURE": -2, "LATTICE": -2, "HOOK": -2, "CURVE": -2, "SIMPLE_DEFORM": -1, "BOOLEAN": 0, "SOLIDIFY": 1, "BEVEL": 2,
        "MIRROR": 3, "ARRAY": 3, "SUBSURF": 4, "MULTIRES": 4, "TRIANGULATE": 6, "WEIGHTED_NORMAL": 8}


def _rank(m, prev):
    if m.type == "NODES" and m.node_group and "smooth by angle" in m.node_group.name.lower():
        return 7
    return RANK.get(m.type, prev)


@tool("clean_stack")
def clean_stack(a):
    from .tools_audit import _dihedral, _sharp_share
    from .tools_craft import subjects
    out = []
    for o in subjects(a.get("objects")):
        if o.type != "MESH":
            continue
        row = {"object": o.name, "changes": []}
        if a["apply_scale"] and max(abs(o.scale.x - 1), abs(o.scale.y - 1), abs(o.scale.z - 1)) > 1e-4 and o.data.users == 1:
            core.run("apply_transforms", object=o.name, rotation=False, scale=True)
            row["changes"].append("applied scale")
        ang, ln = _dihedral(o.data, np.array(o.matrix_world))
        kind = a["kind"]
        if kind == "auto":
            ss, fs = _sharp_share(ang, ln) if len(ang) else (0.0, 0.0)
            kind = "hard_surface" if len(ang) and (ang > 30).any() and (ss > 0.3 or fs > 0.35) else "organic"
        row["kind"] = kind
        if kind == "hard_surface":
            bev = next((m for m in o.modifiers if m.type == "BEVEL"), None)
            if bev is None and a["bevel"]:
                dims = sorted(d for d in o.dimensions if d > 1e-6)
                width = a.get("bevel_width") or (max(0.0002, dims[0] * 0.015) if dims else 0.001)
                bev = o.modifiers.new("Bevel", "BEVEL")
                bev.limit_method = "ANGLE"
                bev.angle_limit = math.radians(a["angle_deg"])
                bev.width = width
                bev.segments = a["segments"]
                bev.use_clamp_overlap = True
                if hasattr(bev, "harden_normals"):
                    bev.harden_normals = True
                row["changes"].append("added a %d-segment bevel of %.2f mm on edges over %d degrees" % (a["segments"], width * 1000, a["angle_deg"]))
            core.run("shade", object=o.name, mode="auto", angle_deg=a["angle_deg"])
            wn = next((m for m in o.modifiers if m.type == "WEIGHTED_NORMAL"), None)
            if wn is None:
                wn = o.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
                row["changes"].append("added weighted normals")
            wn.keep_sharp = True
            wn.mode = "FACE_AREA"
            row["changes"].append("smooth by angle %d degrees" % a["angle_deg"])
        else:
            core.run("shade", object=o.name, mode="smooth")
            row["changes"].append("smooth shading")
        # reorder: a stable sort by stage, unknown modifiers staying with the one before them
        mods = list(o.modifiers)
        prev, ranks = -3, []
        for m in mods:
            r = _rank(m, prev)
            ranks.append(r)
            prev = r
        want = [m.name for _, _, m in sorted(zip(ranks, range(len(mods)), mods), key=lambda t: (t[0], t[1]))]
        if want != [m.name for m in mods]:
            for i, name in enumerate(want):
                cur = o.modifiers.find(name)
                if cur != i:
                    o.modifiers.move(cur, i)
            row["changes"].append("reordered to " + " > ".join(m.type.lower() for m in o.modifiers))
        row["stack"] = [m.type for m in o.modifiers]
        out.append(row)
    if not out:
        raise ToolError("NO_OBJECTS", "No mesh objects to clean", hint="Pass objects, or build a model first.")
    return {"objects": out}


# ----------------------------------------------------------------------------------------------- turntable
def _linear(idb):
    from .tools_anim import fcurve_sets
    for _, curves in fcurve_sets(idb):
        for fc in curves:
            for k in fc.keyframe_points:
                k.interpolation = "LINEAR"


@tool("turntable")
def turntable(a):
    from .tools_craft import subjects
    objs = [o for o in subjects(a.get("objects")) if o.type in ("MESH", "CURVE", "FONT", "SURFACE", "META", "CURVES", "EMPTY", "ARMATURE")]
    if not objs:
        raise ToolError("NO_OBJECTS", "Nothing to turn")
    sc = core.scene()
    fps = a.get("fps") or sc.render.fps
    sc.render.fps = int(fps)
    n = max(8, int(round(a["seconds"] * fps)))
    start = a["start_frame"]
    lo, hi = core.world_bbox([o for o in objs if o.type != "EMPTY"] or objs)
    base = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    name = "MF_Turntable"
    piv = bpy.data.objects.get(name)
    if piv is None:
        piv = bpy.data.objects.new(name, None)
        sc.collection.objects.link(piv)
    piv.empty_display_type = "CIRCLE"
    piv.empty_display_size = max(0.05, (hi - lo).length * 0.6)
    piv.animation_data_clear()
    piv.rotation_euler = (0, 0, 0)
    sc.frame_set(sc.frame_current)
    for ch in list(piv.children):          # a second call starts clean: release what the last one turned
        mw = ch.matrix_world.copy()
        ch.parent = None
        ch.matrix_world = mw
    core.view_layer().update()
    turned, skipped = [], []
    if a["mode"] == "object":
        piv.location = base
        core.view_layer().update()          # the pivot's world matrix must be current before anything is parented to it
        for o in objs:
            if o is piv:
                continue
            if o.parent is not None:
                if o.parent.name not in {x.name for x in objs}:
                    skipped.append(o.name)
                continue
            mw = o.matrix_world.copy()
            o.parent = piv
            o.matrix_world = mw
            turned.append(o.name)
        sign = 1 if a["direction"] == "counterclockwise" else -1
    else:
        cam = sc.camera
        if cam is None:
            raise ToolError("NO_CAMERA", "mode camera orbits the scene camera, and there is none", hint="studio_shot first, or mode=object.")
        piv.location = base
        core.view_layer().update()
        mw = cam.matrix_world.copy()
        cam.parent = piv
        cam.matrix_world = mw
        turned.append(cam.name)
        for L in [x for x in core.scene_objects() if x.type == "LIGHT" and a.get("lights_follow", True)]:
            if L.parent is None:
                mw = L.matrix_world.copy()
                L.parent = piv
                L.matrix_world = mw
                turned.append(L.name)
        sign = -1 if a["direction"] == "counterclockwise" else 1
    core.view_layer().update()
    piv.rotation_euler = (0, 0, 0)
    piv.keyframe_insert("rotation_euler", index=2, frame=start)
    piv.rotation_euler = (0, 0, sign * 2 * math.pi)
    piv.keyframe_insert("rotation_euler", index=2, frame=start + n)
    _linear(piv)
    piv.rotation_euler = (0, 0, 0)
    # the loop plays frames start .. start+n-1: frame start+n equals frame start, so it is left out
    sc.frame_start, sc.frame_end = start, start + n - 1
    sc.frame_set(start)
    out = {"pivot": piv.name, "turned": turned, "skipped": skipped, "frames": n, "frame_range": [start, start + n - 1], "fps": int(fps),
           "seconds": round(n / float(fps), 2), "interpolation": "LINEAR", "mode": a["mode"]}
    if a["preview"]:
        k = a["preview_frames"]
        tile = 240
        sheet = np.full((tile, tile * k, 4), 0.1, dtype=np.float32)
        sheet[..., 3] = 1
        tmp = os.path.join(core.out_dir(), "_tt.png")
        try:
            for i in range(k):
                f = start + int(round(i * n / k))
                sc.frame_set(f)
                core.view_layer().update()
                if sc.camera is not None:
                    cam = sc.camera
                    eye.render_to_file(tmp, cam.matrix_world.copy(), cam.data.ortho_scale, (tile, tile), "clay", "auto",
                                       perspective_lens=cam.data.lens if cam.data.type != "ORTHO" else None, clip_end=cam.data.clip_end)
                else:
                    cs = eye.camera_setup("three_quarter", objs, 1.15, False, 60.0)
                    eye.render_to_file(tmp, cs["matrix"], cs["ortho_scale"], (tile, tile), "clay", "auto", perspective_lens=cs["lens"],
                                       clip_end=cs["clip_end"])
                sheet[:, i * tile:(i + 1) * tile] = _fit(eye.read_png(tmp), tile)
                draw_text(sheet, "F%d" % f, i * tile + 6, 6, 2)
        finally:
            sc.frame_set(start)
            if os.path.exists(tmp):
                os.remove(tmp)
        path = core.out_path(a.get("filepath"), "turntable")
        eye.write_png(path, sheet)
        out["preview"] = path
        out["images"] = [path]
    out["next"] = "render_final with animation, or render the frames as an image sequence (PNG) so a crash loses nothing."
    return out


# ----------------------------------------------------------------------------------------------- breakdown_sheet
def _wire_overlay(img, parts, matrix, ortho, res_xy, objs, color=(0.08, 0.09, 0.1)):
    """Draw the visible edges of the meshes into an orthographic render made with this camera matrix."""
    rx, ry = res_xy
    R = np.array(matrix.col[0][:3])
    U = np.array(matrix.col[1][:3])
    D = np.array(matrix.col[2][:3])
    C = np.array(matrix.col[3][:3])
    half_w = ortho / 2.0 if rx >= ry else ortho / 2.0 * rx / ry
    half_h = half_w * ry / rx
    allv, allf, off, segs = [], [], 0, []
    for o, co, faces in parts:
        allv.append(co)
        allf += [tuple(int(i) + off for i in f) for f in faces]
        es = set()
        for f in faces:
            for i in range(len(f)):
                e = (int(f[i]) + off, int(f[(i + 1) % len(f)]) + off)
                es.add((min(e), max(e)))
        segs += list(es)
        off += len(co)
    if not segs:
        return 0
    V = np.concatenate(allv)
    bvh = BVHTree.FromPolygons([tuple(v) for v in V.tolist()], allf, epsilon=0.0)
    S = np.array(segs)
    if len(S) > 120000:
        S = S[np.random.default_rng(0).choice(len(S), 120000, replace=False)]
    P0, P1 = V[S[:, 0]], V[S[:, 1]]
    diag = float(np.linalg.norm(V.max(axis=0) - V.min(axis=0)))
    eps = diag * 2e-3
    drawn = 0
    Dv = Vector(D.tolist())
    for t in (0.5,):
        mid = P0 + (P1 - P0) * t
        vis = np.zeros(len(S), dtype=bool)
        for i, m in enumerate(mid.tolist()):
            hit = bvh.ray_cast(Vector(m) + Dv * eps, Dv, diag * 4)
            vis[i] = hit[0] is None
        P0v, P1v = P0[vis], P1[vis]
    def to_px(P):
        q = P - C
        return np.stack([(q @ R / half_w * 0.5 + 0.5) * rx, (0.5 - q @ U / half_h * 0.5) * ry], axis=1)
    a0, a1 = to_px(P0v), to_px(P1v)
    L = np.maximum(1, np.ceil(np.linalg.norm(a1 - a0, axis=1)).astype(int))
    for k in range(len(a0)):
        n = L[k] + 1
        ts = np.linspace(0, 1, n)
        xs = np.clip((a0[k, 0] + (a1[k, 0] - a0[k, 0]) * ts).astype(int), 0, rx - 1)
        ys = np.clip((a0[k, 1] + (a1[k, 1] - a0[k, 1]) * ts).astype(int), 0, ry - 1)
        img[ys, xs, :3] = color
        img[ys, xs, 3] = 1.0
        drawn += 1
    return drawn


def _scale_figure(width_m, height_m, model_mask, px_per_m, size):
    """The model's front outline beside a 1.75 m person (or a 10 cm ruler for small things), to the same scale."""
    img = np.full((size, size, 4), 0.12, dtype=np.float32)
    img[..., 3] = 1
    ground = int(size * 0.9)
    img[ground:ground + 2, :, :3] = 0.35
    mh, mw = model_mask.shape
    x0 = int(size * 0.08)
    y0 = ground - mh
    ys, xs = np.nonzero(model_mask)
    ok = (ys + y0 >= 0) & (xs + x0 < size)
    img[ys[ok] + y0, xs[ok] + x0, :3] = (0.78, 0.62, 0.32)
    gx = x0 + mw + int(size * 0.06)
    if height_m < 0.4 and width_m < 0.6:
        # a ruler, 10 cm, with centimetre ticks
        L = int(round(0.10 * px_per_m))
        img[ground - 6:ground, gx:min(size, gx + L), :3] = 0.85
        for c in range(11):
            x = gx + int(round(c * L / 10))
            if x < size:
                img[ground - (12 if c % 5 == 0 else 9):ground, x:x + 1, :3] = 0.85
        draw_text(img, "10 CM", gx, ground - 30, 2)
    else:
        H = 1.75 * px_per_m
        cx = gx + int(0.25 * px_per_m)
        yy, xx = np.mgrid[0:size, 0:size]
        head_r = 0.115 * px_per_m
        head_c = ground - H + head_r
        body = np.zeros((size, size), dtype=bool)
        body |= (xx - cx) ** 2 + (yy - head_c) ** 2 <= head_r ** 2
        sh = ground - H + 0.26 * px_per_m
        hip = ground - 0.92 * px_per_m
        body |= (yy >= sh) & (yy <= hip) & (np.abs(xx - cx) <= 0.21 * px_per_m - (yy - sh) * 0.06)
        body |= (yy >= hip) & (yy <= ground) & (np.abs(np.abs(xx - cx) - 0.075 * px_per_m) <= 0.06 * px_per_m)
        img[body, :3] = 0.55
        draw_text(img, "1.75 M", int(cx - 0.3 * px_per_m), int(max(4, ground - H - 22)), 2)
    return img


def _silhouettes(objs, sample, T, tmp):
    """Flat black outlines from the front, the side and three-quarter, at thumbnail size, on a light ground."""
    tile = np.full((T, T, 4), 0.86, dtype=np.float32)
    tile[..., 3] = 1
    w = T // 3
    for i, az in enumerate((0, 90, 35)):
        img, _ = render_mask(objs, sample, az, 0 if az != 35 else 15, int(w * 0.9), tmp)
        m = img[..., 3] > 0.5
        h_, w_ = m.shape
        y0 = (T - h_) // 2
        x0 = i * w + (w - w_) // 2
        sub = tile[y0:y0 + h_, x0:x0 + w_]
        sub[m, :3] = 0.03
    return tile


def _uv_layout(objs, T):
    """UV edges of every part in the 0-1 square, one colour per part."""
    tile = np.full((T, T, 4), 0.1, dtype=np.float32)
    tile[..., 3] = 1
    pad = int(T * 0.06)
    S = T - 2 * pad
    tile[pad:pad + S, pad:pad + S, :3] = 0.16
    cols = [(0.95, 0.65, 0.25), (0.35, 0.75, 0.95), (0.55, 0.9, 0.45), (0.95, 0.45, 0.6), (0.8, 0.8, 0.85), (0.7, 0.55, 0.95)]
    drawn = 0
    for k, o in enumerate(objs):
        me = o.data
        uv = me.uv_layers.active
        if uv is None or not len(me.loops):
            continue
        n = len(me.loops)
        uvs = np.empty(n * 2)
        uv.data.foreach_get("uv", uvs)
        uvs = uvs.reshape(-1, 2)
        st = np.empty(len(me.polygons), dtype=np.int64)
        me.polygons.foreach_get("loop_start", st)
        tot = np.empty(len(me.polygons), dtype=np.int64)
        me.polygons.foreach_get("loop_total", tot)
        idx = np.arange(n)
        poly_of = np.repeat(np.arange(len(st)), tot)
        nxt = idx + 1
        last = st + tot - 1
        nxt[last] = st
        A, B = uvs[idx], uvs[nxt[idx] if len(poly_of) else idx]
        if len(A) > 80000:
            sel = np.random.default_rng(1).choice(len(A), 80000, replace=False)
            A, B = A[sel], B[sel]
        steps = np.clip((np.abs(B - A).max(axis=1) * S).astype(np.int64) + 1, 1, S)
        rep = np.repeat(np.arange(len(A)), steps)
        t = (np.arange(len(rep)) - np.repeat(np.cumsum(steps) - steps, steps)) / np.repeat(steps, steps)
        P = A[rep] + (B[rep] - A[rep]) * t[:, None]
        x = (pad + np.clip(P[:, 0], -0.05, 1.05) * S).astype(np.int64)
        y = (pad + (1 - np.clip(P[:, 1], -0.05, 1.05)) * S).astype(np.int64)
        ok = (x >= 0) & (x < T) & (y >= 0) & (y < T)
        tile[y[ok], x[ok], :3] = cols[k % len(cols)]
        drawn += len(A)
    if not drawn:
        draw_text(tile, "NO UV MAPS", T // 2 - 60, T // 2 - 8, 2)
    return tile


@tool("breakdown_sheet")
def breakdown_sheet(a):
    from .tools_craft import subjects
    objs = [o for o in subjects(a.get("objects")) if o.type == "MESH" and o.visible_get()]
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to present")
    dg = bpy.context.evaluated_depsgraph_get()
    parts = _gather(objs, dg)
    V = np.concatenate([p[1] for p in parts])
    lo, hi = V.min(axis=0), V.max(axis=0)
    dims = hi - lo
    T = a["tile"]
    tmp = os.path.join(core.out_dir(), "_bd.png")
    tiles = {}
    sample = V[:: max(1, len(V) // 20000)]
    try:
        sc = core.scene()
        cam = sc.camera
        if cam is not None:
            eye.render_to_file(tmp, cam.matrix_world.copy(), cam.data.ortho_scale, (T, int(T * sc.render.resolution_y / max(1, sc.render.resolution_x))),
                               "shaded", "auto", perspective_lens=cam.data.lens if cam.data.type != "ORTHO" else None, clip_end=cam.data.clip_end)
        else:
            cs = eye.camera_setup("three_quarter", objs, 1.15, False, 70.0)
            eye.render_to_file(tmp, cs["matrix"], cs["ortho_scale"], (T, T), "shaded", "auto", perspective_lens=cs["lens"], clip_end=cs["clip_end"])
        tiles["beauty"] = eye.read_png(tmp)
        big = T * 2
        clay, m = render_mask(objs, sample, a["azimuth_deg"], 22, big, tmp, mode="clay")
        tiles["clay"] = clay.copy()
        wire = clay.copy()
        R, U, D = _view_dir(a["azimuth_deg"], 22)
        P = np.asarray(sample)
        ortho = max(np.ptp(P @ np.array(R)), np.ptp(P @ np.array(U))) * 1.08
        edges = _wire_overlay(wire, parts, m, ortho, (wire.shape[1], wire.shape[0]), objs)
        tiles["wireframe"] = wire
        flats, _ = render_mask(objs, sample, 0, 0, T, tmp, mode="albedo")
        tiles["colour flats"] = flats
        # detail: the busiest quarter of the wireframe, cropped from the large clay render
        dens = (np.abs(wire[..., :3] - clay[..., :3]).sum(axis=2) > 0.2).astype(np.float32)
        h, w = dens.shape
        k = 4
        cells = dens[:h // k * k, :w // k * k].reshape(k, h // k, k, w // k).sum(axis=(1, 3))
        iy, ix = np.unravel_index(int(np.argmax(cells)), cells.shape)
        ch, cw = h // 2, w // 2
        cy0 = int(np.clip((iy + 0.5) * h / k - ch / 2, 0, h - ch))
        cx0 = int(np.clip((ix + 0.5) * w / k - cw / 2, 0, w - cw))
        tiles["detail"] = clay[cy0:cy0 + ch, cx0:cx0 + cw]
        # scale reference: front outline at a common scale with a person or a ruler
        small = dims[2] < 0.4 and dims[0] < 0.6
        span_h = max(dims[2], 0.12 if small else 1.85) * 1.15
        span_w = (dims[0] + (0.14 if small else 0.7)) * 1.25
        ppm = min(T / span_w, T * 0.85 / span_h)
        fr, _ = render_mask(objs, sample, 0, 0, max(16, int(max(dims[0], dims[2]) * ppm / 1.0)), tmp, margin=1.0)
        tiles["scale"] = _scale_figure(float(dims[0]), float(dims[2]), fr[..., 3] > 0.5, ppm, T)
        tiles["silhouette"] = _silhouettes(objs, sample, T, tmp)
        tiles["uv layout"] = _uv_layout(objs, T)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    order = ["beauty", "clay", "wireframe", "silhouette", "colour flats", "uv layout", "detail", "scale"]
    cap = 64
    sheet = np.full((2 * T + cap, 4 * T, 4), 0.07, dtype=np.float32)
    sheet[..., 3] = 1
    for i, key in enumerate(order):
        r, c = divmod(i, 4)
        tile = tiles.get(key) if key in ("silhouette", "uv layout") else _fit(tiles.get(key), T, 0.1 if key != "scale" else 0.12)
        sheet[r * T:(r + 1) * T, c * T:(c + 1) * T] = tile
        draw_text(sheet, key, c * T + 8, r * T + 8, 2)
        sheet[r * T:(r + 1) * T, c * T:c * T + 1, :3] = 0.2
    tris = verts = 0
    mats = set()
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        try:
            tris += sum(len(p.vertices) - 2 for p in me.polygons)
            verts += len(me.vertices)
        finally:
            ev.to_mesh_clear()
        mats |= {s.material.name for s in o.material_slots if s.material}
    imgs = {img.name: img.size[:] for o in objs for s in o.material_slots if s.material and s.material.use_nodes
            for n in s.material.node_tree.nodes if n.type == "TEX_IMAGE" and n.image for img in [n.image]}
    unit = "CM" if max(dims) < 1.0 else "M"
    f = 100.0 if unit == "CM" else 1.0
    biggest = max(objs, key=lambda o: o.dimensions.x * o.dimensions.y * max(o.dimensions.z, 1e-4))
    cols = [c.name for c in biggest.users_collection if c.name not in ("Collection", "Scene Collection") and not c.name.startswith("MF_")]
    title = a.get("title") or (cols[0] if cols else biggest.name)
    line1 = "%s   %s TRIS   %s VERTS   %d OBJECTS   %d MATERIALS" % (title, f"{tris:,}", f"{verts:,}", len(objs), len(mats))
    line2 = "SIZE %.1f X %.1f X %.1f %s" % (dims[0] * f, dims[1] * f, dims[2] * f, unit) + (
        "   %d TEXTURES UP TO %dPX" % (len(imgs), max(max(s) for s in imgs.values())) if imgs else "   PROCEDURAL MATERIALS")
    draw_text(sheet, line1, 10, 2 * T + 10, 2)
    draw_text(sheet, line2, 10, 2 * T + 36, 2, color=(0.7, 0.7, 0.72))
    path = core.out_path(a.get("filepath"), "breakdown")
    eye.write_png(path, sheet)
    return {"filepath": path, "images": [path], "tiles": order, "triangles": tris, "vertices": verts, "objects": len(objs),
            "materials": sorted(mats), "dimensions": [rnd(x, 4) for x in dims.tolist()], "wire_edges_drawn": edges,
            "beauty_from": "scene camera" if core.scene().camera else "a three-quarter view (no scene camera: studio_shot first for the real beauty shot)"}


# ----------------------------------------------------------------------------------------------- lookdev
def _tmp_mat(name, color, rough, metal):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (color, color, color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    m.diffuse_color = (color, color, color, 1)
    return m


def _tmp_world(name, color, strength):
    w = bpy.data.worlds.new(name)
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (color[0], color[1], color[2], 1)
    bg.inputs[1].default_value = strength
    w.color = color
    return w


@tool("lookdev")
def lookdev(a):
    from .tools_craft import subjects
    from .tools_scene import _new_light
    objs = [o for o in subjects(a.get("objects")) if o.type == "MESH" and o.visible_get()]
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to light")
    lo, hi = core.world_bbox(objs)
    centre = (lo + hi) / 2
    size = max(0.02, (hi - lo).length)
    made = []
    res = a["resolution"]
    try:
        balls = []
        if a["balls"]:
            r = size * 0.09
            for i, (nm, col, rough, met) in enumerate((("grey", 0.18, 0.5, 0.0), ("chrome", 0.95, 0.03, 1.0))):
                me = bpy.data.meshes.new("mf_tmp_ball")
                bm = bmesh.new()
                bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=r)
                for f in bm.faces:
                    f.smooth = True
                bm.to_mesh(me)
                bm.free()
                ob = bpy.data.objects.new("mf_tmp_ball_" + nm, me)
                ob.location = (hi.x + r * 1.6, lo.y + r * (1.2 + 2.6 * i), lo.z + r)
                mat = _tmp_mat("mf_tmp_%s" % nm, col, rough, met)
                me.materials.append(mat)
                made += [ob, me, mat]
                balls.append(ob)
        pool = objs + balls
        cs = eye.camera_setup("three_quarter", pool, 1.12, False, 70.0)
        d_cam = Vector(cs["matrix"].col[2][:3])
        right = Vector(cs["matrix"].col[0][:3])
        dist = size * 2.2

        def area(name, offset, power, sz):
            L = _new_light(name, "AREA", centre + offset * dist, centre, power * dist * dist, (1, 1, 1), sz)
            for c in list(L.users_collection):     # it only exists in the throwaway render scene
                c.objects.unlink(L)
            made.extend([L, L.data])
            return L
        setups = []
        k = 10.0       # about 3 W/m2 at the subject from the key: bright, not blown
        studio = [area("mf_tmp_key", (d_cam - right * 0.9 + Vector((0, 0, 0.9))).normalized(), k, size * 1.2),
                  area("mf_tmp_fill", (d_cam + right * 1.1 + Vector((0, 0, 0.2))).normalized(), k / 3.0, size * 2.0),
                  area("mf_tmp_rim", (-d_cam + right * 0.4 + Vector((0, 0, 0.8))).normalized(), k * 0.9, size * 0.8)]
        w1 = _tmp_world("mf_tmp_w_studio", (0.18, 0.18, 0.19), 1.0)
        setups.append(("studio", studio, w1))
        w2 = _tmp_world("mf_tmp_w_overcast", (0.85, 0.88, 0.95), 1.0)
        setups.append(("overcast", [], w2))
        sd = bpy.data.lights.new("mf_tmp_sun", "SUN")
        sd.energy = 4.0
        sd.angle = math.radians(1.0)
        sun = bpy.data.objects.new("mf_tmp_sun", sd)
        sdir = (d_cam - right * 1.2 + Vector((0, 0, 1.0))).normalized()
        sun.rotation_euler = (-sdir).to_track_quat("-Z", "Y").to_euler()
        w3 = _tmp_world("mf_tmp_w_sun", (0.30, 0.42, 0.65), 0.5)
        made += [sun, sd, w1, w2, w3]
        setups.append(("sun", [sun], w3))
        tiles, rows = [], []
        tmp = os.path.join(core.out_dir(), "_lookdev.png")
        for label, lights, world in setups:
            eye.render_to_file(tmp, cs["matrix"], cs["ortho_scale"], (res, res), "shaded", a["engine"], pool, True,
                               perspective_lens=cs["lens"], clip_end=cs["clip_end"], extra_objects=lights, world_override=world,
                               scene_lights=False)
            img = eye.read_png(tmp)
            # the subject's pixels: a silhouette of the model alone from the same camera
            eye.render_to_file(tmp, cs["matrix"], cs["ortho_scale"], (res, res), "silhouette", "auto", objs, True,
                               perspective_lens=cs["lens"], clip_end=cs["clip_end"])
            mask = eye.read_png(tmp)[..., 3] > 0.5
            px = img[..., :3][mask]
            lum = px @ np.array([0.2126, 0.7152, 0.0722]) if len(px) else np.zeros(1)
            row = {"light": label, "subject_median": round(float(np.median(lum)), 3), "clipped": round(float((px.max(axis=1) > 0.985).mean()) if len(px) else 0, 4),
                   "crushed": round(float((lum < 0.02).mean()), 4), "contrast_p90_p10": round(float(np.percentile(lum, 90) / max(1e-3, np.percentile(lum, 10))), 2)}
            rows.append(row)
            tiles.append((label, img))
        if os.path.exists(tmp):
            os.remove(tmp)
    finally:
        for idb in made:
            try:
                eye._remove_id(idb)
            except Exception:  # noqa: BLE001
                pass
    sheet = np.full((res, res * len(tiles), 4), 0.1, dtype=np.float32)
    sheet[..., 3] = 1
    for i, (label, img) in enumerate(tiles):
        sheet[:, i * res:(i + 1) * res] = _fit(img, res)
        draw_text(sheet, label, i * res + 8, 8, 2)
    path = core.out_path(a.get("filepath"), "lookdev")
    eye.write_png(path, sheet)
    issues = []
    for r in rows:
        if r["clipped"] > 0.05:         # small glints on chrome and glass are allowed to clip
            issues.append({"severity": "medium", "problem": "%d%% of the model blows out to white under %s light" % (round(100 * r["clipped"]), r["light"]),
                           "fix": "Lower the brightest base colours (no dielectric above about sRGB 240) or raise their roughness; check material_audit."})
        if r["crushed"] > 0.08:
            issues.append({"severity": "medium", "problem": "%d%% of the model goes black under %s light" % (round(100 * r["crushed"]), r["light"]),
                           "fix": "Raise the darkest base colours (dielectrics stay above about sRGB 30-50; charcoal is the darkest real material)."})
        if r["contrast_p90_p10"] < 1.6 and r["light"] != "overcast":
            issues.append({"severity": "low", "problem": "the model looks flat under %s light (bright to dark %.1f:1)" % (r["light"], r["contrast_p90_p10"]),
                           "fix": "Shape and value differences carry form: more contrast between parts, or check that normals and bevels catch light."})
    meds = [r["subject_median"] for r in rows]
    return {"filepath": path, "images": [path], "lights": rows, "issues": issues, "passed": not any(i["severity"] != "low" for i in issues),
            "consistency": round(min(meds) / max(1e-3, max(meds)), 2),
            "note": "The grey ball is 18% grey and the chrome ball shows the light; a good material reads right in all three."}


# ----------------------------------------------------------------------------------------------- lod_generate
@tool("lod_generate")
def lod_generate(a):
    from .tools_craft import subjects
    objs = [o for o in subjects(a.get("objects")) if o.type == "MESH"]
    if not objs:
        raise ToolError("NO_OBJECTS", "No mesh to reduce")
    ratios = a["ratios"]
    if not ratios or any(r <= 0 or r >= 1 for r in ratios):
        raise ToolError("BAD_ARGUMENT", "ratios must be between 0 and 1, e.g. [0.5, 0.25, 0.1]")
    dg = bpy.context.evaluated_depsgraph_get()
    col_name = a.get("collection") or "LODs"
    col = bpy.data.collections.get(col_name) or bpy.data.collections.new(col_name)
    if col.name not in core.scene().collection.children:
        core.scene().collection.children.link(col)
    rows = []
    for o in objs:
        ev = o.evaluated_get(dg)
        base = bpy.data.meshes.new_from_object(ev)
        base_tris = sum(len(p.vertices) - 2 for p in base.polygons)
        co0 = np.array([v.co[:] for v in base.vertices])
        bvh0 = BVHTree.FromPolygons([tuple(v) for v in co0.tolist()], [tuple(p.vertices) for p in base.polygons], epsilon=0.0)
        diag = float(np.linalg.norm(co0.max(axis=0) - co0.min(axis=0))) if len(co0) else 1.0
        stem = o.name[:-5] if o.name.endswith("_LOD0") else o.name
        lods = [{"lod": 0, "object": o.name, "triangles": base_tris}]
        for i, r in enumerate(ratios, start=1):
            name = "%s_LOD%d" % (stem, i)
            old = bpy.data.objects.get(name)
            if old is not None:
                bpy.data.objects.remove(old, do_unlink=True)
            me = base.copy()
            me.name = name
            lo_obj = bpy.data.objects.new(name, me)
            col.objects.link(lo_obj)
            lo_obj.matrix_world = o.matrix_world.copy()
            mod = lo_obj.modifiers.new("Decimate", "DECIMATE")
            mod.decimate_type = "COLLAPSE"
            mod.ratio = r
            mod.use_collapse_triangulate = True
            if hasattr(mod, "use_symmetry"):
                mod.use_symmetry = False
            dg.update()
            ev2 = lo_obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
            me2 = bpy.data.meshes.new_from_object(ev2)
            lo_obj.modifiers.remove(mod)
            lo_obj.data = me2
            bpy.data.meshes.remove(me)
            me2.name = name
            tris = sum(len(p.vertices) - 2 for p in me2.polygons)
            co = np.array([v.co[:] for v in me2.vertices]) if len(me2.vertices) else np.zeros((0, 3))
            err = 0.0
            if len(co):
                ds = [bvh0.find_nearest(Vector(p))[3] for p in co[:: max(1, len(co) // 3000)].tolist()]
                err = float(np.percentile(ds, 95)) / max(1e-9, diag)
            lo_obj.hide_render = True
            lo_obj.hide_set(a["hide"])
            lods.append({"lod": i, "object": name, "ratio": r, "triangles": tris, "surface_error_share": round(err, 5)})
        bpy.data.meshes.remove(base)
        rows.append({"object": o.name, "lods": lods})
    worst = max((l["surface_error_share"] for r in rows for l in r["lods"][1:]), default=0)
    out = {"objects": rows, "collection": col.name, "worst_surface_error_share": worst,
           "note": "LOD copies keep the materials and sit hidden in their own collection, excluded from renders. Engines switch about at 50%, 25% and 10% of the screen."}
    if worst > 0.01:
        out["warning"] = "The lightest LOD moves the surface by %.1f%% of the size: check its outline (render_view) or use a higher ratio." % (100 * worst)
    return out


# ----------------------------------------------------------------------------------------------- collision_generate
@tool("collision_generate")
def collision_generate(a):
    from .tools_craft import subjects
    from .tools_analysis import _islands
    objs = [o for o in subjects(a.get("objects")) if o.type == "MESH" and not o.name.startswith(("UCX_", "UBX_"))]
    if not objs:
        raise ToolError("NO_OBJECTS", "No mesh to make collision for")
    dg = bpy.context.evaluated_depsgraph_get()
    made = []
    for o in objs:
        got = _gather([o], dg)
        if not got:
            continue
        co, faces = got[0][1], got[0][2]
        groups = [np.arange(len(co))]
        if a["shape"] == "per_part":
            isl = np.array(_islands(len(co), faces))
            groups = []
            for r in np.unique(isl)[:a["max_hulls"]]:
                vid = np.unique(np.concatenate([np.array(faces[i]) for i in np.nonzero(isl == r)[0]]))
                if len(vid) >= 4:
                    groups.append(vid)
        for gi, vid in enumerate(groups):
            pts = co[vid]
            name = "UCX_%s_%02d" % (o.name, gi)
            old = bpy.data.objects.get(name)
            if old is not None:
                bpy.data.objects.remove(old, do_unlink=True)
            bm = bmesh.new()
            if a["shape"] == "box":
                lo, hi = pts.min(axis=0), pts.max(axis=0)
                bmesh.ops.create_cube(bm, size=1.0)
                for v in bm.verts:
                    v.co = Vector([(lo[i] + hi[i]) / 2 + v.co[i] * (hi[i] - lo[i]) for i in range(3)])
            else:
                if len(pts) > 4000:
                    pts = pts[np.random.default_rng(0).choice(len(pts), 4000, replace=False)]
                vs = [bm.verts.new(tuple(p)) for p in pts.tolist()]
                bmesh.ops.convex_hull(bm, input=vs)
                loose = [v for v in bm.verts if not v.link_faces]
                bmesh.ops.delete(bm, geom=loose, context="VERTS")
                # engines cap hull vertices (Unreal and Unity: 255); simplify big hulls
                if len(bm.verts) > a["max_vertices"]:
                    ratio = a["max_vertices"] / float(len(bm.verts))
                    me_t = bpy.data.meshes.new("mf_tmp_hull")
                    bm.to_mesh(me_t)
                    bm.free()
                    tmp_o = bpy.data.objects.new("mf_tmp_hull", me_t)
                    core.scene().collection.objects.link(tmp_o)
                    md = tmp_o.modifiers.new("d", "DECIMATE")
                    md.ratio = max(0.01, ratio)
                    ev = tmp_o.evaluated_get(bpy.context.evaluated_depsgraph_get())
                    me_d = bpy.data.meshes.new_from_object(ev)
                    bpy.data.objects.remove(tmp_o, do_unlink=True)
                    bpy.data.meshes.remove(me_t)
                    bm = bmesh.new()
                    bm.from_mesh(me_d)
                    bpy.data.meshes.remove(me_d)
                    hv = [v.co.copy() for v in bm.verts]
                    bm.free()
                    bm = bmesh.new()
                    vs = [bm.verts.new(p) for p in hv]
                    bmesh.ops.convex_hull(bm, input=vs)
                    loose = [v for v in bm.verts if not v.link_faces]
                    bmesh.ops.delete(bm, geom=loose, context="VERTS")
            me = bpy.data.meshes.new(name)
            bm.to_mesh(me)
            bm.free()
            # world-space points: the hull object sits at the world origin, parented without moving
            ho = bpy.data.objects.new(name, me)
            for c in o.users_collection:
                c.objects.link(ho)
            ho.display_type = "WIRE"
            ho.hide_render = True
            ho.parent = o
            ho.matrix_parent_inverse = o.matrix_world.inverted()
            made.append({"object": name, "for": o.name, "vertices": len(me.vertices), "faces": len(me.polygons)})
    if not made:
        raise ToolError("NO_FACES", "Nothing with faces to wrap")
    return {"hulls": made, "count": len(made),
            "note": "UCX_ hulls are read as collision by Unreal (FBX) and by most importers; they render as wire and are hidden from renders. "
                    "Export them with the model (export_model) in the same file."}
