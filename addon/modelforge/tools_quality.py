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
texturing, pbr, sculpting, lighting_rendering, animation, rigging, physics, video, effects, anything_else, quality.""",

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
Rigid machines need no weights: parent parts to each other with set_parent and animate the objects.""",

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
- Frame: the subject fills 60-85% of the frame's width or height, never touching an edge, a little more room in the
  direction it faces. Product lens 50-100 mm (short lenses distort), camera a little above the subject, 3/4 view.
- Light: key light 15-45 degrees off the camera and above; fill on the other side at 1/2 to 1/4 of the key
  (moody: 1/8); a rim light behind to separate the outline. lighting_preset preset=three_point does this.
- Exposure: no large blown-out or crushed areas; the subject's middle tones sit around the middle of the range.
  Use the camera's exposure, not brighter lights, when everything is too dark.
- Background: a soft gradient or seamless sweep in a value that contrasts with the subject (dark subject, lighter
  ground). A contact shadow anchors it to the floor.
- Detail reads at the size it is shown: check details at the final picture size, not zoomed in.
CHECK: render_audit (or build_stage finish) and open the picture.""",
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


@tool("guide")
def guide(a):
    return {"topic": a["topic"], "text": GUIDES[a["topic"]], "topics": list(GUIDES)}
