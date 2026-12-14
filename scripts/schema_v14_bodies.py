"""0.14.0 tool definitions (bodies: how good human and animal models are made). Imported by schema_v7.py."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schema_v7 import S, N, I, B, V3  # noqa: E402,F401

NAMES = {"$ref": "names", "description": "Objects that make up the body. Defaults to every visible mesh."}
ISSUES = "issues:[{severity, problem, objects, fix, why}], score, passed"

STYLE = {"type": "string", "enum": ["realistic", "heroic", "stylized", "chibi"], "default": "realistic",
         "description": "realistic: about 7.5 heads, adult measurements; heroic: 8-8.5 heads; stylized and chibi: only the "
                        "measurements a style keeps (legs and contact) are judged."}

TOOLS = [
    {
        "name": "figure_check", "group": "analysis", "mutates": False,
        "description": "Measure a human figure against the head-unit landmark rail, the way anatomy teachers check a "
                       "figure: head count, the half-height line against the crotch (short legs are the commonest "
                       "error), the knee joint at about 28% of the height, the elbow level with the navel when the "
                       "arms hang, hand length about 11% of the height, upper arm equal to elbow-to-knuckles, arm span "
                       "about the height, life-size eyes (24 mm) and spacing (50-75 mm), the eye line at half the head, "
                       "and an adult height. Reads the joints from the rig when the body is skinned (in the rest pose), "
                       "else from the mesh. image=true draws front and side silhouettes with the rail across them.",
        "args": {
            "objects": NAMES, "style": STYLE,
            "sex": {"type": "string", "enum": ["any", "male", "female"], "default": "any",
                    "description": "Shoulder width differs: about 2 heads for men, 1 2/3 for women."},
            "image": B(False, "Write the rail image (front and side, head units, canon lines, measured landmarks)."),
            "filepath": S(None, "PNG path for the image. Default: figure_rail.png in the output folder."),
        },
        "required": [],
        "returns": "{height, height_cm, unreal_units, unity_units, head_height, heads_tall, rail:{crown, chin, nipples, navel, crotch, ...}, landmarks:{crotch, knee, elbow, ankle}, crotch_share, knee_share, hand_share_of_height, upper_arm, forearm, arm_span, eyeball_mm, ipd_mm, image, %s}" % ISSUES,
        "example": {"objects": ["Person"], "image": True},
    },
    {
        "name": "species_check", "group": "analysis", "mutates": False,
        "description": "Audit a four-legged animal against its species, the way an animal sculptor reviews one: feet "
                       "that float, foot posture (a dog or horse stands on its toes with the hock high; a bear lays the "
                       "whole sole down), hind legs that bend like a human knee, front legs that do not drop straight, "
                       "shoulder height against the species (a wolf 0.6-0.9 m, a cat 0.2-0.28 m, a horse 0.5-1.9 m...), "
                       "trunk or body length over height where it is documented, a thin tail root, a dead straight "
                       "back, a wide shallow chest. On a rig it also checks the shoulder blades, spine and tail bones, a "
                       "root on the floor and elbow back, stifle forward, hock back. The species is read from the "
                       "argument, the kit's tag or the names.",
        "args": {
            "objects": NAMES,
            "species": {"type": "string", "enum": ["dog", "wolf", "fox", "cat", "lion", "bear", "horse", "cow", "deer"],
                        "description": "Which animal. Default: read from create_creature's tag or the object names."},
            "style": {"type": "string", "enum": ["realistic", "stylized"], "default": "realistic",
                      "description": "stylized: sizes and ratios are not judged; posture, joints and contact still are."},
            "ground_z": N(None, "Height of the ground, to judge floating or sinking. Default: not judged."),
        },
        "required": [],
        "returns": "{species, posture_expected, shoulder_height, shoulder_range, belly_height, legs:[{leg, lowest_above_floor, footprint_length}], hock_height_share, trunk_over_shoulder_height, nose_rump_over_shoulder_height, tail_root_share, topline_shape, chest_width_over_depth, bones, spine_bones, tail_bones, %s}" % ISSUES,
        "example": {"objects": ["Wolf"], "species": "wolf"},
    },
    {
        "name": "pose_test", "group": "rigging", "mutates": False,
        "description": "Bend a skinned body to the extreme poses reviewers use and measure what breaks, then put it "
                       "back. People: elbow 120 degrees, arm raised 150, crouch, forearm twist 90, head turn, spine bend. "
                       "Four-legged animals: front and hind leg lifts, the gallop curve of the back, head turn, jaw open, "
                       "tail swing. For each pose: skin that passes through itself, faces that collapse, volume lost at "
                       "the joint, the candy-wrapper collapse of a twisted limb (it needs twist bones), and stretched "
                       "edges. image=true renders the poses on one sheet.",
        "args": {
            "objects": NAMES,
            "poses": {"type": "array", "items": {"type": "string"},
                      "description": "Poses to test. Default: all for the rig type. People: elbow_bend, arm_raise, "
                                     "knee_crouch, forearm_twist, head_turn, spine_bend. Animals: front_leg_lift, "
                                     "hind_leg_lift, gallop_curve, head_turn, jaw_open, tail_swing."},
            "strength": N(1.0, "Scale every angle (0.5 tests halfway, as face and body shapes should be).", minimum=0.1, maximum=1.5),
            "image": B(False, "Render the posed body for each pose on one sheet."),
            "filepath": S(None, "PNG path for the sheet. Default: pose_test.png in the output folder."),
        },
        "required": [],
        "returns": "{object, armature, rig, poses:[{pose, bones, faces, collapsed_share, max_stretch, min_squash, volume_kept, self_intersecting_share, twist_ring_kept}], worst, image, %s}" % ISSUES,
        "example": {"objects": ["Person"], "image": True},
    },
    {
        "name": "gait_check", "group": "animation", "mutates": False,
        "description": "Read a walk or run off the animation: when each foot is planted (duty factor), the order the "
                       "feet strike and the number of beats, named as a lateral-sequence walk, a trot (diagonal pairs), "
                       "a pace, a gallop or a biped step. Flags planted feet that skate (moving rigs) or move back at "
                       "different speeds (in-place cycles), a walk with fewer than two feet down, a body that never "
                       "rises and falls, a foot that never lands or sinks, and a pop where the loop restarts.",
        "args": {
            "armature": S(None, "The rig (armature object)."),
            "feet": {"type": "array", "items": {"type": "string"},
                     "description": "Foot bones (the end that meets the ground). Default: found by name (foot.L/R, "
                                    "front_paw/hind_paw .L/.R)."},
            "frame_start": I(None, "First frame. Default: the scene range inside the action."),
            "frame_end": I(None, "Last frame."),
            "expect": {"type": "string", "enum": ["walk", "trot"], "description": "Gait the animal should be doing."},
            "ground_z": N(None, "Ground height. Default: the lowest a foot gets."),
            "contact_tolerance": N(0.03, "A foot counts as planted within this share of the leg length above the ground.", minimum=0.001, maximum=0.2),
        },
        "required": ["armature"],
        "returns": "{armature, frames, gait, beats, feet:[{foot, bone, duty_factor, strike_phase, stance_speed, slide_in_contact}], in_place, root_travel, min_feet_down, max_feet_down, body_bob, loop_seam, %s}" % ISSUES,
        "example": {"armature": "Wolf_Rig", "expect": "walk"},
    },
    {
        "name": "face_shapes_check", "group": "rigging", "mutates": False,
        "description": "Check facial blend shapes (shape keys) against Apple's 52 ARKit shapes that face capture and "
                       "engines drive by name: which are present by group (brow 5, cheek 3, eye 14, jaw 4, mouth 23, "
                       "nose 2, tongue 1), shapes under another spelling, shapes whose Left moves the face's right "
                       "(left and right are the face's own sides), shapes that move nothing or move vertices too far, "
                       "and left/right pairs of unequal strength.",
        "args": {
            "objects": NAMES,
            "standard": {"type": "string", "enum": ["arkit", "none"], "default": "arkit",
                         "description": "arkit: report the 52-shape coverage. none: only names, sides and strength."},
            "facing": {"type": "string", "enum": ["-Y", "+Y"], "default": "-Y",
                       "description": "Which way the face looks (ModelForge kits look down -Y, so their left is +X)."},
            "target": {"type": "string", "enum": ["animation", "capture"], "default": "animation",
                       "description": "capture: missing ARKit shapes are a medium finding."},
        },
        "required": [],
        "returns": "{objects, shapes:[{object, shape, arkit, rename_to, max_move, moves_side, face_side, side_flipped, empty}], arkit_found, coverage, missing, %s}" % ISSUES,
        "example": {"objects": ["Head"]},
    },
]


def _tool(tools, name):
    return next(t for t in tools if t["name"] == name)


def patch(tools):
    c = _tool(tools, "create_creature")
    ca = c["args"]
    ca["size"].pop("default", None)
    ca["size"]["description"] = ("Body length (nose to rump, tail extra) in meters. Default: life size for the species "
                                 "(fox 0.65, wolf 1.15, dog 0.85, cat 0.46, bear 1.9) and 0.12 for the toad.")
    ca["rig"] = {"type": "boolean", "default": False,
                 "description": "Quadruped only: add a 34-bone game rig (root on the floor, scapulae that slide, spine, "
                                "chest, neck, head, a jaw hinged under the eye, ears, a 5-bone tail, and legs that bend the "
                                "real way: elbow back, stifle forward, hock back), skinned with 4 clean influences. Fur "
                                "follows the skin."}
    ca["walk"] = {"type": "boolean", "default": False,
                  "description": "With rig=true: key a looping in-place gait (see gait)."}
    ca["gait"] = {"type": "string", "enum": ["walk", "trot"], "default": "walk",
                  "description": "walk: 4 beats, left hind, left fore, right hind, right fore, 2-3 feet always down. "
                                 "trot: 2 beats, diagonal pairs together."}
    ca["walk_frames"] = {"type": "integer", "default": 32, "minimum": 8, "maximum": 240,
                         "description": "Frames in one gait cycle."}
    c["description"] += (" With rig=true the animal gets a game rig and, with walk=true, a walk or trot with the "
                         "species' footfall order.")
    c["returns"] = c["returns"].replace(", note}", ", shoulder_height, armature, bones, gait, fur_follows_skin (with rig), note}")
    w = _tool(tools, "walk_cycle")
    w["args"]["stride_deg"]["default"] = 22
    w["args"]["stride_deg"]["description"] = ("How far each thigh swings forward and back. 22 gives a normal step (about 0.7 of the leg "
                                              "length) and a body that rises and falls about 5 cm; 30 is a long stride.")
    w["args"]["bounce"]["description"] = "Extra hip drop on the down pose as a fraction of leg length (with plant_feet the feet decide the height)."
    w["args"]["plant_feet"] = {"type": "boolean", "default": True,
                               "description": "Key the hips height on every frame so the lowest foot stands on the ground: no floating or "
                                              "sinking feet, and the body rises and falls as the legs pass."}
    w["description"] += " The hips are keyed every frame so the lowest foot stays on the ground (plant_feet)."
    w["returns"] = w["returns"].replace("keyed_bones}", "keyed_bones, feet_planted}") if "keyed_bones}" in w["returns"] else w["returns"]
    g = _tool(tools, "guide")["args"]["topic"]
    for t in ("human_anatomy", "animals", "rigging_bodies"):
        if t not in g["enum"]:
            g["enum"].append(t)
