# ModelForge

**Let an AI model in Blender, and check its own work.**

**Website with setup steps and benchmarks: https://stripesvr.github.io/ModelForge/**

ModelForge is a Blender add-on plus an MCP server. Claude (or any AI that can call tools) gets 232 typed
tools to model, texture, sculpt, light, render, animate, rig and simulate in your Blender, with a way to see
and measure every result.

## Start here

| I want to... | Read |
|---|---|
| Install it and make my first model | **[Tutorial](docs/TUTORIAL.md)** (15 minutes, step by step) |
| Know what to type to get good results | **[How to prompt](docs/PROMPTING.md)** (requests you can copy) |
| Look up a tool | [docs/tools.md](docs/tools.md) (all 232, with arguments and examples) |
| Read the methods the AI follows | [docs/guide.md](docs/guide.md) |
| Use something other than Claude | [docs/other-ai-clients.md](docs/other-ai-clients.md) |
| Know what does not work yet | [BLOCKERS.md](BLOCKERS.md), [QUALITY.md](QUALITY.md), [COVERAGE.md](COVERAGE.md) |

## Install in short

```
git clone https://github.com/stripesvr/ModelForge.git
cd ModelForge
python -m venv .venv
.venv\Scripts\activate            (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
pip install ./bridge
python scripts/build.py
```

1. In Blender: Edit > Preferences > Add-ons > Install from Disk > `dist/modelforge-0.4.0.zip`, and tick it.
   (The same zip is on the [Releases page](https://github.com/stripesvr/ModelForge/releases/latest).)
2. Press `N` in the 3D view. The ModelForge tab should say `Listening on 127.0.0.1:9876`.
3. Register the bridge with your AI client. For Claude Code:

   ```
   claude mcp add modelforge --scope user -- "C:\path\to\ModelForge\.venv\Scripts\modelforge-bridge.exe"
   ```

4. Ask for something:

   > Using ModelForge, make a coffee mug 9.5 cm tall with a handle. Follow the guide and show me a render.

The [tutorial](docs/TUTORIAL.md) explains each step and what to do when one fails.

## How it works

```
AI client  <-- MCP (stdio) -->  modelforge-bridge  <-- TCP 127.0.0.1:9876 + token -->  add-on inside Blender
```

- **Typed tools, not free-form code.** Every argument is checked. A failed call is rolled back and comes back
  with an error code, a hint and Blender's own messages, so the AI can fix it without you looking.
- **It can see.** Renders come back to the AI as pictures: clay, shaded, normals, contact sheets.
- **It can measure.** Outline score against a reference picture, colour score, mesh validation, real-world
  size checks, a finish gate.
- **It has a method.** The `guide` tool returns step-by-step workflows with the numbers that mean "done".
- **You can undo.** Every change is checkpointed; `restore` puts things back.
- **Nothing leaves your machine.** Localhost only, with a token. See [Safety](#safety).

## What the tools cover

- **Files, renders, budgets, stacks, rigs, kits and looks** (0.17.0): `file_check` audits a .blend before it travels,
  `render_plan` reads render settings for waste and can estimate the time, `scene_budget` counts triangles, draw calls
  and texture memory against a platform, and `roundtrip_check` exports, reimports and compares. `modifier_audit` reads
  modifier stacks and boolean cutters, `bake_check` measures the cage, `lod_check` verifies LODs and collision and
  `simulation_check` finds physics settings that explode. For rigs: `rig_logic_check`, `action_check`, `joint_check`,
  `fit_check` and `mechanism_add` (wheels, hinges, pistons, gears with Python-free drivers). For levels:
  `create_wall_kit`, `kit_check` and `level_check`. For looks: `toon_setup` and `camera_rig`. Six guide topics hold
  the numbers.
- **Animation, game systems and VR bodies** (0.16.0): `animation_check` reviews a clip the way a lead does in dailies
  (pops, a loop seam that jumps, linear spacing, dead holds, a stiff torso, no overlap, rotations that spin the long way,
  floating feet, arms with the same-side leg); `animation_budget` is the contract with code (names, events, root motion,
  memory raw and compressed). `walk_cycle` now turns the pelvis and lets the chest and head follow, `secondary_motion`
  swings tails, ears and hair on springs that close their loop, `idle_animate` keys a moving hold with breathing and
  blinks, and `combat_animate` keys attacks and hit reactions from shipped frame data with hitstop and event markers.
  `skeleton_check` measures a game skeleton (bone budget, root, mirrored rolls, twist bones); `create_vr_avatar` builds
  a head-and-hands body with stretching arms and a reach clamp, and `vr_check` reviews it against the comfort rules.
  `guide topic=animation_craft`, `game_animation` and `vr_bodies` hold the numbers.
- **Texturing, damage and weapons** (0.15.0): `blood_paint` paints blood in three states (wet, tacky, dry) as drops,
  pools, drips that run downhill, spatter that points back to its source, smears and trails, and each surface takes it
  its own way (cloth soaks and wicks, metal beads, stone keeps a ragged edge); `wound_paint` cuts through skin, fat and
  muscle, ages bruises, chars burns and smooths scars; `grime_paint` puts dust, mud, rust, carbon, heat tint and hand
  wear where they collect. `texture_review` runs the five review passes and scores the result, `texture_budget` counts
  texture memory and import settings per engine, and `weapon_check` measures a weapon against real dimensions and
  finishes. `guide topic=texturing_craft`, `blood_and_gore` and `weapons` hold the numbers.
- **People and animals, judged by anatomy** (0.14.0): `figure_check` puts a figure on the head-unit rail (the crotch
  at half the height, the knee at 28%, hand 11%, elbow at the navel, eye size and spacing) and can draw it;
  `species_check` judges a four-legged animal's stance, foot posture, joint directions, belly clearance and size
  against its species; `pose_test` bends a rigged body to the extreme poses reviewers use and measures pinching, lost
  volume, twist collapse and skin through skin; `gait_check` reads footfall order, duty factor, skating and body bob
  off a walk; `face_shapes_check` checks blend shapes against the 52 ARKit names and flipped sides.
  `create_creature rig=true walk=true` gives an animal a 34-bone rig and a planted walk or trot, `walk_cycle` plants
  the feet of a biped, and the character and bear kits were corrected where these checks found them wrong.
  `guide topic=human_anatomy`, `animals` and `rigging_bodies` hold the numbers.
- **Judged the way artists judge** (0.13.0): `craft_review` grades a model on the rubric experienced 3D artists use
  (silhouette, proportion and real scale, edges, detail, materials, construction, topology and delivery,
  presentation) and lists the fixes that matter most first. Behind it are new checks: `scale_check` knows the
  real size of about 75 kinds of object, common furniture and building heights, stair rules and ISO screw sizes,
  and catches models built in centimetres; `thickness_check` finds paper-thin, single-sided and cartoon-thick walls
  against real material thicknesses; `stability_check` finds models that would tip, float or stand on a short leg;
  `silhouette_read` judges the outline from eight sides and at thumbnail size and picks the hero angle;
  `palette_check` finds parts that merge in value; `delivery_check` finds what trips up a buyer or a game engine
  (modifier order, smeared shading on flat faces, origins, units, missing images, data maps in the wrong colour space,
  texture sizes, n-gons, budgets for the kind of asset, and with `target=web` the AR viewer limits); `print_check` runs
  a slicer's checks for FDM, SLA, SLS or MJF (watertight, wall thickness, tiny details, escape holes, clearances,
  overhangs and the best orientation); `rig_check` finds unweighted vertices, more than 4 influences, weights leaking
  across, joints outside the limb and dead-straight IK chains; `uv_check` validates UVs before a bake (stretch, density
  per island, overlap, padding at the real texture size, empty gutters, the lightmap channel); `delivery_check
  engine=unreal|unity` adds collision limits, LOD chains, naming, sockets and texture memory; `shot_check` reviews the camera,
  lens, focus and lights before rendering; `anatomy_check` finds tube legs, mirror-perfect figures and plain-sphere
  eyes. To show the craft: `breakdown_sheet` (beauty, clay, wireframe, silhouettes, colour flats, UV layout, a
  close-up and a scale figure on one sheet), `lookdev` (studio, overcast and sun side by side), `turntable` (a seamless loop). For games:
  `lod_generate`, `collision_generate` and `clean_stack` (a modifier stack in the order artists use). `add_fasteners`
  puts real ISO screws, bolts and rivets on a surface. `socket_add` makes engine attachment points and `asset_card`
  writes the asset's readme. `guide topic=craft`, `real_world`, `delivery`, `printing` and `game_pipeline` hold the
  numbers. The kits now pass this review themselves: bevelled trims, legs and hoops, flat-shading faces, glass with
  real thickness and real reflectance for dark rubber, trim and iron.
- **Realism by default** (0.10.0): `studio_shot` renders like a product photograph (Cycles on the graphics card, a real
  studio environment that glass, paint and metal reflect, film-like AgX colour, a lens aperture, bounded render time).
  Animals from `create_creature` grow real strand fur coloured from their coat, with clear-cornea eyes. Realistic
  people from `create_character` get an anatomical head, life-size eyes under eyelids, shaped lips, strand hair and
  clothes with clean hems. Material presets carry the smudges, scratches and contact grime real objects have
  (`pristine=true` for a showroom-new look), and cars have door shut lines and lamps that are off in daylight.
  `guide topic=realism` lists what still gives a model away. Since 0.11.0 realistic people have an anatomical body
  (shoulders, chest, arm and leg muscle joined smoothly, a relaxed elbow, fingers and thumb), the photo look adds
  softboxes and flags that chrome and glass reflect, and car bodies have a shoulder line with the glass set inboard.
- **Staged building with checks** (0.8.0): `build_stage` takes a model from plan through blockout, forms, details,
  surface and finish. Each stage ends with measured checks and a contact sheet, and the next stage opens only when
  they pass. The approved silhouette is kept, so later stages cannot drift from it.
- **Audits an artist runs before signing off** (0.9.0): `topology_report`, `material_audit` (real reflectance and
  roughness ranges, `fix=safe`), `bevel_audit`, `render_audit` (framing, exposure, separation from the background),
  `detail_hierarchy` (big, medium and small forms), `part_read_check` (whether each named part looks like its job:
  buried wheels, a block for a lever, a plain pole for an exhaust stack, joints thinner than their arms) and
  `proportion_check` (head count, eye line). The stage gates and
  `finalize_asset` run them without being asked. Also `symmetry_check`, `surface_scan` (z-fighting, self-intersection,
  bad shading), `edge_analysis` and `repetition_check`.
- **Generators** (0.9.0): `create_terrain` (eroded hills, mountains, plateaus, dunes), `create_rock`, `create_tree`
  (oak, birch, pine, spruce, palm, bush, dead), `create_building` (house, apartment, shop, tower, warehouse),
  `create_cable` (cables, ropes, string lights with real sag) and `apply_wear` (edge wear, dirt, dust, rust).
- **Kits: finished subjects in one call** (0.7.0): `create_vehicle` (hatchback, sedan, coupe, SUV, van, pickup with
  cut arches, recessed glass, lights, mirrors, wheels), `create_character` (proportioned by head count, one fused
  skin, eyes, hair, a 20-bone rig and a looping walk), `create_creature` (a toad, or a fox, wolf, dog, cat or bear
  with its own ears, tail, snout and coat markings), `create_furniture` (bookcase with books, cupboard, chest of drawers, table) and `create_container` (barrel,
  crate). Parts that mount on another object's real surface with no gap: `create_housing`, `create_grille`,
  `create_knob` (knob, dial, button, toggle), `create_handle`, `surface_panel`; `snap_to_surface` closes gaps.
  `critique` measures a model for the flaws reviewers mark down (floating parts, raw primitives, flat materials,
  a small or off-centre beauty shot) and returns the call that fixes each. The `guide` tool has a recipe per subject.
- **One-call good practice**: `requirements` turns the request into a checklist and measures it;
  `blob_blockout`, `bevel_hard_edges`, `cut_details` (windows, panels and door lines as real geometry),
  `retopologize` (a light mesh from a sculpt, detail baked), `auto_uv` and `walk_cycle` each do a craft step the way
  an artist would;
  `finalize_asset` cleans the model and says whether it is finished; `studio_shot` lights, frames, exposes and
  renders it. Every result ends with `next`, the sensible following step.
- **Modeling**: primitives, edit-mode tools, modifiers, curves, text; `validate_mesh` scores the topology.
- **From reference images**: `subject_facts` records the real size and flags guesses; `shape_section` gives
  extruded parts a real cross-section; `silhouette_compare` scores the shape per view and says where it is
  wrong; `surface_pattern` puts checkering, ribs and stippling in the normal map.
- **From ordinary photos** taken at an angle, with a room or table behind: `photo_load` cuts the subject out,
  `photo_match_camera` finds where the camera stood (angle, lens, distance) by fitting the block-out to the
  outline, and `photo_compare` then shows the model through that camera over the photo and says which part is
  too big, too small or in the wrong place, in meters. `photo_fit` moves and resizes the parts to match,
  `photo_point` turns a pixel into a 3D point, `line_compare` finds creases and seams the model lacks, and
  `texture_project` projects the photo's colours through the solved camera.
- **Texturing**: paint by 3D position (`texture_fill`, `texture_paint`), project reference images onto the
  model (`texture_project`), procedural materials, PBR maps, baking; `color_compare` scores the colours
  against a reference and returns the exact paint call that fixes each wrong area.
- **PBR textures**: `pbr_generate` makes complete tiling materials (bricks, tiles, planks, stone, concrete, metal
  plates, rusty metal, fabric) with matching base colour, roughness, metallic, height, normal and AO maps;
  `pbr_create` gives an object a paintable set, after which one paint call writes colour, roughness, metallic
  and height together and the normal map follows; `pbr_inspect` checks the set and shows it lit; `pbr_export`
  writes the maps for game engines (separate or packed ORM, OpenGL or DirectX normals).
- **Sculpting**: ten brushes, dyntopo, multires, voxel remesh.
- **Scene and output**: lighting presets, cameras, world, final renders and animations to files.
- **Animation, rigging, physics**: keyframes, shape keys, constraints, armatures and skinning, rigid bodies
  and cloth; `animation_contact_sheet` shows motion as a strip of frames.
- **Video, tracking, effects**: video editing (`sequence_add`, `sequence_edit`, `sequence_info` with a rendered
  preview of the cut), animation-curve and NLA editing, camera tracking from footage (`motion_track`), grease
  pencil drawing, hair and fur, smoke, fire and liquid with measurements, add-ons, preferences, GPU rendering.
- **Everything else in Blender**: `blender_search`, `operator_call`, `data_set` and `node_edit` reach any
  operator, any setting and any node graph, with arguments checked against Blender's own definitions.
- **Knowing when it is done**: `asset_check` is a one-call quality gate; `guide` returns step-by-step
  workflows with the numbers that mean "done", so a model that has never used Blender has a method to follow.

Tested on Blender 5.1.1, Windows 11. Written to work on Blender 4.2 LTS and later, and on Linux and
macOS, but those were not run. See BLOCKERS.md.

## Install in full

You need Blender 4.2 or newer and Python 3.10 or newer.

1. Set up Python and build the add-on zip, from this folder:

   ```
   python -m venv .venv
   .venv\Scripts\activate            (macOS/Linux: source .venv/bin/activate)
   pip install -r requirements.txt
   pip install ./bridge
   python scripts/build.py
   ```

   This writes `dist/modelforge-0.4.0.zip`.

2. In Blender: Edit > Preferences > Add-ons > the arrow menu at the top right > Install from Disk, pick
   the zip, and tick **ModelForge MCP**.

3. In the 3D view press `N` and open the **ModelForge** tab. It should say
   `Listening on 127.0.0.1:9876`.

   ![The ModelForge sidebar tab](docs/npanel.png)

4. Tell Claude about the bridge. Copy `.mcp.json.example` to `.mcp.json` in the folder where you run
   Claude Code. If `modelforge-bridge` is not on your PATH, use the full path to it inside the virtual
   environment (`.venv\Scripts\modelforge-bridge.exe` or `.venv/bin/modelforge-bridge`).

5. To give Claude the workflow as well, copy `skills/reference-modeling` into `.claude/skills/` of that
   folder.

The [tutorial](docs/TUTORIAL.md) covers the same steps in more detail, including Claude Desktop.

The first time the server starts it creates a random token, stores it in the add-on preferences and
writes a copy to `~/.modelforge/token`. The bridge reads that file, so there is nothing to paste.

## Five-minute quickstart

With Blender open and the tab showing "Listening":

1. Check the connection from a terminal:

   ```
   modelforge ping
   modelforge call create_primitive "{\"type\": \"cube\", \"name\": \"Crate\", \"dimensions\": [1, 1, 0.5]}"
   modelforge call validate_mesh "{\"object\": \"Crate\"}"
   ```

   The cube appears in Blender and the calls show up in the sidebar tab.

2. Start Claude Code in the folder with `.mcp.json` and ask for something small:

   > Make a mug 9.5 cm tall with a handle, check it from the front and side, and show me a render.

   Claude will call `create_profile_mesh`, `validate_mesh`, `render_view` and so on. Renders come back to
   it as images.

3. With reference images:

   > Model this from front.png, side.png and top.png. It is 80 cm tall.

   Claude records the real size, loads the images, sets the scale, blocks the shape out part by part, gives
   each part its cross-section, and then loops: compare, fix the biggest mismatch, compare again, until each
   view scores 0.92 or the score stops improving. Detail tools stay locked until the outline scores 0.85.

   A photo taken from any angle works too ("Model this kettle from kettle.jpg, it is 24 cm tall"): Claude finds
   the camera from the photo and compares the model through it.

To undo anything Claude did, ask it to restore a checkpoint, or call `modelforge call restore`.

### Without opening Blender

The add-on also runs in a background Blender, straight from this folder:

```
blender -b --factory-startup --python scripts/blender_boot.py -- --serve --empty
```

Everything works there except `viewport_capture`, and sculpt strokes use the built-in engine instead of
Blender's brushes (see "Sculpting" below).

## The demo

```
python demo/run_demo.py
```

Takes about 20 seconds. It starts a background Blender, loads `demo/references/front.png`, `right.png`
and `top.png`, and builds a toy truck through the same tools Claude uses. Results go to `demo/output/`:
`iteration_log.md` (score per view per step, validation, final size), an overlay image per view per step,
final renders, `truck.blend` and `truck.glb`.

| # | Step | Front | Right | Top |
|---|---|---|---|---|
| 1 | block-out: bounding box | 0.613 | 0.605 | 0.875 |
| 2 | wheels + ground clearance | 0.676 | 0.671 | 0.875 |
| 3 | primary volumes: chassis, cab, cargo | 0.850 | 0.955 | 0.930 |
| 4 | secondary: widths, windshield slope | 0.957 | 0.972 | 1.000 |
| 5 | tertiary: exhaust stack | 1.000 | 0.996 | 1.000 |
| 6 | finish: bevels, shading | 1.000 | 0.996 | 1.000 |

No reference art came with the project, so the three images are silhouettes of a known test mesh, made
by `demo/make_references.py`. That is why the score gets so close to 1: the target is built from the
same kinds of shapes. Real drawings or photos will level off lower.

### Texturing, lighting and physics

```
python demo/run_texture_demo.py
```

About a minute. It models a crate, unwraps it, paints a wood texture with a darker frame, plank gaps and
iron bolts, bakes ambient occlusion, runs the quality gate, lights and renders it, then drops it onto the
ground with rigid-body physics. It uses 25 different tools and no free-form Python. Results go to
`demo/output_textured/`: `final_render.png`, `albedo_contact_sheet.png` (unlit, four views),
`drop_contact_sheet.png` (six frames of the fall), `crate_color.png`, `crate_ao.png`, `uv_layout.png`,
`report.md`, `crate.blend` and `crate.glb`.

## Quality and coverage

- [QUALITY.md](QUALITY.md): benchmark scores before and after the quality pass, for a strong and a weaker model,
  with what still looks weak.
- [COVERAGE.md](COVERAGE.md): which parts of Blender have a dedicated tool, which are partial, which are not covered.
- `benchmark/`: the seven briefs, the scorer and the runs. `benchmark/compare/` has before-and-after pictures.
- [CHANGELOG.md](CHANGELOG.md). Licence: GPL-3.0-or-later ([LICENSE](LICENSE)), as Blender add-ons must be.

## Tests

```
python scripts/run_tests.py            everything this machine can run
python scripts/run_tests.py --no-gui   skip the suites that open a Blender window
```

Run it with the virtual environment's Python. Blender is found through the `BLENDER` environment
variable, then PATH, then the usual install folders.

| Suite | What it covers |
|---|---|
| generated files | `docs/tools.md` and the bridge's schema copy match `schema/tools.json` |
| headless Blender (520 tests) | every geometry, scene, modifier, UV, material, render, reference, photo, comparison and checkpoint tool; golden mesh statistics; golden renders within 2%; known-answer silhouettes (cube, sphere against a disc, vase) |
| end to end (4 tests) | a scripted MCP client through the real bridge and socket to a background Blender; wrong token; Blender not running; the escape hatch |
| add-on zip install (2 tests) | installs the zip into an empty Blender user folder, checks the token, takes the sidebar screenshot |
| native sculpt (8 tests) | Blender's own brushes, dyntopo, multires and viewport capture in a Blender window |

The last suite and the screenshot need a display. On a Linux machine without one, run the whole thing
under `xvfb-run -a python scripts/run_tests.py`; otherwise they are skipped and the summary says why.

## Sculpting

`sculpt_stroke` has two engines:

- **native**: Blender's sculpt brushes (Clay Strips, Draw, Inflate, Grab, Smooth, Crease, Pinch, Flatten,
  Snake Hook, Mask). Needs a Blender window, because the brush operator works through a 3D view. Supports
  dyntopo and multires.
- **numpy**: a built-in version of the same ten brushes that moves existing vertices. Works in a
  background Blender and gives the same result every run. It cannot add geometry, so use `voxel_remesh`
  for more detail.

`engine: "auto"` (the default) picks native when a window exists and numpy otherwise, and the result says
which one ran.

### PBR textures

```
python demo/run_pbr_demo.py
```

About two minutes. Part one generates all eight tiling materials and renders them on spheres
(`demo/output_pbr/library.png`, with a `maps_<name>.png` per material showing every map). Part two paints a
steel crate material by material: green paint, pressed panel grooves, rust along the bottom, bare steel on
worn edges, raised rivets, smoother scuffs on the lid (`crate_render.png`, `crate_maps.png`, exported maps in
`crate_maps/`, `crate_pbr.glb`).

## Reaching all of Blender

Dedicated tools cover the common jobs. For anything else there are four general tools, and none of them
runs text as code:

| Tool | What it does |
|---|---|
| `blender_search` | Finds operators, node types, modifiers, constraints and tools by keyword. |
| `operator_describe`, `operator_call` | Runs any Blender operator by id with arguments checked against its definition, in the mode and on the object you name. |
| `data_describe`, `data_get`, `data_set` | Reads or changes any property by path, e.g. `objects["Cube"].modifiers["Bevel"].width` or `scene.cycles.samples`. Values are checked against the property's type, range and choices. |
| `node_edit`, `node_inspect` | Builds shader, Geometry Nodes, world and compositor graphs node by node. |

Operators that run scripts, change preferences, or read and write files are refused, as are properties
that can carry a script (driver expressions, text blocks, script nodes). Files go through `save_blend`,
`export_model`, `import_model`, `texture_save` and `render_final`, which make backups first.

Units are the same everywhere: meters, degrees, and colours as seen on screen (sRGB 0-1, a hex colour
divided by 255). Note that this changed `material_create`: its colours used to be linear values.

## Safety

- **No data leaves the machine.** The add-on listens on 127.0.0.1; the bridge talks only to that local socket and
  to the MCP client that started it. There is no telemetry. The one outgoing connection is the update check: when
  Blender opens, the add-on asks GitHub for this project's newest release and, if it is newer, downloads that zip
  and installs it for the next start. The request carries nothing about your scene, files or machine beyond what
  any web request shows (your IP address). Turn it off with "Update automatically" in the add-on preferences or
  by setting `MODELFORGE_NO_UPDATE=1`; a copy run from a git checkout never updates itself. (What your AI client sends to its own provider is that client's business, not ModelForge's.)

- The server binds to 127.0.0.1 only and every request must carry the token.
- Checkpoints: before every tool that changes the scene, the affected objects are copied in memory (the
  last 50 are kept). `restore` puts them back exactly; a tool that fails is rolled back on its own.
  Blender's undo stack is not used. Checkpoints are not saved into .blend files and are cleared when
  another file is opened.
- Files: before `save_blend` or `export_model` overwrites a file, the old one is copied to a `backups`
  folder next to it.
- `execute_python` runs arbitrary Python inside Blender. It is off, and hidden from Claude, unless
  `MODELFORGE_ENABLE_PYTHON=1` is set for both Blender and the bridge. Every call is appended to
  `~/.modelforge/python_calls.log` with its code.

## Settings

| Environment variable | Used by | Meaning |
|---|---|---|
| `MODELFORGE_PORT` | both | Port, default 9876. In Blender it overrides the port saved in the add-on preferences. |
| `MODELFORGE_TOKEN` | both | Use this token instead of the stored one. |
| `MODELFORGE_HOME` | both | Folder for the token file and the Python call log. Default `~/.modelforge`. |
| `MODELFORGE_OUT` | Blender | Folder for renders and overlays. Default: `modelforge_out` in the temp folder. |
| `MODELFORGE_BACKUPS` | Blender | Folder for backups. Default: `backups` next to the file being overwritten. |
| `MODELFORGE_ENABLE_PYTHON` | both | Set to `1` to enable `execute_python`. |
| `BLENDER` | tests, demo | Path to the Blender executable. |

## Troubleshooting

Every failed call returns `error.code`, a message, a hint, the arguments, Blender's own reports and a
traceback. `modelforge call tool_log` shows the last calls. Start with the code.

### Socket errors

| What you see | Cause and fix |
|---|---|
| `BLENDER_UNAVAILABLE`, "connection refused" | Blender is not running, or the server is stopped. Open the ModelForge tab and press Start Server. |
| `UNAUTHORIZED` | The bridge's token differs from Blender's. Usually `MODELFORGE_TOKEN` is set on one side only: unset it, or set the same value for both. Otherwise delete `~/.modelforge/token` and restart Blender to make a new one. |
| The tab says "Server stopped" with an error about the address being in use | Another program, or a second Blender, has port 9876. Change the port in the add-on preferences and set `MODELFORGE_PORT` to the same number in `.mcp.json`. |
| A call never returns | Blender is busy or showing a dialog (a file prompt, a crash report). Tools run on Blender's main thread, so they wait for it. Close the dialog. A call that takes longer than 15 minutes comes back as `TIMEOUT`. |
| Claude does not list the tools | Run `modelforge-bridge` in a terminal: it should start and wait silently. If the command is not found, put the full path in `.mcp.json`. |

### Sculpt context errors

| What you see | Cause and fix |
|---|---|
| `NO_GUI` from `sculpt_stroke` with `engine: "native"` | Blender has no window. Use `engine: "auto"`, or start Blender with a window. On a Linux server: `xvfb-run -a blender --python scripts/blender_boot.py -- --serve`. |
| `NO_GUI` from `viewport_capture` | Same cause. Use `render_view`, which works everywhere. |
| `STROKE_MISSED` | The stroke points are not near the surface, or the radius is smaller than the spacing of the vertices there. Check the object's bounds with `measure`, use a larger radius, or `voxel_remesh` finer. |
| `DRAG_ALONG_NORMAL` | A native grab or snake hook was asked to pull straight out of the surface, which a screen-space brush cannot do. `engine: "auto"` switches to the built-in engine for that stroke. |
| The mesh turned into triangles | Dyntopo was on. Run `voxel_remesh` to get quads back. |
| Strokes on a multires object change nothing with `engine: "numpy"` | The built-in engine moves the base cage only. Use the native engine, or apply the modifier first. |
| The 3D view jumps during a stroke | Expected: the view is pointed at the stroke while it runs and put back afterwards. |

### Headless render issues

| What you see | Cause and fix |
|---|---|
| `RENDER_FAILED`, or an error mentioning EGL, GPU or OpenGL | No usable GPU in the background session. `render_view` tries Workbench, then EEVEE, then Cycles on the CPU, and the error lists what each one said. Pass `engine: "cycles"` to go straight to the one that needs no GPU. On Linux, install `libegl1` and `libgl1`. |
| Black or empty image | The objects are hidden from render, or `objects` names something that is not a mesh. `scene_summary` shows visibility. |
| `shaded` renders are slow | That mode uses EEVEE with materials. `clay`, `normals` and `silhouette` use Workbench and take a fraction of a second. |
| `silhouette_compare` gives a low score on a model that looks right | The reference is at the wrong scale or position. Run `reference_calibrate` again and check `extents.delta`, which shows the offset on each side in meters. |
| Reference loaded but `extractable: false` | The image has no clean outline: busy background, or the subject touches the border. Draw a box with `subject_px`, or trace it with `outline_px` (on `reference_load` or `photo_outline`). |
| `photo_match_camera` shows the model from the wrong side | A symmetric block-out fits mirrored views equally well. Block out the parts that break the symmetry (spout, handle), mark them with `photo_outline parts=`, or pass `view_hint`. |
| Golden render tests fail on another machine | Different Blender versions and GPUs shade slightly differently. Look at the images in `tests/_artifacts`; if they are right, regenerate with `MODELFORGE_UPDATE_GOLDEN=1`. |

### Installing

| What you see | Cause and fix |
|---|---|
| "Add-on not loaded ... No module named modelforge" after installing the zip on Windows | Blender's user folder is under a very long path and the zip could not be fully unpacked (the 260-character limit). Move the user folder or enable long paths in Windows. |
| The add-on is enabled but there is no tab | Press `N` in the 3D view; the tab is on the right edge of the sidebar. |

## Layout

```
schema/tools.json          the one definition of every tool; both sides and the docs come from it
addon/modelforge/          the Blender add-on (socket server, dispatcher, tools, sidebar panel)
bridge/modelforge_bridge/  the MCP server and the `modelforge` command line
scripts/build.py           builds the add-on zip, syncs the schema copy, writes docs/tools.md
scripts/run_tests.py       runs every test suite
scripts/blender_boot.py    runs the add-on from this folder without installing it
skills/reference-modeling/ the workflow skill for Claude
examples/pistol/           a worked example from one reference picture
docs/TUTORIAL.md           step-by-step setup and first model
docs/PROMPTING.md          how to ask for things
demo/                      reference-driven demo and its output
tests/                     test suites and golden files
```

To add or change a tool: edit `schema/tools.json`, write the handler in `addon/modelforge/` with
`@core.tool("name")`, run `python scripts/build.py`, and add a test.
