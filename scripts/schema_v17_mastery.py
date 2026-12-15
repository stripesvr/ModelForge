"""0.17.0 tool definitions (Blender mastery: file and render checks, platform budgets, round trips, modifier stacks,
bakes, LOD sets, simulations, rig logic, clips, joints, garment fit, mechanisms, modular kits, levels, toon, camera rigs).
Imported by schema_v7.py."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schema_v7 import S, N, I, B, V3  # noqa: E402,F401

NAMES = {"$ref": "names", "description": "Objects to include. Defaults to every visible mesh."}
ISSUES = "issues:[{severity, problem, objects, fix, why}], score, passed"
ARM = {"type": "string", "description": "Armature object (or a mesh it deforms). Defaults to the only armature in the scene."}
TARGET = S("game", "Where the work goes: game (an engine), film (rendered frames) or web.", enum=["game", "film", "web"])

TOOLS = [
    {
        "name": "file_check", "group": "analysis", "mutates": False,
        "description": "The audit a lead runs on a .blend before it goes to a render farm, a client or an archive: images and "
                       "fonts that are missing, absolute or never saved, packed weight, Image Texture nodes with no image, "
                       "linked libraries that are missing, orphan data, actions with no user or fake user (deleted on save), "
                       "text blocks that run on load, drivers that need Python (they stop with auto-run off) or are invalid, "
                       "simulation caches that are not baked or end before the scene does, fluid caches at absolute paths, and "
                       "settings that travel with the file: resolution below 100%, Simplify capping renders, an exposure left "
                       "from a test, a compositor with no Render Layers (renders black), no camera, output to /tmp, identical "
                       "meshes stored as separate copies.",
        "args": {
            "target": S("share", "share (another artist), farm (a render farm: unbaked caches and absolute paths become serious) "
                                 "or archive.", enum=["share", "farm", "archive"]),
        },
        "required": [],
        "returns": "{file, saved, blender, images:{total, packed, packed_mb, missing, absolute, generated_unsaved}, fonts_not_packed, "
                   "libraries, orphans, scripts_run_on_load, drivers:{total, need_python, invalid}, caches, settings, duplicated_meshes, " + ISSUES + "}",
        "example": {"target": "farm"},
    },
    {
        "name": "render_plan", "group": "analysis", "mutates": False,
        "description": "Read the render settings for waste and risk before a long render, from the handbook's 'why a frame takes "
                       "40 minutes' list: adaptive sampling off, samples far past what the denoiser needs (final 512, animation "
                       "128, preview 64; noise threshold 0.01 / 0.02 / 0.05), bounces beyond the scene type (exterior 4/2/2/4, "
                       "interior 8/4/3/8, studio 6/2/4/4, glass 16/4/8/16 total/diffuse/glossy/transmission), glass with too few "
                       "transmission bounces, Clamp Indirect off or crushing bounce light, caustics with no glass, denoising "
                       "twice, an Eevee scene lit only by glowing meshes, subdivision that multiplies the render mesh (x4 per "
                       "level), hair strand count, fog density, shadow-casting lights, an animation rendered straight to a movie "
                       "file, passes that a PNG throws away, Persistent Data off, the camera clip end short of the scene. With "
                       "estimate, renders one small test frame and scales it to hours and disk for the whole range.",
        "args": {
            "purpose": S("auto", "final (stills), animation, preview, or auto (animation when objects are keyed and the range is longer than one frame).",
                         enum=["auto", "final", "animation", "preview"]),
            "scene_type": S("auto", "Sets the recommended bounces. auto: glass when 3+ transmissive materials, exterior with a sun, "
                                    "interior when the camera is boxed in, else studio.", enum=["auto", "exterior", "interior", "studio", "glass"]),
            "estimate": B(False, "Render one test frame at 25% (or less) and scale it up: test time x pixel ratio x frames x 1.2. "
                                 "Rough: scene sync and shader compile do not scale with pixels."),
        },
        "required": [],
        "returns": "{engine, purpose, scene_type, frames, resolution, cycles|eevee, recommended, render_faces, heaviest:[{object, faces}], "
                   "hair_strands, volume_density, shadow_lights, output, camera_clip, estimate:{seconds_per_frame, hours_total, disk_gb_half_float_exr}, " + ISSUES + "}",
        "example": {"purpose": "animation", "estimate": True},
    },
    {
        "name": "scene_budget", "group": "analysis", "mutates": False,
        "description": "What a game engine pays per frame for this scene, against the handbook's platform tables: triangles, draw "
                       "calls (one per material per object or instance, no batching), texture memory (compressed, about 1 byte "
                       "per pixel with mips), materials, shadow-casting lights, skinned meshes and alpha-blended materials. "
                       "Budgets: mobile_low 150k triangles / 120 calls / 250 MB, mobile 350k / 250 / 500 MB, mobile_high 800k / "
                       "400 / 900 MB, vr_standalone 200k / 200 / 300 MB and one shadow light, pc_vr 1.5M / 1,000, pc and console "
                       "900k / 900. Counts only what the camera sees when in_view is on.",
        "args": {
            "platform": S("pc", "Target platform.", enum=["mobile_low", "mobile", "mobile_high", "vr_standalone", "pc_vr", "pc", "console"]),
            "in_view": B(True, "Count only objects inside the active camera's view (off: everything visible)."),
            "max_triangles": I(None, "Override the triangle budget."),
        },
        "required": [],
        "returns": "{platform, camera, triangles, draw_calls_est, materials, unique_meshes, instances, texture_mb_compressed, texture_mb_uncompressed, "
                   "shadow_lights, skinned_meshes, blended_materials, budget, heaviest, largest_textures, method, " + ISSUES + "}",
        "example": {"platform": "vr_standalone"},
    },
    {
        "name": "roundtrip_check", "group": "analysis", "mutates": False,
        "description": "Prove the export works: export the objects (glb, fbx or obj) to a temporary file, import it into a scratch "
                       "scene and compare with the originals: size (a 1.8 m object must measure 1.8 m) and axes, triangles, "
                       "material slots, UV maps, shape key names and order (engines address morphs by index), bone count and "
                       "extra leaf bones, objects that came back renamed, clips that came back as Action.001 or not at all. "
                       "The scratch scene and everything imported are deleted afterwards; the scene is unchanged.",
        "args": {
            "objects": NAMES,
            "format": S("glb", "Export format to test.", enum=["glb", "fbx", "obj"]),
            "apply_modifiers": B(True, "Export with modifiers applied (as export_model does)."),
        },
        "required": [],
        "returns": "{format, size_bytes, objects_out, objects_back, dimensions_before, dimensions_after, scale_ratio, "
                   "objects:[{object, found, triangles, materials, uv_layers, shape_keys, bones}], actions_before, actions_back, " + ISSUES + "}",
        "example": {"objects": ["Crate"], "format": "fbx"},
    },
    {
        "name": "modifier_audit", "group": "analysis", "mutates": False,
        "description": "Read every modifier stack for settings that cost or break: subdivision render levels and what they "
                       "multiply (x4 per level), Subdivision before the Armature deform, a Mirror with geometry on the mirrored "
                       "side, clipping off or a large merge distance, Mirror still live on a skinned or shape-keyed game mesh, "
                       "bevels wider than 40% of the thinnest side, two identical bevels, Weighted Normal at 100 over tiny "
                       "bevels, Shrinkwrap offsets that z-fight (under 2 mm), Displace on a sparse mesh, Curve and bend deforms "
                       "with too few loops to bend (10+ and 6+), Screw under 24 steps, Wireframe on dense meshes, unparented "
                       "lattices, Solidify before Cloth, and Boolean cutters that are open, inside out, coplanar with the base "
                       "(the Fast solver fails on that), visible in renders or heavy. Also flags modifiers that differ between "
                       "viewport and render.",
        "args": {
            "objects": NAMES,
            "target": S("render", "render or game (game also flags live Subdivision, Decimate and Mirror that must be applied).", enum=["render", "game"]),
        },
        "required": [],
        "returns": "{objects:[{object, stack, base_faces, render_faces_est}], " + ISSUES + "}",
        "example": {"objects": ["Hull"], "target": "game"},
    },
    {
        "name": "bake_check", "group": "analysis", "mutates": False,
        "description": "Before a high-to-low bake, measure how far the high mesh sits from the low one: rays from every low-poly "
                       "vertex along and against its normal, giving the gap at the median, 95th and 99th percentile, the share "
                       "of vertices whose rays find nothing (they bake flat or white) and the cage extrusion and max ray "
                       "distance that catch 95% and 99% of the detail. Flags unapplied scale, a missing UV map, big gaps that "
                       "need the low mesh reshaped, and a cage beyond texture_bake's default 0.05 m.",
        "args": {
            "low": {"type": "string", "description": "Low-poly mesh that receives the bake."},
            "high": {"$ref": "names", "description": "High-poly mesh(es) that carry the detail."},
        },
        "required": ["low", "high"],
        "returns": "{low, high, sampled_vertices, gap_mm:{median, p95, p99, max}, high_outside_share, high_inside_share, no_hit_share, "
                   "recommended:{cage_extrusion, max_ray_distance, margin_px, samples_normal, samples_ao}, triangles, " + ISSUES + "}",
        "example": {"low": "Gun_Low", "high": ["Gun_High"]},
    },
    {
        "name": "lod_check", "group": "analysis", "mutates": False,
        "description": "Verify an LOD chain and its collision made anywhere (named Name_LOD0, Name_LOD1 ... and UCX_Name_01): each "
                       "level cuts 40-60% of the triangles of the one before (little saving or a big drop pops), the same "
                       "origin, the same bounds, the same material slots in the same order (one merged material allowed from "
                       "LOD2), the same UV maps (never re-unwrap an LOD), no deep chains on props around 20 cm, and for VR "
                       "props the 2 m rule. Collision hulls must be convex, under 255 triangles each, no more than 32, and "
                       "inset rather than sticking out more than 3 cm past the render mesh.",
        "args": {
            "objects": {"$ref": "names", "description": "Assets to check (any level's name or the base name). Defaults to every LOD chain in the scene."},
            "platform": S("pc", "pc, console, mobile or vr (vr adds the close-range rule).", enum=["pc", "console", "mobile", "vr"]),
        },
        "required": [],
        "returns": "{assets:[{asset, levels:[{name, triangles}], collision}], " + ISSUES + "}",
        "example": {"objects": ["Crate"]},
    },
    {
        "name": "simulation_check", "group": "physics", "mutates": False,
        "description": "Read the scene's simulations for the settings that make them explode, jitter or tunnel: rigid bodies "
                       "that overlap at the start frame, Mesh collision shapes on moving bodies, small bodies with the default "
                       "0.04 m margin, the default 1 kg on large objects, stacks with fewer than 20 solver iterations, animated "
                       "passive bodies not marked Animated, few substeps for small fast objects; cloth with quality under 5, "
                       "no collider in the scene, collision distance outside 2-30 mm, edges too long to fold (2-4 cm for a cape, "
                       "10 cm for a flag), an empty pin group, no pre-roll; fluid domains under resolution 64, flows within 2 "
                       "cells of the wall, oversized domains, gas with no volume material; hair dynamics with no collision on "
                       "the head.",
        "args": {},
        "required": [],
        "returns": "{rigid_body:{substeps_per_frame, solver_iterations, active, passive}, cloth:[...], fluid:[...], " + ISSUES + "}",
        "example": {},
    },
    {
        "name": "rig_logic_check", "group": "animation", "mutates": False,
        "description": "Audit a rig's constraints and drivers: invalid constraints and ones with no target, IK with chain length 0 "
                       "(the spine follows the hand) or 1 on a limb, IK chains with no pole, Child Of with no inverse (the bone "
                       "jumps), Limit constraints above a constraint that overrides them, tracks before Copy Location, two "
                       "full-strength copies on one bone, Euler limits past 180 degrees, controls that deform, drivers that are "
                       "invalid, have empty variables or need Python (they stop when auto-run is off), correctives reading world "
                       "space or not zero at rest, dependency cycles, and for game targets live constraints on deform bones and "
                       "drivers an engine will not run.",
        "args": {"armature": ARM, "target": TARGET},
        "required": [],
        "returns": "{armature, constraints, drivers, live_constraints_on_deform, meshes, " + ISSUES + "}",
        "example": {"armature": "Hero_Rig", "target": "game"},
    },
    {
        "name": "action_check", "group": "animation", "mutates": False,
        "description": "Audit the clips and the NLA as data: channels for bones that no longer exist (a renamed bone stops moving), "
                       "keys between whole frames, F-curve modifiers that must be baked for an engine, quaternion keys that flip "
                       "sign (the bone spins the long way), actions with no user and no fake user, game clip lengths against the "
                       "handbook's set (at 30 fps idle 90-150, walk 30-36, run 20-24, attack 20-40, hit 12-20, death 45-70), "
                       "one-shots that start or end far from the idle pose, muted tracks, strips outside the range, strips that "
                       "cut into each other with no blend, Hold extrapolation on later strips, Replace tracks fighting at full "
                       "influence, and a frame rate unusual for the target.",
        "args": {
            "objects": {"$ref": "names", "description": "Animated objects. Defaults to every object with an action or NLA tracks."},
            "target": TARGET,
        },
        "required": [],
        "returns": "{fps, actions:[{action, curves, frames, length, seconds, fake_user, users, dead_bones, expected_frames, start_end_vs_idle_deg}], nla, " + ISSUES + "}",
        "example": {"objects": ["Hero_Rig"], "target": "game"},
    },
    {
        "name": "joint_check", "group": "analysis", "mutates": False,
        "description": "Count the edge loops around every skinned joint and read where the weights hand over, the deformation rules "
                       "of the topology and weight-painting chapters: at least 3 loops at a bend (2 either side for games, more "
                       "for film), not a crowd of 10 (a slinky), the 50/50 weight point at the joint centre, a blend over 2-4 "
                       "loops either side (not a jump between two loops, not a rubber band over ten), and poles kept out of the "
                       "armpit, groin and back of the knee. Loops are found as rings of edges running around the limb.",
        "args": {
            "object": {"type": "string", "description": "Skinned mesh (with an Armature modifier)."},
            "target": TARGET,
        },
        "required": ["object"],
        "returns": "{object, armature, joints:[{joint, kind, limb_radius_cm, window_cm, loops_near_joint, loops_counted, weight_crossover_cm, "
                   "transition_rings, poles_near_joint}], " + ISSUES + "}",
        "example": {"object": "Body", "target": "game"},
    },
    {
        "name": "fit_check", "group": "analysis", "mutates": False,
        "description": "Measure garments, armour or accessories over a body in the current pose: signed distance from every "
                       "garment vertex to the body (negative is inside), the share that pokes through, sits closer than the "
                       "poke-through line (2 mm for cloth) or floats off (more than 3 cm for cloth, 9 cm for armour), "
                       "Solidify thickness (fabric 3-8 mm, leather 1.5-3, over 1 cm reads as a life vest; plates 1-3 mm) and "
                       "the clearance between layers (3-5 mm). Pose the rig in its extreme poses (pose_test) and check again.",
        "args": {
            "objects": {"$ref": "names", "description": "Garments or armour pieces, inner layer first."},
            "body": {"type": "string", "description": "The body mesh they sit on."},
            "kind": S("auto", "cloth, armour or accessory; auto guesses from the names.", enum=["auto", "cloth", "armour", "accessory"]),
        },
        "required": ["objects", "body"],
        "returns": "{body, items:[{object, kind, sampled, gap_mm:{p5, median, p95}, inside_share, too_close_share, floating_share, solidify_mm}], method, " + ISSUES + "}",
        "example": {"objects": ["Shirt", "Jacket"], "body": "Body"},
    },
    {
        "name": "mechanism_add", "group": "animation", "mutates": True,
        "description": "Wire a mechanical part so it moves by itself, with drivers that need no Python and limits on the parts: "
                       "wheel (spins from how far the driver object travels: angle = distance / radius, checked by moving it "
                       "1 m and measuring the arc, so wheels never skate), hinge (puts the pivot on a chosen edge and limits "
                       "rotation to one axis, door 0-110 degrees by default), piston (rod and cylinder each aim at the other "
                       "with Damped Track), gear (turns opposite to the driving gear at teeth_driver / teeth_this).",
        "args": {
            "kind": S("wheel", "What to build.", enum=["wheel", "hinge", "piston", "gear"]),
            "object": {"type": "string", "description": "The part that moves (wheel, door, rod, driven gear)."},
            "driver": {"type": "string", "description": "wheel: the body whose travel turns it; piston: the cylinder; gear: the driving gear."},
            "forward": S("Y", "wheel: the body's forward axis (prefix - for negative).", enum=["X", "Y", "Z", "-X", "-Y", "-Z"]),
            "radius": N(None, "wheel: rolling radius in metres. Defaults to half the wheel's diameter."),
            "axis": S("Z", "hinge or gear: rotation axis.", enum=["X", "Y", "Z"]),
            "limits": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2,
                       "description": "hinge: [min, max] degrees. Default [0, 110] (door); a boot 0-90, a bonnet 0-45."},
            "hinge_side": S("-X", "hinge: the bounding-box side the hinge sits on (origin keeps the current origin).",
                            enum=["origin", "-X", "+X", "-Y", "+Y", "-Z", "+Z"]),
            "track_axis": S("TRACK_Y", "piston: the axis of each part that points along the piston.",
                            enum=["TRACK_X", "TRACK_Y", "TRACK_Z", "TRACK_NEGATIVE_X", "TRACK_NEGATIVE_Y", "TRACK_NEGATIVE_Z"]),
            "ratio": N(None, "gear: teeth on the driving gear / teeth on this gear. Default 1."),
        },
        "required": ["kind", "object"],
        "returns": "{kind, object, axis, radius, expression, test_move_m, test_arc_m, skate_percent, limits_deg, pivot, drivers, runs_without_python}",
        "example": {"kind": "wheel", "object": "Wheel_FL", "driver": "Car_Body", "forward": "-Y"},
    },
    {
        "name": "create_wall_kit", "group": "modeling", "mutates": True,
        "description": "Build a modular architecture kit on a grid: a wall, a half wall, a wall with a door, a wall with a window, "
                       "a corner post, a floor tile, stairs and a pillar. Each piece is a closed solid with real thickness and "
                       "reveals, its origin on the floor corner, length along +X, sized to the grid, UVs at one texel density, "
                       "one shared material and an optional bevel with weighted normals. Styles from the handbook: interior "
                       "(1 m grid, 3 m walls, 0.15 m thick), exterior (2 m, 4 m, 0.30 m), scifi (2 m, 3 m, 0.25 m); door 1.0 x "
                       "2.1 m, window 1.2 x 1.2 m with a 0.9 m sill, stairs 0.18 m rise and about 0.28 m tread.",
        "args": {
            "name": S("Kit", "Prefix for the pieces and collection."),
            "style": S("interior", "Grid, wall height and thickness preset.", enum=["interior", "exterior", "scifi"]),
            "module": N(None, "Override the grid module (m)."),
            "height": N(None, "Override the wall height (m)."),
            "thickness": N(None, "Override the wall thickness (m)."),
            "door": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2, "default": [1.0, 2.1],
                     "description": "Door opening [width, height] in m (0.9 is the least a player capsule gets through)."},
            "window": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3, "default": [1.2, 1.2, 0.9],
                       "description": "Window opening [width, height, sill height] in m."},
            "stair_rise": N(0.18, "Stair riser height (m), 0.17-0.19.", minimum=0.1, maximum=0.25),
            "stair_tread": N(0.28, "Stair tread depth (m), 0.28-0.30; adjusted so the run lands on the grid.", minimum=0.2, maximum=0.4),
            "texel_density": N(512, "Pixels per metre for the UVs.", minimum=32, maximum=4096),
            "texture_size": I(1024, "Texture size the density refers to.", minimum=128, maximum=8192),
            "bevel": N(0.01, "Bevel width on every piece (one width across the kit); 0 for none.", minimum=0, maximum=0.05),
        },
        "required": [],
        "returns": "{collection, style, module, piece_width, height, thickness, door, window, stairs, texel_density_px_per_m, material, pieces:[{object, size, triangles}], note}",
        "example": {"name": "Bunker", "style": "scifi"},
    },
    {
        "name": "kit_check", "group": "analysis", "mutates": False,
        "description": "Audit modular kit pieces against the modular rules: every size of 0.6 m or more a multiple of the snap grid "
                       "(1.98 m is not 2 m), the origin on a floor corner, rotations in 90-degree steps, scale applied, pieces "
                       "placed on the snap grid, one wall thickness across the kit and none under 0.1 m (5 cm reads as "
                       "cardboard), no single-plane walls, wall pieces under 2,000 triangles, one texel density (spread over "
                       "1.15x is visible at the seams), the whole kit under 10,000 triangles and 1-2 materials.",
        "args": {
            "objects": {"$ref": "names", "description": "Kit pieces. Defaults to every visible mesh."},
            "grid": N(None, "Kit module (m). Defaults to the largest of 4, 2, 1, 0.5, 0.25 that most piece sizes fit."),
            "snap": N(0.25, "Snap grid for sizes and placement (m).", minimum=0.01, maximum=4),
        },
        "required": [],
        "returns": "{grid, snap, pieces:[{object, size, triangles, texel_px_per_m_at_1k}], triangles, materials, " + ISSUES + "}",
        "example": {"objects": ["Kit_Wall", "Kit_Wall_Door"], "snap": 0.5},
    },
    {
        "name": "level_check", "group": "analysis", "mutates": False,
        "description": "Walk a level blockout with the player's capsule: samples the walkable floors and casts rays for headroom "
                       "(under a ceiling or arch, not furniture), passage width (the narrowest of four directions at 1 m "
                       "height), slopes past the walkable limit, and checks PLAYER_START / SPAWN_ markers (0.1 m above the "
                       "floor, 2 m clear around, scale 1, turned only around Z). Handbook metrics: capsule 1.8 m tall, 0.3 m "
                       "radius, 0.3 m step; corridors 1.5 m wide (2.5-4 comfortable) and 2.4 m high; doors 1.0-1.2 x 2.1 m; "
                       "under 0.9 m players get stuck.",
        "args": {
            "objects": {"$ref": "names", "description": "Floor, ramp and stair objects to sample. Defaults to every visible mesh."},
            "player_height": N(1.8, "Capsule height (m).", minimum=0.5, maximum=4),
            "player_radius": N(0.3, "Capsule radius (m).", minimum=0.1, maximum=2),
            "step_height": N(0.3, "Highest step the player climbs without jumping (m).", minimum=0.05, maximum=1),
            "max_slope": N(45, "Steepest walkable slope (degrees).", minimum=5, maximum=80),
            "min_passage": N(1.5, "Passages narrower than this are reported (m).", minimum=0.5, maximum=5),
            "spacing": N(0.5, "Sample spacing on the floors (m).", minimum=0.1, maximum=5),
        },
        "required": [],
        "returns": "{samples, player, passage_width_m:{min, median}, low_headroom, tight, blocked, too_steep, markers, extent_m, " + ISSUES + "}",
        "example": {"player_height": 1.8, "player_radius": 0.35},
    },
    {
        "name": "toon_setup", "group": "materials", "mutates": True,
        "description": "Cel-shade objects the way the stylized chapters build it: each material becomes Diffuse -> Shader to RGB -> "
                       "a Constant color ramp (2 bands: stops 0.35/0.36; 3 bands: 0.25/0.26 and 0.6/0.61) choosing between the "
                       "base colour and a shadow tint (hue moved toward blue, value cut 40%, never black) -> Emission; image "
                       "textures on Base Color carry over; an optional Layer Weight rim. Adds an inverted-hull outline (Solidify "
                       "outward, flipped normals, a black emission material with backface culling), about 0.2% of the subject's "
                       "height thick. Sets the scene for it: Eevee (Shader to RGB does not work in Cycles), Standard view "
                       "transform, a dark grey world at 0.05, one key sun at strength 3-5 with a 0.5 degree angle and fills "
                       "without shadows.",
        "args": {
            "objects": NAMES,
            "bands": I(2, "Light bands: 2 for full-body shots, 3 for close-ups.", enum=[2, 3]),
            "shadow_darken": N(0.4, "How much darker the shadow tint is than the base (0-1).", minimum=0.1, maximum=0.8),
            "rim": B(False, "Add a light rim from Layer Weight Facing."),
            "outline": B(True, "Add the inverted-hull outline."),
            "outline_thickness": N(None, "Outline thickness in metres. Default 0.22% of the objects' height.", minimum=0.0001, maximum=0.2),
            "outline_color": V3("Outline colour (sRGB 0-1).", [0.02, 0.02, 0.025]),
            "setup_scene": B(True, "Switch to Eevee, Standard view transform, a dim world and one key sun."),
        },
        "required": [],
        "returns": "{objects, bands, ramp_stops, shadow_tints, outline:{thickness_m, percent_of_height, material}, scene, notes}",
        "example": {"objects": ["Hero"], "bands": 2, "rim": True},
    },
    {
        "name": "camera_rig", "group": "scene", "mutates": True,
        "description": "Build a camera rig instead of keying the camera: the camera aims at an AIM empty and the move runs on a "
                       "rig empty, on one axis with ease in and out. Kinds: dolly (tracks sideways), push_in (moves toward the "
                       "subject), orbit (turns around it), crane (a boom limited to -25..60 degrees), static. handheld adds "
                       "drift to the aim (0.6 degrees at scale 30 plus 0.15 at scale 6, a different phase per axis); rack_focus "
                       "moves a FOCUS empty from one object to another over 8-14 frames (never animate the f-stop).",
        "args": {
            "kind": S("dolly", "Move.", enum=["dolly", "push_in", "orbit", "crane", "static"]),
            "name": S("ShotCam", "Prefix for the rig objects."),
            "subject": {"type": "string", "description": "Object to frame and aim at."},
            "target": V3("Point to aim at when there is no subject."),
            "lens": N(50, "Focal length (mm).", minimum=8, maximum=300),
            "distance": N(None, "Camera distance (m). Defaults from the subject's size and the lens."),
            "height": N(None, "Camera height relative to the aim point (m). Default level with it."),
            "amount": N(None, "Size of the move: metres for dolly and push_in, degrees for orbit and crane."),
            "frame_start": I(None, "First frame of the move. Default scene start."),
            "frame_end": I(None, "Last frame of the move. Default scene end."),
            "handheld": N(0, "Handheld drift strength (0 off, 1 the handbook's amount).", minimum=0, maximum=4),
            "dof": B(False, "Turn on depth of field focused on the subject."),
            "fstop": N(2.8, "Aperture for depth of field (portrait 1.4-2.8, product 5.6-8, landscape 11+).", minimum=0.5, maximum=32),
            "rack_focus": B(False, "Pull focus from focus_from (or the subject) to focus_to."),
            "focus_from": {"type": "string", "description": "Rack focus start object."},
            "focus_to": {"type": "string", "description": "Rack focus end object."},
            "rack_frame": I(None, "Frame the focus pull starts. Default the middle of the move."),
            "rack_frames": I(12, "Length of the focus pull in frames (8-14; under 8 reads as a cut).", minimum=2, maximum=96),
            "make_active": B(True, "Make it the scene camera."),
        },
        "required": [],
        "returns": "{camera, collection, rig, kind, frames, distance, lens, moves, focus, notes}",
        "example": {"kind": "orbit", "subject": "Statue", "amount": 60, "lens": 85, "dof": True},
    },
]


def _tool(tools, name):
    for t in tools:
        if t["name"] == name:
            return t
    raise KeyError(name)


def patch(tools):
    g = _tool(tools, "guide")["args"]["topic"]
    for t in ("pipeline_checks", "game_budgets", "modifier_craft", "levels_and_kits", "rigs_and_mechanisms", "toon_and_cameras"):
        if t not in g["enum"]:
            g["enum"].append(t)
