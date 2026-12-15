# Changelog

## 0.17.0 (2026-12-14)

Blender mastery: files, renders, budgets, stacks, rigs, kits and looks. This release comes from a 368-chapter
handbook on working in Blender the way a studio does: modifier stacks and booleans, baking, LODs and collision,
simulations, render settings, platform budgets, export round trips, rig logic, clips, joints and garments,
mechanisms, modular kits and level metrics, toon shading and camera moves. Eighteen new tools (232 in all) and six
guide topics with the handbook's numbers.

- **`file_check`** audits a .blend before it goes to another artist, a render farm or an archive: images that are
  missing, absolute or never saved, packed weight, unpacked fonts, Image Texture nodes with no image, missing
  libraries, orphan data, actions that will be deleted on save, text blocks that run on load, drivers that need
  Python or are invalid, simulation caches that are unbaked or end before the scene, fluid caches at absolute paths,
  and settings left from tests (resolution below 100%, Simplify, exposure, a compositor with no Render Layers, no
  camera, output to /tmp, identical meshes stored twice).
- **`render_plan`** reads the render settings for waste and risk: adaptive sampling, samples beyond what the denoiser
  needs, bounces against the scene type (exterior, interior, studio, glass), glass with too few transmission bounces,
  clamping, caustics, double denoising, Eevee scenes lit only by emission, subdivision that multiplies the render
  mesh, hair counts, fog density, shadow lights, movies rendered straight to a video file, passes saved to PNG,
  Persistent Data and the camera clip end. `estimate=true` renders one small frame and scales it to the whole range.
- **`scene_budget`** counts what a game engine pays per frame (triangles, draw calls, texture memory, materials,
  shadow lights, skinned meshes, blended materials) against the handbook's tables for mobile tiers, standalone VR,
  PC VR, PC and console, for what the camera sees or the whole scene.
- **`roundtrip_check`** exports to glTF, FBX or OBJ, imports the file into a scratch scene and compares size, axes,
  triangles, materials, UV maps, shape keys, bones, leaf bones and clip names, then deletes everything it imported.
- **`modifier_audit`** reads every modifier stack: subdivision cost and order, Mirror with geometry across the plane
  or still live on a skinned mesh, bevels too wide or doubled, Weighted Normal over tiny bevels, Shrinkwrap offsets
  that z-fight, Displace, Curve and bend deforms on too few vertices or loops, Screw and Wireframe cost, unparented
  lattices, Solidify before Cloth, and boolean cutters that are open, inside out, coplanar, visible or heavy.
- **`bake_check`** measures the gap between a low and high mesh by casting rays from the low vertices and returns the
  cage extrusion and max ray distance that catch 95% and 99% of the detail, plus the share of rays that find nothing.
- **`lod_check`** verifies an LOD chain (reduction per level, origin, bounds, material slots, UV maps, small props,
  VR) and its UCX collision (convex, triangle and hull limits, how far it sticks out).
- **`simulation_check`** finds the settings that make simulations explode or tunnel: rigid bodies overlapping at the
  start, Mesh shapes on moving bodies, margins, default masses, solver iterations, substeps; cloth quality,
  colliders, collision distance, edge length, pin groups and pre-roll; fluid resolution, clearance and domain size;
  hair dynamics with no collision.
- **`rig_logic_check`** audits constraints and drivers: IK chains of 0 or 1, missing poles, Child Of with no inverse,
  limits that run before what they limit, duplicate copies, controls that deform, Python drivers, correctives that
  read world space or are not zero at rest, dependency cycles, and live constraints on a game rig.
- **`action_check`** audits clips as data: channels for bones that no longer exist, keys between frames, F-curve
  modifiers, quaternion sign flips, actions about to be lost, clip lengths for games, start and end poses against the
  idle, and NLA strips that are muted, out of range, cut with no blend, held or fighting.
- **`joint_check`** counts edge loops around every skinned joint and reads where the weights hand over and how widely
  they blend; on remeshed or triangulated skins it reads the weights alone.
- **`fit_check`** measures garments or armour over a body: how much pokes through, sits too close or floats off,
  Solidify thickness and the gap between layers.
- **`mechanism_add`** wires wheels (they turn by the distance travelled, checked so they never skate), hinges with a
  pivot on a chosen side and rotation limits, pistons and gears, all with drivers that need no Python.
- **`create_wall_kit`** builds a modular kit on a grid (wall, half wall, door, window, corner, floor, stairs, pillar)
  as closed solids with one texel density and one material; **`kit_check`** audits any kit against the modular rules;
  **`level_check`** walks a blockout with the player's capsule for headroom, passage width, slopes and spawn points.
- **`toon_setup`** cel-shades objects with Shader to RGB and a constant ramp, a shadow tint that is never black, a rim
  and an inverted-hull outline, and sets the scene for it; **`camera_rig`** builds dolly, push-in, orbit, crane and
  static camera rigs with easing, handheld drift and rack focus.
- Guide topics `pipeline_checks`, `game_budgets`, `modifier_craft`, `levels_and_kits`, `rigs_and_mechanisms` and
  `toon_and_cameras`.

## 0.16.0 (2026-12-14)

Animation: craft, game systems and VR bodies. This release comes from a 100-page handbook on how good animation is
made: timing and spacing, the pass ladder, holds and overlap, walk mechanics, rigs and skins for games, state machines
and data budgets, attack frame data and hit reactions, and VR bodies driven by three tracked points. Eight new tools
(214 in all), a walk whose upper body moves, and three guide topics.

- **`animation_check`** reviews a clip the way a lead does in dailies: pops (a spike that jumps away and back, or one
  frame that moves far more than its neighbours, unless it is a deliberate snap on an impact marker or a stepped key),
  a loop seam that jumps or curves that repeat at different lengths, mostly linear keys, dead holds (nothing moving
  for over 16 frames at 24 fps), a stiff torso, no overlap (the chest, neck and head never move on their own), Euler
  rotations past 180 degrees between keys, hips that drift in an in-place loop, feet that float or sink, and arms that
  swing with the same-side leg (skipped for four-legged bodies). A cycle made with Cycles modifiers is read by its
  period, so the closing key is not counted twice.
- **`animation_budget`**: one row per clip (length, loop, root motion, events, animated and constant tracks) and
  memory: raw = bones x samples x 10 floats x 4 bytes, with 20:1 and 10:1 estimates. Flags spaces, default, duplicate
  and versioned names, names that do not say the action, attacks with no hit-window event, locomotion with no
  foot-contact events, unnamed events, a scaled armature or unit scale, and over 75 bones for a mobile or VR section.
- **`secondary_motion`** bakes damped springs onto tails, ears, hair, straps and antennae (found by name), with
  gravity and a swing limit; on a loop it runs until the springs repeat themselves, then keys one pass and closes it.
  `overlap=true` delays the chest, neck, head and arms behind the hips.
- **`idle_animate`**: a looping moving hold with breathing, a weight shift, a head that drifts and holds, hanging arms
  and irregular blinks on any blink shape key. The previous action is kept.
- **`combat_animate`**: attacks with a wind-up, the hips leading, hitstop, follow-through and recovery, timed from
  Street Fighter 6 frame data (`style=fighting`) or action-game seconds, and hit reactions that snap in with zero blend
  time and recover with an overshoot. Adds markers (Impact, HitWindow_Open, HitWindow_Close, Cancel_Open...).
- **`skeleton_check`**: deforming bones against the platform budget, one root on the floor at the origin, armature
  scale, bones that do not point at their child, unpaired or unmirrored left bones, missing twist bones, finger bones on
  mobile and VR, bone names with spaces or duplicate suffixes, control bones with no CTL_/IK_/MCH_ prefix, and the rest
  pose of the arms. Returns an LOD ladder and each engine's axes.
- **`create_vr_avatar`** builds a VR body from three tracked points: a head and two hands with arms cut off at the
  waist, no legs. The body follows the head's yaw only, each hand follows its controller up to the arm's reach, and the
  arms stretch from shoulder to hand. An original, ape-like style or a plain one; `demo=true` keys the hands pushing a
  ledge in turn. **`vr_check`** reviews such a body: tilt, hand error, reach clamp, arms through the torso, legs on a
  three-point body, eye height, triangles, preview rate and a camera animated on its own.
- **`walk_cycle`** gains `torso` (default 1): the pelvis turns 5 degrees with the forward leg, drops 4 degrees on the
  swinging side and shifts over the standing foot; the chest counters it 1.5 frames later and the neck and head steady
  the gaze 3 frames later. Before this the upper body rode the hips as one piece.
- Guide topics `animation_craft`, `game_animation` and `vr_bodies`; the start topic and the asset-quality skill point
  to the new tools.

## 0.15.0 (2026-12-14)

Texturing: materials, damage and weapons. This release comes from a 100-page handbook on how good texturing is made:
physically based values and measured reflectances, detail at four scales, texel density and texture memory per engine,
packing and import settings, skin, eyes, hair and cloth, blood in its three states on the surfaces that take it
differently, wounds through their layers, bruises by age, burns and scars, mud, rust, carbon and heat tint, and weapons
against their real dimensions and finishes. Six new tools, seven new looks, and fixes for faults the new tools found in
painting on real materials.

- **`blood_paint`** paints blood as a material, not a colour: colour, roughness, metallic 0 and a raised film written
  together. Eight patterns (drop, drip, pool, spatter, arterial spray, smear, wipe, trail), three states (wet:
  #910000-#770000, roughness about 0.08; tacky: red-brown, 0.28; dry: brown-black, 0.55, cracked, with a darker tide
  mark) and eight surfaces read from the material: cloth soaks it, darker, with a soft wicking edge and a lighter halo;
  metal beads it and stays glossy; stone and ground keep a ragged edge with small droplets around it, and the ground
  browns it. Drips run downhill along the real surface and stay put on the level; spatter drops lengthen by
  1/sin(impact angle) with their tails pointing away from the source.
- **`wound_paint`** cuts through layers: epidermis, dermis, yellow lobulated fat, white fascia, fibrous dark-red muscle
  and bone, by depth, with a raised red rim, blood welling along the floor of the cut and a run of blood from its
  lowest point once the dermis is reached (a graze or shallow scratch does not bleed). Also stabs (a slit), chops
  (crushed, bruised edges), tears (ragged, with skin bridges), bites, bruises by age (red, blue-violet, blue-purple,
  green, yellow, fading), burns by degree (red; blisters; blotchy red and white; char with cracks) and scars without
  pores, pale with a red rim while new.
- **`grime_paint`** puts dirt where it collects: dust on what faces up, mud thrown up from the ground below a ragged
  line with flecks above it, grime in crevices, rust that is not metal (stain, rust, crust), wet patches, carbon at a
  muzzle, soot, heat tint in its bands (straw, brown, purple, blue, light blue, grey), sweat, oil, and hand wear that
  polishes the surface and wears a finish through to bright steel along the sharp edges near the hands.
- All three paint into the material under the mark (on a figure, the shirt or the skin) and keep a procedural look:
  the first mark bakes the material's colour, roughness, metallic and bump into the new maps instead of flattening it
  to one value.
- **`texture_budget`** counts texture memory per map (BC1/BC4 0.5 bytes a pixel, BC5/BC7 1, ASTC by block size, plus
  a third for mips), with the import settings per engine (BC5 normals, OpenGL or DirectX green, sRGB off for data),
  grey maps that should be packed into one ORM texture, sampler limits, sizes over the engine's limit, a halving plan
  when over budget, and texel density against the camera (first person 1024 px/m, third person 512, top-down 256) with
  neighbouring parts within 20%.
- **`texture_review`** runs the five review passes in order and scores the six sheet lines (identity, value, scale,
  story, technical, delivery): normal maps whose green channel disagrees with the height map, albedo and metallic out
  of range, roughness that hardly varies, AO painted into colour, missing detail at the macro, meso or micro scale,
  wear that ignores the form, and memory. `fix_first` names the earliest failing pass.
- **`weapon_check`** measures a weapon against a published table (Glock 17 204 mm, M1911A1 219, MP5, AKM, AR-15,
  SCAR-L, Mosin 91/30, swords, axes, spears, shields), and checks grips, Picatinny rails (21.2 mm), metallic on
  polymer or paint, glowing parts, every part sharing one grey, no wear, real manufacturer names in materials or
  images, mirrored UVs on sights and texel density for the view (1200-1700 px/m first person).
- **`material_preset`** gains `blued_steel`, `parkerized`, `anodized`, `polymer` (a 1.5 mm stipple), `blade_steel`
  (grind lines along the blade), `blood` and `dried_blood`. The skin preset uses IOR 1.4 and a scatter of millimetres
  at life size (it scattered 2 cm, which reads as wax).
- **`material_audit`** knows the handbook's values: skin at IOR 1.4 (and `fix=safe` sets it), skin scatter over a
  centimetre, named metals against their measured reflectance (iron, stainless, aluminium, copper, brass, gold,
  chromium, nickel), blood that is metallic, not red or see-through, rust that is metallic, a cornea that is not clear
  or at the wrong IOR, a pure white sclera, and roughness ranges for blood, rust, finishes, polymer, silk, wool, denim
  and cotton.
- **`pbr_create`** on an object with several materials named every set after the object, so a second set overwrote
  the first one's maps, and it borrowed another material's colour map. Each material now gets its own set.
- Guide topics `texturing_craft`, `blood_and_gore` and `weapons`; the start topic and the asset-quality skill point to
  them.
- **`blender_search`** breaks ties between tools by age, so a plain query finds the general tool first (`paint` gives
  `texture_paint` before `blood_paint`).

## 0.14.0 (2026-12-14)

Bodies: people and animals, judged the way anatomy teachers, animal sculptors, riggers and animators judge them. This
release comes from a 100-page handbook on how good human and animal models are made: the head-unit canon and its
landmarks, real body measurements, comparative anatomy (plantigrade, digitigrade and unguligrade feet, which way each
joint bends, shoulder heights and body ratios by species), gaits and footfall order, rig layouts and bone counts,
twist bones, weight limits, the 52 ARKit face shapes, skin and eye values, fur and LODs. Five new tools, and the
character and creature kits fixed where the new checks found them wrong.

- **`figure_check`** puts a human figure on the head-unit rail: head count, the crotch against the half-height line
  (short legs are the commonest error), the knee at about 28% of the height, the elbow at the navel, hand length about
  11% of the height, upper arm against elbow-to-knuckles, arm span, eye size and spacing, adult height. It reads the
  joints from the rig in the rest pose when there is one. `image=true` draws front and side silhouettes with the rail
  and the measured landmarks across them.
- **`species_check`** audits a four-legged animal against its species (dog, wolf, fox, cat, lion, bear, horse, cow,
  deer): feet that float, foot posture (a bear lays its soles down, a dog stands on its toes), hind legs that bend like
  a human knee, front legs that lean, belly clearance, shoulder height and body length against real ranges, a thin tail
  root, a dead straight back, a wide shallow chest; on a rig, shoulder blades, spine and tail bones and the direction
  of every elbow, stifle and hock.
- **`pose_test`** bends a skinned body to the extremes reviewers use (people: elbow 120 degrees, arm raised, crouch,
  forearm twist, head turn, spine bend; animals: leg lifts, the gallop curve, head turn, jaw open, tail swing), measures
  skin passing through skin, collapsed faces, lost volume, the candy-wrapper collapse of a twisted limb and stretched
  edges, and puts the pose back. `image=true` renders the poses on one sheet.
- **`gait_check`** reads a walk off the animation: when each foot is planted (duty factor), the order feet strike and
  the number of beats, named as a lateral or diagonal walk, a trot, a pace, a gallop or a biped step. It finds feet that
  skate, planted feet moving back at different speeds, a walk with fewer than two feet down, a body that never rises and
  falls, and a pop where the loop restarts.
- **`face_shapes_check`** compares blend shapes with the 52 ARKit names that face capture drives: coverage by group,
  shapes under another spelling (with the exact name to rename to), shapes whose Left moves the face's right, empty
  shapes, shapes that move too far, and unequal left and right pairs.
- **`create_creature`** sizes each species by default (a cat 0.46 m nose to rump, a wolf 1.15, a bear 1.6) instead of
  0.4 m for everything, and `rig=true` gives the animal a 34-bone rig (a floor root, hips, spine, chest, neck, head,
  jaw, ears, tail, a shoulder blade and four bones per leg) skinned with 4 influences, with fur that follows the skin
  as it moves. `walk=true` keys a looping walk (left hind, left fore, right hind, right fore) or `gait=trot`, every
  frame keyed so it exports as it plays: planted feet move back at one speed, the stride is limited to what the legs
  reach, and the body carries itself a little lower to reach it.
- **The bear kit** stood on its toes like a dog with short legs and its belly 14% of its shoulder height off the ground.
  It now walks on flat soles, heel to toe, on longer legs. The dog's legs are a little longer too: its trunk was 1.35
  times its shoulder height, longer than most breeds (about 1.1-1.2).
- **`create_character`** realistic figures were 8.3 heads tall with the crotch at 43% of the height and hands 9.5% of
  it. The head, hip and fingers now land on the rail (7.1 heads, crotch at 47%, knee at 30%, hand 11%). The rig has a
  root bone on the floor.
- **`walk_cycle`** left the feet floating for two thirds of each step, so a foot carried weight only about a third of the
  time. It now keys the hips on every frame so the lowest foot stands on the ground: the feet are planted 54% of the
  cycle (both down for a moment, as in a real walk), and the body rises and falls 4.7 cm. The default stride is 22
  degrees (it was 30) and the arm swing no longer lands on the clavicle bone.
- **`rig_check`** judges joints in the rest pose (an animated rig was being judged mid-step), and adds a root bone on
  the floor for games, shoulder blades on four-legged rigs, Unity's 15-bone Humanoid minimum and the 75-bone mobile
  limit.
- **`craft_review`** runs `figure_check` on realistic and heroic people and `species_check` on animals, without
  counting the same finding twice.
- Guide topics `human_anatomy`, `animals` and `rigging_bodies`; the start topic and the asset-quality skill point to
  them.
- The bridge reports its own version again (it said 0.11.0 since 0.11.0).

## 0.13.0 (2026-12-14)

Craft: what good modelling looks like, measured. This release started from reading how experienced 3D artists build
and judge models: hard-surface and organic modelling, topology, materials, lighting and presentation, portfolio and
marketplace reviews, game delivery, and the real-world sizes objects are made to (furniture and building standards,
stair codes, ISO fastener tables, plastic, sheet-metal, glass and wood thicknesses, edge radii, panel gaps), plus
a 100-page handbook on what makes a good 3D model (the six quality axes, the 1-5 rating rule, platform budgets, web and
AR limits, 3D-printing rules, rig readiness, pipeline conventions) and a 100-page field guide to how studios make
game assets (review gates, budgets, UV padding and texel density, baking, compression, engine import, collision, LODs,
sockets, hand-off). A separate check against standards corrected several numbers before they went in (nut thickness,
how far a hole sits from a sheet-metal bend, guard heights, the grip diameter range, hand length). 21 new tools turn
that into checks and outputs.

- **`craft_review`** grades a model on one rubric (silhouette 15, proportion and real scale 15, edges 10, detail 15,
  materials 15, construction 10, topology and delivery 10, presentation 10) by running every audit below plus the
  existing bevel, material, detail and topology audits. Each axis is also rated 1-5 the way studio reviews do: below
  3 on any axis is not done, below 3 on silhouette or proportion means back to the blockout. It returns a grade, a
  verdict, whether the model is shippable, the fixes in the order a senior artist would give them, and the one fix to
  make next. Name the destination (render, game, marketplace, web or print) and it adds the checks that destination
  needs; a skinned model also gets `rig_check`.
- **`print_check`** runs a slicer's checks in a slicer's order: watertight, non-manifold edges and vertices, flipped
  faces, collapsed faces, the model crossing itself, wall thickness against each process (FDM 0.8 mm, SLA 0.5, SLS
  0.8, MJF 0.7), details too small to print, enclosed cavities that need escape holes, parts printed together too
  close to stay apart, overhangs past 45 degrees with the orientation that needs least support, and a size that is a
  unit mix-up or bigger than a printer bed.
- **`rig_check`** finds vertices with no bone weight, more than 4 influences, weights that do not sum to 1, weights
  leaking to the other side, joints outside the limb, IK chains drawn dead straight, unmatched left and right bones,
  unapplied or negative scale, and too many bones for AR. `fix=true` cleans the weights.
- **Game pipeline**:
  - `uv_check` is the UV validation a technical artist runs before a bake. It finds collapsed UV faces, stretch
    inside islands, islands at half or double the texel density of the rest, islands outside 0-1 or across a tile
    border, overlap, a layout that fills too little of the texture, and islands closer than mipmaps need at the real
    texture size (2 px at 256 up to 32 at 4K). It also finds baked textures whose gutter was left empty and a
    lightmap channel that overlaps.
  - `delivery_check engine=unreal|unity|godot|gltf` adds the engine's rules:
    - collision: more than 10 hulls, Unity convex colliders over 255 triangles, the render mesh used as collision;
    - LODs that save too little or move the pivot or bounds;
    - meshes with no collision, and heavy meshes with no LODs;
    - SM_/SK_/M_ names for Unreal, sockets left at the origin, and normal maps in the wrong green-channel convention;
    - texture memory as the engine compresses it (BC1, BC5, BC7, with mips).
  - `socket_add` places an attachment point (a `SOCKET_` empty that Unreal imports as a socket).
  - `asset_card` writes the readme a finished asset ships with: budgets and actuals, LODs, collision, sockets,
    textures and their memory, the rig, and the open items.
- **`auto_uv` now leaves the padding it promises.** Blender's unwrap scales its margin, so a cube got 4 px between
  islands where 8 were asked, while a wheel with 510 islands got 15 px. Islands are now packed again with the margin
  as an exact share of the texture. On meshes with hundreds of islands this is slower: the sedan went
  from 6 to 31 seconds.
- **Checks**:
  - `scale_check` knows the real size of about 75 kinds of object, guesses the unit when a model was built in
    centimetres or inches, and checks parts by name: seat and table heights, handle and grip thickness, door and
    window heads, stairs (riser, tread, 2R+T) and screw heads against ISO sizes.
  - `thickness_check` casts rays into the surface to measure wall thickness against the material's real range. It
    finds single-sided shells, paper-thin walls, cartoon-thick walls, uneven walls and hidden inner faces.
  - `stability_check` finds a centre of mass outside the footprint, a model that floats or sinks, a tippy base and a
    leg that stops short of the floor.
  - `silhouette_read` judges the outline from eight sides and the top and at thumbnail size: blobs, outlines that
    collapse when small, the best three-quarter angle for the hero camera.
  - `palette_check` finds neighbouring parts that merge in value, too few values, too many hue families and
    oversaturated colour.
  - `delivery_check` covers negative or uneven scale, modifier order, smooth shading smeared across flat faces,
    default names, origins for games or a store, empty material slots, textures without UVs, missing images, units
    and the triangle budget. It also catches roughness, normal and other data maps read as sRGB colour. For games,
    stores and the web it checks texture sizes and power of two, uneven texel density, concave n-gons, hard edges
    with no UV seam on normal-mapped parts, names with spaces, leftover hidden meshes and the usual triangle range
    for the kind of asset. `target=web` adds the AR viewer limits (100k triangles, 10 materials, 200 parts, 2048 px
    textures, one UV map, file size).
  - `shot_check` reviews the camera before a render: lens for the subject, straight-on views, tilted architecture,
    focus, colour transform, bounces, noise, resolution, key light at the camera, key-to-fill ratio.
  - `anatomy_check` finds tube legs, mirror-perfect figures, plain-sphere eyes, feet and hands out of proportion and
    poor balance.
- **Showing the craft**:
  - `breakdown_sheet` makes one portfolio sheet: beauty, clay, wireframe over clay, black silhouettes from three
    sides, colour flats, the UV layout, a close-up, a scale figure and the stats.
  - `lookdev` renders the model under studio, overcast and sun light, with grey and chrome balls.
  - `turntable` makes a seamless loop and a preview strip.
- **Game and store delivery**: `lod_generate` (LOD1-3 with the surface error of each), `collision_generate` (UCX_
  convex hulls, per part or boxes) and `clean_stack` (applies scale, adds an angle-limited bevel, and orders the
  stack the way artists do, ending in Weighted Normals). `add_fasteners` places real ISO socket-cap screws, button
  heads, hex bolts or rivets on a face at the size the part calls for.
- **Guides**:
  - `guide topic=craft` covers how artists judge a model and in what order.
  - `real_world` has the sizes: furniture, buildings, stairs, handles, kitchen items, people, vehicles, hardware,
    wall thicknesses, edge radii and gaps.
  - `delivery` covers units, names, origins, modifier order, budgets per platform and per asset, LODs, collision,
    colour spaces, texel density, web and AR limits, axes, UV padding and export.
  - `printing` covers watertight meshes, walls, features, clearances, overhangs, escape holes, strength and units
    for each process.
  - `rigging` gained what a rig needs before it ships, and `craft` the 1-5 rating, how to turn vague notes into
    fixes, and the fix-one-thing loop.
  - `game_pipeline` is the studio order from brief to engine, with each stage's numbers and the failures that most
    often reach a shipped game.
  - `presentation` and `topology` gained the research numbers.
  - The asset-quality skill adds a review step.
- `finalize_asset` now also runs `scale_check`, `stability_check` and `thickness_check`. High findings block a
  finished model.
- **Kits pass their own review.**
  - Housing trims, knobs, table legs, crowns, mouldings, books, barrel staves and hoops get angle-limited bevels and
    weighted normals.
  - Car glass is 4 mm thick instead of a single sheet.
  - The barrel's inner core no longer cuts through its staves.
  - Worn metal is a dark oxide over bright steel, so its bare patches have real metal reflectance.
  - Dark rubber, car trim, wheel hubs and grille backings are lifted from sRGB 5-10 to the 30-45 real black
    materials have.
  - The car's door shut lines built a grid hundreds of rows tall: the car went from 454k triangles to about 64k with
    no visible change. Its body's 85 concave five-sided faces are split into triangles, so every engine shades them
    the same.
  - Character rigs: elbows, wrists, knees and ankles are now centred in the limb as built (on stylised figures they
    sat at the skin or outside it), and the skin keeps at most 4 influences with no weight leaking to the other side.
    Both rigged characters now pass `rig_check` with no findings.
  - Measured with `craft_review` on eight kit models before and after: radio 96 to 99, car 89 to 94, person 98 to
    98, creature 94 to 98, barrel 87 to 97, table 89 to 98, bookcase 91 to 95, crate 99 to 99. The medium findings
    went from 18 to 0. 15 were fixed in the kits. The other 3 were false alarms, fixed in the checks: a model made of
    one wood counted as "one tone", and rounded feet were not counted as touching the ground. These are the tool's own
    scores, not an outside review.
- 40 new tests.

## 0.12.0 (2026-12-13)

Modelling from ordinary photos. Until now a reference had to be a drawing or a photo shot straight from the front,
side or top; most real references are three-quarter shots with perspective and a room behind. Seven new tools and
changes to five existing ones handle them.

- **`photo_load`** cuts the subject out of the photo. A new cut estimates the background behind every pixel from the
  image's edges (a wall that darkens downward, a table below a horizon) and treats a darker copy of the ground as
  shadow. On four test product shots it matches the true outline at IoU 0.99, 0.97, 0.97 and 0.94, where the cut
  available before scored 0.91, 0.28, 0.20 and 0.11. `photo_outline` takes a box, a traced outline, or named parts.
- **`photo_match_camera`** finds where the camera stood (yaw, pitch, roll, distance, lens, shift) by fitting the
  block-out to the photo's outline from many starting angles. Mirror-image views are told apart by the floor, by
  marked parts and by `view_hint`; `landmarks` pins points you are sure of. On a test kettle shot at yaw 35 and pitch
  22 it finds yaw 33 and pitch 22.
- **`photo_compare`** renders the model through the solved camera: overlap score, the regions that are missing or
  extra with the object responsible, the world point and the thickness in meters, a move and scale for every marked
  part, and a three-panel ghost image (photo, model from that camera, model over photo). `silhouette_compare` uses it
  for photos.
- **`photo_fit`** moves and resizes each part (keeping its shape) and refines the camera until the outline and the
  marked parts match, holding the real size from `subject_facts`.
- **`photo_point`** turns a pixel into a point on the model, the ground or the middle plane, and a 3D point into a
  pixel. **`line_compare`** finds creases, seams and steps that the photo or drawing has and the model lacks.
- `texture_project` projects a photo through its solved camera, with occlusion. `reference_load` takes a traced
  `outline_px`. The block-out and forms gates check photos too, and the reference guide has a photo method.
- 14 new tests.

**Measured with builders: no gain yet.** Haiku built two of the four new photo briefs on 0.11.0 and on the new tools
(one run each), and every result was scored against the hidden true object, through the photo's camera and from
four views the builder never saw. The new tools did not do better: kettle 0.80 / 0.85 (photo / hidden views) on
0.11.0 against 0.76 / 0.80, watering can 0.63 / 0.76 against 0.65 / 0.69. Reading the runs showed why: the automatic
cut had failed on those photos, so the camera was solved against a wrong outline (one builder stopped at 0.69) and
another had to trace the outline by hand. The new cut and `photo_fit` above came after those runs and have not been
measured with builders. QUALITY.md has the details.

## 0.11.0 (2026-12-12)

Anatomy, reflections and car feature lines, aimed at the three weaknesses reviewers named most in 0.10.0. Measured the
same way as 0.10.0 (Haiku builds the eight realistic briefs, all re-shot with the same photo look, four reviewers judge
blind against 0.10.0): **no measurable realism gain**, photoreal 4.00 against 4.00 (mean of four grades 4.27 against
4.28). The changes are no worse and look better up close, but they do not yet show at photo size. QUALITY.md has the
table and the reasons.

- **A real adult body.** `create_character` with realistic proportions builds the body from anatomy: ribcage, shoulder
  girdle and deltoids, chest, arm and leg muscle masses, a relaxed bent elbow, hands with fingers and thumb, a shirt
  that hangs from the chest, straight trouser legs and shaped shoes. The parts are joined by a new smooth union
  (signed distances meshed with surface nets) so they meet like flesh; the mesh is mirror-symmetric. Characters under
  8,000 triangles keep the voxel union, which decimates cleanly.
- **Reflection cards.** `studio_shot`'s photo look adds strip softboxes and black flags that only reflections see, so
  chrome and glass show crisp light and dark bands instead of a featureless grey (`reflection_cards=false` to leave
  them out).
- **Car bodywork.** `create_vehicle` sections are sampled evenly by arc length at 128 points (was 48), the glass sits
  inboard of a shoulder line, the sides tuck under to the sill, the crease is sharper, and both headlight reflectors
  match.
- Tests for the smooth union, the body's shoulders and elbow, the car's shoulder and the cards (376 headless tests).

## 0.10.0 (2026-12-12)

Realism. The aim is that any AI using ModelForge gets a model that reads as a photograph rather than a toy, without
having to know the tricks. Measured on eight briefs rewritten to ask for realism, built by a small model (Haiku) on
0.9.0 and on 0.10.0 and judged blind for photorealism: 3.50 before, 3.75 after (mean of four grades 3.97 to 4.28), with
seven of eight briefs level or better. That is a step, not the finish line: the details are in QUALITY.md.

- **Photographic beauty shots.** `studio_shot` has a new default `look=photo`: Cycles on the graphics card (OptiX or
  CUDA when present), one of Blender's own studio, outdoor or interior environments lighting the model and showing in
  glass, paint and chrome (`environment=`), AgX colour with a film-like contrast, and a depth of field worked out from
  the lens and the subject's depth so all of it stays sharp. Sampling stops after 75 seconds and the denoiser
  finishes the picture, so a busy or small graphics card cannot stall the call. `look=clean` is the old fast EEVEE look.
- **Real fur on animals.** `create_creature` quadrupeds grow strand fur (`fur=true`, the default): a few hundred
  thousand hair curves over the skin, coloured from the coat and its markings, short on the face, legs and paws,
  longer on the body, a ruff on foxes and wolves and a full brush on a bushy tail, combed back and down the legs, with
  a Principled Hair shader. `fur_length` and `fur_density` adjust it; `fur=false` keeps the bare sculpted skin.
- **Living eyes.** Creature and realistic character eyes have a clear wet cornea over a flecked iris with a dark
  limbal ring, so they reflect the surroundings instead of showing a painted highlight.
- **Realistic people.** With realistic proportions (`heads_tall` 6.5 or more) `create_character` builds the head from
  its anatomy (cranium, jaw and its angles, chin, cheekbones, brow ridge, a nose with bridge and nostril wings),
  life-size eyes under eyelids, shaped lips, and strand hair over the scalp (`strand_hair`). Clothes end in clean hems
  cut into the mesh at the neckline, sleeves, waist and shoe tops and sit a few millimetres off the skin. Skin
  scatters light more. The default triangle budget is now 40,000 so the face survives (low-poly budgets under 8,000
  keep the old painted zones and stay within budget).
- **Imperfect materials.** Every `material_preset` (and every kit material) now carries what real surfaces have:
  gloss smudged in patches, fine scratches on metal and glossy paint, and a little grime where surfaces meet.
  `pristine=true` turns this off.
- **Cars.** `create_vehicle` adds door shut lines and a shoulder crease, uses real glass, and its lamps are off in
  daylight by default (`light_glow=0`): clear lenses over chrome reflectors. Set `light_glow` for night scenes.
- **`guide topic=realism`**: what separates a photograph from a 3D model, which defaults already handle it, and how
  to judge a shot for what still gives it away. The start guide points to it.
- **`part_read_check`**: whether each named part looks like its job (wheels buried in the body, a block for a lever or
  knob, a square block or plain pole for an exhaust stack, joints thinner than the arms they join, wheels too small for
  the body); run by `finalize_asset` (medium findings come back as `quality_issues`) and the details gate.
- Benchmark: `benchmark/briefs_real/` holds realistic versions of eight briefs, `benchmark/REALISM_PROMPT.md` and
  `benchmark/realism.py` run a blind realism review where each reviewer sees every brief once and the versions
  alternate across reviewers (reviewers shown two versions of the same model side by side grade them the same).

## 0.9.0 (2026-12-12)

Built from a research pass over published modelling, topology, PBR, lighting, proportion and procedural-generation
guides (the numbers each check uses are in the guide topics below). 0.8.0 showed that a small model skips optional
checks, so 0.9.0 puts the checks where every build passes: the stage gates and `finalize_asset`.

- **Audits a senior artist runs before signing off** (group "Checks Blender does not have"):
  - `topology_report`: quads, triangles and n-gons; poles by valence and whether 6+ poles sit on curved areas; warped
    n-gons, stretched quads and density jumps, judged by what the mesh is for (subdivision, animation, game, print,
    render), with a triangle budget for games and a closed-solid check for printing.
  - `material_audit`: base colour against real reflectance ranges (non-metals sRGB 30-240, metals 180-255),
    metallic that is neither 0 nor 1, roughness left at the default or constant over a large area, metal-named
    materials that are not metallic. Glass, glowing materials and deliberate dark parts (pupils, holes) are exempt.
    `fix=safe` clamps the colours, snaps metallic and adds roughness variation.
  - `bevel_audit`: hard edges with no bevel on hard-surface parts, bevels too wide for the part or too small to
    catch light, one-segment bevels without harden normals, unapplied scale under a bevel, subdivision without
    support loops, and bevel sizes that disagree across an assembly.
  - `render_audit`: renders (or reads) the beauty shot and measures how much of the frame the subject fills,
    whether it touches the edge, clipped highlights, crushed shadows, exposure, how much of its outline blends into
    the background and the light ratio.
  - `detail_hierarchy`: sorts parts into big, medium and small forms and flags blockout-only models, missing
    secondary forms, everything the same size, and detail spread over every surface with no calm areas.
  - `proportion_check`: head count and eye line for a figure in a chosen style (realistic, heroic, stylised, chibi).
- **The checks run without being asked.** `build_stage` gates now use them: details checks bevels, the size
  hierarchy and (for subdivided parts) topology; surface checks material values; finish renders the beauty shot and
  fails if the subject touches the frame or fills too little of it. `finalize_asset` runs the bevel, material,
  hierarchy and (with a camera) render audits: high-severity findings and a too-small subject block `finished`, and
  medium ones come back as `quality_issues` (`audits=false` skips them).
- **Generators** (new group): `create_terrain` (hills, mountains, plateau, dunes; noise with thermal and drainage
  erosion, grass, rock and snow by slope and height, optional water), `create_rock` (boulders, slabs, tall stones,
  chunks with cut faces, resting on a face), `create_tree` (oak, birch, pine, spruce, palm, bush, dead; branching
  trunk mesh and leaf cards, conifers with branch planes), `create_building` (house, apartment, shop, tower,
  warehouse with recessed windows, floor bands, cornices, balconies, roofs) and `create_cable` (cables, ropes and
  string lights with real sag between points or objects).
- **`apply_wear`**: edge wear, dirt in cavities and near the ground, dust on top faces, rust on metal and scratches,
  from curvature masks it computes; coarse meshes get extra vertices first without changing their shape.
- **Guides:** new topics `topology`, `pbr_values`, `proportions`, `presentation` and `nature_and_cities`; `start`
  points at the audits and generators.
- **Measured** (blind Sonnet review, one Haiku build per brief, details in QUALITY.md): no measured quality gain on the
  truck, toaster and lamp (5.39 against 5.56 for 0.7.0 and 5.36 for 0.8.0 told to stage, inside reviewer noise).
  Without being told to, every builder acted on the audits (two to four `finalize_asset` calls each) and used 44 to
  55 commands against 48 to 114 for staged 0.8.0 builds. The generators are not covered by any brief yet.
- 166 tools, 358 headless tests (372 with the bridge, install and window suites).


## 0.8.0 (2026-12-12)

Built from 16 Blender tutorials (beginner to intermediate modelling, hard surface, characters, hair, materials,
nature scenes and cities). They all teach the same order of work: reference first, then big shapes only, then
supporting forms, then bevels and small parts, then materials, then presentation, checking from several views after
every step. 0.8.0 makes an AI work that way and verify each step.

- **Build in stages with gates.** `build_stage` runs plan, blockout, forms, details, surface, finish. `action=check`
  measures that stage's gate (sizes from the brief, parts connected, scale applied, parts named, symmetry, shading
  artifacts, bevelled edges, materials, colour count, triangle budget, requirements) and renders a contact sheet.
  `action=advance` only moves on when the check passed, nothing changed since, and the AI says it looked
  (`looked=true`, `notes` = what it saw). The silhouettes from front, side and top are kept when blockout, forms and
  details pass; later stages fail if the approved form changed, and `action=back` returns to an earlier stage.
  Tools from a later stage (bevels during blockout, materials during forms) add a `stage_note` to their result.
- **Checks Blender has no button for.**
  - `symmetry_check`: how much of the surface has no mirror match, where, and on which side; `fix=snap` pulls small
    drift back.
  - `surface_scan`: z-fighting (coplanar faces of two parts), surfaces passing through themselves, smooth shading over
    hard corners, warped n-gons, 6+ edge poles under subdivision, spikes and needle triangles, each with world
    locations and the fix.
  - `edge_analysis`: the angle histogram of a mesh, what kind of surface it is, the angle that separates hard corners
    from curves, and marking those edges as crease, bevel weight, sharp or seam with the matching modifier stack.
  - `repetition_check`: groups of identical copies that all face the same way at the same size; `fix=vary`.
- **Shaping by numbers.** `shape_along_axis` tapers, bulges, flares, points, bends and twists a mesh along an axis
  from a profile (a monotone curve, adding loops first when the mesh has too few). `scatter_on_surface` scatters
  copies with random size, turn and tilt, standing up or following the surface, filtered by slope, facing direction,
  vertex group or distance, kept apart and out of other objects, with colour variants.
- **Guides from the tutorials.** New `workflow` and `scenes` topics; `modeling`, `hard_surface_prop`, `texturing`
  (building a procedural material step by step), `lighting_rendering` and `common_flaws` gained the techniques and
  mistakes the tutorials teach. `start` now leads with the staged build.
- **Bookcase kit fix.** `surface_scan` found coplanar faces where the side boards met the top and where the crown
  moulding met its top board, which flicker in renders; the boards now stop inside the top and the crown top stands
  1 mm proud.
- **Measured** (blind Sonnet review, one Haiku build per brief, details in QUALITY.md): no measured quality gain.
  Truck, toaster and lamp scored 5.22 to 5.42 on average across three 0.8.0 rounds against 5.56 for 0.7.0, inside
  reviewer noise. Haiku used `build_stage` in 0 of 6 builds unless the brief told it to; told to, it passed every
  gate, and its toaster was the best toaster so far (6.92), but its truck and lamp were not better.
- 154 tools, 313 headless tests (327 with the bridge, install and window suites).

## 0.7.1 (2026-12-12)

- **Four-legged species.** `create_creature` takes `species`: fox, wolf, dog, cat or bear. Each has its own build,
  head, snout, ears (pointed, floppy or round), tail (bushy with tufts, thin, plain or stub), eye size, pupils (cats
  and foxes have vertical slits) and coat markings: a fox's white chest, muzzle and tail tip with dark socks, a wolf's
  saddle, a tabby's stripes and a bear's light muzzle. `bulk`, `leg_length`, `snout`, `ear_style`, `tail_style` and
  `markings` override any species. The nose has its own glossy material.
- **Smooth skin on fused creatures.** Parts are built with enough segments for the voxel size, so large parts no
  longer leave a grid of straight lines and rings on the skin (this also changes `blob_blockout`, the toad and the
  character). Creatures are smoothed after fusing (Taubin smoothing, which does not shrink them), and their smooth
  normals are copied onto the reduced mesh.
- **Much faster creature and blob builds.** Each part is built in its own small mesh and joined once. A fox
  took 280 seconds during development and now takes about 11.
- **Measured** (blind Sonnet review, one Haiku build per brief, details in QUALITY.md): in the second pool the fox went
  from 4.33 with 0.7.0 to 6.83. The cat (a new brief) went from 4.67 to 5.17, which is within reviewer noise. The kit
  was tuned on the fox, so the fox is no longer a held-out brief.
- 147 tools, 300 headless tests (314 with the bridge, install and window suites).

## 0.7.0 (2026-12-12)

Aimed at the gap the benchmark showed between a small model and a strong one using the same tools (Haiku 4.48 against
Fable 7.24 out of 10): the small model knew what to make but not how to make it look finished. 0.7.0 moves that know-how
into the tools.

- **Kits: a finished subject in one call.** `create_vehicle` (hatchback, sedan, coupe, SUV, van, pickup: a lofted body
  with the wheel arches and pickup bed cut out, recessed glass that follows the body, bumpers, lights, grille, plates,
  handles, mirrors, axles and wheels), `create_character` (proportioned by head count, one fused skin with sleeves and
  hands, eyes, brows, mouth, hair, a 19-bone rig, smooth skinning and an optional looping walk), `create_creature` (a
  toad or a four-legged animal, with a lighter belly, mottled skin and real eyes), `create_furniture` (bookcase with
  books, cupboard, chest of drawers, table) and `create_container` (barrel, crate). Each returns its parts, its
  materials and a `next` step.
- **Parts that sit on the real surface.** `create_housing`, `create_grille`, `create_knob` (knob, dial, button,
  toggle), `create_handle` and `surface_panel` take `on`, `side` and `at`, ray-cast onto the target and align to its
  normal, so a knob on a rounded radio touches it with no gap. A miss is an error with a hint, not a floating part.
  `snap_to_surface` closes the gap for anything already placed.
- **`critique`** measures a model for the flaws blind reviewers mark down most: parts that float free of whatever
  leads to the ground, raw primitives with razor edges, visible faceting, missing, flat or single materials, too few
  triangles for the size, and a beauty shot where the subject is small, cut off or off-centre. Each issue comes with
  the tool call that fixes it, and the result has a 0-100 score.
- **Recipes in the guide.** New `guide` topics: kits, common_flaws, hard_surface_prop, vehicle, character, creature,
  furniture, container. The start guide now sends the model to a kit first, then to `critique` and `studio_shot`.
- `render_final` warns when the subject is behind the camera, cut off by the frame, fills less than half of it or sits
  far off-centre.
- `requirements action=mark` takes several verdicts at once (`items=[{id, status, evidence}]`).
- **Measured** (blind Sonnet review, one Haiku build per brief, details in QUALITY.md): Claude Haiku with 0.7.0 scored
  6.26 on the seven benchmark briefs against 4.52 with 0.5.0, and met 63 of 69 requirements against 52; the gap to
  Claude Fable with 0.5.0 (7.02 in the same pool) shrank from 2.50 to 0.76. On three new briefs without a kit the gain
  was smaller and uneven (4.72 to 5.72; the fox got worse).
- 147 tools, 299 headless tests (313 with the bridge, install and window suites).

## 0.6.0 (2026-12-12)

- **The add-on updates itself.** When Blender opens it asks GitHub for the newest release of this project; a newer
  add-on zip is downloaded, checked (only this repository's release asset, only `modelforge/*.py` and the tool
  list, must be a higher version) and installed for the next start. The old version is kept in
  `~/.modelforge/addon_backups`. "Update automatically" in the preferences turns it off, as does
  `MODELFORGE_NO_UPDATE=1`; "Check for Updates" runs it on demand. This is the add-on's first outgoing connection;
  it sends nothing about the scene.
- **The bridge follows the add-on.** The add-on notes where its tool list is, and the bridge uses it when it is
  newer than its own copy, so a self-updated add-on does not need a bridge reinstall to show new tools.

## 0.5.0 (2026-12-12)

A quality round aimed at what the blind reviewers marked down most: flat, uniform surfaces and plain parts.

- **`material_preset`** (new) makes a finished material in one call: wood with grain that runs along each part, car
  paint, painted metal, chrome, brushed and worn metal, brass, rubber, plastic, bakelite, glass, ceramic, fabric,
  leather, skin, paper, stone, emissive. Patterns are sized to the object and differ a little from part to part.
- **`create_wheel`** (new) builds a wheel with a treaded tyre, rim, spokes or a disc, hub cap and lug nuts.
- **`cut_details` cannot wreck a part.** A groove narrower than its own line width is cut as one slot, and a cut that
  would remove far more than its own size is undone and left out with a note.
- **Reference outlines keep thin separate parts.** 0.4.0 dropped any piece under 3 % of the subject as a speck, which
  also dropped an exhaust stack drawn beside a truck and so scaled the whole reference wrongly. The cut-off is now 1.5 %.
- The finish check and the benchmark scorer read the colour of procedural materials.
- 135 tools, 273 headless tests (287 with the bridge, install and window suites).

## 0.4.0

Modelling from reference images now follows the order working artists use. Prompted by a pistol built from one side
picture that came out as flat slabs at the wrong proportions.

- **Subject box fixed.** The measured size of a reference's subject included every stray speck of glow or noise in the
  image, so a 216 px pistol was read as 289 px. The subject is now the largest region plus any other sizeable piece;
  specks are dropped from the box and from silhouette comparisons. `subject_px` on `reference_load` and
  `reference_calibrate` sets the box by hand.
- **`subject_facts`** (new) records the subject's name and real width, depth and height, where they came from and which
  are guesses; reports dimensions no picture shows; checks each picture's proportions against the numbers; `check`
  measures the model against them.
- **`shape_section`** (new) gives an extruded outline a real cross-section: round or chamfer the rim on chosen sides or
  inside a box, taper the thickness. A width too large for a thin part is reduced instead of folding the part over.
- **`surface_pattern`** (new) writes checkering, ribs, stippling and grooves into the normal map at real pitch and depth,
  inside an outline drawn in a view plane. `cut_details` points to it when given many small cuts.
- **Form before detail.** With a reference loaded, `cut_details` and `surface_pattern` refuse to run until
  `silhouette_compare` has scored the block-out at 0.85 or more (`skip_blockout_check` overrides).
- **Clay renders show relief head-on**: a raking shadow and stronger cavity shading, so shallow cuts no longer vanish
  when the camera looks straight at a face.
- Guide topic `reference` rewritten around the ten steps: facts, subject box, scale, block-out per part, sections,
  silhouette check, secondary geometry, tertiary texture, bevels, stop rule.
- 133 tools, 265 headless tests.

## 0.3.0 (2026-12-11)

Fixes for the six weak spots the 0.2.0 benchmark left. 130 tools (was 128), 247 headless tests (was 230).

### Added
- `cut_details`: windows, panels, door lines and holes cut into a part as real geometry (recess, groove, hole), drawn
  in a view plane; a recess follows a sloped surface and can take its own material.
- `retopologize`: a dense sculpt becomes a light quad mesh in one call, with the sculpt's detail baked to a normal map
  and its colours to a texture. Falls back to decimation when the quad remesher cannot process the mesh.
- `create_profile_mesh reference=...`: traces the outline from a reference image's silhouette; `region` traces one part.
- `armature_bind method=parts`: each separate piece follows the bone running through it and bends only at a joint.
  `automatic` now picks this for meshes made of separate simple blocks, and `smooth` for everything else.
- `texture_bake`: normal bakes report `detail`, warn when the result is flat, take `strength`, and darken creases in
  the colour, roughness and AO textures (`cavity`) so baked detail shows at render size.
- `texture_fill feather`: region edges are feathered by default; `normal_direction` uses smooth normals.
- `render_final auto_background`: a still that is mostly near-black because the world is black gets a neutral grey
  world and is rendered again.

### Changed
- `texture_paint`: a brush edge fades over at least 1.5 texels, whatever the hardness.
- `lighting_preset three_point` world is lighter (0.32 grey).
- `render_final` counts near-black pixels (under 0.1 on screen), not only pure black.

## 0.2.0 (2026-12-11)

Quality pass: higher output quality, sturdier for weaker models. 128 tools (was 121), 230 headless tests (was 200).

### Added
- `bevel_hard_edges`, `blob_blockout`, `auto_uv`, `walk_cycle`, `studio_shot`, `requirements`, `finalize_asset`.
- Every result of a scene-changing tool carries `next`, the sensible following step. Every error carries a hint.
- `export_model` refuses with `NOT_FINISHED` while critical issues remain (`allow_issues=true` overrides).
- `render_final` checks a still for blown-out and black areas, corrects exposure, and reports `picture`.
- `benchmark/`: seven briefs, three-way scoring, weak and strong runs, pooled blind review, comparison images.
- `COVERAGE.md`, `QUALITY.md`, `research/loop-1.md` to `loop-6.md`, `LICENSE` (GPL-3.0-or-later).

### Changed
- Arguments are forgiving: option case, `object`/`objects`, `name`, common synonyms, Git-Bash paths on Windows.
- `armature_bind` fills vertices that automatic weights leave empty and normalises weights.
- `sculpt_stroke` moves near-miss stroke points onto the surface.
- `camera_create` fits the whole subject for the picture's shape.
- `lighting_preset three_point` uses a mid-grey world, not near-black.
- `material_create assign_to` accepts a list.
- Guide topic `start` leads with the short path.

### Fixed
- Pictures and renders failed on Windows paths longer than 260 characters.
- Default output folder was not created before the first render.

## 0.1.0
First version: 121 tools across modeling, texturing, PBR, sculpting, animation, physics, video and general reach.
