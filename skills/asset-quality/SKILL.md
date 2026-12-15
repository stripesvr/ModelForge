---
name: asset-quality
description: Make a finished, presentable 3D asset in Blender with the ModelForge MCP tools, from a text request to a checked model and a lit picture. Use for any "make me a model of X" request, with or without reference images.
---

# From request to finished asset

Every claim about the model has to come from a tool result or a render you opened. Meters, Z up, front faces -Y.

## 1. Write the request down
`requirements action=set` with one item per thing the user asked for: sizes, colours, parts, style, limits.
Give a `check` wherever a number or a name can decide it (dimension, colour, triangles_max, part, rigged,
animated). A size that belongs to one part takes `object`. Items without a check are judged by eye later.

## 2. Build
- Real size from the first block, in meters: a chair seat is 0.43-0.48 m high, a door 2.0 m, a mug 0.1 m
  (`guide topic=real_world`). Run `scale_check` on the blockout; a unit mix-up spoils everything after it.
- Judge the outline before any detail: `silhouette_read` says if it reads as a blob and which three-quarter side
  shows the shape best.
- Organic: `blob_blockout` from spheres and capsules, then `sculpt_stroke` for forms, then detail, then
  `retopologize` before painting or export (a raw sculpt is far too heavy to ship).
- Hard-surface: give each part its real outline (`create_profile_mesh`, with `reference` to trace it from an image),
  `bevel_hard_edges`, then `cut_details` for windows, panels, door lines and holes. Do not stick thin boxes on a body.
- Blocky characters: `armature_bind` binds separate blocks by parts, so joints stay clean.
- Hard surface: `create_primitive` and `create_profile_mesh` at real sizes; cut openings with a boolean modifier;
  `bevel_hard_edges` on each part once its shape is final. Nothing in the real world has a perfectly sharp edge.
- Look every few steps: `render_view mode=clay` for form, `shaded` for materials.
- Give parts real names and a material each. Non-metals: base colour between 0.05 and 0.9, metallic 0.
  Metals: metallic 1, bright base colour. Nothing in between unless it is rust or dirt.
- Textures: `auto_uv` first, then paint or `pbr_create`. Baked detail must be bold enough to see at picture size.
- Characters: build in the rest pose, `armature_create`, `armature_bind`, then `walk_cycle`. Size the character
  by its mesh and bones, never by scaling the armature.

## 3. Check
`requirements action=check`. Open a render and `mark` each item that only an eye can judge, with what you saw
as evidence. Mark honestly: "partly" is a valid answer. Fix what is not met.

## 3b. Review like a senior artist
`craft_review` runs every audit and grades the model on one rubric (silhouette, proportion and scale, edges,
detail, materials, construction, topology and delivery, presentation). Work down `fix_first` from the top:
- razor-sharp or melted edges: `clean_stack` (bevel, smooth by angle, weighted normals last) or `bevel_hard_edges`
- single-sided or paper-thin walls: a Solidify modifier at the material's real thickness (`thickness_check`)
- a model that would tip or floats: move the base under the heavy part, drop it to the floor (`stability_check`)
- parts that run together: change value or roughness between neighbours (`palette_check`)
- no visible construction: seams with `cut_details`, real screws with `add_fasteners`
Run it again until nothing high or medium is left, or say why a finding is on purpose.

## 3c. People and animals
Anatomy comes before surface. A person: `figure_check image=true` puts the figure on the head-unit rail (crotch at
half the height, knee at 28%, hand 11%, elbow at the navel) and draws it. An animal: `species_check` judges stance,
foot posture (a bear lays the sole down, a dog stands on its toes), joint directions, belly clearance and size for
the species. Rigged: `pose_test` bends it to the extremes reviewers use and measures pinching, lost volume and skin
through skin; `gait_check` reads the footfall, duty factor, skating and body bob off a walk; `face_shapes_check`
compares blend shapes with the 52 ARKit names and catches flipped sides. `create_creature rig=true walk=true` gives
a four-legged animal a rig (root, scapulae, spine, tail, jaw, ears) and a planted walk or trot. Guide topics
`human_anatomy`, `animals` and `rigging_bodies` hold the numbers.

## 3d. Surfaces
Review textures in five passes, in order: `texture_review` scores technical, material, scale, story and delivery and
names the pass to fix first; `texture_budget` gives memory, formats and import settings for the engine. Marks are
materials: `blood_paint`, `wound_paint` and `grime_paint` write colour, roughness, metallic and height together, into
the material under the mark. A weapon: `weapon_check` before texturing (scale first), then a finish from
`material_preset` (`blued_steel`, `parkerized`, `anodized`, `polymer`, `blade_steel`) and `grime_paint kind=hand_wear`.
Guide topics `texturing_craft`, `blood_and_gore` and `weapons` hold the numbers.

## 3e. Motion
Review every clip with `animation_check` before it goes anywhere: no pops, a loop that closes, Bezier spacing, no hold
over 16 frames without motion, a torso that turns, an upper body that follows the hips. `animation_budget` names the
clips and events the way code will read them and counts the memory. Start a walk with `walk_cycle`, an idle with
`idle_animate`, an attack or hit reaction with `combat_animate`, then `secondary_motion` for tails, ears and hair.
`skeleton_check` before animating a game rig; `create_vr_avatar` and `vr_check` for VR. Guide topics
`animation_craft`, `game_animation` and `vr_bodies` hold the numbers.

## 3f. Files, stacks and systems
Before a .blend travels: `file_check`. Before a long render: `render_plan` (with `estimate=true` for the time). After
every export: `roundtrip_check`. For a game: `scene_budget` against the platform and `lod_check` on LODs and collision.
Read modifier stacks with `modifier_audit`, set the bake cage from `bake_check`, check physics with
`simulation_check`. Rigs: `rig_logic_check`, `action_check`, `joint_check`, `fit_check`; wire wheels, hinges, pistons
and gears with `mechanism_add`. Levels: `create_wall_kit`, `kit_check`, `level_check`. Looks: `toon_setup`,
`camera_rig`. Guide topics `pipeline_checks`, `game_budgets`, `modifier_craft`, `levels_and_kits`,
`rigs_and_mechanisms` and `toon_and_cameras` hold the numbers.

## 4. Finish
`finalize_asset`. It applies transforms, cleans the mesh, grounds the model and lists what still blocks it.
Repeat until `finished` is true, or tell the user exactly what is unmet.

## 5. Show it
`studio_shot` makes the picture: backdrop, three lights, framing, exposure. Open it. If the subject is small,
cut off, blown out or lost in shadow, call it again with other `azimuth_deg`, `elevation_deg` or `style`.
`shot_check` before the final render catches a lens that distorts, a straight-on view, focus off the subject and
flat lighting. For a portfolio or a store, `breakdown_sheet` (beauty, clay, wireframe, silhouettes, flats, UV
layout, close-up, scale), `lookdev` (three lights) and `turntable`. For a game: `uv_check` before any bake,
`delivery_check target=game engine=unreal|unity`, `lod_generate`, `collision_generate`, `socket_add` where things
attach, and `asset_card` for the readme (`guide topic=game_pipeline` has the studio order). For the web or AR: `delivery_check target=web`. For a 3D printer: `print_check`
with the process, and fix every high finding first. Anything skinned: `rig_check` (`fix=true` cleans the weights).
Then `save_blend` and `export_model`.

When `craft_review` rates an axis below 3, the model is not done; below 3 on silhouette or proportion, go back to the
blockout rather than adding detail. Fix only the one thing in `focus`, then review again.

## Report
Say what was built, the measured sizes, which requirements are met, partly met and not met, and what looks weak.
Do not call a result good unless you looked at it.
