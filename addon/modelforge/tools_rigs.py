"""Rig logic, clip data, joint topology, garment fit and mechanisms (0.17.0), from a Blender mastery handbook.

rig_logic_check audits constraints and drivers: IK chains that run to the root, Child Of without an inverse, limits
placed where a later constraint overrides them, drivers that need Python or point at nothing, dependency cycles,
correctives that are not zero at rest and live constraints that will not survive export. action_check audits the
clips and the NLA: channels for bones that no longer exist, keys between frames, quaternions that flip, modifiers
and drivers an engine will not run, actions that vanish on save, strips that snap to the rest pose.
joint_check counts the edge loops around every joint and where the weights cross over, the deformation rules of the
topology and weight-painting chapters. fit_check measures a garment or armour over a body. mechanism_add wires
wheels, hinges, pistons and gears with drivers and limits that keep working without Python.
"""
import math
import re

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from . import core
from .core import ToolError, rnd, tool
from .tools_audit import _finish, _issues
from .tools_motion import _bone_of, action_curves, get_armature, roles

CTRL_RE = re.compile(r"^(ctrl|ctl|mch|ik|fk|pole|tgt|target|ik_target|org|drv|helper|cns|con)[._-]|[._-](ctrl|ik|pole|tgt)([._-][lr])?$", re.I)
LIMB_HINTS = ("arm", "leg", "thigh", "shin", "calf", "forearm", "hand", "foot", "elbow", "knee")


def _targets(c):
    out = []
    if hasattr(c, "target") and c.target:
        out.append((c.target, getattr(c, "subtarget", "")))
    if hasattr(c, "targets"):
        for t in c.targets:
            if t.target:
                out.append((t.target, getattr(t, "subtarget", "")))
    if hasattr(c, "pole_target") and c.pole_target:
        out.append((c.pole_target, getattr(c, "pole_subtarget", "")))
    return out


def _needs_target(c):
    return c.type not in ("LIMIT_ROTATION", "LIMIT_LOCATION", "LIMIT_SCALE", "MAINTAIN_VOLUME", "TRANSFORM_CACHE", "CAMERA_SOLVER")


def _cycles(edges):
    """Return one cycle (list of nodes) in a directed graph {node: set(next)} or None."""
    WHITE, GREY, BLACK = 0, 1, 2
    col = {}
    stack_path = []

    def visit(n):
        col[n] = GREY
        stack_path.append(n)
        for m in edges.get(n, ()):
            c = col.get(m, WHITE)
            if c == GREY:
                return stack_path[stack_path.index(m):] + [m]
            if c == WHITE:
                r = visit(m)
                if r:
                    return r
        stack_path.pop()
        col[n] = BLACK
        return None
    for n in list(edges):
        if col.get(n, WHITE) == WHITE:
            r = visit(n)
            if r:
                return r
    return None


@tool("rig_logic_check")
def rig_logic_check(a):
    arm = get_armature(a)
    game = a["target"] in ("game", "web")
    issues, add = _issues()
    pb = arm.pose.bones
    n_con = 0
    live_on_deform = []
    graph = {}
    for b in pb:
        node = "%s:%s" % (arm.name, b.name)
        if b.parent:
            graph.setdefault("%s:%s" % (arm.name, b.parent.name), set()).add(node)
        kinds = []
        for i, c in enumerate(b.constraints):
            n_con += 1
            kinds.append(c.type)
            tag = "%s > %s (%s)" % (b.name, c.name, c.type)
            if c.mute or c.influence == 0:
                add("low", "%s is muted or at influence 0" % tag, [arm.name], "Delete it if it is not used.",
                    "Dead constraints still evaluate and confuse whoever animates the rig.")
                continue
            if not c.is_valid:
                add("high", "%s is invalid (red in the constraint panel)" % tag, [arm.name],
                    "Fix its target or settings, or delete it.", "An invalid constraint does nothing and the bone ignores its control.")
            elif _needs_target(c) and not _targets(c) and c.type not in ("IK",) and c.type != "SPLINE_IK":
                add("high", "%s has no target" % tag, [arm.name], "Set its target object (and bone).", "Without a target the constraint does nothing.")
            for t, sub in _targets(c):
                src = "%s:%s" % (t.name, sub) if (t.type == "ARMATURE" and sub) else t.name
                graph.setdefault(src, set()).add(node)
            if c.type == "IK":
                if c.target is None:
                    add("high", "%s has no target" % tag, [arm.name], "Point it at an IK control bone.", "IK with no target does nothing.")
                if c.chain_count == 0:
                    add("medium", "%s: chain length 0 (runs to the root)" % tag, [arm.name],
                        "Set chain_count to 2 for an arm or leg.", "With chain 0 the whole spine follows the hand.")
                elif c.chain_count == 1 and any(h in b.name.lower() for h in LIMB_HINTS):
                    add("medium", "%s: chain length 1 on a limb" % tag, [arm.name], "Set chain_count to 2 so the elbow or knee bends.",
                        "A one-bone chain only rotates the lower bone; the joint never bends.")
                if c.pole_target is None and c.chain_count == 2:
                    add("low", "%s has no pole target" % tag, [arm.name],
                        "Add a pole bone in front of the knee (behind the elbow) and set the pole angle (often -90 or 90).",
                        "Without a pole the knee or elbow points wherever the solver lands and flips as the control moves.")
            if c.type == "CHILD_OF" and c.target:
                if c.inverse_matrix == Matrix.Identity(4) and not getattr(c, "set_inverse_pending", False):
                    tm = c.target.matrix_world if not c.subtarget else (c.target.matrix_world @ c.target.pose.bones[c.subtarget].matrix
                                                                         if c.target.type == "ARMATURE" and c.subtarget in c.target.pose.bones else c.target.matrix_world)
                    if (tm.translation.length > 1e-4) or abs(tm.to_quaternion().angle) > 1e-4:
                        add("medium", "%s has no inverse set" % tag, [arm.name],
                            "Press Set Inverse on the constraint (or set it with data_set) at the frame it is attached.",
                            "Without the inverse the bone jumps to the target's offset when the constraint turns on.")
            if c.type == "STRETCH_TO" and c.rest_length == 0:
                add("low", "%s: rest length 0" % tag, [arm.name], "Reset the rest length.", "At 0 the bone scales from zero and its volume pops.")
            if c.type == "LIMIT_ROTATION" and b.rotation_mode not in ("QUATERNION", "AXIS_ANGLE"):
                spans = [(c.max_x - c.min_x) if c.use_limit_x else 0, (c.max_y - c.min_y) if c.use_limit_y else 0,
                         (c.max_z - c.min_z) if c.use_limit_z else 0]
                if max(spans) >= math.pi:
                    add("low", "%s allows %d degrees on one axis" % (tag, round(math.degrees(max(spans)))), [arm.name],
                        "Use a narrower range, or a swing-twist setup, for joints that turn that far.",
                        "Euler limits past 180 degrees flip at the gimbal.")
            if c.type.startswith("LIMIT_") and any(k.startswith(("COPY_", "TRACK", "DAMPED", "IK", "CHILD_OF", "ARMATURE", "TRANSFORM")) for k in [cc.type for cc in list(b.constraints)[i + 1:]]):
                add("medium", "%s sits above a constraint that overrides it" % tag, [arm.name],
                    "Move the Limit constraint to the bottom of the stack.", "Constraints run top to bottom; a later Copy/Track/IK replaces the limited value.")
        if "TRACK_TO" in kinds or "DAMPED_TRACK" in kinds:
            tk = min(kinds.index(k) for k in ("TRACK_TO", "DAMPED_TRACK", "LOCKED_TRACK") if k in kinds)
            if "COPY_LOCATION" in kinds and kinds.index("COPY_LOCATION") > tk:
                add("low", "%s: a track runs before Copy Location" % b.name, [arm.name],
                    "Put Copy Location first, then the track.", "Position first, then rotation; aiming from the old position points the wrong way.")
        dup = [k for k in set(kinds) if kinds.count(k) > 1 and k in ("COPY_ROTATION", "COPY_LOCATION", "COPY_TRANSFORMS")]
        if dup:
            add("low", "%s has %d %s constraints" % (b.name, kinds.count(dup[0]), dup[0]), [arm.name],
                "Blend them with influence (one at 1, one keyed), or use an Armature constraint.", "Two full-strength copies fight; the last one wins.")
        bone = arm.data.bones[b.name]
        if bone.use_deform and b.constraints:
            live_on_deform.append(b.name)
        if bone.use_deform and (CTRL_RE.search(b.name) or b.custom_shape is not None):
            add("medium", "%s looks like a control (name or custom shape) but deforms the mesh" % b.name, [arm.name],
                "Turn off Deform on control and mechanism bones.", "Controls that deform pull vertices and add skin weights an engine has to carry.")
    # drivers on the armature, its meshes and their shape keys
    meshes = [o for o in core.scene_objects() if o.type == "MESH" and any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers)]
    owners = [arm] + meshes + [m.data.shape_keys for m in meshes if m.data.shape_keys]
    n_drv = 0
    driven_keys = {}
    for idb in owners:
        ad = getattr(idb, "animation_data", None)
        if not ad:
            continue
        for fc in ad.drivers:
            n_drv += 1
            d = fc.driver
            label = "%s %s" % (getattr(idb, "name", "?"), fc.data_path)
            owner_node = "%s:%s" % (arm.name, _bone_of(fc.data_path)[0]) if idb == arm and _bone_of(fc.data_path)[0] else getattr(idb, "name", "?")
            for v in d.variables:
                for t in v.targets:
                    if t.id is not None:
                        src = "%s:%s" % (t.id.name, t.bone_target) if getattr(t, "bone_target", "") else t.id.name
                        graph.setdefault(src, set()).add(owner_node)
                    elif v.type in ("SINGLE_PROP", "TRANSFORMS", "ROTATION_DIFF", "LOC_DIFF"):
                        add("high", "Driver %s: variable %s has no target" % (label, v.name), [getattr(idb, "name", arm.name)],
                            "Set the variable's target or delete the driver.", "The driver evaluates to its default and the property stops moving.")
                if v.type == "TRANSFORMS" and v.targets[0].transform_space == "WORLD_SPACE" and isinstance(idb, bpy.types.Key):
                    add("low", "Corrective %s reads its bone in world space" % label, [getattr(idb.user, "name", "?")],
                        "Use Local Space so the shape responds to the joint angle, not to where the character stands.",
                        "A world-space corrective fires when the character turns around.")
            if d.type == "SCRIPTED" and not d.is_simple_expression:
                add("medium", "Driver %s needs Python (%s)" % (label, d.expression[:40]), [getattr(idb, "name", arm.name)],
                    "Rewrite it as a simple expression (arithmetic, min/max/clamp on variables).",
                    "With auto-run off the driver stops; simple expressions run without Python.")
            elif not d.is_valid:
                add("high", "Driver %s is invalid" % label, [getattr(idb, "name", arm.name)], "Fix the expression or targets.", "It stops updating.")
            if isinstance(idb, bpy.types.Key):
                m = re.match(r'key_blocks\["(.+?)"\]\.value', fc.data_path)
                if m:
                    driven_keys[(idb, m.group(1))] = label
    # correctives at rest
    if driven_keys:
        keep = arm.data.pose_position
        try:
            arm.data.pose_position = "REST"
            bpy.context.view_layer.update()
            for (key, name), label in driven_keys.items():
                kb = key.key_blocks.get(name)
                if kb is not None and abs(kb.value) > 0.01:
                    add("medium", "Corrective %s is %.2f in the rest pose" % (label, kb.value), [getattr(key.user, "name", "?")],
                        "Make the driver output 0 at rest (offset the expression or the curve).",
                        "A corrective that is on at rest changes the base shape everyone else sculpted against.")
        finally:
            arm.data.pose_position = keep
            bpy.context.view_layer.update()
    for ob in core.scene_objects():                       # object-level constraints and parents close loops through the rig
        if ob.parent:
            src = "%s:%s" % (ob.parent.name, ob.parent_bone) if ob.parent_type == "BONE" and ob.parent_bone else ob.parent.name
            graph.setdefault(src, set()).add(ob.name)
        for c in ob.constraints:
            for t, sub in _targets(c):
                src = "%s:%s" % (t.name, sub) if (t.type == "ARMATURE" and sub) else t.name
                graph.setdefault(src, set()).add(ob.name)
    for b in pb:                                          # a bone depends on its own armature's parent chain only
        if b.parent is None:
            graph.setdefault(arm.name + ":" + b.name, set())
    cyc = _cycles(graph)
    if cyc:
        add("high", "Dependency cycle: %s" % " -> ".join(cyc[:6]), [arm.name],
            "Break the loop: a bone cannot follow something that follows it (move one control out of the chain).",
            "Cycles make bones lag a frame, jitter or freeze; Blender reports them as dependency cycles in the console.")
    if game and live_on_deform:
        add("medium", "%d deform bone(s) are driven by live constraints (%s)" % (len(live_on_deform), ", ".join(live_on_deform[:5])), [arm.name],
            "Bake the animation to the deform bones (bake visual keying, clear constraints) before export, or export a separate game skeleton.",
            "Anything that is not a bone, a weight, a keyframe or a material does not exist after export.")
    if game and n_drv and any(isinstance(o, bpy.types.Object) and o.type == "ARMATURE" for o in owners if o and o.animation_data and o.animation_data.drivers):
        add("low", "The rig uses %d driver(s)" % n_drv, [arm.name], "Bake driven bone motion into the actions before export; shape-key drivers need engine-side logic.",
            "Game engines do not run Blender drivers.")
    return _finish(issues, armature=arm.name, constraints=n_con, drivers=n_drv, live_constraints_on_deform=len(live_on_deform),
                   meshes=[m.name for m in meshes])


# ---------------------------------------------------------------- action_check
CLIP_LEN_30 = {"idle": (90, 150), "walk": (30, 36), "run": (20, 24), "turn": (12, 20), "jump_start": (8, 14), "jump_loop": (8, 14),
               "jump_land": (14, 22), "attack": (20, 40), "hit": (12, 20), "death": (45, 70), "interact": (24, 40)}


def _clip_kind(name):
    n = name.lower()
    for k in ("jump_start", "jump_loop", "jump_land"):
        if k.replace("_", "") in n.replace("_", "").replace("-", ""):
            return k
    for k in ("idle", "walk", "run", "turn", "attack", "hit", "death", "interact"):
        if k in n:
            return k
    return None


@tool("action_check")
def action_check(a):
    s = core.scene()
    fps = s.render.fps / s.render.fps_base
    target = a["target"]
    issues, add = _issues()
    owners = []
    if a.get("objects"):
        owners = [core.get_obj(n) for n in a["objects"]]
    else:
        owners = [o for o in core.scene_objects() if o.animation_data and (o.animation_data.action or o.animation_data.nla_tracks)]
    if not owners:
        raise ToolError("NO_ANIMATION", "No animated objects in the scene", hint="Pass objects, or key something first.")
    acts = {}
    for o in owners:
        ad = o.animation_data
        if not ad:
            continue
        if ad.action:
            acts.setdefault(ad.action, set()).add(o)
        for tr in ad.nla_tracks:
            for st in tr.strips:
                if st.action:
                    acts.setdefault(st.action, set()).add(o)
    if any(o.type == "ARMATURE" for o in owners):
        for ac in bpy.data.actions:
            if ac.use_fake_user and ac not in acts and any(fc.data_path.startswith("pose.bones") for fc in action_curves(ac)):
                arm = next(o for o in owners if o.type == "ARMATURE")
                acts.setdefault(ac, set()).add(arm)
    rows = []
    idle = next((ac for ac in acts if _clip_kind(ac.name) == "idle"), None)
    for ac, users in acts.items():
        curves = action_curves(ac)
        arms = [o for o in users if o.type == "ARMATURE"]
        r0, r1 = ac.frame_range
        length = int(round(r1 - r0)) + 1
        row = {"action": ac.name, "curves": len(curves), "frames": [rnd(r0, 2), rnd(r1, 2)], "length": length,
               "seconds": rnd(length / fps, 2), "fake_user": ac.use_fake_user, "users": ac.users}
        # dead channels
        if arms:
            bones = set(arms[0].data.bones.keys())
            dead = sorted({_bone_of(fc.data_path)[0] for fc in curves if _bone_of(fc.data_path)[0] and _bone_of(fc.data_path)[0] not in bones})
            if dead:
                add("medium", "%s animates %d bone(s) that do not exist: %s" % (ac.name, len(dead), ", ".join(dead[:5])), [arms[0].name],
                    "Rename the channels to the current bone names (or delete them).",
                    "A renamed bone silently breaks its channel; that part of the body stops moving.")
                row["dead_bones"] = dead
        frac = sum(1 for fc in curves for k in fc.keyframe_points if abs(k.co.x - round(k.co.x)) > 1e-3)
        if frac:
            add("medium" if target == "game" else "low", "%s: %d key(s) between whole frames" % (ac.name, frac), [o.name for o in users],
                "Snap keys to frames (Key > Snap > Selection to Nearest Frame).", "Engines sample on frames; sub-frame keys are lost or shift timing.")
        mods = sorted({m.type for fc in curves for m in fc.modifiers if m.type != "CYCLES"})
        if mods and target == "game":
            add("medium", "%s uses F-curve modifiers (%s)" % (ac.name, ", ".join(mods)), [o.name for o in users],
                "Bake them to keys (Channel > Bake) before export.", "Exporters sample the curve, but noise and limits must be baked to survive retiming in the engine.")
        flips = []
        qc = {}
        for fc in curves:
            b, prop = _bone_of(fc.data_path)
            key = b or fc.data_path
            if fc.data_path.endswith("rotation_quaternion"):
                qc.setdefault(key, {})[fc.array_index] = fc
        for b, comps in qc.items():
            if len(comps) < 4:
                continue
            frames = sorted({round(k.co.x) for fc in comps.values() for k in fc.keyframe_points})
            prev = None
            for f in frames:
                q = np.array([comps[i].evaluate(f) for i in range(4)])
                if prev is not None and np.dot(q, prev) < -0.2:
                    flips.append((b, f))
                    break
                prev = q
        if flips:
            add("medium", "%s: quaternion keys flip sign (%s)" % (ac.name, ", ".join("%s@%d" % fl for fl in flips[:4])), [o.name for o in users],
                "Make consecutive quaternions agree in sign (negate the later key) or re-key the pose.",
                "Between keys of opposite sign the bone spins the long way round.")
        if ac.users == 0 and not ac.use_fake_user:
            add("medium", "%s has no users and no fake user" % ac.name, [], "Turn on its fake user.", "It is deleted when the file is saved and reopened.")
        kind = _clip_kind(ac.name)
        if kind and target == "game":
            lo, hi = CLIP_LEN_30[kind]
            lo_f, hi_f = lo * fps / 30.0, hi * fps / 30.0
            row["expected_frames"] = [round(lo_f), round(hi_f)]
            if length < lo_f * 0.7 or length > hi_f * 1.4:
                add("low", "%s is %d frames; a %s usually runs %d-%d at %g fps" % (ac.name, length, kind, round(lo_f), round(hi_f), fps),
                    [o.name for o in users], "Check the timing against reference; adjust the length if it was not deliberate.",
                    "The handbook's game clip set at 30 fps: idle 90-150, walk 30-36, run 20-24, attack 20-40, hit 12-20, death 45-70.")
        if idle is not None and ac is not idle and kind in ("attack", "hit", "interact", "turn") and arms:
            gap = _pose_gap(arms[0], idle, ac)
            if gap is not None:
                row["start_end_vs_idle_deg"] = [rnd(gap[0], 1), rnd(gap[1], 1)]
                if max(gap) > 25:
                    add("low", "%s starts or ends %.0f degrees away from the idle pose" % (ac.name, max(gap)), [arms[0].name],
                        "Start and end one-shot clips on (or near) the idle pose.", "The blend into and out of the clip pops.")
        rows.append(row)
    # NLA
    nla = []
    for o in owners:
        ad = o.animation_data
        if not ad:
            continue
        tracks = list(ad.nla_tracks)
        for tr in tracks:
            strips = sorted(tr.strips, key=lambda st: st.frame_start)
            nla.append({"object": o.name, "track": tr.name, "strips": len(strips), "mute": tr.mute})
            if tr.mute:
                add("low", "%s: NLA track %s is muted" % (o.name, tr.name), [o.name], "Delete it or unmute it.", "Muted tracks still export with some exporters and confuse the next animator.")
            for st in strips:
                if st.frame_end < s.frame_start or st.frame_start > s.frame_end:
                    add("low", "%s: strip %s lies outside the scene range" % (o.name, st.name), [o.name], "Move it into range or extend the scene.",
                        "It never plays in the render.")
            for p, q in zip(strips, strips[1:]):
                if q.frame_start - p.frame_end <= 1 and p.action != q.action and p.blend_out == 0 and q.blend_in == 0 and not p.use_auto_blend:
                    add("low", "%s: %s cuts straight into %s" % (o.name, p.name, q.name), [o.name],
                        "Give the join 4-8 frames of blend in/out (or Auto Blend).", "Without a blend the pose snaps at the join.")
            for st in strips[1:]:
                if st.extrapolation == "HOLD":
                    add("low", "%s: strip %s holds before its start" % (o.name, st.name), [o.name],
                        "Use Hold Forward (or Nothing) on every strip but the first.", "Hold on a later strip overrides earlier strips back to frame 0.")
        repl = [tr for tr in tracks if not tr.mute and any(st.blend_type == "REPLACE" and st.influence >= 0.999 and not st.use_animated_influence
                                                             for st in tr.strips)]
        if len(repl) >= 2:
            spans = [[(st.frame_start, st.frame_end) for st in tr.strips] for tr in repl]
            clash = any(a0 < b1 and b0 < a1 for x in range(len(spans)) for y in range(x + 1, len(spans)) for a0, a1 in spans[x] for b0, b1 in spans[y])
            if clash:
                add("medium", "%s: %d Replace tracks at full influence overlap" % (o.name, len(repl)), [o.name],
                    "Lower the upper track's influence, mask it to the bones it should drive, or set it to Add.",
                    "The top Replace track wins completely; the one below never shows.")
    if target == "game" and fps not in (30, 60):
        add("low", "Scene runs at %g fps" % fps, [], "Games usually author at 30 (60 for VR hands and fast action).", "Clips get resampled on import if rates differ.")
    if target == "film" and fps not in (24, 25):
        add("low", "Scene runs at %g fps" % fps, [], "Film and TV run at 24 (25 PAL).", "Odd rates complicate editing and sound sync.")
    return _finish(issues, fps=fps, actions=rows, nla=nla)


def _pose_gap(arm, idle, act):
    """Largest bone rotation difference (degrees) between idle frame 0 and the clip's first and last frames."""
    def pose(ac, f):
        out = {}
        for fc in action_curves(ac):
            b, prop = _bone_of(fc.data_path)
            if b and prop == "rotation_quaternion":
                out.setdefault(b, [1, 0, 0, 0])[fc.array_index] = fc.evaluate(f)
        return out
    p0 = pose(idle, idle.frame_range[0])
    if not p0:
        return None
    res = []
    for f in act.frame_range:
        p1 = pose(act, f)
        worst = 0.0
        for b, q in p1.items():
            if b in p0:
                q0, q1 = np.array(p0[b]), np.array(q)
                n0, n1 = np.linalg.norm(q0), np.linalg.norm(q1)
                if n0 and n1:
                    d = abs(float(np.dot(q0 / n0, q1 / n1)))
                    worst = max(worst, math.degrees(2 * math.acos(min(1.0, d))))
        res.append(worst)
    return res


# ---------------------------------------------------------------- joint_check
JOINT_ROLES = {"upper_arm": "shoulder", "forearm": "elbow", "hand": "wrist", "thigh": "hip", "shin": "knee", "foot": "ankle",
               "neck": "neck", "head": "neck_head", "spine": "waist", "chest": "chest"}


@tool("joint_check")
def joint_check(a):
    o = core.get_obj(a, "object", mesh=True, required=True)
    mod = next((m for m in o.modifiers if m.type == "ARMATURE" and m.object), None)
    if mod is None:
        raise ToolError("NOT_SKINNED", "%s has no Armature modifier" % o.name, hint="Bind it with armature_bind first.")
    arm = mod.object
    target = a["target"]
    min_loops = 3 if target != "film" else 4
    issues, add = _issues()
    me = o.data
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    M = np.array(o.matrix_world)
    co = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    ev = np.empty(len(me.edges) * 2, dtype=np.int64)
    me.edges.foreach_get("vertices", ev)
    ev = ev.reshape(-1, 2)
    gname = {g.index: g.name for g in o.vertex_groups}
    W = {}
    for v in me.vertices:
        for g in v.groups:
            nm = gname.get(g.group)
            if nm is not None and g.weight > 0:
                W.setdefault(nm, np.zeros(n))[v.index] = g.weight
    valence = np.bincount(ev.ravel(), minlength=n)
    ploop = np.empty(len(me.polygons), dtype=np.int64)
    me.polygons.foreach_get("loop_total", ploop)
    quad_share = float((ploop == 4).mean()) if len(ploop) else 0.0
    looped = quad_share >= 0.6                            # remeshed or triangulated skins have no edge loops to count
    if not looped:
        add("low", "%s is %d%% quads (remeshed, sculpted or triangulated): edge loops cannot be counted" % (o.name, round(quad_share * 100)),
            [o.name], "Retopologize (retopologize) into quad loops before final rigging; the weight handover is still measured.",
            "Joints deform cleanly when loops run around them; an irregular mesh bends wherever its triangles happen to fall.")
    AM = arm.matrix_world
    rows = []
    for b in arm.data.bones:
        if not b.use_deform or b.parent is None or not b.parent.use_deform:
            continue
        if b.name not in W or b.parent.name not in W:
            continue
        p = b.parent
        J = np.array(AM @ b.head_local)
        dp = np.array((AM @ p.tail_local) - (AM @ p.head_local))
        dc = np.array((AM @ b.tail_local) - (AM @ b.head_local))
        lp, lc = np.linalg.norm(dp), np.linalg.norm(dc)
        if lp < 1e-6 or lc < 1e-6:
            continue
        if (AM @ b.head_local - AM @ p.tail_local).length > 0.25 * min(lp, lc):
            continue                                      # not a hinge (e.g. a shoulder hanging off the chest)
        dp, dc = dp / lp, dc / lc
        axis = dp + dc
        axis = axis / (np.linalg.norm(axis) or 1)
        wsum = W[b.name] + W[p.name]
        sel = wsum > 0.05
        rel = co - J
        t = rel @ axis
        radial = np.linalg.norm(rel - np.outer(t, axis), axis=1)
        near = sel & (np.abs(t) < 0.6 * min(lp, lc))
        if near.sum() < 8:
            continue
        r = float(np.median(radial[near & (np.abs(t) < 0.25 * min(lp, lc))])) if (near & (np.abs(t) < 0.25 * min(lp, lc))).any() else float(np.median(radial[near]))
        win = max(r * 1.2, 0.012)
        zone = near & (np.abs(t) <= win * 2.5) & (radial < r * 3 + 0.02)
        # ring edges: both ends in the zone, running around the limb (mostly perpendicular to the axis)
        ez = zone[ev[:, 0]] & zone[ev[:, 1]]
        e = ev[ez]
        if not len(e):
            continue
        dvec = co[e[:, 1]] - co[e[:, 0]]
        ln = np.linalg.norm(dvec, axis=1)
        ring = np.abs((dvec @ axis) / np.where(ln > 0, ln, 1)) < 0.45
        parent = {}

        def find(x):
            while parent.get(x, x) != x:
                parent[x] = parent.get(parent[x], parent[x])
                x = parent[x]
            return x
        for u, v in e[ring]:
            ru, rv = find(u), find(v)
            if ru != rv:
                parent[ru] = rv
        comps = {}
        for u in set(e[ring].ravel()):
            comps.setdefault(find(u), []).append(u)
        loops = [c for c in comps.values() if len(c) >= 3]
        loops_t = sorted(float(np.mean(t[c])) for c in loops)
        within = [x for x in loops_t if abs(x) <= win]
        wc = W[b.name] / np.where(wsum > 0, wsum, 1)
        ring_w = sorted((float(np.mean(t[c])), float(np.mean(wc[c]))) for c in loops)
        cross = None
        for (t0, w0), (t1, w1) in zip(ring_w, ring_w[1:]):
            if (w0 - 0.5) * (w1 - 0.5) <= 0 and w1 != w0:
                cross = t0 + (0.5 - w0) * (t1 - t0) / (w1 - w0)
                break
        trans = [x for x, w in ring_w if 0.05 < w < 0.95]
        bw = max(win / 4, 0.002)                          # vertex-binned weight profile along the limb (any topology)
        prof = []
        for k in range(-12, 13):
            m = near & (np.abs(t - k * bw) <= bw / 2)
            if m.sum() >= 2:
                prof.append((k * bw, float(np.mean(wc[m]))))
        if not looped:
            cross = None
            for (t0, w0), (t1, w1) in zip(prof, prof[1:]):
                if (w0 - 0.5) * (w1 - 0.5) <= 0 and w1 != w0:
                    cross = t0 + (0.5 - w0) * (t1 - t0) / (w1 - w0)
                    break
        mid = [x for x, w in prof if 0.1 < w < 0.9]
        blend = (max(mid) - min(mid) + bw) if mid else 0.0
        jname = JOINT_ROLES.get(next((k for k, v in roles(arm).items() if b.name in v), "").split("_l")[0].split("_r")[0], "joint")
        poles = int(((valence != 4) & zone & (np.abs(t) <= win)).sum())
        row = {"joint": "%s > %s" % (p.name, b.name), "kind": jname, "limb_radius_cm": rnd(r * 100, 1), "window_cm": rnd(win * 100, 1),
               "loops_near_joint": len(within), "loops_counted": len(loops_t),
               "weight_crossover_cm": rnd(cross * 100, 1) if cross is not None else None,
               "transition_rings": len(trans), "poles_near_joint": poles, "blend_cm": rnd(blend * 100, 1)}
        if not looped:
            for k in ("loops_near_joint", "loops_counted", "transition_rings", "poles_near_joint"):
                row[k] = None
        rows.append(row)
        if not looped:
            if cross is not None and abs(cross) > max(r, 0.02):
                add("medium", "%s: weights hand over %.1f cm from the joint" % (row["joint"], cross * 100), [o.name],
                    "Paint the 50/50 point at the joint centre (weight 0.5 at the crease).",
                    "When the handover sits off the joint the limb bends in the wrong place.")
            if mid and blend > 4 * r + 0.02:
                add("low", "%s: weights blend over %.0f cm (limb radius %.0f cm)" % (row["joint"], blend * 100, r * 100), [o.name],
                    "Tighten the blend to about one to two limb radii around the joint.", "A wide blend bends like rubber instead of at a joint.")
            continue
        if len(within) < min_loops:
            add("medium", "%s: %d edge loop(s) within %.1f cm of the joint" % (row["joint"], len(within), win * 100), [o.name],
                "Add loop cuts around the joint: at least 3 (2 either side of the crease for games, 3+ for film).",
                "A joint bends at its loops; with fewer than 3 the volume collapses into a pinch when it rotates.")
        elif len(within) > 9:
            add("low", "%s: %d loops crowd the joint" % (row["joint"], len(within)), [o.name],
                "Keep 3-5 loops at the bend and spread the rest.", "Too many parallel loops at a bend look like a slinky when it flexes.")
        if cross is not None and abs(cross) > max(r, 0.02):
            add("medium", "%s: weights hand over %.1f cm from the joint" % (row["joint"], cross * 100), [o.name],
                "Paint the 50/50 point at the joint centre (weight 0.5 at the crease).",
                "When the handover sits off the joint the limb bends in the wrong place.")
        if loops and len(trans) == 0 and len(within) >= 2:
            add("medium", "%s: weights jump from one bone to the other between two loops" % row["joint"], [o.name],
                "Blend over 2-4 loops either side (1.0 to 0.5 at the joint to 0.0).", "A hard weight edge creases like folded paper when it bends.")
        elif len(trans) > 10:
            add("low", "%s: weights blend over %d loops" % (row["joint"], len(trans)), [o.name],
                "Tighten the blend to 3-4 loops either side.", "A wide blend bends like rubber instead of at a joint.")
        if poles and jname in ("shoulder", "hip", "knee", "elbow") and poles > 2:
            add("low", "%s: %d poles (vertices with 3 or 5+ edges) at the joint" % (row["joint"], poles), [o.name],
                "Move poles out of the bend (armpit, groin, back of the knee) onto flat areas.", "Poles pinch and shade badly when the surface around them stretches.")
    if not rows:
        raise ToolError("NO_JOINTS", "No skinned joints found on %s" % o.name,
                        hint="joint_check needs deform bones in parent-child chains with weights on both bones.")
    return _finish(issues, object=o.name, armature=arm.name, joints=rows)


# ---------------------------------------------------------------- fit_check
FIT = {   # min gap (m), comfortable median band (m), floating above (m)
    "cloth": (0.002, (0.003, 0.012), 0.03),
    "armour": (0.003, (0.005, 0.06), 0.09),
    "accessory": (0.001, (0.0, 0.02), 0.04)}


@tool("fit_check")
def fit_check(a):
    body = core.get_obj(a, "body", mesh=True, required=True)
    items = [core.get_obj(n, mesh=True) for n in a["objects"]]
    kind = a["kind"]
    issues, add = _issues()
    dg = bpy.context.evaluated_depsgraph_get()
    be = body.evaluated_get(dg)
    bme = be.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(bme)
    bm.transform(body.matrix_world)
    be.to_mesh_clear()
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    rows = []
    inner_trees = []
    for o in items:
        k = kind
        if k == "auto":
            nm = o.name.lower()
            k = "armour" if any(w in nm for w in ("armor", "armour", "plate", "helmet", "gauntlet", "greave", "pauldron", "cuirass")) else \
                "accessory" if any(w in nm for w in ("ring", "earring", "necklace", "watch", "glasses", "belt", "strap")) else "cloth"
        mn, band, flo = FIT[k]
        oe = o.evaluated_get(dg)
        me = oe.to_mesh()
        n = len(me.vertices)
        co = np.empty(n * 3)
        me.vertices.foreach_get("co", co)
        oe.to_mesh_clear()
        M = np.array(o.matrix_world)
        co = co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
        step = max(1, n // 8000)
        d = []
        for p in co[::step]:
            loc, nrm, idx, dist = tree.find_nearest(Vector(p))
            if loc is None:
                continue
            sgn = 1.0 if (Vector(p) - loc).dot(nrm) >= 0 else -1.0
            d.append(sgn * dist)
        d = np.array(d) if d else np.zeros(1)
        inside = float(np.mean(d < -0.001))
        tight = float(np.mean((d >= -0.001) & (d < mn)))
        float_share = float(np.mean(d > flo))
        med = float(np.median(d[d > -0.001])) if (d > -0.001).any() else 0.0
        sol = next((m for m in o.modifiers if m.type == "SOLIDIFY" and m.show_render), None)
        row = {"object": o.name, "kind": k, "sampled": len(d), "gap_mm": {"p5": rnd(float(np.percentile(d, 5)) * 1000, 1),
               "median": rnd(med * 1000, 1), "p95": rnd(float(np.percentile(d, 95)) * 1000, 1)},
               "inside_share": rnd(inside, 3), "too_close_share": rnd(tight, 3), "floating_share": rnd(float_share, 3),
               "solidify_mm": rnd(abs(sol.thickness) * 1000, 1) if sol else None}
        rows.append(row)
        if inside > 0.02:
            add("high", "%s: %.0f%% of it is inside %s" % (o.name, inside * 100, body.name), [o.name, body.name],
                "Push it out (Shrinkwrap with an offset, or sculpt it outward) and recheck in the extreme poses.",
                "The body pokes through: the most visible fault in a character render.")
        elif inside > 0.003:
            add("medium", "%s: %.1f%% of it dips inside %s" % (o.name, inside * 100, body.name), [o.name],
                "Fix the spots (shoulders, chest, buttocks and knees are usual) or hide the body under the garment.",
                "Small poke-throughs flicker in motion.")
        if tight > 0.15 and k == "cloth":
            add("medium", "%s: %.0f%% sits within %.0f mm of the body" % (o.name, tight * 100, mn * 1000), [o.name],
                "Keep close-fitting cloth 3-8 mm off the body (2 mm is the poke-through line).",
                "Skinning moves body and cloth slightly differently; under 2 mm the body shows through when it bends.")
        if med > band[1] and float_share > 0.25:
            add("medium" if k != "armour" else "low", "%s floats: median gap %.0f mm, %.0f%% more than %.0f mm off" % (o.name, med * 1000, float_share * 100, flo * 1000),
                [o.name], "Bring it closer (%s: %.0f-%.0f mm)." % (k, band[0] * 1000, band[1] * 1000),
                "A garment hovering off the body reads as a shell; light leaks under the edges.")
        if sol:
            th = abs(sol.thickness)
            if k == "cloth" and th > 0.01:
                add("medium", "%s: %.0f mm Solidify" % (o.name, th * 1000), [o.name], "Fabric is 3-8 mm thick (leather 1.5-3, a heavy coat up to 10).",
                    "Over 1 cm cloth reads as a life vest.")
            if k == "armour" and not (0.001 <= th <= 0.008):
                add("low", "%s: %.1f mm plate thickness" % (o.name, th * 1000), [o.name], "Plate armour reads at 1-3 mm (a 2 mm solidify).",
                    "Thick plates look like plastic toys; paper-thin ones flicker at the edges.")
        for inner_name, it in inner_trees:
            close = 0
            for p in co[:: max(1, n // 2000)]:
                loc, nrm, idx, dist = it.find_nearest(Vector(p))
                if loc is not None and dist < 0.003:
                    close += 1
            share = close / max(1, len(co[:: max(1, n // 2000)]))
            if share > 0.1:
                add("medium", "%s sits within 3 mm of %s over %.0f%% of it" % (o.name, inner_name, share * 100), [o.name, inner_name],
                    "Keep 3-5 mm between layers (a jacket shell 1.5-3 cm over a shirt).", "Layers that touch z-fight and poke through each other in motion.")
        bmo = bmesh.new()
        bmo.from_mesh(o.data)
        bmo.transform(o.matrix_world)
        inner_trees.append((o.name, BVHTree.FromBMesh(bmo)))
        bmo.free()
    return _finish(issues, body=body.name, items=rows,
                   method="signed nearest distance from garment vertices to the evaluated body (negative = inside), in the current pose")


# ---------------------------------------------------------------- mechanism_add
def _drv(obj, path, idx, expr, vars_):
    fc = obj.driver_add(path, idx)
    d = fc.driver
    d.type = "SCRIPTED"
    for v in list(d.variables):
        d.variables.remove(v)
    for name, kind, tid, data_path, ttype, space in vars_:
        v = d.variables.new()
        v.name = name
        v.type = kind
        t = v.targets[0]
        t.id = tid
        if kind == "SINGLE_PROP":
            t.data_path = data_path
        else:
            t.transform_type = ttype
            t.transform_space = space
    d.expression = expr
    return fc


def _thin_axis(o):
    d = list(o.dimensions)
    return d.index(min(d))


@tool("mechanism_add")
def mechanism_add(a):
    kind = a["kind"]
    o = core.get_obj(a, "object", required=True)
    core.ensure_object_mode()
    out = {"kind": kind, "object": o.name}
    if kind == "wheel":
        body = core.get_obj(a, "driver", required=True)
        ax = _thin_axis(o)
        r = a.get("radius") or max(d for i, d in enumerate(o.dimensions) if i != ax) / 2.0
        fwd = {"X": 0, "Y": 1, "Z": 2}[a["forward"][-1]]
        sign = -1 if a["forward"].startswith("-") else 1
        rot_sign = -1 if (fwd == 1 and ax == 0) else 1
        tt = ("LOC_X", "LOC_Y", "LOC_Z")[fwd]
        expr = ("-d/%.6g" if rot_sign * sign < 0 else "d/%.6g") % r
        o.rotation_mode = "XYZ"
        _drv(o, "rotation_euler", ax, expr, [("d", "TRANSFORMS", body, "", tt, "WORLD_SPACE")])
        # verify: move the body one metre and check the arc length
        keep = body.location.copy()
        bpy.context.view_layer.update()
        rot0 = o.rotation_euler[ax]
        body.location[fwd] += 1.0 * sign
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        rot1 = o.evaluated_get(dg).rotation_euler[ax]
        body.location = keep
        bpy.context.view_layer.update()
        arc = abs(rot1 - rot0) * r
        out.update({"axis": "XYZ"[ax], "radius": rnd(r, 4), "expression": expr, "driver": body.name,
                    "test_move_m": 1.0, "test_arc_m": rnd(arc, 4), "skate_percent": rnd(abs(arc - 1.0) * 100, 2)})
    elif kind == "hinge":
        ax = {"X": 0, "Y": 1, "Z": 2}[a["axis"]]
        lo, hi = a["limits"] if a.get("limits") else (0.0, 110.0)
        side = a["hinge_side"]
        if side != "origin":
            bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
            xs = [p.x for p in bb]
            ys = [p.y for p in bb]
            zs = [p.z for p in bb]
            c = Vector(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2))
            pick = {"-X": (0, min(xs)), "+X": (0, max(xs)), "-Y": (1, min(ys)), "+Y": (1, max(ys)), "-Z": (2, min(zs)), "+Z": (2, max(zs))}[side]
            c[pick[0]] = pick[1]
            core.run("set_origin", object=o.name, to="point", point=list(c))
        cn = o.constraints.new("LIMIT_ROTATION")
        cn.name = "Hinge"
        cn.owner_space = "LOCAL" if o.parent else "WORLD"    # relative to the frame it hangs on; LOCAL does not clamp an unparented object
        for i, k in enumerate("xyz"):
            setattr(cn, "use_limit_" + k, True)
            if i == ax:
                setattr(cn, "min_" + k, math.radians(lo))
                setattr(cn, "max_" + k, math.radians(hi))
            else:
                setattr(cn, "min_" + k, o.rotation_euler[i])
                setattr(cn, "max_" + k, o.rotation_euler[i])
        cn.use_transform_limit = True
        o.lock_rotation = [i != ax for i in range(3)]
        o.lock_location = [True, True, True]
        out.update({"axis": a["axis"], "limits_deg": [lo, hi], "pivot": rnd(o.matrix_world.translation, 4)})
    elif kind == "piston":
        other = core.get_obj(a, "driver", required=True)
        c1 = o.constraints.new("DAMPED_TRACK")
        c1.target = other
        c1.track_axis = a["track_axis"]
        c2 = other.constraints.new("DAMPED_TRACK")
        c2.target = o
        c2.track_axis = a["track_axis"]
        out.update({"rod": o.name, "cylinder": other.name, "track_axis": a["track_axis"],
                    "note": "Each part aims at the other's origin; put origins at the two pivot pins and parent each part to what it is pinned to."})
    elif kind == "gear":
        drv = core.get_obj(a, "driver", required=True)
        ratio = a.get("ratio") or 1.0
        ax = {"X": 0, "Y": 1, "Z": 2}[a["axis"]]
        tt = ("ROT_X", "ROT_Y", "ROT_Z")[ax]
        o.rotation_mode = "XYZ"
        expr = "-r*%.6g" % ratio
        _drv(o, "rotation_euler", ax, expr, [("r", "TRANSFORMS", drv, "", tt, "TRANSFORM_SPACE")])
        out.update({"driver": drv.name, "ratio": ratio, "axis": a["axis"], "expression": expr,
                    "note": "ratio = teeth on the driving gear / teeth on this gear; the minus sign turns meshing gears opposite ways."})
    else:
        raise ToolError("BAD_ARGUMENT", "Unknown kind %r" % kind)
    drivers = []
    if o.animation_data:
        for fc in o.animation_data.drivers:
            drivers.append({"path": fc.data_path, "index": fc.array_index, "simple": fc.driver.is_simple_expression})
    out["drivers"] = drivers
    out["runs_without_python"] = all(d["simple"] for d in drivers)
    return out
