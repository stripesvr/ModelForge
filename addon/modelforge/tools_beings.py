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
        return Part(p.zone, "sphere", center=c, size=list(p.k["size"]), rotation_deg=rot)
    a, b = p.k["start"].copy(), p.k["end"].copy()
    a.x, b.x = -a.x, -b.x
    return Part(p.zone, "capsule", start=a, end=b, radius=p.k["radius"], end_radius=p.k.get("end_radius", p.k["radius"]))


def fuse(name, parts, voxel, smooth, base):
    from .tools_kits import run_tool
    r = run_tool("blob_blockout", {"name": name, "parts": [p.spec() for p in parts], "voxel_size": voxel, "smooth": smooth})
    ob = bpy.data.objects[r["object"]]
    return ob


def decimate_to(ob, max_tris):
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


def eye(bm, center, radius, look, iris_col_idx, pupil="round", mat_white=0, mat_iris=1, mat_pupil=2, iris=0.62, low=False):
    """An eyeball facing `look`, with an iris disc and a pupil, written into bm. low: a light version for low-poly budgets."""
    fr = Matrix.Translation(center) @ geo.frame_from_normal(look).to_4x4()
    with geo.Track(bm, mat_white, True) as t:
        bmesh.ops.create_uvsphere(bm, u_segments=10 if low else 16, v_segments=6 if low else 10, radius=radius, matrix=fr)
    ir = radius * iris
    z = math.sqrt(max(0.0, radius * radius - ir * ir))
    geo.lathe(bm, [(0, radius * 1.015), (ir * 0.6, radius * 1.0), (ir, z + radius * 0.012)], 10 if low else 16, m=fr, mat=mat_iris, cap=False)
    if pupil == "slit":
        geo.rounded_box(bm, (ir * 1.25, ir * 0.26, radius * 0.06), radius=ir * 0.12, edge_radius=0, segments=2,
                        m=fr @ Matrix.Translation((0, 0, radius * 1.0)), mat=mat_pupil)
    else:
        geo.lathe(bm, [(0, radius * 1.03), (ir * 0.45, radius * 1.005), (ir * 0.5, radius * 0.97)], 8 if low else 12, m=fr, mat=mat_pupil, cap=False)
        if low:
            return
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
    leg = Hc * max(0.32, min(0.48, 0.47 - (7.5 - k) * 0.03))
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
    P += [S("head", (0, 0, hz), (head_w, hh * 0.86, hh * 0.98)),
          S("head", (0, -hh * 0.14, hz - hh * 0.22), (head_w * 0.7, hh * 0.55, hh * 0.5)),        # jaw and cheeks
          S("head", (0, -hh * 0.4, hz - hh * 0.04), (hh * 0.13, hh * 0.18, hh * 0.22)),           # nose
          S("head", (head_w * 0.48, hh * 0.02, hz - hh * 0.02), (hh * 0.09, hh * 0.18, hh * 0.24)),  # ear
          S("head", (0, -hh * 0.3, hz + hh * 0.11), (head_w * 0.72, hh * 0.22, hh * 0.12)),       # brow
          Cap("neck", (0, hh * 0.04, z_chin + hh * 0.18), (0, 0.0, z_sh - hh * 0.05), hh * 0.2 * build ** 0.5)]
    P.append(mx(P[3]))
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
    for p in P:
        if p.kind == "sphere":
            p.k["center"] = p.k["center"] + base
        else:
            p.k["start"] = p.k["start"] + base
            p.k["end"] = p.k["end"] + base
    voxel = a.get("voxel_size") or Hc / (95 if stylised else 120)
    ob = fuse(name, P, voxel, 4, base)
    made = [ob]
    low = a["max_tris"] < 8000
    # eyes and mouth, hair
    extras = bmesh.new()
    er = hh * (0.085 if not stylised else 0.11 if k > 4.5 else 0.14)
    front_y = None
    bvh = geo.bvh_of(ob)
    for sx in (-1, 1):
        ex = sx * head_w * 0.2 * (1.15 if stylised else 1.0)
        ez = hz + hh * 0.03
        hit, _n, _i, _d = bvh.ray_cast(base + Vector((ex, -Hc, ez)), Vector((0, 1, 0)), Hc * 2)
        fy = (hit - base).y if hit is not None else -hh * 0.4
        front_y = fy
        eye(extras, base + Vector((ex, fy + er * (0.72 if k > 6 else 0.55), ez)), er, (sx * 0.12, -1, 0.03), 1, low=low)
    # eyebrows: short dark arcs above the eyes, hair-coloured
    for sx in (-1, 1):
        bx = sx * head_w * 0.2 * (1.15 if stylised else 1.0)
        bz = hz + hh * 0.03 + er * 1.55
        hit, _n, _i, _d = bvh.ray_cast(base + Vector((bx, -Hc, bz)), Vector((0, 1, 0)), Hc * 2)
        by = (hit - base).y if hit is not None else front_y
        geo.tube(extras, [base + Vector((bx - sx * er * 1.0, by + hh * 0.012, bz - er * 0.15)), base + Vector((bx, by + hh * 0.002, bz + er * 0.12)),
                          base + Vector((bx + sx * er * 1.05, by + hh * 0.02, bz - er * 0.05))], hh * 0.016, 4 if low else 6, mat=4)
    # mouth: a dark rounded slot just under the nose
    hit, _n, _i, _d = bvh.ray_cast(base + Vector((0, -Hc, hz - hh * 0.2)), Vector((0, 1, 0)), Hc * 2)
    my = (hit - base).y if hit is not None else front_y
    geo.rounded_box(extras, (head_w * 0.28, hh * 0.03, hh * 0.035), radius=hh * 0.015, edge_radius=hh * 0.01, segments=2,
                    m=Matrix.Translation(base + Vector((0, my + hh * 0.006, hz - hh * 0.2))), mat=3)
    emats = [geo.flat_material(name + "_EyeWhite", (0.95, 0.94, 0.9), 0.15),
             geo.flat_material(name + "_Iris", a.get("eye_color") or (0.25, 0.45, 0.7), 0.2),
             geo.flat_material(name + "_Pupil", (0.01, 0.01, 0.01), 0.1),
             geo.flat_material(name + "_Mouth", (0.35, 0.08, 0.08), 0.5),
             geo.flat_material(name + "_Brow", [c * 0.8 for c in (a.get("hair_color") or (0.18, 0.11, 0.06))], 0.7)]
    eyes = geo.make_object(name + "_Face", extras, emats, (0, 0, 0), smooth_angle=60)
    made.append(eyes)
    if a["hair"] != "none":
        hb = bmesh.new()
        hs = 1.09 if a["hair"] == "short" else 1.13
        fr = Matrix.Translation(base + Vector((0, hh * 0.02, hz + hh * 0.04))) @ Matrix.Diagonal((head_w / 2 * hs, hh * 0.86 / 2 * hs, hh * 0.98 / 2 * hs, 1))
        bmesh.ops.create_uvsphere(hb, u_segments=20 if low else 40, v_segments=12 if low else 24, radius=1.0, matrix=fr)
        kill = []
        cz = hz + hh * 0.04
        for v in hb.verts:
            ly = (v.co.y - base.y) / (hh * 0.43 * hs)
            lz = (v.co.z - base.z - cz) / (hh * 0.49 * hs)
            back = -0.95 if a["hair"] == "long" else -0.45
            cut = 0.05 + (back - 0.05) * max(0.0, ly) ** 0.8 if ly >= 0 else 0.05 + 0.45 * min(1.0, -ly / 0.55) ** 1.5
            if lz < cut:
                kill.append(v)
        bmesh.ops.delete(hb, geom=kill, context="VERTS")
        bmesh.ops.solidify(hb, geom=hb.faces[:], thickness=hh * 0.03)
        hair = geo.make_object(name + "_Hair", hb, [geo.material(name + "_Hair", "fabric", a.get("hair_color") or (0.18, 0.11, 0.06), hh * 0.3)], (0, 0, 0), smooth_angle=70)
        made.append(hair)
    # the triangle budget covers every part: the body gets what the face and hair leave
    extra_tris = sum(sum(len(p.vertices) - 2 for p in m.data.polygons) for m in made[1:])
    tris = decimate_to(ob, max(600, a["max_tris"] - extra_tris) if a["max_tris"] else 0)
    # colours
    sk = a.get("skin_color") or (0.86, 0.66, 0.52)
    zones = ["skin", "shirt", "trousers", "shoes"]
    zone_of = {"head": "skin", "neck": "skin", "hand": "skin", "skin_arm": "skin", "torso": "shirt", "sleeve": "shirt",
               "hips": "trousers", "legs": "trousers", "feet": "shoes"}
    for p in P:
        p.zone = zone_of[p.zone]
    mats = [geo.material(name + "_Skin", "skin", sk, Hc * 0.3),
            geo.material(name + "_Shirt", "fabric", a.get("shirt_color") or (0.16, 0.32, 0.62), Hc * 0.2),
            geo.material(name + "_Trousers", "fabric", a.get("trousers_color") or (0.36, 0.24, 0.14), Hc * 0.2),
            geo.material(name + "_Shoes", "leather", a.get("shoes_color") or (0.12, 0.08, 0.06), Hc * 0.2)]
    zone_paint(ob, P, zones, mats)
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
        bone("hips", pel, (0, 0, leg + hh * 0.55))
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
            bone("hand.%s" % side, M(wrist), M(wrist + down * hand), "forearm.%s" % side)
            bone("thigh.%s" % side, M(hip), M(kn), "hips")
            bone("shin.%s" % side, M(kn), M(an), "thigh.%s" % side)
            bone("foot.%s" % side, M(an), (sx * an.x, an.y - footL * 0.75, ankle * 0.5), "shin.%s" % side)
        rr = run_tool("armature_create", {"name": name + "_Rig", "bones": B})
        arm = bpy.data.objects[rr["object"]]
        bind = run_tool("armature_bind", {"object": ob.name, "armature": arm.name, "method": "smooth"})
        for x in made[1:]:
            rigid_skin(x, arm, "head")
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
    Ls = a["size"]
    base = Vector(a["location"])
    rng = random.Random(a["seed"])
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
        L = Ls
        Hs = L * 0.55 * a["leg_length"]                   # shoulder height
        bw = L * 0.22 * a["bulk"]
        P += [S("body", (0, -L * 0.12, Hs * 0.95), (bw * 1.15, L * 0.42, L * 0.3 * a["bulk"])),          # chest
              S("body", (0, L * 0.18, Hs * 0.95), (bw, L * 0.4, L * 0.25 * a["bulk"])),                  # hindquarters
              Cap("body", (0, -L * 0.12, Hs * 0.95), (0, L * 0.2, Hs * 0.97), L * 0.12 * a["bulk"], L * 0.11 * a["bulk"])]
        neck_top = Vector((0, -L * 0.4, Hs * 1.18))
        P.append(Cap("body", (0, -L * 0.26, Hs * 1.05), neck_top, L * 0.09 * a["bulk"], L * 0.075))
        hc = neck_top + Vector((0, -L * 0.05, L * 0.03))
        P += [S("body", hc, (L * 0.17, L * 0.2, L * 0.16)),
              Cap("body", hc + Vector((0, -L * 0.06, -L * 0.02)), hc + Vector((0, -L * 0.17, -L * 0.04)), L * 0.055, L * 0.04 * a["snout"])]
        P.append(S("nose", hc + Vector((0, -L * 0.2, -L * 0.03)), (L * 0.05, L * 0.03, L * 0.035)))
        for sx in (-1, 1):
            P.append(S("body", hc + Vector((sx * L * 0.06, L * 0.03, L * 0.09)), (L * 0.05, L * 0.03, L * 0.1), rot=(0, sx * 15, 0)))
            eyes_at.append((hc + Vector((sx * L * 0.055, -L * 0.075, L * 0.03)), L * 0.022, Vector((sx * 0.5, -0.85, 0.1))))
            lw = a["bulk"]
            # front leg: shoulder blade, elbow behind, straight forearm, paw
            sh_ = Vector((sx * bw * 0.34, -L * 0.2, Hs * 0.92))
            el = Vector((sx * bw * 0.32, -L * 0.16, Hs * 0.5))
            wr = Vector((sx * bw * 0.3, -L * 0.19, Hs * 0.12))
            ft = Vector((sx * bw * 0.3, -L * 0.21, L * 0.03))
            P += [S("legs", sh_ + Vector((0, 0, -Hs * 0.08)), (L * 0.13 * lw, L * 0.2, Hs * 0.42)),
                  Cap("legs", sh_, el, L * 0.075 * lw, L * 0.05 * lw), Cap("legs", el, wr, L * 0.045 * lw, L * 0.033 * lw),
                  Cap("legs", wr, ft, L * 0.033 * lw, L * 0.034 * lw),
                  S("legs", ft + Vector((0, -L * 0.03, -L * 0.006)), (L * 0.075 * lw, L * 0.1, L * 0.05))]
            # hind leg: big thigh, knee forward, hock back, vertical cannon
            hp = Vector((sx * bw * 0.33, L * 0.24, Hs * 0.9))
            kn = Vector((sx * bw * 0.34, L * 0.2, Hs * 0.52))
            hk = Vector((sx * bw * 0.31, L * 0.31, Hs * 0.24))
            ft2 = Vector((sx * bw * 0.3, L * 0.28, L * 0.03))
            P += [S("legs", hp + Vector((0, -L * 0.02, -Hs * 0.12)), (L * 0.14 * lw, L * 0.24, Hs * 0.5)),
                  Cap("legs", hp, kn, L * 0.08 * lw, L * 0.05 * lw), Cap("legs", kn, hk, L * 0.045 * lw, L * 0.034 * lw),
                  Cap("legs", hk, ft2, L * 0.032 * lw, L * 0.033 * lw),
                  S("legs", ft2 + Vector((0, -L * 0.03, -L * 0.006)), (L * 0.075 * lw, L * 0.1, L * 0.05))]
        tail = [Vector((0, L * 0.38, Hs * 1.0)), Vector((0, L * 0.5, Hs * 1.05)), Vector((0, L * 0.6, Hs * 0.95))]
        for t0, t1 in zip(tail, tail[1:]):
            P.append(Cap("body", t0, t1, L * 0.035 * a["bulk"], L * 0.025))
        top = a.get("color") or (0.55, 0.36, 0.2)
        belly = a.get("belly_color") or (0.88, 0.8, 0.66)
        spots = a.get("spot_color")
        belly_fn = lambda p, n: (max(0.0, -n.z) * 1.6 - 0.3) * max(0.0, min(1.0, ((p.z - base.z) - Hs * 0.55) / (Hs * 0.15)))  # noqa: E731
        size_ref = L
    else:
        raise ToolError("BAD_ARGUMENT", "unknown body_plan %r" % plan)
    for p in P:
        if p.kind == "sphere":
            p.k["center"] = p.k["center"] + base
        else:
            p.k["start"] = p.k["start"] + base
            p.k["end"] = p.k["end"] + base
    voxel = a.get("voxel_size") or size_ref / 150
    ob = fuse(name, P, voxel, 2, base)
    # mouth: press a groove along the mouth line
    if mouth:
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bm.normal_update()
        pts = [base + m for m in mouth]
        wid = size_ref * 0.018
        depth = size_ref * 0.014
        for v in bm.verts:
            d = min(((v.co - (a0 + (b0 - a0) * max(0.0, min(1.0, (v.co - a0).dot(b0 - a0) / max(1e-12, (b0 - a0).length_squared))))).length)
                    for a0, b0 in zip(pts, pts[1:]))
            if d < wid * 2.5:
                v.co -= v.normal * depth * math.exp(-(d / wid) ** 2)
        bm.to_mesh(ob.data)
        bm.free()
    tris = decimate_to(ob, a["max_tris"])
    belly_attribute(ob, belly_fn)
    ob.data.materials.append(gradient_material(name + "_Skin", top, belly, spots, rough=a["roughness"], bump=0.5, scale=size_ref))
    for poly in ob.data.polygons:
        poly.use_smooth = True
    made = [ob]
    if plan == "quadruped":
        # dark nose
        nm = geo.flat_material(name + "_Nose", (0.05, 0.04, 0.04), 0.3)
        ob.data.materials.append(nm)
        for poly in ob.data.polygons:
            c = ob.matrix_world @ poly.center
            if any(p.zone == "nose" and p.dist(c) < size_ref * 0.004 for p in P):
                poly.material_index = 1
    extras = bmesh.new()
    pupil = "slit" if plan == "toad" else "round"
    bvh = geo.bvh_of(ob)
    for c, r, look in eyes_at:
        cc = place_on(bvh, base + c, look, r, 0.45 if plan == "toad" else 0.55, size_ref * 0.5)
        eye(extras, cc, r, look, 1, pupil=pupil, iris=0.86 if plan == "toad" else 0.7)
    iris = a.get("eye_color") or ((0.85, 0.6, 0.12) if plan == "toad" else (0.35, 0.22, 0.08))
    emats = [geo.flat_material(name + "_EyeWhite", (0.9, 0.88, 0.8) if plan != "toad" else (0.2, 0.15, 0.05), 0.1),
             geo.flat_material(name + "_Iris", iris, 0.1),
             geo.flat_material(name + "_Pupil", (0.01, 0.01, 0.01), 0.05)]
    eyes = geo.make_object(name + "_Eyes", extras, emats, (0, 0, 0), smooth_angle=60)
    eyes.parent = ob
    eyes.matrix_parent_inverse = ob.matrix_world.inverted()
    made.append(eyes)
    lo, hi = core.world_bbox(made)
    for o in (ob,):
        o.location.z += base.z - lo.z
    core.view_layer().update()
    lo, hi = core.world_bbox(made)
    core.set_active(ob)
    total = sum(sum(len(p.vertices) - 2 for p in m.data.polygons) for m in made)
    return {"objects": [m.name for m in made], "body": ob.name, "body_plan": plan, "body_tris": tris, "total_tris": total,
            "dimensions": rnd(hi - lo), "lowest_z": round(lo.z, 4),
            "note": "One fused skin, symmetric, with a smooth belly colour and mottled top. Front is -Y."}
