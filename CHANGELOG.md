# Changelog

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
