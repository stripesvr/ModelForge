"""Animation craft and game animation systems (0.16.0), from a handbook on how good animation is made.

animation_check reviews a clip the way an animation lead does in dailies (pops, loop seams, robotic spacing, dead holds,
a stiff torso, no overlap, rotations that spin the long way, drift, floating feet, arms with the same-side leg).
animation_budget is the data contract: length, events, root motion, memory raw and compressed, names and export scale.
secondary_motion bakes follow-through and drag onto tails, ears, hair and straps with a damped spring, and offsets the
spine so the hips lead. idle_animate keys a moving hold; combat_animate keys attacks with startup, active and recovery
frames and hit reactions that snap in. create_vr_avatar builds a head-and-hands body with stretching arms and a reach
clamp; vr_check reviews one against the VR comfort and embodiment rules.
"""
import math
import re

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

from . import core
from .core import ToolError, rnd, tool
from .tools_audit import _finish, _issues

ROLE_PATTERNS = {
    "root": r"^root$|^root[._]",
    "hips": r"hips?|pelvis",
    "spine": r"spine|abdomen|torso|waist",
    "chest": r"chest|ribcage|thorax|upper_?body",
    "neck": r"neck",
    "head": r"^head|[._]head$|^head$|skull",
    "shoulder": r"shoulder|clavicle|scapula",
    "upper_arm": r"upper_?arm|arm_?upper|uparm|humerus",
    "forearm": r"fore_?arm|lower_?arm|arm_?lower",
    "hand": r"hand|wrist|front_?paw",
    "thigh": r"thigh|upper_?leg|upleg|femur",
    "shin": r"shin|calf|lower_?leg|tibia",
    "foot": r"foot|ankle|hind_?paw|toe|ball",
    "tail": r"tail",
    "ear": r"ear",
}
SOFT_WORDS = ("tail", "ear", "hair", "ponytail", "braid", "strap", "antenna", "cape", "tie", "tentacle", "trunk", "sling", "chain", "tassel")
ACTION_WORDS = ("idle", "walk", "run", "sprint", "jog", "jump", "fall", "land", "attack", "hit", "death", "die", "reload", "equip",
                "fire", "turn", "start", "stop", "emote", "dodge", "roll", "climb", "vault", "crouch", "look", "aim", "breath",
                "react", "block", "parry", "punch", "kick", "swing", "slash", "trot", "gallop", "inspect", "taunt", "wave", "talk")
STANDARD_FPS = (24, 25, 30, 48, 50, 60, 120)
# attack timing. fighting: Street Fighter 6 frame data at 60 fps (startup, active, recovery); action: seconds
FIGHTING = {"light": (4, 3, 7), "medium": (6, 4, 11), "heavy": (10, 5, 18)}
ACTION = {"light": (0.13, 0.07, 0.20), "medium": (0.20, 0.10, 0.30), "heavy": (0.33, 0.13, 0.44)}
HITSTOP = {"light": 2, "medium": 4, "heavy": 6}                 # frames at 60 fps: 2-6 is the action-game range


def _side(name):
    n = name.lower()
    if re.search(r"(^l[._-]|[._-]l(\.\d+)?$|left)", n):
        return "l"
    if re.search(r"(^r[._-]|[._-]r(\.\d+)?$|right)", n):
        return "r"
    return None


def roles(arm):
    """{role or role_side: [bone names, root first]} found by name."""
    out = {}
    for b in arm.data.bones:
        base = re.sub(r"(^[lr][._-]|[._-][lr](\.\d+)?$|left|right)", "", b.name.lower()).replace(".", "_").replace(" ", "_")
        for role, pat in ROLE_PATTERNS.items():
            if re.search(pat, base):
                sd = _side(b.name)
                key = role + ("_" + sd if sd and role not in ("root", "hips", "spine", "chest", "neck", "head", "tail") else "")
                out.setdefault(key, []).append(b.name)
                break
    return out


def first(r, *keys):
    for k in keys:
        if r.get(k):
            return r[k][0]
    return None


def get_armature(a, key="armature"):
    name = a.get(key)
    if name:
        o = bpy.data.objects.get(name)
        if o is None:
            raise ToolError("OBJECT_NOT_FOUND", "No object named %r" % name)
        if o.type != "ARMATURE":
            # a mesh with an armature modifier names its armature
            mod = next((m for m in getattr(o, "modifiers", []) if m.type == "ARMATURE" and m.object), None)
            if mod is None:
                raise ToolError("NOT_AN_ARMATURE", "%r is a %s" % (o.name, o.type), hint="Pass the armature object.")
            o = mod.object
        return o
    arms = [o for o in core.scene_objects() if o.type == "ARMATURE"]
    if len(arms) != 1:
        raise ToolError("MISSING_ARGUMENT", "armature is required: the scene has %d armatures" % len(arms),
                        hint="Armatures: %s" % [o.name for o in arms][:12])
    return arms[0]


def action_curves(act):
    """Every F-curve of an action, layered (Blender 4.4+) or legacy."""
    out = []
    for layer in getattr(act, "layers", []) or []:
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []) or []:
                out += list(bag.fcurves)
    if not out and hasattr(act, "fcurves"):
        try:
            out = list(act.fcurves)
        except (AttributeError, RuntimeError):
            out = []
    return out


def _bone_of(path):
    m = re.match(r'pose\.bones\["(.+?)"\]\.(\w+)', path)
    return (m.group(1), m.group(2)) if m else (None, None)


def _current_action(arm):
    ad = arm.animation_data
    return ad.action if ad and ad.action else None


def _is_cyclic(act, curves):
    if any(m.type == "CYCLES" for fc in curves for m in fc.modifiers):
        return True
    return bool(act is not None and re.search(r"walk|run|jog|sprint|idle|loop|cycle|trot|gallop|breath", act.name.lower()))


def _frame_range(arm, a):
    sc = core.scene()
    act = _current_action(arm)
    if act is not None:
        f0, f1 = (int(round(v)) for v in act.frame_range)
    else:
        f0, f1 = sc.frame_start, sc.frame_end
    if a.get("frame_start") is not None:
        f0 = int(a["frame_start"])
    if a.get("frame_end") is not None:
        f1 = int(a["frame_end"])
    if f1 <= f0:
        raise ToolError("BAD_ARGUMENT", "The clip has one frame (%d-%d): nothing moves" % (f0, f1), hint="Animate it first, or pass frame_start and frame_end.")
    return f0, f1


def rig_height(arm):
    mw = arm.matrix_world
    zs = [(mw @ b.head_local).z for b in arm.data.bones] + [(mw @ b.tail_local).z for b in arm.data.bones]
    xs = [(mw @ b.head_local) for b in arm.data.bones] + [(mw @ b.tail_local) for b in arm.data.bones]
    span = max((max(p[i] for p in xs) - min(p[i] for p in xs)) for i in range(3))
    return max(max(zs) - min(zs), span * 0.5, 1e-3), min(zs)


def sample(arm, frames, names):
    """World head, tail and rotation of named bones at each frame: {name: (heads (F,3), tails (F,3), quats (F,4))}."""
    sc = core.scene()
    keep = sc.frame_current
    H = {n: np.zeros((len(frames), 3)) for n in names}
    T = {n: np.zeros((len(frames), 3)) for n in names}
    Q = {n: np.zeros((len(frames), 4)) for n in names}
    mw = arm.matrix_world
    try:
        for i, f in enumerate(frames):
            sc.frame_set(int(f))
            for n in names:
                pb = arm.pose.bones[n]
                H[n][i] = mw @ pb.head
                T[n][i] = mw @ pb.tail
                Q[n][i] = (mw @ pb.matrix).to_quaternion()
    finally:
        sc.frame_set(keep)
    return {n: (H[n], T[n], Q[n]) for n in names}


def _quat_angle(q0, q1):
    d = np.abs(np.sum(q0 * q1, axis=-1))
    return np.degrees(2 * np.arccos(np.clip(d, 0, 1)))


def _xcorr_lag(a, b, max_lag):
    """Lag (in samples) at which b best follows a: positive when b comes later."""
    a = a - a.mean()
    b = b - b.mean()
    if np.std(a) < 1e-9 or np.std(b) < 1e-9:
        return None, 0.0
    best, val = 0, -2.0
    n = len(a)
    for lag in range(-max_lag, max_lag + 1):
        c = np.corrcoef(np.roll(a, lag), b)[0, 1] if n > 3 else 0.0
        if c > val:
            best, val = lag, c
    return best, val


# --------------------------------------------------------------------------------------------- animation_check

def cycle_period(curves):
    """Length in frames of a loop made with Cycles modifiers: the span of the longest repeating curve."""
    spans = [fc.keyframe_points[-1].co[0] - fc.keyframe_points[0].co[0] for fc in curves
             if len(fc.keyframe_points) > 1 and any(m.type == "CYCLES" for m in fc.modifiers)]
    return int(round(max(spans))) if spans else None


def _is_quadruped(arm, R, ground, Hh):
    """Front legs reach the ground: the 'arms' are legs."""
    mw = arm.matrix_world
    for k in ("hand_l", "forearm_l"):
        if R.get(k):
            b = arm.data.bones[R[k][-1]]
            return min((mw @ b.tail_local).z, (mw @ b.head_local).z) - ground < 0.15 * Hh
    return False


@tool("animation_check")
def animation_check(a):
    arm = get_armature(a)
    act = _current_action(arm)
    if act is None:
        raise ToolError("NO_ANIMATION", "%r has no action" % arm.name, hint="Animate it first (walk_cycle, idle_animate, combat_animate, keyframe_insert).")
    curves = [fc for fc in action_curves(act) if fc.data_path.startswith("pose.bones")]
    f0, f1 = _frame_range(arm, a)
    sc = core.scene()
    fps = sc.render.fps / sc.render.fps_base
    loop = a["loop"]
    cyclic = _is_cyclic(act, curves) if loop == "auto" else loop == "yes"
    period = cycle_period(curves) if cyclic else None
    if period and a.get("frame_end") is None:
        f1 = f0 + period - 1                     # the key after the last frame repeats the first: it is not played twice
    frames = list(range(f0, f1 + 1)) + ([f1 + 1] if cyclic else [])
    deform = [b.name for b in arm.data.bones if b.use_deform] or [b.name for b in arm.data.bones]
    R = roles(arm)
    names = sorted(set(deform) | {n for v in R.values() for n in v})
    S = sample(arm, frames, names)
    Hh, ground = rig_height(arm)
    quad = _is_quadruped(arm, R, ground, Hh)
    issues, add = _issues()
    out = {"armature": arm.name, "action": act.name, "frames": [f0, f1], "frame_count": f1 - f0 + 1, "fps": round(fps, 3),
           "seconds": round((f1 - f0 + 1) / fps, 3), "loops": cyclic, "body": "four-legged" if quad else "two-legged"}
    nF = f1 - f0 + 1
    tails = np.stack([S[n][1][:nF] for n in deform])                       # (B, F, 3)
    step = np.linalg.norm(np.diff(tails, axis=1), axis=2)                   # (B, F-1)
    # interpolation of the keys
    kinds, constant_at = {}, set()
    for fc in curves:
        for kp in fc.keyframe_points:
            kinds[kp.interpolation] = kinds.get(kp.interpolation, 0) + 1
            if kp.interpolation == "CONSTANT":
                constant_at.add(int(round(kp.co[0])))
    nk = max(1, sum(kinds.values()))
    share = {k: round(v / nk, 3) for k, v in kinds.items()}
    out["interpolation"] = share
    stepped = share.get("CONSTANT", 0) > 0.6
    if stepped:
        out["pass"] = "blocking (stepped keys)"
    elif share.get("LINEAR", 0) > 0.6:
        add("low", "%d%% of the keys are linear: even spacing reads as mechanical" % round(100 * share["LINEAR"]), [arm.name],
            "Use auto-clamped Bezier keys and change the spacing: ease out of a pose, ease into the next (fcurve_edit action=interpolation).",
            "Timing says how long, spacing says how it feels; even gaps are the robot look.")
    # pops. a spike: one frame jumps away and comes back. a jump: one frame moves far more than the frames either side,
    # unless it is a deliberate snap (a stepped key, or an impact or hit marker within 2 frames)
    impacts = [m.frame for m in act.pose_markers if re.search("impact|hit", m.name.lower())]
    pops = []
    if nF > 2 and not stepped:
        mid = 0.5 * (tails[:, 2:] + tails[:, :-2])
        dev = np.linalg.norm(tails[:, 1:-1] - mid, axis=2)
        span = np.linalg.norm(tails[:, 2:] - tails[:, :-2], axis=2)
        for b, t in zip(*np.nonzero((dev > 0.015 * Hh) & (dev > 0.8 * span))):
            pops.append((float(dev[b, t]), deform[b], f0 + int(t) + 1, "spike"))
        if step.shape[1] >= 3:
            nb = np.maximum(np.pad(step, ((0, 0), (1, 0)))[:, :-1], np.pad(step, ((0, 0), (0, 1)))[:, 1:])
            for b, t in zip(*np.nonzero((step > 0.03 * Hh) & (step > 4 * nb + 1e-9))):
                fr = f0 + int(t)
                if fr in constant_at or any(abs(fr + 1 - m) <= 2 for m in impacts):
                    continue
                pops.append((float(step[b, t]), deform[b], fr + 1, "jump"))
        pops.sort(reverse=True)
        if pops:
            worst = pops[0]
            add("medium", "%d pop%s: %s %s %.0f mm at frame %d" % (len(pops), "" if len(pops) == 1 else "s", worst[1],
                                                                   "spikes" if worst[3] == "spike" else "jumps", worst[0] * 1000, worst[2]),
                sorted({p[1] for p in pops})[:8], "Check the keys around those frames for a broken tangent or a missing key (fcurve_edit action=smooth).",
                "A body part that jumps in one frame is the first thing a player sees.")
    out["pops"] = [{"bone": p[1], "frame": p[2], "mm": round(p[0] * 1000, 1), "kind": p[3]} for p in pops[:8]]
    # the loop seam: the step from the last played frame to the first should look like any other step
    if cyclic and nF > 3:
        P = lambda i: np.stack([S[n][1][i] for n in deform])
        typical = np.median(step, axis=1)
        moving = typical > 0.0005 * Hh
        if period:
            seam = np.linalg.norm(P(nF) - P(nF - 1), axis=1)
            drift = float(np.linalg.norm(P(nF) - P(0), axis=1).max())
            if drift > 0.01 * Hh:
                add("medium", "the curves repeat at different lengths: the pose after the loop is %.0f mm from the first" % (drift * 1000), [arm.name],
                    "Give every curve its first and last key on the same frames, %d frames apart." % period,
                    "Curves with different periods drift apart, so every repeat looks different and pops.")
        else:
            dup = np.linalg.norm(P(nF - 1) - P(0), axis=1)
            seam = None if dup.max() < 0.002 * Hh else dup
            if seam is None:
                out["note_loop"] = "The last frame repeats the first: export frames %d-%d so the loop does not hold one pose twice." % (f0, f1 - 1)
        if seam is not None:
            ratio = np.where(moving, seam / np.maximum(typical, 1e-9), 0.0)
            out["seam_step_mm"] = round(float(seam.max()) * 1000, 1)
            out["seam_vs_normal_step"] = round(float(ratio.max()), 2) if moving.any() else None
            b = int(np.argmax(np.where(moving, ratio, seam / (0.01 * Hh))))
            if float(seam.max()) > 0.01 * Hh and (not moving.any() or float(ratio.max()) > 3.5):
                add("medium", "the loop jumps at the seam: %s moves %.0f mm from the last frame to the first (%.1f times a normal frame)"
                    % (deform[b], seam[b] * 1000, ratio[b] if moving[b] else 0), [deform[b]],
                    "Key the last frame equal to the first, or let the curves repeat (fcurve_edit modifier=CYCLES).",
                    "A cycle that does not close pops every time it repeats.")
    # dead holds
    move = step.max(axis=0) if step.size else np.zeros(0)
    still = move < 0.00008 * Hh                  # under 0.14 mm a frame on a 1.75 m body: truly still
    runs, run = [], 0
    for i, st in enumerate(still):
        run = run + 1 if st else 0
        if run and (i + 1 == len(still) or not still[i + 1]):
            runs.append((run + 1, f0 + i - run + 1))
    limit = int(round(16 * fps / 24.0))
    dead = [r for r in runs if r[0] > limit]
    out["holds"] = [{"frames": r[0], "from": r[1]} for r in runs if r[0] >= int(round(8 * fps / 24.0))][:8]
    if dead and not stepped:
        r = max(dead)
        idle = bool(re.search("idle|breath|stand", act.name.lower()))
        add("medium" if idle or r[0] >= nF - 1 else "low", "a dead hold: nothing moves for %d frames from frame %d" % (r[0], r[1]), [arm.name],
            "Make it a moving hold: drift a little past the pose and settle back (breath, weight shift, head drift: idle_animate).",
            "A hold longer than 16 frames with no motion reads as frozen, and in a game it reads as a bug.")
    # a stiff torso: limbs swing, the pelvis and spine never turn
    torso = [n for k in ("hips", "spine", "chest") for n in R.get(k, [])]
    limbs = [n for k in ("upper_arm_l", "upper_arm_r", "thigh_l", "thigh_r") for n in R.get(k, [])]
    if torso and limbs:
        trot = max(float(_quat_angle(S[n][2][:nF], S[n][2][0]).max()) for n in torso)
        tmove = max(float(np.ptp(S[n][0][:nF], axis=0).max()) for n in torso)
        lrot = max(float(_quat_angle(S[n][2][:nF], S[n][2][0]).max()) for n in limbs)
        out["torso_motion"] = {"rotation_deg": round(trot, 1), "travel_mm": round(tmove * 1000, 1), "limb_rotation_deg": round(lrot, 1)}
        if lrot > 20 and trot < 2.0:
            add("medium" if tmove < 0.005 * Hh else "low",
                "stiff: the limbs swing %.0f degrees while the pelvis and spine never turn%s" % (lrot, " (the hips only bob)" if tmove >= 0.005 * Hh else ""),
                torso[:3], "Turn and tilt the pelvis with the legs and let the chest counter it (walk_cycle torso=1).",
                "The hips move in three dimensions; a spine that never turns reads as a mannequin on a stick.")
    # overlap: the chest, neck and head should move on their own, after the hips
    upper = [n for k in ("chest", "neck", "head") for n in R.get(k, [])][:3]
    hb = first(R, "hips")
    if upper and hb and torso and limbs and out.get("torso_motion", {}).get("limb_rotation_deg", 0) > 20:
        own = 0.0
        for n in upper:
            par = arm.data.bones[n].parent
            if par is None or par.name not in S:
                continue
            rel = [Quaternion(S[par.name][2][i]).rotation_difference(Quaternion(S[n][2][i])) for i in range(nF)]
            own = max(own, max(math.degrees(rel[0].rotation_difference(q).angle) for q in rel))
        out["upper_body_own_motion_deg"] = round(own, 1)
        if own < 1.0:
            add("low", "no overlap: the chest, neck and head never move on their own; they ride the hips", upper,
                "Let the chest counter the pelvis a frame or two later and the head settle 2-3 frames after that "
                "(walk_cycle torso=1, secondary_motion overlap=true).",
                "When the whole upper body moves as one piece with the hips the character moves like a board.")
    # rotations that spin the long way
    flips = []
    for fc in curves:
        b, prop = _bone_of(fc.data_path)
        if prop == "rotation_euler":
            pts = [kp.co[1] for kp in fc.keyframe_points]
            for v0, v1 in zip(pts, pts[1:]):
                if abs(v1 - v0) > math.pi:
                    flips.append(b)
                    break
    if flips:
        add("medium", "Euler rotation turns more than 180 degrees between two keys on %s" % ", ".join(sorted(set(flips))[:4]), sorted(set(flips))[:8],
            "Use quaternion rotation, or split the turn with a key in the middle.", "Past 180 degrees the curve spins the long way or flips.")
    # drift and root motion
    rootb = first(R, "root")
    if rootb:
        travel = float(np.linalg.norm(S[rootb][0][nF - 1, :2] - S[rootb][0][0, :2]))
        out["root_motion_m"] = round(travel, 3)
    if cyclic and hb:
        drift = float(np.linalg.norm(S[hb][0][nF - 1, :2] - S[hb][0][0, :2]))
        out["hips_drift_mm"] = round(drift * 1000, 1)
        if drift > 0.03 * Hh and not (rootb and out.get("root_motion_m", 0) > 0.03 * Hh):
            add("medium", "the hips drift %.0f mm over an in-place loop" % (drift * 1000), [hb],
                "Key the hips back to where they started, or move the travel to the root bone for root motion.",
                "A drifting in-place clip slides out of its capsule (slide-out).")
    # feet: float and sink
    feet = [R[k][-1] for k in ("foot_l", "foot_r") if R.get(k)] or [R[k][-1] for k in ("shin_l", "shin_r") if R.get(k)]
    mw = arm.matrix_world
    rest_low = min([min((mw @ arm.data.bones[n].head_local).z, (mw @ arm.data.bones[n].tail_local).z) for n in feet] or [ground])
    gz = float(a["ground_z"]) + (rest_low - ground) if a.get("ground_z") is not None else rest_low   # the feet stand on the floor at rest
    fl = {}
    for n in feet:
        low = np.minimum(S[n][0][:nF, 2], S[n][1][:nF, 2])
        fl[n] = {"lowest_mm": round((float(low.min()) - gz) * 1000, 1)}
        if float(low.min()) - gz > 0.03 * Hh:
            add("medium", "%s never touches the ground (lowest %.0f mm above it)" % (n, (float(low.min()) - gz) * 1000), [n],
                "Add contact keys or lower the root; check the ground is at zero first (walk_cycle plant_feet=true).",
                "A character that floats has no weight.")
        elif float(low.min()) - gz < -0.02 * Hh:
            add("low", "%s sinks %.0f mm into the ground" % (n, (gz - float(low.min())) * 1000), [n], "Raise the hips at that frame.",
                "A foot through the floor breaks contact as badly as one above it.")
    out["feet"] = fl
    # arms with the same-side leg
    hl, fl_ = first(R, "hand_l", "forearm_l"), first(R, "foot_l", "shin_l")
    if hl and fl_ and cyclic and nF >= 8 and not quad:
        fpos = S[fl_][1][:nF, :2]
        axis = np.linalg.svd(fpos - fpos.mean(axis=0))[2][0] if np.ptp(fpos, axis=0).max() > 1e-4 else None
        if axis is not None:
            hx = (S[hl][1][:nF, :2] - S[hl][1][:nF, :2].mean(axis=0)) @ axis
            fx = (fpos - fpos.mean(axis=0)) @ axis
            if np.std(hx) > 0.01 * Hh and np.std(fx) > 0.02 * Hh:
                c = float(np.corrcoef(hx, fx)[0, 1])
                out["arm_leg_correlation"] = round(c, 2)
                if c > 0.5:
                    add("medium", "the arms swing with the same-side leg (correlation %.2f)" % c, [hl, fl_],
                        "Swing the right arm forward with the left leg (walk_cycle does).", "A same-side walk reads as a puppet.")
    if fps not in STANDARD_FPS:
        add("low", "the scene runs at %.3g fps" % fps, [arm.name], "Use the project rate: 24, 30 or 60 fps.", "A clip sampled at an odd rate re-times in the engine.")
    out["notes"] = ("Feet that skate in a walk and the footfall order (walk, trot, pace, gallop): gait_check. "
                    "Memory, names and events: animation_budget.")
    return _finish(issues, **out)


# --------------------------------------------------------------------------------------------- animation_budget

def _actions_for(arm):
    names = {b.name for b in arm.data.bones}
    acts = []
    cur = _current_action(arm)
    if cur is not None:
        acts.append(cur)
    if arm.animation_data:
        for tr in arm.animation_data.nla_tracks:
            for st in tr.strips:
                if st.action is not None and st.action not in acts:
                    acts.append(st.action)
    for act in bpy.data.actions:
        if act in acts:
            continue
        bones = {_bone_of(fc.data_path)[0] for fc in action_curves(act)}
        if bones and bones <= names | {None} and len(bones - {None}) >= 1:
            acts.append(act)
    return acts


@tool("animation_budget")
def animation_budget(a):
    arm = get_armature(a)
    acts = _actions_for(arm)
    if not acts:
        raise ToolError("NO_ANIMATION", "No action animates %r" % arm.name, hint="Animate it first.")
    sc = core.scene()
    fps = sc.render.fps / sc.render.fps_base
    rate = float(a.get("sample_rate") or fps)
    nb = len(arm.data.bones)
    issues, add = _issues()
    rows, total_raw, seen = [], 0, {}
    R = roles(arm)
    rootb = first(R, "root")
    for act in acts:
        curves = action_curves(act)
        f0, f1 = act.frame_range
        frames = int(round(f1 - f0)) + 1
        secs = frames / fps
        samples = int(round(secs * rate)) + 1
        raw = nb * samples * 10 * 4
        total_raw += raw
        bones = sorted({_bone_of(fc.data_path)[0] for fc in curves} - {None})
        tracks = {}
        for fc in curves:
            b, prop = _bone_of(fc.data_path)
            if b is None:
                continue
            vals = [kp.co[1] for kp in fc.keyframe_points]
            moving = len(vals) > 1 and (max(vals) - min(vals)) > 1e-5
            kind = "rotation" if prop.startswith("rotation") else ("translation" if prop == "location" else "scale")
            key = (b, kind)
            tracks[key] = tracks.get(key, False) or moving
        animated = sum(tracks.values())
        possible = nb * 3
        cyclic = _is_cyclic(act, curves)
        root_motion = bool(rootb and tracks.get((rootb, "translation")))
        events = [{"name": m.name, "frame": m.frame, "seconds": round((m.frame - f0) / fps, 3)} for m in sorted(act.pose_markers, key=lambda m: m.frame)]
        rows.append({"action": act.name, "frames": frames, "seconds": round(secs, 3), "loops": cyclic, "root_motion": root_motion,
                     "bones_keyed": len(bones), "tracks_animated": animated, "tracks_constant_share": round(1 - animated / max(1, possible), 3),
                     "raw_kb": round(raw / 1024, 1), "est_kb_20_to_1": round(raw / 20 / 1024, 1), "est_kb_10_to_1": round(raw / 10 / 1024, 1),
                     "events": events})
        low = act.name.lower()
        seen.setdefault(low, []).append(act.name)
        if " " in act.name:
            add("medium", "%r has a space in its name" % act.name, [act.name], "Use <Character>_<Category>_<Action>_<Direction>_<Variant>, e.g. Player_Locomotion_Walk_Fwd_01.",
                "Spaces break command-line tools and some importers.")
        if re.fullmatch(r"(armature)?action(\.\d+)?|.*\.\d{3}", low) or re.search(r"(_v\d+|_final|_new|copy)$", low):
            add("low", "%r is a default, duplicate or versioned name" % act.name, [act.name],
                "Name it <Character>_<Category>_<Action>_<Direction>_<Variant>; keep versions in source control.",
                "Engines rename duplicates silently and code references clip names.")
        elif not any(w in low for w in ACTION_WORDS):
            add("low", "%r does not say what the action is" % act.name, [act.name], "Use the project vocabulary: Idle, Walk, Run, Jump, Attack, Hit, Death...",
                "A fixed vocabulary is what lets code, design and animation find the same clip.")
        if re.search("attack|swing|slash|punch|kick|strike", low) and not any(re.search("hit_?window|impact|damage", e["name"].lower()) for e in events):
            add("medium", "%r has no hit-window or impact event" % act.name, [act.name],
                "Add markers HitWindow_Open, HitWindow_Close and Impact at the strike frames (combat_animate adds them).",
                "Keep timing in the animation: a hard-coded delay in code breaks when the clip is retimed.")
        if re.search("walk|run|jog|sprint|trot|gallop", low) and sum(1 for e in events if re.search("foot|step|contact", e["name"].lower())) < 2:
            add("low", "%r has no foot-contact events for both feet" % act.name, [act.name],
                "Add Footstep_L and Footstep_R markers on the contact frames.", "Sync groups line clips up by foot contacts, and footstep sounds fire from them.")
        if any(re.fullmatch(r"(f_?\d+|marker(\.\d+)?|m\d*)", e["name"].lower()) for e in events):
            add("low", "%r has unnamed events (%s)" % (act.name, ", ".join(e["name"] for e in events[:4])), [act.name],
                "Name events with a verb and an object: Footstep_L, HitWindow_Open, Reload_Seat.", "A list of AnimNotify_1 is unmaintainable.")
        if cyclic:
            bad = []
            for fc in curves:
                pts = fc.keyframe_points
                if len(pts) >= 2 and abs(pts[-1].co[1] - pts[0].co[1]) > 1e-3 and any(m.type == "CYCLES" for m in fc.modifiers):
                    bad.append(_bone_of(fc.data_path)[0])
            if bad:
                add("low", "%r repeats but %d curves end on a different value than they start (%s)" % (act.name, len(bad), ", ".join(sorted(set(b for b in bad if b))[:3])),
                    [act.name], "Key the last frame equal to the first, or check the loop with animation_check.", "The repeat pops where the values differ.")
    for low, names in seen.items():
        if len(names) > 1:
            add("medium", "duplicate clip names %s" % names, names, "Rename one.", "Engines rename duplicates silently on import.")
    total_kb = total_raw / 1024
    out = {"armature": arm.name, "bones": nb, "sample_rate": rate, "actions": rows, "raw_mb": round(total_kb / 1024, 3),
           "est_mb_20_to_1": round(total_kb / 1024 / 20, 3), "est_mb_10_to_1": round(total_kb / 1024 / 10, 3),
           "formula": "raw bytes = bones x samples x 10 floats x 4 bytes; ACL-class compression about 20:1, a safe estimate 10:1"}
    if a.get("budget_mb") and out["est_mb_10_to_1"] > float(a["budget_mb"]):
        add("medium", "the clips need about %.2f MB at 10:1, over the %.2f MB budget" % (out["est_mb_10_to_1"], a["budget_mb"]), [arm.name],
            "Sample at 30 Hz, cut bones from distant LODs, drop constant tracks and shorten idles.", "Animation memory is a budget like textures.")
    # export and platform
    s = arm.matrix_world.to_scale()
    if max(abs(v - 1.0) for v in s) > 1e-3:
        add("medium", "the armature is scaled %s" % rnd(list(s), 3), [arm.name], "Apply the scale (apply_transforms) before export.",
            "A scaled root multiplies every socket and IK target in the engine.")
    if abs(sc.unit_settings.scale_length - 1.0) > 1e-6:
        add("medium", "the scene unit scale is %g" % sc.unit_settings.scale_length, [arm.name], "Set unit scale 1.0 and let the exporter convert to centimetres.",
            "A 0.01 unit scale exports a root bone with a 100x scale.")
    limit = {"mobile": 75, "vr": 75}.get(a["platform"])
    if limit and nb > limit:
        add("medium", "%d bones; %s skins at most %d per mesh section" % (nb, a["platform"], limit), [arm.name],
            "Split the mesh into sections or cut bones from the LOD.", "Unreal mobile caps a section at 75 bones.")
    if fps not in STANDARD_FPS:
        add("low", "the project runs at %.3g fps" % fps, [arm.name], "Use 24, 30 or 60.", "Clips resample on import.")
    out["contract"] = "One row per clip: name, length, loop, root motion, events. Share it with code and design; never rename a clip code uses."
    return _finish(issues, **out)


# --------------------------------------------------------------------------------------------- secondary_motion

def _soft_chains(arm, given):
    bones = arm.data.bones
    if given:
        for n in given:
            if n not in bones:
                raise ToolError("BONE_NOT_FOUND", "No bone %r in %s" % (n, arm.name), hint="Bones: %s" % [b.name for b in bones][:40])
        roots = [bones[n] for n in given]
    else:
        def soft(b):
            nm = b.name.lower()
            return any(re.search(r"(^|[._\-])%s" % w, nm) or nm.startswith(w) for w in SOFT_WORDS)
        roots = [b for b in bones if soft(b) and not (b.parent and soft(b.parent))]
    chains = []
    for r in roots:
        chain, stack = [], [r]
        while stack:
            b = stack.pop(0)
            chain.append(b.name)
            stack = list(b.children) + stack
        chains.append(chain)
    return chains


def _key_rotation(pb, frame):
    if pb.rotation_mode == "QUATERNION":
        pb.keyframe_insert("rotation_quaternion", frame=frame)
    elif pb.rotation_mode == "AXIS_ANGLE":
        pb.keyframe_insert("rotation_axis_angle", frame=frame)
    else:
        pb.keyframe_insert("rotation_euler", frame=frame)


@tool("secondary_motion")
def secondary_motion(a):
    arm = get_armature(a)
    act = _current_action(arm)
    if act is None:
        raise ToolError("NO_ANIMATION", "%r has no animation to follow" % arm.name, hint="Animate the body first; the soft parts follow it.")
    core.ensure_object_mode()
    chains = _soft_chains(arm, a.get("bones"))
    f0, f1 = _frame_range(arm, a)
    curves = action_curves(act)
    cyclic = _is_cyclic(act, curves)
    period = cycle_period([fc for fc in curves if fc.data_path.startswith("pose.bones")]) if cyclic else None
    if period and a.get("frame_end") is None:
        f1 = f0 + period - 1
    sc = core.scene()
    fps = sc.render.fps / sc.render.fps_base
    out = {"armature": arm.name, "frames": [f0, f1], "loops": cyclic}
    shifted = []
    if a["overlap"]:
        # the hips lead, the chest follows 1-2 frames later, the neck and head 2-3, the arms 3
        R = roles(arm)
        delays = {}
        for key, d in (("spine", 1), ("chest", 1), ("neck", 2), ("head", 3), ("shoulder_l", 2), ("shoulder_r", 2), ("upper_arm_l", 3), ("upper_arm_r", 3)):
            for n in R.get(key, []):
                delays[n] = max(delays.get(n, 0), int(round(d * fps / 24.0 * float(a["overlap_scale"]))))
        for fc in curves:
            b, prop = _bone_of(fc.data_path)
            if b in delays and prop and prop.startswith("rotation") and delays[b] > 0:
                for kp in fc.keyframe_points:
                    for attr in ("co", "handle_left", "handle_right"):
                        v = getattr(kp, attr)
                        v[0] += delays[b]
                fc.update()
                shifted.append(b)
        out["overlap_delays_frames"] = {b: delays[b] for b in sorted(set(shifted))}
        if not cyclic and shifted:
            out["note_overlap"] = "The clip does not loop, so the delayed bones hold their first pose for the first frames."
    if not chains:
        if not shifted:
            raise ToolError("NO_SOFT_PARTS", "No tail, ear, hair, strap or antenna bones found in %s, and overlap=false" % arm.name,
                            hint="Pass bones=[chain root names], or overlap=true to offset the spine.")
        return out
    k, c = float(a["stiffness"]), float(a["damping"])
    grav = Vector((0, 0, -9.81 * float(a["gravity"])))
    max_ang = math.radians(float(a["max_angle_deg"]))
    names = [n for ch in chains for n in ch]
    frames = list(range(f0, f1 + 1))
    # the animated pose of the soft bones themselves, kept as the spring's rest
    base = {}
    keep = sc.frame_current
    for f in frames:
        sc.frame_set(f)
        for n in names:
            base.setdefault(n, []).append(arm.pose.bones[n].matrix_basis.copy())
    for fc in list(curves):
        b, prop = _bone_of(fc.data_path)
        if b in names and prop and prop.startswith("rotation"):
            for bag_fcs in _bags(act):
                if fc in list(bag_fcs):
                    bag_fcs.remove(fc)
                    break
    dt = 1.0 / fps
    sub = 4
    state = {}
    lag = {n: 0.0 for n in names}
    keys = 0
    passes = 12 if cyclic else 1                # a loop runs until the springs repeat themselves, then one pass is keyed
    settled = None
    mw, mwi = arm.matrix_world, arm.matrix_world.inverted()
    try:
        p = 0
        while True:
            write = p == passes - 1
            start = {n: (state[n][0].copy(), state[n][1].copy()) for n in state}
            for i, f in enumerate(frames):
                sc.frame_set(f)
                for n in names:
                    arm.pose.bones[n].matrix_basis = base[n][i]
                for chain in chains:
                    for n in chain:
                        bpy.context.view_layer.update()
                        pb = arm.pose.bones[n]
                        M = mw @ pb.matrix
                        head = M.translation.copy()
                        L = pb.bone.length * mw.to_scale().y
                        d0 = M.col[1].xyz.normalized()
                        target = head + d0 * L
                        if n not in state:
                            state[n] = [target.copy(), Vector((0, 0, 0))]
                        pos, vel = state[n]
                        h = dt / sub
                        for _s in range(sub):
                            acc = (target - pos) * k - vel * c + grav
                            vel = vel + acc * h
                            pos = pos + vel * h
                        dirv = pos - head
                        if dirv.length < 1e-9:
                            dirv = d0.copy()
                        dirv.normalize()
                        ang = d0.angle(dirv, 0.0)
                        if ang > max_ang:                                     # never swing past the limit: slerp back toward rest
                            dirv = d0.slerp(dirv, max_ang / ang).normalized()
                            ang = max_ang
                        pos = head + dirv * L
                        state[n] = [pos, vel]
                        lag[n] = max(lag[n], math.degrees(ang)) if write else lag[n]
                        q = d0.rotation_difference(dirv)
                        Mn = Matrix.Translation(head) @ q.to_matrix().to_4x4() @ Matrix.Translation(-head) @ M
                        loc = pb.location.copy()
                        pb.matrix = mwi @ Mn
                        pb.location = loc
                        if write:
                            _key_rotation(pb, f)
                            keys += 1
            if write:
                break
            p += 1
            if start and p >= 2:
                moved = max((state[n][0] - start[n][0]).length for n in start)
                if moved < 1e-4 * max(1e-3, max(arm.pose.bones[n].bone.length for n in names)) * 10:
                    settled = p
                    passes = p + 1                       # the next pass repeats this one: key it
    finally:
        sc.frame_set(keep)
    if cyclic:
        for fc in action_curves(act):
            b, prop = _bone_of(fc.data_path)
            if b in names and prop and prop.startswith("rotation"):
                if period:                                   # close the loop: the key after the last frame repeats the first
                    fc.keyframe_points.insert(f0 + period, fc.evaluate(f0), options={"FAST"})
                    fc.update()
                if not any(m.type == "CYCLES" for m in fc.modifiers):
                    fc.modifiers.new("CYCLES")
    out.update(chains=[{"root": ch[0], "bones": ch, "max_swing_deg": round(max(lag[n] for n in ch), 1)} for ch in chains], keys=keys,
               stiffness=k, damping=c, damping_ratio=round(c / (2 * math.sqrt(max(k, 1e-6))), 2),
               settled_after_passes=settled if cyclic else None)
    still = [ch[0] for ch in chains if max(lag[n] for n in ch) < 1.0]
    if still:
        out["note"] = "%s barely moved: the body under it hardly moves, or the stiffness is high. Lower stiffness for a looser part." % still
    return out


def _bags(act):
    out = []
    for layer in getattr(act, "layers", []) or []:
        for strip in layer.strips:
            for bag in getattr(strip, "channelbags", []) or []:
                out.append(bag.fcurves)
    if not out and hasattr(act, "fcurves"):
        out.append(act.fcurves)
    return out


# --------------------------------------------------------------------------------------------- helpers for keyed motion

def _new_action(arm, name):
    arm.animation_data_create()
    old = arm.animation_data.action
    if old is not None:
        old.use_fake_user = True                    # keep the previous clip: it stays in the file for the NLA or export
    act = bpy.data.actions.new(name)
    arm.animation_data.action = act
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
        pb.scale = (1, 1, 1)
    return act, old


def _world_rot(arm, pb, axis, deg):
    rest = arm.matrix_world.to_3x3() @ pb.bone.matrix_local.to_3x3()
    local = rest.inverted() @ Vector(axis)
    if local.length < 1e-9:
        return Quaternion()
    return Quaternion(local.normalized(), math.radians(deg))


class _Keyer:
    """Poses bones by turns about world axes and keys them; a pose is a dict {bone: [(axis, deg), ...]}."""

    def __init__(self, arm):
        self.arm = arm
        self.keys = 0

    def pose(self, frame, rots, locs=None, interp="BEZIER"):
        arm = self.arm
        touched = set(rots) | set(locs or {})
        for n in touched:
            pb = arm.pose.bones[n]
            q = Quaternion()
            for axis, deg in rots.get(n, []):
                q = _world_rot(arm, pb, axis, deg) @ q
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=frame)
            self.keys += 1
            if locs and n in locs:
                rest = arm.matrix_world.to_3x3() @ pb.bone.matrix_local.to_3x3()
                pb.location = rest.inverted() @ Vector(locs[n])
                pb.keyframe_insert("location", frame=frame)
        act = arm.animation_data.action
        for fc in action_curves(act):
            b, _p = _bone_of(fc.data_path)
            if b in touched:
                for kp in fc.keyframe_points:
                    if abs(kp.co[0] - frame) < 0.5:
                        kp.interpolation = interp


def _dirs(arm, forward):
    fwd = Vector(forward)
    fwd.z = 0
    fwd = fwd.normalized() if fwd.length > 1e-6 else Vector((0, -1, 0))
    up = Vector((0, 0, 1))
    side = fwd.cross(up).normalized()             # turning a hanging limb about +side swings it forward
    return fwd, up, side


def _mirror(s):
    return {"l": "r", "r": "l"}[s]


# --------------------------------------------------------------------------------------------- idle_animate

@tool("idle_animate")
def idle_animate(a):
    arm = get_armature(a)
    core.ensure_object_mode()
    R = roles(arm)
    sc = core.scene()
    fps = sc.render.fps / sc.render.fps_base
    secs = float(a["seconds"])
    n = max(8, int(round(secs * fps)))
    f0 = int(a["start_frame"])
    Hh, _g = rig_height(arm)
    fwd, up, side = _dirs(arm, a["forward"])
    hips, chest, neck, head = first(R, "hips"), first(R, "chest", "spine"), first(R, "neck"), first(R, "head")
    spine = [x for x in R.get("spine", []) if x != chest][:1]
    if not (hips or chest or head):
        raise ToolError("BONES_NOT_RECOGNISED", "No hips, spine, chest or head bone found by name in %s" % arm.name,
                        hint="Bones: %s" % [b.name for b in arm.data.bones][:40])
    act, old = _new_action(arm, a.get("name") or "%s_Idle_Breathe_01" % arm.name)
    K = _Keyer(arm)
    breaths = max(2, int(round(secs / (40.0 / 24.0))))                    # a breath is about 40 frames at 24 fps
    breath_deg = float(a["breath_cm"]) / 100.0 / max(0.2 * Hh, 1e-3) * 57.3 * 0.6
    sway = float(a["sway_cm"]) / 100.0
    head_deg = float(a["head_deg"])
    arm_deg = float(a["arm_sway_deg"])
    lag = lambda fr: int(round(fr * fps / 24.0))
    samples = 16
    uppers = [first(R, "upper_arm_" + s) for s in "lr"]
    shoulders = [first(R, "shoulder_" + s) for s in "lr"]
    for i in range(samples + 1):
        t = i / samples
        fr = f0 + int(round(t * n))
        b = math.sin(2 * math.pi * breaths * t)
        w = math.sin(2 * math.pi * t)                                       # one weight shift each way per loop
        rots, locs = {}, {}
        if hips:
            locs[hips] = tuple(side * (sway * w))
            rots[hips] = [(fwd, 1.2 * w)]                                   # the hip rises on the side carrying the weight
        # the chest and head answer the hips a few frames later: shifted samples
        tl = (t - lag(2) / n) % 1.0
        b2 = math.sin(2 * math.pi * breaths * tl)
        w2 = math.sin(2 * math.pi * tl)
        if chest:
            rots[chest] = [(side, -breath_deg * (0.5 + 0.5 * b2)), (fwd, -0.9 * w2)]   # the shoulder drops on the weight side
        for sp in spine:
            rots[sp] = [(side, -0.4 * breath_deg * (0.5 + 0.5 * b2))]
        for s, sh in zip("lr", shoulders):
            if sh:
                rots[sh] = [(fwd, (1 if s == "l" else -1) * 0.8 * (0.5 + 0.5 * b2))]
        tl4 = (t - lag(4) / n) % 1.0
        # the head drifts to a point of interest and holds there (a moving hold), then back
        look = math.sin(2 * math.pi * tl4) * 0.7 + math.sin(4 * math.pi * tl4 + 1.1) * 0.3
        if head:
            rots[head] = [(up, head_deg * look), (side, -0.5 * head_deg * math.sin(2 * math.pi * 2 * tl4))]
        if neck:
            rots[neck] = [(up, 0.4 * head_deg * look)]
        tl3 = (t - lag(3) / n) % 1.0
        for s, ua in zip("lr", uppers):
            if ua:
                rots[ua] = [(side, arm_deg * math.sin(2 * math.pi * tl3 + (0 if s == "l" else 0.9))),
                            (fwd, (8 if s == "r" else -8) * (1 if True else 1))]
        K.pose(fr, rots, locs)
    for fc in action_curves(act):
        if not any(m.type == "CYCLES" for m in fc.modifiers):
            fc.modifiers.new("CYCLES")
    blinks = _blinks(arm, f0, n, fps, int(a["seed"])) if a["blinks"] else []
    if a["set_scene_range"]:
        sc.frame_start, sc.frame_end = f0, f0 + n - 1
    sc.frame_set(f0)
    return {"armature": arm.name, "action": act.name, "previous_action": old.name if old else None, "frames": [f0, f0 + n - 1],
            "seconds": round(n / fps, 2), "breaths": breaths, "bones": sorted({b for b in [hips, chest, neck, head] + spine + uppers + shoulders if b}),
            "blinks": blinks, "keys": K.keys}


def _blinks(arm, f0, n, fps, seed):
    """Blink shape keys on the meshes this armature deforms, at irregular times: at the start of a new thought, not on a beat."""
    rng = np.random.default_rng(seed)
    meshes = [o for o in core.scene_objects() if o.type == "MESH" and o.data.shape_keys and
              (o.parent == arm or any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers))]
    out = []
    for o in meshes:
        kb = [k for k in o.data.shape_keys.key_blocks if re.search("blink", k.name.lower())]
        if not kb:
            continue
        t, times = rng.uniform(0.6, 1.4), []
        while t < n / fps - 0.4:
            times.append(t)
            if rng.uniform() < 0.2 and t + 0.4 < n / fps - 0.4:
                times.append(t + 0.33)                                      # now and then a double blink
            t += rng.uniform(2.0, 4.5)
        for k in kb:
            path = 'key_blocks["%s"].value' % k.name
            for ts in times:
                fr = f0 + int(round(ts * fps))
                for df, v in ((0, 0.0), (int(round(fps * 0.05)) or 1, 1.0), (int(round(fps * 0.13)) or 3, 0.0)):
                    k.value = v
                    o.data.shape_keys.keyframe_insert(path, frame=fr + df)
        out.append({"object": o.name, "shapes": [k.name for k in kb], "seconds": [round(x, 2) for x in times]})
    return out


# --------------------------------------------------------------------------------------------- combat_animate

@tool("combat_animate")
def combat_animate(a):
    arm = get_armature(a)
    core.ensure_object_mode()
    R = roles(arm)
    sc = core.scene()
    fps = sc.render.fps / sc.render.fps_base
    kind, weight = a["kind"], a["weight"]
    f0 = int(a["start_frame"])
    fwd, up, side = _dirs(arm, a["forward"])
    s = "r" if a["hand"] == "right" else "l"
    o = _mirror(s)
    hips, chest, head, neck = first(R, "hips"), first(R, "chest", "spine"), first(R, "head"), first(R, "neck")
    spine = [x for x in R.get("spine", []) if x != chest][:1]
    ua, fa = first(R, "upper_arm_" + s), first(R, "forearm_" + s)
    ua2, fa2 = first(R, "upper_arm_" + o), first(R, "forearm_" + o)
    if not chest or (kind == "attack" and not ua):
        raise ToolError("BONES_NOT_RECOGNISED", "Need a spine or chest bone%s by name in %s" % (" and an upper arm" if kind == "attack" else "", arm.name),
                        hint="Bones: %s" % [b.name for b in arm.data.bones][:40])
    Hh, _g = rig_height(arm)
    twist_sign = 1 if s == "r" else -1                                    # a right-hand strike brings the right shoulder forward
    act, old = _new_action(arm, a.get("name") or "%s_Combat_%s_%s_01" % (arm.name, "Attack" if kind == "attack" else "Hit", weight.title()))
    K = _Keyer(arm)
    markers = []

    def mark(name, frame):
        m = act.pose_markers.new(name)
        m.frame = int(frame)
        markers.append({"name": name, "frame": int(frame), "seconds": round((frame - f0) / fps, 3)})

    hold = int(a["hitstop_frames"]) if a.get("hitstop_frames") is not None else int(round(HITSTOP[weight] * fps / 60.0))
    if kind == "attack":
        if a["style"] == "fighting":
            st, ac, rc = (max(1, int(round(x * fps / 60.0))) for x in FIGHTING[weight])
        else:
            st, ac, rc = (max(1, int(round(x * fps))) for x in ACTION[weight])
        big = {"light": 0.7, "medium": 1.0, "heavy": 1.35}[weight]
        guard = {ua: [(side, 25), (fwd, 10 * (1 if s == "l" else -1))], fa: [(side, 80)] if fa else [],
                 chest: [], hips: []}
        if ua2:
            guard[ua2] = [(side, 25)]
        if fa2:
            guard[fa2] = [(side, 85)]
        guard = {k: v for k, v in guard.items() if k}
        f_ant = f0 + max(1, int(round(st * 0.65)))
        f_hit = f0 + st                                                     # the first active frame
        f_act_end = f_hit + ac - 1 + hold
        f_follow = f_act_end + max(2, int(round(rc * 0.35)))       # follow-through: carry on past the strike, then ease back
        f_settle = f_act_end + max(2, int(round(rc * 0.7)))
        f_end = f_act_end + rc
        K.pose(f0, guard)
        # anticipation: weight back, chest and arm wound up away from the target
        ant = dict(guard)
        ant[chest] = [(up, -twist_sign * 14 * big)]
        if hips:
            ant[hips] = [(up, -twist_sign * 6 * big)]
        ant[ua] = [(side, -15 * big), (fwd, 10 * (1 if s == "l" else -1))]
        if fa:
            ant[fa] = [(side, 110)]
        locs = {hips: tuple(-fwd * 0.012 * Hh * big)} if hips else None
        K.pose(f_ant, ant, locs, interp="LINEAR")                           # snap out of the wind-up: no ease into the strike
        # the hips lead the strike by a frame, then the chest and the arm
        if hips and f_hit - 1 > f_ant:
            K.pose(f_hit - 1, {hips: [(up, twist_sign * 8 * big)]}, {hips: tuple(fwd * 0.01 * Hh * big)}, interp="LINEAR")
        strike = {chest: [(up, twist_sign * 22 * big)], ua: [(side, 85)]}
        if fa:
            strike[fa] = [(side, 4)]
        if ua2:
            strike[ua2] = [(side, 10)]
        if fa2:
            strike[fa2] = [(side, 100)]
        if head:
            strike[head] = [(up, -twist_sign * 10 * big)]                  # the eyes stay on the target
        if hips:
            strike[hips] = [(up, twist_sign * 10 * big)]
        slocs = {hips: tuple(fwd * 0.015 * Hh * big)} if hips else None
        K.pose(f_hit, strike, slocs, interp="CONSTANT" if hold else "BEZIER")
        if hold:
            K.pose(f_hit + hold, strike, slocs)                             # hitstop: the pose freezes on contact
        K.pose(f_act_end, strike, slocs)
        follow = dict(strike)
        follow[chest] = [(up, twist_sign * 25 * big)]
        follow[ua] = [(side, 88)]
        K.pose(f_follow, follow, slocs)
        settle = {k: [(ax, d * -0.06) for ax, d in v] for k, v in strike.items()}
        for k, v in guard.items():
            settle[k] = v + settle.get(k, [])
        K.pose(f_settle, settle, {hips: tuple(-fwd * 0.002 * Hh)} if hips else None)
        K.pose(f_end, guard, {hips: (0, 0, 0)} if hips else None)
        mark("Attack_Start", f0)
        mark("Impact", f_hit)
        mark("HitWindow_Open", f_hit)
        mark("HitWindow_Close", f_act_end)
        mark("Cancel_Open", f_act_end + int(round(rc * 0.6)))
        mark("Attack_End", f_end)
        timing = {"startup": st, "active": ac, "hitstop": hold, "recovery": rc, "total": f_end - f0,
                  "seconds": {"startup": round(st / fps, 3), "active": round(ac / fps, 3), "recovery": round(rc / fps, 3), "total": round((f_end - f0) / fps, 3)}}
    else:
        dirn = a["direction"]
        big = {"light": 0.6, "medium": 1.0, "heavy": 1.5}[weight]
        # the body bends away from the hit: a hit from the front pushes the chest back
        away = {"front": -fwd, "back": fwd, "left": -side, "right": side}[dirn]
        axis = up.cross(away).normalized()                                  # turning about this axis tips the chest toward "away"
        rec = max(3, int(round({"light": 0.3, "medium": 0.45, "heavy": 0.6}[weight] * fps)))
        f_hit = f0 + 1                                                      # zero blend: the reaction is at full weight on the next frame
        react = {chest: [(axis, 12 * big)]}
        for sp in spine:
            react[sp] = [(axis, 7 * big)]
        if hips:
            react[hips] = [(axis, -4 * big)]
        if neck:
            react[neck] = [(axis, 3 * big)]
        for u in (ua, ua2):
            if u:
                react[u] = [(axis, -12 * big)]
        rest = {k: [] for k in list(react) + ([head] if head else [])}
        K.pose(f0, rest, {hips: (0, 0, 0)} if hips else None)              # every bone that reacts starts from rest
        locs = {hips: tuple(away * 0.02 * Hh * big)} if hips else None
        K.pose(f_hit, react, locs, interp="CONSTANT" if hold else "BEZIER")
        if hold:
            K.pose(f_hit + hold, react, locs)
        # the head whips a frame later and further (overlap), then everything recovers with a small overshoot
        f_whip = f_hit + hold + max(1, int(round(fps / 30.0)))
        whip = dict(react)
        if head:
            whip[head] = [(axis, 8 * big)]
        K.pose(f_whip, whip, locs)
        f_over = f_whip + int(round(rec * 0.6))
        over = {k: [(ax, -0.12 * d) for ax, d in v] for k, v in whip.items()}
        K.pose(f_over, over, {hips: tuple(-away * 0.003 * Hh)} if hips else None)
        f_end = f_whip + rec
        K.pose(f_end, {k: [] for k in whip}, {hips: (0, 0, 0)} if hips else None)
        mark("Hit_Impact", f_hit)
        mark("Cancel_Open", f_whip + int(round(rec * 0.5)))
        mark("React_End", f_end)
        timing = {"blend_in_frames": 0, "hitstop": hold, "recovery": f_end - f_whip, "total": f_end - f0,
                  "seconds": {"total": round((f_end - f0) / fps, 3)}}
    if a["set_scene_range"]:
        sc.frame_start, sc.frame_end = f0, f_end
    sc.frame_set(f0)
    return {"armature": arm.name, "action": act.name, "previous_action": old.name if old else None, "kind": kind, "weight": weight,
            "frames": [f0, f_end], "fps": fps, "timing": timing, "markers": markers, "keys": K.keys}


# --------------------------------------------------------------------------------------------- VR avatar

def _mesh_obj(name, bm, col, mat=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    if mat is not None:
        me.materials.append(mat)
    return ob


def _capsule(radius, length, segs=16, rings=6, taper=1.0):
    """A capsule along +Y from 0 to length: the arm mesh that Stretch To scales."""
    import bmesh
    bm = bmesh.new()
    verts = []
    prof = []
    for i in range(rings + 1):                                              # the cap at y=0
        ang = math.pi / 2 * (1 - i / rings)
        prof.append((-math.sin(ang) * radius, math.cos(ang) * radius))
    for i in range(rings + 1):                                              # the cap at y=length, a little thinner
        ang = math.pi / 2 * i / rings
        prof.append((length + math.sin(ang) * radius * taper, math.cos(ang) * radius * taper))
    for y, r in prof:
        ring = []
        for j in range(segs):
            t = 2 * math.pi * j / segs
            ring.append(bm.verts.new((max(r, 1e-5) * math.cos(t), y, max(r, 1e-5) * math.sin(t))))
        verts.append(ring)
    for r0, r1 in zip(verts, verts[1:]):
        for j in range(segs):
            bm.faces.new((r0[j], r0[(j + 1) % segs], r1[(j + 1) % segs], r1[j]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    return bm


def _blob(center, radii, segs=24, rings=12):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * radii[0] + center[0], v.co.y * radii[1] + center[1], v.co.z * radii[2] + center[2]))
    return bm


def _join_bms(parts):
    import bmesh
    bm = bmesh.new()
    me = bpy.data.meshes.new("_tmp")
    for p in parts:
        p.to_mesh(me)
        p.free()
        bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    return bm


def _empty(name, col, loc, size=0.05, kind="PLAIN_AXES", parent=None):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = kind
    e.empty_display_size = size
    col.objects.link(e)
    if parent is not None:
        e.parent = parent
        e.matrix_parent_inverse = parent.matrix_world.inverted()
    e.location = loc
    return e


def _material(name, rgb, rough=0.6):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = core.to_linear(list(rgb) + [1.0])
    b.inputs["Roughness"].default_value = rough
    return m


@tool("create_vr_avatar")
def create_vr_avatar(a):
    core.ensure_object_mode()
    name = a["name"]
    if bpy.data.objects.get(name + "_Root"):
        raise ToolError("NAME_TAKEN", "An avatar named %r exists" % name, hint="Pass another name.")
    h = float(a["height"])
    eye = h * 0.936                                                         # eye height of an adult, about 93.6% of stature
    arm_len = float(a["arm_length"]) if a.get("arm_length") else 0.45 * h  # shoulder to palm: long enough to reach the player's real hands
    col = bpy.data.collections.new(name)
    core.scene().collection.children.link(col)
    style = a["style"]
    skin = _material(name + "_Body", a["color"], 0.75)
    face = _material(name + "_Face", a["face_color"], 0.6)
    root = _empty(name + "_Root", col, (0, 0, 0), 0.3, "CIRCLE")
    head_t = _empty(name + "_VR_Head", col, (0, 0, eye), 0.12, "ARROWS")
    hands_t = {s: _empty("%s_VR_Hand.%s" % (name, s.upper()), col, ((0.28 if s == "l" else -0.28) * h / 1.75, -0.3 * h / 1.75, 0.55 * h), 0.08, "ARROWS")
               for s in ("l", "r")}
    body = _empty(name + "_Body", col, (0, 0, eye - 0.25 * h / 1.75), 0.1, "CUBE")
    c = body.constraints.new("COPY_LOCATION")                               # the body hangs under the head
    c.target = head_t
    c.use_offset = False
    c.use_z = False
    c2 = body.constraints.new("COPY_ROTATION")                              # and turns with the head's yaw only: the horizon never tilts
    c2.target = head_t
    c2.use_x = c2.use_y = False
    # head
    hr = 0.115 * h / 1.75
    parts = [_blob((0, 0, 0), (hr, hr * 1.02, hr * 1.05))]
    if style == "primate":
        parts += [_blob((0, -hr * 0.78, -hr * 0.35), (hr * 0.62, hr * 0.42, hr * 0.42)),          # a muzzle
                  _blob((0, -hr * 0.72, hr * 0.28), (hr * 0.85, hr * 0.28, hr * 0.18)),           # a brow ridge
                  _blob((hr * 0.95, 0.0, 0.05 * hr), (hr * 0.2, hr * 0.1, hr * 0.26)),
                  _blob((-hr * 0.95, 0.0, 0.05 * hr), (hr * 0.2, hr * 0.1, hr * 0.26))]
    headm = _mesh_obj(name + "_Head", _join_bms(parts), col, skin)
    headm.parent = head_t
    headm.location = (0, 0.02 * h / 1.75, -0.02 * h / 1.75)
    eyes = _mesh_obj(name + "_Eyes", _join_bms([_blob((sx * hr * 0.36, -hr * 0.9, hr * 0.12), (hr * 0.13,) * 3, 12, 8) for sx in (-1, 1)]), col, face)
    eyes.parent = head_t
    eyes.location = headm.location
    # an upper torso cut at the waist (Gorilla Tag-style bodies drop the legs: nothing to slide or pop)
    tw = 0.19 * h / 1.75
    torso = None
    if a["torso"]:
        torso = _mesh_obj(name + "_Torso", _join_bms([_blob((0, 0.02 * h / 1.75, -0.13 * h / 1.75), (tw, tw * 0.75, 0.24 * h / 1.75))]), col, skin)
        torso.parent = body
    sh_off = {"l": Vector((tw * 0.95, 0.0, -0.1 * h / 1.75)), "r": Vector((-tw * 0.95, 0.0, -0.1 * h / 1.75))}
    arm_r = 0.045 * h / 1.75 * float(a["arm_thickness"])
    out_arms = {}
    for s in ("l", "r"):
        sh = _empty("%s_Shoulder.%s" % (name, s.upper()), col, sh_off[s], 0.04, "SPHERE", parent=None)
        sh.parent = body
        sh.location = sh_off[s]
        follow = _empty("%s_Hand_Follow.%s" % (name, s.upper()), col, (0, 0, 0), 0.05, "SPHERE")
        cl = follow.constraints.new("COPY_LOCATION")
        cl.target = hands_t[s]
        ld = follow.constraints.new("LIMIT_DISTANCE")                       # the reach clamp: the hand stops at the arm's length
        ld.target = sh
        ld.distance = arm_len
        ld.limit_mode = "LIMITDIST_INSIDE"
        cr = follow.constraints.new("COPY_ROTATION")
        cr.target = hands_t[s]
        hand = _mesh_obj("%s_Hand.%s" % (name, s.upper()), _join_bms([_blob((0, -0.02 * h / 1.75, 0), (0.05 * h / 1.75, 0.07 * h / 1.75, 0.035 * h / 1.75)),
                                                                     _blob(((0.04 if s == "l" else -0.04) * h / 1.75, -0.03 * h / 1.75, 0.0),
                                                                           (0.018 * h / 1.75, 0.035 * h / 1.75, 0.018 * h / 1.75), 12, 6)]), col, skin)
        hand.parent = follow
        rest = 0.5
        armm = _mesh_obj("%s_Arm.%s" % (name, s.upper()), _capsule(arm_r, rest, taper=0.8), col, skin)
        armm.parent = sh
        st = armm.constraints.new("STRETCH_TO")                             # arm.scale = distance / rest length, every frame
        st.target = follow
        st.rest_length = rest
        st.volume = "NO_VOLUME" if a["arm_style"] == "rubber" else "VOLUME_XZX"
        st.bulge = 1.0
        out_arms[s] = {"shoulder": sh.name, "hand_follow": follow.name, "hand": hand.name, "arm": armm.name, "tracked": hands_t[s].name}
    # a body collider: what the physics pushes, never rendered
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * 0.25 * h / 1.75, v.co.y * 0.25 * h / 1.75, v.co.z * 0.35 * h / 1.75))
    collider = _mesh_obj(name + "_Body_Collider", bm, col)
    collider.parent = body
    collider.location = (0, 0, -0.15 * h / 1.75)
    collider.display_type = "WIRE"
    collider.hide_render = True
    collider["mf_collider"] = True
    for ob in (root, head_t, body):
        ob["mf_vr_avatar"] = name
    root["mf_vr_height"] = h
    root["mf_vr_eye_height"] = eye
    root["mf_vr_arm_length"] = arm_len
    root["max_arm_length_from_head"] = round(arm_len + (head_t.location - (body.location + sh_off["l"])).length, 3)
    bpy.context.view_layer.update()
    for ob in col.objects:
        if ob is not root and ob.parent is None:
            mwo = ob.matrix_world.copy()
            ob.parent = root
            ob.matrix_world = mwo
    demo = None
    if a["demo"]:
        demo = _vr_demo(name, head_t, hands_t, h, int(a["demo_frames"]), arm_len, body.location.z + sh_off["l"].z)
    bpy.context.view_layer.update()
    tris = sum(sum(len(p.vertices) - 2 for p in ob.data.polygons) for ob in col.objects if ob.type == "MESH" and not ob.get("mf_collider"))
    return {"name": name, "collection": col.name, "height": h, "eye_height": round(eye, 3), "arm_length": round(arm_len, 3),
            "max_reach_from_head": root["max_arm_length_from_head"], "tracked": {"head": head_t.name, "left_hand": hands_t["l"].name, "right_hand": hands_t["r"].name},
            "body": body.name, "arms": out_arms, "collider": collider.name, "triangles": tris, "demo": demo,
            "how_it_works": "Drive the three tracked empties from the headset and controllers. The body follows the head's position and yaw only; "
                            "each hand follows its controller up to the arm's reach; the arm meshes stretch from shoulder to hand."}


def _vr_demo(name, head, hands, h, n, reach, shoulder_z):
    """A looping push: the hands take turns planting on a waist-high ledge in front and sweeping back, the way arm
    locomotion moves a player, while the head rides forward a little."""
    s = h / 1.75
    zc = shoulder_z - 0.6 * reach
    z0 = head.location.z
    for e in [head] + list(hands.values()):
        e.animation_data_create()
    for i in range(17):
        t = i / 16.0
        fr = 1 + int(round(t * n))
        head.location = (0, -0.04 * s * math.sin(2 * math.pi * t), z0)
        head.keyframe_insert("location", frame=fr)
        for side, e in hands.items():
            x = (0.3 if side == "l" else -0.3) * s
            u = (t + (0.0 if side == "l" else 0.5)) % 1.0
            if u < 0.5:                                     # planted: the hand sweeps back along the ledge
                y, z = -0.32 * s + 0.34 * s * (u / 0.5), zc
            else:                                           # lifted: it swings forward for the next push
                v = (u - 0.5) / 0.5
                y, z = 0.02 * s - 0.34 * s * v, zc + 0.15 * s * math.sin(math.pi * v)
            e.location = (x, y, z)
            e.keyframe_insert("location", frame=fr)
    for e in [head] + list(hands.values()):
        from .tools_anim import fcurve_sets
        for _bag, fcs in fcurve_sets(e):
            for fc in fcs:
                if not any(m.type == "CYCLES" for m in fc.modifiers):
                    fc.modifiers.new("CYCLES")
    sc = core.scene()
    sc.frame_start, sc.frame_end = 1, n
    return {"frames": [1, n], "what": "the hands take turns pushing a waist-high ledge, the head moves with them"}


# --------------------------------------------------------------------------------------------- vr_check

def _find(names, *pats):
    for n in names:
        if any(re.search(p, n.lower()) for p in pats):
            return n
    return None


@tool("vr_check")
def vr_check(a):
    objs = list(core.scene_objects())
    names = [o.name for o in objs]
    head = a.get("head") or _find(names, r"vr_?head", r"hmd", r"headset")
    hl = a.get("left_hand") or _find(names, r"vr_?hand\.?l\b", r"vr_?hand[._]l$", r"controller.?l", r"left.?controller")
    hr = a.get("right_hand") or _find(names, r"vr_?hand\.?r\b", r"vr_?hand[._]r$", r"controller.?r", r"right.?controller")
    for n in (head, hl, hr):
        if n and n not in names:
            raise ToolError("OBJECT_NOT_FOUND", "No object named %r" % n)
    if not head or not (hl or hr):
        raise ToolError("NOT_A_VR_AVATAR", "Could not find the tracked head and hands",
                        hint="Pass head, left_hand and right_hand (the objects the headset and controllers drive), or build one with create_vr_avatar.")
    issues, add = _issues()
    sc = core.scene()
    keep = sc.frame_current
    fps = sc.render.fps / sc.render.fps_base
    f0, f1 = sc.frame_start, sc.frame_end
    step = max(1, (f1 - f0) // 48)
    frames = list(range(f0, f1 + 1, step)) if f1 > f0 else [keep]
    ob = bpy.data.objects
    bodies = [o for o in objs if re.search(r"(^|_)body$|torso$|chest$", o.name.lower()) and o.type in ("EMPTY", "MESH")]
    follows = {s: _find(names, r"hand_?follow\.?%s\b" % s, r"hand_?follow[._]%s$" % s) for s in "lr"}
    handm = {s: _find(names, r"(^|_)hand\.%s$" % s, r"(^|_)hand_%s$" % s) for s in "lr"}
    shoulders = {s: _find(names, r"shoulder\.?%s\b" % s, r"shoulder[._]%s$" % s) for s in "lr"}
    tilt, miss, reach_hits, through = 0.0, 0.0, 0, 0
    _head_z = []
    torso = next((o for o in objs if o.type == "MESH" and re.search(r"torso|chest|body$", o.name.lower()) and not o.get("mf_collider")), None)
    try:
        for f in frames:
            sc.frame_set(f)
            _head_z.append(ob[head].matrix_world.translation.z)
            for b in bodies:
                e = b.matrix_world.to_euler()
                tilt = max(tilt, math.degrees(max(abs(e.x), abs(e.y))))
            for s, tgt in (("l", hl), ("r", hr)):
                if not tgt:
                    continue
                tp = ob[tgt].matrix_world.translation
                fol = ob[follows[s]] if follows[s] else (ob[handm[s]] if handm[s] else None)
                if fol is None:
                    continue
                d = (fol.matrix_world.translation - tp).length
                shn = ob[shoulders[s]] if shoulders[s] else None
                clamp = next((c for c in fol.constraints if c.type == "LIMIT_DISTANCE"), None)
                if clamp is not None and shn is not None and (tp - shn.matrix_world.translation).length > clamp.distance - 1e-4:
                    reach_hits += 1
                else:
                    miss = max(miss, d)
                if torso is not None and shn is not None:
                    mid = (shn.matrix_world.translation + fol.matrix_world.translation) * 0.5
                    inv = torso.matrix_world.inverted()
                    okc, loc, nrm, _i = torso.closest_point_on_mesh(inv @ mid)
                    if okc and (inv @ mid - loc).dot(nrm) < -0.01:
                        through += 1
    finally:
        sc.frame_set(keep)
    out = {"head": head, "hands": {"left": hl, "right": hr}, "frames_checked": len(frames), "body_tilt_deg": round(tilt, 2),
           "hand_error_mm": round(miss * 1000, 1), "frames_at_full_reach": reach_hits, "fps": fps}
    if not bodies:
        add("low", "no body object follows the head", [head], "A body that turns with the head's yaw gives the arms somewhere to grow from (create_vr_avatar).",
            "Hands floating with nothing between them read as tools, not as a body.")
    elif tilt > 1.0:
        add("high", "the body tilts %.1f degrees with the head" % tilt, [b.name for b in bodies],
            "Copy only the head's yaw (Z rotation) to the body.", "A tilting body or horizon is the fastest way to make a VR player sick.")
    if miss > 0.01:
        add("medium", "a hand sits %.0f mm from its controller within reach" % (miss * 1000), [hl or hr],
            "Drive the hand from the controller directly (copy location and rotation); smooth only the remote players.",
            "Hands that match the controllers are the strongest cue that the body is yours.")
    if not any(c.type == "LIMIT_DISTANCE" for s in "lr" if follows[s] for c in ob[follows[s]].constraints) and \
            not any(c.type == "IK" for o in objs if o.type == "ARMATURE" for pb in o.pose.bones for c in pb.constraints):
        add("medium", "no reach clamp on the hands", [hl or hr], "Limit each hand to the arm's length from the shoulder (Limit Distance), "
            "or clamp the IK target to the two bone lengths.", "Past full reach an unclamped solver stretches or flips the arm.")
    if through:
        add("low", "the arm passes through the torso on %d of %d checked frames" % (through, len(frames)), [torso.name],
            "Narrow the torso, move the shoulders out, or let the arm start at the torso's surface.", "Arms through the chest break the body when the player looks down.")
    legs = [o.name for o in objs if o.type in ("MESH", "ARMATURE") and re.search(r"leg|foot|feet|thigh|shin|knee", o.name.lower())]
    if legs:
        add("low", "the avatar has legs (%s)" % ", ".join(legs[:3]), legs, "With head and hands tracked, hide the legs or solve them with full-body IK and planted feet.",
            "Three tracked points cannot know where the feet are: legs slide and knees pop. Gorilla Tag-style bodies drop them.")
    if a.get("player_height"):
        ph = float(a["player_height"])
        eye = ph * 0.936
        hz = max(_head_z)
        out["eye_height"] = round(hz, 3)
        if abs(hz - eye) > 0.05:
            add("medium", "the eyes stand at %.2f m; a %.2f m player's are at about %.2f m" % (hz, ph, eye), [head],
                "Set the avatar from the player's real height and keep the eye height real.", "5 cm off is noticeable when the player looks down; 10% too tall makes the world small.")
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objs if o.type == "MESH" and not o.hide_render and not o.get("mf_collider"))
    mats = {m for o in objs if o.type == "MESH" and not o.hide_render for m in o.data.materials if m}
    out["triangles"], out["materials"] = tris, len(mats)
    if tris > int(a["max_tris"]):
        add("low", "%d triangles; a standalone headset avatar budget is about %d" % (tris, a["max_tris"]), [head],
            "Decimate or drop hidden parts (lod_generate).", "Ten players in a room each draw the whole avatar at 72-120 Hz.")
    if fps < 72 and f1 > f0:
        add("low", "the scene animates at %.0f fps; headsets refresh at 72-120 Hz" % fps, [head], "Preview at 72 or 90 fps.",
            "A frame at 90 Hz is 11.1 ms for everything.")
    cams = [o for o in objs if o.type == "CAMERA"]
    for cam in cams:
        if cam.animation_data and cam.animation_data.action and cam.parent is None:
            add("medium", "camera %s is animated on its own" % cam.name, [cam.name], "In VR the camera is the player's head: parent it to the head, never animate it.",
                "Camera motion the player did not make is nausea.")
    return _finish(issues, **out)


# --------------------------------------------------------------------------------------------- skeleton_check

BONE_BUDGET = {"mobile": (20, 30), "vr": (20, 40), "desktop": (50, 70), "console": (50, 90), "hero": (100, 250)}


@tool("skeleton_check")
def skeleton_check(a):
    arm = get_armature(a)
    issues, add = _issues()
    bones = arm.data.bones
    mw = arm.matrix_world
    platform = a["platform"]
    deform = [b for b in bones if b.use_deform]
    nd = len(deform)
    R = roles(arm)
    out = {"armature": arm.name, "bones": len(bones), "deform_bones": nd, "platform": platform}
    lo, hi = BONE_BUDGET[platform]
    out["budget"] = {"typical": [lo, hi]}
    if nd > hi * 1.25:
        add("medium", "%d deforming bones; %s rigs usually carry %d-%d" % (nd, platform, lo, hi), [arm.name],
            "Drop face and finger bones from the game skeleton or keep them for the hero LOD only; turn off Deform on helper bones.",
            "Every deforming bone is skinned on every vertex shader call; bones cost CPU per character per frame.")
    # root
    roots = [b for b in bones if b.parent is None]
    out["roots"] = [b.name for b in roots]
    if len(roots) > 1:
        add("medium", "%d root bones (%s)" % (len(roots), ", ".join(b.name for b in roots[:4])), [b.name for b in roots],
            "Parent everything under one root bone at the floor between the feet.", "Engines expect one skeleton root; extra roots become separate skeletons.")
    root = roots[0] if roots else None
    Hh, ground = rig_height(arm)
    if root is not None:
        rh = mw @ root.head_local
        out["root_at"] = rnd(list(rh), 3)
        far = max(abs(rh.x), abs(rh.y), abs(rh.z - ground))
        if far > 0.02 * Hh:
            add("medium" if far > 0.1 * Hh else "low", "the root bone sits at %s, not on the floor under the character" % rnd(list(rh), 3), [root.name],
                "Put the root at the origin on the floor; the hips are its child.", "Root motion and capsule alignment read the root; an offset root moves the character.")
        if root.use_deform and len(root.children) and not re.search("root", root.name.lower()):
            add("low", "the top bone %r deforms the mesh" % root.name, [root.name], "Add a non-deforming root at the floor and parent the hips to it.",
                "With the hips as the root there is nowhere to put root motion.")
    if max(abs(v - 1.0) for v in mw.to_scale()) > 1e-3:
        add("medium", "the armature object is scaled %s" % rnd(list(mw.to_scale()), 3), [arm.name], "Apply the scale (apply_transforms).",
            "A scaled skeleton exports scale on the root, and every socket and IK target in the engine is off.")
    # bone axes: the length axis points at the child
    off = []
    for b in bones:
        if b.parent is None:
            continue                       # a root bone lies on the floor; it has no limb to point along
        kids = [c for c in b.children if c.use_connect or (c.head_local - b.tail_local).length < 0.15 * max(b.length, 1e-6)]
        if len(b.children) == 1 and not kids:
            c = b.children[0]
            v = c.head_local - b.head_local
            if v.length > 1e-6 and (b.tail_local - b.head_local).angle(v, 0) > math.radians(30) and (c.head_local - b.tail_local).length > 0.3 * b.length:
                off.append(b.name)
    if off:
        add("low", "%d bones do not point at their child (%s)" % (len(off), ", ".join(off[:4])), off,
            "Point each bone's tail at its child's head so the length axis runs down the limb.",
            "IK solvers and twist math assume the length axis points at the next joint.")
    # mirrored pairs and their rolls
    names = {b.name for b in bones}
    unpaired, rolls = [], []
    for b in bones:
        sd = _side(b.name)
        if sd != "l":
            continue
        cands = [re.sub(r"\.L(\.\d+)?$", lambda m: ".R" + (m.group(1) or ""), b.name), re.sub(r"_L$", "_R", b.name), re.sub(r"_l$", "_r", b.name),
                 re.sub(r"^L_", "R_", b.name), b.name.replace("Left", "Right").replace("left", "right"), re.sub(r"^l_", "r_", b.name)]
        mate = next((c for c in cands if c != b.name and c in names), None)
        if mate is None:
            unpaired.append(b.name)
            continue
        m = bones[mate]
        za = b.z_axis if hasattr(b, "z_axis") else (b.matrix_local.to_3x3().col[2])
        zb = m.z_axis if hasattr(m, "z_axis") else (m.matrix_local.to_3x3().col[2])
        zbm = Vector((-zb.x, zb.y, zb.z))
        if za.length > 0 and zbm.length > 0 and za.angle(zbm, 0) > math.radians(45):
            rolls.append(b.name)
    if unpaired:
        add("low", "%d left bones with no right partner (%s)" % (len(unpaired), ", ".join(unpaired[:4])), unpaired,
            "Name sides consistently (.L/.R) and symmetrize the armature.", "Mirroring poses and retargeting pair bones by name.")
    if rolls:
        add("low", "%d left bones whose roll does not mirror the right (%s)" % (len(rolls), ", ".join(rolls[:4])), rolls,
            "Recalculate the roll on both sides together (Armature > Bone Roll > Recalculate) or symmetrize.",
            "With mismatched rolls the same rotation bends one elbow up and the other down; mirrored animation breaks.")
    # twist bones on long limb segments for a game skeleton
    if platform in ("desktop", "console", "hero"):
        twist = [b.name for b in bones if re.search("twist|roll", b.name.lower())]
        out["twist_bones"] = len(twist)
        limbs = [n for k in ("forearm_l", "forearm_r", "upper_arm_l", "upper_arm_r", "thigh_l", "thigh_r") for n in R.get(k, [])[:1]]
        if limbs and not twist:
            add("low", "no twist bones on the arms or thighs", limbs,
                "Add a twist bone per long segment that copies part of the end bone's roll (forearm: 50% of the hand), weighted in a gradient.",
                "Without them a turned wrist collapses the forearm like a candy wrapper.")
    # fingers
    fingers = [b.name for b in bones if re.search(r"finger|thumb|index|middle|ring|pinky|little", b.name.lower())]
    out["finger_bones"] = len(fingers)
    if fingers and platform in ("mobile", "vr") and len(fingers) > 10:
        add("low", "%d finger bones on a %s rig" % (len(fingers), platform), fingers[:6], "Keep a 1- or 2-bone hand (fist and point) or a grip pose for distant LODs.",
            "Fifteen finger bones per hand are as many as the whole body budget on mobile.")
    # naming hygiene
    bad = [b.name for b in bones if " " in b.name or re.search(r"\.\d{3}$", b.name) and not re.search(r"(spine|neck|tail|finger|toe)", b.name.lower())]
    if bad:
        add("low", "%d bone names with spaces or duplicate suffixes (%s)" % (len(bad), ", ".join(bad[:4])), bad,
            "Rename: no spaces, side as .L/.R or _l/_r.", "Spaces break exporters and command-line tools; .001 names are accidental duplicates.")
    ctrl = [b.name for b in bones if not b.use_deform]
    ctl_named = [n for n in ctrl if re.match(r"(ctl|ctrl|ik|mch|org|pole|tgt)[._]", n.lower())]
    out["control_bones"] = len(ctrl)
    if ctrl and len(ctl_named) < len(ctrl) * 0.5 and len(ctrl) >= 4:
        add("low", "%d non-deforming bones without a control prefix (%s)" % (len(ctrl) - len(ctl_named), ", ".join([n for n in ctrl if n not in ctl_named][:4])),
            [n for n in ctrl if n not in ctl_named][:12], "Prefix controls CTL_, IK targets IK_ and helpers MCH_, and leave Deform off so they stay out of the game skeleton.",
            "The export skeleton is the deform bones; the prefix tells everyone which bones animators may key.")
    # rest pose: arms out (T) or down 45 degrees (A)
    for s in "lr":
        ua = first(R, "upper_arm_" + s)
        if ua:
            d = (mw.to_3x3() @ (bones[ua].tail_local - bones[ua].head_local)).normalized()
            ang = math.degrees(math.asin(max(-1, min(1, -d.z))))
            out.setdefault("arm_rest_deg_below_horizontal", {})[s] = round(ang, 1)
            if ang > 60:
                add("low", "the %s arm rests %.0f degrees below horizontal" % ("left" if s == "l" else "right", ang), [ua],
                    "Bind in a T-pose (0 degrees) or an A-pose (about 45 degrees).", "Arms bound against the body have no room for clean shoulder weights.")
    # LOD ladder advice
    out["lod_ladder"] = [{"lod": 0, "bones": nd, "influences": 4 if platform in ("mobile", "vr") else 8},
                         {"lod": 1, "bones": max(1, int(nd * 0.7)), "influences": 4}, {"lod": 2, "bones": max(1, int(nd * 0.4)), "influences": 4},
                         {"lod": 3, "bones": max(1, int(nd * 0.2)), "influences": 2}, {"lod": 4, "bones": max(1, min(10, int(nd * 0.2))), "influences": 1}]
    out["axes"] = {"blender": "Z up, -Y forward", "unreal": "Z up, X forward, centimetres", "unity": "Y up, Z forward", "godot": "Y up, -Z forward"}
    return _finish(issues, **out)
