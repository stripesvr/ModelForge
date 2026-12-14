"""UV unwrapping and materials."""
import math

import bpy
import numpy as np

from . import core
from .core import ToolError, rnd, tool


def _uv_stats(o):
    me = o.data
    uv = me.uv_layers.active
    n = len(me.loops)
    co = np.empty(n * 2, dtype=np.float32)
    uv.data.foreach_get("uv", co)
    co = co.reshape(-1, 2)
    area_uv = 0.0
    area_3d = 0.0
    sx, sy, sz = o.matrix_world.to_scale()
    uniform = (abs(sx) * abs(sy) * abs(sz)) ** (1.0 / 3.0)
    for p in me.polygons:
        pts = co[p.loop_start:p.loop_start + p.loop_total]
        x, y = pts[:, 0], pts[:, 1]
        area_uv += abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))) / 2.0
        area_3d += p.area * uniform * uniform
    return co, area_uv, area_3d


@tool("uv_unwrap")
def uv_unwrap(a):
    o = core.get_obj(a, mesh=True)
    me = o.data
    if not me.polygons:
        raise ToolError("NO_FACES", "%r has no faces to unwrap" % o.name)
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    nv, ne, nf = len(me.vertices), len(me.edges), len(me.polygons)
    sel = [np.empty(n, dtype=bool) for n in (nv, ne, nf)]
    me.vertices.foreach_get("select", sel[0])
    me.edges.foreach_get("select", sel[1])
    me.polygons.foreach_get("select", sel[2])
    if a.get("seam_angle_deg") is not None:
        limit = math.radians(a["seam_angle_deg"])
        with core.edit_bm(o) as bm:
            for e in bm.edges:
                e.seam = len(e.link_faces) == 2 and e.calc_face_angle(0.0) > limit
    core.set_active(o)
    method = a["method"]
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bpy.ops.mesh.select_all(action="SELECT")
        if method == "smart_project":
            bpy.ops.uv.smart_project(angle_limit=math.radians(a["angle_limit_deg"]), island_margin=a["island_margin"])
        elif method in ("angle_based", "conformal"):
            bpy.ops.uv.unwrap(method=method.upper(), margin=a["island_margin"])
        elif method == "cube":
            bpy.ops.uv.cube_project(scale_to_bounds=True)
        elif method == "cylinder":
            bpy.ops.uv.cylinder_project(direction="ALIGN_TO_OBJECT", scale_to_bounds=True)
        else:
            bpy.ops.uv.sphere_project(direction="ALIGN_TO_OBJECT", scale_to_bounds=True)
        if method in ("smart_project", "angle_based", "conformal") and a["island_margin"] > 0:
            # the unwrap operators scale their margin down; pack again with the margin as an exact share of the texture,
            # so islands really sit the asked number of pixels apart (what mipmaps need)
            try:
                bpy.ops.uv.select_all(action="SELECT")
                bpy.ops.uv.pack_islands(margin_method="FRACTION", margin=a["island_margin"], rotate=False)
            except (TypeError, RuntimeError):
                pass
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    me = o.data
    if len(me.vertices) == nv and len(me.edges) == ne and len(me.polygons) == nf:
        me.vertices.foreach_set("select", sel[0])
        me.edges.foreach_set("select", sel[1])
        me.polygons.foreach_set("select", sel[2])
    co, area_uv, area_3d = _uv_stats(o)
    if area_uv <= 1e-12:
        raise ToolError("UNWRAP_FAILED", "Unwrap produced UVs with no area",
                        hint="For angle_based and conformal pass seam_angle_deg (e.g. 60) so the mesh can be cut open, or use smart_project.")
    tex = a["texture_size"]
    density = math.sqrt(area_uv / area_3d) * tex if area_3d > 0 else 0.0
    if a.get("texel_density") and density > 0:
        k = a["texel_density"] / density
        co *= k
        me.uv_layers.active.data.foreach_set("uv", co.ravel())
        me.update()
        co, area_uv, area_3d = _uv_stats(o)
        density = math.sqrt(area_uv / area_3d) * tex
    lo, hi = co.min(axis=0), co.max(axis=0)
    return {"object": o.name, "uv_layer": me.uv_layers.active.name, "method": method,
            "texel_density": round(density, 3), "texture_size": tex, "uv_area": round(area_uv, 5),
            "uv_bounds": {"min": rnd(lo), "max": rnd(hi)},
            "fits_unit_square": bool(lo.min() >= -1e-4 and hi.max() <= 1.0001)}


def _principled(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    node = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if node is None:
        node = nt.nodes.new("ShaderNodeBsdfPrincipled")
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None) or nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(node.outputs[0], out.inputs["Surface"])
    return node


def _assign(o, mat, slot, selected_faces):
    me = o.data
    if selected_faces:
        idx = next((i for i, m in enumerate(me.materials) if m == mat), None)
        if idx is None:
            if not me.materials:
                me.materials.append(None)  # keep unselected faces on an empty first slot
            me.materials.append(mat)
            idx = len(me.materials) - 1
        n = 0
        for p in me.polygons:
            if p.select:
                p.material_index = idx
                n += 1
        if n == 0:
            raise ToolError("NOTHING_SELECTED", "No faces are selected on %r" % o.name, hint="Call select_elements with domain FACE first.")
        me.update()
        return idx, n
    slot = 0 if slot is None else slot
    if slot < len(me.materials):
        me.materials[slot] = mat
    elif slot == len(me.materials):
        me.materials.append(mat)
    else:
        raise ToolError("INDEX_OUT_OF_RANGE", "slot %d is out of range; %r has %d slots" % (slot, o.name, len(me.materials)))
    return slot, sum(1 for p in me.polygons if p.material_index == slot)


@tool("material_create")
def material_create(a):
    name = a["name"]
    from . import checkpoints
    mat = bpy.data.materials.get(name)
    created = mat is None
    if created:
        mat = bpy.data.materials.new(name)
        checkpoints.note_new("materials", mat.name)
    else:
        checkpoints.save_material(mat)
    node = _principled(mat)
    col = core.to_linear(list(a["base_color"]) + [1.0] * (4 - len(a["base_color"])))
    node.inputs["Base Color"].default_value = col
    node.inputs["Metallic"].default_value = a["metallic"]
    node.inputs["Roughness"].default_value = a["roughness"]
    node.inputs["Alpha"].default_value = a["alpha"]
    em = node.inputs.get("Emission Color") or node.inputs.get("Emission")
    if em is not None and a.get("emission_color") is not None:
        em.default_value = core.to_linear(list(a["emission_color"]) + [1.0])
    if node.inputs.get("Emission Strength") is not None:
        node.inputs["Emission Strength"].default_value = a["emission_strength"]
    mat.diffuse_color = col[:3] + [a["alpha"]]   # what albedo and solid views show
    mat.metallic, mat.roughness = a["metallic"], a["roughness"]
    if a["alpha"] < 1.0:
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"
        elif hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"
    out = {"material": mat.name, "created": created, "assigned_to": None, "slot": None}
    if a.get("assign_to"):
        targets = a["assign_to"] if isinstance(a["assign_to"], (list, tuple)) else [a["assign_to"]]
        names = []
        for t in targets:
            o = core.get_obj(t, mesh=True)
            slot, _n = _assign(o, mat, None, a["selected_faces"])
            names.append(o.name)
        out.update(assigned_to=names[0] if len(names) == 1 else names, slot=slot)
    return out


@tool("material_assign")
def material_assign(a):
    o = core.get_obj(a, mesh=True)
    mat = bpy.data.materials.get(a["material"])
    if mat is None:
        raise ToolError("MATERIAL_NOT_FOUND", "No material named %r" % a["material"],
                        hint="Existing materials: %s. Create one with material_create." % [m.name for m in bpy.data.materials])
    slot, n = _assign(o, mat, a.get("slot"), a["selected_faces"])
    return {"object": o.name, "material": mat.name, "slot": slot, "faces_assigned": n}
