"""Object-level tools: primitives, transforms, origins, hierarchy, collections, shading."""
import math

import bpy
import bmesh
from mathutils import Matrix, Vector, Euler

from . import core
from .core import ToolError, rnd, tool


def _unique(name):
    return name


def _collection(name, create=True):
    sc = core.scene()
    if not name or name in ("Scene Collection", sc.collection.name):
        return sc.collection
    col = bpy.data.collections.get(name)
    if col is None:
        if not create:
            raise ToolError("COLLECTION_NOT_FOUND", "No collection named %r" % name,
                            hint="Existing: %s" % [c.name for c in bpy.data.collections])
        col = bpy.data.collections.new(name)
        sc.collection.children.link(col)
    return col


def new_mesh_object(name, bm, location=(0, 0, 0), rotation_deg=(0, 0, 0), collection=None):
    bm.normal_update()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    me.update()
    obj = bpy.data.objects.new(name, me)
    _collection(collection).objects.link(obj)
    obj.location = location
    obj.rotation_euler = Euler([math.radians(x) for x in rotation_deg], "XYZ")
    core.view_layer().update()
    core.set_active(obj)
    return obj


def _torus(bm, dims, seg, rings):
    r = dims[2] / 2.0
    big = dims[0] / 2.0 - r
    if big <= r:
        raise ToolError("BAD_ARGUMENT", "Torus tube diameter (z=%s) must be smaller than half the outer diameter (x=%s)" % (dims[2], dims[0]))
    ys = dims[1] / dims[0]
    grid = []
    for i in range(seg):
        a1 = 2 * math.pi * i / seg
        ring = []
        for j in range(rings):
            a2 = 2 * math.pi * j / rings
            rad = big + r * math.cos(a2)
            ring.append(bm.verts.new((rad * math.cos(a1), rad * math.sin(a1) * ys, r * math.sin(a2))))
        grid.append(ring)
    for i in range(seg):
        for j in range(rings):
            bm.faces.new((grid[i][j], grid[(i + 1) % seg][j], grid[(i + 1) % seg][(j + 1) % rings], grid[i][(j + 1) % rings]))


@tool("create_primitive")
def create_primitive(a):
    kind, dims, seg, rings = a["type"], a["dimensions"], a["segments"], a["rings"]
    if any(d < 0 for d in dims):
        raise ToolError("BAD_ARGUMENT", "dimensions must not be negative: %s" % dims)
    name = a.get("name") or kind.replace("_", " ").title().replace(" ", "")
    bm = bmesh.new()
    try:
        if kind == "torus":
            _torus(bm, dims, seg, rings)
        else:
            if kind == "cube":
                bmesh.ops.create_cube(bm, size=1.0)
            elif kind == "plane":
                bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5)
            elif kind == "circle":
                bmesh.ops.create_circle(bm, cap_ends=True, segments=seg, radius=0.5)
            elif kind == "uv_sphere":
                bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=0.5)
            elif kind == "ico_sphere":
                sub = max(1, min(6, int(round(math.log2(max(seg, 5) / 5.0))) + 1))
                bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=0.5)
            elif kind in ("cylinder", "cone"):
                bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=0.5,
                                      radius2=0.5 if kind == "cylinder" else 0.0, depth=1.0)
            lo = Vector([min(v.co[i] for v in bm.verts) for i in range(3)])
            hi = Vector([max(v.co[i] for v in bm.verts) for i in range(3)])
            for v in bm.verts:
                for i in range(3):
                    ext = hi[i] - lo[i]
                    if ext > 1e-9:
                        v.co[i] = ((v.co[i] - lo[i]) / ext - 0.5) * dims[i]
        if a["origin"] == "bottom_center":
            zmin = min(v.co.z for v in bm.verts)
            for v in bm.verts:
                v.co.z -= zmin
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        obj = new_mesh_object(name, bm, a["location"], a["rotation_deg"], a.get("collection"))
    finally:
        bm.free()
    return {"object": obj.name, "dimensions": rnd(obj.dimensions), "location": rnd(obj.location),
            "verts": len(obj.data.vertices), "faces": len(obj.data.polygons)}


@tool("create_profile_mesh")
def create_profile_mesh(a):
    method = a["method"]
    traced = None
    if a.get("reference"):
        if method != "extrude":
            raise ToolError("BAD_ARGUMENT", "reference traces an outline for method=extrude, not lathe")
        from . import tools_shape
        view, pts, traced = tools_shape.trace_outline(a["reference"], a.get("region"), a.get("detail"))
        a = dict(a, view=view, points=pts)
    elif not a.get("points"):
        raise ToolError("MISSING_ARGUMENT", "Give points, or reference to trace the outline from a loaded reference image")
    pts = a["points"]
    name = a.get("name") or ("Lathe" if method == "lathe" else "Extrude")
    bm = bmesh.new()
    try:
        if method == "lathe":
            seg = a["segments"]
            if any(p[0] < 0 for p in pts):
                raise ToolError("BAD_ARGUMENT", "lathe radii must be >= 0")
            rings = []
            for r, z in pts:
                if r < 1e-9:
                    rings.append([bm.verts.new((0, 0, z))])
                else:
                    rings.append([bm.verts.new((r * math.cos(2 * math.pi * i / seg), r * math.sin(2 * math.pi * i / seg), z))
                                  for i in range(seg)])
            for lo, hi in zip(rings, rings[1:]):
                if len(lo) == 1 and len(hi) == 1:
                    continue
                for i in range(seg):
                    j = (i + 1) % seg
                    if len(lo) == 1:
                        bm.faces.new((lo[0], hi[j], hi[i]))
                    elif len(hi) == 1:
                        bm.faces.new((lo[i], lo[j], hi[0]))
                    else:
                        bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
            if a["cap_ends"]:
                for ring in (rings[0], rings[-1]):
                    if len(ring) > 1:
                        bm.faces.new(ring)
        else:
            if len(pts) < 3:
                raise ToolError("BAD_ARGUMENT", "extrude needs an outline of at least 3 points")
            if pts[0] == pts[-1]:
                pts = pts[:-1]
            half = a["depth"] / 2.0
            view = a["view"]

            def place(p, d):
                if view == "front":
                    return (p[0], d, p[1])
                if view == "right":
                    return (d, p[0], p[1])
                return (p[0], p[1], d)
            near = [bm.verts.new(place(p, -half)) for p in pts]
            far = [bm.verts.new(place(p, half)) for p in pts]
            n = len(pts)
            bm.faces.new(near)
            bm.faces.new(far)
            for i in range(n):
                j = (i + 1) % n
                bm.faces.new((near[i], near[j], far[j], far[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        obj = new_mesh_object(name, bm, a["location"])
    finally:
        bm.free()
    if a["method"] == "extrude":                       # shape_section reads this: the axis the outline was pushed along
        obj["mf_thickness_axis"] = {"front": "y", "right": "x"}.get(a["view"], "z")
    out = {"object": obj.name, "dimensions": rnd(obj.dimensions), "verts": len(obj.data.vertices),
           "faces": len(obj.data.polygons)}
    if traced:
        out.update(traced, view=a["view"], points=pts)
    return out


def _descendants(o):
    out = []
    for c in o.children:
        if c.name.startswith(core.SNAP_PREFIX):
            continue
        out.append(c)
        out.extend(_descendants(c))
    return out


@tool("delete_object")
def delete_object(a):
    o = core.get_obj(a, required=True)
    targets = [o] + (_descendants(o) if a["delete_children"] else [])
    from . import checkpoints
    last = checkpoints._CKPTS[-1] if checkpoints._CKPTS else None
    names = [t.name for t in targets]
    if last is not None and a["delete_children"]:
        # make the automatic checkpoint cover the children too so restore brings them back
        extra = [n for n in names if n not in last["objects"]]
        if extra:
            tmp = checkpoints.create("delete_object children", names=extra, auto=True)
            last["objects"].update(tmp["objects"])
            checkpoints._CKPTS.remove(tmp)
    for t in targets:
        checkpoints._remove_object(t)
    return {"deleted": names}


@tool("duplicate_object")
def duplicate_object(a):
    o = core.get_obj(a, required=True)
    new = o.copy()
    if o.data is not None and not a["linked"] and not isinstance(o.data, bpy.types.Image):
        new.data = o.data.copy()
    if a.get("name"):
        new.name = a["name"]
        if not a["linked"] and isinstance(new.data, bpy.types.Mesh):
            new.data.name = a["name"]
    for col in (o.users_collection or [core.scene().collection]):
        col.objects.link(new)
    core.view_layer().update()
    new.matrix_world = Matrix.Translation(Vector(a["offset"])) @ o.matrix_world
    core.set_active(new)
    core.view_layer().update()
    return {"object": new.name, "location": rnd(new.matrix_world.translation)}


@tool("join_objects")
def join_objects(a):
    objs = [core.get_obj(n, mesh=True) for n in a["objects"]]
    if len(set(o.name for o in objs)) != len(objs):
        raise ToolError("BAD_ARGUMENT", "objects contains duplicates")
    target = objs[0]
    core.set_active(target)
    for o in objs:
        o.select_set(True)
    with bpy.context.temp_override(active_object=target, object=target, selected_objects=objs, selected_editable_objects=objs):
        bpy.ops.object.join()
    if a.get("name"):
        target.name = a["name"]
        target.data.name = a["name"]
    return {"object": target.name, "verts": len(target.data.vertices), "faces": len(target.data.polygons)}


@tool("set_transform")
def set_transform(a):
    o = core.get_obj(a)
    rel = a["relative"]
    if rel and a.get("dimensions"):
        raise ToolError("BAD_ARGUMENT", "dimensions cannot be combined with relative")
    if a.get("location") is not None:
        o.location = (Vector(o.location) + Vector(a["location"])) if rel else a["location"]
    if a.get("rotation_deg") is not None:
        r = [math.radians(x) for x in a["rotation_deg"]]
        o.rotation_mode = "XYZ"
        o.rotation_euler = [c + d for c, d in zip(o.rotation_euler, r)] if rel else r
    if a.get("scale") is not None:
        o.scale = [c * s for c, s in zip(o.scale, a["scale"])] if rel else a["scale"]
    core.view_layer().update()
    if a.get("dimensions") is not None:
        cur = o.dimensions
        for i, d in enumerate(a["dimensions"]):
            if cur[i] < 1e-9 and d > 0:
                raise ToolError("BAD_ARGUMENT", "Cannot set dimension %s: the object is flat on that axis" % "xyz"[i])
        o.dimensions = a["dimensions"]
        core.view_layer().update()
    return {"object": o.name, "location": rnd(o.location), "rotation_deg": rnd([math.degrees(x) for x in o.rotation_euler], 4),
            "scale": rnd(o.scale), "dimensions": rnd(o.dimensions)}


@tool("apply_transforms")
def apply_transforms(a):
    o = core.get_obj(a)
    if o.type == "MESH" and o.data.users > 1:
        raise ToolError("SHARED_MESH", "%r shares its mesh with %d other objects; transforms cannot be applied" % (o.name, o.data.users - 1),
                        hint="Use duplicate_object with linked=false to give it its own mesh first.")
    core.set_active(o)
    with bpy.context.temp_override(active_object=o, object=o, selected_objects=[o], selected_editable_objects=[o]):
        bpy.ops.object.transform_apply(location=a["location"], rotation=a["rotation"], scale=a["scale"])
    return {"object": o.name, "location": rnd(o.location), "rotation_deg": rnd([math.degrees(x) for x in o.rotation_euler], 4),
            "scale": rnd(o.scale)}


@tool("set_origin")
def set_origin(a):
    o = core.get_obj(a, mesh=True)
    core.view_layer().update()
    to = a["to"]
    lo, hi = core.world_bbox([o], evaluated=False)
    mid = (lo + hi) / 2
    if to == "bottom_center":
        target = Vector((mid.x, mid.y, lo.z))
    elif to == "top_center":
        target = Vector((mid.x, mid.y, hi.z))
    elif to == "center":
        target = mid
    elif to == "world_origin":
        target = Vector((0, 0, 0))
    elif to == "point":
        if a.get("point") is None:
            raise ToolError("MISSING_ARGUMENT", "to=point needs the point argument")
        target = Vector(a["point"])
    else:  # center_of_mass: area-weighted surface centroid
        acc, total = Vector((0, 0, 0)), 0.0
        for p in o.data.polygons:
            acc += p.center * p.area
            total += p.area
        target = o.matrix_world @ (acc / total if total else Vector((0, 0, 0)))
    local = o.matrix_world.inverted() @ target
    shift = Matrix.Translation(local)
    o.data.transform(Matrix.Translation(-local))
    o.data.update()
    children = [c for c in o.children if not c.name.startswith(core.SNAP_PREFIX)]
    o.matrix_world = o.matrix_world @ shift
    for c in children:
        c.matrix_parent_inverse = Matrix.Translation(-local) @ c.matrix_parent_inverse
    core.view_layer().update()
    return {"object": o.name, "origin": rnd(o.matrix_world.translation)}


@tool("rename_object")
def rename_object(a):
    o = core.get_obj(a, required=True)
    prev = o.name
    if a["name"] != prev and core.scene().objects.get(a["name"]) is not None:
        raise ToolError("NAME_TAKEN", "An object named %r already exists" % a["name"])
    o.name = a["name"]
    if a["rename_data"] and isinstance(o.data, bpy.types.Mesh) and o.data.users == 1:
        o.data.name = a["name"]
    return {"object": o.name, "previous": prev}


@tool("set_parent")
def set_parent(a):
    o = core.get_obj(a, required=True)
    core.view_layer().update()
    mw = o.matrix_world.copy()
    if a.get("parent"):
        p = core.get_obj(a["parent"])
        if p == o or o in _ancestors(p):
            raise ToolError("BAD_ARGUMENT", "Parenting %r to %r would create a loop" % (o.name, p.name))
        o.parent = p
        if a["keep_transform"]:
            o.matrix_parent_inverse = p.matrix_world.inverted()
            o.matrix_world = mw
        else:
            o.matrix_parent_inverse = Matrix.Identity(4)
    else:
        o.parent = None
        if a["keep_transform"]:
            o.matrix_world = mw
    core.view_layer().update()
    return {"object": o.name, "parent": o.parent.name if o.parent else None, "location_world": rnd(o.matrix_world.translation)}


def _ancestors(o):
    out = []
    while o.parent is not None:
        o = o.parent
        out.append(o)
    return out


@tool("collection_manage")
def collection_manage(a):
    sc = core.scene()
    action, name = a["action"], a["collection"]
    if action == "create":
        if bpy.data.collections.get(name) is not None:
            raise ToolError("NAME_TAKEN", "Collection %r already exists" % name)
        col = bpy.data.collections.new(name)
        _collection(a.get("parent_collection"), create=False).children.link(col)
        return {"collection": col.name, "objects": []}
    if action == "move":
        col = _collection(name)
        objs = [core.get_obj(n) for n in (a.get("objects") or [])]
        if not objs:
            raise ToolError("MISSING_ARGUMENT", "action=move needs objects")
        for o in objs:
            for c in list(o.users_collection):
                c.objects.unlink(o)
            col.objects.link(o)
        return {"collection": col.name, "objects": [o.name for o in col.objects]}
    col = _collection(name, create=False)
    if col == sc.collection:
        raise ToolError("BAD_ARGUMENT", "The scene collection cannot be removed")
    moved = []
    for o in list(col.objects):
        if len(o.users_collection) == 1:
            sc.collection.objects.link(o)
            moved.append(o.name)
    bpy.data.collections.remove(col)
    return {"collection": name, "objects": moved}


@tool("shade")
def shade(a):
    o = core.get_obj(a, mesh=True)
    me = o.data
    mode = a["mode"]
    sharp = 0
    with core.edit_bm(o) as bm:
        for f in bm.faces:
            f.smooth = mode != "flat"
        limit = math.radians(a["angle_deg"])
        for e in bm.edges:
            if mode == "auto" and len(e.link_faces) == 2:
                e.smooth = e.calc_face_angle(0.0) <= limit
                sharp += 0 if e.smooth else 1
            else:
                e.smooth = True
    if hasattr(me, "use_auto_smooth"):  # Blender < 4.1
        me.use_auto_smooth = mode == "auto"
        me.auto_smooth_angle = math.radians(180)
    wn = None
    if a["weighted_normals"]:
        wn = next((m for m in o.modifiers if m.type == "WEIGHTED_NORMAL"), None)
        if wn is None:
            wn = o.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
        wn.keep_sharp = True
    return {"object": o.name, "mode": mode, "smooth_faces": sum(1 for p in me.polygons if p.use_smooth),
            "sharp_edges": sharp, "weighted_normal_modifier": wn.name if wn else None}
