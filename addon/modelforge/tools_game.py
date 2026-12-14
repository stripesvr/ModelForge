"""Game-asset pipeline checks and hand-off, after how studios ship assets to Unreal and Unity.

uv_check      the UV validation a technical artist runs before a bake: overlap, islands outside 0-1 or across a UDIM
              border, collapsed UV faces, stretch inside islands, texel density that differs between islands, island
              padding at the final resolution, gutters left empty on baked textures, and the lightmap channel
socket_add    a named attachment point (SOCKET_ empty) that Unreal reads as a static-mesh socket and other engines
              import as a child node
asset_card    the short readme a finished asset ships with: what it is, budgets and actuals, LODs, collision,
              sockets, textures and their memory, the rig, and what is still open

engine_checks is called from delivery_check when an engine is named: collision hulls and their limits, the render
mesh used as collision, LOD chains, naming prefixes, sockets, the normal-map green channel and texture memory.
"""

import math
import os
import re
import time

import bpy
import numpy as np
from mathutils import Vector

from . import core
from .core import ToolError, rnd, tool
from .tools_audit import _finish, _issues, _meshes

COLLISION_PREFIX = ("UCX_", "UBX_", "USP_", "UCP_")
LOD_RE = re.compile(r"^(.*)_LOD(\d+)$")
# RizomUV's standard padding (px between islands) per texture size; margin to the tile edge is half of it
PADDING = {256: 2, 512: 4, 1024: 8, 2048: 16, 4096: 32, 8192: 64}


def padding_for(res):
    keys = sorted(PADDING)
    best = keys[0]
    for k in keys:
        if res >= k:
            best = k
    return max(2, int(round(PADDING[best] * res / best)))


# ----------------------------------------------------------------------------------------------- uv islands
def _uv_islands(o, layer=None):
    """(island id per polygon, signed UV area per polygon, world area per polygon, uv per loop, loop starts, totals)."""
    me = o.data
    uvl = layer or me.uv_layers.active
    n = len(me.loops)
    uv = np.empty(n * 2)
    uvl.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    lv = np.empty(n, dtype=np.int64)
    me.loops.foreach_get("vertex_index", lv)
    np_ = len(me.polygons)
    st = np.empty(np_, dtype=np.int64)
    tot = np.empty(np_, dtype=np.int64)
    me.polygons.foreach_get("loop_start", st)
    me.polygons.foreach_get("loop_total", tot)
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    M = np.array(o.matrix_world)
    co = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    # signed UV area and world area per polygon (fan from the first corner)
    uva = np.zeros(np_)
    wa = np.zeros(np_)
    for i in range(np_):
        s, t = st[i], tot[i]
        u = uv[s:s + t]
        uva[i] = 0.5 * float(np.dot(u[:, 0], np.roll(u[:, 1], -1)) - np.dot(np.roll(u[:, 0], -1), u[:, 1]))
        p = co[lv[s:s + t]]
        acc = np.zeros(3)
        for k in range(1, t - 1):
            acc += np.cross(p[k] - p[0], p[k + 1] - p[0])
        wa[i] = 0.5 * float(np.linalg.norm(acc))
    # union faces that share an edge whose UVs match at both ends
    parent = list(range(np_))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    edges = {}
    q = np.round(uv * 1e5).astype(np.int64)
    for i in range(np_):
        s, t = st[i], tot[i]
        for k in range(t):
            a_, b_ = s + k, s + (k + 1) % t
            va, vb = lv[a_], lv[b_]
            key = (va, vb) if va < vb else (vb, va)
            uvk = (tuple(q[a_]), tuple(q[b_])) if va < vb else (tuple(q[b_]), tuple(q[a_]))
            prev = edges.get(key)
            if prev is None:
                edges[key] = (i, uvk)
            elif prev[1] == uvk:
                ra, rb = find(prev[0]), find(i)
                if ra != rb:
                    parent[ra] = rb
    roots = np.array([find(i) for i in range(np_)])
    _, isl = np.unique(roots, return_inverse=True)
    return isl, uva, wa, uv, st, tot


def _rasterise(o, res, layer_index=None):
    """texel_map of o at res for the given UV layer (restores the active layer)."""
    from .tools_texture import texel_map
    me = o.data
    keep = me.uv_layers.active_index
    try:
        if layer_index is not None:
            me.uv_layers.active_index = layer_index
        return texel_map(o, res, res)
    finally:
        me.uv_layers.active_index = keep


def _min_gap(label, need):
    """Smallest distance in pixels (up to need) at which two different islands meet, and how many pixels do."""
    h, w = label.shape
    for k in range(1, need + 1):
        bad = 0
        for dy, dx in ((0, k), (k, 0), (k, k), (k, -k)):
            if dx >= 0:
                a_, b_ = label[:h - dy, :w - dx], label[dy:, dx:]
            else:
                a_, b_ = label[:h - dy, -dx:], label[dy:, :w + dx]
            bad += int(((a_ >= 0) & (b_ >= 0) & (a_ != b_)).sum())
        if bad:
            return k, bad
    return None, 0


def _dilate(mask, r):
    out = mask.copy()
    for _ in range(r):
        m = out.copy()
        m[1:] |= out[:-1]
        m[:-1] |= out[1:]
        m[:, 1:] |= out[:, :-1]
        m[:, :-1] |= out[:, 1:]
        out = m
    return out


def _object_images(o):
    seen = []
    for slot in o.material_slots:
        mat = slot.material
        if mat and mat.use_nodes and mat.node_tree:
            for n in mat.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image is not None and n.image not in seen and n.image.size[0] > 0:
                    seen.append(n.image)
    return seen


def _gutter_empty(o, img, work):
    """Share of the texels just outside the UV islands whose colour jumps away from the island edge (no dilation)."""
    from .tools_texture import read
    w, h = img.size
    W = min(work, w)
    tm = _rasterise(o, W)
    valid = tm["valid"]
    ring = _dilate(valid, 2) & ~valid
    if ring.sum() < 20:
        return None
    arr = read(img)
    ys = (np.arange(W) * h // W).astype(int)
    xs = (np.arange(W) * w // W).astype(int)
    px = arr[ys][:, xs, :3]
    # the colour of the nearest inside texel, one step at a time
    near = np.zeros_like(px)
    got = np.zeros(valid.shape, bool)
    cur_val, cur_px = valid.copy(), px.copy()
    for _ in range(3):
        for sh in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            v2 = np.roll(cur_val, sh, axis=(0, 1))
            p2 = np.roll(cur_px, sh, axis=(0, 1))
            take = ring & v2 & ~got
            near[take] = p2[take]
            got |= take
    use = ring & got
    if use.sum() < 20:
        return None
    diff = np.abs(px[use] - near[use]).max(axis=1)
    return float((diff > 0.2).mean())


@tool("uv_check")
def uv_check(a):
    objs = [o for o in _meshes(a.get("objects")) if not o.name.startswith(COLLISION_PREFIX) and not LOD_RE.match(o.name)]
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    issues, add = _issues()
    rows = []
    for o in objs:
        # judge at the size the texture really has: the largest image on the object, else auto_uv's default 1024
        imgs = _object_images(o)
        res = a.get("resolution") or (max(max(i.size) for i in imgs) if imgs else 1024)
        need = a.get("padding_px") or padding_for(res)
        work = min(res, 1024)
        need_w = max(1, int(math.ceil(need * work / res)))
        me = o.data
        if not me.uv_layers:
            add("high", "%s has no UV map" % o.name, [o.name], "auto_uv objects=[%s] (or uv_unwrap)." % o.name,
                "Without UVs nothing can be baked or textured.")
            rows.append({"object": o.name, "uv_maps": 0})
            continue
        if not len(me.polygons):
            continue
        isl, uva, wa, uv, st, tot = _uv_islands(o)
        nis = int(isl.max()) + 1
        row = {"object": o.name, "uv_maps": len(me.uv_layers), "islands": nis, "faces": len(me.polygons), "resolution": res, "padding_px": need}
        real = wa > 1e-12
        # density per island and stretch inside islands
        ia_uv = np.bincount(isl, weights=np.abs(uva), minlength=nis)
        ia_w = np.bincount(isl, weights=wa, minlength=nis)
        ok_i = (ia_w > 1e-12) & (ia_uv > 1e-14)
        dens_i = np.zeros(nis)
        dens_i[ok_i] = np.sqrt(ia_uv[ok_i] / ia_w[ok_i]) * res
        # collapsed UV faces: real surface squeezed to (almost) nothing compared with the rest of its island
        expected = wa * (dens_i[isl] / res) ** 2
        flat_uv = int((real & (np.abs(uva) < 0.01 * expected)).sum() + (real & ~ok_i[isl]).sum())
        row["collapsed_uv_faces"] = flat_uv
        if flat_uv:
            add("medium", "%s: %d faces have no area in UV space" % (o.name, flat_uv), [o.name],
                "Unwrap again (uv_unwrap or auto_uv); collapsed faces usually come from a projection along the face.",
                "A face with no UV area samples one texel: the bake smears and the texture shows a streak.")
        fd = np.zeros(len(uva))
        okf = real & (np.abs(uva) > 1e-16)
        fd[okf] = np.sqrt(np.abs(uva[okf]) / wa[okf]) * res
        rel = np.ones(len(uva))
        rel[okf] = fd[okf] / np.maximum(dens_i[isl[okf]], 1e-9)
        stretched = float(wa[okf & ((rel < 0.8) | (rel > 1.25))].sum() / max(1e-12, wa[real].sum()))
        row["stretched_share"] = round(stretched, 3)
        if stretched > 0.1:
            add("medium" if stretched > 0.3 else "low", "%s: %.0f%% of the surface is stretched or squashed more than 20%% inside its UV island" % (o.name, 100 * stretched),
                [o.name], "Add seams where the surface curves most and unwrap again; check with a checker texture.",
                "Stretched UVs stretch the texture and the baked detail with it; studio practice keeps edge-length error within 10-20%.")
        if ok_i.sum() >= 2:
            w_i = ia_w[ok_i]
            d_i = dens_i[ok_i]
            order = np.argsort(d_i)
            cum = np.cumsum(w_i[order]) / w_i.sum()
            med = float(d_i[order][np.searchsorted(cum, 0.5)])
            off = float(w_i[(d_i < med * 0.8) | (d_i > med * 1.25)].sum() / w_i.sum())
            far = float(w_i[(d_i < med * 0.5) | (d_i > med * 2.0)].sum() / w_i.sum())
            row["texel_density_px_per_m"] = round(med, 1)
            row["off_density_share"] = round(off, 3)
            if far > 0.1:
                add("medium", "%s: islands covering %.0f%% of the surface have half or double the texel density of the rest" % (o.name, 100 * far),
                    [o.name], "Average the island scale (auto_uv texel_density=..., or scale the islands to one density) and pack again.",
                    "Mixed texel density shows as sharp and blurry patches side by side; it is the failure that most often passes review and reaches the game.")
            elif off > 0.15:
                add("low", "%s: islands covering %.0f%% of the surface are more than 20%% off the median texel density" % (o.name, 100 * off),
                    [o.name], "Average the island scale before packing.", "Even density keeps detail the same size everywhere.")
        # islands outside 0-1 and islands that cross a tile border
        cross, outside = 0, 0
        for i in range(nis):
            fs = np.nonzero(isl == i)[0]
            if not len(fs):
                continue
            idx = np.concatenate([np.arange(st[f], st[f] + tot[f]) for f in fs])
            u = uv[idx]
            lo, hi = u.min(axis=0), u.max(axis=0)
            if (lo < -1e-4).any() or (hi > 1.0001).any():
                outside += 1
            if (np.floor(lo + 1e-4) != np.floor(hi - 1e-4)).any():
                cross += 1
        row["islands_outside_0_1"] = outside
        if cross:
            add("medium", "%s: %d UV islands cross a tile border" % (o.name, cross), [o.name],
                "Move each island fully inside the 0-1 square (or inside one UDIM tile).",
                "An island across a border samples two tiles: a hard seam, and UDIM bakes cut it in half.")
        elif outside and not a["tiling"]:
            add("low", "%s: %d UV islands lie outside the 0-1 square" % (o.name, outside), [o.name],
                "Pack into 0-1, unless this is a UDIM layout or a tiling material (then pass tiling=true).",
                "A unique bake only covers the 0-1 square; islands outside it get no texture.")
        # fragmentation
        if nis > 30 and nis > 0.25 * len(me.polygons):
            add("low", "%s is cut into %d UV islands for %d faces" % (o.name, nis, len(me.polygons)), [o.name],
                "Fewer, longer seams: join islands along edges that do not need a cut, then unwrap again.",
                "Many tiny islands waste space on padding, bleed at distance and are slow to paint; three straight strips beat thirty fragments.")
        # raster checks: overlap, coverage and padding
        try:
            tm = _rasterise(o, work)
        except ToolError:
            tm = None
        if tm is not None:
            valid = int(tm["valid"].sum())
            overlap = float((tm["cover"] > 1).sum()) / max(1, valid)
            cov = valid / float(work * work)
            row["overlap_share"] = round(overlap, 4)
            row["coverage"] = round(cov, 3)
            if overlap > 0.005 and not a["allow_overlap"]:
                add("medium", "%s: %.1f%% of the UV area overlaps" % (o.name, 100 * overlap), [o.name],
                    "Pack again without overlap; if mirrored halves share texture on purpose, pass allow_overlap=true.",
                    "Overlapping islands bake into each other and share every painted mark.")
            if cov < 0.45 and not outside:
                add("low", "%s uses %.0f%% of the texture" % (o.name, 100 * cov), [o.name],
                    "Pack the islands larger (keep the padding); a layout filled evenly to about 70-80%% is normal.",
                    "Empty texture is memory spent on nothing, and lowers the texel density.")
            lab = np.where(tm["valid"], isl[np.maximum(tm["face"], 0)], -1)
            gap, n_bad = _min_gap(lab, need_w)
            if gap is not None:
                gap_px = gap * res / work
                row["closest_islands_px"] = round(gap_px, 1)
                add("medium" if gap_px < need / 2 else "low",
                    "%s: UV islands come within %.0f px of each other at %d px (want %d)" % (o.name, gap_px, res, need), [o.name],
                    "Pack again with a margin of %d px at %d (auto_uv margin_px=%d)." % (need, res, need),
                    "Mipmaps and filtering sample past an island's edge; without padding the neighbour's colour bleeds in at distance.")
        # baked textures: is the gutter dilated?
        if a["check_textures"] and tm is not None:
            for img in _object_images(o):
                try:
                    empty = _gutter_empty(o, img, work)
                except Exception:  # noqa: BLE001
                    empty = None
                if empty is not None and empty > 0.5:
                    row.setdefault("undilated_textures", []).append(img.name)
            if row.get("undilated_textures"):
                add("medium", "%s: the gutter around the UV islands is empty in %s" % (o.name, ", ".join(row["undilated_textures"][:3])), [o.name],
                    "Bake or export with padding (texture_bake margin, pbr_export dilation): fill the gutter with the island's edge colour.",
                    "Empty gutter pixels are pulled into the mipmaps: seams appear as the camera walks away.")
        # mirrored islands
        flipped = int(sum(1 for i in range(nis) if np.sum(uva[isl == i]) < 0))
        row["mirrored_islands"] = flipped
        # lightmap channel
        if len(me.uv_layers) > 1:
            li = 1 if me.uv_layers.active_index == 0 else 0
            try:
                tl = _rasterise(o, min(512, work), li)
                lv = int(tl["valid"].sum())
                lo_ = float((tl["cover"] > 1).sum()) / max(1, lv)
                uvs = tl["uv"]
                oob = bool(((uvs < -1e-4) | (uvs > 1.0001)).any())
                row["lightmap"] = {"uv_map": me.uv_layers[li].name, "overlap_share": round(lo_, 4), "outside_0_1": oob}
                if lo_ > 0.002 or oob:
                    add("medium", "%s: the second UV map (%s) %s" % (o.name, me.uv_layers[li].name,
                                                                     "overlaps" if lo_ > 0.002 else "leaves the 0-1 square"), [o.name],
                        "Lightmap UVs must be unique and inside 0-1: unwrap that channel with Lightmap Pack, or let the engine generate it.",
                        "Two surfaces sharing lightmap space receive the same light and shadow.")
            except ToolError:
                pass
        rows.append(row)
    return _finish(issues, objects=rows)


# ----------------------------------------------------------------------------------------------- sockets
AT = ("center", "top", "bottom", "front", "back", "left", "right")


@tool("socket_add")
def socket_add(a):
    o = core.get_obj(a["object"])
    name = re.sub(r"[^A-Za-z0-9_]+", "_", a["name"]).strip("_") or "Socket"
    full = name if name.upper().startswith("SOCKET_") else "SOCKET_" + name
    arm, bone = None, a.get("bone")
    if bone:
        arm = o if o.type == "ARMATURE" else next((m.object for m in getattr(o, "modifiers", []) if m.type == "ARMATURE" and m.object), None)
        if arm is None or bone not in arm.data.bones:
            names = [b.name for b in arm.data.bones][:30] if arm else []
            raise ToolError("BONE_NOT_FOUND", "No bone %r on %s" % (bone, o.name), hint="Bones: %s" % names)
    old = bpy.data.objects.get(full)
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)
    if arm is not None:
        b = arm.data.bones[bone]
        loc = arm.matrix_world @ b.tail_local
    else:
        lo, hi = core.world_bbox([o])
        c = (lo + hi) / 2
        loc = {"center": c, "top": Vector((c.x, c.y, hi.z)), "bottom": Vector((c.x, c.y, lo.z)),
               "front": Vector((c.x, lo.y, c.z)), "back": Vector((c.x, hi.y, c.z)),
               "left": Vector((lo.x, c.y, c.z)), "right": Vector((hi.x, c.y, c.z))}[a["at"]]
    if a.get("location") is not None:
        loc = Vector(a["location"])
    loc = loc + Vector(a["offset"])
    e = bpy.data.objects.new(full, None)
    e.empty_display_type = "ARROWS"
    e.empty_display_size = max(0.02, 0.15 * max(o.dimensions) if o.type == "MESH" else 0.1)
    for c in o.users_collection:
        c.objects.link(e)
    e.rotation_euler = [math.radians(x) for x in a["rotation_deg"]]
    e.location = loc
    core.view_layer().update()
    mw = e.matrix_world.copy()
    if arm is not None:
        e.parent = arm
        e.parent_type = "BONE"
        e.parent_bone = bone
    else:
        e.parent = o
    core.view_layer().update()
    e.matrix_world = mw
    e.hide_render = True
    return {"socket": e.name, "parent": (arm.name + ":" + bone) if arm is not None else o.name, "location": rnd(loc, 4),
            "note": "Unreal reads empties named SOCKET_ parented to a static mesh as sockets when the FBX is imported. "
                    "Skeletal-mesh sockets are made on the skeleton in Unreal; this one still exports as a node on the bone, "
                    "which Unity and glTF keep as a child transform. Check the orientation in the engine: a 90-degree axis "
                    "error is the most common socket bug."}


# ----------------------------------------------------------------------------------------------- texture memory
def texture_memory(images_roles):
    """MB of video memory for each image the way engines compress it (BC1 colour, BC3 with alpha, BC5 normal,
    BC7 packed data) with a full mip chain."""
    total = 0.0
    rows = []
    for img, role, alpha in images_roles:
        w, h = img.size
        if role == "normal":
            bpp, fmt = 1.0, "BC5"
        elif role == "data":
            bpp, fmt = 1.0, "BC7"
        else:
            bpp, fmt = (1.0, "BC3") if alpha else (0.5, "BC1")
        mb = w * h * bpp * 4.0 / 3.0 / (1024 * 1024)
        total += mb
        rows.append({"image": img.name, "size": [w, h], "role": role, "format": fmt, "mb": round(mb, 2)})
    return round(total, 2), rows


def _image_usage(mats):
    """[(image, role, uses alpha)] with role colour | data | normal."""
    from .tools_judge import _image_roles
    out = {}
    for m in mats:
        roles = _image_roles(m)
        if not (m and m.use_nodes and m.node_tree):
            continue
        for n in m.node_tree.nodes:
            if n.type != "TEX_IMAGE" or n.image is None:
                continue
            normal = any(l.to_node.type == "NORMAL_MAP" for s in n.outputs for l in s.links)
            alpha = any(l.from_socket.name == "Alpha" for s in n.outputs for l in s.links)
            role = "normal" if normal else ("colour" if roles.get(n.image) == "colour" else "data")
            prev = out.get(n.image)
            out[n.image] = (role if prev is None else prev[0], alpha or (prev[1] if prev else False))
    return [(img, r, al) for img, (r, al) in out.items()]


# ----------------------------------------------------------------------------------------------- engine checks
def related(o):
    """(collision objects, LOD objects) that belong to render mesh o."""
    coll, lods = [], []
    stem = o.name[:-5] if o.name.endswith("_LOD0") else o.name
    for x in bpy.data.objects:
        if x.type != "MESH" or x is o or x.name.endswith(".mfck"):
            continue
        if x.name.startswith(COLLISION_PREFIX):
            body = x.name[4:]
            if x.parent is o or body == o.name or re.match(re.escape(o.name) + r"_\d+$", body):
                coll.append(x)
        m = LOD_RE.match(x.name)
        if m and m.group(1) == stem and int(m.group(2)) > 0:
            lods.append((int(m.group(2)), x))
    lods.sort(key=lambda t: t[0])
    return coll, [x for _, x in lods]


def _tris(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def engine_checks(objs, mats, engine, target, add, out):
    """Extra delivery checks for a named engine. objs are the render meshes; mats are materials or their names."""
    mats = [bpy.data.materials.get(m) if isinstance(m, str) else m for m in mats]
    mats = [m for m in mats if m is not None]
    hulls_total, rows = 0, []
    sockets = [x for x in bpy.data.objects if x.type == "EMPTY" and x.name.upper().startswith("SOCKET_")
               and (x.parent in objs or (x.parent and x.parent.type == "ARMATURE"))]
    no_collision, no_lods = [], []
    for o in objs:
        coll, lods = related(o)
        t0 = _tris(o)
        row = {"object": o.name, "triangles": t0, "collision": [c.name for c in coll], "lods": [l.name for l in lods]}
        hulls_total += len(coll)
        skinned = any(m.type == "ARMATURE" for m in o.modifiers)
        if not coll and not skinned:
            no_collision.append(o.name)
        if len(coll) > 10:
            add("low", "%s has %d collision hulls" % (o.name, len(coll)), [o.name],
                "collision_generate shape=convex (one hull) or merge small hulls; boxes and capsules for simple parts.",
                "Epic's guidance keeps an asset to 10 or fewer convex hulls: each hull is a physics test every frame.")
        for c in coll:
            ct = _tris(c)
            if engine == "unity" and c.name.startswith("UCX_") and ct > 255:
                add("medium", "%s has %d triangles; a Unity convex collider allows 255" % (c.name, ct), [c.name],
                    "collision_generate max_vertices=64, or split it into smaller hulls.",
                    "Above 255 triangles Unity simplifies the hull itself and the shape you made is lost.")
            if ct > 200 and ct >= 0.5 * t0:
                add("medium", "%s is nearly as dense as the render mesh (%d of %d triangles)" % (c.name, ct, t0), [c.name],
                    "collision_generate shape=convex or box: collision should be a few simple shapes, 20-100 triangles.",
                    "Using the render mesh as collision costs physics time and snags characters on small details.")
        # LOD chain
        if lods:
            prev = t0
            for lo_o in lods:
                lt = _tris(lo_o)
                if prev and lt > 0.8 * prev:
                    add("low", "%s keeps %.0f%% of the previous LOD's triangles" % (lo_o.name, 100.0 * lt / prev), [lo_o.name],
                        "Halve each step (lod_generate ratios=[0.5,0.25,0.12]).", "A LOD that saves little still costs a swap and memory.")
                prev = lt
                if (lo_o.matrix_world.translation - o.matrix_world.translation).length > 1e-4:
                    add("medium", "%s has a different origin from %s" % (lo_o.name, o.name), [lo_o.name],
                        "set_origin so every LOD shares LOD0's origin.", "A moved pivot makes the object jump when the LOD switches.")
                l0, h0 = core.world_bbox([o])
                l1, h1 = core.world_bbox([lo_o])
                size = max((h0 - l0).length, 1e-6)
                if ((l1 - l0).length + (h1 - h0).length) / size > 0.04:
                    add("low", "%s has different bounds from %s" % (lo_o.name, o.name), [lo_o.name],
                        "Keep the silhouette in every LOD; reduce interior detail first.", "Bounds that shrink show as popping at the switch.")
        elif target == "game" and t0 > 5000:
            no_lods.append(o.name)
        rows.append(row)
    if no_collision and target == "game":
        add("low", "%d meshes have no collision" % len(no_collision), no_collision,
            "collision_generate (boxes and convex hulls; none for small decoration).",
            "Without collision the player walks through it; with the render mesh as collision, physics gets slow.")
    if no_lods:
        add("low", "%d meshes over 5000 triangles have no LODs" % len(no_lods), no_lods, "lod_generate (about 50%, 25%, 12%).",
            "Without LODs a distant copy costs as much as a close one; frame time drops in crowds and at distance. "
            "Nanite meshes in Unreal 5 are the exception.")
    if engine == "unreal":
        bad = [o.name for o in objs if not o.name.startswith(("SM_", "SK_"))]
        if bad:
            add("low", "%d meshes lack the SM_ or SK_ prefix" % len(bad), bad,
                "rename_object: SM_ for static meshes, SK_ for skinned ones (SM_Crate_A).",
                "Unreal projects name assets [Prefix]_[Name]_[Variant]; validators reject other names.")
        badm = [m.name for m in mats if m and not m.name.startswith(("M_", "MI_"))]
        if badm:
            add("low", "%d materials lack the M_ or MI_ prefix" % len(badm), [o.name for o in objs][:3] + badm[:6],
                "Name materials M_Name (master) or MI_Name (instance).", "Unreal naming convention; it also keeps exported materials from colliding.")
        for s in sockets:
            if s.parent in objs and (s.matrix_world.translation - s.parent.matrix_world.translation).length < 1e-5:
                add("low", "%s sits exactly at the mesh origin" % s.name, [s.name], "Move it to where the thing attaches.",
                    "A socket left at the origin attaches effects and items in the wrong place.")
    usage = _image_usage(mats)
    mb, tex_rows = texture_memory(usage)
    out["texture_memory_mb"] = mb
    out["texture_memory"] = tex_rows[:20]
    normals = [img.name for img, r, _ in usage if r == "normal"]
    if engine == "unreal" and normals:
        add("low", "%d normal maps are in Blender's OpenGL convention (green up); Unreal expects DirectX" % len(normals), normals,
            "Flip the green channel on export, or tick Flip Green Channel on the texture in Unreal.",
            "A flipped green channel turns bevels into grooves: the most common 'my normal map is wrong' bug.")
    out["engine"] = engine
    out["engine_objects"] = rows
    out["sockets"] = [s.name for s in sockets]
    out["units_note"] = {"unreal": "Unreal: 1 unit = 1 cm, Z up. export_model fbx applies the unit scale; import a 1 m cube first to check.",
                         "unity": "Unity: 1 unit = 1 m, Y up. Scale factor 1 on import; calculate MikkTSpace tangents.",
                         "godot": "Godot: 1 unit = 1 m, Y up; glTF is the native path.",
                         "gltf": "glTF: metres, Y up, triangles; the exporter converts the axes."}.get(engine)


# ----------------------------------------------------------------------------------------------- asset card
@tool("asset_card")
def asset_card(a):
    from .tools_judge import delivery_check, _category
    objs = [o for o in _meshes(a.get("objects")) if not o.name.startswith(COLLISION_PREFIX) and not LOD_RE.match(o.name)]
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to describe")
    engine = a.get("engine")
    main = max(objs, key=lambda o: max(o.dimensions))
    title = a.get("name") or (main.users_collection[0].name if main.users_collection and main.users_collection[0].name not in ("Collection", "Scene Collection") else main.name)
    lo, hi = core.world_bbox(objs)
    size = hi - lo
    mats = []
    for o in objs:
        for s in o.material_slots:
            if s.material and s.material not in mats:
                mats.append(s.material)
    tris = sum(_tris(o) for o in objs)
    dc_args = {"objects": [o.name for o in objs], "target": a["target"], "budget": None, "category": a.get("category"), "engine": engine}
    try:
        from .core import validate, TOOLS
        dc = delivery_check(validate(TOOLS["delivery_check"], {k: v for k, v in dc_args.items() if v is not None}))
    except Exception as ex:  # noqa: BLE001
        dc = {"issues": [], "error": str(ex)}
    usage = _image_usage(mats)
    mb, tex_rows = texture_memory(usage)
    lods, colls = [], []
    for o in objs:
        c, l = related(o)
        colls += [x.name for x in c]
        lods += ["%s (%d tris)" % (x.name, _tris(x)) for x in l]
    sockets = [x.name for x in bpy.data.objects if x.type == "EMPTY" and x.name.upper().startswith("SOCKET_")
               and (x.parent in objs or (x.parent and x.parent.type == "ARMATURE"))]
    arms = []
    for o in objs:
        for m in o.modifiers:
            if m.type == "ARMATURE" and m.object and m.object not in arms:
                arms.append(m.object)
    origin = main.matrix_world.translation
    piv = "bottom centre" if abs(origin.z - lo.z) < 0.01 * max(size) and abs(origin.x - (lo.x + hi.x) / 2) < 0.05 * max(size) else \
        "(%.3f, %.3f, %.3f) m" % tuple(origin)
    open_items = [i for i in dc.get("issues", []) if i["severity"] in ("high", "medium", "low")]
    lines = ["# %s" % title, ""]
    if a.get("purpose"):
        lines += [a["purpose"], ""]
    lines += ["| | |", "|---|---|",
              "| Size | %.1f x %.1f x %.1f cm |" % (size.x * 100, size.y * 100, size.z * 100),
              "| Triangles (LOD0) | %d%s |" % (tris, (" (budget %d)" % a["budget"]) if a.get("budget") else ""),
              "| Meshes | %s |" % ", ".join("%s (%d)" % (o.name, _tris(o)) for o in objs[:12]),
              "| Materials | %d: %s |" % (len(mats), ", ".join(m.name for m in mats[:10]) or "none"),
              "| Textures | %d, about %.1f MB in video memory (BC formats with mips) |" % (len(tex_rows), mb),
              "| LODs | %s |" % (", ".join(lods) or "none"),
              "| Collision | %s |" % (", ".join(colls) or "none"),
              "| Sockets | %s |" % (", ".join(sockets) or "none"),
              "| Pivot | %s |" % piv,
              "| Units | metres in Blender; %s |" % ({"unreal": "Unreal reads centimetres (the FBX export scales)", "unity": "Unity reads metres"}.get(engine, "glTF reads metres")),
              ]
    if arms:
        bones = sum(len(x.data.bones) for x in arms)
        lines.append("| Rig | %s, %d bones |" % (", ".join(x.name for x in arms), bones))
    if dc.get("texel_density_px_per_m"):
        lines.append("| Texel density | %s px/m |" % dc["texel_density_px_per_m"])
    if tex_rows:
        lines += ["", "## Textures", "", "| Image | Size | Use | Format | MB |", "|---|---|---|---|---|"]
        lines += ["| %s | %dx%d | %s | %s | %.2f |" % (r["image"], r["size"][0], r["size"][1], r["role"], r["format"], r["mb"]) for r in tex_rows[:20]]
    lines += ["", "## Open items", ""]
    lines += ["- (%s) %s" % (i["severity"], i["problem"]) for i in open_items[:15]] or ["- none found by delivery_check"]
    if a.get("notes"):
        lines += ["", "## Notes", "", a["notes"]]
    src = bpy.data.filepath or "(unsaved .blend)"
    lines += ["", "## Source", "", "- %s" % os.path.basename(src) if bpy.data.filepath else "- %s" % src,
              "- Card written %s by ModelForge asset_card." % time.strftime("%Y-%m-%d")]
    text = "\n".join(lines) + "\n"
    path = a.get("filepath")
    if path:
        path = bpy.path.abspath(path)
    else:
        base = os.path.dirname(bpy.data.filepath) if bpy.data.filepath else core.out_dir()
        path = os.path.join(base, re.sub(r"[^A-Za-z0-9_.-]+", "_", title) + "_README.md")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return {"filepath": path, "title": title, "triangles": tris, "materials": len(mats), "texture_memory_mb": mb,
            "lods": len(lods), "collision": len(colls), "sockets": sockets, "open_items": len(open_items), "text": text}
