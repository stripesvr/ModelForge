"""Strand fur grown from a mesh: real hair curves, combed, bent by gravity, clumped, coloured from the skin under them.

Blender's particle hair cannot read colour attributes painted on the skin, so a painted coat (white chest, dark socks,
stripes) would be lost. Here every strand is a curve whose colour is sampled from the skin where it grows, so the coat
markings carry into the fur. Everything is numpy over arrays: 300 000 strands take a few seconds.
"""
import math

import bpy
import numpy as np

from . import checkpoints, core


def _surface(me):
    """Triangles of the mesh as vertex-index triples, with their material index."""
    me.calc_loop_triangles()
    n = len(me.loop_triangles)
    tri = np.empty(n * 3, dtype=np.int32)
    me.loop_triangles.foreach_get("vertices", tri)
    mat = np.empty(n, dtype=np.int32)
    me.loop_triangles.foreach_get("material_index", mat)
    return tri.reshape(-1, 3), mat


def _point_colours(me, name):
    a = me.color_attributes.get(name) if name else None
    if a is None:
        return None
    n = len(a.data)
    c = np.empty(n * 4, dtype=np.float32)
    a.data.foreach_get("color", c)
    c = c.reshape(-1, 4)[:, :3]
    if a.domain == "CORNER":          # average corners onto their vertices
        vi = np.empty(len(me.loops), dtype=np.int32)
        me.loops.foreach_get("vertex_index", vi)
        acc = np.zeros((len(me.vertices), 3), dtype=np.float64)
        cnt = np.zeros(len(me.vertices))
        np.add.at(acc, vi, c)
        np.add.at(cnt, vi, 1)
        c = (acc / np.maximum(cnt, 1)[:, None]).astype(np.float32)
    return c


def _value_noise(p, seed):
    """Smooth 3D value noise in [-1, 1] for an array of points (n, 3), vectorised."""
    rng = np.random.default_rng(seed)
    perm = rng.integers(0, 1 << 30, size=4096)
    i0 = np.floor(p).astype(np.int64)
    f = p - i0
    f = f * f * (3 - 2 * f)

    def h(ix, iy, iz):
        k = (ix * 73856093) ^ (iy * 19349663) ^ (iz * 83492791)
        return (perm[k % 4096] % 10007) / 5003.0 - 1.0

    out = 0.0
    for dx in (0, 1):
        wx = f[:, 0] if dx else 1 - f[:, 0]
        for dy in (0, 1):
            wy = f[:, 1] if dy else 1 - f[:, 1]
            for dz in (0, 1):
                wz = f[:, 2] if dz else 1 - f[:, 2]
                out = out + wx * wy * wz * h(i0[:, 0] + dx, i0[:, 1] + dy, i0[:, 2] + dz)
    return out


def grow(ob, name, length, count=None, spacing=None, colour_attribute=None, colour=(0.5, 0.35, 0.2), length_fn=None,
         comb_fn=None, lift=0.3, gravity=0.35, clump=0.35, curl=0.1, radius=None, skip_materials=(), points=5, seed=0,
         tip_shade=1.06, root_shade=0.82, roughness=0.38):
    """Grow fur on `ob` (world space) as a hair-curves object parented to it. Returns (curves object, strand count).

    length:     base strand length in metres
    length_fn:  f(points (n,3) world, normals (n,3)) -> factor per point (0 means no fur there)
    comb_fn:    f(points, normals) -> direction (n,3) the fur lies toward (projected onto the skin)
    spacing:    mean distance between strands (default from the length); count overrides it
    """
    me = ob.data
    mw = np.array(ob.matrix_world, dtype=np.float64)
    co = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    nr = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("normal", nr)
    nr = nr.reshape(-1, 3) @ np.linalg.inv(mw[:3, :3])
    nr /= np.maximum(np.linalg.norm(nr, axis=1, keepdims=True), 1e-12)
    tri, mat = _surface(me)
    keep = ~np.isin(mat, list(skip_materials)) if skip_materials else np.ones(len(tri), bool)
    tri = tri[keep]
    a, b, c = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    total = float(area.sum())
    if count is None:
        sp = spacing or length * 0.06
        count = int(total / (sp * sp))
    count = int(max(1000, min(600000, count)))
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(tri), size=count, p=area / max(total, 1e-12))
    u, v = rng.random(count), rng.random(count)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    w = 1 - u - v
    t = tri[pick]
    root = co[t[:, 0]] * w[:, None] + co[t[:, 1]] * u[:, None] + co[t[:, 2]] * v[:, None]
    n = nr[t[:, 0]] * w[:, None] + nr[t[:, 1]] * u[:, None] + nr[t[:, 2]] * v[:, None]
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    lf = length_fn(root, n) if length_fn else np.ones(count)
    alive = lf > 0.02
    root, n, lf, t, u, v, w = root[alive], n[alive], lf[alive], t[alive], u[alive], v[alive], w[alive]
    count = len(root)
    cols = _point_colours(me, colour_attribute)
    if cols is not None:
        col = cols[t[:, 0]] * w[:, None] + cols[t[:, 1]] * u[:, None] + cols[t[:, 2]] * v[:, None]
    else:
        col = np.tile(np.array(core.to_linear(list(colour)[:3]), dtype=np.float32), (count, 1))
    # direction: the comb projected onto the skin, lifted off it a little, wandering in clumps
    comb = comb_fn(root, n) if comb_fn else np.tile([0.0, 0.0, -1.0], (count, 1))
    comb = comb - n * np.sum(comb * n, axis=1, keepdims=True)
    comb /= np.maximum(np.linalg.norm(comb, axis=1, keepdims=True), 1e-9)
    cs = 1.0 / max(length * 1.2, 1e-6)                    # clump size about the strand length
    wander = np.stack([_value_noise(root * cs, seed + k) for k in range(3)], axis=1)
    d = comb * (1 - lift) + n * lift + wander * (0.45 * clump + 0.1)
    fine = rng.normal(0, 0.12, (count, 3))                # every strand a little different
    d = d + fine
    d = d - n * np.minimum(0.0, np.sum(d * n, axis=1, keepdims=True) - 0.15)    # never into the skin
    d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    ln = length * lf * (0.75 + 0.5 * rng.random(count))
    k = np.linspace(0.0, 1.0, points)
    side = np.cross(d, n)
    side /= np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-9)
    phase = rng.random(count) * 6.283
    pos = (root[:, None, :] + d[:, None, :] * (ln[:, None, None] * k[None, :, None])
           + np.array([0, 0, -1.0])[None, None, :] * (gravity * ln[:, None, None] * (k[None, :, None] ** 2))
           + side[:, None, :] * (curl * ln[:, None, None] * np.sin(k[None, :, None] * 3.0 + phase[:, None, None])
                                 * k[None, :, None]))
    # toward the clump centre at the tips: strands gather into locks
    if clump > 0:
        tip_pull = np.stack([_value_noise(root * cs * 1.7, seed + 7 + k) for k in range(3)], axis=1)
        pos += tip_pull[:, None, :] * (clump * 0.25 * ln[:, None, None] * (k[None, :, None] ** 2))
    # world -> object space of the curves object (parented to the skin with an identity offset)
    inv = np.linalg.inv(mw)
    p_local = pos.reshape(-1, 3) @ inv[:3, :3].T + inv[:3, 3]
    hc = bpy.data.hair_curves.new(name)
    hc.add_curves([points] * count)
    hc.position_data.foreach_set("vector", p_local.astype(np.float32).ravel())
    r0 = radius or length * 0.012
    rad = hc.attributes.get("radius") or hc.attributes.new("radius", "FLOAT", "POINT")
    rr = np.tile(r0 * (1.0 - 0.8 * k), count).astype(np.float32)
    rad.data.foreach_set("value", rr)
    shade = root_shade + (tip_shade - root_shade) * k
    pc = (col[:, None, :] * shade[None, :, None]).reshape(-1, 3)
    pc = np.clip(pc * (0.92 + 0.16 * np.repeat(rng.random(count), points))[:, None], 0, 1)
    fc = hc.attributes.new("fur_color", "FLOAT_COLOR", "POINT")
    rgba = np.concatenate([pc, np.ones((len(pc), 1))], axis=1).astype(np.float32)
    fc.data.foreach_set("color", rgba.ravel())
    fo = bpy.data.objects.new(name, hc)
    for coll in ob.users_collection:
        coll.objects.link(fo)
    fo.parent = ob
    fo.matrix_world = ob.matrix_world.copy()
    fo.matrix_parent_inverse = ob.matrix_world.inverted()
    hc.materials.append(fur_material(name + "_Mat", roughness))
    return fo, count


def fur_material(name, roughness=0.38):
    """Principled Hair BSDF coloured per strand from the 'fur_color' attribute."""
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = bpy.data.materials.new(name)
    if hasattr(checkpoints, "note_new"):
        checkpoints.note_new("materials", mat.name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    hb = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
    try:
        hb.parametrization = "COLOR"
    except Exception:  # noqa: BLE001
        pass
    at = nt.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "fur_color"
    nt.links.new(at.outputs["Color"], hb.inputs["Color"])
    for key, val in (("Roughness", roughness), ("Radial Roughness", 0.45), ("Coat", 0.12), ("Random Roughness", 0.2),
                     ("Random Color", 0.1)):
        if key in hb.inputs:
            hb.inputs[key].default_value = val
    nt.links.new(hb.outputs[0], out.inputs["Surface"])
    out.location, hb.location, at.location = (300, 0), (0, 0), (-300, 0)
    mat.diffuse_color = (0.5, 0.35, 0.2, 1.0)
    return mat
