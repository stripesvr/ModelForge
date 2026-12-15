"""High-level tools that encode good practice in one call, so a result does not depend on the caller knowing the craft:
bevel_hard_edges, blob_blockout, auto_uv, walk_cycle, studio_shot, requirements, finalize_asset.
"""
import colorsys
import json
import math
import os
import re

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

from . import core
from . import tools_eye as eye
from .core import ToolError, rnd, tool

STAGE = "MF_Stage_"
DEFAULT_NAME = re.compile(r"^(Cube|Sphere|Cylinder|Plane|Cone|Torus|Circle|Icosphere|Suzanne|Mesh|Object|Grid|Curve|Text)(\.\d+)?$", re.I)


def subjects(names):
    objs = core.get_objs(names)
    return [o for o in objs if not o.name.startswith(STAGE)]


# ------------------------------------------------------------------------------------------- modeling
@tool("bevel_hard_edges")
def bevel_hard_edges(a):
    out = []
    for o in subjects(a.get("objects")):
        if o.type != "MESH":
            continue
        dims = [d for d in o.dimensions if d > 1e-6]
        width = a.get("width") or max(0.0005, min(dims) * 0.02 if dims else 0.002)
        sel = core.run("select_elements", object=o.name, domain="EDGE", by="sharp_edges", angle_deg=a["angle_deg"])
        n = sel.get("selected", {}).get("edges", sel.get("count", 0)) if isinstance(sel, dict) else 0
        made = 0
        if n:
            made = core.run("edit_bevel", object=o.name, width=width, segments=a["segments"]).get("new_faces", 0)
        core.run("shade", object=o.name, mode="auto", angle_deg=a["angle_deg"], weighted_normals=True)
        out.append({"object": o.name, "width": round(width, 5), "sharp_edges": n, "new_faces": made})
    if not out:
        raise ToolError("NO_OBJECTS", "No mesh objects to bevel", hint="Pass objects, or create a mesh first with create_primitive.")
    return {"objects": out, "segments": a["segments"]}


def prim_segments(radius, voxel):
    """Segments for a sphere or capsule before voxel fusing. A large part built from a coarse primitive keeps its
    facets through the remesh (they are wider than the voxels) and shows as lines and rings on the skin, so the facet
    width is kept near one and a half voxels."""
    n = int(math.ceil(2 * math.pi * radius / (1.5 * max(voxel, 1e-9)) / 4.0)) * 4
    return max(24, min(192, n))


def _capsule(bm, p0, p1, r0, r1, seg=24):
    p0, p1 = Vector(p0), Vector(p1)
    axis = p1 - p0
    length = axis.length
    made = []
    for c, r in ((p0, r0), (p1, r1)):
        ret = bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=r, matrix=Matrix.Translation(c))
        made += ret["verts"]
    if length > 1e-6:
        rot = Vector((0, 0, 1)).rotation_difference(axis.normalized()).to_matrix().to_4x4()
        mid = Matrix.Translation((p0 + p1) / 2) @ rot
        bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r0, radius2=r1, depth=length, matrix=mid)


@tool("blob_blockout")
def blob_blockout(a):
    parts = a["parts"]
    if not parts:
        raise ToolError("BAD_ARGUMENT", "parts is empty", hint="Give at least one part, e.g. {\"shape\": \"sphere\", \"center\": [0, 0, 0.1], \"size\": [0.2, 0.3, 0.2]}")
    # the fusing voxel size, known before building so big parts get enough segments
    ext_lo, ext_hi = [1e9] * 3, [-1e9] * 3
    for p in parts:
        mirror = [1.0, -1.0] if p.get("mirror_x", False) else [1.0]
        for sx in mirror:
            if p.get("shape", "sphere") == "capsule":
                r = max(float(p.get("radius", 0.05)), float(p.get("end_radius", p.get("radius", 0.05))))
                pts = [p.get("start", (0, 0, 0)), p.get("end", (0, 0, 0))]
            else:
                sz = p.get("size", 0.1)
                r = (sz if isinstance(sz, (int, float)) else max(sz)) / 2
                pts = [p.get("center", (0, 0, 0))]
            for q in pts:
                for i in range(3):
                    c = float(q[i]) * (sx if i == 0 else 1.0)
                    ext_lo[i] = min(ext_lo[i], c - r)
                    ext_hi[i] = max(ext_hi[i], c + r)
    est_voxel = a.get("voxel_size") or max(max(h - l for l, h in zip(ext_lo, ext_hi)), 1e-6) / 110.0
    acc = ([], [])

    def gather(bm):
        # each part is built in its own small bmesh: bmesh primitive ops get slow as one bmesh grows
        off = len(acc[0])
        acc[0].extend(tuple(v.co) for v in bm.verts)
        bm.verts.index_update()
        acc[1].extend(tuple(v.index + off for v in f.verts) for f in bm.faces)
        bm.free()
    for i, p in enumerate(parts):
        bm = bmesh.new()
        shape = p.get("shape", "sphere")
        mirror = [1.0, -1.0] if p.get("mirror_x", False) else [1.0]
        for sx in mirror:
            if shape == "capsule":
                if "start" not in p or "end" not in p:
                    bm.free()
                    raise ToolError("BAD_ARGUMENT", "parts[%d]: a capsule needs start and end" % i, hint="{\"shape\": \"capsule\", \"start\": [x, y, z], \"end\": [x, y, z], \"radius\": 0.03}")
                r0 = float(p.get("radius", 0.05))
                r1 = float(p.get("end_radius", r0))
                s, e = Vector(p["start"]), Vector(p["end"])
                s.x *= sx
                e.x *= sx
                _capsule(bm, s, e, r0, r1, seg=prim_segments(max(r0, r1), est_voxel))
            else:
                if "center" not in p:
                    bm.free()
                    raise ToolError("BAD_ARGUMENT", "parts[%d]: a sphere needs center" % i, hint="{\"shape\": \"sphere\", \"center\": [x, y, z], \"size\": [x, y, z]}")
                size = p.get("size", 0.1)
                size = [size] * 3 if isinstance(size, (int, float)) else list(size)
                c = Vector(p["center"])
                c.x *= sx
                rot = Matrix.Identity(4)
                if p.get("rotation_deg"):
                    from mathutils import Euler
                    r = [math.radians(v) for v in p["rotation_deg"]]
                    r[1] *= sx
                    r[2] *= sx
                    rot = Euler(r, "XYZ").to_matrix().to_4x4()
                m = Matrix.Translation(c) @ rot @ Matrix.Diagonal((size[0] / 2, size[1] / 2, size[2] / 2, 1.0))
                seg = prim_segments(max(size) / 2, est_voxel)
                bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=1.0, matrix=m)
        gather(bm)
    me = bpy.data.meshes.new(a["name"])
    me.from_pydata(acc[0], [], acc[1])
    me.update()
    obj = bpy.data.objects.new(a["name"], me)
    core.scene().collection.objects.link(obj)
    core.set_active(obj)
    core.view_layer().update()
    size = max(obj.dimensions) or 1.0
    voxel = a.get("voxel_size") or size / 110.0
    core.run("voxel_remesh", object=obj.name, voxel_size=voxel, smooth_shading=True)
    if a["smooth"] > 0:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        for _ in range(int(a["smooth"])):
            bmesh.ops.smooth_vert(bm, verts=bm.verts, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()
    for p in obj.data.polygons:
        p.use_smooth = True
    lo, _ = core.world_bbox([obj])
    return {"object": obj.name, "verts": len(obj.data.vertices), "faces": len(obj.data.polygons), "voxel_size": round(voxel, 5),
            "dimensions": rnd(obj.dimensions), "lowest_z": round(lo.z, 4), "parts": len(parts)}


# ------------------------------------------------------------------------------------------- UVs
@tool("auto_uv")
def auto_uv(a):
    from . import tools_texture as tex
    size = int(a["texture_size"])
    margin_px = a.get("margin_px") or max(2, size // 128)          # 8 px at 1024, 16 at 2048, 4 at 512
    out = []
    for o in subjects(a.get("objects")):
        if o.type != "MESH":
            continue
        args = dict(object=o.name, method=a["method"], island_margin=margin_px / float(size), texture_size=size)
        if a.get("texel_density"):
            args["texel_density"] = a["texel_density"]
        core.run("uv_unwrap", **args)
        tm = tex.texel_map(o, 256, 256)
        st = tex.uv_stats(o, tm, 256, 256)
        dens = st.get("texel_density_px_per_m") or {}
        med = dens.get("median")
        row = {"object": o.name, "coverage": st.get("coverage"), "overlap_fraction": st.get("overlap_fraction"), "stretch_ratio": st.get("stretch_ratio"),
               "texel_density_px_per_m": round(med * size / 256.0, 1) if med else None}
        if row["overlap_fraction"] and row["overlap_fraction"] > 0.02:
            row["warning"] = "islands overlap; try method=angle_based with seams, or a smaller object set"
        out.append(row)
    if not out:
        raise ToolError("NO_OBJECTS", "No mesh objects to unwrap", hint="Pass objects, or create a mesh first.")
    return {"objects": out, "texture_size": size, "margin_px": margin_px}


# ------------------------------------------------------------------------------------------- animation
_ROLES = {
    "hips": r"(hips?|pelvis)",
    "thigh": r"(thigh|upper_?leg|upleg|leg_?upper|femur)",
    "shin": r"(shin|calf|lower_?leg|leg_?lower|knee|tibia)",
    "upper_arm": r"(upper_?arm|arm_?upper|uparm|humerus)",
    "forearm": r"(fore_?arm|lower_?arm|arm_?lower|elbow)",
}


def _side(name):
    n = name.lower()
    if re.search(r"(^l[._-]|[._-]l$|left)", n):
        return "l"
    if re.search(r"(^r[._-]|[._-]r$|right)", n):
        return "r"
    return None


def _find_bones(arm, given):
    found = {}
    for key, bone in (given or {}).items():
        if bone not in arm.pose.bones:
            raise ToolError("BONE_NOT_FOUND", "bones.%s names %r, which is not in %s" % (key, bone, arm.name),
                            hint="Bones: %s" % [b.name for b in arm.pose.bones])
        found[key] = bone
    for b in arm.pose.bones:
        base = re.sub(r"(^[lr][._-]|[._-][lr]$|left|right)", "", b.name.lower())
        for role, pat in _ROLES.items():
            if re.search(pat, base.replace(".", "_").replace(" ", "_")):
                key = role if role == "hips" else "%s_%s" % (role, _side(b.name) or "?")
                if not key.endswith("?"):
                    found.setdefault(key, b.name)
                break
    if "hips" not in found:
        for b in arm.pose.bones:
            if "root" in b.name.lower():
                found["hips"] = b.name
                break
    for b in arm.pose.bones:                 # a rig with no upper-arm bone by name: the shoulder bone swings the arm
        sd = _side(b.name)
        if sd and "shoulder" in b.name.lower() and "upper_arm_" + sd not in found:
            found["upper_arm_" + sd] = b.name
    return found


def _axis_rot(arm, pb, world_axis, deg):
    """A pose rotation for this bone that turns it about a world axis, whatever the bone's roll."""
    rest = (arm.matrix_world.to_3x3() @ pb.bone.matrix_local.to_3x3())
    local = rest.inverted() @ Vector(world_axis)
    return Quaternion(local.normalized(), math.radians(deg))


def _interp(keys, t):
    t %= 1.0
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            return v0 + (v1 - v0) * ((t - t0) / (t1 - t0) if t1 > t0 else 0.0)
    return keys[-1][1]


@tool("walk_cycle")
def walk_cycle(a):
    arm = core.get_obj(a, "armature", required=True)
    if arm.type != "ARMATURE":
        raise ToolError("NOT_AN_ARMATURE", "%r is a %s" % (arm.name, arm.type), hint="Pass the armature object made by armature_create.")
    bones = _find_bones(arm, a.get("bones"))
    need = ["thigh_l", "thigh_r"]
    missing = [k for k in need if k not in bones]
    if missing:
        raise ToolError("BONES_NOT_RECOGNISED", "Could not find %s by name" % missing,
                        hint="Pass bones={\"thigh_l\": name, \"thigh_r\": name, \"shin_l\": ..., \"shin_r\": ..., \"upper_arm_l\": ..., \"upper_arm_r\": ..., \"forearm_l\": ..., "
                             "\"forearm_r\": ..., \"hips\": ...}. Bones here: %s" % [b.name for b in arm.pose.bones])
    n = int(a["cycle_frames"])
    f0 = int(a["start_frame"])
    S, A, K = a["stride_deg"], a["arm_swing_deg"], a["knee_bend_deg"]
    fwd = Vector(a["forward"]).normalized()
    side = fwd.cross(Vector((0, 0, 1))).normalized()       # turning about this axis by a positive angle swings a hanging limb forward
    # one leg through a cycle, t=0 is its heel strike in front (contact), 0.125 down, 0.25 passing (it carries the weight),
    # 0.375 up, 0.5 it is the back leg at the other foot's contact, then it lifts and swings through
    # through the stance the thigh angle follows asin(sin S * (1 - 4t)), so the planted foot travels back at an even speed
    thigh = [(0, S), (0.125, 0.5 * S), (0.25, 0.0), (0.375, -0.5 * S), (0.5, -S), (0.625, -0.45 * S), (0.75, 0.35 * S), (0.875, 0.95 * S), (1, S)]
    # the knee stays nearly straight until the other foot lands (0.5): the heel peels up with the toe still down, so both
    # feet share the weight for a moment (a walk is never airborne), then it folds to clear the ground
    knee = [(0, 4), (0.125, 0.3 * K), (0.25, 5), (0.375, 4), (0.5, 0.16 * K), (0.625, K), (0.75, K), (0.875, 0.35 * K), (1, 4)]
    leg_len = 0.0
    for key in ("thigh_l", "shin_l"):
        if key in bones:
            leg_len += arm.pose.bones[bones[key]].bone.length * arm.matrix_world.to_scale().z
    bob = [(0, 0.0), (0.125, -a["bounce"] * leg_len), (0.25, 0.0), (0.375, 0.6 * a["bounce"] * leg_len), (0.5, 0.0)]
    steps = sorted({int(round(n * t)) for t in (0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1)})
    TQ = float(a.get("torso", 1.0) or 0.0)
    up = Vector((0, 0, 1))
    left = up.cross(fwd).normalized()
    torso = {}
    if TQ:
        from .tools_motion import roles as _motion_roles
        R = _motion_roles(arm)
        fps = core.scene().render.fps / core.scene().render.fps_base
        torso = {"hips": bones.get("hips"), "spine": next((x for x in R.get("spine", []) if x != bones.get("hips")), None),
                 "chest": (R.get("chest") or [None])[0], "neck": (R.get("neck") or [None])[0], "head": (R.get("head") or [None])[0],
                 "up": up, "fwd": fwd, "side": side, "d1": 1.5 * fps / 24.0 / n, "d2": 3.0 * fps / 24.0 / n}
        if torso["spine"] == torso["chest"]:
            torso["spine"] = None
    leg_steps = set(steps)
    if TQ:
        steps = sorted(leg_steps | {int(round(n * k / 12.0)) for k in range(13)})   # the torso is keyed every 1/12 cycle
    used = []
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"

    def key_rot(role, frame, deg):
        if role not in bones:
            return
        pb = arm.pose.bones[bones[role]]
        pb.rotation_quaternion = _axis_rot(arm, pb, side, deg)
        pb.keyframe_insert("rotation_quaternion", frame=frame)
        if bones[role] not in used:
            used.append(bones[role])

    for st in steps:
        t = st / float(n)
        frame = f0 + st
        if st in leg_steps:
            for s, off in (("l", 0.0), ("r", 0.5)):
                tl = t + off
                key_rot("thigh_" + s, frame, _interp(thigh, tl))
                key_rot("shin_" + s, frame, -_interp(knee, tl))
                swing = -A * math.cos(2 * math.pi * tl)                      # the arm is back when the same-side leg is forward
                key_rot("upper_arm_" + s, frame, swing)
                key_rot("forearm_" + s, frame, a["elbow_bend_deg"] + max(0.0, swing) * 0.5)
            if "hips" in bones and leg_len:
                pb = arm.pose.bones[bones["hips"]]
                dz = _interp(bob, (t * 2) % 1.0 * 0.5)
                rest = arm.matrix_world.to_3x3() @ pb.bone.matrix_local.to_3x3()
                sway = Vector((0, 0, 0))
                if TQ:
                    # the weight moves over the standing foot (left foot stands at t = 0.25)
                    sway = left * (0.017 * leg_len * TQ * math.sin(2 * math.pi * t))
                pb.location = rest.inverted() @ (Vector((0, 0, dz)) + sway)
                pb.keyframe_insert("location", frame=frame)
                if bones["hips"] not in used:
                    used.append(bones["hips"])
        if TQ:
            for bone, rots in _torso_keys(t, n, TQ, torso):
                pb = arm.pose.bones[bone]
                q = Quaternion()
                for axis, deg in rots:
                    q = _axis_rot(arm, pb, axis, deg) @ q
                pb.rotation_quaternion = q
                pb.keyframe_insert("rotation_quaternion", frame=frame)
                if bone not in used:
                    used.append(bone)
    planted = _plant_feet(arm, bones, f0, n) if a.get("plant_feet", True) and "hips" in bones else None
    act = arm.animation_data.action if arm.animation_data else None
    cyc = 0
    if act is not None:
        from .tools_anim import fcurve_sets
        for _bag, curves in fcurve_sets(arm):
            for fc in curves:
                if not any(m.type == "CYCLES" for m in fc.modifiers):
                    fc.modifiers.new("CYCLES")
                cyc += 1
    sc = core.scene()
    if a["set_scene_range"]:
        sc.frame_start, sc.frame_end = f0, f0 + n - 1
    sc.frame_set(f0)
    roles = {"contact": f0, "down": f0 + int(round(n * 0.125)), "passing": f0 + int(round(n * 0.25)), "up": f0 + int(round(n * 0.375)),
             "contact_other_foot": f0 + n // 2}
    return {"armature": arm.name, "bones_used": bones, "not_found": [k for k in ("shin_l", "shin_r", "upper_arm_l", "upper_arm_r", "forearm_l", "forearm_r", "hips") if k not in bones],
            "cycle_frames": n, "frame_range": [f0, f0 + n - 1], "poses": roles, "looping_curves": cyc, "keyed_bones": used,
            "feet_planted": planted}


def _torso_keys(t, n, TQ, T):
    """The body above the legs in a walk: the pelvis turns with the forward leg (5 degrees) and drops on the swinging
    side (4 degrees); the chest turns and tilts the other way 1.5 frames later; the neck and head steady the gaze 3 frames
    later and nod with the bob. Rotations are local, about world axes; children add to their parents."""
    up, fwd, side = T["up"], T["fwd"], T["side"]
    Y, Rl = 5.0 * TQ, 4.0 * TQ
    c = lambda d: math.cos(2 * math.pi * (t - d))
    s_ = lambda d: math.sin(2 * math.pi * (t - d))
    out = []
    if T["hips"]:
        out.append((T["hips"], [(up, -Y * c(0)), (fwd, Rl * s_(0))]))
    upper = [(T["spine"], 0.4), (T["chest"], 0.6)] if T["spine"] else [(T["chest"], 1.0)]
    for bone, w in upper:
        if bone:
            out.append((bone, [(up, w * 1.6 * Y * c(T["d1"])), (fwd, -w * 1.3 * Rl * s_(T["d1"]))]))
    for bone, w in ((T["neck"], 0.4), (T["head"], 0.6)):
        if bone:
            out.append((bone, [(up, -w * 0.6 * Y * c(T["d2"])), (fwd, w * 0.3 * Rl * s_(T["d2"])),
                               (side, w * 2.0 * TQ * math.cos(4 * math.pi * (t - T["d2"])))]))
    return [(b, r) for b, r in out if b]


def _foot_ends(arm, shin_name):
    """The bone ends that meet the ground at the end of a leg, and how high each sits above the ground at rest."""
    chain = [arm.pose.bones[shin_name]]
    while chain[-1].children:
        chain.append(min(chain[-1].children, key=lambda c: (arm.matrix_world @ c.bone.tail_local).z))
    mw = arm.matrix_world
    ends = []
    for pb in chain[1:] or chain:
        ends += [(pb.name, "head", (mw @ pb.bone.head_local).z), (pb.name, "tail", (mw @ pb.bone.tail_local).z)]
    return ends


def foot_low(arm, ends, ground_rest):
    """Where the sole is now: each bone end lowered by its rest height above the ground (so an ankle 8 cm up at rest stands
    for the heel under it); the lowest of them."""
    mw = arm.matrix_world
    out = 1e9
    for name, which, z0 in ends:
        pb = arm.pose.bones[name]
        z = (mw @ (pb.head if which == "head" else pb.tail)).z
        out = min(out, z - (z0 - ground_rest))
    return out


def _plant_feet(arm, bones, f0, n):
    """Key the hips height on every frame so the lowest foot stands on the ground: the body drops as the legs spread at
    contact and rises over the passing leg, and no planted foot floats or sinks."""
    legs = [bones[k] for k in ("shin_l", "shin_r") if k in bones]
    if len(legs) < 2:
        return None
    hips = arm.pose.bones[bones["hips"]]
    pos_mode = arm.data.pose_position
    arm.data.pose_position = "REST"
    core.view_layer().update()
    ends = [_foot_ends(arm, s) for s in legs]
    ground = min(z for e in ends for _n, _w, z in e)
    arm.data.pose_position = pos_mode
    sc = core.scene()
    rest = arm.matrix_world.to_3x3() @ hips.bone.matrix_local.to_3x3()
    inv = rest.inverted()
    fc_lock = []
    worst = 0.0
    for i in range(n + 1):
        sc.frame_set(f0 + i)
        low = min(foot_low(arm, e, ground) for e in ends)
        world = rest @ Vector(hips.location)
        world.z -= low - ground
        hips.location = inv @ world
        hips.keyframe_insert("location", frame=f0 + i)
        worst = max(worst, abs(low - ground))
        fc_lock.append(i)
    return {"frames": len(fc_lock), "largest_correction": round(worst, 4)}


# ------------------------------------------------------------------------------------------- presentation
def _clear_stage():
    for o in list(core.scene_objects()):
        if o.name.startswith(STAGE):
            data = o.data
            kind = o.type
            bpy.data.objects.remove(o, do_unlink=True)
            if data is not None and data.users == 0:
                {"MESH": bpy.data.meshes, "LIGHT": bpy.data.lights, "CAMERA": bpy.data.cameras}[kind].remove(data)


def _backdrop(center, floor_z, radius, yaw, grey):
    """A floor that curves up into a wall behind the subject, so no horizon line or black void shows."""
    prof = [(-9.0, 0.0), (2.2, 0.0)]
    for i in range(1, 9):
        t = math.pi / 2 * i / 8.0
        prof.append((2.2 + 2.0 * math.sin(t), 2.0 - 2.0 * math.cos(t)))
    prof.append((4.2, 9.0))
    verts, faces = [], []
    for y, z in prof:
        verts += [(-12.0 * radius, y * radius, z * radius), (12.0 * radius, y * radius, z * radius)]
    for i in range(len(prof) - 1):
        faces.append((2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2))
    me = bpy.data.meshes.new(STAGE + "Backdrop")
    me.from_pydata(verts, [], faces)
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(STAGE + "Backdrop", me)
    core.scene().collection.objects.link(ob)
    ob.matrix_world = Matrix.Translation((center.x, center.y, floor_z)) @ Matrix.Rotation(yaw, 4, "Z")
    m = bpy.data.materials.get(STAGE + "Paper") or bpy.data.materials.new(STAGE + "Paper")
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (grey, grey, grey * 1.02, 1.0)
    b.inputs["Roughness"].default_value = 0.95
    me.materials.append(m)
    ob["mf_stage"] = True
    return ob


def _card_material(name, emit):
    m = bpy.data.materials.get(STAGE + name) or bpy.data.materials.new(STAGE + name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    if emit:
        b.inputs["Base Color"].default_value = (1, 1, 1, 1)
        b.inputs["Emission Color"].default_value = (1.0, 0.98, 0.95, 1)
        b.inputs["Emission Strength"].default_value = emit
    else:
        b.inputs["Base Color"].default_value = (0.004, 0.004, 0.004, 1)
        b.inputs["Roughness"].default_value = 0.9
    return m


def _reflection_cards(center, radius, az):
    """What a product photographer puts round chrome and glass: tall strip softboxes and a large overhead box, which
    show as crisp bright bands, and black flags between them, which show as dark bands. A mirror-like surface is
    only as interesting as what it reflects; a soft studio image alone makes chrome look like grey plastic.
    The cards are seen only in reflections and refractions: the camera does not see them and they light nothing."""
    cards = []
    # (name, azimuth from the camera, elevation, width, height, emission or None for a black flag)
    spec = [("Strip_L", -62, 8, 0.45, 3.4, 6.0), ("Strip_R", 70, 8, 0.45, 3.4, 4.5),
            ("Top", 0, 78, 2.6, 1.6, 3.5), ("Strip_Back", 175, 18, 0.5, 2.6, 4.0),
            ("Flag_L", -105, 10, 1.4, 3.4, None), ("Flag_R", 112, 10, 1.4, 3.4, None),
            ("Flag_Front", 25, 5, 0.9, 1.4, None)]
    dist = radius * 3.0
    for name, a_off, elev, w, h, emit in spec:
        aa = az + math.radians(a_off)
        e = math.radians(elev)
        v = Vector((math.sin(aa) * math.cos(e), -math.cos(aa) * math.cos(e), math.sin(e)))
        pos = center + v * dist
        fwd = (center - pos).normalized()
        upv = Vector((0, 0, 1)) if abs(fwd.z) < 0.95 else Vector((0, 1, 0))
        rt = fwd.cross(upv).normalized()
        upv = rt.cross(fwd).normalized()
        hw, hh = w * radius / 2, h * radius / 2
        verts = [pos - rt * hw - upv * hh, pos + rt * hw - upv * hh, pos + rt * hw + upv * hh, pos - rt * hw + upv * hh]
        me = bpy.data.meshes.new(STAGE + "Card_" + name)
        me.from_pydata([tuple(p) for p in verts], [], [(0, 1, 2, 3)])
        me.materials.append(_card_material("Softbox" if emit else "Flag", emit))
        ob = bpy.data.objects.new(STAGE + "Card_" + name, me)
        core.scene().collection.objects.link(ob)
        for attr, val in (("visible_camera", False), ("visible_diffuse", False), ("visible_shadow", False),
                          ("visible_volume_scatter", False), ("visible_glossy", True), ("visible_transmission", True)):
            setattr(ob, attr, val)
        ob["mf_stage"] = True
        cards.append(ob.name)
    return cards


def fit_distance(corners, center, d, right, up, lens, aspect, margin):
    """How far back along d a camera must sit for every corner to fall inside the frame with a margin."""
    if aspect >= 1.0:
        tx = 18.0 / lens
        ty = tx / aspect
    else:
        ty = 18.0 / lens
        tx = ty * aspect
    tx *= (1.0 - margin)
    ty *= (1.0 - margin)
    dist = 0.0
    for c in corners:
        v = c - center
        dist = max(dist, v.dot(d) + abs(v.dot(right)) / tx, v.dot(d) + abs(v.dot(up)) / ty)
    return dist


def _corners(objs):
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objs:
        oe = o.evaluated_get(dg)
        pts += [oe.matrix_world @ Vector(c) for c in oe.bound_box]
    return pts


_STYLES = {
    # backdrop grey (linear), world strength, key power per m^2 of distance, target display value of the backdrop
    "studio": (0.42, 0.35, 28.0, 0.62),
    "light": (0.80, 0.55, 26.0, 0.86),
    "dark": (0.035, 0.10, 30.0, 0.13),
}


def bundled_hdri(name):
    """Path of one of the environment images that ship with Blender (studio, courtyard, forest, city, interior,
    sunrise, sunset, night), or None."""
    try:
        base = bpy.utils.system_resource("DATAFILES", path=os.path.join("studiolights", "world"))
    except Exception:  # noqa: BLE001
        return None
    p = os.path.join(base or "", name + ".exr")
    return p if base and os.path.isfile(p) else None


def photo_colour(sc):
    """AgX with a little more contrast: highlights roll off like film instead of clipping like the Standard view."""
    vs = sc.view_settings
    try:
        vs.view_transform = "AgX"
    except TypeError:
        try:
            vs.view_transform = "Filmic"
        except TypeError:
            return
    looks = [i.identifier for i in vs.bl_rna.properties["look"].enum_items]
    for want in ("AgX - Medium High Contrast", "Medium High Contrast", "AgX - Base Contrast", "None"):
        if want in looks:
            vs.look = want
            break


def use_gpu_cycles(sc):
    """Cycles on the graphics card when there is one; the CPU otherwise. Returns the device in use."""
    from .tools_editors import set_cycles_device
    try:
        return set_cycles_device("gpu")["device"]
    except Exception:  # noqa: BLE001
        sc.cycles.device = "CPU"
        return "CPU"


def lens_fstop(lens_mm, distance, depth):
    """The aperture that keeps a subject `depth` metres deep sharp at `distance` (total depth of field about 1.4 times
    the subject) while what lies well behind it softens, as in a product photograph."""
    f = lens_mm / 1000.0
    c = 0.00003                                     # circle of confusion for a 36 mm frame
    n = (1.4 * depth) * f * f / (2.0 * c * distance * distance)
    return max(2.8, min(22.0, n))


@tool("studio_shot")
def studio_shot(a):
    from . import tools_scene as ts
    objs = [o for o in subjects(a.get("objects")) if o.type in ("MESH", "CURVE", "FONT", "SURFACE", "META", "CURVES", "GREASEPENCIL")]
    if not objs:
        raise ToolError("NO_OBJECTS", "Nothing to photograph", hint="Pass objects, or build a model first.")
    sc = core.scene()
    _clear_stage()
    if a.get("frame") is not None:
        sc.frame_set(int(a["frame"]))
    pts = _corners(objs)
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    center = (lo + hi) / 2
    radius = max(0.02, (hi - lo).length / 2)
    grey, world_strength, key_power, target = _STYLES[a["style"]]
    photo = a.get("look", "photo") == "photo"
    az = math.radians(a["azimuth_deg"])
    el = math.radians(a["elevation_deg"])
    # azimuth 0 looks at the front (the -Y side); positive turns the camera toward the subject's left (+X)
    d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))).normalized()
    right = Vector((0, 0, 1)).cross(d).normalized()
    up = d.cross(right).normalized()
    res = a.get("resolution")
    if not res:
        w = max(abs((p - center).dot(right)) for p in pts)
        h = max(abs((p - center).dot(up)) for p in pts)
        res = [1280, 960] if w >= h * 0.9 else [960, 1280]
    aspect = res[0] / float(res[1])
    dist = fit_distance(pts, center, d, right, up, a["lens"], aspect, a["margin"])
    cd = bpy.data.cameras.new(STAGE + "Camera")
    cd.lens = a["lens"]
    cd.clip_start = max(0.001, dist * 0.02)
    cd.clip_end = dist * 40 + 10
    cam = bpy.data.objects.new(STAGE + "Camera", cd)
    sc.collection.objects.link(cam)
    cam.matrix_world = eye.basis_matrix(right, up, d, center + d * dist)
    sc.camera = cam
    if photo and a.get("depth_of_field", True):
        cd.dof.use_dof = True
        cd.dof.focus_distance = dist
        cd.dof.aperture_fstop = lens_fstop(a["lens"], dist, (hi - lo).length)
    stage = [cam.name]
    if a["backdrop"]:
        stage.append(_backdrop(center, lo.z, radius, math.atan2(d.x, -d.y), grey).name)
    ld = radius * 3.2

    def light(name, az_off, elev, power, size):
        aa = az + math.radians(az_off)
        v = Vector((math.sin(aa) * math.cos(math.radians(elev)), -math.cos(aa) * math.cos(math.radians(elev)), math.sin(math.radians(elev))))
        o = ts._new_light(STAGE + name, "AREA", center + v * ld, center, power * ld * ld, (1, 1, 1), size)
        stage.append(o.name)
        return o

    k = key_power * a["strength"]
    hdri = bundled_hdri(a.get("environment") or "studio") if photo else None
    if hdri:
        # a real studio all round: metal, glass and paint reflect softboxes and walls instead of an empty grey, and the
        # shadows fill from every side. The lights stay for shape: a large soft key, less fill, a rim.
        light("Key", -40, 42, k * 0.8, radius * 3.0)
        light("Fill", 55, 12, k / 6.0, radius * 4.0)
        light("Rim", 150, 45, k * 1.0, radius * 1.6)
        ts.set_world(None, world_strength * 1.6, hdri, math.degrees(az) + 20.0)
        if a.get("reflection_cards", True):
            stage += _reflection_cards(center, radius, az)
    else:
        light("Key", -40, 42, k, radius * 2.2)                   # 40 degrees to one side, above: shape and a soft shadow
        light("Fill", 55, 12, k / 3.5, radius * 4.0)             # opposite side, near camera height, about a third of the key
        light("Rim", 150, 45, k * 1.3, radius * 1.6)             # behind, to separate the outline from the backdrop
        ts.set_world((grey * 1.1 + 0.25, grey * 1.1 + 0.25, grey * 1.1 + 0.27), world_strength)
    r = sc.render
    engine = a.get("engine") or ("cycles" if photo else "eevee")
    eng = {"eevee": None, "cycles": "CYCLES"}[engine]
    if eng is None:
        eng = next(e for e in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE") if e in [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] or True)
        try:
            r.engine = eng
        except TypeError:
            r.engine = "BLENDER_EEVEE"
        for attr, val in (("taa_render_samples", 64), ("use_raytracing", True), ("use_shadows", True)):
            if hasattr(sc.eevee, attr):
                try:
                    setattr(sc.eevee, attr, val)
                except Exception:  # noqa: BLE001
                    pass
    else:
        r.engine = "CYCLES"
        device = use_gpu_cycles(sc)
        sc.cycles.samples = 160 if device == "GPU" else 96
        for attr, val in (("use_adaptive_sampling", True), ("adaptive_threshold", 0.015), ("use_denoising", True),
                          ("max_bounces", 8), ("glossy_bounces", 6), ("transmission_bounces", 8),
                          # a bound on the render: on a busy or small graphics card sampling stops after this many
                          # seconds and the denoiser finishes the picture, instead of the call running on for minutes
                          ("time_limit", 75.0)):
            try:
                setattr(sc.cycles, attr, val)
            except Exception:  # noqa: BLE001
                pass
    r.resolution_x, r.resolution_y, r.resolution_percentage = int(res[0]), int(res[1]), 100
    r.film_transparent = False
    if photo:
        photo_colour(sc)
    else:
        try:
            sc.view_settings.view_transform = "Standard"
            sc.view_settings.look = "None"
        except Exception:  # noqa: BLE001
            pass
    sc.view_settings.exposure = 0.0
    sc.view_settings.gamma = 1.0
    if hasattr(r.image_settings, "media_type"):
        r.image_settings.media_type = "IMAGE"
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.use_file_extension = False
    path = core.out_path(a.get("filepath"), "studio_shot")

    full_samples = sc.cycles.samples if r.engine == "CYCLES" else None

    def render(pct):
        r.resolution_percentage = pct
        if full_samples:
            sc.cycles.samples = full_samples if pct == 100 else 24
        tgt = core.render_target(path)
        r.filepath = tgt
        bpy.ops.render.render(write_still=True)
        core.land_file(tgt, path)
        return eye.read_png(path)[..., :3]

    exposure = 0.0
    clipped = 0.0
    if a["auto_exposure"]:
        for _ in range(4):
            img = render(20)
            hh, ww = img.shape[:2]
            b = max(2, hh // 12)
            border = np.concatenate([img[:b].reshape(-1, 3), img[:, :b].reshape(-1, 3), img[:, -b:].reshape(-1, 3)])
            lum = float(np.median(border.mean(axis=1))) if a["backdrop"] else float(np.median(img.mean(axis=2)))
            clipped = float((img.max(axis=2) > 0.985).mean())
            stops = 2.2 * math.log2(max(1e-3, target) / max(1e-3, lum))
            # never let the subject blow out: the brightest 2% of the picture may reach 0.93 and no more
            high = float(np.percentile(img.max(axis=2), 98))
            stops_high = 2.2 * math.log2(0.93 / max(1e-3, high)) if high < 0.985 else -0.8
            stops = min(stops, stops_high)
            if abs(stops) < 0.1:
                break
            exposure = max(-6.0, min(4.0, exposure + stops))
            sc.view_settings.exposure = exposure
    img = render(100)
    clipped = float((img.max(axis=2) > 0.985).mean())
    # how much of the frame the subject fills, from the projected corners
    ex = max(abs((p - center).dot(right)) / max(1e-9, (dist - (p - center).dot(d))) for p in pts)
    ey = max(abs((p - center).dot(up)) / max(1e-9, (dist - (p - center).dot(d))) for p in pts)
    tx = 18.0 / a["lens"] if aspect >= 1 else 18.0 / a["lens"] * aspect
    ty = tx / aspect
    out = {"filepath": path, "images": [path], "resolution": [int(res[0]), int(res[1])], "camera": cam.name, "stage_objects": stage,
           "exposure": round(exposure, 2), "clipped_fraction": round(clipped, 4), "subject_fill": [round(ex / tx, 3), round(ey / ty, 3)],
           "mean_color": rnd(img.reshape(-1, 3).mean(axis=0), 3), "style": a["style"], "look": "photo" if photo else "clean",
           "engine": engine}
    if clipped > 0.03:
        out["warning"] = "parts of the picture are blown out to white; lower strength or use a darker style"
    return out


# ------------------------------------------------------------------------------------------- requirements
def hue_family(c):
    h, s, v = colorsys.rgb_to_hsv(*[max(0.0, min(1.0, float(x))) for x in c[:3]])
    if v < 0.15:
        return "black"
    if s < 0.18 or (s < 0.32 and v > 0.8):          # cream and off-white count as white
        return "white" if v > 0.75 else "grey"
    h *= 360
    if h < 20 or h >= 335:
        return "red"
    if h < 45:
        return "brown" if v < 0.6 else "orange"
    if h < 70:
        return "yellow" if v > 0.55 else "brown"
    if h < 170:
        return "green"
    if h < 265:
        return "blue"
    return "purple"


def scene_colours(objs):
    fams = {}
    for o in objs:
        if o.type != "MESH":
            continue
        for m in o.data.materials:
            if m is None:
                continue
            cols = []
            if m.use_nodes:
                b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if b is not None and not b.inputs["Base Color"].links:
                    cols.append(core.to_srgb(list(b.inputs["Base Color"].default_value)[:3]))
                elif b is not None and not any(n.type == "TEX_IMAGE" and n.image for n in m.node_tree.nodes):
                    # a procedural material (material_preset, material_procedural): its main colour is kept as the viewport colour
                    cols.append(core.to_srgb(list(m.diffuse_color)[:3]))
                for n in m.node_tree.nodes:
                    if n.type == "TEX_IMAGE" and n.image and n.image.size[0] and n.image.colorspace_settings.name == "sRGB":
                        px = np.array(n.image.pixels[:], dtype=np.float32).reshape(-1, 4)[:, :3]
                        q = (px[::max(1, len(px) // 20000)] * 7.99).astype(int)
                        keys, counts = np.unique(q, axis=0, return_counts=True)
                        cols += [((k + 0.5) / 8.0).tolist() for k in keys[np.argsort(-counts)][:6]]
            else:
                cols.append(core.to_srgb(list(m.diffuse_color)[:3]))
            for c in cols:
                fams.setdefault(hue_family(c), set()).add(m.name)
    return {k: sorted(v) for k, v in fams.items()}


def _reqs():
    raw = core.scene().get("mf_requirements")
    return json.loads(raw) if raw else {"request": "", "items": []}


def _save_reqs(d):
    core.scene()["mf_requirements"] = json.dumps(d)


def _measure(item, objs):
    """(status, evidence) for a requirement with a measurable check, or (None, '') when it needs eyes."""
    c = item.get("check")
    if not c:
        return None, ""
    t = c.get("type")
    meshes = [o for o in objs if o.type == "MESH"]
    if t == "dimension":
        if c.get("object"):                                   # the size of one part ("the body is 0.3 m wide"), not of the whole model
            one = core.scene().objects.get(str(c["object"]))
            if one is None:
                return "not met", "no object named %r to measure" % c["object"]
            meshes = [one]
        lo, hi = core.world_bbox(meshes)
        dims = [hi.x - lo.x, hi.y - lo.y, hi.z - lo.z]
        axis = str(c.get("axis", "max")).lower()
        v = dims["xyz".index(axis)] if axis in ("x", "y", "z") else max(dims)
        want = float(c.get("value", 0))
        tol = float(c.get("tolerance", 0.08))
        lo_v, hi_v = c.get("min", want * (1 - tol)), c.get("max", want * (1 + tol))
        return ("met" if lo_v <= v <= hi_v else "not met"), "%s size is %.4g m, wanted %.4g to %.4g" % (axis, v, lo_v, hi_v)
    if t == "colour" or t == "color":
        fams = scene_colours(meshes)
        want = [str(f).lower() for f in (c.get("families") or [c.get("family")]) if f]
        hit = [f for f in want if f in fams]
        return ("met" if len(hit) == len(want) else "partly" if hit else "not met"), "colour families in use: %s" % sorted(fams)
    if t == "triangles_max" or t == "triangles_min":
        dg = bpy.context.evaluated_depsgraph_get()
        tris = 0
        for o in meshes:
            me = o.evaluated_get(dg).to_mesh()
            tris += sum(len(p.vertices) - 2 for p in me.polygons)
            o.evaluated_get(dg).to_mesh_clear()
        ok = tris <= c["value"] if t == "triangles_max" else tris >= c["value"]
        return ("met" if ok else "not met"), "%d triangles (%s %d)" % (tris, "limit" if t == "triangles_max" else "at least", c["value"])
    if t == "part":
        pat = re.compile(str(c.get("name", "")), re.I)
        n = sum(1 for o in core.scene_objects() if pat.search(o.name) and not o.name.startswith(STAGE))
        need = int(c.get("count", 1))
        if n >= need:
            return "met", "%d objects named like %r" % (n, c.get("name"))
        return None, "%d objects named like %r, wanted %d: if the part is modelled inside another object, judge it from a render" % (n, c.get("name"), need)
    if t == "rigged":
        arms = [o for o in core.scene_objects() if o.type == "ARMATURE"]
        n = max([len(x.data.bones) for x in arms] or [0])
        need = int(c.get("min_bones", 1))
        skinned = [o.name for o in meshes if any(m.type == "ARMATURE" and m.object for m in o.modifiers)]
        ok = n >= need and len(skinned) > 0
        return ("met" if ok else "partly" if n else "not met"), "armature bones %d (wanted %d); skinned meshes %s" % (n, need, skinned)
    if t == "animated":
        names = [o.name for o in core.scene_objects() if o.animation_data and (o.animation_data.action or len(o.animation_data.nla_tracks))]
        sc = core.scene()
        n = sc.frame_end - sc.frame_start + 1
        want = c.get("frames")
        ok = bool(names) and (want is None or n == int(want))
        return ("met" if ok else "partly" if names else "not met"), "animated: %s; scene range is %d frames%s" % (names, n, "" if want is None else " (wanted %d)" % want)
    return None, ""


@tool("requirements")
def requirements(a):
    act = a["action"]
    d = _reqs()
    if act == "set":
        items = a.get("items") or []
        if not items:
            raise ToolError("MISSING_ARGUMENT", "action=set needs items",
                            hint="One item per thing the user asked for: {\"text\": \"red body\", \"kind\": \"color\", \"check\": {\"type\": \"colour\", \"families\": [\"red\"]}}")
        out = []
        for i, it in enumerate(items):
            if isinstance(it, str):
                it = {"text": it}
            if not it.get("text"):
                raise ToolError("BAD_ARGUMENT", "items[%d] has no text" % i, hint="Each item needs text: the requirement in the user's words.")
            out.append({"id": "R%d" % (i + 1), "text": it["text"], "kind": it.get("kind", "other"), "check": it.get("check"), "status": "open", "evidence": ""})
        d = {"request": a.get("request") or "", "items": out}
        _save_reqs(d)
    elif act == "mark":
        # one id, or several at once: items=[{id, status, evidence}, ...]
        marks = a.get("items") or [{"id": a.get("id"), "status": a.get("status"), "evidence": a.get("evidence")}]
        for mk in marks:
            mk = mk if isinstance(mk, dict) else {"id": mk, "status": a.get("status"), "evidence": a.get("evidence")}
            it = next((x for x in d["items"] if x["id"] == mk.get("id")), None)
            if it is None:
                raise ToolError("NOT_FOUND", "No requirement with id %r" % mk.get("id"), hint="Ids: %s" % [x["id"] for x in d["items"]])
            if mk.get("status") not in ("met", "partly", "not met"):
                raise ToolError("BAD_ARGUMENT", "status must be met, partly or not met (for %s)" % mk.get("id"),
                                hint="Example: {\"action\": \"mark\", \"id\": \"R3\", \"status\": \"met\", \"evidence\": \"two knobs visible in the front render\"}, "
                                     "or several: {\"action\": \"mark\", \"items\": [{\"id\": \"R3\", \"status\": \"met\", \"evidence\": \"...\"}]}")
            it["status"], it["evidence"] = mk["status"], mk.get("evidence") or ""
            it["judged_by"] = "eye"
        _save_reqs(d)
    elif act == "check":
        if not d["items"]:
            raise ToolError("NO_REQUIREMENTS", "No requirements are recorded", hint="Call requirements action=set with one item per thing the user asked for.")
        objs = subjects(a.get("objects"))
        for it in d["items"]:
            st, ev = _measure(it, objs)
            if st is not None:
                it["status"], it["evidence"], it["judged_by"] = st, ev, "measured"
            elif it.get("judged_by") != "eye":
                it["status"] = "open"
                it["evidence"] = ev or "needs a look at a render"
        _save_reqs(d)
    elif act == "clear":
        d = {"request": "", "items": []}
        _save_reqs(d)
    counts = {k: sum(1 for x in d["items"] if x["status"] == k) for k in ("met", "partly", "not met", "open")}
    res = {"request": d["request"], "items": [{k: x.get(k) for k in ("id", "text", "kind", "status", "evidence")} for x in d["items"]], "counts": counts,
           "all_met": bool(d["items"]) and counts["met"] == len(d["items"])}
    need_eyes = [x["id"] for x in d["items"] if x["status"] == "open"]
    if need_eyes:
        res["look_and_mark"] = need_eyes
    return res


# ------------------------------------------------------------------------------------------- finish
def critical_issues(objs):
    """Problems that make an asset unfinished whatever its purpose. Returns [{object, issue, fix}]."""
    out = []
    for o in objs:
        if o.type != "MESH":
            continue
        if not len(o.data.polygons):
            out.append({"object": o.name, "issue": "no faces", "fix": "delete_object, or build the mesh"})
            continue
        rig = next((m.object for m in o.modifiers if m.type == "ARMATURE" and m.object), None)
        if any(abs(s - 1.0) > 1e-4 for s in o.scale) and rig is None and o.parent is None:
            out.append({"object": o.name, "issue": "scale is not applied (%s)" % rnd(o.scale, 3), "fix": "apply_transforms object=%s" % o.name})
        if rig is not None and (any(abs(s - 1.0) > 1e-4 for s in o.scale) or any(abs(s - 1.0) > 1e-4 for s in rig.scale)):
            out.append({"object": o.name, "issue": "the rig or its mesh is scaled (rig %s, mesh %s)" % (rnd(rig.scale, 3), rnd(o.scale, 3)),
                        "fix": "finalize_asset applies a uniform rig scale; for a stretched one, set the armature scale back to 1 and size the character by its mesh and bones"})
        bm = bmesh.new()
        bm.from_mesh(o.data)
        zero = sum(1 for f in bm.faces if f.calc_area() < 1e-12)
        vol = bm.calc_volume(signed=True) if all(e.is_manifold for e in bm.edges) and len(bm.faces) > 3 else 1.0
        loose = sum(1 for v in bm.verts if not v.link_faces)
        bm.free()
        if vol < 0:
            out.append({"object": o.name, "issue": "normals point inward", "fix": "edit_normals object=%s action=recalculate_outside" % o.name})
        if zero:
            out.append({"object": o.name, "issue": "%d zero-area faces" % zero, "fix": "edit_merge_by_distance object=%s" % o.name})
        if loose:
            out.append({"object": o.name, "issue": "%d loose vertices" % loose, "fix": "finalize_asset removes them"})
    return out


def _apply_rig_scales(objs):
    """A character sized by scaling its armature keeps that scale on the rig and every skinned mesh, which game engines
    and exporters handle badly. Apply it: bones and meshes take the size, and animated bone offsets are scaled to match."""
    notes = []
    rigs = {}
    for o in objs:
        for m in o.modifiers:
            if m.type == "ARMATURE" and m.object:
                rigs.setdefault(m.object, []).append(o)
    for arm, meshes in rigs.items():
        s = arm.scale
        scaled = any(abs(x - 1.0) > 1e-4 for x in s) or any(abs(x - 1.0) > 1e-4 for me in meshes for x in me.scale)
        if not scaled:
            continue
        if max(s) - min(s) > 1e-4 * max(1.0, max(s)) or arm.parent is not None:
            continue                                        # stretched or nested rigs are left for critical_issues to report
        factor = float(s[0])
        core.ensure_object_mode()
        group = [arm] + [me for me in meshes if me.parent is arm or me.parent is None]
        with bpy.context.temp_override(active_object=arm, object=arm, selected_objects=group, selected_editable_objects=group):
            bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        if abs(factor - 1.0) > 1e-6 and arm.animation_data and arm.animation_data.action:
            from . import tools_anim
            for _coll, fcs in tools_anim.fcurve_sets(arm):
                for fc in fcs:
                    if fc.data_path.endswith(".location") and fc.data_path.startswith("pose.bones"):
                        for k in fc.keyframe_points:
                            k.co.y *= factor
                            k.handle_left.y *= factor
                            k.handle_right.y *= factor
                        fc.update()
        notes.append("%s: applied rig scale %.4g to the bones and %d skinned meshes" % (arm.name, factor, len(meshes)))
    return notes


@tool("finalize_asset")
def finalize_asset(a):
    objs = [o for o in subjects(a.get("objects")) if o.type == "MESH"]
    if not objs:
        raise ToolError("NO_OBJECTS", "No mesh objects to finalize", hint="Pass objects, or build a model first.")
    done = []
    rig_notes = _apply_rig_scales(objs)
    prefix = a.get("name_prefix")
    n_named = 0
    for o in objs:
        steps = []
        skinned = any(m.type == "ARMATURE" for m in o.modifiers)
        if not skinned and o.parent is None and (any(abs(s - 1.0) > 1e-4 for s in o.scale) or any(abs(r) > 1e-5 for r in o.rotation_euler)):
            core.run("apply_transforms", object=o.name, location=False, rotation=True, scale=True)
            steps.append("applied rotation and scale")
        bm = bmesh.new()
        bm.from_mesh(o.data)
        before = len(bm.verts)
        loose = [v for v in bm.verts if not v.link_faces]
        if loose:
            bmesh.ops.delete(bm, geom=loose, context="VERTS")
            steps.append("removed %d loose vertices" % len(loose))
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=a["merge_distance"])
        if len(bm.verts) < before - len(loose):
            steps.append("merged %d duplicate vertices" % (before - len(loose) - len(bm.verts)))
        closed = all(e.is_manifold for e in bm.edges) and len(bm.faces) > 3
        if closed and bm.calc_volume(signed=True) < 0 or not closed:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            if closed:
                steps.append("turned normals outward")
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()
        if DEFAULT_NAME.match(o.name) and prefix:
            n_named += 1
            new = "%s_Part%02d" % (prefix, n_named)
            o.name = new
            o.data.name = new
            steps.append("renamed")
        if o.data.name != o.name and not o.data.users > 1:
            o.data.name = o.name
        done.append({"object": o.name, "changes": steps})
    for n in rig_notes:
        done.append({"object": n.split(":")[0], "changes": [n.split(": ", 1)[1]]})
    core.view_layer().update()
    if a["ground"]:
        lo, hi = core.world_bbox(objs)
        roots = {o for o in objs}
        tops = []
        for o in roots:
            p = o
            while p.parent is not None:
                p = p.parent
            if p not in tops:
                tops.append(p)
        if abs(lo.z) > 1e-5:
            for p in tops:
                p.location.z -= lo.z
            core.view_layer().update()
            done.append({"object": "(all)", "changes": ["moved %s m in z so the lowest point is on the ground" % round(-lo.z, 4)]})
    issues = critical_issues(objs)
    for o in objs:
        if DEFAULT_NAME.match(o.name):
            issues.append({"object": o.name, "issue": "default name", "fix": "rename_object object=%s name=<what it is>, or pass name_prefix" % o.name})
        if not any(m is not None for m in o.data.materials):
            issues.append({"object": o.name, "issue": "no material", "fix": "material_create name=... assign_to=%s" % o.name})
    warn = []
    for o in objs:
        v = core.run("validate_mesh", object=o.name, max_report=1)
        bad = {k: p["count"] for k, p in v["problems"].items() if p["count"] and k in ("non_manifold_edges", "flipped_normals", "degenerate_tris")}
        if bad:
            warn.append({"object": o.name, "problems": bad, "score": v["score"]})
    d = _reqs()
    open_reqs = []
    if d["items"]:
        for it in d["items"]:
            st, ev = _measure(it, objs)
            if st is not None:
                it["status"], it["evidence"], it["judged_by"] = st, ev, "measured"
        _save_reqs(d)
        open_reqs = [{"id": x["id"], "text": x["text"], "status": x["status"], "evidence": x["evidence"]} for x in d["items"] if x["status"] != "met"]
    quality = []
    audit_names = [o.name for o in objs]
    if a.get("audits", True):
        # the checks a senior artist runs before signing off, whether or not the build was staged
        runs = [("bevel_audit", {}), ("material_audit", {}), ("detail_hierarchy", {}), ("part_read_check", {}),
                # 0.13.0: what real objects never do - a unit mix-up, falling over, walls with no back
                ("scale_check", {}), ("stability_check", {}), ("thickness_check", {"samples": 120})]
        if bpy.context.scene.camera:
            runs.append(("render_audit", {"max_size": 360}))
        for tool_name, extra in runs:
            try:
                r = core.run(tool_name, objects=audit_names, **extra)
            except ToolError as e:
                quality.append({"audit": tool_name, "severity": "low", "problem": "could not run: %s" % e.message, "fix": None})
                continue
            for i in r["issues"]:
                blocks = i["severity"] == "high" or (tool_name == "render_audit" and "fills only" in i["problem"])
                if blocks:
                    issues.append({"object": ", ".join(i.get("objects", [])[:4]), "issue": i["problem"], "fix": "%s: %s" % (tool_name, i["fix"])})
                elif i["severity"] == "medium":
                    quality.append({"audit": tool_name, "severity": i["severity"], "problem": i["problem"], "fix": i["fix"]})
    finished = not issues and not open_reqs
    core.scene()["mf_finished"] = bool(finished)
    res = {"finished": finished, "objects": done, "critical_issues": issues, "warnings": warn, "requirements_not_met": open_reqs}
    if quality:
        res["quality_issues"] = quality[:12]
        res["quality_note"] = "Not blocking, but each one is a flaw a reviewer will see: fix them or say why it is on purpose."
    if not finished:
        res["blocked_because"] = ("%d critical issues" % len(issues) if issues else "") + (" and " if issues and open_reqs else "") + \
                                 ("%d requirements not met or not yet judged" % len(open_reqs) if open_reqs else "")
    return res
