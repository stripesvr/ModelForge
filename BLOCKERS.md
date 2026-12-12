# Blockers and unverified items

Nothing here stopped the build. These are the things that could not be done or checked on the machine
it was built on (Windows 11, Blender 5.1.1 only, no Linux, no macOS), and what was done instead.

## Not run

| Item | Why | What exists instead | How to close it |
|---|---|---|---|
| **Blender 4.2 LTS** (the specified default) | Not installed, and no other 4.x either. Downloading and installing a second Blender on the user's machine was not something to do unasked. | Everything was built and tested on 5.1.1. The code checks at runtime for the things that differ between 4.2 and 5.x: the EEVEE engine id, the brush asset system, where unified paint settings live, and whether brush size is a radius or a diameter. | Install 4.2 and run `python scripts/run_tests.py` with `BLENDER` pointing at it. The CI workflow does this. |
| **Linux** (the specified first platform) | WSL has no distribution installed and there is no Docker. | Paths, Blender discovery and the display check have Linux branches. The CI workflow runs the suite on Ubuntu under `xvfb-run`. | Push to GitHub and let the workflow run, or run the test command on a Linux machine. |
| **macOS** | No Mac. | `find_blender` looks in `/Applications`. Nothing else is platform specific. | Run the test command on a Mac. |
| **CI workflow** (`.github/workflows/tests.yml`) | No runner available; the project was not pushed anywhere. | The workflow is written against Blender 4.2.3 on Ubuntu 22.04 with xvfb. | First real run. Expect to check two things: the download URL for the pinned Blender version, and the golden renders (next row). |
| **`xvfb-run` for sculpt tests** | Needs Linux. | The same tests ran here in a real Blender window (8 of 8 pass). On Linux without a display they skip with the reason "no display: run under xvfb-run to include the native sculpt tests". | Covered by the CI run. |

## Known to be likely on another machine

| Item | Detail |
|---|---|
| Golden renders may differ by more than 2% on another Blender version or GPU | The three golden PNGs in `tests/golden` were made with 5.1.1 Workbench on an RTX 3070. Workbench shading has changed between versions before. If `test_golden_renders_within_two_percent` fails elsewhere, look at the images in `tests/_artifacts`; if they are correct, regenerate with `MODELFORGE_UPDATE_GOLDEN=1`. Golden mesh statistics do not depend on the GPU. |
| Brush size on Blender 4.x | In 5.1 `Brush.size` is a diameter in pixels (measured: see DECISIONS.md, sculpting). The code assumes it is a radius before 5.0, which is how 4.x documents it, but that was not measured. If native strokes on 4.2 come out half or double the asked radius, `SIZE_FACTOR` in `addon/modelforge/tools_sculpt.py` is the one line to change. The test `test_stroke_lands_at_the_asked_place_with_the_asked_radius` catches it. |
| Brush asset names on Blender 4.2 | Native brushes are activated from the Essentials asset library by name (4.3 and later). On 4.2, which predates that library, the code falls back to selecting the built-in brush tool of the same name. Not run. If a brush cannot be activated the call returns `BRUSH_UNAVAILABLE` with everything that was tried. |

## Limits of what was built

| Item | Detail |
|---|---|
| Native sculpt brushes need a Blender window | `sculpt.brush_stroke` works through a 3D view, so it cannot run in a background Blender. Headless sessions use the built-in numpy engine, which implements the same ten brushes on existing vertices but cannot add geometry (no dyntopo) and edits only the base cage of a multires object. Both facts are returned in the result's `notes`. |
| A native grab cannot pull straight along the surface normal | A screen-space drag has no motion to follow in that direction. `engine: "auto"` uses the numpy engine for that stroke; `engine: "native"` returns `DRAG_ALONG_NORMAL`. |
| Reference silhouettes need a clean outline | Alpha channel, or a plain background the subject does not touch. Otherwise the reference loads with `extractable: false` and that view cannot be scored, only looked at. There is no general background removal. |
| The demo's references are synthetic | No reference art was supplied, so the demo uses silhouettes of a known test mesh, as the spec allows. The near-perfect final IoU reflects that the target is made of the same kinds of shapes; it does not show what score to expect from drawings or photos. |
| Cylinder and cone caps are n-gons | `create_primitive` makes flat caps as single faces. `validate_mesh` reports them and lowers the score slightly. `edit_convert_faces` or `edit_inset` turns them into quads and triangles where that matters. |

## Left on the machine

One file was written outside the project during testing: `~/.modelforge/python_calls.log`, the audit log
of `execute_python`, from two probe runs made before the test harness was pointed at its own folder. It
was left in place because it is an audit log. It contains only the probe code. It can be deleted.

## Added with textures and the all-of-Blender tools

| Item | Detail |
|---|---|
| "Every task, very well" is not proven | 105 tools are tested. The general tools can reach any operator, property or node, but only a sample of that reach is tested (mesh operators, modifiers, render settings, shader, geometry, world and compositor nodes). Hair, grease pencil, fluids, the video sequencer and motion tracking are reachable in principle and untested. |
| Operators that need another editor | `operator_call` supplies a 3D view. Operators that only run in the node editor, image editor, UV editor, graph editor or sequencer report `CANNOT_RUN`. Node graphs are covered by `node_edit` and UVs by `uv_unwrap`; there is no equivalent yet for sequencer strips or graph-editor operators. |
| Other AI clients were not run | Only Claude drove the tools. The MCP server, `docs/function_tools.json` and the command line client follow standard formats, but no other model or client was tried, so "works well with other AIs" is untested. |
| Quality of an AI's art is not measured | Tests prove the tools do what they say (paint lands where asked, scores go up when the model gets closer). They do not prove a given model produces good-looking work; that depends on the model following `guide`. |
| Checkpoints do not cover scene-level settings | Restore brings back objects, their data, materials, texture pixels and actions. It does not bring back render settings, the world, the compositor graph, node groups (including Geometry Nodes trees), frame range, or physics settings changed with `data_set`. `data_set` returns previous values so they can be put back by hand. |
| Texture painting needs sensible UVs | Texels shared by overlapping UV islands get painted from one of them. `texture_inspect` and `asset_check` report overlap. There is no UDIM support and one UV map per object is used. |
| `texture_project` occlusion is sampled | Above about 120,000 candidate texels it tests visibility on a coarser grid, so edges of shadows can be off by a few texels on very large textures. |
| Baking uses Cycles on the CPU | Always available, slow at high sample counts and sizes. GPU baking was not set up. |
| `color_compare` needs a matching shape | It only compares where model and reference overlap. Run `silhouette_compare` first. A reference that is a flat silhouette returns a warning, not a useful score. |
| Automatic skin weights can fail | Blender's bone-heat method finds no solution on some meshes. `armature_bind` reports it and suggests envelope or manual weights. |
| Cloth, soft body and other modifier simulations in `animation_contact_sheet` | Rigid-body motion is drawn as simulated. Modifier-based simulations are rendered through a temporary scene and may show their rest state. `simulation_run` numbers are correct for both. |
| MP4 output | Tested on Blender 5.1 only, where video is selected with `media_type`. Earlier versions take the fallback path, which was not run. |
| Not re-run on Blender 4.2, Linux or macOS | Same as the first round. New version-sensitive spots: slotted actions (4.4+) versus `action.fcurves`, the compositor node group (5.0+) versus `scene.node_tree`, `mix` node types. Both branches are written; only the 5.1 branch was run. |

## Added with PBR textures

| Item | Detail |
|---|---|
| Eight generated surfaces, not a material library | `pbr_generate` covers bricks, tiles, planks, stone, concrete, metal plates, rusty metal and fabric. They are clean, stylised-to-semi-real surfaces, not photo-scanned quality. Other surfaces are painted with `pbr_create`, built with `material_procedural` and baked, or brought in as image files with `material_set_texture`. |
| No AI image generation | Nothing here calls an image model; textures come from maths, painting, projection of reference images, or baking. |
| Height is not displacement | Height drives the normal map only. The silhouette does not change; real displacement needs geometry (`modifier_add` displace, via `data_set` for its texture). |
| Painted sets do not tile | Only `pbr_generate` output is seamless. `pbr_inspect tileable=true` tests any set. |
| No clearcoat, sheen, transmission, subsurface or emission maps in the set | Those are single values or a separately connected image (`material_set_texture`, `node_edit`). |
| glTF export of ORM | `export_model` relies on Blender's exporter to combine roughness and metallic; the test checks the texture slots exist in the file, not their pixels. |
| Preview lighting | `pbr_inspect` uses the built-in default light with scene lights hidden, on EEVEE. Reflections on bare metal look dark without an environment; use `world_set` with an HDRI and `render_final` to judge metals. |

## Added with the rest-of-Blender tools

| Item | Detail |
|---|---|
| Image-editor commands need a window | `operator_call image.*` returns `NEEDS_WINDOW` in a background Blender because Blender 5.1 crashes on them there. Not tested in a windowed Blender. |
| Some graph-editor and sequencer commands may still report `CANNOT_RUN` in background | The test accepts either outcome for `graph.select_all` and `sequencer.select_all`. `fcurve_edit` and `sequence_edit` do the same jobs without them. |
| A generic command can crash Blender | `operator_call` reaches Blender's own code, and Blender has bugs. Checkpoints do not survive a crash; `save_blend` before experiments with unfamiliar commands. |
| Camera tracking accuracy | About 3 px solve error on a small synthetic 480x270 clip. Not tried on real footage, lens distortion, or object tracking. |
| Hair is particle hair | The newer Curves-based hair (sculptable grooming) is reachable only through the general tools. No hair dynamics or combing tool. |
| Fluids are replay-cached | Good for looking and measuring; a final high-resolution bake to disk (and liquid meshing quality) was not tested. Smoke, hair and grease-pencil renders were checked by pixel tests, not looked at. |
| Checkpoints do not cover the sequencer, the NLA, movie clips, particle systems or fluid settings | `restore` will not undo those. |
| Add-on enabling runs that add-on's code | Only add-ons the user already installed can be enabled; what they do is theirs. |

## Quality pass (0.2.0)

No hard blocker stopped the work. Open items:

| Item | Detail |
|---|---|
| Supported Blender versions | Everything was run on Blender 5.1.1 on Windows 11 only. Blender 4.2 LTS, Linux and macOS are not installed on this machine; the clean-install test and the suites were not run there. The CI workflow has never run. |
| Clean install | `tests/test_install.py` installs the built zip into an empty Blender user folder, enables it, checks the token and takes the sidebar screenshot. A person following the README by hand in a fresh Blender was not done. |
| Per-loop measurement skipped | See DECISIONS.md. Loops were measured together; no per-loop deltas, no reverts. |
| Fixes made after the measured runs | `render_final` exposure correction and warning, `three_point` world, rig-scale handling in `finalize_asset`, part-level size requirements, argument synonyms. Unit-tested, not benchmarked. |
| Weak model still makes failed calls | 7 of 402 in the final round (10 of 484 at baseline). `validate_mesh` takes one object, `measure` needs `kind`, `camera_create` has no orbit angles. |
| Weak model results are mixed | Blind mean 4.17 to 4.45; two briefs slightly down, character rubric down 21 points (cause fixed afterwards). |
| Blind review noise | One reviewer per packet. Differences under about 0.7 on one brief are not reliable. |
| Barrel: baked plank gaps not visible | Strong model, requirement 07-05 "not met". Addressed in 0.3.0 (crease darkening); judged met, though faint. |
| No retopology tool | Added in 0.3.0 (`retopologize`). |
| `animation_contact_sheet` reports `moved: 0` for skinned meshes | It measures object transforms, not deformed vertices. The pictures are right; the number is misleading. |
| `create_primitive` reports dimensions before rotation | Reported by the weak model at baseline; not changed. |
| Research sources | The Blender manual could not be fetched (403). Loop 1 and 2 research is thin. |
| Other AI clients | `docs/function_tools.json` exists for them; none was tried. |

## Weak-spot fixes (0.3.0)

No hard blocker. Open items:

| Item | Detail |
|---|---|
| Blind review does not confirm most fixes | Strong mean 5.64 to 5.95, but unchanged builds moved by 0.83, so only the toad's +1.0 is beyond noise. See QUALITY.md. |
| Weaker model not re-run | The background fix was verified by re-rendering its seven saved scenes. Failed-call counts and weak scores are still the 0.2.0 numbers. |
| `cut_details` and booleans | A cut that would leave a gap in the surface is retried slightly larger, then skipped and reported (`cut: false`). Cuts leave n-gons on flat faces. Depth is measured along the view direction, so on a steep slope the cut is shallower measured square to the surface. |
| `retopologize` | Automatic only. Thin parts (toes, fingers) lose shape at low face counts; the result warns when the surface moves more than 3% of the size. The quad remesher needs a closed mesh; otherwise it falls back to decimation and says so. |
| `armature_bind` parts | Chosen automatically only when the mesh has three or more pieces and most have 150 vertices or fewer. A one-piece low-poly character still gets smooth weights. |
| Crease darkening | Changes the colour texture. Baking twice darkens twice; `restore` undoes it. `cavity=0` turns it off. |
| `render_final auto_background` | Changes the scene's world colour when the picture is mostly near-black and the world is black. A deliberate night scene needs `auto_background=false`. |
| Platforms | Still Blender 5.1.1 on Windows 11 only. |

## Reference method (0.4.0)

- **`cut_details` refuses a recess in the front face of a part after `shape_section` chamfered its top.** Seen on the
  pistol slide (a 6.8 mm circle in the muzzle face): both attempts reported "would leave a gap" although the mesh was
  watertight before. Cause not found. Worked around by modelling the barrel and guide rod as separate parts.
- **Dark-on-dark parts are missing from a reference's outline.** The pistol picture's trigger guard is nearly the
  background's brightness, so the fixed 0.12 threshold leaves it out and the IoU tops out near 0.92 with a correct
  model. An adaptive threshold or a hand-drawn subject mask would fix it; not built.
- **`subject_facts` cannot look anything up.** The caller has to search for dimensions and other angles; the tool only
  records them and checks consistency.
- **`surface_pattern` needs one material per patterned object** (it writes to the first material's PBR set) and a
  texture large enough: under 6 texels per repeat it warns and blurs.
- **One-picture limits remain.** With only a side view, every thickness and the far side are still estimates; the tool
  now says so instead of hiding it.
