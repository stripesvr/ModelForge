"""0.16.0 tool definitions (animation: clip review, data contract, secondary motion, idles, combat, VR bodies, skeletons).
Imported by schema_v7.py."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schema_v7 import S, N, I, B, V3  # noqa: E402,F401

ARM = {"type": "string", "description": "Armature object (or a mesh it deforms). Defaults to the only armature in the scene."}
ISSUES = "issues:[{severity, problem, objects, fix, why}], score, passed"
FWD = V3("The way the character faces. Default -Y, Blender's front view.", [0, -1, 0])

TOOLS = [
    {
        "name": "animation_check", "group": "animation", "mutates": False,
        "description": "Review a clip the way an animation lead does in dailies: pops (a body part that jumps in one frame), "
                       "a loop that does not close or holds a doubled frame at the seam, mostly linear keys (even spacing "
                       "reads as mechanical), dead holds (nothing moving for over 16 frames at 24 fps: make it a moving "
                       "hold), a stiff torso (limbs swing while the hips and spine stay still), no overlap (the head peaks "
                       "on the same frame as the hips; it should trail by 2-3 frames), Euler rotations that turn past 180 "
                       "degrees between keys, hips that drift in an in-place loop, feet that never reach the ground or sink "
                       "into it, and arms that swing with the same-side leg. Reports the key interpolation mix (stepped "
                       "keys count as a blocking pass), holds, root travel and the overlap lag.",
        "args": {
            "armature": ARM,
            "frame_start": I(None, "First frame. Defaults to the action's range."),
            "frame_end": I(None, "Last frame. Defaults to the action's range."),
            "loop": S("auto", "Is it a cycle? auto: yes when the curves repeat (Cycles modifier) or the name says walk, run, idle, loop, cycle.",
                      enum=["auto", "yes", "no"]),
            "ground_z": N(None, "Height of the ground. Defaults to the lowest point of the rest skeleton."),
        },
        "required": [],
        "returns": "{armature, action, frames, frame_count, fps, seconds, loops, interpolation:{type: share}, pops:[{bone, frame, mm}], "
                   "seam_step_mm, seam_vs_normal_step, holds, torso_motion, overlap:{head_after_hips_frames}, root_motion_m, hips_drift_mm, feet, "
                   "arm_leg_correlation, " + ISSUES + "}",
        "example": {"armature": "Hero_Rig"},
    },
    {
        "name": "animation_budget", "group": "animation", "mutates": False,
        "description": "The animation data contract and memory budget for every clip on a skeleton: length in frames and "
                       "seconds, loops, root motion or in place, events (pose markers) with their times, animated versus "
                       "constant tracks, and memory: raw = bones x samples x 10 floats x 4 bytes, with estimates at 20:1 "
                       "(ACL-class compression) and a safe 10:1. Flags names with spaces, default, duplicate or versioned "
                       "names, names that do not say the action (use <Character>_<Category>_<Action>_<Direction>_<Variant>), "
                       "attacks with no hit-window or impact event, locomotion with no foot-contact events, unnamed events, "
                       "loops whose curves end on a different value, a scaled armature or scene unit scale, more bones than "
                       "a mobile or VR mesh section skins (75), and an odd frame rate.",
        "args": {
            "armature": ARM,
            "sample_rate": N(None, "Samples per second the engine stores. Defaults to the scene rate; games often keep 30."),
            "budget_mb": N(None, "Memory budget for these clips in MB, checked against the 10:1 estimate."),
            "platform": S("desktop", "Target platform: mobile and vr cap a skinned section at 75 bones.", enum=["desktop", "console", "mobile", "vr"]),
        },
        "required": [],
        "returns": "{armature, bones, sample_rate, actions:[{action, frames, seconds, loops, root_motion, bones_keyed, tracks_animated, "
                   "tracks_constant_share, raw_kb, est_kb_20_to_1, est_kb_10_to_1, events}], raw_mb, est_mb_20_to_1, est_mb_10_to_1, "
                   "formula, contract, " + ISSUES + "}",
        "example": {"armature": "Hero_Rig", "sample_rate": 30, "platform": "mobile"},
    },
    {
        "name": "secondary_motion", "group": "animation", "mutates": True,
        "description": "Add follow-through and drag to an animated character. Soft chains (tail, ear, hair, ponytail, braid, "
                       "strap, antenna, cape, tie, tentacle, trunk, chain: found by name, or pass bones) are simulated as "
                       "damped springs that chase the pose the body carries them to, with gravity and a swing limit, and "
                       "baked to keys (two passes on a loop so the end meets the start, then the curves repeat). "
                       "overlap=true also delays the spine, chest, neck, head and arms behind the hips (chest 1, neck 2, "
                       "head 3, arms 3 frames at 24 fps) so the body moves in order instead of as a board.",
        "args": {
            "armature": ARM,
            "bones": {"type": "array", "items": {"type": "string"}, "description": "Root bone of each soft chain. Default: found by name."},
            "stiffness": N(120.0, "Spring stiffness: higher follows tighter (a short ear 200-400), lower swings looser (a long tail 40-100).", minimum=1),
            "damping": N(12.0, "Damping: 2 x sqrt(stiffness) settles without bouncing; lower bounces more.", minimum=0),
            "gravity": N(0.3, "How much gravity pulls the chain, 0-1 (hair and straps 0.5-1, a tail held up 0-0.3).", minimum=0, maximum=2),
            "max_angle_deg": N(45.0, "Never swing further than this from the animated pose.", minimum=1, maximum=170),
            "overlap": B(False, "Also delay the spine, chest, neck, head and arms behind the hips."),
            "overlap_scale": N(1.0, "Multiply the overlap delays.", minimum=0.25, maximum=4),
            "frame_start": I(None, "First frame. Defaults to the action's range."),
            "frame_end": I(None, "Last frame. Defaults to the action's range."),
        },
        "required": [],
        "returns": "{armature, frames, loops, chains:[{root, bones, max_swing_deg}], keys, stiffness, damping, damping_ratio, overlap_delays_frames, note}",
        "example": {"armature": "Fox_Rig", "stiffness": 80, "damping": 10, "overlap": True},
    },
    {
        "name": "idle_animate", "group": "animation", "mutates": True,
        "description": "Animate a looping idle that never looks frozen: breathing in the chest and shoulders (a breath "
                       "about every 40 frames at 24 fps), a slow weight shift with the hips sliding and tilting over the "
                       "standing leg and the shoulders answering the other way, the head drifting to a point of interest "
                       "and holding there, the arms hanging and swaying a little; the chest trails the hips by 2 frames, "
                       "the arms by 3 and the head by 4 (overlap). Blink shape keys on the body's meshes are keyed at "
                       "irregular times, 2-4.5 s apart, with an occasional double blink. Makes a new action (the old one "
                       "is kept) and makes the curves repeat.",
        "args": {
            "armature": ARM,
            "seconds": N(6.0, "Loop length. Idles run 4-10 s so the repeat is hard to spot.", minimum=1, maximum=30),
            "breath_cm": N(0.6, "How far the chest rises with a breath, in cm.", minimum=0, maximum=5),
            "sway_cm": N(1.5, "How far the hips shift side to side, in cm.", minimum=0, maximum=10),
            "head_deg": N(8.0, "How far the head turns to look around.", minimum=0, maximum=40),
            "arm_sway_deg": N(2.0, "How far the hanging arms swing.", minimum=0, maximum=15),
            "blinks": B(True, "Key blink shape keys (any shape key named with 'blink')."),
            "forward": FWD,
            "start_frame": I(1, "First frame."),
            "name": {"type": "string", "description": "Action name. Default <Armature>_Idle_Breathe_01."},
            "seed": I(1, "Random seed for blink times."),
            "set_scene_range": B(True, "Set the scene's frame range to the loop."),
        },
        "required": [],
        "returns": "{armature, action, previous_action, frames, seconds, breaths, bones, blinks:[{object, shapes, seconds}], keys}",
        "example": {"armature": "Hero_Rig", "seconds": 6},
    },
    {
        "name": "combat_animate", "group": "animation", "mutates": True,
        "description": "Key a melee attack or a hit reaction with game timing. attack: a guard, an anticipation that winds "
                       "the chest and arm away from the target, the hips leading the strike by a frame, the strike (the "
                       "eyes stay on the target), hitstop (the pose freezes on contact), follow-through past the strike, "
                       "a settle with a small overshoot and the return to guard. Frame counts come from shipped data: "
                       "style=fighting uses Street Fighter 6 at 60 fps (light 4 startup, 3 active, 7 recovery; medium "
                       "6/4/11; heavy 10/5/18), style=action uses seconds (light 0.13/0.07/0.2, heavy 0.33/0.13/0.44). "
                       "hit_react: snaps to the reaction on the next frame (zero blend time, so the hit lands), bends "
                       "away from the hit direction, the head whips a frame later, then recovers with an overshoot. "
                       "Markers: Attack_Start, Impact, HitWindow_Open, HitWindow_Close, Cancel_Open, Attack_End (or "
                       "Hit_Impact, Cancel_Open, React_End). Makes a new action; the old one is kept.",
        "args": {
            "armature": ARM,
            "kind": S("attack", "attack or hit_react.", enum=["attack", "hit_react"]),
            "weight": S("medium", "light, medium or heavy: longer wind-up, bigger motion, longer hitstop and recovery.", enum=["light", "medium", "heavy"]),
            "style": S("action", "fighting: Street Fighter 6 frame data at 60 fps, scaled to the scene rate. action: action-game seconds.",
                       enum=["action", "fighting"]),
            "hand": S("right", "The striking hand.", enum=["right", "left"]),
            "direction": S("front", "hit_react: where the hit came from.", enum=["front", "back", "left", "right"]),
            "hitstop_frames": I(None, "Frames the pose freezes on impact. Default light 2, medium 4, heavy 6 at 60 fps (scaled to the scene rate)."),
            "forward": FWD,
            "start_frame": I(1, "First frame."),
            "name": {"type": "string", "description": "Action name. Default <Armature>_Combat_Attack_<Weight>_01."},
            "set_scene_range": B(True, "Set the scene's frame range to the clip."),
        },
        "required": [],
        "returns": "{armature, action, previous_action, kind, weight, frames, fps, timing:{startup, active, hitstop, recovery, total, seconds}, "
                   "markers:[{name, frame, seconds}], keys}",
        "example": {"armature": "Hero_Rig", "kind": "attack", "weight": "heavy"},
    },
    {
        "name": "create_vr_avatar", "group": "rigging", "mutates": True,
        "description": "Build a VR body driven by three tracked points (headset and two controllers) that has nothing to "
                       "get wrong: a head, two hands and arms, cut off at the waist with no legs (nothing to slide or "
                       "pop). The body hangs under the head and turns with the head's yaw only, so the horizon never "
                       "tilts. Each hand copies its controller, clamped to the arm's reach from the shoulder; each arm is "
                       "a capsule that stretches from shoulder to hand every frame (arm scale = distance / rest length). "
                       "style=primate adds a muzzle, a brow ridge and ears for an ape-like look. Adds a hidden body "
                       "collider. demo=true keys the hands pushing the ground in turn. Original design: drive the "
                       "<name>_VR_Head and <name>_VR_Hand.L/.R empties from your engine's tracking.",
        "args": {
            "name": {"type": "string", "default": "Avatar", "description": "Name prefix for the avatar's objects."},
            "height": N(1.75, "The player's real height in meters: the eye height is set from it (about 93.6%).", minimum=0.8, maximum=2.5),
            "arm_length": N(None, "Shoulder to palm reach in meters. Default 0.45 x height (long, ape-like arms)."),
            "arm_thickness": N(1.0, "Multiply the arm radius.", minimum=0.3, maximum=3),
            "arm_style": S("volume", "volume: the arm thins as it stretches. rubber: keeps its thickness.", enum=["volume", "rubber"]),
            "style": S("primate", "primate: muzzle, brow ridge, ears. simple: a round head.", enum=["primate", "simple"]),
            "torso": B(True, "Add an upper torso cut at the waist."),
            "color": V3("Body colour, sRGB 0-1.", [0.24, 0.2, 0.18]),
            "face_color": V3("Eye colour, sRGB 0-1.", [0.05, 0.05, 0.05]),
            "demo": B(False, "Key a looping push with the hands so the rig can be seen working."),
            "demo_frames": I(48, "Length of the demo loop.", minimum=8, maximum=480),
        },
        "required": [],
        "returns": "{name, collection, height, eye_height, arm_length, max_reach_from_head, tracked:{head, left_hand, right_hand}, body, "
                   "arms:{l|r:{shoulder, hand_follow, hand, arm, tracked}}, collider, triangles, demo, how_it_works}",
        "example": {"name": "Ape", "height": 1.7, "demo": True},
    },
    {
        "name": "vr_check", "group": "analysis", "mutates": False,
        "description": "Review a VR body against the comfort and embodiment rules, across the scene's frame range: the "
                       "body tilting with the head (it must follow yaw only: a tilting horizon makes players sick), hands "
                       "that miss their controllers within reach (over 1 cm), no reach clamp on the hands, arms passing "
                       "through the torso, legs on a three-point body (they slide; drop them or solve them with planted "
                       "feet), eye height against the player's real height (5 cm is noticeable), triangle count against a "
                       "standalone headset budget, a preview rate under 72 fps, and a camera animated on its own.",
        "args": {
            "head": {"type": "string", "description": "The object the headset drives. Default: found by name (VR_Head, HMD)."},
            "left_hand": {"type": "string", "description": "The object the left controller drives. Default: found by name."},
            "right_hand": {"type": "string", "description": "The object the right controller drives. Default: found by name."},
            "player_height": N(None, "The player's real height in meters, to check the eye height."),
            "max_tris": I(10000, "Triangle budget for one avatar.", minimum=100),
        },
        "required": [],
        "returns": "{head, hands, frames_checked, body_tilt_deg, hand_error_mm, frames_at_full_reach, fps, eye_height, triangles, materials, " + ISSUES + "}",
        "example": {"player_height": 1.75},
    },
    {
        "name": "skeleton_check", "group": "analysis", "mutates": False,
        "description": "Is the skeleton built the way game rigs are? Deforming bone count against the platform (mobile "
                       "20-30, VR 20-40, desktop 50-70, console up to 90, hero 100+), one root bone on the floor at the "
                       "origin with the hips under it, unapplied armature scale, bones whose length axis does not point at "
                       "their child, left bones with no right partner or with a roll that does not mirror, no twist bones "
                       "on the arms and thighs (the candy-wrapper wrist), too many finger bones for mobile or VR, names "
                       "with spaces or .001 duplicates, control bones with no CTL_/IK_/MCH_ prefix, and arms bound against "
                       "the body instead of a T or A pose. Returns an LOD ladder (bones and influences per LOD) and the "
                       "axis conventions of each engine.",
        "args": {
            "armature": ARM,
            "platform": S("desktop", "Target: sets the bone budget.", enum=["mobile", "vr", "desktop", "console", "hero"]),
        },
        "required": [],
        "returns": "{armature, bones, deform_bones, platform, budget, roots, root_at, twist_bones, finger_bones, control_bones, "
                   "arm_rest_deg_below_horizontal, lod_ladder, axes, " + ISSUES + "}",
        "example": {"armature": "Hero_Rig", "platform": "mobile"},
    },
]


def _tool(tools, name):
    return next(t for t in tools if t["name"] == name)


def patch(tools):
    wc = _tool(tools, "walk_cycle")
    wc["args"]["torso"] = N(1.0, "How much the body above the legs moves, 0-2 (0 turns it off): the pelvis turns 5 degrees with the "
                                 "forward leg, drops 4 degrees on the swinging side and shifts over the standing foot; the chest turns "
                                 "and tilts against it 1.5 frames later; the neck and head steady the gaze and nod 3 frames later.",
                            minimum=0, maximum=2)
    if "upper body moves" not in wc["description"]:
        wc["description"] += (" The upper body moves too (torso): the pelvis turns, tilts and shifts, the chest counters it a "
                              "frame later and the head steadies after that, so the body overlaps instead of moving as a board.")
    g = _tool(tools, "guide")["args"]["topic"]
    for t in ("animation_craft", "game_animation", "vr_bodies"):
        if t not in g["enum"]:
            g["enum"].append(t)
