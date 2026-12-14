"""Geometry and assembly helpers shared by the part kits: rounded boxes, lathes, swept tubes, lofts, mounting a part
on another object's surface, finished materials, and making objects from bmesh with clean shading.

Every builder writes into a bmesh in local space and tags the faces it made with a material index, so a kit can build
a whole multi-material part in one mesh. Parts are built facing +Z ("outward"), and mount() turns that onto a surface.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from . import checkpoints, core
from .core import ToolError

SIDES = {"front": Vector((0, -1, 0)), "back": Vector((0, 1, 0)), "left": Vector((-1, 0, 0)), "right": Vector((1, 0, 0)),
         "top": Vector((0, 0, 1)), "bottom": Vector((0, 0, -1))}


# ------------------------------------------------------------------------------------------------------------ tracking
class Track:
    """with Track(bm, mat) as t: ...  -> faces made inside get material index mat; t.faces / t.verts list them."""

    def __init__(self, bm, mat=None, smooth=None):
        self.bm, self.mat, self.smooth = bm, mat, smooth

    def __enter__(self):
        self.f0 = set(self.bm.faces)
        self.v0 = set(self.bm.verts)
        return self

    def __exit__(self, *exc):
        self.faces = [f for f in self.bm.faces if f not in self.f0]
        self.verts = [v for v in self.bm.verts if v not in self.v0]
        for f in self.faces:
            if self.mat is not None:
                f.material_index = self.mat
            if self.smooth is not None:
                f.smooth = self.smooth
        return False


def transform(bm, verts, m):
    bmesh.ops.transform(bm, matrix=m, verts=list(verts))


# ------------------------------------------------------------------------------------------------------------ builders
def rounded_box(bm, size, radius=0.0, edge_radius=None, segments=3, m=None, mat=0, taper=0.0):
    """A box of size (x, y, z) centred on the origin, vertical edges rounded by radius and the top and bottom edges by
    edge_radius (default: the same). taper narrows the top by that fraction. Returns the new verts."""
    sx, sy, sz = size
    er = radius if edge_radius is None else edge_radius
    with Track(bm, mat, True) as t:
        r = bmesh.ops.create_cube(bm, size=1.0)
        vs = r["verts"]
        bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=vs)
        if taper:
            for v in vs:
                if v.co.z > 0:
                    v.co.x *= (1 - taper)
                    v.co.y *= (1 - taper)
        lim = min(sx, sy) / 2 * 0.98
        if radius > 1e-6:
            es = [e for e in {e for v in vs for e in v.link_edges} if abs((e.verts[0].co - e.verts[1].co).normalized().z) > 0.7]
            bmesh.ops.bevel(bm, geom=es, offset=min(radius, lim), offset_type="OFFSET", segments=segments, profile=0.5,
                            affect="EDGES", clamp_overlap=True)
        if er > 1e-6:
            bm.normal_update()
            fs = {f for v in bm.verts if v not in t.v0 for f in v.link_faces}
            es = set()
            for f in fs:
                if abs(f.normal.z) > 0.99:
                    for e in f.edges:
                        if all(abs(lf.normal.z) < 0.99 for lf in e.link_faces if lf is not f):
                            es.add(e)
            bmesh.ops.bevel(bm, geom=list(es), offset=min(er, sz / 2 * 0.98, lim), offset_type="OFFSET", segments=segments,
                            profile=0.5, affect="EDGES", clamp_overlap=True)
    if m is not None:
        transform(bm, t.verts, m)
    return t.verts


def lathe(bm, prof, seg, m=None, mat=0, smooth=True, cap=True, wobble=None):
    """Revolve (radius, z) points around the Z axis. wobble(theta) -> radius factor makes flutes or knurling."""
    with Track(bm, mat, smooth) as t:
        rings = []
        for r, z in prof:
            if r <= 1e-9:
                rings.append([bm.verts.new((0.0, 0.0, z))])
            else:
                ring = []
                for j in range(seg):
                    th = 2 * math.pi * j / seg
                    k = wobble(th) if wobble else 1.0
                    ring.append(bm.verts.new((r * k * math.cos(th), r * k * math.sin(th), z)))
                rings.append(ring)
        for a, b in zip(rings, rings[1:]):
            for j in range(seg):
                k = (j + 1) % seg
                if len(a) == 1 and len(b) == 1:
                    continue
                vs = [a[0], b[j], b[k]] if len(a) == 1 else ([a[j], a[k], b[0]] if len(b) == 1 else [a[j], a[k], b[k], b[j]])
                try:
                    bm.faces.new(vs)
                except ValueError:
                    pass
        if cap:
            for ring, up in ((rings[0], False), (rings[-1], True)):
                if len(ring) > 2:
                    try:
                        f = bm.faces.new(ring if up else list(reversed(ring)))
                        f.smooth = False
                    except ValueError:
                        pass
    bmesh.ops.recalc_face_normals(bm, faces=t.faces)
    if m is not None:
        transform(bm, t.verts, m)
    return t.verts


def frames_along(pts):
    """Rotation-minimising frames (tangent, normal, binormal) along a polyline."""
    pts = [Vector(p) for p in pts]
    tans = []
    for i in range(len(pts)):
        a = pts[max(0, i - 1)]
        b = pts[min(len(pts) - 1, i + 1)]
        tans.append((b - a).normalized())
    ref = Vector((0, 0, 1)) if abs(tans[0].z) < 0.9 else Vector((1, 0, 0))
    n = (ref - tans[0] * ref.dot(tans[0])).normalized()
    out = []
    for i, tg in enumerate(tans):
        if i:
            n = (n - tg * n.dot(tg)).normalized()
        out.append((tg, n, tg.cross(n)))
    return out


def tube(bm, pts, radius, seg=12, m=None, mat=0, caps=True, radii=None, section=None):
    """Sweep a circle (or a section [(u, v), ...] in the normal plane) along points. radii varies the size per point."""
    pts = [Vector(p) for p in pts]
    fr = frames_along(pts)
    sec = section or [(math.cos(2 * math.pi * j / seg), math.sin(2 * math.pi * j / seg)) for j in range(seg)]
    with Track(bm, mat, True) as t:
        rings = []
        for i, (p, (tg, n, b)) in enumerate(zip(pts, fr)):
            r = radii[i] if radii else radius
            rings.append([bm.verts.new(p + n * (u * r) + b * (v * r)) for u, v in sec])
        k = len(sec)
        for a, c in zip(rings, rings[1:]):
            for j in range(k):
                try:
                    bm.faces.new([a[j], a[(j + 1) % k], c[(j + 1) % k], c[j]])
                except ValueError:
                    pass
        if caps:
            for ring, rev in ((rings[0], True), (rings[-1], False)):
                try:
                    bm.faces.new(list(reversed(ring)) if rev else ring)
                except ValueError:
                    pass
    bmesh.ops.recalc_face_normals(bm, faces=t.faces)
    if m is not None:
        transform(bm, t.verts, m)
    return t.verts


def loft(bm, loops, mat=0, cap_start=True, cap_end=True, smooth=True):
    """Join closed loops of equal length (lists of 3D points) into a skin, optionally capping the ends."""
    with Track(bm, mat, smooth) as t:
        rings = [[bm.verts.new(Vector(p)) for p in loop] for loop in loops]
        k = len(rings[0])
        for a, c in zip(rings, rings[1:]):
            for j in range(k):
                try:
                    bm.faces.new([a[j], a[(j + 1) % k], c[(j + 1) % k], c[j]])
                except ValueError:
                    pass
        for ring, use in ((rings[0], cap_start), (rings[-1], cap_end)):
            if use:
                c = sum((v.co for v in ring), Vector()) / len(ring)
                mid = bm.verts.new(c)
                for j in range(k):
                    try:
                        bm.faces.new([ring[j], ring[(j + 1) % k], mid])
                    except ValueError:
                        pass
    bmesh.ops.recalc_face_normals(bm, faces=t.faces)
    return t.verts


def prism(bm, outline, depth, m=None, mat=0, bevel=0.0, segments=2):
    """Extrude a 2D outline [(x, y), ...] (counter-clockwise) from z=0 to z=depth, optionally bevelling its edges."""
    with Track(bm, mat, False) as t:
        bot = [bm.verts.new((x, y, 0.0)) for x, y in outline]
        top = [bm.verts.new((x, y, depth)) for x, y in outline]
        n = len(outline)
        bm.faces.new(list(reversed(bot)))
        bm.faces.new(top)
        for j in range(n):
            bm.faces.new([bot[j], bot[(j + 1) % n], top[(j + 1) % n], top[j]])
        if bevel > 1e-6:
            es = list({e for v in top + bot for e in v.link_edges})
            bmesh.ops.bevel(bm, geom=es, offset=bevel, offset_type="OFFSET", segments=segments, profile=0.5, affect="EDGES", clamp_overlap=True)
    bmesh.ops.recalc_face_normals(bm, faces=t.faces)
    if m is not None:
        transform(bm, t.verts, m)
    return t.verts


def superellipse(cx, cz, hw, hh, n=4.0, count=32, start=-math.pi / 2):
    """Points of a rounded rectangle (superellipse of exponent n) in the XZ plane."""
    out = []
    for j in range(count):
        th = start + 2 * math.pi * j / count
        c, s = math.cos(th), math.sin(th)
        out.append((cx + hw * math.copysign(abs(c) ** (2.0 / n), c), cz + hh * math.copysign(abs(s) ** (2.0 / n), s)))
    return out


def rounded_rect(w, h, r, per_corner=6):
    """Counter-clockwise outline of a w x h rectangle centred on the origin with corner radius r."""
    r = max(0.0, min(r, w / 2 * 0.999, h / 2 * 0.999))
    if r < 1e-6:
        return [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]
    out = []
    for cx, cy, a0 in ((w / 2 - r, -h / 2 + r, -90), (w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180)):
        for i in range(per_corner + 1):
            a = math.radians(a0 + 90.0 * i / per_corner)
            out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


# ------------------------------------------------------------------------------------------------------------ objects
def material(name, preset, color=None, size=1.0, axis="z", bump=1.0):
    """A finished material from tools_looks, made once per name (later kits with the same name share it)."""
    from . import tools_looks as looks
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        checkpoints.note_new("materials", mat.name)
        looks._build(mat, preset, list(color) if color else looks.PRESETS[preset][0], 1.0 / max(1e-4, size), axis, bump, 0.0)
    return mat


def flat_material(name, color, roughness=0.5, metallic=0.0, emission=0.0):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        checkpoints.note_new("materials", mat.name)
        mat.use_nodes = True
        b = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        lin = core.to_linear(list(color)[:3] + [1.0])
        b.inputs["Base Color"].default_value = lin
        b.inputs["Roughness"].default_value = roughness
        b.inputs["Metallic"].default_value = metallic
        if emission:
            for key in ("Emission Color", "Emission"):
                if key in b.inputs:
                    b.inputs[key].default_value = lin
                    break
            if "Emission Strength" in b.inputs:
                b.inputs["Emission Strength"].default_value = emission
        mat.diffuse_color = lin
    return mat


def make_object(name, bm, mats, location=(0, 0, 0), smooth_angle=35.0, weld=1e-5, collection=None):
    """Turn a bmesh into a linked object with the given materials, welded, normals outward, auto-smoothed."""
    if weld:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    lim = math.radians(smooth_angle)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        if len(e.link_faces) == 2:
            e.smooth = e.calc_face_angle(0.0) <= lim
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for mt in mats:
        me.materials.append(mt)
    ob = bpy.data.objects.new(name, me)
    (collection or core.scene().collection).objects.link(ob)
    ob.location = location
    return ob


def soften(ob, width, segments=2, angle_deg=30.0, weighted=True):
    """Real edges are never razor-sharp: an angle-limited Bevel modifier (hardened normals) and, last, Weighted
    Normals so flat faces shade flat. Non-destructive, like an artist's stack."""
    if width > 1e-6 and not any(m.type == "BEVEL" for m in ob.modifiers):
        b = ob.modifiers.new("Bevel", "BEVEL")
        b.width = width
        b.segments = segments
        b.limit_method = "ANGLE"
        b.angle_limit = math.radians(angle_deg)
        b.use_clamp_overlap = True
        b.harden_normals = True
    if weighted and not any(m.type == "WEIGHTED_NORMAL" for m in ob.modifiers):
        w = ob.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
        w.keep_sharp = True
        w.weight = 100          # the biggest face wins outright: flat faces shade flat
    return ob


def kit_collection(name):
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
        core.scene().collection.children.link(coll)
    return coll


def bvh_of(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    mw = ob.matrix_world
    verts = [mw @ v.co for v in me.vertices]
    polys = [tuple(p.vertices) for p in me.polygons]
    ev.to_mesh_clear()
    if not polys:
        raise ToolError("NOT_A_SURFACE", "%r has no faces to put anything on" % ob.name)
    return BVHTree.FromPolygons(verts, polys)


def world_verts(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    mw = ob.matrix_world
    out = [mw @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    return out


def frame_from_normal(n, up_hint=None):
    """Columns x, y, n: local +Z becomes the normal, local +Y points up the surface (or toward the back on a top face)."""
    n = Vector(n).normalized()
    up = Vector(up_hint) if up_hint is not None else (Vector((0, 0, 1)) if abs(n.z) < 0.95 else Vector((0, 1, 0)))
    x = up.cross(n)
    if x.length < 1e-6:
        x = Vector((1, 0, 0)).cross(n)
    x.normalize()
    y = n.cross(x).normalized()
    return Matrix((x, y, n)).transposed()


def mount(target, side="front", at=(0.5, 0.5), offset=0.0, normal_mode="surface"):
    """Where a part goes on target: (location, 4x4 matrix with local +Z along the surface normal).

    at is (u, v) on that side of target's bounding box: u left to right as seen from that side, v bottom to top
    (on the top side, front to back). The point is found by casting a ray onto the real surface."""
    if side not in SIDES:
        raise ToolError("BAD_ARGUMENT", "side must be one of %s" % list(SIDES))
    lo, hi = core.world_bbox([target])
    n = SIDES[side]
    u, v = float(at[0]), float(at[1])
    c = (lo + hi) / 2
    size = hi - lo
    if side in ("front", "back"):
        x = lo.x + size.x * (u if side == "front" else 1 - u)
        p = Vector((x, c.y, lo.z + size.z * v))
    elif side in ("left", "right"):
        y = lo.y + size.y * (1 - u if side == "left" else u)
        p = Vector((c.x, y, lo.z + size.z * v))
    else:
        p = Vector((lo.x + size.x * u, lo.y + size.y * (v if side == "top" else 1 - v), c.z))
    reach = size.length + 1.0
    origin = p + n * reach
    bvh = bvh_of(target)
    hit, hn, _i, _d = bvh.ray_cast(origin, -n, reach * 2)
    if hit is None:
        raise ToolError("MISSED_SURFACE", "Nothing of %r is at %s on its %s side" % (target.name, [round(u, 3), round(v, 3)], side),
                        hint="Pick at=(u, v) between 0 and 1 where the part has a surface (0.5, 0.5 is the middle of that side).")
    nn = hn.normalized() if normal_mode == "surface" else n
    if nn.dot(n) < 0:
        nn = -nn
    loc = hit + nn * offset
    m = Matrix.Translation(loc) @ frame_from_normal(nn).to_4x4()
    return loc, m, nn


def drop_to_ground(objs):
    lo, _hi = core.world_bbox(objs)
    for o in objs:
        o.location.z -= lo.z


def triangulate_concave(ob, min_turn_deg=5.0):
    """Split only the concave n-gons of a mesh into triangles: every engine triangulates a concave n-gon its own way,
    which folds the shading differently in each. Convex n-gons and quads are left as they are."""
    import bmesh
    import math
    lim = math.sin(math.radians(min_turn_deg))
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bad = []
    for f in bm.faces:
        k = len(f.verts)
        if k < 5:
            continue
        vs = [v.co for v in f.verts]
        for i in range(k):
            e1 = vs[(i + 1) % k] - vs[i]
            e2 = vs[(i + 2) % k] - vs[(i + 1) % k]
            if e1.cross(e2).dot(f.normal) < -lim * e1.length * e2.length:
                bad.append(f)
                break
    if bad:
        bmesh.ops.triangulate(bm, faces=bad, quad_method="BEAUTY", ngon_method="BEAUTY")
        bm.to_mesh(ob.data)
        ob.data.update()
    bm.free()
    return len(bad)
