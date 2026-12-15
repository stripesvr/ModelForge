"""The quality gate (asset_check) and the built-in guide that tells any AI model how to work well."""
from . import core
from . import tools_texture as tex
from .core import ToolError, tool

GUIDES = {
    "start": """HOW TO WORK
STAGES. For anything beyond a single quick part, build in stages and verify each one: build_stage action=start
   subject="..." gives the plan; each stage ends with build_stage action=check (measured checks plus a contact sheet you
   open and judge), then action=advance looked=true notes="what you saw". Simple first, full quality last:
   plan -> blockout -> forms -> details -> surface -> finish. guide topic=workflow explains each stage.
   The gates run the audits a senior artist would: topology_report, bevel_audit, detail_hierarchy, part_read_check,
   material_audit, render_audit, proportion_check. Name parts for what they are (Lever, Hinge, Wheel_FL, Exhaust_Stack):
   part_read_check uses the names to judge whether each part looks like its job. Call them yourself any time (guide topics topology, pbr_values, proportions, presentation).
   Landscapes, trees, rocks, buildings and cables come from generators: guide topic=nature_and_cities.
0. KITS FIRST. If the subject is (or contains) a device or appliance, vehicle, character, creature, furniture, barrel or
   crate, build it with a kit: one call makes a finished, correctly proportioned assembly with real materials, and
   mounting tools put parts on surfaces with no gaps. Read guide topic=kits (which kit for what) and the recipe topic
   for your subject before modelling by hand. Low-level tools are for what no kit covers.
   Before finishing ALWAYS call critique and fix every issue it lists, then studio_shot filepath=... for the picture.
1. scene_summary first. Distances are meters, angles degrees, colours are sRGB 0-1 as seen on screen (hex / 255).
2. Every result is data: ok, result, diff (what changed), checkpoint_id. On an error read error.hint; it says what to do next.
3. Look at your work after every few changes. render_view mode=clay shows form, normals shows dents and flipped faces,
   albedo shows colours and textures, shaded shows materials under light. Never claim something looks right without rendering it.
4. Measure instead of guessing: object_info, measure, validate_mesh, texture_inspect, asset_check.
5. Every change is checkpointed; restore undoes it exactly. Try things, compare, and restore if worse.
6. Prefer a dedicated tool. When none fits, use blender_search to find the operator, node or setting, then
   operator_call, node_edit or data_set (guide topic anything_else).
7. Finish with finalize_asset (it fixes what it can and lists what blocks a finished model), then studio_shot for
   the picture, then save_blend and export_model.
8. REALISM. When the model should look real (a photograph, not a toy or a cartoon), read guide topic=realism first:
   the kits and presets already default to the realistic choices, and it lists what still gives a model away.
9. CRAFT. guide topic=craft says how experienced artists judge a model and in what order; guide topic=real_world has the
   real sizes (furniture, doors, stairs, handles, hardware, wall thicknesses, edge radii). Build at real size from the
   first block (scale_check). Before finalize_asset run craft_review: it grades silhouette, scale, edges, detail,
   materials, construction, delivery and presentation, and lists the fixes that matter most first. For a portfolio or
   a store: breakdown_sheet, lookdev and turntable; for a game: delivery_check target=game, lod_generate and
   collision_generate (guide topic=delivery). Name the destination first (render, game, marketplace, web, print): it
   decides what good means. Web and AR: delivery_check target=web. A 3D print: print_check (guide topic=printing).
   Anything skinned: rig_check before animating or exporting. For a game: uv_check before baking, delivery_check
   engine=unreal|unity, socket_add for attachment points and asset_card for the readme (guide topic=game_pipeline).
10. BODIES. People and animals are judged by anatomy before anything else. A person: figure_check (the head-unit rail,
   image=true draws it). An animal: species_check (stance, joints, feet, size for the species). Rigged: pose_test bends
   it to the extremes and measures the damage, gait_check reads the walk off the animation, face_shapes_check checks
   blend shapes against the 52 ARKit names. guide topics human_anatomy, animals and rigging_bodies have the numbers.
11. SURFACES THAT TELL A STORY. texture_review runs the five review passes in order (technical, material, scale, story,
   delivery) and says which to fix first; texture_budget counts the memory and the import settings per engine. Marks
   are materials, not colours: blood_paint (wet, tacky, dry; skin, cloth, metal, stone), wound_paint (cuts through
   their layers, bruises by age, burns, scars), grime_paint (dust, mud, rust, carbon, heat tint, hand wear) write
   colour, roughness, metallic and height together. A weapon: weapon_check against real dimensions and finishes.
   guide topics texturing_craft, blood_and_gore and weapons have the numbers.
12. MOTION THAT READS. animation_check reviews a clip the way a lead does in dailies (pops, the loop seam, robotic
   spacing, dead holds, a stiff torso, no overlap, floating feet); animation_budget is the contract with code (names,
   events, length, memory). walk_cycle turns the pelvis and lets the chest and head follow; secondary_motion adds
   follow-through to tails, ears and hair; idle_animate makes a moving hold; combat_animate keys attacks and hit
   reactions with shipped frame data. skeleton_check measures a game skeleton; create_vr_avatar and vr_check cover VR
   bodies. guide topics animation_craft, game_animation and vr_bodies have the numbers.
13. FILES, STACKS AND SYSTEMS THAT HOLD UP. file_check before a .blend travels, render_plan before a long render,
   roundtrip_check after every export, scene_budget against a platform. modifier_audit reads the stacks and boolean
   cutters, bake_check sets the cage, lod_check verifies LODs and collision, simulation_check the physics. Rigs:
   rig_logic_check (constraints and drivers), action_check (clips and NLA), joint_check (loops and weights at joints),
   fit_check (clothes over a body), mechanism_add (wheels, hinges, pistons, gears with Python-free drivers). Levels:
   create_wall_kit, kit_check, level_check. Looks: toon_setup and camera_rig. guide topics pipeline_checks,
   game_budgets, modifier_craft, levels_and_kits, rigs_and_mechanisms and toon_and_cameras have the numbers.

THE SHORT PATH (each is one call that encodes good practice)
- requirements action=set: write the request down as a checklist before modelling (sizes, colours, parts, style).
- blob_blockout: start any organic shape from overlapping spheres and capsules. Hard-surface: create_primitive and
  create_profile_mesh, sized in meters from the request.
- Hard-surface parts are rarely boxes: create_profile_mesh extrudes a real outline (reference=<name> traces it from a
  reference image), shape_section gives it a real cross-section (round, chamfered, tapered), then cut_details presses
  windows, panels, door lines and holes into it as real geometry. Fine repeating texture goes in the normal map:
  surface_pattern. From a reference image, read guide topic=reference first: facts, block-out, sections, then detail.
- bevel_hard_edges: bevel and shade every hard edge once a part's shape is final (before cut_details).
- retopologize: after sculpting, one call makes a light clean mesh and bakes the sculpt's detail and colour onto it.
- auto_uv: unwrap and pack before any texture work. walk_cycle: a looping walk on a biped armature.
- studio_shot: backdrop, lights, framed camera, exposure and the render. Open the picture and judge it.
- requirements action=check, then mark what you can only see; finalize_asset reports finished=true when nothing is open.
Every result ends with "next": the sensible following step.
Checks Blender has no button for: symmetry_check, surface_scan (pinches, smears, z-fighting, folds), edge_analysis
(finds and marks the hard edges), repetition_check. Shaping by numbers: shape_along_axis (taper, bulge, bend, twist),
scatter_on_surface (grass, rocks, clutter with variation).
Topics: realism, workflow, scenes, kits, common_flaws, hard_surface_prop, vehicle, character, creature, furniture, container, modeling, reference,
texturing, pbr, sculpting, lighting_rendering, animation, rigging, physics, video, effects, anything_else, quality,
human_anatomy, animals, rigging_bodies.""",

    "kits": """KITS: FINISHED PARTS IN ONE CALL (front is -Y, Z up, sizes in meters, colours sRGB 0-1)
Whole subjects
- create_vehicle kind=hatchback|sedan|coupe|suv|van|pickup size=[length, width, height] color=[...]: body with the right
  profile, cut wheel arches, recessed dark glass with pillars, lights, grille, plates, bumpers, mirrors, handles, 4 wheels
  on the ground.
- create_character height heads_tall=7.5 (realistic) / 5.5 (stylised) / 3.5 (chibi) max_tris shirt_color trousers_color
  sleeves hair rig=true walk=true: one fused skin with neck, hands, shoes, eyes, mouth, brows, hair; 19-bone rig, skinned,
  looping walk.
- create_creature body_plan=toad size color belly_color: sitting toad with eyes under brows, mouth line, warts.
  body_plan=quadruped species=fox|wolf|dog|cat|bear size: the species sets head, snout, ears (tall cupped / floppy /
  round), tail (big tufted bushy / thin / plain / stub), legs and coat markings (white chest and muzzle, dark socks, tail
  tip, saddle, tabby stripes); color, belly_color (light marks), spot_color (dark marks) recolour it.
- create_furniture kind=bookcase|cupboard|drawers|table size: separate bevelled boards with grain along their length,
  plinth, crown moulding (stepped|cove|ogee), books, panelled doors and drawers with knobs.
- create_container kind=barrel|crate: bulging staves with grooves, recessed lids, raised riveted hoops; or a plank crate.
Parts that mount on another object (on=<object> side=front|back|left|right|top at=[u, v] from 0 to 1)
- create_housing: the rounded shell of a device (radio, speaker, toaster, console) with trim band and feet.
- create_grille: slats, bars or a perforated plate in a frame with a dark backing.
- create_knob style=knob|dial|button|toggle: knurled knob with pointer, dial with bezel, ticks and needle, etc.
- create_handle style=arc|bar|strap: carry handle or pull with mounting blocks.
- surface_panel: a panel that follows any curved surface (screens, labels, windows, stripes, badges).
- create_wheel: a tyre with tread, rim, spokes and lug nuts.
Fixing placement
- snap_to_surface object target [direction] [embed]: slide a part until it touches (or sinks a few mm into) another.
Kit parts are ordinary objects: move, scale, recolour (material_preset) or edit them afterwards like any mesh.""",

    "common_flaws": """THE FLAWS REVIEWERS MARK DOWN MOST (critique detects most of these automatically)
1. A pile of parts: pieces floating next to each other, gaps at joints, a head hovering over a neck. Every part must
   touch or sink 1-3 mm into what holds it. Fix: snap_to_surface, or mount parts with on=... in the kits.
2. Raw primitives: plain cubes and cylinders with knife edges. Real objects have rounded edges, lips, bezels, grooves.
   Fix: kits (create_housing, create_knob...), bevel_hard_edges, create_profile_mesh with a real outline.
3. Flat colour: one plain colour per part, no grain or wear. Fix: material_preset (wood, painted_metal, fabric...) or the
   kits, which bring finished materials. Use 3+ distinct materials on anything with several parts.
4. Wrong proportions: a car that is a box, a person with no neck and short legs, a creature that is one blob. Fix:
   create_vehicle / create_character / create_creature, or follow the proportions in the recipe topics.
5. Missing secondary detail: no feet, no trim, no fasteners, no handles, no panel lines, bare backs. Add 3-6 small parts
   a viewer expects. Detail all sides, not only the front.
6. Faceted curves: flat-shaded round parts. Fix: shade mode=auto.
7. Floating or sunk model: lowest point must be z = 0. Fix: finalize_asset ground=true or snap_to_surface.
8. A small, off-centre or badly lit beauty shot. Fix: studio_shot filepath=<RUN>/beauty.png (frames and lights the model);
   never a hand-placed camera that leaves the subject tiny.
9. Unmet brief items: count them. requirements action=check lists what is still open.
10. Flicker (z-fighting): two faces in the same place, e.g. a part ending flush with the face it sits on. surface_scan
   finds them; move one part 0.5-2 mm proud or sink it in.
11. Pinches, dents and dark smears: 6+ edge poles under subdivision, warped n-gons, smooth shading over hard corners.
   surface_scan lists them with locations.
12. Stamped repetition: copies all the same size, turn and colour. repetition_check fix=vary, or scatter_on_surface.
13. Too many colours: more than about 6 colour families reads busy; 3-4 main colours plus 1-2 accents reads designed.
Loop: critique -> fix the top issue -> critique again, until it reports no high or medium issues.""",

    "workflow": """BUILDING IN STAGES (the order every modelling tutorial teaches; build_stage enforces it)
Why: proportions fixed late break everything built on them. Detail hides proportion errors. So each stage settles one
level of form, is checked, and is then locked: later checks compare the silhouette with the approved one.
Start: build_stage action=start subject="<the request>" kind=<hard_surface|vehicle|character|creature|furniture|organic|scene>
  destination=<render|game|print|animation> (game sets a triangle budget, print demands closed solids).
1 PLAN. requirements action=set with every size (with a dimension check), part, colour and style word. Reference images:
  reference_load (straight views) or photo_load (photos from an angle; guide topic reference) + subject_facts. Write the parts as primary (big masses), secondary (supporting shapes), tertiary
  (details). Decide what the subject's three views look like before touching geometry.
2 BLOCKOUT (primary forms). Real size from the first object. One object per part, named now. A kit when one fits.
  Otherwise create_primitive / create_profile_mesh / blob_blockout, tapers and bends with shape_along_axis. No bevels,
  no panels, no materials yet. Check: front, side and top in the contact sheet; squint: is it recognisable from the
  silhouette alone? Are big masses missing or floating? Fix proportions here: it is cheap now and costly later.
3 FORMS (secondary). How parts meet (snap_to_surface, embed 1-3 mm), real cross-sections (shape_section), tapers,
  bulges, recesses, thickness, joints. symmetry_check for mirrored subjects. The silhouette may move a little;
  a big change means the blockout was wrong: build_stage action=back stage=blockout.
4 DETAILS (tertiary) on every side, back included. Hard edges: bevel_hard_edges, or edge_analysis mark=bevel_weight
  add_modifiers=true (bevel only the marked edges, weighted normals) or mark=crease add_modifiers=true (subdivision
  that keeps hard rings crisp). Panels, holes and windows: cut_details. Small parts: the mounting kits. Fine repeated
  texture: surface_pattern. surface_scan must come out clean. The gate fails if the approved silhouette changed.
5 SURFACE. 3-4 main colours plus accents; glass, metal, rubber and screens get their own materials. material_preset
  for finished looks; auto_uv before image textures. Subtle variation in roughness and bump: real surfaces are never
  one value. Check the shaded sheet: do parts separate, does each material read as what it is?
6 FINISH. critique until no high issues, requirements check and mark, finalize_asset finished=true, studio_shot.
At every gate: open the picture and answer the questions the check lists before advancing; write what you saw in notes.
A failed check blocks advancing; force=true with a reason exists for the rare case the check is wrong, and is recorded.""",

    "scenes": """SCENES AND ENVIRONMENTS (nature, streets, rooms, cities)
1. Camera first. Pick the shot (camera_create, lens 35-50 mm for scenes), put the horizon on a third, and build only
   what the camera sees. Detail falls off with distance: hero objects near the camera get full detail, far ones only
   a silhouette.
2. Ground: a subdivided plane shaped gently (shape_along_axis, sculpt_stroke, or a displace modifier with a noise
   texture). Delete what the camera never sees.
3. Build ONE good unit of each repeated thing (a grass clump, a rock, a tree, a rooftop tank), then make 3-5
   variants of it (different proportions, shape_along_axis bends, colour) before scattering. Identical copies give
   the scene away at once.
4. scatter_on_surface for every population: scale_range [0.6, 1.4], tilt 5-15 degrees for rocks and plants,
   align_to_normal 0 for things that grow up (grass, trees), 1 for things that stick to surfaces (moss, rivets),
   max_slope_deg to keep things off cliffs, facing=[sun direction] for moss and snow, falloff to thin out with distance,
   min_distance so big things do not touch, vary_color 0.1-0.2. Layer populations: big rocks, then small rocks
   around them, then grass, then a few flowers. repetition_check must find no stamped groups.
5. Light: one sun (light_create type=sun, warm, low for evening) and a sky (world_set) whose bright side agrees with the
   sun. Atmosphere and depth: mist or depth of field (camera_create dof_distance) make distance read.
6. Materials: grass and leaves let light through (translucency or subsurface); stone and bark need bump; water is
   glass-like with IOR 1.33 and a little noise bump. Restrict sharp reflections to what is really glossy (windows, water).
7. Cities and streets: vary building materials and heights; add roof clutter (tanks, vents, antennas) with
   scatter_on_surface on the roof faces; window grids sized from real window sizes, not guessed.
8. Check from the camera (render_view camera=<cam>) after each population, not only from above.""",

    "hard_surface_prop": """RECIPE: A HARD-SURFACE PROP (radio, speaker, appliance, gadget, tool, console)
1. requirements action=set with every size, part, colour from the brief.
2. Body: create_housing size=[w, d, h] corner_radius=~12% of the smaller of w,d edge_radius=~6% preset=painted_metal
   color=[...] trim=true (retro) feet=true. Note the body name it returns.
3. Front face parts, each with on=<body> side=front at=[u, v]:
   - speaker: create_grille size=[0.45w, 0.6h] at=[0.33, 0.5] style=slats_horizontal count=7-10
   - tuning: create_knob style=dial radius=0.11h at=[0.75, 0.62]
   - controls: create_knob style=knob radius=0.04-0.05h at=[0.68, 0.25] and [0.84, 0.25]
   - screens and labels: surface_panel preset=flat emission=2 (screen) or preset=paper (label)
4. Top: create_handle on=<body> side=top span=0.65w height=0.3h radius=0.02h.
5. Back and sides are seen too: a vent (create_grille side=back style=holes), screws (create_knob style=button tiny).
6. critique, fix, then studio_shot filepath=<RUN>/beauty.png.
Proportions that read right: knobs 8-12% of the face height, grille frame 6-8% of the grille, handle grip 1.5-2.5% of
the width thick, feet 4-6% of the height.
Hard-surface craft: silhouette first, then hard edges, then detail. Mark hard edges with edge_analysis (crease for
subdivided parts, bevel weight for bevelled ones). Panel lines and vents follow the form; detail sub-objects are
separate parts mounted on the body (no gaps). Colour budget: one primary, one secondary, one accent; metal, glass,
rubber and screens get their own materials. Name every part and keep parts in a collection.""",

    "vehicle": """RECIPE: A VEHICLE
1. create_vehicle kind=<closest body style> size=[length, width, height] color=[...] (front is -Y; wheels touch z = 0).
   Kinds: hatchback (short tail, rear hatch), sedan (separate boot), coupe (low, sloping roof), suv (tall, upright),
   van (box), pickup (cab + open bed). wheel_style=spokes|disc, tumblehome 0.15-0.25, boxiness 3 rounded to 7 boxy.
2. Brief asks for a part it has (mirrors, lights, dark glass, arches, bumpers): it is there; name them in requirements.
3. Extras on the body: surface_panel on=<body> side=left (racing stripe, logo), create_grille on=<body> side=front
   (bigger grille), roof rack from create_handle style=bar side=top.
4. Toy or cartoon: boxiness=3, wheel_radius larger (0.25 x height), arch_ratio 1.25. Truck cab: kind=van shortened.
5. critique, then studio_shot filepath=<RUN>/beauty.png azimuth_deg=35.
Real proportions: wheel diameter about 0.4 x height for cars; wheelbase 60-65% of length; glass starts at about 64% of
the height; ground clearance 12-20 cm (cars) to 25 cm (SUV).""",

    "character": """RECIPE: A CHARACTER
1. create_character height=<m> heads_tall=<7.5 realistic | 5.5 stylised | 3.5 chibi> build max_tris shirt_color
   trousers_color skin_color sleeves hair rig=true walk=<true if animation is asked>.
   Game-ready low poly: max_tris=2500 (flat_shading=true for the faceted look).
2. It returns 19 bones (hips, spine, chest, neck, head, shoulder/upper_arm/forearm/hand .L/.R, thigh/shin/foot .L/.R),
   skinned smoothly; walk=true keys a looping walk (walk_frames=24).
3. Outfit extras are separate parts mounted on the body: a hat (blob_blockout or create_primitive, then
   snap_to_surface target=<body>), a belt (surface_panel side=front), a backpack (create_housing
   then snap_to_surface target=<body> direction=[0,-1,0]). Parent extras to the rig's bones (bone parenting) if rigged.
4. critique, then studio_shot filepath=<RUN>/beauty.png (it frames the whole figure).
Canon: neck visible (about a third of a head); shoulders 1.5-2 heads wide (realistic); elbows at the waist, wrists at
the crotch; legs half the height (realistic) or 40% (stylised); feet a little longer than a head is tall.""",

    "creature": """RECIPE: A CREATURE
1. Closest plan: create_creature body_plan=toad (frog, toad, squat amphibian) or body_plan=quadruped with
   species=fox|wolf|dog|cat|bear and size=<body length, nose to rump; the tail is extra>. The species does the hard
   parts in one call: a fox gets a narrow snout and black nose, tall cupped ears with dark backs, a big tufted tail with
   a white tip, a white chest, muzzle and cheeks, dark socks and slit pupils. Keep its defaults unless the brief names
   other colours: color = main coat, belly_color = the light markings, spot_color = the dark markings.
   Other animals: start from the nearest species and override ear_style, tail_style, bulk, leg_length, snout
   (coyote = wolf with bulk=0.85; husky = wolf; lion = cat bulk=1.3 tail_style=plain; red panda = fox bulk=1.0
   leg_length=0.7; raccoon = cat with spot_color dark and tail_style=bushy). Do not rebuild an animal by hand
   with blob_blockout when a species fits: the kit's ears, tail tufts and markings are what reviewers look for.
2. Something else (dragon, insect, fish, monster): blob_blockout with overlapping spheres and capsules, mirror_x=true for
   paired parts; a body, a head with a brow and jaw, limbs with joints, and eyes as separate spheres pressed into
   sockets. Always overlap parts so they fuse; never leave a limb floating.
3. Face sells a creature: eyes sit in the surface under a brow, a mouth line, nostrils. create_creature does this; by
   hand use snap_to_surface for eyes.
4. critique, then studio_shot filepath=<RUN>/beauty.png.
Budgets: hero creature 20-60k triangles (max_tris); game 3-10k.""",

    "furniture": """RECIPE: FURNITURE
1. create_furniture kind=bookcase|cupboard|drawers|table size=[w, d, h] board=0.018-0.025 color=<warm wood>.
   Bookcase: shelves counts the shelves between bottom and top (a bookcase with 5 shelves including the bottom one:
   shelves=4); fill=books; crown=cove|ogee|stepped; plinth_height=0.06-0.1.
2. Each board is its own object with grain along its length; books are varied in height, thickness and colour, with
   some leaning. Doors and drawers are panelled and have knobs.
3. Room props: create_container kind=crate, create_housing for a lamp base, surface_panel for a picture frame.
4. critique, then studio_shot filepath=<RUN>/beauty.png (a tall subject gets a portrait frame).""",

    "container": """RECIPE: BARRELS AND CRATES
1. create_container kind=barrel height radius hoops=3-6 staves=16-24 bulge=1.08-1.18 color metal_preset=worn_metal.
2. kind=crate height radius=<half width> depth planks=3-6.
3. For a PBR export: auto_uv, then texture_bake so the procedural wood and metal become image maps, then pbr_export.
4. critique, then studio_shot filepath=<RUN>/beauty.png.""",

    "modeling": """MODELING A GOOD MESH
Plan: name the parts, their real sizes in meters, and which primitive each starts from. One object per rigid part.
Block out: create_primitive / create_profile_mesh (lathe or extrude a 2D outline) at real size. Check proportions with
  render_contact_sheet before adding any detail.
Refine: select_elements then edit_extrude, edit_inset, edit_loop_cut, edit_bevel. Mirror, array, solidify, subdivision and
  boolean go through modifier_add so they stay editable; apply only at the end.
Curved pipes and cables: curve_create with bevel_depth. Lettering: text_create.
Quality bar: quads where the surface bends, no n-gons on curved areas, bevel hard edges that catch light (even 2-5 mm),
  shade mode=auto at 30 degrees with weighted normals, apply scale (apply_transforms), origin at the bottom centre for props.
After each stage: validate_mesh (aim for score 100: no non-manifold edges, no loose or duplicate vertices, no flipped
  normals) and render_view mode=normals to spot shading errors.
Common mistakes: detail before proportions; unapplied scale (breaks bevels and UVs); booleans left as n-gon soup
  (follow with edit_convert_faces or a remesh); overlapping duplicate faces (edit_merge_by_distance).
Techniques from working modellers:
- Keep the cage simple and put detail in modifiers: Mirror (clipping on) -> Solidify -> Bevel (limit by weight) ->
  Subdivision -> Weighted Normal. Solidify before Bevel and Subdivision, so pushing the cage keeps the thickness.
- Three ways to keep an edge hard under subdivision: two support loops close together (closer = sharper), crease 1.0,
  or a bevel limited by weight. edge_analysis marks the right edges for crease or bevel weight in one call.
- Mirror: model one half with a Mirror modifier and clipping on; delete faces lying on the mirror plane first.
- Tapers and bends: shape_along_axis instead of scaling loops one by one (even loop spacing, exact profile).
- Openings: inset, then extrude inward (windows, vents, sockets); cutters with a boolean DIFFERENCE for indents, then
  bevel the cut edge.
- Retopology when the block-out is messy: retopologize, or rebuild with even quads that flow around holes.
- Apply scale before bevels and UVs; set the origin where it rotates (feet, hinge, base).
- Check from front, side and top and in perspective; wireframe for hidden edges; normals mode for shading.""",

    "reference": """MODELING FROM REFERENCE IMAGES (the order working artists use; each step gates the next)
1. Know the subject before touching geometry. Identify exactly what it is. One picture never shows all three
   dimensions: look up the real size (maker's specifications, manuals) and more angles (other photos, the far side,
   the top) instead of inventing them. subject_facts action=set records name, width (X), depth (Y), height (Z), the
   source, and guessed=[...] for anything still estimated. Say which numbers were guesses when you report.
2. reference_load each image with its view. LOOK at silhouette.bbox_px: it is where the subject was found. Glow,
   shadows and captions are not the subject: pass subject_px=[x0, y0, x1, y1] to reference_calibrate to correct it.
3. reference_calibrate to a real measurement. subject_facts then compares each picture's proportions with the
   recorded dimensions; a mismatch over 6% means the wrong variant or a wrong subject box. Fix it now.
4. Block out: one simple object per real part (a pistol is slide, frame, grip, trigger guard, magazine base, not one
   outline), named for what the part does. create_profile_mesh reference=<name> region=[...] traces a part's outline.
   No detail yet.
5. Give every part its cross-section with shape_section. An extruded outline is a slab with square edges; real parts
   are round, chamfered or tapered across their thickness (an oval grip, a chamfered slide top, a narrow dust cover).
   Thickness per part comes from subject_facts and other angles, not from one constant.
6. silhouette_compare against every reference; fix the largest region first; compare again. Detail tools (cut_details,
   surface_pattern) stay locked until IoU reaches 0.85. Also subject_facts action=check for the unseen dimension, and
   turn the model: render_contact_sheet, not only the reference's own view.
7. Secondary forms as geometry, largest first: cut_details for ports, slots, panels, grooves that change the outline or
   catch light at viewing distance; separate small parts for levers, pins and sights.
8. Tertiary detail in the texture: surface_pattern for checkering, knurling, stippling, ribs; engravings and wear when
   texturing. Do not cut fine repeating texture as geometry.
9. Bevels last and sized to how the part is made (moulded plastic is soft, machined steel is tight), judged in a lit
   three-quarter render: studio_shot. A head-on view hides relief.
10. Stop when IoU >= 0.92 in every view, or three iterations improve it by less than 0.005 (compare_history).
Then colour: texture_project from each reference and color_compare until score >= 0.9 (guide topic texturing).

PHOTOS TAKEN FROM AN ANGLE (most real references: three-quarter views, perspective, a table or room behind)
reference_load is only for drawings or photos shot straight from the front, side or top. For any other photo:
P1. photo_load the photo. LOOK at the preview: the subject must be tinted green with a yellow edge and nothing else.
    If not, photo_outline subject_px=[x0, y0, x1, y1] (a box) or outline_px=[[x, y], ...] (trace it, 12-40 points).
P2. subject_facts with the real size. One photo measures only two directions; the third comes from facts or a second photo.
P3. Block out the big masses at the real size, one object per part, named for the part (Body, Spout, Handle, Lid).
    Include every part that breaks the symmetry (a spout, a handle, a door): the camera is found from the outline, and
    a symmetric blob fits several camera angles equally well.
P4. photo_outline parts={"spout": [[x, y], ...], "handle": [...]} for two to four distinctive parts, named like the
    objects. They tell photo_match_camera which side it is looking at, and photo_compare then scores each part.
P5. photo_match_camera. Read description ("camera on the front-right side, 20 degrees above, 50 mm lens"). Then
    photo_compare and LOOK at the ghost image (photo | model from that camera | model over photo). If the model is seen
    from the wrong side or mirrored, solve again with view_hint, yaw, or landmarks ({world, px} pairs you are sure of).
P6. photo_fit moves and resizes the parts (keeping their shapes) and refines the camera until the outline and the
    marked parts match, holding the real size from subject_facts. LOOK at photo_compare's ghost afterwards and at
    render_contact_sheet: one photo cannot see depth, so restore if a part went somewhere the photo does not show.
    Then loop: fix what photo_compare reports, largest first. regions give the object responsible, the world point and how
    many meters are too much or missing; parts give a move in meters and a scale factor. Compare again.
    After big proportion changes solve the camera again: the camera is only as good as the model it was fitted to.
P7. Place parts where the photo shows them: photo_point px=[[x, y]] onto=model (on the surface), onto=symmetry (the
    middle plane x = 0) or onto=ground gives the world point under a pixel.
P8. Once the outline matches (IoU >= 0.85), line_compare finds creases, seams, steps and part boundaries the photo has
    and the model lacks (and hard edges the photo does not show). Check each in the photo: colour changes and
    reflections are lines too.
P9. Several photos of the same object: load and solve each one; the model must match all of them.
P10. Colour: texture_project reference=<photo> projects the photo through its camera (labels, prints, patterns).
    It also bakes the photo's lighting in, so for plain surfaces prefer material_preset with the photo's colour.
Stop when photo_compare IoU >= 0.9 for every photo and the parts report no move or scale, or three rounds improve
by less than 0.005 (compare_history). Turn the model (render_contact_sheet) before calling it done.
Common mistakes: scaling from a wrong subject box; one extruded outline for the whole object; constant thickness;
detail before the block-out matches; judging cuts in a head-on view; checkering cut as geometry.""",

    "texturing": """TEXTURING A MODEL
Finished looks in one call: material_preset (wood with grain along each part, car paint, chrome, brushed metal, rubber,
glass, fabric, leather, ceramic and more). Use it before reaching for a flat colour: flat surfaces read as unfinished.
Flat colours only: material_create + material_assign (per object or per selected faces). Enough for stylised props.
Painted texture:
1. Apply scale first (apply_transforms), then uv_unwrap (smart_project is a safe default; texel_density keeps detail even).
2. texture_inspect: want overlap_fraction 0, out_of_bounds_loops 0, stretch_ratio under about 3. Fix UVs before painting.
3. texture_create with object set (256-1024 px for props; pixel_art=true for a hard-pixel look).
4. Base coat with texture_fill where=all. Then break it up by direction and place: where=normal_direction [0,0,1] for
   top faces, where=box for a region, color_b for a gradient, noise 0.1-0.3 so nothing is perfectly flat.
5. Details with texture_paint: points are world positions on the surface, radius in meters. One point is a dot, several a line.
6. From images: texture_project a calibrated reference (or any image file with a view) onto the faces that look that way.
   Do front, back, sides, top; fill what no view covers.
7. Depth: texture_bake type=ao, then keep it as the ao channel (it darkens crevices). For a low-poly from a sculpt,
   texture_bake type=normal with high_poly.
8. Surface response: material_create/material_set_texture for roughness and metallic. Real materials are rarely
   below 0.2 roughness; metals are metallic 1, everything else 0.
9. Style passes: texture_adjust (pixelate + palette for retro, saturation/contrast to taste).
10. Check: render_view mode=albedo from several views, then shaded after lighting_preset. With references, color_compare
    gives a 0-1 score plus the worst areas with the exact texture_paint call to fix each. Loop until >= 0.9.
11. texture_save (or save_blend, which packs unsaved textures) before finishing. export_model .glb carries the textures.
Wheels: create_wheel makes a tyre with tread, rim, spokes and hub in one call; do not use a plain cylinder.
No UVs needed: material_procedural (noise, brick, wave...) for stone, wood, metal wear; bake it with texture_bake
  type=color if it has to become an image.
Colour discipline: pick 3-5 base colours, vary value more than hue, darken downward-facing and crevice areas slightly,
  lighten top faces and edges slightly.
Building a procedural material like a material artist (material_procedural, node_edit):
  1. Study the real material: its pattern, grit, edge wear, where it is glossy and where rough.
  2. Shape: one pattern texture (voronoi for cells and flakes, noise for blotches, wave for grain) through a colour ramp
     into Base Color. Narrow the ramp: a wide ramp spreads contrast everywhere and looks noisy.
  3. Roughness from the same pattern through a second ramp (darker = glossier). Metals metallic 1, all else 0.
  4. Bump from a fine noise (scale 150-300, strength 0.05-0.2): a slight wave, then grit. Keep it subtle.
  5. Grit overlay: a second noise mixed over the colour and also into roughness.
  6. Toggle each step off and on: an effect you cannot see is wasted; one that shouts is too strong.
  Use object coordinates for procedural textures so they move with the object.""",

    "pbr": """PBR TEXTURES (maps that make a surface react to light like the real material)
The maps: base colour (no shadows or highlights painted in), roughness (0 mirror, 1 matte), metallic (1 bare metal, else 0),
  normal (fine surface direction), height (source of the normal map), ambient occlusion (dark crevices).
Ready-made tiling surface: pbr_generate pattern=bricks|tiles|planks|stone|concrete|metal_plates|rusty_metal|fabric with
  object set. Give the object UVs sized to the surface (uv_unwrap method cube); the uv scale argument sets the repeats.
Painted per object:
1. uv_unwrap, then pbr_create (keeps an existing colour texture, adds the other maps at the same size).
2. Paint material by material, not map by map. One texture_fill or texture_paint call takes color, roughness, metallic
   and height together, so a rust patch is color brown + roughness 0.9 + metallic 0 + height 0.55 in one stroke.
3. height: 0.5 is the surface. Grooves, seams and scratches 0.3-0.45; rivets, welds and raised trim 0.6-0.8. The normal
   map follows automatically. Keep changes small; big shapes belong in the mesh.
4. texture_bake type=ao to fill the AO map; type=normal with high_poly to take detail from a sculpt instead of painting it.
Values that look right: painted metal is metallic 0 (the paint is not metal); bare steel 1 with roughness 0.25-0.5;
  rust and dirt are metallic 0, roughness 0.8+; wood 0.5-0.8; plastic 0.3-0.5; rubber 0.9; polished stone 0.1-0.2.
  Base colour between 0.04 and 0.95; bare metals are bright (0.5-1.0), charcoal is about 0.04. Vary roughness: worn
  edges and touched areas smoother, crevices rougher (noise on texture_fill varies roughness too).
Check: pbr_inspect returns pass/warn/fail per rule and a picture of every map plus the material on a lit sphere.
  Look at the sphere: highlights should break up across the surface, relief should read without looking like plastic.
Deliver: pbr_export (packing=orm for glTF and Unreal, DirectX normals for Unreal), or export_model .glb which
  carries the maps; save_blend packs them.
Images from files: material_set_texture connects any image to a channel; texture_height_to_normal turns a bump image
  into a normal map.""",

    "sculpting": """SCULPTING
1. Start from a block-out mesh with roughly even faces (voxel_remesh makes it even).
2. sculpt_stroke: points are world positions on the surface, radius and strength in meters/0-1. Large radius and low
   strength first (grab, clay_strips, inflate); small radius later (crease, pinch). smooth between passes.
3. Detail needs geometry: sculpt_dyntopo while shaping, or multires_setup for levels of detail on clean topology.
4. Mirror symmetric work with the stroke's symmetry option rather than stroking twice.
5. Check often with render_view mode=clay and normals from two views; restore a stroke that made it worse.
6. To use the sculpt in a game: build or decimate a low-poly, uv_unwrap it, texture_bake type=normal with high_poly.
engine=native needs Blender open with a 3D view; engine=numpy works in the background on existing vertices.""",

    "lighting_rendering": """LIGHTING AND FINAL RENDERS
1. lighting_preset (three_point for most subjects, studio_soft for even product shots, outdoor_sun for exteriors).
   It sizes itself to the objects. Add or adjust single lights with light_create and data_set.
2. camera_create view=three_quarter orthographic=false frames the model and becomes the scene camera. Lens 50-85 mm
   flatters objects; below 35 mm distorts. dof_distance adds depth of field.
3. A ground plane (create_primitive plane, scaled up) gives the subject a shadow to sit on.
4. render_settings: eevee for speed, cycles for accurate light (samples 64-256). Set resolution here.
5. render_final writes the image (or animation=true for a sequence or .mp4). Look at the result; if it is dark raise the
   preset strength or exposure, if washed out lower it.
6. world_set for a background colour or an HDRI file. Compositor effects: node_edit with compositor=true.
render_view is for quick looks while working and ignores the scene camera; render_final is the real output.
From environment artists: keep the sky's bright side and the sun lamp pointing the same way; use the AgX or Filmic view
transform (render_settings); a warm low sun with cool shadows reads as evening; mist and depth of field (focus on the
subject, f-stop 2-4) separate near from far; put the horizon on a third, not in the middle; clamp indirect light
(about 6-10 in Cycles) to kill fireflies; preview with few samples, final with many.""",

    "animation": """ANIMATION
1. frame_set frame_start, frame_end and fps (24 is standard; 48 frames = 2 seconds).
2. keyframe_insert with a list of {frame, value}. property is location, rotation_euler (degrees), scale, or any
   property path such as data.energy on a light or modifiers["Wave"].height.
3. interpolation: BEZIER eases in and out (default), LINEAR for constant speed, CONSTANT for instant switches.
4. See the motion: animation_contact_sheet renders chosen frames side by side and reports how far things moved.
   animation_info lists every curve and key.
5. Principles: key the extremes first, then breakdowns; ease into and out of holds; offset parts by a few frames so they
   do not all move at once; a bounce squashes at contact and loses height each time.
6. Constraints do work for you: constraint_add TRACK_TO keeps a camera on a subject, FOLLOW_PATH moves along a curve.
7. Shapes that change: shape_key add, then key data.shape_keys.key_blocks["Name"].value.
8. Output with render_final animation=true.""",

    "rigging": """RIGGING A CHARACTER OR MECHANISM
1. Mesh first: clean, scale applied, enough edge loops at every joint (three at elbows and knees).
2. armature_create with bones placed inside the mesh, head at the joint that rotates, tail toward the next joint.
   Parents before children; connect=true where the child starts at the parent's tail.
3. armature_bind method=automatic. Read the result: every bone should move some vertices and unweighted_vertices
   should be 0. If automatic fails, try envelope, or empty plus vertex_group for rigid parts (weight 1 to one bone).
4. Test by posing: pose_bone rotation_deg on each joint, render_view, look for collapsing or stray vertices, fix weights
   with vertex_group, then pose_bone reset.
5. Animate with pose_bone frame=N (keys the bone) or keyframe_insert with bone set. IK: constraint_add type=IK on the
   last bone of a chain with a target and properties {"chain_count": 2}.
Rigid machines need no weights: parent parts to each other with set_parent and animate the objects.
READY TO SHIP (rig_check measures this): joints at the real centre of rotation and inside the mesh, checked from the
side as well as the front (an elbow joint sits at the crease, not on the bulge); a slight bend in the rest pose of every
IK limb (a straight chain has no bend direction); left and right bones mirrored and named .L/.R; at most 4 influences
per vertex and weights summing to 1 (rig_check fix=true); no weight leaking across a gap (one thigh following the
other); armature and mesh at scale 1, never negative or uneven (uneven parent scale is shear, which Unreal rejects);
bind in a relaxed, symmetric pose and say which (T-pose: arms out, what Unity Humanoid expects; A-pose: arms 30-45
degrees down, better shoulders). Loops across a bend: 3 minimum (one at the pivot, one each side), 3-4 at a shoulder,
4-6 at an elbow for games, 6-8 for a hero; a 90-degree bend keeps 98% of its volume with 3 loops and 99% with 5, so more
buys nothing. Test every joint past its normal range (120 degrees shows what 30 hides). Faces: ARKit's 52 blendshapes are
the common vocabulary for face tracking. Web and AR: 4 weights per vertex, 254 bones at most.""",

    "physics": """PHYSICS
1. physics_add type=rigid_body_passive on the ground and anything static; rigid_body_active on what should fall or be hit.
   collision_shape: BOX or SPHERE are fast and stable; CONVEX_HULL for general shapes; MESH only for static concave colliders.
2. Cloth: a subdivided plane, physics_add type=cloth, pin_group for the vertices that hold it; colliders need type=collision.
3. simulation_run steps the frames in order and reports where each object ends and whether it came to rest.
   Objects must start apart: overlapping bodies explode on frame 1.
4. Look with animation_contact_sheet. Particles, hair and fluids: blender_search then operator_call and data_set.""",

    "video": """VIDEO EDITING AND CAMERA TRACKING
Editing (the video sequencer):
1. render_settings resolution and fps to match the footage. sequence_add each clip (movie, image, sound, color, text, scene).
   Higher channels cover lower ones; give each clip a start frame so they follow one another.
2. sequence_edit: split cuts a strip at a frame, trim changes its ends, move repositions it, delete removes it. For a
   crossfade, move the second strip so it overlaps the first on another channel, then action=crossfade. fade for fades
   to and from black or silence. effect for blur, glow and speed. set for volume, opacity, position and text.
3. sequence_info lists the timeline and its gaps; with frames to preview it renders them so you can look at the cut.
   Check a frame on each side of every cut and in the middle of every transition.
4. render_final with animation=true writes the edit (MP4 or image sequence). While strips exist it renders the edit,
   not the 3D scene; add the 3D scene as a scene strip to include it.
Camera tracking (matching a 3D camera to filmed footage):
1. motion_track load, then detect (lower threshold for more features; want 20+ spread over the frame).
2. track; then info: you need at least 8 tracks that last between the two solve keyframes.
3. solve with two keyframes far enough apart that the camera has clearly moved. An error under 1 pixel is good,
   under 0.3 excellent; above 3, delete short tracks and solve again.
4. setup makes the camera that follows the footage and returns the 3D points. Place models among those points.""",

    "effects": """HAIR, SMOKE, FIRE, LIQUID AND DRAWING
Hair, fur, grass: hair_create on the mesh. Start with count 500-2000 and children 10-50 rather than a huge count. Paint a
  vertex group (vertex_group) and pass it as the density group so it only grows where wanted. Check where the tips reach
  against the size you expect, then render_final. Style through properties (clumping, kink, roughness).
Smoke and fire: a box mesh as the domain, a small mesh inside it as the emitter. fluid_setup type=gas with flows and
  frames to measure; the smoke amount should grow and its height should rise frame by frame. Resolution 32 to test, 64+
  to finish. Fire: flow type fire or both. Then light it and render_final at a frame where there is smoke.
Liquid: fluid_setup type=liquid; the emitter mesh is the starting volume of liquid (behavior geometry) or a tap (inflow).
  Add the floor and walls as obstacles. The liquid's height range should fall and settle.
Cloth and rigid bodies: guide topic physics.
Drawing: grease_pencil_draw makes lines and filled shapes from world-space points; use it for 2D animation (one drawing
  per frame number), annotations and outlines. render_view shows it.
Geometry nodes (scattering, procedural shapes): node_edit on a geometry-nodes modifier; node_inspect to read back.""",

    "anything_else": """ANYTHING IN BLENDER THAT HAS NO DEDICATED TOOL
Every feature of Blender is reachable through four checked calls:
- blender_search "words": finds operators, node types, modifiers, constraints and tools by keyword.
- operator_describe then operator_call: run any command. Pass object and mode (EDIT, POSE...) so it has the context it
  needs. Commands from another editor (sequencer, graph, dope sheet, NLA, image, UV, node, clip) run in that editor
  automatically; name the editor when the automatic choice is wrong. Tools a person drags with the mouse (move, rotate,
  bevel...) work by number: pass the value arguments instead of dragging.
- data_describe then data_set / data_get: read or change any setting by path, e.g.
  objects["Cube"].modifiers["Bevel"].segments, scene.eevee.use_raytracing, materials["M"].node_tree.nodes["X"].inputs[0].default_value.
  data_describe with an empty path lists the top level; describe a collection to list its items.
- node_edit / node_inspect: build shader, geometry-nodes, world and compositor graphs node by node.
- addon_manage switches installed add-ons on (their commands then show up in blender_search); preferences reads and
  changes application settings for the session; render_settings can put Cycles on the graphics card.
Method: search, describe, change one thing, then look (render_view) or read back (data_get). Operators that run scripts
or touch files are refused on purpose; files go through save_blend, export_model, import_model,
texture_save and render_final, which make backups.""",

    "quality": """WHAT DONE MEANS
Run asset_check; every check should pass. It covers:
- Mesh: validate_mesh score 100, no non-manifold or loose geometry, no flipped normals, scale applied.
- Shape: silhouette_compare IoU >= 0.92 per reference view (when working from references).
- UVs: no overlap, nothing outside the 0-1 square, stretch ratio under about 3-4, even texel density.
- Surface: every mesh has a material; textures are not one flat colour and are saved; color_compare >= 0.9 with references.
- Budget: triangle count fits the target (game props: hundreds to a few thousand; hero assets up to tens of thousands).
- Presentation: render_final under lighting_preset from a three-quarter camera, looked at and judged.
Then save_blend and export_model. Report what was checked and anything that is still a warning.""",
}


def _check(checks, obj, name, status, detail, fix=None):
    checks.append({"object": obj, "check": name, "status": status, "detail": detail, "fix": fix})


@tool("asset_check")
def asset_check(a):
    objs = [o for o in core.get_objs(a.get("objects")) if o.type == "MESH"]
    if not objs:
        raise ToolError("NO_MESHES", "There are no mesh objects to check")
    checks = []
    budget = a.get("max_triangles") or (50000 if a["target"] == "game" else None)
    tris = 0
    mats, images = set(), set()
    validate = core.HANDLERS["validate_mesh"]
    for o in objs:
        n = o.name
        v = validate(core.validate(core.TOOLS["validate_mesh"], {"object": n, "max_report": 1}))
        pr = {k: d["count"] for k, d in v["problems"].items() if d["count"]}
        tris += sum(len(p.vertices) - 2 for p in o.data.polygons)
        broken = {k: c for k, c in pr.items() if k in ("non_manifold_edges", "loose_verts", "loose_edges", "zero_area_faces", "degenerate_tris", "duplicate_verts")}
        if broken:
            _check(checks, n, "mesh_health", "fail", "Broken geometry: %s" % broken,
                   "edit_merge_by_distance for duplicates; validate_mesh lists each element with coordinates")
        else:
            _check(checks, n, "mesh_health", "pass", "No non-manifold, loose, duplicate or degenerate geometry")
        if pr.get("boundary_edges"):
            _check(checks, n, "watertight", "fail" if a["target"] == "print" else "warn", "%d open boundary edges" % pr["boundary_edges"],
                   "edit_fill or edit_bridge closes holes" if a["target"] == "print" else "Fine for open shapes such as planes and shells")
        if pr.get("flipped_normals"):
            _check(checks, n, "normals", "fail", "%d faces point inward" % pr["flipped_normals"], "edit_normals action=recalculate")
        else:
            _check(checks, n, "normals", "pass", "Faces point outward")
        un = v.get("unapplied") or {}
        if un.get("scale"):
            _check(checks, n, "scale_applied", "fail", "Object scale is not 1", "apply_transforms object=%s scale=true" % n)
        else:
            _check(checks, n, "scale_applied", "pass", "Scale is applied")
        if pr.get("ngons"):
            _check(checks, n, "ngons", "warn", "%d faces have more than four sides" % pr["ngons"],
                   "Fine on flat caps; elsewhere edit_convert_faces to triangles or quads")
        dims = o.dimensions
        if max(dims) < 0.001 or max(dims) > 1000:
            _check(checks, n, "real_size", "warn", "Largest side is %.4g m" % max(dims), "Check the units; set_transform or reference_calibrate")
        has_uv = bool(o.data.uv_layers)
        slots = [m for m in o.data.materials if m is not None]
        mats.update(m.name for m in slots)
        img = tex.base_image(o) if slots else None
        need = "fail" if a["needs_texture"] else "warn"
        if not slots:
            _check(checks, n, "material", need, "No material", "material_create with object=%s, or texture_create" % n)
        else:
            _check(checks, n, "material", "pass", "Materials: %s" % [m.name for m in slots])
        if not has_uv:
            _check(checks, n, "uvs", need if (a["needs_texture"] or img) else "warn", "No UV map", "uv_unwrap object=%s" % n)
        else:
            tm = tex.texel_map(o, 256, 256)
            st = tex.uv_stats(o, tm, 256, 256)
            issues = []
            if st["overlap_fraction"] > 0.02:
                issues.append("%.0f%% of the UVs overlap" % (st["overlap_fraction"] * 100))
            if st["out_of_bounds_loops"]:
                issues.append("%d UV corners lie outside the 0-1 square" % st["out_of_bounds_loops"])
            if st["stretch_ratio"] > 4:
                issues.append("texel density varies %.1fx across the surface" % st["stretch_ratio"])
            if st["unmapped_triangles"]:
                issues.append("%d triangles have no UV area" % st["unmapped_triangles"])
            if issues:
                _check(checks, n, "uvs", "warn", "; ".join(issues), "uv_unwrap object=%s method=smart_project (apply scale first)" % n)
            else:
                _check(checks, n, "uvs", "pass", "No overlap, inside 0-1, even density (%.0f px/m at 1024)" % (st["texel_density_px_per_m"]["median"] * 4))
        if img is not None:
            images.add(img.name)
            arr = tex.read(img)
            if arr[..., :3].reshape(-1, 3).std(axis=0).max() < 0.01:
                _check(checks, n, "texture", "warn", "Texture %r is one flat colour" % img.name, "texture_fill, texture_paint or texture_project")
            elif not (img.packed_file or (img.filepath and not img.is_dirty)):
                _check(checks, n, "texture", "warn", "Texture %r is painted but not saved" % img.name, "texture_save image=%s (save_blend also packs it)" % img.name)
            else:
                _check(checks, n, "texture", "pass", "Texture %r, %dx%d, saved" % (img.name, img.size[0], img.size[1]))
        elif a["needs_texture"]:
            procedural = any(m.use_nodes and any(x.type.startswith("TEX_") for x in m.node_tree.nodes) for m in slots)
            if procedural:
                _check(checks, n, "texture", "warn", "Procedural material only; it will not export as an image", "texture_bake type=color")
            elif slots:
                _check(checks, n, "texture", "warn", "Flat-colour material, no texture", "texture_create object=%s if it should be textured" % n)
    if budget:
        if tris > budget:
            _check(checks, None, "triangle_budget", "fail", "%d triangles, budget %d" % (tris, budget), "modifier_add type=DECIMATE, or model with fewer segments")
        else:
            _check(checks, None, "triangle_budget", "pass", "%d triangles, budget %d" % (tris, budget))
    fails = [c for c in checks if c["status"] == "fail"]
    warns = [c for c in checks if c["status"] == "warn"]
    score = max(0, 100 - 15 * len(fails) - 4 * len(warns))
    order = {"fail": 0, "warn": 1, "pass": 2}
    checks.sort(key=lambda c: order[c["status"]])
    return {"ready": not fails, "score": score,
            "summary": "%d failed, %d warnings, %d passed" % (len(fails), len(warns), len(checks) - len(fails) - len(warns)),
            "checks": checks, "totals": {"objects": len(objs), "triangles": tris, "materials": len(mats), "textures": len(images)}}


GUIDES["realism"] = """MAKING IT LOOK REAL (what separates a photograph from a 3D model)
The defaults already do most of it; do not turn them off without a reason.
- Real size and real proportions. Model in meters at the real size (subject_facts gives typical sizes); for people
  heads_tall=7.5, for animals the species preset. Oversized eyes, heads, knobs or wheels read as a toy at once.
- No perfectly sharp edges: real edges are rounded and catch a thin highlight. bevel_hard_edges on every hard part;
  kits do it themselves.
- Real materials, not flat colour. material_preset gives physically based surfaces with the imperfections real
  objects have: smudged gloss, fine scratches on metal and paint, a little grime where parts meet (pristine=true removes
  them for a showroom-new object). apply_wear adds age: worn edges, dust and rust. Keep colours off pure black and
  pure white, and metal either metal or not (material_audit checks the numbers).
- Seams and panel lines. Real products are assembled from parts: cut_details presses panel gaps, door lines, vents and
  screw holes into the surface; surface_pattern adds fine grain, knurling or fabric weave to the normal map.
- Lights off in daylight. Lamps, screens and car lights glow only when switched on; an emissive part in a daylight
  photograph looks fake (create_vehicle light_glow=0 is the default).
- Animals: create_creature quadruped grows real strand fur (fur=true, the default), coloured from the coat and
  markings, with clear-cornea eyes. Never paint fur on a bare skin for a realistic animal.
- People: create_character heads_tall=7.5 builds a real adult body (ribcage, shoulders, chest, arm and leg muscle
  masses joined smoothly, a relaxed bent elbow, hands with fingers and thumb), the head from its anatomy, life-size
  eyes under eyelids, shaped lips, tapered strand hair, and clothes that hang like cloth with clean hems; keep
  max_tris at 40000 or more so the body and face survive.
- Vehicles: create_vehicle has door shut lines, a shoulder line with the glass set inboard of it, sides that tuck
  under to the sill, glass that reflects, and lamps with chrome reflectors. Add badges and trim with surface_panel.
- The picture: studio_shot (look=photo, the default) renders like a product photograph: Cycles on the graphics card,
  a real studio environment, strip softboxes and black flags that chrome, glass and paint reflect as crisp light
  and dark bands (seen only in reflections), film-like colour and a lens aperture. environment=
  courtyard, forest, city, interior, sunset and others put the subject outdoors or indoors.
- Judge it as a photograph: open the studio_shot picture and ask what gives it away (a flat colour, a sharp edge, a
  missing seam, a glowing lamp, a plastic sheen, a cartoon eye, a floating part). Fix the biggest one and shoot again.
"""

GUIDES.update({
    "topology": """TOPOLOGY THAT HOLDS UP (topology_report measures all of this)
- Purpose decides the rules. subdivision (a Subdivision modifier): over 98% quads, edge loops that follow the form,
  no 6+ edge poles on curved areas (they pinch), poles parked on flat areas or hidden in corners.
  animation (an armature): the same, plus at least 3 loops around elbows, knees and shoulders, loops around eyes and mouth.
  game: triangles are fine, the budget is what counts (prop 1-5k, hero 10-30k, character 20-60k on PC).
  print: one closed, manifold solid, no zero-thickness walls, nothing under the printer's minimum wall (about 1 mm).
  render: anything that shades cleanly; bevels and weighted normals matter more than quads.
- Even density: neighbouring faces within about 2x of each other's size; a sudden jump shows as a crease under subsurf.
- Supporting loops (or a Bevel with 2-3 segments, or creases) keep subdivided corners crisp; without them they melt.
- Thin parts need at least 2 loops across their width to bend or subdivide without collapsing.
- Texel density: about 512 px per meter for hero props seen close, 256 for scenery; keep it even across an asset.
- Numbers that separate good from poor: irregular vertices (not 4 edges) under 3% excellent, over 12% poor; quads with
  aspect 1-4 and corner angles 45-135 degrees; density follows curvature (more loops where the form turns, few on flat
  areas); faces and heads get 2-4x the density of the body; at least 3 loops round every bending joint.
- A round part needs enough sides to stay round at its size on screen: about 24-32 sides for a part that fills the
  frame, 8-12 for one far away; a bevel or weighted normals smooth the rest.
CHECK: topology_report purpose=... after blockout of anything you will subdivide or rig; fix poles before details.""",
    "pbr_values": """MATERIAL VALUES THAT LOOK REAL (material_audit checks all of this; fix=safe repairs the numbers)
- Base colour is reflectance, not paint seen under light. Non-metals: sRGB 30-240 (strict 50-240). Coal and black
  rubber are about 30-50, fresh snow about 240. Pure black (0) and pure white (255) do not exist.
- Metals: metallic 1 and base colour sRGB 180-255 (iron 196, aluminium 233, gold 255/226/155, copper 250/208/192).
  Dark metal is a non-metal look: use rough metal or a dark coating (a non-metal layer) instead.
- Metallic is 0 or 1. Between is only for blends (dust on metal, chipped paint), driven by a mask.
- Car paint: metallic 0 with a Coat layer (coat 1, coat roughness 0.03). Glass: transmission 1, roughness 0-0.05.
- Roughness (typical): chrome 0.05-0.15, polished plastic 0.2-0.35, painted metal 0.3-0.5, rubber 0.5-0.6,
  skin 0.55-0.7, wood 0.5-0.8, concrete 0.8-0.95, fabric 0.8-0.95. Never leave everything at 0.5.
- Roughness should vary across a surface (smudges, wear, edge polish): surface_pattern, apply_wear, or a noise.
- Use few colour families (3-4 main plus accents); value contrast reads before hue.""",
    "proportions": """PROPORTIONS (proportion_check measures head count and the eye line)
- Head count (height in heads): realistic adult 7-7.5, heroic 8, fashion 9, stylised 4-6, chibi 2-3, child 5-6.
- Eyes sit at half the head height (from chin to crown) on a realistic head, lower (0.45-0.7 up) on stylised ones.
  The gap between the eyes is one eye width. The ears span from brow to nose base.
- The body halves at the crotch; elbows at the waist; fingertips at mid-thigh; the shoulders are about 2 heads wide
  on a man, slightly less on a woman. Knees sit halfway between hip and heel.
- Stylisation exaggerates on purpose: bigger head and eyes, smaller nose and mouth, simpler hands. Pick one style and
  keep every part in it.
- Animals: measure the body in head lengths too; the eye sits about a third down the head on a predator, wider apart
  and higher on prey; legs fold at the same joints as ours (the "backward knee" is the ankle).
- Props: real sizes first (a door 2.0-2.1 m by 0.8-0.9 m, a seat 0.45 m high, a table 0.72-0.76 m, a step 0.17-0.19 m).
CHECK: proportion_check style=... at blockout for any figure; fix the head before modelling the face.""",
    "presentation": """PRESENTING THE MODEL (render_audit checks the frame, exposure and separation)
- Frame: the subject fills 55-75% of the frame's long side, at least 5% margin on every edge, a little more room in
  the direction it faces, the centre of mass near a third line. Three-quarter view: 30-45 degrees round, 10-25 degrees
  above for products, at centre height for vehicles and figures. Lens (35 mm equivalent): products 70-135 mm,
  characters 50-105, vehicles 50-200 (camera low, about hub to headlight height), interiors and buildings 18-50 with
  the camera level (shift, not tilt) at 1.5-1.6 m. Under 50 mm on a small object distorts it (shot_check).
- Light: key light 15-45 degrees off the camera and above; fill on the other side at 1/2 to 1/4 of the key
  (moody: 1/8); a rim light behind to separate the outline. lighting_preset preset=three_point does this.
- Exposure: no large blown-out or crushed areas; the subject's middle tones sit around the middle of the range.
  Use the camera's exposure, not brighter lights, when everything is too dark.
- Background: a soft gradient or seamless sweep in a value that contrasts with the subject (dark subject, lighter
  ground). A contact shadow anchors it to the floor.
- Detail reads at the size it is shown: check details at the final picture size, not zoomed in.
- A turntable turns the model under fixed lights (turntable does): the highlights travelling over the surface show the
  curvature. Turning the camera instead moves the light with it and the form stops reading. 6-12 seconds is enough.
- Keep one light rig across the whole set so the viewer reads form, not lighting changes; never hide weak form under
  moody light, and always include the clay render even when it is unflattering.
- Colour: AgX view transform for beauty renders (highlights roll off), Standard for flats and texture sheets. Light
  bounces 8+ (glass needs 12 transmission bounces); noise threshold 0.01 with denoising for finals.
- Focus: set the focus distance on the subject (the default blurs everything small); f/2.8-5.6 for close-ups of a
  part, f/8 or no depth of field when the whole object must be sharp.
- Show the craft, not just a beauty shot: clay (form), wireframe (edge flow), colour flats, a close-up of the best
  detail, a scale reference and a 6-12 s turntable (breakdown_sheet, turntable). Judge materials under three lights
  (lookdev).
CHECK: shot_check before rendering, render_audit after, and open the picture.""",
    "nature_and_cities": """NATURE AND BUILT SCENES (generators make these in one call each)
- create_terrain: hills, mountains, plateau or dunes, eroded so valleys connect; slopes over about 35 degrees show
  rock, flat ground grass, high level ground snow on mountains. Scale it to the scene first, then scatter.
- create_rock: boulders, flat slabs, tall stones and chunks that rest on a face with a contact patch. Use several
  seeds and sizes; nature never repeats one rock.
- create_tree: oak, birch, pine, spruce, palm, bush, dead. Mix species and sizes; trees in groups with gaps.
- scatter_on_surface: rocks, plants and props on terrain by slope and facing; vary size 0.7-1.3x and turn.
- create_building: house, apartment, shop, tower, warehouse with floors, windows, roofs; a street is a row of
  different seeds and types with consistent floor heights (3.0-3.6 m per floor).
- create_cable: power lines, ropes and string lights with a real sag between points or objects.
- apply_wear: edge wear, dirt in cavities and near the ground, dust on top faces, rust on metal: after materials,
  before the final render. Everything that has been used shows some wear; nothing is spotless.
- Composition: foreground, middle ground and background; big shapes first, small scatter last; one focal point.""",
})


GUIDES.update({
    "craft": """WHAT GOOD MODELLING LOOKS LIKE (craft_review scores all of this in one call)
Experienced artists judge a model in this order, and so does craft_review (weights out of 100):
1. Silhouette (15). The shadow alone says what it is. Parts stick out, gaps go through, the width changes along the
   length; a blob or a plain box outline reads as nothing. Check from 8 sides and at thumbnail size (silhouette_read);
   put the hero camera on the three-quarter side where the outline says most.
2. Proportion and real scale (15). Build at real size in metres from the first block (scale_check): a door 5% too
   wide already reads wrong, and a model in centimetres breaks lights, bevels and textures. Real sizes: guide real_world.
3. Edges (10). Nothing manufactured or natural has a perfectly sharp edge. Bevel every hard edge, sized to the part:
   about 0.5-3% of the smallest side, never over half the wall, in 2-3 distinct widths across an assembly, 2-3 segments
   so the edge catches a soft highlight (bevel_audit, clean_stack).
4. Detail (15). Big, medium and small forms (roughly 70/20/10 of the attention), each tier 3-5x smaller than the one
   above, and calm areas left between details (25-30% of a surface quiet). Detail clusters where function puts it:
   around joints, openings, controls and edges, not sprinkled evenly (detail_hierarchy, part_read_check).
5. Materials (15). Physically plausible values (guide pbr_values), roughness that varies, one main colour, one
   secondary and an accent, light/middle/dark values at least 0.4 apart, neighbouring parts told apart by value or
   shine (material_audit, palette_check). Wear goes where use puts it: edges, handles, the ground line, cavities.
6. Construction (10). It could be built: walls with real thickness (plastic 1.5-3 mm, sheet metal 0.8-3, glass 3-12,
   wood panels 12-25), parts that meet instead of floating, fasteners and seams that say how it goes together, legs
   that reach the floor, a centre of mass over the footprint (thickness_check, stability_check, add_fasteners).
7. Topology and delivery (10). Clean for its use (guide topology), applied scale, named parts, a modifier stack in
   order, flat faces that shade flat, UVs without stretch (topology_report, delivery_check, clean_stack).
8. Presentation (10). A three-quarter view on a moderate telephoto, key-fill-rim light with a 2:1 to 4:1 ratio, no
   clipping, a background that separates the outline, contact shadows, plus clay, wireframe and a scale reference
   (shot_check, render_audit, breakdown_sheet, lookdev, turntable).
THE SAME REVIEW ON THE SIX AXES studios use (rate each 1-5; craft_review gives the ratings): form (silhouette,
proportion, structure), topology, surface (UVs, texel density, PBR values), technical fit (scale, pivot, budget,
transforms), readiness (rig, LODs, names, hierarchy) and presentation. 5 better than the brief, 4 no notes, 3 ships with
small notes, 2 a flaw a reviewer will catch, 1 unusable. Below 3 on any axis: not done. Below 3 on form: start again
from the blockout; detail never rescues bad form (about 80% of the work is silhouette, proportion and major form).
TESTS TO RUN BY EYE: fill the model black and shrink it to about 128 px: can you still tell what it is? Flip it upside
down: now you judge shape, not subject. Check landmarks, not areas (on a head the brow, eye, nose and mouth lines; on a
prop the axis of each mass). Big, medium and small masses must differ in size; equal masses look assembled. Each form
peaks in its middle and fades to its edges. Tertiary detail must vanish at thumbnail size; if it shows, it is too strong.
TURNING VAGUE NOTES INTO FIXES: "looks CG" = edges too sharp, no micro variation, perfect symmetry; "looks flat" = weak
silhouette or even lighting on a form with no variation; "something is off" = one landmark in the wrong place; "looks
noisy" = tertiary detail too strong for the shot size; "looks plastic" = roughness or metalness wrong, or no variation.
THE LOOP: name the one weakest thing, fix only that, check it passed and that nothing else broke (craft_review focus).
When the numbers pass but the render looks wrong, trust the render.
HOW THE WORK FEELS WHEN IT GOES WELL: big shapes first and judged in clay before any detail; every stage checked
from several angles and at the size it will be seen; detail added only where it explains the object; materials
judged under more than one light; the final picture made to show the craft, not hide it.
WORKFLOW: requirements -> blockout at real size (scale_check) -> silhouette_read -> primary forms -> secondary
(panels, seams, parts) -> tertiary (fasteners, vents, text) -> clean_stack -> materials (material_audit, palette_check)
-> wear -> craft_review until nothing high or medium is left -> studio_shot -> shot_check -> breakdown_sheet.""",
    "game_pipeline": """HOW A GAME ASSET IS MADE (the studio order; each stage freezes what the next builds on)
An asset is finished when it works in the game, not when it looks good in a viewer. A change at blockout costs minutes,
at the high-poly hours, after texturing days, once placed in levels weeks.
0. BRIEF: purpose, camera distance, real size in cm, budgets (triangles, texture sets and size, materials, LODs, bones),
   collision, engine. Put the budget in the name: Crate_1200tri_2K.
1. BLOCKOUT at final size next to a person (create_character height=1.8 as the placeholder human; game grids: Unreal
   player 192 cm, doors 200-220 cm, cover 96-110 cm, steps 15-20 cm). Silhouette at 128 px (silhouette_read), pivot at
   the functional point (props bottom centre, doors at the hinge at floor height, wheels and fans at the centre of
   rotation, weapons at the grip), modular pieces as multiples of one grid (a 4 m wall tiles with a 2 m one; 3.5 m
   leaves gaps), function tested (cover height, walk-through, room for the animation). Size, footprint and pivot are now
   frozen.
2. HIGH-POLY: bevels on every hard edge (1-3 mm hand-sized, 3-10 mm furniture, 10-30 mm architecture), thickness on every
   plate, no detail smaller than one texel (at 512 px/m a texel is 2 mm), no undercuts the bake cannot see, separate
   parts for eyes, teeth, hair, glass, moving parts and emissive bits. Names end _high to match _low.
3. LOW-POLY: match the silhouette with as few edges as possible; quads where it deforms (95% on organic meshes), triangles
   fine on flat or hidden faces, no concave n-gons, no zero-area faces; cylinders 12-24 sides; bake screws, do not model
   them; a modular wall 300-2000 triangles. Fortnite prop budgets: small 400-1200, medium 900-4000, large 2500-9000;
   nothing over 20k vertices without LODs. Loops at joints (3+ per bend), the middle loop on the joint axis.
4. UVs (uv_check): seams at every hard edge, material breaks, panel lines, undersides; straight strips over many small
   islands; even texel density (first person 1024 px/m, third person 512, top-down 256; consistency beats the value);
   padding 2 px at 256, 4 at 512, 8 at 1K, 16 at 2K, 32 at 4K; inside 0-1 (UDIM: inside one tile); UV1 for lightmaps
   unique and inside 0-1. Freeze the UVs before the bake.
5. BAKE (texture_bake): high and low at the same place and scale, transforms applied, names matched; test at 512 first;
   cage just outside the high-poly, rays as short as works; padding/dilation filled. Debug order: transforms, names,
   cage, distance, UV split, padding, colour space. A flat area of a normal map reads RGB 128,128,255.
6. TEXTURE: base colour has no baked light, darks above sRGB 30-50, brights below 240, raw metal 180-255; metallic 0 or 1;
   roughness varies; colour maps sRGB, every data map linear (packing is per texture, so pack only linear maps: ORM =
   R occlusion, G roughness, B metallic for Unreal and glTF; Unity URP R metallic, G occlusion, A smoothness).
   Memory: BC1 colour 0.5 byte/px, BC5 normal and BC7 packed 1 byte/px, plus a third for mips: a 2K BC1 map is 2.7 MB,
   a 4K three-map set about 53 MB. Never BC1 on a normal map. Power-of-two sizes (Unreal pads a 513 map to 1024).
7. RIG (characters, rig_check): 4 influences (Unity default; Unreal 4 or 8), weights normalised and small ones pruned,
   rigid parts on one bone, root at the origin, bone names stable once animation starts, test at extremes (elbow 120
   degrees, arm overhead, knee to chest). Unity Humanoid needs at least 15 bones.
8. ENGINE (delivery_check engine=unreal|unity): units (Unreal 1 unit = 1 cm, Z up; Unity 1 m, Y up), MikkTSpace tangents,
   normal-map green (Unreal and Substance DirectX, Blender OpenGL), smoothing 180 degrees for a baked mesh in Unity.
   LODs: each about half the last (lod_generate), same pivot and bounds. Collision (collision_generate): primitives for
   crates and doors, convex hulls for rocks, 10 or fewer hulls; Unity convex colliders 255 triangles; never the render
   mesh. Names (Unreal): SM_ static, SK_ skeletal, M_/MI_ material, T_ texture; UCX_/UBX_/USP_/UCP_ + mesh name for
   collision. Sockets (socket_add) at the attachment pivot, named for what attaches.
9. SHIP: asset_card writes the readme (budgets and actuals, sockets, open items, sources). Review in the engine at the
   gameplay camera, near and far, under the level's light; a viewer render proves nothing about scale, pivot, colour
   space or cost.
FAILURES THAT PASS REVIEW AND REACH THE GAME: mixed texel density, wrong colour space, too many materials (each is a draw
call), missing LODs, render mesh as collision, hard edges without a UV split, no padding (seams at distance), a socket
left at the origin, non-power-of-two textures, bones renamed after animation.""",
    "printing": """3D PRINTING (print_check runs these in the order a slicer does)
A print and a game asset follow opposite rules: the mesh must be closed and solid, topology does not matter, UVs do not
matter, detail must be real geometry, sizes are exact millimetres. Never send a game mesh to a printer unrepaired.
1. WATERTIGHT: every edge shared by exactly two faces, no pinched vertices, no internal walls, all normals outward
   (positive volume), no zero-area or duplicate faces, no self-intersection (union overlapping parts first). Repair
   order: merge doubles, delete degenerate faces, fill holes, recalculate normals outward, check volume, slice a layer.
2. WALLS (minimum where supported / free-standing; design 20% above): FDM 0.8 / 1.0 mm, SLA 0.5 / 1.0, SLS 0.8 / 1.0,
   MJF 0.7 / 1.0. FDM also wants about 4x the layer height.
3. FEATURES: smallest detail FDM 0.4 mm, SLA 0.06-0.2, SLS 0.5-0.76, MJF 0.5, PolyJet 0.3. Raised text and pins below
   that vanish or snap.
4. CLEARANCE between parts: snap fits 0.5 mm (FDM) or 0.3 (SLA, SLS, MJF); sliding fits per side FDM 0.2-0.3, SLA
   0.125-0.2; moving parts printed in place at least 0.3 (FDM), about 0.7 (MJF). Printers are accurate to about 0.2 mm
   whatever their resolution. Tolerance: FDM and SLA about +-0.5%, SLS and MJF about +-0.3%.
5. OVERHANGS: up to 45 degrees from vertical print clean on FDM and SLA; beyond that they need support. Chamfer instead
   of a flat overhang, turn round holes into teardrops, split the part, or rotate it. SLS and MJF need no supports
   (the powder holds the part) but need escape holes in hollow parts: SLA and SLS about 3.5 mm, MJF about 3 mm.
6. STRENGTH: layers are the weak plane (an upright PLA bar breaks at about 36% less force). Put the load along the
   layers; print snap arms flat (in XY), never standing; snap arms at least 5 mm wide with a root fillet of at least
   half the arm thickness; round inside corners of loaded parts.
7. UNITS: model in millimetres-true sizes. STL carries no units (the slicer assumes mm: the classic 25.4x or 1000x
   error); 3MF records millimetres; keep the CAD or .blend master. Raise tessellation on curves before exporting (a
   coarse sphere prints faceted).
CHECK: print_check process=... until nothing high is left, then export_model format=stl or 3mf, then look at the slicer
preview for empty layers and stray shells, and print one test part before a batch.""",
    "real_world": """REAL SIZES (metres unless marked; scale_check knows about 75 kinds of object)
FURNITURE: dining chair seat 0.43-0.48 high, 0.40-0.50 deep, back top 0.80-0.95; armchair seat 0.38-0.45; bar stool
0.71-0.76 (counter stool 0.61-0.66); dining table 0.72-0.76 high, 0.60 x 0.40 per diner, 0.25-0.30 from seat to top;
desk 0.72-0.76 x 0.60-0.80 deep; coffee table 0.40-0.50; kitchen counter 0.90 (0.85-0.92) x 0.60-0.65 deep, plinth
0.10-0.15, wall cabinets 0.45-0.60 above it and 0.30-0.35 deep; sofa seat 0.40-0.47, depth 0.85-1.00, arms
0.55-0.65; bed 0.90-2.00 wide x 1.90-2.10 long, mattress top 0.45-0.60; wardrobe 0.55-0.65 deep, 2.0-2.4 high;
shelves 0.25-0.35 apart, boards 18-25 mm, a 19 mm wooden shelf spans at most 0.8-0.9 m. Legs 30-50 mm square,
tabletops 25-40 mm, set in 30-100 mm from the edges.
BUILDINGS: interior door leaf 0.76-0.93 x 1.98-2.04, 35-45 mm thick (front doors 0.90-1.00 x 2.03-2.10); door handle
0.90-1.05 up; switches 1.05-1.20; ceilings 2.4-2.7 (offices 2.7-3.5); floor to floor 2.8-3.2; window sills 0.80-1.00,
heads in line with the door heads (2.0-2.1); walls: stud 0.10-0.15, exterior 0.25-0.40; skirting 70-150 mm.
STAIRS (US code): riser at most 196 mm (comfortable 160-180), tread at least 254 mm (comfortable 270-300), 2 risers + 1
tread = 0.60-0.65, risers within 10 mm of each other, headroom 2.0, width at least 0.91. Handrail 0.86-0.97 above the
nosings, 32-51 mm across. Guards 0.91 (homes) to 1.07 (public), gaps that stop a 100 mm ball.
HANDS AND HANDLES: a power grip is 30-40 mm across (30 minimum, 50 maximum), at least 100-120 mm long; pull bars 10-16
mm standing 30-50 mm off the surface; tool handles 25-35 mm; frequently used controls 0.8-1.2 m above the floor.
KITCHEN AND SMALL THINGS: dinner plate 0.25-0.28; mug 80-90 dia x 90-100 high, wall 3-5 mm; glass 65-80 x 100-150,
wall 2-3 mm; wine bottle 75 x 300-330; can 66 x 122; fork 190-210, table knife 220-240; book 110 x 180 to 150 x 230;
phone 145-165 x 70-78 x 7.5-9 mm; laptop 300-360 x 200-250 x 15-25 mm; keys 19 mm apart.
PEOPLE: adults 1.51-1.88 (5th-95th percentile), eyes 0.12 below the top of the head, shoulders 0.40-0.50; hand 0.17-0.21
long (about 0.8 of the head height, as long as the face); seat height is set by the knee-pit height 0.36-0.50.
VEHICLES: compact car 3.9-4.3 long, 1.70-1.80 wide, 1.4-1.5 high, wheelbase 2.5-2.65, clearance 0.13-0.17; sedan 4.6-4.9;
SUV 4.6-5.0 x 1.85-2.0 x 1.65-1.80; passenger tyres 0.62-0.70 across (SUV 0.75-0.80), 185-255 mm wide; car panel gaps
about 3-5 mm; bicycle wheels about 0.68-0.70.
HARDWARE (ISO): socket cap screw heads M3 5.5 mm, M4 7, M5 8.5, M6 10, M8 13, M10 16 (head height = the size);
hex bolts across flats M6 10, M8 13, M10 16, M12 18; nuts about 0.85-0.9 x the size thick; washers 2 x the size across;
rivets 2.4-6.4 mm with heads twice that; screws 40-100 mm apart along a seam; hinges 89-102 mm tall, 2 per door up to
1 m, 3 up to 2 m.
WALLS AND SHEETS: moulded plastic 1.5-3 mm (thin packaging 0.8-1.2, outdoor 4), ribs 40-60% of the wall, draft 0.5-2
degrees; sheet metal 0.5-3 mm, inside bend radius about 1x the thickness, holes at least 2.5x the thickness plus the
bend radius from a bend; glass 3-12 mm (windows 4-6, tabletops 8-12, glassware 1.5-3); wood panels 12-25 (back panels
3-6); upholstery fabric 0.5-1.5, leather 1-2.
EDGES: moulded plastic outside corners 0.5-3 mm; machined metal 0.2-1 mm; cast metal 1-3; sheet metal outside radius =
inside + thickness; wood 1-3 (eased edges 2-6); stone and concrete 3-10; glass 0.5-1.
GAPS: electronics seams 0.2-0.5 mm; moulded parts 0.3-1.0; cabinet doors 2-3 mm; tile grout 2-4 mm.
GAME KITS: a 1, 2 or 4 m grid (pieces whole multiples of it, pivots on a corner), about 80% of a texture for tiling
surfaces and 20% for trims, even texel density (512 px/m props, 1024 hero).""",
    "delivery": """DELIVERING AN ASSET (delivery_check finds what a buyer, a rigger or an engine trips over)
- Units metric, unit scale 1; scale and rotation applied (apply_transforms) before bevels, UVs and export; no negative
  scale (it flips normals in engines).
- Names say what parts are (Body, Lid, Handle_L), with suffixes engines read: _LOD0/_LOD1, UCX_<name>_00 for collision.
- Origin at the bottom centre for props (they drop onto the floor), at the hinge or axle for moving parts.
- Modifier order: booleans, bevel (angle-limited, 2-3 segments, harden normals), mirror and array, subdivision,
  triangulate, smooth by angle, weighted normals last (clean_stack sets this up).
- Shading: flat faces must shade flat. Plain smooth shading on a hard-surface mesh smears dark gradients across panels:
  use smooth by angle (about 30 degrees) with weighted normals, or support loops.
- Geometry: closed where it should be, no loose vertices, no hidden inner faces, no duplicate vertices (merge by distance
  about 0.0001 m), no faces smaller than they can be seen.
- Budgets (triangles): small props 0.5-3k, hero props 5-20k, vehicles 10-50k, PC characters 20-80k, mobile far less
  (and under 65,535 vertices per mesh). LODs at about 50%, 25% and 10% (lod_generate); keep the silhouette edges.
- Collision: a few convex hulls (collision_generate), boxes for crates, never the render mesh.
- UVs: no overlap unless mirrored on purpose, inside 0-1, stretch under about 15%, seams on hard edges and hidden
  sides, padding 4 px at 512, 8 at 1K, 8-16 at 2K, 16-32 at 4K; colour maps sRGB, all data maps Non-Color.
- Textures saved next to the file (texture_save) or packed; no missing images.
- Export: export_model glb for the web and most engines, fbx for Unreal and Unity rigs; check the file in a viewer.
- Name the destination first; it decides what good means. Games want the triangle budget, UVs, LODs and a rig; film
  wants deformation, subdivision and clean UVs; web and AR want a small file, one material and real scale; printing wants
  a closed solid (guide topic=printing).
- Budgets are per frame, not per asset: Unreal mobile 500k triangles and 700 draw calls per view; Quest 2 0.75-1M
  triangles and 80-200 draw calls; Quest 3 1.3-1.8M and 200-300; PC VR 1-2M and 500-1000. Per asset (PC / mobile): hero
  character 30-100k / 10-30k, supporting 15-40k / 5-10k, small prop 500-5000 / 100-1000, medium prop 2-15k / 300-3000,
  large prop or vehicle 10-50k / 2-15k. Halve per LOD (100, 50, 20-25, 10%; switch at about 75, 50, 25% screen size).
  Spend triangles on the silhouette; count after triangulation (hard edges and UV seams split vertices).
- Draw calls cost more than triangles: aim for one material per asset (a trim sheet or atlas for many surfaces), merge
  parts that share a material and do not move separately, one tinted material instead of colour variants.
- Textures: colour maps sRGB, every data map (roughness, metallic, normal, height, masks, AO) Non-Color. Power-of-two
  sizes so mipmaps exist. Pack occlusion, roughness and metallic into one ORM map. A 2K map costs about 21 MB raw with
  mips, about 5 MB as BC7; texture memory runs out before triangles. Normal maps: tangent space, OpenGL green-up for
  glTF and Blender (flip green for DirectX engines), baked from the same normals the engine uses; every hard edge needs a
  UV seam or the bake shows black lines.
- Texel density even across the asset: first person 1024 px/m, third person 512, top down 256; 512 is a good minimum
  for props.
- Web and AR (glTF/GLB, metres, Y up, triangles only): under 100k triangles (30-50k ideal), at most 10 materials, 2048
  px textures, one UV map, 4 bone weights, about 10 MB for Scene Viewer; Apple Quick Look under 100k vertices, 200
  parts, 25 MB. Web hero assets aim for 2-5 MB: Draco or Meshopt for geometry, KTX2 for textures. Do not bake a ground
  shadow; the viewer draws its own.
- Axes: Blender is Z up, -Y forward, right-handed; glTF Y up; Unreal Z up, left-handed, 1 unit = 1 cm; Unity Y up,
  left-handed, 1 unit = 1 m. Let the exporter convert; never pre-rotate meshes.
- Pivots: props bottom centre on the ground, characters between the feet, vehicles centre of the wheelbase at the
  ground, wall-mounted things on the back face at the mount point, moving parts at the hinge.
- Names: letters, digits and underscores only, one pattern for the whole set (SM_ static mesh, SK_ skeletal, M_
  material, T_ texture in Unreal); no leftover hidden meshes, cameras or empties in the export; one asset per file.
- Collision: boxes, spheres and capsules first, convex hulls for most props (Unreal UCX_/UBX_/USP_, hull vertices 16;
  Unity convex colliders at most 255 triangles), a triangle mesh only for static level geometry.
- Package: the .blend with textures packed, the exports, the maps named by type, LODs and collision, a one-line asset
  card (units, triangles, materials, textures, LODs) and preview images: beauty, clay, silhouette, wireframe, UVs.
- Presentation for a store or portfolio: beauty, clay, wireframe, texture flats, a close-up, a scale reference and a
  turntable (breakdown_sheet, turntable), with the triangle count and texture sizes stated.""",
})

# 0.14.0: bodies. From the third handbook (how good human and animal models are made), measured where the kits are.
GUIDES.update({
    "human_anatomy": """HUMAN ANATOMY BY NUMBERS (figure_check measures every line of this)
- The rail, in heads from the crown (a realistic adult is about 7.5 heads): chin 1, nipples 2, navel 3, crotch 4,
  mid-thigh 5, just below the knee 6, mid-calf 7, the floor at 7.5. Heroic figures stretch to 8-8.5 with the extra length
  in the legs; stylised figures shrink the count but keep the order.
- The half-height line crosses the pubic bone. Legs that stop short of it are the commonest proportion error; legs are
  never shorter than the torso and head together on an adult.
- The knee joint sits at about 28% of the height. The elbow is level with the navel (or the lowest rib) when the arm
  hangs; the wrist reaches the crotch; the fingertips mid-thigh.
- The hand is about 11% of the height, as long as the face from chin to hairline. Shoulder to elbow equals elbow to the
  knuckles. Arm span equals the height (within a few percent).
- Shoulders about 2 heads wide on men, 1 2/3 on women; hips the other way round.
- Eyes sit on the half line of the head. An eyeball is 24 mm across; the pupils are 63 mm apart on average (50-75); the
  space between the eyes is one eye wide. The cornea is a clear dome over the iris (IOR about 1.376).
- Real heights: men 1.71 m and women 1.59 m on average. Model at real size: centimetres in Unreal, metres in Unity.
- The skeleton shows at the surface in fixed places (the 'landmarks'): collarbones, the points of the shoulders, the
  elbow, the wrist bones, the hip crests, the kneecaps, the ankle bones (the inner one higher), the seventh neck
  vertebra. Place forms against these before muscles.
- Muscles are grouped masses, not bumps: deltoid, chest, the back's long masses, thigh front and back, the calf. On a
  clothed or average body they read as planes and soft transitions.
- Skin: subsurface scattering with a radius about 1.0 / 0.35 / 0.2 (red travels furthest), IOR about 1.4, roughness
  about 0.4 with variation (oily T-zone, rough elbows), specular about 0.35. Never pure white or a flat single tone.
- Faces are never perfectly symmetrical; break the mirror by a few millimetres when the sculpt is done.""",
    "animals": """ANIMALS (species_check reads stance, joints, feet and size)
- Feet decide the leg. Plantigrade (bears, people) put the whole sole down, heel to toe. Digitigrade (dogs, cats,
  foxes, wolves, lions) stand on their toes with the heel (the hock) high off the ground. Unguligrade (horses, cattle,
  deer) stand on the tips of the toes in a hoof, the hock higher still.
- Joints: the front elbow points back, the hind knee (stifle) forward, the hock (the heel) back. The hind leg's low,
  backward bend is the heel, not a knee; drawing it as a knee is the classic animal mistake.
- The front leg drops nearly straight under the shoulder in a standing animal; the shoulder blade (scapula) slides on
  the ribs, there is no collarbone in dogs, cats or horses.
- Size by species (shoulder height): cat 0.20-0.28 m; fox 0.3-0.5; wolf 0.6-0.9; dog 0.15-0.81 by breed; lion
  1.0-1.3; bear 0.7-1.5; deer 0.8-1.37; horse 0.5-1.9 (most riding horses about 1.6); cow 1.2-1.5 (Holstein 1.41-1.46).
- Body length over height: a horse is about as long as it is tall (2.5 heads each); a cow's trunk about 1.2 times its
  shoulder height; a cat's nose to rump about twice its shoulder height. Most standing animals clear about half their
  shoulder height under the belly; heavy, deep-bodied ones a little less.
- Topline: a living back curves (withers, a dip, the croup); the tail grows out of the spine, thick at the root.
- Gaits: a walk is four beats, left hind, left fore, right hind, right fore, a quarter cycle apart, with two or three
  feet always down. A trot is two beats, diagonal pairs together. A pace moves both legs of one side together. In a
  gallop horses lead transverse, dogs and cats rotary, and the back folds and stretches with every stride.
- Fur: guard hairs over an undercoat; it follows the body (out from the nose, back along the body, down the legs),
  lies flatter and shorter on the face and legs. Real-time fur uses 30-50 cards on mobile, 80-120 on console, 150-250
  on PC; strands for film.""",
    "rigging_bodies": """RIGGING PEOPLE AND ANIMALS (rig_check, pose_test, gait_check, face_shapes_check)
- A root bone on the floor between the feet, not deforming, with the hips parented to it: engines move the character
  by it (root motion). Bones named .L/.R by the character's own sides.
- People: hips, spine (2-3), chest, neck, head, a clavicle, upper arm, forearm, hand on each side, thigh, shin, foot,
  toes. Unity's Humanoid needs at least 15; mobile GPUs skin about 75 bones per draw call.
- Four legs: about 35 bones for a dog or wolf, 49 for a fox with a fuller tail and face, 56 for a horse. A scapula per
  front leg, 2-4 spine bones, 4-6 tail bones (2-3 for a short tail), 1-2 per ear and a jaw.
- Twist bones: a forearm or upper arm twisted 90 degrees with one bone collapses like a sweet wrapper; split the twist
  over two or three bones. pose_test measures it with its forearm twist pose.
- Weights: 4 influences per vertex for games (some engines 8), normalised, no weight leaking to the other leg. Smooth
  the weights across each joint over about a third of the limb; 3 or more edge loops at each bend.
- Test poses before animating: elbow 120 degrees, arm raised 150, a crouch, a 90-degree forearm twist, head turn and a
  spine bend for people; leg lifts, the gallop curve, head turn, jaw open and tail swing for animals. Look for skin
  through skin, pinched faces, lost volume and stretched edges.
- Walk cycles: feet planted while they carry weight (no skating), a walk always has a foot down (people) or 2-3 feet
  (animals), the body drops as the legs spread and rises over the passing leg (about 4-5 cm for an adult), and the last
  frame flows into the first. gait_check reads all of this off the keys.
- Faces: the 52 ARKit blend shapes are the shared vocabulary of face capture (brow 5, cheek 3, eye 14, jaw 4, mouth 23,
  nose 2, tongue 1); Left means the face's own left. Pairs should match in strength; test shapes at 50% and 100%.
- LODs for characters drop bones as well as triangles: fingers and face bones go first.""",
})


GUIDES.update({
    "texturing_craft": """TEXTURING THAT HOLDS UP (texture_review runs the passes; texture_budget counts the memory)
VALUES (material_audit checks them)
- Albedo sRGB 30-240 (strict 50), no baked light, no AO painted in. Bare metal is metallic 1 and sRGB 180-255.
- Metallic is 0 or 1; in between only where paint or rust meets bare metal. Rust, paint, dirt and blood are 0.
- Roughness varies by at least 0.15, with a cause. Mirror steel 0.02-0.10, satin 0.20-0.35, brushed 0.35-0.60,
  cast or rust 0.65-0.90, gloss paint 0.05-0.20, oiled wood 0.30-0.45, dry wood 0.65-0.90, skin 0.25-0.60,
  cotton 0.55-0.95, wool 0.80-0.98, silk 0.15-0.45, leather 0.40-0.70, rubber 0.70-0.95, wet blood 0.05-0.15.
- Measured metals (linear): iron .53/.51/.49, stainless .67/.64/.60, aluminium .92/.92/.92, copper .93/.62/.52,
  brass .91/.78/.42, gold 1.0/.77/.31, chromium .65/.69/.70, nickel .70/.64/.56. F0 = ((n-1)/(n+1))^2: skin IOR 1.4
  (F0 0.028), water 1.333, glass 1.52, polycarbonate 1.585, diamond 2.417.
DETAIL AT FOUR SCALES, EACH FROM ITS OWN SOURCE
- Macro over 10 cm (colour shifts, grime, sun fade), meso 1-10 cm (wear patches, panels, stains), micro 1-10 mm
  (scratches, grain, pores in a tiled detail normal), nano under 1 mm (roughness alone). One noise everywhere fails.
- Check at three distances: thumbnail 32-64 px (shape and value), gameplay 200-500 px (materials read), close-up 1000+.
DENSITY AND MEMORY
- Texel density TD = R x sqrt(C) / sqrt(A); first person 1024 px/m, third person 512, top down 256; mobile 128-512;
  first-person weapons 1200-1700. Neighbouring parts within 20%.
- BC7 or BC5 memory: 512 0.33 MB, 1K 1.3, 2K 5.3, 4K 21 (BC1 and BC4 half that). Source at most 4096, ship 2048.
  Padding 4 px at 512, 8 at 1K, 16 at 2K, 32 at 4K. Power-of-two sizes, mips, streamable.
- Pack grey maps: ORM (R AO, G roughness, B metallic) for glTF and Unreal; Unity HDRP mask R metallic, G AO, B detail,
  A smoothness (smoothness = 1 - roughness). Normal maps BC5, OpenGL green in Blender, Unity, Godot and glTF, DirectX
  in Unreal (pbr_export normal_format=directx). Bake normals from a sculpt, never from a photo. Height in 16 bit.
CHARACTERS
- Skin: paint the zones before detail: red at nose, ears, cheeks, lips, knuckles; blue-green at temples, under the
  eyes, inner wrists; yellow at fat and callus; darker at knuckles, elbows, knees, beard. Redness before pores.
  Scatter radius about 1.0 / 0.35 / 0.2 mm (material_preset skin), IOR 1.4, roughness lower on the oily T-zone.
  Pores 0.25-0.5 mm in a tiled normal, 2-3 repeats over the face, gone at 2 m. 4K face, 2K body, 1K background.
- Eyes: warm white sclera with vessels toward the corners, a darker limbus ring, pupil about 35% of the iris, a
  separate cornea (IOR 1.376, roughness 0.05, transparent) and a wet line along the lower lid.
- Hair cards: a root-to-tip gradient, IOR about 1.55, two highlights, roots on the scalp, mostly opaque alpha.
- Cloth: unique folds and seams plus a tiled weave (cells 0.2-5 mm); wear at elbows, cuffs, knees; dirt at the hem.
- Wetness, sweat, grime and blood are masks on top, each changing roughness, not only colour (grime_paint, blood_paint).
THE ORDER: brief and budget, UVs, bake, base values, wear, micro detail, export, engine, review. Whoever changes the
mesh re-bakes. Review in five passes (texture_review) and fix the earliest failing pass first.""",

    "blood_and_gore": """BLOOD, WOUNDS AND GORE (blood_paint, wound_paint, grime_paint; material_preset blood and dried_blood)
- Decide the rating first (ESRB, CERO, ACB, USK, Steam survey). Keep blood colour, amount and dismemberment as
  swappable assets so a regional version needs no rebuild.
- Blood is opaque (0.9-1.0): a transparent red reads as juice. Three states, three materials: wet (#910000 to #770000,
  roughness 0.05-0.15, raised with a meniscus), tacky (dark red-brown, 0.20-0.35), dry (brown to near-black,
  0.40-0.70, cracked, a darker tide mark at the edge). Palette: three reds, one brown, one near-black.
- Surfaces: skin holds a film with a dark contact rim; cloth soaks it, darker in the centre, a lighter halo, a soft
  wicking edge (never a sharp edge or one flat colour); polished metal beads it and stays glossy; stone absorbs it
  with a fuzzy edge and keeps a tide mark; rough stone throws secondary droplets, glass does not; on the ground it
  goes browner and matte at once.
- Drops are large (4-6 mm), mist is separate and fine. A spatter drop's length over width is 1/sin(impact angle);
  its long axis points back to the source and its tail lies on the far side. Pick the pattern and its source first:
  pool, spatter, arterial spray, transfer or smear, drip trail (drops spaced by stride, 60-80 cm).
- Wounds are holes through layers: epidermis 0.05-1.5 mm (pale, no bleeding), dermis 1.5-4 mm (bleeds), yellow
  lobulated fat, white glistening fascia, dark red striated muscle, ivory bone. A deep cut shows at least four
  colours. The rim comes first; a scratch with heavy blood is a wrong cue. Shape follows the weapon: slash tapered
  and deepest at entry, stab a slit with a hilt bruise, chop wide and crushed, tear ragged with skin bridges.
- Bruises by day: 1 red-pink, 2-3 dark blue-violet, 4-6 blue-purple, 7-10 green, 11-14 yellow, 15-20 fading. No
  sharp line. Burns by depth: red and dry; blisters; blotchy red and white; char with cracks and soot. Scars have no
  pores, a smoother surface, a pale centre and a red rim while new.
- Decals for flat marks (tight boxes; a normal-only blend for a film), meshes for depth (cap, inner wall, wet rim),
  particles for motion. Every decal is a draw call. Wound atlases: three sizes, two ages, 8-16 px padding.
- Dismemberment ships pre-cut: a gore mesh with modelled insides and its own weights, a joint broken by script, the
  weights at the cut swapped to rigid. A cut cap has a rolled skin edge, uneven fat, muscle with fibre direction,
  bone, and blood at the lowest point.
- Timing: the burst is 4-10 frames, fastest on frame one; the permanent mark appears at contact; heavy drops fall,
  mist drifts; cloth and hair follow 2-4 frames late.""",

    "weapons": """WEAPONS (weapon_check; material_preset blued_steel, parkerized, anodized, polymer, blade_steel; grime_paint)
- Scale first, from a published table: Glock 17 204 mm, M1911A1 219, MP5 555-700, AKM 869, SCAR-L 889, AR-15 (20 in)
  991, Mosin 91/30 1232. Round shields 42-94 cm with 5-12 mm boards; spears 2-3 m; a broadaxe haft about 1.1 m.
  Grips to a real hand. Picatinny rails 21.2 mm wide, slots 5.23 mm every 10.01 mm; M-LOK slots 7 mm.
- Every part a real material and finish, separated by roughness: barrel blued 0.20-0.35, receiver blued or phosphate
  0.30-0.55, handguard anodised 0.45-0.65, polymer grip 0.70-0.90, painted magazine 0.50-0.70. A finish is a
  dielectric film over metallic-1 steel; wear removes the film and shows bright steel, not a darker patch.
- Blades in zones: polished flat 0.05-0.15, grind bevel 0.15-0.30 with lines along the blade, edge 0.05-0.10 and
  brightest, fuller 0.20-0.35 with dirt (a fuller lightens the blade; it is not a blood groove), ricasso worn by the
  hand. A hamon is a soft misty change in roughness. Never a black line down the centre.
- Wood: grain along the stock, end grain only at cuts; oil 0.30-0.45, varnish 0.15-0.35 cracking at edges. Polymer:
  a 1-2 mm stipple, scuffs lighter not darker, a mould seam where the part splits.
- Wear in order: sharp edges, then the hands (grip, fore-end, charging handle), contact (sling loops, magazine well),
  the ground (butt plate). Hands polish 0.1-0.2 smoother and darken with oil, more on one side; the wear mask alone
  should look like a hand print (grime_paint kind=hand_wear). One or two damage stories, not ten.
- Heat tint in bands from the hot spot: straw 200-240 C, brown, purple, blue 280-300, light blue 321, grey 332+
  (grime_paint kind=heat_tint). Carbon at the muzzle, gas block and ejection port; mud in checkering and slots; blood
  in the fuller and at the ricasso, a wiped blade a thin film with a clean band. Order: mud, carbon, then blood.
- Markings 2-5 mm, in height: a cut groove, rougher and dirty inside, worn on the raised edge. No real manufacturer
  names or logos: invented marks, serial numbers, proof and calibre stamps (ask the publisher's lawyers).
- Sights: worn bright edges; coated lenses reflect a tint (blue, purple, green, gold), never a mirror. Tritium and red
  dots are tiny and dim.
- UVs: 1200-1700 px/m first person; split texture sets by importance (receiver and sights, barrel and handguard,
  stock and grip, magazine); no mirroring on sights or the rear; the barrel's UV straight; seams top and bottom.
  LODs share one material; LOD1 drops screws, LOD2 merges parts.
- Show it at the real camera distance and close, one hard light and one soft fill, both sides, top and muzzle, a
  hand for scale, and in motion.""",
})


GUIDES.update({
    "animation_craft": """ANIMATION CRAFT BY NUMBERS (animation_check measures most of this)
- Timing is how many frames; spacing is how far a part moves between them. Fix the feel with spacing before adding
  keys. At 24 fps: a run cycle 12-16 frames, a natural walk 24 (12 a step), a stroll 32, tired 40. 30 fps is 33.3 ms
  a frame, 60 fps 16.7 ms.
- Passes: blocking (stepped keys, golden poses), blocking plus (breakdowns), splining (Bezier, auto-clamped), polish.
  About 30/30/40% of the time. Linear keys read robotic; flat tangents at contacts; stepped keys only for blocking.
- Holds last 8-16 frames, then they must move (a moving hold: drift past the pose and settle). Over 16 frames with
  nothing moving reads as frozen. A blink is 3-5 frames, 2-4.5 s apart, at the start of a new thought.
- Overlap order: the hips lead at frame 0, the chest follows 1-2 frames later, the head 2-3, the arms 3-5, soft parts
  (hair, tails, ears, straps) 5 or more. A body whose parts all peak together moves like a board (secondary_motion).
- A walk: contact, down, passing, up for each foot; feet never slide while planted; the hips bob twice a cycle, sway
  over the standing foot and turn with the forward leg; the chest counters the pelvis; arms swing against the legs;
  the last key equals the first and the loop does not play it twice (walk_cycle, gait_check).
- Silhouette and line of action: every key pose reads in black from the camera. Weight on one leg tilts the pelvis
  and the shoulders the other way (contrapposto).
- Euler rotation past 180 degrees between keys spins the long way; use quaternions.
- Named faults to look for: float, slide, pop, robotic, loose, stiff, late, mushy, pretzel, slide-out.""",
    "game_animation": """GAME ANIMATION SYSTEMS (animation_budget, skeleton_check, combat_animate)
- Skeleton: one root on the floor at the origin, the hips under it; unit scale 1.0 (Unreal works in centimetres);
  Blender is Z up and -Y forward, Unreal Z up X forward, Unity Y up Z forward. Bones point at their child; left and right
  rolls mirror. Bones: mobile 20-30, desktop 50-70, a hero 100+. A twist bone per long limb segment (forearm, upper arm,
  thigh) stops the candy-wrapper wrist. LOD ladder: 100/70/40/20% of the bones, then about 10.
- Skin: 4 influences per vertex for mobile and glTF, 8 recommended in Unreal; weights sum to 1; tiny weights under
  0.01 are dropped. A joint loop goes fully to the child bone; armour stays rigid at 1.0.
- Clips: name them <Character>_<Category>_<Action>_<Direction>_<Variant> (Player_Locomotion_Walk_Fwd_01), no spaces,
  no versions in the name. Events (pose markers) carry timing: Footstep_L and Footstep_R on contacts, HitWindow_Open
  and HitWindow_Close, Impact, Reload_Seat; code reads them, so they never change names.
- Memory: raw = bones x samples x 10 floats x 4 bytes. 60 bones, 10 minutes at 30 Hz is 43.2 MB raw, about 2.2 MB at
  20:1. Sample at 30 Hz; drop constant tracks; shorten idles to 4-10 s.
- Attacks: startup, active, recovery. Street Fighter 6 at 60 fps: light 4 / 3 / 7, medium 6 / 4 / 11, heavy 10 / 5 / 18.
  Action games: a heavy attack 0.6-1.0 s with the hit window in the middle third. Hitstop freezes both characters 2-6
  frames at 60 fps (over 8 feels like lag); hitstun is how long the defender cannot act.
- Hit reactions snap in with zero blend time (a cross-fade makes the hit soft), 4-8 directions x 2-3 strengths.
  Deaths hand off to a ragdoll at matching velocity; bodies stay 10-30 s.
- Runtime: foot IK one ray per foot, the pelvis drops by the larger correction, never hyper-extend the knee; spring bones
  clamp their time step to 0.033 s; update distant characters at 15 Hz and far ones at 5 Hz or frozen.""",
    "vr_bodies": """VR BODIES (create_vr_avatar builds one, vr_check reviews it)
- Three tracked points (headset and two controllers) drive everything else. The player is the animation.
- Never move the camera the player did not move: no shake, no roll, no forced turn. The body follows the head's yaw
  only, so the horizon never tilts.
- Hands match the controllers within 1 cm: the strongest cue that the body is yours. Clamp the reach so the arm
  never stretches or flips; past about 1.3 times the rest length let the hand leave the arm.
- Remove what three points cannot know. A body cut off at the waist with no legs has nothing to slide or pop, costs
  little and still reads as a body (hands, arms seen when looking down, a body that turns with the head).
- Arms: a two-bone solve, or a capsule stretched from shoulder to hand every frame (scale = distance / rest length);
  squash it 5-10% for 2 frames when a hand hits something.
- Scale: set the avatar from the player's real height; the eyes sit at about 93.6% of it; 5 cm off shows.
- Budgets: 72-120 Hz (11.1 ms a frame at 90 Hz) for everything; send head and hands 20-30 times a second and the
  elbow direction with them so every client bends the arms the same way.
- Design original avatars: a head and hands with long arms is a general style; do not copy another game's characters.""",
})


GUIDES.update({
    "pipeline_checks": """FILES, RENDERS AND EXPORTS THAT SURVIVE THE TRIP (file_check, render_plan, roundtrip_check)
- Before a file leaves: file_check target=share|farm|archive. Images exist and are relative (or packed), fonts packed,
  no orphan data, every action that matters has a user or a fake user (orphans are deleted on save), no text block
  runs on load, drivers use simple expressions (Python drivers stop when auto-run is off), caches baked for a farm.
- Settings travel with the file: resolution back to 100%, Simplify off, exposure 0, the compositor has a Render
  Layers node, a camera is set, output is not /tmp. Duplicated meshes should share one mesh data-block.
- Before a long render: render_plan. Adaptive sampling on; noise threshold 0.01 for finals (0.005 for 4K), 0.02 for
  animation, 0.05 for lookdev. Samples with the denoiser: final about 512, animation 128, preview 64.
- Bounces total/diffuse/glossy/transmission: exterior 4/2/2/4, interior 8/4/3/8, studio 6/2/4/4, glass 16/4/8/16;
  volume 1 unless there is fog. Clamp indirect about 10; caustics off unless glass is the subject; denoise once.
- Animation: render to an image sequence (EXR or PNG), never straight to a movie; Persistent Data on; passes need a
  multilayer EXR. Estimate first: render_plan estimate=true times one small frame and scales it.
- Every export: roundtrip_check. A 1.8 m object must come back 1.8 m, axes upright, the same triangles, materials,
  UV maps, shape keys in the same order, bones without extra leaf bones, clips with their real names.""",
    "game_budgets": """GAME BUDGETS PER FRAME (scene_budget, lod_check)
- Triangles / draw calls / texture memory on screen: mobile low 80-150k / 80-120 / 150-250 MB; mobile mid 200-350k /
  150-250 / 300-500 MB; mobile high 500-800k / 250-400 / 600-900 MB; standalone VR 100-200k / 100-200 / about 300 MB
  with 8 materials and one shadow light; PC VR 0.5-1.5M / 500-1,000; PC and console about 900k / 900.
- A draw call is one material on one object: merge static props that share a material, atlas textures, instance repeats.
- VR frame time: 72 Hz is 13.9 ms (aim for 11), 90 Hz is 11.1 (aim for 9), 120 Hz is 8.3 (aim for 7).
- LODs: each level 40-60% of the one before (50/20/8% of LOD0 is common), same origin, same bounds, same material
  slots in the same order, the same UVs (never re-unwrap), one material allowed from LOD2. Switch distances: small
  prop 10/30 m then cull; rock 15/50/150; tree 25/80/200 then a billboard.
- Collision: convex hulls inset 1-2 cm, at least 5 cm thick, under 255 triangles each (Unity), 32 vertices (Unreal),
  no more than 32 hulls; UCX_ convex, UBX_ box, USP_ sphere, UCP_ capsule.
- Roblox: about 20k triangles per MeshPart, 4k per accessory, textures 1024, a body about 10.7k.""",
    "modifier_craft": """MODIFIER STACKS AND BOOLEANS (modifier_audit, bake_check)
- Subdivision: viewport 1, render 2 (3 for close-ups); each level multiplies faces by 4: a 20k cage at level 2 is 320k.
  Subdivision goes after the Armature deform, never before it on a skinned mesh.
- Mirror: geometry only on one side, clipping on, merge 0.001 (0.01 if cracks show). Apply it before skinning or shape
  keys for a game; a live mirror on a skinned mesh breaks asymmetric weights.
- Bevel: one width per kit, under 40% of the thinnest side; by material about 1% of the shortest side for metal, 3%
  for plastic, 8% for rubber and castings. Weighted Normal weight 50-60 over small bevels (100 causes shading seams).
- Shrinkwrap offset 2-10 mm (under 2 mm z-fights); Displace needs at least 50 x 50 vertices; Curve deform needs 10-30
  loops along the bend, Simple Deform bend 4-6; Screw 24-64 steps; Wireframe multiplies faces 10x.
- Boolean cutters: closed, outward normals, passing 1-2 cm through the surface, never coplanar with it (shift 1-2 mm;
  the Fast solver fails on coplanar faces), hidden in renders and exports, round cutters 24-32 sides for games.
- Baking: bake_check measures how far the high mesh sits from the low one; set the cage to the 95th percentile gap plus
  15% and the max ray to the 99th plus 50%; AO 128 samples, normals 16-bit, margin 8-16 px.""",
    "levels_and_kits": """MODULAR KITS AND LEVELS (create_wall_kit, kit_check, level_check)
- Grids: interior 1 m module, 3 m walls 0.15 m thick; exterior 2 m, 4 m, 0.30 m; sci-fi 2 m, 3 m, 0.25 m. Snap 0.25 m.
- Every piece a multiple of the grid (1.98 m is not 2 m), origin on the floor corner, length along +X, scale applied,
  rotations in 90-degree steps, one wall thickness (never planes; 5 cm reads as cardboard), one bevel width, one texel
  density (512 px/m is a common kit density; a spread over 15% shows at the seams), 1-2 materials, 10-15 pieces.
- Piece budgets: wall 300-900 triangles, window 2,000, door 1,500, trim 60-200, whole kit under 10,000.
- Openings: door 0.90-1.0 x 2.10 m, window 1.20 x 1.20 m with a 0.90 m sill, 0.15 m reveal; stairs 0.17-0.19 rise,
  0.28-0.30 tread.
- Player metrics: capsule 1.8 m tall, 0.3 m radius, 0.3 m step; corridors 1.5 m wide (2.5-4 comfortable) and 2.4 m
  high; under 0.9 m wide a player gets stuck; slopes under 45 degrees; spawn markers 0.1 m above the floor, 2 m clear,
  turned only around Z.
- Rooms: ceilings 2.4-2.7 m homes, 2.7-3.0 offices; furniture 5-10 cm off walls; 3-5 objects per surface.""",
    "rigs_and_mechanisms": """RIG LOGIC, CLIPS AND MECHANISMS (rig_logic_check, action_check, joint_check, fit_check, mechanism_add)
- IK: chain length 2 on limbs (0 drags the spine, 1 never bends the joint), a pole in front of the knee and behind the
  elbow. Child Of needs Set Inverse at the frame it is attached. Limits go after the constraints that move the bone.
- Drivers: simple expressions (var * 2, d / r) run without Python; correctives read local-space rotation and are 0 at
  rest. Corrective angles: shoulder 90, elbow 130, hip 90, knee 130, wrist 80 degrees.
- For engines: bake constraints and drivers into keys (no live constraints on deform bones), leaf bones off, one
  armature per character, under 100 deform bones (under 60 on mobile).
- Clips: one action per clip with a fake user, whole-frame keys, no F-curve modifiers left, quaternion keys without sign
  flips, one-shots that start and end near the idle pose. At 30 fps: idle 90-150 frames, walk 30-36, run 20-24,
  attack 20-40, hit 12-20, death 45-70. NLA: blend 3-6 frames between strips, Hold only on the first.
- Joints: 3 loops at every bend (2 either side of the crease for games, more for film), 2 per finger joint, poles out of
  the armpit, groin and back of the knee; the 50/50 weight at the crease, blended over 2-4 loops either side.
- Clothes: layers 3-8 mm apart, a jacket shell 1.5-3 cm; Solidify fabric 3-8 mm, leather 1.5-3 mm (over 1 cm reads as a
  life vest); under 2 mm from the body pokes through when it moves. Check in the extreme poses (pose_test).
- Mechanisms: a wheel turns distance / radius radians (mechanism_add wires it and proves no skating), a hinge has one
  axis and limits (door 0-110 degrees), pistons are two Damped Tracks, gears turn opposite at teeth ratio.""",
    "toon_and_cameras": """TOON SHADING AND CAMERA MOVES (toon_setup, camera_rig)
- Toon: Diffuse -> Shader to RGB -> a Constant color ramp (stops 0.35/0.36; 0.25/0.26 small shadow, 0.45/0.46 large)
  -> base colour or a shadow tint -> Emission. The shadow tint moves hue toward blue and cuts value about 40%, never
  black. A specular band at 0.6-0.75; a Layer Weight rim. Eevee only (Shader to RGB does nothing in Cycles); Standard
  view transform, not AgX; world 0.05; one key sun 3-5 with fills that cast no shadows.
- Outlines: an inverted hull (Solidify outward, flipped normals, black emission, backface culling): about 0.5-0.8 mm in
  an extreme close-up, 1.5 mm medium, 3-4 mm wide; Freestyle crease 130-140 degrees at 1.5-2.5 px.
- Cameras: animate a rig, not the camera. The camera aims at an empty, the move runs on one axis with ease in and out
  (never translate, pan and tilt at once). Kinds: dolly, push-in, orbit, crane (boom -25..60 degrees), static.
- Handheld: noise on the aim, 0.6 degrees at scale 30 plus 0.15 at scale 6, a different phase per axis.
- Focus: rack focus by moving a focus empty over 8-14 frames (under 8 reads as a cut); never animate the f-stop.
  Portrait f/1.4-2.8, product f/5.6-8, landscape f/11+. Shots 2-4 s, reveals 6-10 s; respect the 180-degree line.""",
})


@tool("guide")
def guide(a):
    return {"topic": a["topic"], "text": GUIDES[a["topic"]], "topics": list(GUIDES)}
