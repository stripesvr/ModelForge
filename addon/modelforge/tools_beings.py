"""Characters and creatures in one call, built the way an artist blocks them: overlapping forms fused into one skin
(voxel remesh), reduced to a triangle budget, coloured by body zone, with eyes, hair and an optional rig and walk.

Proportions come from the classic head-count canon (realistic 7.5 heads, stylised 5.5, chibi 3.5), so arms reach the
right place, the neck exists, the head sits on it, and legs are long enough: the marks small models most often miss.
"""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

from . import checkpoints, core, geo
from .core import ToolError, rnd, tool


# ------------------------------------------------------------------------------------------------------------ helpers
class Part:
    """A sphere (ellipsoid) or capsule with a zone label, for building and for colouring by nearest part."""

    def __init__(self, zone, kind, **k):
        self.zone, self.kind, self.k = zone, kind, k

    def dist(self, p):
        if self.kind == "sphere":
            c, s = self.k["center"], self.k["size"]
            q = Vector(((p.x - c.x) / (s[0] / 2), (p.y - c.y) / (s[1] / 2), (p.z - c.z) / (s[2] / 2)))
            return (q.length - 1.0) * min(s) / 2
        a, b, r0, r1 = self.k["start"], self.k["end"], self.k["radius"], self.k.get("end_radius", self.k["radius"])
        ab = b - a
        t = max(0.0, min(1.0, (p - a).dot(ab) / max(1e-12, ab.dot(ab))))
        return (p - (a + ab * t)).length - (r0 + (r1 - r0) * t)

    def spec(self):
        if self.kind == "sphere":
            d = {"shape": "sphere", "center": list(self.k["center"]), "size": list(self.k["size"])}
            if self.k.get("rotation_deg"):
                d["rotation_deg"] = list(self.k["rotation_deg"])
            return d
        return {"shape": "capsule", "start": list(self.k["start"]), "end": list(self.k["end"]), "radius": self.k["radius"],
                "end_radius": self.k.get("end_radius", self.k["radius"])}


def S(zone, center, size, rot=None):
    return Part(zone, "sphere", center=Vector(center), size=list(size), rotation_deg=rot)


def Cap(zone, a, b, r0, r1=None):
    return Part(zone, "capsule", start=Vector(a), end=Vector(b), radius=r0, end_radius=r0 if r1 is None else r1)


def mx(p):
    """The mirror image of a part across x = 0."""
    if p.kind == "sphere":
        c = p.k["center"].copy()
        c.x = -c.x
        rot = p.k.get("rotation_deg")
        if rot:
            rot = [rot[0], -rot[1], -rot[2]]
        q = Part(p.zone, "sphere", center=c, size=list(p.k["size"]), rotation_deg=rot)
    else:
        a, b = p.k["start"].copy(), p.k["end"].copy()
        a.x, b.x = -a.x, -b.x
        q = Part(p.zone, "capsule", start=a, end=b, radius=p.k["radius"], end_radius=p.k.get("end_radius", p.k["radius"]))
    if "blend" in p.k:
        q.k["blend"] = p.k["blend"]
    return q


def fuse(name, parts, voxel, smooth, base):
    from .tools_kits import run_tool
    r = run_tool("blob_blockout", {"name": name, "parts": [p.spec() for p in parts], "voxel_size": voxel, "smooth": smooth})
    ob = bpy.data.objects[r["object"]]
    return ob


def frame_rot(direction, yref=(0.0, 1.0, 0.0)):
    """Euler XYZ degrees that turn an ellipsoid's local Z onto direction, its local Y as close to yref as it can be."""
    z = Vector(direction).normalized()
    y = Vector(yref)
    y = (y - z * y.dot(z))
    y = y.normalized() if y.length > 1e-6 else z.orthogonal().normalized()
    x = y.cross(z)
    m = Matrix((x, y, z)).transposed()
    return [math.degrees(v) for v in m.to_euler("XYZ")]


def _part_sdf(p, P):
    """Signed distance (approximate, never too far) from points P (n, 3) to one part."""
    import numpy as np
    if p.kind == "sphere":
        from mathutils import Euler
        c = np.array(p.k["center"])
        r = np.maximum(np.array(p.k["size"], dtype=np.float64) / 2.0, 1e-6)
        q = P - c
        if p.k.get("rotation_deg"):
            R = np.array(Euler([math.radians(v) for v in p.k["rotation_deg"]], "XYZ").to_matrix())
            q = q @ R                       # into the ellipsoid's own frame
        k0 = np.linalg.norm(q / r, axis=1)
        k1 = np.maximum(np.linalg.norm(q / (r * r), axis=1), 1e-9)
        return k0 * (k0 - 1.0) / k1
    a, b = np.array(p.k["start"]), np.array(p.k["end"])
    r0, r1 = p.k["radius"], p.k.get("end_radius", p.k["radius"])
    ab = b - a
    t = np.clip(((P - a) @ ab) / max(1e-12, ab @ ab), 0.0, 1.0)
    return np.linalg.norm(P - (a + t[:, None] * ab), axis=1) - (r0 + (r1 - r0) * t)


def _part_box(p, pad):
    if p.kind == "sphere":
        h = max(p.k["size"]) / 2.0 + pad
        c = p.k["center"]
        return [c.x - h, c.y - h, c.z - h], [c.x + h, c.y + h, c.z + h]
    a, b = p.k["start"], p.k["end"]
    r = max(p.k["radius"], p.k.get("end_radius", p.k["radius"])) + pad
    return [min(a[i], b[i]) - r for i in range(3)], [max(a[i], b[i]) + r for i in range(3)]


def sdf_fuse(name, parts, voxel, blend=0.02, smooth=4):
    """One skin over all the parts, the way flesh lies over muscle: the parts' distance fields are joined with a smooth
    minimum (each part's own k["blend"], meters, or the default), so they flow into each other with no crease, and the
    zero surface is meshed with surface nets. blob_blockout's hard union leaves a fold wherever two shapes meet, which
    reads as a stack of balloons; this reads as one body."""
    import numpy as np
    from .quadruped import taubin
    pad = blend * 2 + voxel * 3
    los, his = zip(*[_part_box(p, pad) for p in parts])
    lo = np.min(np.array(los), axis=0)
    hi = np.max(np.array(his), axis=0)
    n = np.ceil((hi - lo) / voxel).astype(int) + 1
    # a grid mirrored about x = 0 gives a mirror-symmetric mesh, which symmetric decimation and posing rely on
    hx = max(abs(lo[0]), abs(hi[0]))
    n[0] = int(np.ceil(2 * hx / voxel)) + 1
    lo[0] = -(n[0] - 1) * voxel / 2.0
    F = np.full(tuple(n), 1e3, dtype=np.float32)
    axes = [lo[i] + np.arange(n[i]) * voxel for i in range(3)]
    for p in parts:
        k = p.k.get("blend", blend)
        plo, phi = _part_box(p, k * 1.5 + voxel * 2)
        i0 = [max(0, int((plo[i] - lo[i]) / voxel)) for i in range(3)]
        i1 = [min(n[i], int((phi[i] - lo[i]) / voxel) + 2) for i in range(3)]
        g = np.stack(np.meshgrid(axes[0][i0[0]:i1[0]], axes[1][i0[1]:i1[1]], axes[2][i0[2]:i1[2]], indexing="ij"), -1)
        sub = F[i0[0]:i1[0], i0[1]:i1[1], i0[2]:i1[2]]
        d = _part_sdf(p, g.reshape(-1, 3)).reshape(sub.shape).astype(np.float32)
        if k > 0:
            h = np.clip(0.5 + 0.5 * (sub - d) / k, 0.0, 1.0)
            sub[...] = sub * (1 - h) + d * h - k * h * (1 - h)
        else:
            np.minimum(sub, d, out=sub)
    S = F < 0
    # one vertex per cell the surface passes through, at the mean of its edges' zero crossings
    cs = tuple(m - 1 for m in n)
    acc = np.zeros(cs + (3,), dtype=np.float32)
    cnt = np.zeros(cs, dtype=np.float32)
    corners = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    edges = [(c0, c1) for c0 in corners for c1 in corners if c0 < c1 and sum(abs(c0[t] - c1[t]) for t in range(3)) == 1]

    def cslice(c):
        return tuple(slice(c[t], c[t] + cs[t]) for t in range(3))
    for c0, c1 in edges:
        f0, f1 = F[cslice(c0)], F[cslice(c1)]
        m = (f0 < 0) != (f1 < 0)
        t = np.where(m, f0 / np.where(m, f0 - f1, 1.0), 0.0)
        for ax in range(3):
            acc[..., ax] += np.where(m, c0[ax] + t * (c1[ax] - c0[ax]), 0.0)
        cnt += m
    active = cnt > 0
    idx = np.full(cs, -1, dtype=np.int64)
    idx[active] = np.arange(int(active.sum()))
    ci = np.argwhere(active)
    verts = lo + (ci + acc[active] / cnt[active][:, None]) * voxel
    quads = []
    for ax in range(3):
        o = [1 if t == ax else 0 for t in range(3)]
        e = S[tuple(slice(0, n[t] - o[t]) for t in range(3))] != S[tuple(slice(o[t], n[t]) for t in range(3))]
        pts = np.argwhere(e)
        keep = np.ones(len(pts), dtype=bool)
        for t in range(3):
            if t != ax:
                keep &= (pts[:, t] >= 1) & (pts[:, t] <= n[t] - 2)
        pts = pts[keep]
        u, v = [t for t in range(3) if t != ax]
        cells = []
        for du, dv in ((1, 1), (0, 1), (0, 0), (1, 0)):
            c = pts.copy()
            c[:, u] -= du
            c[:, v] -= dv
            cells.append(idx[c[:, 0], c[:, 1], c[:, 2]])
        q = np.stack(cells, 1)
        inside = S[pts[:, 0], pts[:, 1], pts[:, 2]]
        q[inside] = q[inside][:, ::-1]
        if ax == 1:
            q = q[:, ::-1]
        quads.append(q[(q >= 0).all(1)])
    quads = np.concatenate(quads)
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts.tolist(), [], quads.tolist())
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    if smooth:
        taubin(me, smooth)
    ob = bpy.data.objects.new(name, me)
    core.scene().collection.objects.link(ob)
    for poly in me.polygons:
        poly.use_smooth = True
    core.set_active(ob)
    return ob


def decimate_to(ob, max_tris, keep_normals=False):
    """Reduce to a triangle budget. keep_normals: copy the dense mesh's smooth normals onto the reduced one, so the long
    thin triangles decimation leaves on gently curved skin don't show as facets and bands."""
    tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    if max_tris and tris > max_tris:
        md = ob.modifiers.new("dec", "DECIMATE")
        md.ratio = max(0.01, max_tris / tris * 0.98)
        md.use_symmetry = True
        md.symmetry_axis = "X"
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        old = ob.data
        ob.modifiers.clear()
        ob.data = me
        me.name = ob.name
        if keep_normals:
            hi = bpy.data.objects.new(ob.name + "_hi", old)
            core.scene().collection.objects.link(hi)
            hi.matrix_world = ob.matrix_world
            for p in old.polygons:
                p.use_smooth = True
            for p in me.polygons:
                p.use_smooth = True
            dt = ob.modifiers.new("normals", "DATA_TRANSFER")
            dt.object = hi
            dt.use_loop_data = True
            dt.data_types_loops = {"CUSTOM_NORMAL"}
            dt.loop_mapping = "POLYINTERP_NEAREST"
            core.view_layer().update()
            dg = bpy.context.evaluated_depsgraph_get()
            me2 = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
            ob.modifiers.clear()
            ob.data = me2
            bpy.data.meshes.remove(me)
            me2.name = ob.name
            bpy.data.objects.remove(hi, do_unlink=True)
        bpy.data.meshes.remove(old)
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def zone_paint(ob, parts, zones, zone_mats):
    """Give each face the material of the zone of the part it lies closest to."""
    for m in zone_mats:
        ob.data.materials.append(m)
    mw = ob.matrix_world
    me = ob.data
    for poly in me.polygons:
        c = mw @ poly.center
        best, bd = 0, 1e9
        for p in parts:
            d = p.dist(c)
            if d < bd:
                best, bd = zones.index(p.zone), d
        poly.material_index = best


def cut_hems(ob, parts, raw_names, cuts, classify, zones, lift):
    """Clothing that ends in a clean line, the way a real garment does. Faces are first tagged with the body part they
    lie closest to; each cut (a plane, and the parts whose faces it may cut) is then sliced into the mesh, so the hem is a
    true edge rather than a zigzag along the triangles; classify(part_name, world_point) picks each face's zone; last,
    every vertex wholly inside a garment is lifted off the skin by lift[zone] (meters), which leaves a small lip at each
    hem and makes the clothes sit on the body instead of being painted on it."""
    import numpy as np
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    mw = ob.matrix_world
    inv = mw.inverted()
    names = sorted(set(raw_names))
    lay = bm.faces.layers.int.new("mf_part")
    for f in bm.faces:
        c = mw @ f.calc_center_median()
        best, bd = 0, 1e9
        for pi, pt in enumerate(parts):
            d = pt.dist(c)
            if d < bd:
                best, bd = pi, d
        f[lay] = names.index(raw_names[best])
    for co, no, group in cuts:
        gi = {names.index(g) for g in group if g in names}
        faces = [f for f in bm.faces if f[lay] in gi]
        if not faces:
            continue
        geom = set(faces)
        for f in faces:
            geom.update(f.edges)
            geom.update(f.verts)
        bmesh.ops.bisect_plane(bm, geom=list(geom), dist=1e-6, plane_co=inv @ Vector(co),
                               plane_no=(inv.to_3x3() @ Vector(no)).normalized())
    for f in bm.faces:
        f.material_index = zones.index(classify(names[f[lay]], mw @ f.calc_center_median()))
    bm.normal_update()
    moves = []
    for v in bm.verts:
        zs = {zones[f.material_index] for f in v.link_faces}
        if zs and all(lift.get(z, 0.0) > 0 for z in zs):
            moves.append((v, v.normal.copy() * min(lift[z] for z in zs)))
    for v, d in moves:
        v.co += inv.to_3x3() @ d
    bm.faces.layers.int.remove(lay)
    bm.to_mesh(ob.data)
    bm.free()


def tidy_zones(ob, passes=2):
    """Smooth ragged colour borders: each face takes the material most of its neighbours have."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for _ in range(passes):
        new = {}
        for f in bm.faces:
            cnt = {}
            for e in f.edges:
                for g in e.link_faces:
                    if g is not f:
                        cnt[g.material_index] = cnt.get(g.material_index, 0) + 1
            if cnt:
                best = max(cnt, key=cnt.get)
                if cnt[best] >= 2 and best != f.material_index and cnt.get(f.material_index, 0) <= 1:
                    new[f] = best
        for f, m in new.items():
            f.material_index = m
    bm.to_mesh(ob.data)
    bm.free()


def place_on(bvh, center, look, r, sink, reach):
    """Move an eye centre so it sits in the surface: cast from outside along -look, then sink into it."""
    look = Vector(look).normalized()
    hit, _n, _i, _d = bvh.ray_cast(center + look * reach, -look, reach * 2)
    if hit is None:
        return center
    return hit - look * r * sink


def gradient_material(name, top, belly, spots=None, rough=0.5, bump=0.4, scale=1.0):
    """Skin with a smooth top-to-belly colour change (by the 'belly' colour attribute) and mottled spots."""
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = bpy.data.materials.new(name)
    checkpoints.note_new("materials", mat.name)
    mat.use_nodes = True
    nt = mat.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    attr = nt.nodes.new("ShaderNodeVertexColor")
    attr.layer_name = "belly"
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(attr.outputs["Color"], mix.inputs["Factor"])
    top_l = core.to_linear(list(top) + [1])
    col_in = mix.inputs[6]
    if spots:
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 9.0 / max(1e-3, scale)
        noise.inputs["Detail"].default_value = 4.0
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.55
        ramp.color_ramp.elements[1].position = 0.68
        ramp.color_ramp.elements[0].color = top_l
        ramp.color_ramp.elements[1].color = core.to_linear(list(spots) + [1])
        nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], col_in)
    else:
        col_in.default_value = top_l
    mix.inputs[7].default_value = core.to_linear(list(belly) + [1])
    nt.links.new(mix.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    if "Subsurface Weight" in b.inputs:
        b.inputs["Subsurface Weight"].default_value = 0.08
    if bump:
        n2 = nt.nodes.new("ShaderNodeTexNoise")
        n2.inputs["Scale"].default_value = 60.0 / max(1e-3, scale)
        n2.inputs["Detail"].default_value = 6.0
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump
        bp.inputs["Distance"].default_value = 0.002 * scale
        nt.links.new(n2.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    mat.diffuse_color = top_l
    return mat


def belly_attribute(ob, fn):
    me = ob.data
    attr = me.color_attributes.get("belly") or me.color_attributes.new("belly", "FLOAT_COLOR", "POINT")
    mw = ob.matrix_world
    nrm = [mw.to_3x3() @ v.normal for v in me.vertices]
    for i, v in enumerate(me.vertices):
        f = max(0.0, min(1.0, fn(mw @ v.co, nrm[i])))
        attr.data[i].color = (f, f, f, 1.0)


def iris_material(name, colour, eye_radius):
    """An iris with fine flecks and fibres, lighter round the pupil and darker at its edge, like a real one."""
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = geo.flat_material(name, colour, 0.25)
    nt = mat.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 1.0 / max(eye_radius * 0.09, 1e-5)
    nz.inputs["Detail"].default_value = 6.0
    nz.inputs["Distortion"].default_value = 0.8
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    lin = core.to_linear(list(colour)[:3])
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.3, [c * 0.45 for c in lin] + [1.0]
    els[1].position, els[1].color = 0.72, [min(1.0, c * 1.45) for c in lin] + [1.0]
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    return mat


def cornea_material(name):
    """Clear and wet: it reflects the surroundings and lets the iris show through."""
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = geo.flat_material(name, (1.0, 1.0, 1.0), 0.0)
    b = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    for key, val in (("Transmission Weight", 1.0), ("Transmission", 1.0), ("IOR", 1.376), ("Roughness", 0.0)):
        if key in b.inputs:
            b.inputs[key].default_value = val
    try:
        mat.surface_render_method = "DITHERED"
        mat.use_transparency_overlap = False
    except Exception:  # noqa: BLE001
        pass
    mat.diffuse_color = (1.0, 1.0, 1.0, 0.1)
    return mat


def eye(bm, center, radius, look, iris_col_idx, pupil="round", mat_white=0, mat_iris=1, mat_pupil=2, iris=0.62, low=False,
        mat_cornea=None):
    """An eyeball facing `look`, with an iris disc and a pupil, written into bm. low: a light version for low-poly budgets.
    mat_cornea: also a clear, wet cornea over the front, which reflects the surroundings the way a living eye does (it
    replaces the painted catch-light)."""
    fr = Matrix.Translation(center) @ geo.frame_from_normal(look).to_4x4()
    with geo.Track(bm, mat_white, True) as t:
        bmesh.ops.create_uvsphere(bm, u_segments=10 if low else 16, v_segments=6 if low else 10, radius=radius, matrix=fr)
    ir = radius * iris
    z = math.sqrt(max(0.0, radius * radius - ir * ir))
    geo.lathe(bm, [(0, radius * 1.015), (ir * 0.6, radius * 1.0), (ir, z + radius * 0.012)], 10 if low else 16, m=fr, mat=mat_iris, cap=False)
    if pupil in ("slit", "vslit"):
        sz = (ir * 1.25, ir * 0.26, radius * 0.06) if pupil == "slit" else (ir * 0.3, ir * 1.3, radius * 0.06)
        geo.rounded_box(bm, sz, radius=ir * 0.12, edge_radius=0, segments=2,
                        m=fr @ Matrix.Translation((0, 0, radius * 1.0)), mat=mat_pupil)
    else:
        geo.lathe(bm, [(0, radius * 1.03), (ir * 0.45, radius * 1.005), (ir * 0.5, radius * 0.97)], 8 if low else 12, m=fr, mat=mat_pupil, cap=False)
        if low:
            return
    if mat_cornea is not None:
        # the limbal ring: a dark edge round the iris that real eyes have
        geo.lathe(bm, [(ir * 0.93, z + radius * 0.016), (ir * 1.04, z + radius * 0.004), (ir * 1.1, z - radius * 0.01)], 24, m=fr,
                  mat=mat_pupil, cap=False)
        with geo.Track(bm, mat_cornea, True):
            bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=14, radius=radius * 1.06, matrix=fr)
        return
    if pupil not in ("slit", "vslit"):
        # a catch-light makes an eye read as wet and alive
        geo.lathe(bm, [(0, radius * 1.04), (ir * 0.14, radius * 1.03), (ir * 0.15, radius * 1.0)], 8,
                  m=fr @ Matrix.Translation((ir * 0.35, ir * 0.35, 0)), mat=mat_white, cap=False)


def rigid_skin(ob, arm, bone):
    """Skin every vertex of ob fully to one bone: it follows the bone like a parented part, but it is a normal skinned
    mesh (identity transform, an Armature modifier), so binding or exporting the whole character treats it the same."""
    mw = ob.matrix_world.copy()
    ob.parent = None
    ob.matrix_world = mw
    vg = ob.vertex_groups.get(bone) or ob.vertex_groups.new(name=bone)
    vg.add(list(range(len(ob.data.vertices))), 1.0, "REPLACE")
    md = ob.modifiers.new("Armature", "ARMATURE")
    md.object = arm
    ob.parent = arm
    ob.matrix_parent_inverse = arm.matrix_world.inverted()


def bone_parent(ob, arm, bone):
    mw = ob.matrix_world.copy()
    ob.parent = arm
    ob.parent_type = "BONE"
    ob.parent_bone = bone
    core.view_layer().update()
    ob.matrix_world = mw


# ------------------------------------------------------------------------------------------------------------ character
@tool("create_character")
def create_character(a):
    name = a["name"]
    Hc = a["height"]
    k = a["heads_tall"]
    build = {"slim": 0.88, "average": 1.0, "heavy": 1.22, "muscular": 1.12}[a["build"]]
    base = Vector(a["location"])
    hh = Hc / k
    body_h = Hc - hh
    stylised = k < 6.5
    if stylised:
        leg = Hc * max(0.32, min(0.48, 0.47 - (7.5 - k) * 0.03))
    else:                      # hip joint (greater trochanter) at about 52% of the height, so the crotch meets the half line
        leg = Hc * min(0.515, 0.497 - (7.5 - k) * 0.035)
    z_top = Hc
    z_chin = Hc - hh
    z_sh = Hc - hh * (1.33 if k > 4.5 else 1.15)
    sw = hh * (1.55 if k > 6 else 1.35 if k > 4.5 else 1.15) * build
    hipw = hh * (1.25 if k > 6 else 1.1 if k > 4.5 else 0.95) * (1.0 + (build - 1) * 0.6)
    if a["body_type"] == "feminine":
        sw *= 0.9
        hipw *= 1.08
    head_w = hh * (0.74 if k > 6 else 0.86)
    # limbs
    ua = body_h * 0.21
    fa = body_h * 0.18
    hand = body_h * 0.095
    ar0 = hh * (0.2 if k > 6 else 0.17) * build
    lr0 = hh * (0.36 if k > 6 else 0.3) * (1.0 + (build - 1) * 0.8)
    knee = leg * 0.53
    ankle = Hc * 0.048
    footL = Hc * (0.15 if k > 6 else 0.17)
    hip_x = hipw * 0.27
    sh = Vector((sw / 2 * 0.86, 0.0, z_sh - hh * 0.12))
    spread = math.radians(a["arm_spread_deg"])
    down = Vector((math.sin(spread), 0.02, -math.cos(spread)))
    elbow = sh + down * ua
    wrist = elbow + down * fa
    sleeve = {"none": 0.0, "short": 0.55, "long": 1.0}[a["sleeves"]]
    P = []
    hz = z_top - hh * 0.5
    mouth_z = hz - (hh * 0.2 if stylised else hh * 0.27)
    if not stylised:
        # an anatomical head: cranium, jaw with its angles, chin, cheekbones and brow ridge round the eye sockets, and a
        # nose with a bridge, tip and nostril wings
        P += [S("head", (0, hh * 0.04, hz + hh * 0.07), (head_w, hh * 0.92, hh * 0.84)),
              S("head", (0, -hh * 0.1, hz - hh * 0.18), (head_w * 0.8, hh * 0.62, hh * 0.56)),
              S("head", (head_w * 0.31, hh * 0.04, hz - hh * 0.3), (hh * 0.17, hh * 0.3, hh * 0.2)),
              S("head", (0, -hh * 0.31, hz - hh * 0.41), (hh * 0.23, hh * 0.17, hh * 0.16)),
              S("head", (head_w * 0.29, -hh * 0.24, hz - hh * 0.07), (hh * 0.2, hh * 0.16, hh * 0.13)),
              S("head", (0, -hh * 0.355, hz + hh * 0.1), (head_w * 0.66, hh * 0.12, hh * 0.08)),
              Cap("head", (0, -hh * 0.41, hz + hh * 0.05), (0, -hh * 0.5, hz - hh * 0.11), hh * 0.04, hh * 0.055),
              S("head", (0, -hh * 0.5, hz - hh * 0.13), (hh * 0.1, hh * 0.09, hh * 0.08)),
              S("head", (hh * 0.05, -hh * 0.45, hz - hh * 0.15), (hh * 0.065, hh * 0.075, hh * 0.055)),
              S("head", (head_w * 0.49, hh * 0.04, hz - hh * 0.02), (hh * 0.07, hh * 0.17, hh * 0.27)),       # ear
              Cap("neck", (0, hh * 0.04, z_chin + hh * 0.18), (0, 0.005 * Hc, z_sh - hh * 0.05), hh * 0.245 * build ** 0.5)]
        for i in (2, 4, 8, 9):
            P.append(mx(P[i]))
    else:
        P += [S("head", (0, 0, hz), (head_w, hh * 0.86, hh * 0.98)),
          S("head", (0, -hh * 0.14, hz - hh * 0.22), (head_w * 0.7, hh * 0.55, hh * 0.5)),        # jaw and cheeks
          S("head", (0, -hh * 0.4, hz - hh * 0.04), (hh * 0.13, hh * 0.18, hh * 0.22)),           # nose
          S("head", (head_w * 0.48, hh * 0.02, hz - hh * 0.02), (hh * 0.09, hh * 0.18, hh * 0.24)),  # ear
          S("head", (0, -hh * 0.3, hz + hh * 0.11), (head_w * 0.72, hh * 0.22, hh * 0.12)),       # brow
              Cap("neck", (0, hh * 0.04, z_chin + hh * 0.18), (0, 0.0, z_sh - hh * 0.05), hh * 0.2 * build ** 0.5)]
        P.append(mx(P[3]))
    fdown = down
    if stylised:
        chest_c = z_sh - hh * 0.5
        belly = 1 + (build - 1) * 1.2
        waist_z = leg + (chest_c - leg) * 0.42
        P += [S("torso", (0, 0, chest_c), (sw * 0.84, hh * 0.68 * build, hh * 1.2)),
              S("torso", (0, hh * 0.02, (chest_c + waist_z) / 2), (sw * 0.76 * belly, hh * 0.56 * build, (chest_c - waist_z) * 1.3)),
              S("torso", (0, hh * 0.02, waist_z), (max(sw * 0.66 * belly, hipw * 0.92), hh * 0.5 * build * belly ** 0.5, (chest_c - leg) * 0.6)),
              S("hips", (0, 0, leg + hh * 0.14), (hipw, hh * 0.64 * build, hh * 0.72))]
        if a["body_type"] == "feminine":
            P.append(S("torso", (hh * 0.2, -hh * 0.22, chest_c - hh * 0.05), (hh * 0.36, hh * 0.3, hh * 0.3)))
            P.append(mx(P[-1]))
        # shoulders, arms, hands
        arm = []
        split = sh + down * (ua * min(1.0, sleeve / 0.55 * 0.6) if sleeve < 1 else ua)
        arm += [S("torso", sh + Vector((-ar0 * 0.3, 0, hh * 0.02)), (ar0 * 2.3, ar0 * 2.1, ar0 * 2.0))]
        if sleeve >= 1.0:
            arm += [Cap("sleeve", sh, elbow, ar0, ar0 * 0.82), Cap("sleeve", elbow, wrist, ar0 * 0.82, ar0 * 0.6)]
        elif sleeve > 0:
            arm += [Cap("sleeve", sh, split, ar0, ar0 * 0.92), Cap("skin_arm", split, elbow, ar0 * 0.9, ar0 * 0.78),
                    Cap("skin_arm", elbow, wrist, ar0 * 0.78, ar0 * 0.58)]
        else:
            arm += [Cap("skin_arm", sh, elbow, ar0 * 0.92, ar0 * 0.78), Cap("skin_arm", elbow, wrist, ar0 * 0.78, ar0 * 0.58)]
        hc = wrist + down * hand * 0.45
        arm += [S("hand", hc, (hh * 0.13, hh * 0.24, hand), rot=(0, -math.degrees(spread), 0)),
                Cap("hand", wrist + down * hand * 0.15 + Vector((0, -hh * 0.07, 0)), wrist + down * hand * 0.55 + Vector((-hh * 0.02, -hh * 0.12, 0)), hh * 0.035)]
        for p in arm:
            P += [p, mx(p)]
        # legs and feet
        hip = Vector((hip_x, 0, leg))
        kn = Vector((hip_x * 0.92, -hh * 0.02, knee))
        an = Vector((hip_x * 0.88, hh * 0.02, ankle + hh * 0.02))
        legs = [Cap("legs", hip + Vector((0, 0, hh * 0.05)), kn, lr0, lr0 * 0.62), Cap("legs", kn, an, lr0 * 0.62, lr0 * 0.36),
                S("feet", (an.x, an.y - footL * 0.3, ankle * 0.55 + 0.004), (hh * 0.32, footL, ankle * 1.35)),
                S("feet", (an.x, an.y + hh * 0.02, ankle * 1.1), (lr0 * 0.9, lr0 * 0.95, ankle * 1.6))]
        for p in legs:
            P += [p, mx(p)]
    else:
        # a real adult body, from anthropometric averages for a 1.75 m adult scaled to the height: ribcage, chest,
        # shoulder blades, lats, trapezius and deltoids under the shirt; biceps, triceps and forearm mass on the arms;
        # hands with a palm, fingers and thumb; buttocks and thighs under trousers that hang straight to the shoe
        s_ = Hc / 1.75
        fem = a["body_type"] == "feminine"
        shw = (0.9 if fem else 1.0) * (1.0 + (build - 1) * 0.5)
        hw = (1.1 if fem else 1.0) * (1.0 + (build - 1) * 0.6)
        aw = 1.0 + (build - 1) * 0.9
        lw = 1.0 + (build - 1) * 0.8
        belly = 1 + (build - 1) * 1.2
        knee = leg * 0.59
        ua, fa, hand = 0.325 * s_, 0.255 * s_, 0.19 * s_
        sh = Vector((0.172 * s_ * shw, 0.005 * s_, z_sh - 0.035 * s_))
        elbow = sh + down * ua
        bend = math.radians(12.0)                    # a relaxed arm is never straight: the forearm swings a little forward
        fdown = (down * math.cos(bend) + Vector((0, -1, 0)) * math.sin(bend)).normalized()
        wrist = elbow + fdown * fa
        chest_c = z_sh - 0.17 * s_
        hem_guess = leg + hh * 0.42
        waist_z = leg + (chest_c - leg) * 0.5
        sw, hipw = 0.4 * s_ * shw, 0.34 * s_ * hw
        ar0, lr0 = 0.047 * s_ * aw, 0.088 * s_ * lw
        T, L, H = 0.016 * s_, 0.01 * s_, 0.004 * s_                       # blend radii: trunk, limbs, hands and feet

        def B(part, k):
            part.k["blend"] = k
            return part
        trunk = [B(S("torso", (0, -0.005 * s_, chest_c), (0.31 * s_ * shw * build ** 0.5, 0.225 * s_ * build, 0.36 * s_)), T),
                 B(S("torso", (0.075 * s_, 0.07 * s_, chest_c + 0.03 * s_), (0.14 * s_, 0.09 * s_, 0.2 * s_)), T),     # shoulder blades
                 B(S("torso", (0.112 * s_ * shw, 0.025 * s_, chest_c - 0.08 * s_), (0.09 * s_, 0.15 * s_, 0.26 * s_), rot=(0, -8, 0)), T),  # lats
                 B(Cap("torso", (0.035 * s_, 0.03 * s_, z_sh + 0.025 * s_), (0.15 * s_ * shw, 0.02 * s_, z_sh - 0.02 * s_), 0.03 * s_, 0.024 * s_), T),  # trapezius
                 # collarbone and the top of the shoulder: one slope from the neck out over the deltoid, no dip between
                 B(Cap("torso", (0.045 * s_, -0.01 * s_, z_sh - 0.005 * s_), (sh.x - 0.005 * s_, 0.005 * s_, z_sh - 0.03 * s_), 0.045 * s_, 0.05 * s_), T),
                 B(S("skin_arm", sh + Vector((0.012 * s_, 0, -0.05 * s_)), (0.095 * s_ * aw, 0.105 * s_ * aw, 0.14 * s_)), L)]  # deltoid
        if fem:
            trunk.append(B(S("torso", (0.085 * s_, -0.1 * s_, chest_c - 0.035 * s_), (0.13 * s_, 0.11 * s_, 0.12 * s_)), L))
        elif build > 1.05:              # a broad flat chest only on muscular or heavy builds; under a shirt it otherwise reads as a bust
            trunk.append(B(S("torso", (0.07 * s_, -0.08 * s_, chest_c + 0.02 * s_), (0.17 * s_, 0.045 * s_ * build, 0.13 * s_), rot=(-12, 0, 8)), T))
        for p in trunk:
            P += [p, mx(p)] if abs(p.k.get("center", p.k.get("start")).x) > 1e-6 or p.kind == "capsule" else [p]
        P += [B(S("torso", (0, -0.01 * s_, waist_z), (0.27 * s_ * belly, 0.19 * s_ * build * belly, 0.3 * s_)), T),
              # the shirt hangs from the chest straight to its hem instead of following the waist in
              B(S("torso", (0, -0.004 * s_, (chest_c - 0.05 * s_ + hem_guess) / 2), (0.315 * s_ * shw * belly ** 0.5, 0.232 * s_ * build * belly ** 0.5,
                                                                                     (chest_c - 0.05 * s_ - hem_guess) * 2.1)), T),
              B(S("hips", (0, 0.005 * s_, leg + 0.1 * s_), (hipw, 0.22 * s_ * hw, 0.24 * s_)), T),
              # trouser fabric bridges the front of the crotch instead of dipping into a V between the thighs
              B(S("hips", (0, -0.045 * s_, leg + 0.025 * s_), (0.2 * s_ * hw, 0.11 * s_, 0.13 * s_)), T)]
        # arms and hands
        along_u, along_f = frame_rot(down), frame_rot(fdown)
        arm = [B(S("skin_arm", sh + down * ua * 0.55 + Vector((0, -0.014 * s_, 0)), (0.07 * s_ * aw, 0.075 * s_ * aw, 0.16 * s_), rot=along_u), L),   # biceps
               B(S("skin_arm", sh + down * ua * 0.42 + Vector((0, 0.016 * s_, 0)), (0.075 * s_ * aw, 0.075 * s_ * aw, 0.19 * s_), rot=along_u), L),  # triceps
               B(Cap("skin_arm", sh, elbow, ar0, ar0 * 0.85), L),
               B(Cap("skin_arm", elbow, wrist, ar0 * 0.88, 0.026 * s_), L),
               B(S("skin_arm", elbow + fdown * fa * 0.28, (0.085 * s_ * aw, 0.075 * s_ * aw, 0.16 * s_), rot=along_f), L)]          # forearm
        if sleeve >= 1.0:
            arm += [B(Cap("sleeve", sh + down * 0.06 * s_ + Vector((-0.03 * s_, 0, 0)), elbow, ar0 * 1.18, ar0 * 1.12), L),
                    B(Cap("sleeve", elbow, wrist + fdown * 0.01 * s_, ar0 * 1.2, ar0 * 0.98), L)]
        elif sleeve > 0:
            arm += [B(Cap("sleeve", sh + down * 0.06 * s_ + Vector((-0.03 * s_, 0, 0)), sh + down * ua * 0.66, ar0 * 1.18, ar0 * 1.24), L)]
        palm_c = wrist + fdown * 0.05 * s_
        inward = Vector((-1, 0, 0))                     # the palm faces the thigh
        arm += [B(Cap("hand", wrist - fdown * 0.01 * s_, palm_c, 0.026 * s_, 0.022 * s_), H),
                B(S("hand", palm_c, (0.032 * s_, 0.085 * s_, 0.1 * s_), rot=along_f), H),
                # fingers: from the knuckles (half the hand) to the tips, so the hand is 11% of the height, as long as the face
                B(S("hand", wrist + fdown * 0.146 * s_ + inward * 0.01 * s_, (0.024 * s_, 0.08 * s_, 0.1 * s_), rot=frame_rot(fdown + inward * 0.25)), H),
                B(Cap("hand", wrist + fdown * 0.03 * s_ + Vector((-0.012 * s_, -0.03 * s_, 0)),
                      wrist + fdown * 0.1 * s_ + Vector((-0.02 * s_, -0.044 * s_, 0)), 0.012 * s_, 0.0095 * s_), H)]
        for p in arm:
            P += [p, mx(p)]
        # legs, trousers and shoes
        hip_x = 0.088 * s_ * hw
        hip = Vector((hip_x, 0, leg))
        kn = Vector((hip_x * 0.93, -0.012 * s_, knee))
        an = Vector((hip_x * 0.95, 0.02 * s_, ankle + hh * 0.02))
        toe_out = math.radians(7.0)

        def foot(dy, dz):
            return Vector((an.x + math.sin(toe_out) * -dy, an.y + math.cos(toe_out) * dy, dz))
        legs = [B(S("hips", (0.06 * s_ * hw, 0.07 * s_, leg + 0.045 * s_), (0.15 * s_ * hw, 0.13 * s_, 0.19 * s_)), T),     # buttock
                B(Cap("legs", hip + Vector((0, 0, 0.06 * s_)), kn, lr0, lr0 * 0.66), L),
                B(S("legs", (hip_x * 1.02, -0.028 * s_, (leg + knee) / 2 + 0.03 * s_), (0.13 * s_ * lw, 0.12 * s_ * lw, 0.3 * s_)), L),   # thigh mass
                B(Cap("legs", kn, an + Vector((0, 0, 0.03 * s_)), lr0 * 0.66, lr0 * 0.6), L),      # trouser leg: straight
                B(S("feet", foot(-0.28 * footL, 0.017 * s_), (0.1 * s_, footL * 1.02, 0.042 * s_), rot=(0, 0, math.degrees(toe_out))), H),  # sole
                B(S("feet", foot(-0.42 * footL, 0.042 * s_), (0.094 * s_, footL * 0.56, 0.068 * s_), rot=(0, 0, math.degrees(toe_out))), H),  # toe box
                B(S("feet", foot(0.02 * s_, 0.062 * s_), (0.085 * s_, 0.12 * s_, 0.115 * s_), rot=(0, 0, math.degrees(toe_out))), H),     # heel
                B(S("feet", foot(0.0, ankle * 1.25), (0.076 * s_, 0.086 * s_, 0.08 * s_)), H)]
        for p in legs:
            P += [p, mx(p)]
    for p in P:
        if p.kind == "sphere":
            p.k["center"] = p.k["center"] + base
        else:
            p.k["start"] = p.k["start"] + base
            p.k["end"] = p.k["end"] + base
    if stylised or a["max_tris"] < 8000:      # low budgets: the hard union decimates cleanly and no one sees the joins
        voxel = a.get("voxel_size") or Hc / (95 if stylised else 170)
        ob = fuse(name, P, voxel, 4, base)
    else:
        voxel = a.get("voxel_size") or Hc / 300
        for p in P:
            p.k.setdefault("blend", Hc * 0.006)
        ob = sdf_fuse(name, P, voxel, Hc * 0.006, smooth=3)
    made = [ob]
    low = a["max_tris"] < 8000
    # eyes and mouth, hair
    extras = bmesh.new()
    er = hh * (0.055 if not stylised else 0.11 if k > 4.5 else 0.14)     # realistic: a 24 mm eyeball
    front_y = None
    bvh = geo.bvh_of(ob)
    for sx in (-1, 1):
        ex = sx * head_w * 0.2 * (1.15 if stylised else 1.0)
        ez = hz + hh * 0.03
        hit, _n, _i, _d = bvh.ray_cast(base + Vector((ex, -Hc, ez)), Vector((0, 1, 0)), Hc * 2)
        fy = (hit - base).y if hit is not None else -hh * 0.4
        front_y = fy
        ec = base + Vector((ex, fy + er * (0.72 if k > 6 else 0.55), ez))
        eye(extras, ec, er, (sx * 0.12, -1, 0.03), 1, low=low, mat_cornea=None if (stylised or low) else 5)
        if not stylised:
            # eyelids: a skin shell over the eyeball with an almond-shaped opening, so only part of the eye shows
            Lk = Vector((sx * 0.12, -1, 0.03)).normalized()
            up = (Vector((0, 0, 1)) - Lk * Lk.z).normalized()
            side = Lk.cross(up)
            with geo.Track(extras, 7, True) as lid:
                bmesh.ops.create_uvsphere(extras, u_segments=32, v_segments=16, radius=er * 1.1, matrix=Matrix.Translation(ec))
            kill = []
            for f in lid.faces:
                d = f.calc_center_median() - ec
                w = d.dot(side) / er
                u = d.dot(up) / er
                if d.dot(Lk) < -er * 0.2 or (-(0.27 + 0.3 * w * w) < u < 0.3 + 0.38 * w * w):
                    kill.append(f)
            bmesh.ops.delete(extras, geom=kill, context="FACES")
    # eyebrows: short dark arcs above the eyes, hair-coloured
    for sx in (-1, 1):
        bx = sx * head_w * 0.2 * (1.15 if stylised else 1.0)
        bz = hz + hh * 0.03 + er * (1.55 if stylised else 1.4)
        hit, _n, _i, _d = bvh.ray_cast(base + Vector((bx, -Hc, bz)), Vector((0, 1, 0)), Hc * 2)
        by = (hit - base).y if hit is not None else front_y
        geo.tube(extras, [base + Vector((bx - sx * er * 1.0, by + hh * 0.012, bz - er * 0.15)), base + Vector((bx, by + hh * 0.002, bz + er * 0.12)),
                          base + Vector((bx + sx * er * 1.05, by + hh * 0.02, bz - er * 0.05))], hh * (0.016 if stylised else 0.011), 4 if low else 6, mat=4)
    # mouth: a dark rounded slot just under the nose
    hit, _n, _i, _d = bvh.ray_cast(base + Vector((0, -Hc, mouth_z)), Vector((0, 1, 0)), Hc * 2)
    my = (hit - base).y if hit is not None else front_y
    if stylised:
        geo.rounded_box(extras, (head_w * 0.28, hh * 0.03, hh * 0.035), radius=hh * 0.015, edge_radius=hh * 0.01, segments=2,
                        m=Matrix.Translation(base + Vector((0, my + hh * 0.006, mouth_z))), mat=3)
    else:
        # lips: a fuller lower lip and a thinner upper one, rosier than the skin, parted by a fine dark line
        mz = mouth_z
        for dz, hgt, dep in ((hh * 0.018, hh * 0.017, hh * 0.012), (-hh * 0.02, hh * 0.022, hh * 0.014)):
            with geo.Track(extras, 6, True):
                bmesh.ops.create_uvsphere(extras, u_segments=16, v_segments=8, radius=1.0,
                                          matrix=Matrix.Translation(base + Vector((0, my + dep * 0.85, mz + dz))) @ Matrix.Diagonal((head_w * 0.15, dep, hgt, 1)))
        geo.rounded_box(extras, (head_w * 0.3, hh * 0.006, hh * 0.006), radius=hh * 0.002, edge_radius=hh * 0.002, segments=1,
                        m=Matrix.Translation(base + Vector((0, my - hh * 0.004, mz - hh * 0.002))), mat=3)
    emats = [geo.flat_material(name + "_EyeWhite", (0.95, 0.94, 0.9), 0.15),
             geo.flat_material(name + "_Iris", a.get("eye_color") or (0.25, 0.45, 0.7), 0.2),
             geo.flat_material(name + "_Pupil", (0.01, 0.01, 0.01), 0.1),
             geo.flat_material(name + "_Mouth", (0.35, 0.08, 0.08), 0.5),
             geo.flat_material(name + "_Brow", [c * 0.8 for c in (a.get("hair_color") or (0.18, 0.11, 0.06))], 0.7)]
    if not stylised:
        emats[1] = iris_material(name + "_Iris", a.get("eye_color") or (0.3, 0.36, 0.4), er)
        sk0 = a.get("skin_color") or (0.86, 0.66, 0.52)
        emats += [cornea_material(name + "_Cornea"),
                  geo.material(name + "_Lips", "skin", (sk0[0] * 0.88, sk0[1] * 0.68, sk0[2] * 0.66), Hc * 0.3),
                  geo.material(name + "_Skin", "skin", sk0, Hc * 0.3)]
    eyes = geo.make_object(name + "_Face", extras, emats, (0, 0, 0), smooth_angle=60)
    made.append(eyes)
    if a["hair"] != "none":
        hb = bmesh.new()
        hs = (1.09 if a["hair"] == "short" else 1.13) if stylised else (1.035 if a["hair"] == "short" else 1.08)
        cap_y, cap_z, cap_d, cap_h = (hh * 0.04, hh * 0.07, hh * 0.92, hh * 0.84) if not stylised else (hh * 0.02, hh * 0.04, hh * 0.86, hh * 0.98)
        fr = Matrix.Translation(base + Vector((0, cap_y, hz + cap_z))) @ Matrix.Diagonal((head_w / 2 * hs, cap_d / 2 * hs, cap_h / 2 * hs, 1))
        bmesh.ops.create_uvsphere(hb, u_segments=20 if low else 40, v_segments=12 if low else 24, radius=1.0, matrix=fr)
        kill = []
        cz = hz + cap_z
        for v in hb.verts:
            ly = (v.co.y - base.y - cap_y) / (cap_d / 2 * hs)
            lz = (v.co.z - base.z - cz) / (cap_h / 2 * hs)
            back = -0.95 if a["hair"] == "long" else -0.45
            cut = 0.05 + (back - 0.05) * max(0.0, ly) ** 0.8 if ly >= 0 else 0.05 + 0.45 * min(1.0, -ly / 0.55) ** 1.5
            if lz < cut:
                kill.append(v)
        bmesh.ops.delete(hb, geom=kill, context="VERTS")
        bmesh.ops.solidify(hb, geom=hb.faces[:], thickness=hh * 0.03)
        hcol = a.get("hair_color") or (0.18, 0.11, 0.06)
        hair = geo.make_object(name + "_Hair", hb, [geo.material(name + "_Hair", "fabric", hcol, hh * 0.3)], (0, 0, 0), smooth_angle=70)
        made.append(hair)
        if not stylised and not low and a.get("strand_hair", True):
            # real hair: strands grown over the cap (which stays underneath as the scalp seen between them), combed down
            # and away from the crown, longer at the back for long hair
            import numpy as np
            from . import fur
            crown = np.array(base + Vector((0, hh * 0.08, hz + hh * 0.45)))
            hc = np.array(base + Vector((0, hh * 0.02, hz + hh * 0.04)))
            long_hair = a["hair"] == "long"
            hlen = Hc * (0.13 if long_hair else 0.028)

            def hair_len(pts, nrm):
                out = ((nrm * (pts - hc)).sum(1) > 0).astype(float)          # the outer surface only
                front = np.clip((hc[1] - pts[:, 1]) / (hh * 0.45), 0, 1)       # shorter towards the front hairline
                out *= 1.0 - 0.45 * front ** 2
                if long_hair:
                    back = np.clip((pts[:, 1] - hc[1]) / (hh * 0.4), -1, 1)
                    out *= 0.55 + 0.45 * (back + 1) / 2
                else:                     # a short cut tapers: fullest on top, cropped close low on the sides and back
                    out *= np.clip((pts[:, 2] - (hc[2] - hh * 0.05)) / (hh * 0.42), 0.22, 1.0)
                return out

            def hair_comb(pts, nrm):
                # swept back from the hairline and down at the sides and back, the way short and long hair is worn
                d = pts - crown
                front = pts[:, 1] < crown[1] - hh * 0.1
                d[:, 1] = np.abs(d[:, 1]) + hh * 0.35
                d[:, 2] = np.where(front, hh * 0.12, np.minimum(d[:, 2], 0) - hh * 0.15)
                return d / np.maximum(np.linalg.norm(d, axis=1)[:, None], 1e-9)

            hair_obj, nstr = fur.grow(hair, name + "_HairStrands", hlen, spacing=Hc * 0.0007, colour=hcol, length_fn=hair_len,
                                      comb_fn=hair_comb, lift=0.08 if long_hair else 0.2, gravity=0.8 if long_hair else 0.12,
                                      clump=0.55, curl=0.06, radius=Hc * 0.00009, points=10 if long_hair else 5, roughness=0.3,
                                      seed=a.get("seed", 0) if isinstance(a.get("seed"), int) else 0)
            made.append(hair_obj)
    if not stylised:
        # the fused head comes out about 0.92 of a head unit; scale it about the crown to a real head (crown to chin =
        # one unit), fading out across the neck so the join stays smooth
        _scale_head(made, base + Vector((0, hh * 0.02, z_top)), base.z + z_chin, hh, 1.08)
    # the triangle budget covers every part: the body gets what the face and hair leave
    extra_tris = sum(sum(len(p.vertices) - 2 for p in m.data.polygons) for m in made[1:] if m.type == "MESH")
    body_budget = max(600, a["max_tris"] - extra_tris) if a["max_tris"] else 0
    hems = not low
    # the hem cuts below add a few triangles along each cut line: leave room for them
    tris = decimate_to(ob, int(body_budget - 4 * body_budget ** 0.5) if (hems and body_budget) else body_budget)
    # colours
    sk = a.get("skin_color") or (0.86, 0.66, 0.52)
    zones = ["skin", "shirt", "trousers", "shoes"]
    zone_of = {"head": "skin", "neck": "skin", "hand": "skin", "skin_arm": "skin", "torso": "shirt", "sleeve": "shirt",
               "hips": "trousers", "legs": "trousers", "feet": "shoes"}
    raw_zone = [p.zone for p in P]
    for p in P:
        p.zone = zone_of[p.zone]
    mats = [geo.material(name + "_Skin", "skin", sk, Hc * 0.3),
            geo.material(name + "_Shirt", "fabric", a.get("shirt_color") or (0.16, 0.32, 0.62), Hc * 0.2),
            geo.material(name + "_Trousers", "fabric", a.get("trousers_color") or (0.36, 0.24, 0.14), Hc * 0.2),
            geo.material(name + "_Shoes", "leather", a.get("shoes_color") or (0.12, 0.08, 0.06), Hc * 0.2)]
    zone_paint(ob, P, zones, mats)
    # hems: clean garment edges at the neckline, sleeves, shirt hem and shoe tops, and clothes that sit on the skin
    hem_z = leg + hh * 0.42
    neck_z = z_sh + (hh * 0.02 if stylised else 0.048 * Hc / 1.75)
    neck_r = hh * (0.34 if stylised else 0.6)      # realistic: the tilted plane alone draws the neckline, a clean cut
    neck_n = Vector((0, -0.35, 1)).normalized()
    shoe_z = ankle * 1.6
    sleeve_len = (ua + fa) * 0.97 if sleeve >= 1 else (ua * min(1.0, sleeve / 0.55 * 0.6) if sleeve > 0 else 0.0)
    cuts = [(base + Vector((0, 0, hem_z)), (0, 0, 1), {"torso", "hips", "legs"}),
            (base + Vector((0, 0, neck_z)), neck_n, {"torso", "neck"}),
            (base + Vector((0, 0, shoe_z)), (0, 0, 1), {"legs", "feet"})]
    def arm_at(t):                     # the point and direction a distance t along the arm, past a bent elbow
        return (sh + down * t, down) if t <= ua else (elbow + fdown * (t - ua), fdown)

    def arm_t(qa):
        tu = (qa - sh).dot(down)
        tf = (qa - elbow).dot(fdown)
        return ua + tf if (tf > 0 and tu > ua * 0.8) else tu

    if sleeve_len > 0:
        for sx in (-1, 1):
            q, dv = arm_at(sleeve_len)
            cuts.append((base + Vector((sx * q.x, q.y, q.z)), (sx * dv.x, dv.y, dv.z), {"sleeve", "skin_arm"}))

    def classify(part, c):
        q = c - base
        if part in ("head", "hand"):
            return "skin"
        if part in ("torso", "neck") and (q - Vector((0, 0, neck_z))).dot(neck_n) > 0 and math.hypot(q.x, q.y) < neck_r:
            return "skin"
        if part == "neck":
            return "shirt"
        if part in ("sleeve", "skin_arm"):
            return "shirt" if arm_t(Vector((abs(q.x), q.y, q.z))) < sleeve_len else "skin"
        if part in ("torso", "hips") or (part == "legs" and not stylised and q.z > hem_z):
            return "shirt" if q.z > hem_z else "trousers"
        return "shoes" if q.z < shoe_z else "trousers"

    if hems:
        cut_hems(ob, P, raw_zone, cuts, classify, zones, {"shirt": Hc * 0.0028, "trousers": Hc * 0.0018, "shoes": Hc * 0.0012})
        tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
        if body_budget and tris > body_budget:
            tris = decimate_to(ob, body_budget)
    else:                      # low-poly: flat colour zones, every triangle kept for the shape
        tidy_zones(ob, 3)
    for poly in ob.data.polygons:
        poly.use_smooth = not a["flat_shading"]
    # rig
    out = {}
    if a["rig"]:
        from .tools_kits import run_tool
        B = []

        def bone(nm, h, t, parent=None):
            B.append({"name": nm, "head": list(base + Vector(h)), "tail": list(base + Vector(t)), "parent": parent})

        pel = (0, 0, leg + hh * 0.1)
        bone("root", (0, 0, 0), (0, -hh * 0.8, 0))          # on the floor between the feet: root motion, never skin
        bone("hips", pel, (0, 0, leg + hh * 0.55), "root")
        bone("spine", (0, 0, leg + hh * 0.55), (0, 0, chest_c), "hips")
        bone("chest", (0, 0, chest_c), (0, 0, z_sh), "spine")
        bone("neck", (0, 0, z_sh), (0, 0, z_chin + hh * 0.1), "chest")
        bone("head", (0, 0, z_chin + hh * 0.1), (0, 0, z_top), "neck")
        for side, sx in (("L", 1), ("R", -1)):
            m = Vector((sx, 1, 1))

            def M(v):
                return (v.x * sx, v.y, v.z)
            bone("shoulder.%s" % side, (sx * hh * 0.15, 0, z_sh - hh * 0.05), M(sh), "chest")
            bone("upper_arm.%s" % side, M(sh), M(elbow), "shoulder.%s" % side)
            bone("forearm.%s" % side, M(elbow), M(wrist), "upper_arm.%s" % side)
            bone("hand.%s" % side, M(wrist), M(wrist + fdown * hand), "forearm.%s" % side)
            bone("thigh.%s" % side, M(hip), M(kn), "hips")
            bone("shin.%s" % side, M(kn), M(an), "thigh.%s" % side)
            bone("foot.%s" % side, M(an), (sx * an.x, an.y - footL * 0.75, ankle * 0.5), "shin.%s" % side)
        centre_joints(ob, B, ("forearm", "hand", "shin", "foot"))
        rr = run_tool("armature_create", {"name": name + "_Rig", "bones": B})
        arm = bpy.data.objects[rr["object"]]
        arm.data.bones["root"].use_deform = False
        bind = run_tool("armature_bind", {"object": ob.name, "armature": arm.name, "method": "smooth"})
        from .tools_ready import fix_skin
        fix_skin(ob, arm, 4)                        # 4 influences, no cross-side weights: what glTF and engines keep
        for x in made[1:]:
            if x.type == "MESH":
                rigid_skin(x, arm, "head")
            else:                                   # hair strands ride on the head bone
                mw_x = x.matrix_world.copy()
                x.parent = arm
                x.parent_type = "BONE"
                x.parent_bone = "head"
                core.view_layer().update()
                x.matrix_world = mw_x
        out["armature"] = arm.name
        out["bones"] = len(B)
        out["bind"] = bind.get("method")
        if a["walk"]:
            run_tool("walk_cycle", {"armature": arm.name, "cycle_frames": a["walk_frames"]})
            out["walk_frames"] = a["walk_frames"]
        made.append(arm)
    core.set_active(ob)
    lo, hi = core.world_bbox([m for m in made if m.type == "MESH"])
    total = sum(sum(len(p.vertices) - 2 for p in m.data.polygons) for m in made if m.type == "MESH")
    out.update({"objects": [m.name for m in made], "body": ob.name, "body_tris": tris, "total_tris": total, "dimensions": rnd(hi - lo),
                "lowest_z": round(lo.z, 4), "heads_tall": k,
                "note": "Front is -Y. Body colours by zone (skin, shirt, trousers, shoes). Pose bones by name: upper_arm.L, thigh.R, head..."})
    return out


# ------------------------------------------------------------------------------------------------------------ creature
@tool("create_creature")
def create_creature(a):
    name = a["name"]
    plan = a["body_plan"]
    Ls = a.get("size")
    base = Vector(a["location"])
    rng = random.Random(a["seed"])
    if plan == "quadruped" and a.get("size") is None:
        from .quadruped import DEFAULT_LENGTH
        Ls = DEFAULT_LENGTH.get(a.get("species") or "dog", 0.85)        # life size for the species
    elif Ls is None:
        Ls = 0.12
    P = []
    eyes_at = []
    mouth = []
    if plan == "toad":
        # sitting amphibian, length Ls (nose to rump), front at -Y
        L = Ls
        W = L * 0.78
        Hb = L * 0.42
        P += [S("body", (0, L * 0.06, Hb * 0.62), (W, L * 0.82, Hb * 0.9)),
              S("body", (0, -L * 0.2, Hb * 0.72), (W * 0.86, L * 0.5, Hb * 0.72)),         # head
              S("body", (0, -L * 0.36, Hb * 0.6), (W * 0.62, L * 0.28, Hb * 0.42)),        # snout
              S("body", (0, L * 0.02, Hb * 0.36), (W * 0.92, L * 0.66, Hb * 0.52))]        # belly
        # eye bulges and brow ridges
        for sx in (-1, 1):
            ec = Vector((sx * W * 0.24, -L * 0.22, Hb * 1.04))
            P.append(S("body", ec - Vector((0, 0, Hb * 0.06)), (L * 0.2, L * 0.2, L * 0.17)))
            P.append(S("body", ec + Vector((sx * L * 0.01, L * 0.015, L * 0.07)), (L * 0.21, L * 0.13, L * 0.06), rot=(0, sx * 18, 0)))
            eyes_at.append((ec + Vector((0, -L * 0.012, L * 0.02)), L * 0.072, Vector((sx * 0.65, -0.65, 0.42))))
            # parotoid gland behind each eye
            P.append(S("body", (sx * W * 0.3, -L * 0.04, Hb * 0.98), (L * 0.18, L * 0.22, L * 0.1), rot=(0, sx * 25, 0)))
        # folded back legs: thigh out and back, shin forward, webbed foot
        for sx in (-1, 1):
            hipp = Vector((sx * W * 0.36, L * 0.3, Hb * 0.42))
            kn = Vector((sx * W * 0.62, L * 0.12, Hb * 0.34))
            an = Vector((sx * W * 0.46, L * 0.42, Hb * 0.12))
            P += [Cap("legs", hipp, kn, L * 0.11, L * 0.075), Cap("legs", kn, an, L * 0.07, L * 0.045),
                  S("legs", (sx * W * 0.5, L * 0.24, Hb * 0.06), (L * 0.2, L * 0.3, L * 0.06), rot=(0, 0, sx * -25))]
            for tdeg in (-35, -5, 25):
                d = Vector((math.sin(math.radians(tdeg)) * sx, -math.cos(math.radians(tdeg)), 0))
                st = Vector((sx * W * 0.5, L * 0.12, Hb * 0.05))
                P.append(Cap("legs", st, st + d * L * 0.17, L * 0.022, L * 0.03))
            # front legs
            sh = Vector((sx * W * 0.3, -L * 0.12, Hb * 0.5))
            el = Vector((sx * W * 0.4, -L * 0.2, Hb * 0.25))
            wr = Vector((sx * W * 0.38, -L * 0.3, Hb * 0.05))
            P += [Cap("legs", sh, el, L * 0.065, L * 0.05), Cap("legs", el, wr, L * 0.05, L * 0.035)]
            for tdeg in (-30, 0, 30):
                d = Vector((math.sin(math.radians(tdeg)) * sx, -math.cos(math.radians(tdeg)), 0))
                P.append(Cap("legs", wr, wr + d * L * 0.09, L * 0.018, L * 0.022))
        # warts on the back: small bumps scattered over the upper body (mirrored)
        for _ in range(a["bumps"]):
            u = rng.uniform(-0.15, 1.0)
            ang = rng.uniform(0.15, 1.45)
            yy = -L * 0.25 + L * 0.65 * (u + 0.15) / 1.15
            rad = rng.uniform(0.01, 0.024) * L
            x = math.cos(ang) * W * 0.42
            z = Hb * 0.62 + math.sin(ang) * Hb * 0.44
            x -= math.cos(ang) * rad * 0.7
            z -= math.sin(ang) * rad * 0.7
            p = S("body", (x, yy, z), (rad * 2, rad * 2, rad * 1.5))
            P += [p, mx(p)]
        mouth = [Vector((sx * W * 0.4 * math.sin(math.pi / 2 * i / 8), -L * 0.47 + L * 0.27 * (1 - math.cos(math.pi / 2 * i / 8)), Hb * 0.5))
                 for sx in (-1,) for i in range(8, -1, -1)] + \
                [Vector((W * 0.4 * math.sin(math.pi / 2 * i / 8), -L * 0.47 + L * 0.27 * (1 - math.cos(math.pi / 2 * i / 8)), Hb * 0.5)) for i in range(1, 9)]
        top = a.get("color") or (0.32, 0.45, 0.16)
        belly = a.get("belly_color") or (0.86, 0.82, 0.6)
        spots = a.get("spot_color") or tuple(max(0, c * 0.55) for c in top)
        belly_fn = lambda p, n: (0.6 - (p.z - base.z) / (Hb * 0.9) + max(0.0, -n.z) * 0.6) * 1.6  # noqa: E731
        size_ref = L
    elif plan == "quadruped":
        from . import quadruped
        L = Ls
        Q = quadruped.build(a, L, rng)
        P = Q["P"]
        eyes_at = Q["eyes_at"]
        mouth = Q["mouth"]
        size_ref = L
    else:
        raise ToolError("BAD_ARGUMENT", "unknown body_plan %r" % plan)
    for p in P:
        if p.kind == "sphere":
            p.k["center"] = p.k["center"] + base
        else:
            p.k["start"] = p.k["start"] + base
            p.k["end"] = p.k["end"] + base
    if plan == "quadruped":
        voxel = a.get("voxel_size") or size_ref / 190
        ob = quadruped.fuse_with_shells(name, P, Q["shells"], voxel, 2)
        if not a.get("fur", True):          # with real strands the skin stays smooth under them
            quadruped.tuft(ob, base, Q["fur"], size_ref, Q["fur_region"])
    else:
        voxel = a.get("voxel_size") or size_ref / 150
        ob = fuse(name, P, voxel, 2, base)
    # mouth: press a groove along the mouth line
    if mouth:
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.normal_update()
        pts = [base + m for m in mouth]
        wid = size_ref * (0.018 if plan == "toad" else 0.006)
        depth = size_ref * (0.014 if plan == "toad" else 0.005)
        lo_m = Vector([min(p[i] for p in pts) - wid * 2.5 for i in range(3)])
        hi_m = Vector([max(p[i] for p in pts) + wid * 2.5 for i in range(3)])
        for v in bm.verts:
            c = v.co
            if not (lo_m.x < c.x < hi_m.x and lo_m.y < c.y < hi_m.y and lo_m.z < c.z < hi_m.z):
                continue
            d = min(((v.co - (a0 + (b0 - a0) * max(0.0, min(1.0, (v.co - a0).dot(b0 - a0) / max(1e-12, (b0 - a0).length_squared))))).length)
                    for a0, b0 in zip(pts, pts[1:]))
            if d < wid * 2.5:
                v.co -= v.normal * depth * math.exp(-(d / wid) ** 2)
        bm.to_mesh(ob.data)
        bm.free()
    tris = decimate_to(ob, a["max_tris"], keep_normals=True)
    if plan == "quadruped":
        quadruped.paint_coat(ob, base, Q["colour"])
        ob.data.materials.append(quadruped.coat_material(name + "_Coat", a.get("roughness") or Q["rough"], size_ref))
    else:
        belly_attribute(ob, belly_fn)
        ob.data.materials.append(gradient_material(name + "_Skin", top, belly, spots, rough=a.get("roughness") or 0.45, bump=0.5,
                                                   scale=size_ref))
    for poly in ob.data.polygons:
        poly.use_smooth = True
    made = [ob]
    if plan == "quadruped":
        # glossy dark nose
        nm = geo.flat_material(name + "_Nose", (0.03, 0.025, 0.025), 0.25)
        ob.data.materials.append(nm)
        nose = [p for p in P if p.zone == "nose"]
        for poly in ob.data.polygons:
            c = ob.matrix_world @ poly.center
            if any(p.dist(c) < size_ref * 0.004 for p in nose):
                poly.material_index = 1
    extras = bmesh.new()
    pupil = "slit" if plan == "toad" else Q["pupil"]
    bvh = geo.bvh_of(ob)
    for c, r, look in eyes_at:
        cc = place_on(bvh, base + c, look, r, 0.45 if plan == "toad" else 0.6, size_ref * 0.5)
        eye(extras, cc, r, look, 1, pupil=pupil, iris=0.86 if plan == "toad" else 0.78, mat_cornea=3)
    iris = a.get("eye_color") or ((0.85, 0.6, 0.12) if plan == "toad" else Q["iris"])
    # animals show almost no white: a dark rim round the iris reads as the eye line
    emats = [geo.flat_material(name + "_EyeWhite", (0.2, 0.15, 0.05) if plan == "toad" else (0.06, 0.04, 0.03), 0.1),
             iris_material(name + "_Iris", iris, eyes_at[0][1] if eyes_at else size_ref * 0.03),
             geo.flat_material(name + "_Pupil", (0.01, 0.01, 0.01), 0.05),
             cornea_material(name + "_Cornea")]
    eyes = geo.make_object(name + "_Eyes", extras, emats, (0, 0, 0), smooth_angle=60)
    eyes.parent = ob
    eyes.matrix_parent_inverse = ob.matrix_world.inverted()
    made.append(eyes)
    fur_obj, strands = None, 0
    if plan == "quadruped" and a.get("fur", True):
        from . import fur
        Q["eyes_at"] = [(c, r, look) for c, r, look in eyes_at]
        length_fn, comb_fn = quadruped.fur_fields(Q, size_ref, base)
        flen = a.get("fur_length") or size_ref * quadruped.FUR_LENGTH[Q["species"]]
        fur_obj, strands = fur.grow(ob, name + "_Fur", flen, spacing=size_ref * 0.0024 * (a.get("fur_density") or 1.0) ** -0.5,
                                    colour_attribute="coat", length_fn=length_fn, comb_fn=comb_fn, skip_materials=(1,),
                                    seed=int(a.get("seed") or 0), lift=0.28, gravity=0.25, clump=0.4, curl=0.08,
                                    radius=size_ref * 0.00042, roughness=0.34 if Q["species"] != "bear" else 0.45)
    lo, hi = core.world_bbox(made)
    shift = base.z - lo.z
    for o in (ob,):
        o.location.z += shift
    core.view_layer().update()
    lo, hi = core.world_bbox(made)
    rig_out = {}
    if plan == "quadruped" and a.get("rig"):
        rig_out = _rig_quadruped(ob, Q, base + Vector((0, 0, shift)), made, fur_obj, a)
    core.set_active(ob)
    total = sum(sum(len(p.vertices) - 2 for p in m.data.polygons) for m in made if m.type == "MESH")
    out = {"objects": [m.name for m in made], "body": ob.name, "body_plan": plan, "body_tris": tris, "total_tris": total,
           "dimensions": rnd(hi - lo), "lowest_z": round(lo.z, 4),
           "note": "One fused skin, symmetric, with a smooth belly colour and mottled top. Front is -Y."}
    if fur_obj is not None:
        out["objects"].append(fur_obj.name)
        out["fur"] = {"object": fur_obj.name, "strands": strands, "length": round(flen, 4)}
    out.update(rig_out)
    if plan == "quadruped":
        out["species"] = a.get("species") or "dog"
        J = Q["legs"][0]
        out["shoulder_height"] = round(float(J["shoulder"].z + Q["dz"] * 0.45 + shift), 3)
        ob["mf_species"] = out["species"]
        out["note"] = ("One fused skin, symmetric, front is -Y, paws on the ground. Coat colours and markings are painted in the "
                       "'coat' colour attribute (texture_bake turns them into an image for export). The tail is part of the "
                       "skin and adds to the length.")
    return out


def _section_mid(bvh, p, axis, reach):
    """Middle of the solid interval of the mesh that contains p (or is nearest to it) along one axis."""
    from mathutils import Vector
    d = Vector(axis)
    start = p - d * reach
    hits, o, travelled = [], start.copy(), 0.0
    while travelled < 2 * reach and len(hits) < 24:
        loc, nrm, _, dist = bvh.ray_cast(o, d, 2 * reach - travelled)
        if loc is None:
            break
        hits.append(((loc - start).dot(d), nrm.dot(d) < 0))      # True = entering the solid
        travelled += dist + 1e-5
        o = loc + d * 1e-5
    spans, enter = [], None
    for t, entering in hits:
        if entering:
            enter = t
        elif enter is not None:
            spans.append((enter, t))
            enter = None
    if not spans:
        return None
    tp = reach
    best = min(spans, key=lambda sp: 0 if sp[0] <= tp <= sp[1] else min(abs(sp[0] - tp), abs(sp[1] - tp)))
    if not (best[0] <= tp <= best[1]) and min(abs(best[0] - tp), abs(best[1] - tp)) > reach * 0.5:
        return None
    return start + d * ((best[0] + best[1]) / 2)


def centre_joints(ob, B, names):
    """Move limb joints to the middle of the limb's cross-section (left-right, then front-back), so each bends around
    its real centre. The body is built from capsules and then merged and smoothed, which moves its surface away from the
    lines the capsules were placed on; a joint left on the old line can end up at the skin or outside it."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    dg = bpy.context.evaluated_depsgraph_get()
    bvh = BVHTree.FromObject(ob, dg)
    if bvh is None:
        return 0
    byname = {b["name"]: b for b in B}
    moved = 0
    for b in B:
        if b["name"].split(".")[0] not in names or not b.get("parent"):
            continue
        par = byname.get(b["parent"])
        h = Vector(b["head"])
        seg = max(1e-4, (Vector(par["tail"]) - Vector(par["head"])).length) if par else 0.1
        reach = seg * 0.6
        inv = ob.matrix_world.inverted()
        q = inv @ h
        for axis in ((1, 0, 0), (0, 1, 0)):
            m = _section_mid(bvh, q, axis, reach)
            if m is not None:
                q = m
        new = ob.matrix_world @ q
        delta = new - h
        if delta.length < 1e-5 or delta.length > seg * 0.5:
            continue
        b["head"] = list(new)
        if par and (Vector(par["tail"]) - h).length < 1e-5:
            par["tail"] = list(new)
        if b["name"].split(".")[0] == "hand":
            b["tail"] = list(Vector(b["tail"]) + delta)
        moved += 1
    return moved


def _rig_quadruped(ob, Q, off, made, fur_obj, a):
    """Armature for a four-legged animal, skinned with clean weights, and an optional walk or trot."""
    from . import quadruped
    from .tools_kits import run_tool
    from .tools_ready import fix_skin
    B = quadruped.rig_bones(Q, off)
    centre_joints(ob, B, ("forearm", "front_paw", "shin", "hind_paw"))
    rr = run_tool("armature_create", {"name": ob.name + "_Rig", "bones": B})
    arm = bpy.data.objects[rr["object"]]
    arm.data.bones["root"].use_deform = False      # the floor root carries the whole rig (root motion), never skin
    bind = run_tool("armature_bind", {"object": ob.name, "armature": arm.name, "method": "smooth"})
    fix_skin(ob, arm, 4)
    for x in made:
        if x is ob or x.type != "MESH":
            continue
        if x.name.endswith("_Eyes"):
            rigid_skin(x, arm, "head")
    out = {"armature": arm.name, "bones": len(B), "bind": bind.get("method")}
    if fur_obj is not None:
        out["fur_follows_skin"] = _fur_follow(fur_obj, ob)
    made.append(arm)
    if a.get("walk"):
        out["gait"] = quadruped.animate_gait(arm, a.get("gait") or "walk", int(a.get("walk_frames") or 32))
    return out


def _fur_follow(fur_obj, skin):
    """Make strand fur ride on the skin as it deforms: Blender's Deform Curves on Surface needs each curve's surface UV
    and a rest position on the skin. Returns True when it is set up."""
    try:
        me = skin.data
        if not me.uv_layers:
            core.set_active(skin)
            bpy.ops.object.mode_set(mode="EDIT")
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.004)
            bpy.ops.object.mode_set(mode="OBJECT")
        skin.add_rest_position_attribute = True
        hc = fur_obj.data
        hc.surface = skin
        hc.surface_uv_map = me.uv_layers.active.name
        # surface UV of each strand root: closest point on the skin, interpolated from the loop UVs there
        from mathutils.bvhtree import BVHTree
        import numpy as np
        me.calc_loop_triangles()
        uvl = me.uv_layers.active.data
        verts = [v.co for v in me.vertices]
        tris = [tuple(t.vertices) for t in me.loop_triangles]
        bvh = BVHTree.FromPolygons(verts, tris)
        inv = skin.matrix_world.inverted() @ fur_obj.matrix_world
        n = len(hc.curves)
        first = np.empty(n, dtype=np.int32)
        hc.curves.foreach_get("first_point_index", first) if hasattr(hc.curves[0], "first_point_index") else None
        pos = np.empty(len(hc.points) * 3, dtype=np.float32)
        hc.points.foreach_get("position", pos)
        pos = pos.reshape(-1, 3)
        offs = np.empty(n + 1, dtype=np.int32)
        hc.curve_offset_data.foreach_get("value", offs)
        uvs = np.zeros((n, 2), dtype=np.float32)
        lt = me.loop_triangles
        from mathutils.geometry import barycentric_transform
        for i in range(n):
            p = inv @ Vector(pos[offs[i]])
            loc, _nrm, ti, _d = bvh.find_nearest(p)
            if loc is None:
                continue
            t = lt[ti]
            a_, b_, c_ = (verts[j] for j in t.vertices)
            u = [uvl[l].uv for l in t.loops]
            w = barycentric_transform(loc, a_, b_, c_, Vector((u[0].x, u[0].y, 0)), Vector((u[1].x, u[1].y, 0)), Vector((u[2].x, u[2].y, 0)))
            uvs[i] = (w.x, w.y)
        att = hc.attributes.get("surface_uv_coordinate") or hc.attributes.new("surface_uv_coordinate", "FLOAT2", "CURVE")
        att.data.foreach_set("vector", uvs.ravel())
        ng = bpy.data.node_groups.new(fur_obj.name + "_FollowSkin", "GeometryNodeTree")
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        gi = ng.nodes.new("NodeGroupInput")
        go = ng.nodes.new("NodeGroupOutput")
        dn = ng.nodes.new("GeometryNodeDeformCurvesOnSurface")
        ng.links.new(gi.outputs[0], dn.inputs[0])
        ng.links.new(dn.outputs[0], go.inputs[0])
        md = fur_obj.modifiers.new("Follow skin", "NODES")
        md.node_group = ng
        return True
    except Exception as e:                      # noqa: BLE001 - fur still renders, it just does not follow the rig
        print("ModelForge: fur cannot follow the rig:", e)
        return False


def _scale_head(objs, pivot, z_chin, hh, f):
    """Scale everything above the neck about `pivot` by f, blending to no change between just under the chin and the
    neck's middle. Works on meshes and hair curves (world space)."""
    import numpy as np
    lo, hi = z_chin - hh * 0.3, z_chin + hh * 0.08
    pv = np.array(pivot)

    def move(P):
        w = np.clip((P[:, 2] - lo) / (hi - lo), 0.0, 1.0)
        w = w * w * (3 - 2 * w)
        return pv + (P - pv) * (1 + (f - 1) * w)[:, None]
    for o in objs:
        M = np.array(o.matrix_world)
        Mi = np.linalg.inv(M)
        if o.type == "MESH":
            n = len(o.data.vertices)
            co = np.empty(n * 3)
            o.data.vertices.foreach_get("co", co)
            co = co.reshape(-1, 3)
            W = co @ M[:3, :3].T + M[:3, 3]
            W = move(W)
            o.data.vertices.foreach_set("co", (W @ Mi[:3, :3].T + Mi[:3, 3]).ravel())
            o.data.update()
        elif o.type == "CURVES":
            pos = o.data.attributes["position"]
            n = len(pos.data)
            co = np.empty(n * 3, dtype=np.float32)
            pos.data.foreach_get("vector", co)
            co = co.reshape(-1, 3).astype(np.float64)
            W = move(co @ M[:3, :3].T + M[:3, 3])
            pos.data.foreach_set("vector", (W @ Mi[:3, :3].T + Mi[:3, 3]).astype(np.float32).ravel())
            o.data.update_tag()
