# Decisions

Every default taken and every tradeoff, with the reason. Test results per phase are at the end.
Things that could not be done or checked are in BLOCKERS.md.

## Environment

| Decision | Reason |
| --- | --- |
| Built and tested on **Blender 5.1.1**, not 4.2 LTS. | 4.2 is not installed on this machine and no other 4.x is either; 5.1 is the only Blender present. The spec's fallback is "newest installed 4.x"; with none, the installed 5.1 was used. Code that differs between 4.2 and 5.x is guarded at runtime (EEVEE engine id, brush assets, unified paint settings, brush size unit), but **4.2 itself was not run** (see BLOCKERS.md). |
| Blender 4.2 was not downloaded. | Installing a second Blender on the user's machine is outside what was asked. The CI workflow covers 4.2 on Linux. |
| Built and tested on **Windows 11**, not Linux first. | No Linux is available here: WSL is installed with no distribution, and there is no Docker. Linux and macOS paths are handled in code (`find_blender`, the display check, `xvfb-run` in CI and docs) and listed as unverified in BLOCKERS.md. |
| Python 3.14 for the bridge, `mcp==2.3.0` pinned in `requirements.txt`. | Newest SDK on PyPI at build time. The bridge uses the low-level `Server(on_list_tools=..., on_call_tool=...)` API of the 2.x SDK. The add-on itself uses only what ships inside Blender (Python standard library and numpy). |
| Project name `modelforge`. | Needed a name; neutral and unlikely to clash with an existing add-on. |
| The user's running Blender was never touched. | Every test starts its own Blender process on a free port with a test token and its own home folder. |

## Architecture

| Decision | Reason |
| --- | --- |
| One schema file, `schema/tools.json`, read by both sides at load time. | "Generated from a single schema" is met most directly by not generating code at all: the add-on builds its validator and dispatcher from the file, the bridge builds the MCP tool list from the same file, and `docs/tools.md` is rendered from it. A handler registered under a name the schema does not have raises at import, and a test fails if any schema tool has no handler. |
| The bridge package carries a copy of the schema (`bridge/modelforge_bridge/tools.json`) and the add-on zip gets one at build time. | Each has to work when installed on its own. `scripts/build.py` writes both, and `build.py --check` (run by the tests and CI) fails if a copy or the docs are stale. In the source tree both sides read the master file directly. |
| Newline-delimited JSON over TCP: `{"id","token","tool","args"}`. | Simple to implement on both sides with the standard library and easy to drive by hand for debugging. |
| Bound to 127.0.0.1, port 9876, exclusive address use on Windows. | As specified. Exclusive use stops a second process silently sharing the port. |
| Token: 48 hex characters from `secrets`, created at first start, stored in the add-on preferences, and mirrored to `~/.modelforge/token`. | The spec stores it in preferences; the bridge is a separate process that cannot read Blender's preferences, so it needs the mirror. `MODELFORGE_TOKEN` overrides both for tests and CI. Compared with `hmac.compare_digest`. |
| All bpy work runs on Blender's main thread. Socket threads only parse and queue; a 20 ms `bpy.app.timers` callback drains the queue. In background mode, where timers do not fire, the main thread runs the same drain in a loop. | As specified; bpy is not safe off the main thread. |
| One dispatcher (`core.call`) wraps every tool. | It validates arguments against the schema, captures stdout and stderr at the file-descriptor level (Blender's C code prints there), takes the automatic checkpoint, rolls back on failure, computes the scene diff, and never raises. That is what makes every tool behave the same way on errors. |
| Blender's reports are parsed out of the captured output (`Info:`, `Warning:`, `Error:` lines). | Operators print their reports there; no stable Python API exposes the report list of an operator call. |
| MCP replies are one JSON text block plus up to four PNG images. | Tools that render list their files in `result.images`; the bridge attaches them so Claude sees the render and not only a path. |
| A command line (`modelforge ping / list / call`) ships with the bridge. | Makes the socket testable without an MCP client and is what the quickstart uses to prove the connection. |

## Tools

| Decision | Reason |
| --- | --- |
| Edit tools work on BMesh in object mode, with the selection stored in the mesh's own select flags. | Edit-mode operators need a correct UI context and fail in opaque ways without one. BMesh gives the same operations (extrude, inset, bevel, loop cut, bridge, dissolve) with exact control, works in the background, and returns indices and counts. The selection persists between calls, so Claude selects once and then edits. |
| Operators are used only where there is no BMesh equivalent: applying modifiers and transforms, UV unwrapping, voxel remesh, exports, sculpt strokes. | These run under a context override taken from a real 3D view when one exists. |
| `select_elements` chooses by geometry (normal direction, box, plane side, radius, sharp angle, boundary, loops and rings) as well as by index. | Claude cannot click. Geometric criteria are how it says "the top face" or "the rim". |
| `create_primitive` takes exact bounding-box dimensions and puts the origin at the bottom center. | Matches the default "origin at bottom-center for props" and means `location` is where the object stands. `origin: "center"` is available. |
| `create_profile_mesh` (lathe and extrude) was added beyond the listed surface. | Reference modeling leans on profiles: a vase is a lathe of its side outline, a bracket is an extrusion of its front outline. |
| `validate_mesh` reports each problem class with a count, indices, and world coordinates, plus a 0 to 100 score and `ok` / `watertight` flags. | The score is for trend, the items are for fixing. `max_report` caps items per class, not counts. |
| `shade` marks sharp edges by angle and can add a Weighted Normal modifier. | `Mesh.use_auto_smooth` no longer exists in Blender 4.1 and later; sharp-edge marking is the equivalent and survives export. Default angle 30 degrees, as specified. |
| A boolean cutter is set to wireframe display and hidden from render automatically. | Otherwise it shows up in every silhouette and wrecks the comparison. The result says so. |
| `measure` accepts several objects as one model. | Needed to check a multi-part model against a known overall size (found while building the demo). |
| `execute_python` is off unless `MODELFORGE_ENABLE_PYTHON=1` is set **for both** Blender and the bridge; the bridge does not even list it otherwise; every call is appended to `~/.modelforge/python_calls.log` with its code and outcome. | As specified: a labeled escape hatch, off by default, enabled by an environment variable, logged. Requiring it on both sides means neither half can be talked into enabling it alone. |

## Checkpoints

| Decision | Reason |
| --- | --- |
| A checkpoint is a hidden copy of each affected object and its mesh, kept in Blender's data but linked to no scene. | As specified: mesh-copy snapshots in add-on memory, undo stack not used. Copying the object as well as the mesh keeps modifiers, materials, transforms, parenting, custom properties, UVs and multires data without listing them one by one. |
| Maximum 50; the oldest is freed when the 51st is made. | As specified. |
| Taken automatically before every tool marked `mutates` in the schema; the id is returned with the result. A tool that fails is restored from that checkpoint before the error is returned (`rolled_back: true`). | "Auto-checkpoint before every mutating call", and a failed edit never leaves a half-changed mesh. |
| `restore` swaps the copies back in and repairs references with `user_remap`, so a boolean still points at its cutter and children at their parent. Objects created since are removed (optional), deleted ones are recreated. | Tested for exact equality of vertices, topology, UVs, selection, modifiers and their targets, materials, hierarchy, collections, custom properties and the evaluated mesh. |
| Snapshots are flagged `is_runtime_data`. | Found by a test: Blender 5.1 writes unlinked objects into saved files. The flag keeps them out of every .blend; restored objects have it cleared. |
| Checkpoints are cleared when another file is loaded. | They refer to data of the previous file. |

## Seeing: rendering, references, comparison

| Decision | Reason |
| --- | --- |
| Renders happen in a throwaway scene that links the real objects. | The user's scene, camera, engine, resolution and film settings are never changed; a test asserts that nothing is left behind. |
| Engine order: Workbench first for clay, normals and silhouette; EEVEE first for shaded; each falls back to the next, ending with Cycles on the CPU. | The default says "EEVEE if a GPU is available, otherwise Workbench". Workbench is used first where materials do not matter because it takes about 0.03 s against 1.5 s for EEVEE here, and the loop renders constantly. The engine used is reported. If all fail the error lists what each one said. |
| Default 1024 px on the long side; `silhouette_compare` defaults to 512. | As specified for renders. The comparison runs many times per session, so it defaults to half that; `resolution` raises it when thin parts matter. |
| Silhouettes come from the alpha channel of a transparent-film render. | Exact, no thresholding, independent of materials and lighting. |
| Reference silhouettes: alpha if the image has it, otherwise the border color is treated as background; small enclosed holes are filled; a reference is `extractable` only if the subject is one clean region not touching the border. | Covers drawings on a plain background and cut-out photos. Anything else is reported as not scoreable instead of producing a misleading score. |
| References are image empties placed on their view plane, with size and assumptions stored as custom properties. | They are visible in the viewport for a person, survive saving, and `reference_list` can rebuild the inventory from the scene alone. |
| Convention: the subject's front faces -Y. | Blender's own front view looks along +Y. |
| `silhouette_compare` renders the model with an orthographic camera matched to the reference image's own frame, pixel for pixel. | Then IoU is a plain pixel count, and every pixel maps to a world coordinate, which is what lets mismatch regions be reported in meters. |
| Mismatch regions are connected components of "model only" and "reference only" pixels, largest first, each with a world-space center, bounds, approximate thickness and a one-line fix. | The loop needs "where and which way", not only a score. Connected components are labeled with a run-based union-find in numpy (no scipy inside Blender). |
| Done at IoU 0.92; flattened when the gain over the last three iterations is under 0.005. | As specified. Both are reported on every comparison and by `compare_history`. |
| `reference_calibrate` with no measurement estimates from a category table and returns the assumption as a sentence. With no category it assumes 1 m and says so. | "Otherwise estimate and record the assumption." The sentence is stored on the reference and listed by `reference_list`. |
| There is no wireframe render mode; `viewport_capture` has a wireframe overlay option instead. | A true wireframe render needs either Freestyle or the viewport. The viewport tool exists for exactly that and needs a window. |

## Sculpting

| Decision | Reason |
| --- | --- |
| Two stroke engines behind one tool: `native` (Blender's brushes) and `numpy` (built in). `auto` picks native when a 3D view exists. | `sculpt.brush_stroke` only works through a 3D view, so it cannot run in a background Blender. Without a second engine, headless sessions and CI would have no sculpting at all. The numpy engine implements the same ten presets on existing vertices, deterministically, and is what the headless sculpt tests use. |
| Native strokes: the 3D view is pointed straight at the stroke, the brush is activated from the Essentials asset library, the operator is called with the stroke samples, the view is restored. | The spec's "temporary context override from the active 3D view". Long strokes are split where the surface turns away so each part is seen from in front. |
| Stroke samples pass the position in **object space**. | Found by testing: with world-space positions strokes worked only on objects at the origin. Three approaches were tried (forcing a redraw before the stroke, placing points exactly on the surface, lower multires level) before the real cause was found by comparing a dense cube at the origin with one 4 m away. |
| Brush size is sent as a **diameter** on Blender 5.0 and later. | Measured in 5.1: a size of N pixels moved vertices within N/2 pixels. Before the fix strokes were half as wide as asked. A test now checks that a stroke on an offset, rotated, scaled plate raises a patch of the asked width at the asked place. |
| Native strokes are resampled to one dab every half radius. | Found by a stress run: with sparse input 7 of 40 random strokes moved nothing; evenly spaced dabs gave 0 of 40. It also matches how a hand stroke lays dabs. |
| A native grab or snake hook that pulls straight along the normal is refused (`DRAG_ALONG_NORMAL`); `auto` uses the numpy engine for it. | A screen-space drag has no motion to follow when the view looks down the pull direction. |
| `sculpt_dyntopo` only records the detail size; dyntopo is switched on at the next native stroke. | Enabling dyntopo triangulates the mesh immediately (a cube becomes 12 triangles), which should not happen just from setting an option. |
| Default workflow: dyntopo for block-out to sculpt, voxel remesh for cleanup, multires as a separate tool. | As specified. `voxel_remesh` takes a world-space voxel size, refuses sizes that would create an unreasonable face count, and falls back to the Remesh modifier if the operator is unavailable. |
| Windowed sculpt tests run against a real Blender window on this machine; on Linux without a display they skip with a reason and CI runs them under `xvfb-run`. | The default asks for xvfb or a skip with the code still shipped. Here a real window was available, so they ran. |

## Files and safety

| Decision | Reason |
| --- | --- |
| Before `save_blend` or `export_model` overwrites a file, the old file is copied to `backups/` next to it. Before any export, the scene is also saved as a .blend into that folder. If the scene backup cannot be written, the export is not done. | The default reads two ways: back up what is being overwritten, or back up the scene before writing outside it. Both are done. "Never overwrite without one." |
| Units are meters; the tools report `unit_scale` and flag unapplied scale in `validate_mesh` and `object_info`. | As specified. |
| Render and overlay files go to `MODELFORGE_OUT`, default a `modelforge_out` folder in the system temp folder. | They are working files; nothing is written into the user's project unless a path is given. |

## Tests

| Decision | Reason |
| --- | --- |
| In-Blender tests are plain `unittest` run by `tests/run_in_blender.py`; outside tests start their own Blender. | No test dependency to install inside Blender's Python. |
| Golden mesh tests compare vertex, edge and face counts, bounds, and validation flags for 39 tool sequences. | Stable across platforms and GPUs. |
| Golden renders compare three small Workbench images with a 2% differing-pixel tolerance (a pixel differs when any channel is off by more than 0.1). | As specified. `MODELFORGE_UPDATE_GOLDEN=1` regenerates them. |
| Known-answer silhouettes: a cube against a matching square (IoU above 0.985), a cube against a disc (IoU must equal pi/4 within 0.01, with four corner regions), a lathed vase against its analytic outline, and the same vase 20% too narrow (IoU 0.8, extent deltas of 18 mm each side). | These test the eye itself against values that can be derived by hand. |
| The install test uses a temporary Blender user folder with a short path. | Blender unpacks add-on zips with plain `zipfile`, which stops at Windows' 260-character limit; the session folder this was built in is deep enough to hit it. |

## Demo

| Decision | Reason |
| --- | --- |
| References are synthetic: silhouettes of a toy truck built by `demo/make_references.py`. | None were supplied; the spec says to generate them from a known test mesh. |
| `run_demo.py` gets only the three images and two stated dimensions. Every number after the block-out is taken from a tool result of an earlier step, and each step's comment says which. | To show the loop working from its own measurements and not from knowledge of the target. One step read part sizes off an overlay image by pixel scale; the rest came from region bounds. |
| The demo is a script that replays the session. | So the log can be regenerated and checked by anyone. The decisions in it were made step by step while looking at each comparison. |

## Test results

Machine: Windows 11, Blender 5.1.1, RTX 3070, Python 3.14.6, mcp 2.3.0.

| Phase | What was run | Result |
| --- | --- | --- |
| 1. Socket loop on a cube | 7 in-Blender tests (create, validate, render, checkpoint, extrude, restore exact; diff and checkpoint id; structured errors; rollback; traceback; stdout capture; every schema tool has a handler). 4 end-to-end tests through the real stdio bridge. | 7/7 and 4/4 pass |
| 2. Inspection, geometry, modifiers, transforms | 39 golden cases; 8 inspection, 13 selection and edit, 5 modifier, 10 object tests. Found and fixed: torus size check, parent inverse lost on restore, stale world matrices after a transform. | all pass |
| 3. Rendering, references, comparison | 4 pixel-helper, 7 rendering (incl. golden renders), 9 reference, 7 comparison tests with the known-answer fixtures. | all pass |
| 4. Checkpoints, then sculpting | 9 checkpoint, 2 file, 11 numpy-brush, 3 workflow tests headless; 8 native tests in a Blender window (all ten brushes, placement and radius, dyntopo then voxel cleanup, multires, failed-stroke rollback, viewport capture). Found and fixed: snapshots saved into .blend files, stroke build-up depending on point spacing, object-space stroke positions, brush diameter, missed sparse strokes. | all pass |
| 5. Materials, UVs, skill, demo, docs | 4 UV, 5 material, 2 schema tests; add-on zip installed into an empty user folder (token generated, server running, sidebar screenshot inspected); demo run. Found and fixed: material slot range check, port environment variable ignored when a preference existed. | all pass |

Final run of `python scripts/run_tests.py`:

```
PASS generated files up to date           schema copy and docs match schema/tools.json
PASS headless Blender suite               108 tests, 0 skipped
PASS end to end through the MCP bridge    4 tests
PASS add-on zip install                   2 tests
PASS native sculpt in a Blender window    8 tests
```

Demo (`python demo/run_demo.py`): six iterations, mean IoU 0.698 to 0.999, every view above 0.92 from
iteration 4; all eight parts validate as watertight with no problems other than flat n-gon caps on the
cylinders; overall size matches the stated 0.30 m by 0.21 m exactly. Full log in
`demo/output/iteration_log.md`.

"Done when" check:

| Criterion | Status |
| --- | --- |
| Reference images to a validated model that reaches the IoU threshold or flattens, with the log | Met by the demo, with synthetic references. |
| A sculpted model from a block-out with strokes and a voxel remesh that validates | Met twice: headless with the numpy engine (`test_block_out_to_sculpt_returns_valid_topology`) and with native brushes in a window (`test_dyntopo_block_out_to_voxel_cleanup`). |
| A tool error is diagnosable without a human | Every error has a code, message, hint, arguments, reports, captured output and traceback; tests cover the common ones and automatic rollback. |
| Headless suite passes on a clean machine following only the README | Passes here from the README's commands. A second, clean machine was not available (BLOCKERS.md). |
| DECISIONS.md and BLOCKERS.md complete | This file and BLOCKERS.md. |

## Second request: textures, other AIs, all of Blender

After the first build the user asked for three things: that it make Claude *or other AI* really good at
3D models *and textures*, and that it be able to do every task in Blender very well. Decisions:

| Decision | Reason |
| --- | --- |
| Texture painting is done with array maths on the image, not Blender's paint mode. Each texel's world position, normal and face come from rasterising the UV layout (`texel_map`). | Paint mode needs a window and a brush stroke in screen space. Working from texel positions runs in a background Blender, is exact, and lets every tool take world coordinates like the modeling tools do. |
| All colours given to or returned by tools are sRGB 0-1 "as seen" (hex / 255). `material_create` changed to match. | A model reading a reference image sees sRGB values. With linear inputs every colour came out lighter than asked. This is a behaviour change to one existing tool, noted in the README. |
| New render mode `albedo`: Workbench, flat lighting, texture colour. `color_compare` uses it. | Comparing colours under lighting would score the lights, not the texture. |
| `color_compare` scores mean absolute colour difference inside the overlap of model and reference, ignoring a one-pixel rim, threshold 0.9, same flatten rule as silhouettes (0.005 over three rounds). It returns grid cells, not connected regions. | A grid cell maps to one surface point and one paint call, which is what the model needs next. Threshold 0.9 is a judgement: 8-bit references with anti-aliased edges reach about 0.95-0.99 when right. |
| Checkpoints now also hold image pixels (compressed, copied only when a tool is about to change them), whole materials, any object data (curves, armatures, cameras, lights), and the object's action. | Without this, a failed texture or animation call could not be rolled back, which would break the rule that every mutating call is safe to try. |
| Snapshot copies are removed from the rigid-body world. | Found by the demo: Blender enrols a copy of a rigid body in the simulation, so the hidden snapshot collided with the real object and threw it through the floor. |
| "Every task in Blender" is met by reach plus depth: four general tools (`blender_search`, `operator_call`, `data_set`, `node_edit`) reach any operator, property and node graph; dedicated tools were added where a general call is clumsy (lights, cameras, final render, animation, rigging, physics, import, curves, text). | Blender has thousands of operators. A dedicated tool for each is not possible; no reach at all would leave most of Blender unusable. |
| The general tools never evaluate text. Paths are tokenised and walked through RNA property definitions; values are converted by property type; operators are called by id. Refused: operator modules that run scripts, change the app or touch files, any operator with a file path argument, text blocks, preferences, driver expressions and script nodes. | The spec says free-form Python stays a labelled, disabled-by-default escape hatch. A general tool that could run a script file or set a driver expression would be a second, unlabelled one. |
| `operator_call` runs in the 3D view's context only. | Operators that need another editor (node editor, image editor, sequencer timeline) report `CANNOT_RUN`. Node graphs have `node_edit`; the rest is a known gap, listed in BLOCKERS.md. |
| For other AIs: a `guide` tool with eleven topics, served to every client; server instructions that point to it; `docs/function_tools.json` (function-calling format) and `docs/guide.md`, both generated by `scripts/build.py`; `docs/other-ai-clients.md`. | A skill file only helps Claude. A tool result reaches any model. The guides are where "good at it" lives: an order of work and numeric done conditions. |
| `asset_check` fails on broken geometry, flipped normals, unapplied scale, a blown triangle budget, and (unless told otherwise) missing UVs or material; it warns on n-gons, UV overlap or stretch, flat or unsaved textures. | Fail means the asset is wrong for its purpose; warn means look at it. |
| Lighting presets set lamp power from distance squared so the subject gets the same exposure at any size. The constant was set by rendering a mid-tone cube and looking at it. | A fixed wattage is black on a building and white on a coin. |
| Physics: `physics_add` warns when a box, sphere or similar shape is used on an object whose origin is not at its centre. | Blender centres those shapes on the origin; with the default bottom-centre origin the collider sits half a height too low. Found by a test. |

### Results for this round (Blender 5.1.1, Windows 11)

| Suite | Result |
| --- | --- |
| Headless Blender suite | 160 tests pass, 0 skipped (21 texture, 31 for the rest of Blender, 108 from before) |
| Through the MCP bridge | 4 pass |
| Add-on zip install into an empty profile | 2 pass; 105 tools, no missing handlers |
| Native sculpt in a Blender window | 8 pass |
| `demo/run_texture_demo.py` | 65 calls, 25 tools; UV overlap 0, stretch 1.06; asset_check 7 of 7 pass; crate comes to rest on the ground; renders looked at |
| `demo/run_demo.py` | final scores 1.000 / 0.996 / 1.000, within 0.001 of the first round |

## Third request: PBR textures

| Decision | Reason |
| --- | --- |
| A PBR set is a group of images wired into one material; height is the source of truth for the normal map, which is rebuilt whenever height is painted. | Painting a normal map directly is not something a model can do by reasoning; painting "higher / lower" is. It also keeps the two maps from disagreeing. |
| `texture_fill` and `texture_paint` gained `roughness`, `metallic` and `height`; `color` became optional. | Real surfaces change in every channel at once (rust is brown, rough, not metal and raised). One call per material region keeps the maps aligned and halves the number of calls. |
| `pbr_generate` builds its eight surfaces with array maths (tiling value noise, cell layouts), not Blender's procedural nodes plus a bake. | It runs in under a second in a background Blender, is exactly repeatable from a seed, tiles by construction, and all six maps come from the same height field so they agree. |
| Normal maps are OpenGL convention (green up); `pbr_export` can flip green for DirectX and pack AO, roughness, metallic into one ORM image. | Blender, glTF, Unity and Godot use OpenGL; Unreal uses DirectX and ORM. |
| `pbr_inspect` rules: colour space per map, base colour mostly within 0.04-0.95, roughness not one flat value, metallic mostly 0 or 1, unit-length outward normals, seamless edges for tiling sets. | These are the standard physically-based authoring rules; each is checkable from the pixels. |
| Seam measure: the wrap-around step divided by the sharpest step between neighbouring rows or columns inside the image. | The first version compared with the average step and wrongly failed metal plates and fabric, whose panel lines fall on the image edge. |
| `pbr_generate` box-projects UVs when the object has none. | Found by looking at the demo: primitives have no UVs, so the material rendered as one flat colour. |
| `texture_bake` writes into the PBR set's own AO, normal or roughness map when the object has one. | Otherwise the bake made a second, differently named image and the set's map stayed blank. |
| Fixed: connecting an AO map twice dropped the base colour (the old multiply node was removed without putting the colour back). | Found by looking at the demo render, which came out white. Regression test added. |
| Backups use the long-path prefix on Windows when the path is 240 characters or more. | A backup inside a deep folder failed with "path not found". |

Results (Blender 5.1.1, Windows 11): headless suite 178 tests pass, 0 skipped (18 for PBR); bridge 4, install 2,
windowed sculpt 8 pass. `demo/run_pbr_demo.py`: all nine sets pass every `pbr_inspect` check; both renders were looked at.

## Fourth request: the things it could not do yet

| Decision | Reason |
| --- | --- |
| `operator_call` runs commands inside the editor they belong to (sequencer, graph, dope sheet, NLA, UV, node, clip), chosen from the command's group or an `editor` argument. | Blender keeps a window layout even in background mode, so one area can be switched to the needed editor for the call and back. This removes most "cannot run here" refusals. |
| Image-editor pixel commands (`image.*`) are refused in a background Blender. | Measured: `image.invert` and `image.flip` crash Blender 5.1 with an access violation when there is no window. A refused call is better than a dead Blender. `texture_adjust`, `texture_fill` and `texture_paint` cover pixel edits. |
| Video editing, curve editing and the NLA use Blender's data access rather than editor commands. | They work the same with and without a window and return exact results (strip ranges, curve samples). |
| `sequence_info` can render frames of the edit into a contact sheet; transparent (faded) frames are shown over black. | The AI needs to see a cut, and a faded frame is black in the final video. |
| `render_final` no longer needs a camera when the sequencer holds an edit with no scene strips. | A video edit has no 3D camera. |
| `motion_track` sets a wider search area than Blender's default and solves between the first and last frame unless told otherwise. | With defaults, tracks died after 11 frames on test footage; automatic keyframe selection gave a 40 px solve error against 3 px. |
| Hair uses the particle hair system; smoke and liquid use replay caching and are measured by stepping frames. | Both work in a background Blender without baking to disk first, and give numbers (strand count, smoke amount and height, liquid particles). |
| Add-ons: only already-installed ones can be switched on or off, for the session. Preferences: interface, editing, system, input and experimental sections only, never paths or script settings, never saved. | The spec keeps free-form Python a disabled-by-default escape hatch; installing code or pointing Blender at script folders would be a way around it. |
| `render_settings device=gpu` picks OptiX, CUDA, HIP, oneAPI or Metal, whichever has a device. | Cycles on the CPU was the only option before. |
| Still not possible, by nature: tools that need a person dragging in the viewport (they work by number through `operator_call`), native sculpt brushes without a window (the built-in engine stands in), and AI image generation (nothing here calls an image model). Free-form Python stays off by default. | Stated so nobody expects them. |

Results (Blender 5.1.1, Windows 11): 22 new tests pass, including a tracked and solved synthetic shot, a rendered movie
re-imported as a strip, smoke that rises, liquid that falls and a GPU render.

## Quality pass (0.2.0)

| Decision | Reason |
| --- | --- |
| The six loops were researched in order but implemented in two passes and measured together (run sets `loop-a`, `final`), not benchmarked after each loop. | One benchmark round with weak-model runs and blind review costs about as much as implementing a loop; six rounds did not fit the 2 to 3 hour budget. Cost: there are no per-loop score deltas, and nothing was reverted for regressing, because no change could be isolated. |
| Final blind review is pooled: baseline and final renders shuffled together, one reviewer pass. | Reviewer grades drift between sittings (the same baseline pictures moved by up to 1.0). Pooling makes old and new comparable. The first baseline review is kept as `review_first.json`. |
| Builders and researchers run on Claude Haiku, blind reviewers on Claude Sonnet, two reviewers per round. | The user's standing preference is small Haiku fan-outs. Haiku is also the "weaker model" under test. Reviews need better eyes than Haiku, so Sonnet. |
| The "strong model" builds are code (`benchmark/strong_builds.py`), written by the strongest model and replayed. | Repeatable, and tool changes can be re-measured without paying for the build again. It is not an agent reacting to tool feedback, so `next` hints and error hints are not exercised by the strong runs. |
| The weak model's instructions (`benchmark/AGENT_PROMPT.md`) were not changed between baseline and final. | The brief says to fix the tools, not the prompt. Consequence: the prompt names `render_final`, the weak model used it instead of `studio_shot`, and `render_final` and `lighting_preset` were then made safer. |
| Blender-manual claims were dropped from the research. | docs.blender.org returned 403 to the research agents' fetch tool. Only findings with a reachable source were kept; craft rules without one were verified by tests and renders instead. |
| `finalize_asset` decides "finished"; `export_model` refuses while critical issues remain. | The brief asks that validation block a finished state. `allow_issues=true` keeps work-in-progress exports possible. |
| Critical issues are: no faces, unapplied scale (including a scaled rig), inward normals, zero-area faces, loose vertices, default names, no material, open or unmet requirements. N-gons, missing UVs and triangle budgets are warnings. | These are wrong for every purpose. The rest depends on what the asset is for. |
| `requirements` keeps eye-judged verdicts when measurable ones are re-checked. | A re-check must not wipe what the caller saw in a render. |
| Arguments are forgiving (case, object/objects, synonyms) instead of strict. | Every failed weak-model call at baseline was a near miss on a name. A wrong guess still gets an error with "Did you mean". |
| `render_final` changes the scene's exposure when a still is blown out or very dark, and says so in `picture`. | A weaker model does not notice a white or black picture. `auto_exposure=false` turns it off. |
| `lighting_preset three_point` world changed from near-black to mid-grey. | Black empty background was the most common reviewer complaint. |
| Licence: GPL-3.0-or-later; text copied from the Blender installation. | Blender add-ons that use `bpy` must be GPL-compatible. Nothing was downloaded. |
| Version 0.2.0. | New tools and changed defaults, no removed tools. |
| Not added: AI image generation, a second way to run scripts, viewport-drag tools. | Outside what the brief asks; `execute_python` stays the one labelled escape hatch, off by default. |

Results (Blender 5.1.1, Windows 11): see QUALITY.md. Baseline suite before this pass: 200 headless tests, bridge 4,
install 2, windowed sculpt 8, all passing.


## Weak-spot fixes (0.3.0)

| Decision | Reason |
|---|---|
| Details are cut with booleans (`cut_details`) rather than knife-projected and inset. | Works headless, on any closed part, from any of six sides, and can be checked by volume. A cut that would open the surface is undone. |
| A recess is the layer within `depth` of the surface along the view direction. | It follows a sloped windscreen without the caller working out the slope. |
| Reference outlines are traced into `create_profile_mesh` instead of a separate tool. | One fewer tool to learn; the traced points come back in the result. |
| `armature_bind automatic` now chooses between parts and smooth. | A weaker model does not know to ask. The result names the method used and how to get the other. |
| Crease darkening is on by default for normal bakes from high-poly. | Baked detail that cannot be seen was the one "not met" requirement. `cavity=0` turns it off. |
| Region fills are feathered by default, except across hard edges between flat faces. | Jagged boundaries on sculpts were visible in every toad render; an exact edge on a box face is what the caller means. |
| `render_final` repairs a near-black world by default. | Four of seven weaker-model pictures were over 70% near-black. A warning alone did not help: the model did not act on it. |
| `retopologize` deletes the sculpt unless `keep_original` is set. | Two copies confuse later steps and exports; the checkpoint before the call restores it. |
| The weaker model was not re-run; only the strong builds were rebuilt and reviewed. | Cost. The one weak-model item was checked directly on its saved scenes. |
| Version 0.3.0. | Two new tools and changed defaults. |

## 0.4.0: reference method

| Decision | Why |
|---|---|
| Strays under 3% of the main region are dropped from the subject | The box was the union of every bright pixel; one speck doubled the measured width. 3% keeps models drawn in two parts. |
| Detail gate at IoU 0.85, not the 0.92 finish threshold | 0.92 is often unreachable before detail (thin parts, dark parts missing from the picture); 0.85 still rejects wrong proportions. |
| Gate is an error with an override, not a warning | Warnings were ignored in practice; the pistol went straight from a traced slab to cuts. |
| Fine repeating detail goes in the height/normal map | Artists stamp it in texture; as geometry, 23 thin boolean cuts per side broke the frame mesh. |
| `shape_section` uses edge bevels on the rim, with a fold check | Works on any extruded outline without re-meshing; the check (flat faces must not self-cross, volume and bounds must not grow) catches widths too large for thin bars. |
| Extruded outlines remember their thickness axis | "Thinnest axis" picked the wrong one on a slide that is thicker than it is tall. |
| Recalibrating a reference clears its comparison log | Earlier scores were measured against another outline. |
