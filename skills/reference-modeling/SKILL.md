---
name: reference-modeling
description: Build a 3D model in Blender from reference images with the ModelForge MCP tools. Use when the user supplies front, side, top or other reference images, or ordinary photos taken from any angle (or a description plus images) and wants a model that matches them, or asks to model, sculpt or fix a model "from reference". Covers inventory, scale calibration, block-out, the compare-and-fix loop, sculpting, and the finish checks.
---

# Modeling from reference images

You cannot judge a model by reasoning about it. Every claim about shape has to come from a tool result:
a render you looked at, an IoU, an extent delta, a validation report. The loop below is built around that.

All lengths are meters, angles degrees, coordinates world space. Every tool that changes the scene takes a
checkpoint first and returns its id, so any step can be undone with `restore`.

## 0. Facts first

Before any geometry, know what the subject is. One picture never shows all three dimensions.

1. Identify the exact subject (maker, model, variant). Look up its real size and other angles instead of
   inventing them.
2. `subject_facts` with `action: "set"`: name, `width` (X), `depth` (Y), `height` (Z), `source`, and
   `guessed: [...]` for anything still estimated.
3. After calibrating (section 2), `subject_facts` with `action: "check"`. It compares each picture's
   proportions with the recorded size. A mismatch over 6% means the wrong variant or a wrong subject box.

The order of work is fixed, and each step gates the next: facts, scale, block-out per part, cross-sections,
silhouette check, secondary forms as geometry, tertiary detail in the texture, bevels, render. `guide` with
`topic: "reference"` returns the same list.

## 1. Inventory

1. `scene_summary` to see what already exists.
2. `reference_load` each image with the axis it was drawn from (`front`, `right`, `top`, ...). Convention:
   the subject's front faces -Y, so the front view shows X (width) and Z (height), the right view shows
   Y (depth) and Z, the top view shows X and Y.
3. `reference_list`. Read `missing_views` and `notes`, and say them out loud to the user. A missing back,
   left or bottom view means you are assuming symmetry with the opposite view. Any reference with
   `silhouette.extractable: false` cannot be scored, so that view will be judged by eye only.

Look at `silhouette.bbox_px` in the result: it is where the subject was found. Glow, shadows and captions are
not the subject. If the box is wrong, pass `subject_px: [x0, y0, x1, y1]` to `reference_calibrate`.

Do not start modeling until you have stated what is missing and what you are assuming.

## 2. Scale

Call `reference_calibrate` on every reference, in this order of preference:

1. A real dimension the user gave: `target_length` with `measure_axis` (silhouette height or width), or
   `pixel_a` / `pixel_b` for a marked distance.
2. No dimension: pass `category` (chair, mug, car, human, ...) and let the tool estimate. The result's
   `assumption` field is the sentence to repeat to the user.

Calibrate each image on its own unless they were drawn at the same scale (`apply_to_all`). Check that
views agree: the height from the front and side references should match, and so should width (front vs
top) and depth (side vs top). A disagreement over about 3% means the references are inconsistent. Say so
and pick one view as the authority for that axis.

## 3. Block-out, then cross-sections

1. One simple object per real part, named for what the part does (a pistol is slide, frame, trigger guard,
   magazine base, not one outline). `create_profile_mesh` (extrude for a flat outline, lathe for round
   things) or `create_primitive`. No detail, no bevels.
2. Never extrude one outline for the whole object, and never use one thickness for every part. Thickness per
   part comes from `subject_facts` and other angles.
3. `shape_section` on every extruded part. An extruded outline is a slab with square edges; real parts are
   round, chamfered or tapered across their thickness. If it reports `width_asked` with a warning, the part
   was too thin for the width you asked and a smaller one was used.
4. Keep parts as separate objects while proportions are still moving.
5. `silhouette_compare` against every reference. This is iteration 1.

**The detail gate.** While a reference is loaded, `cut_details` and `surface_pattern` refuse to run
(`BLOCKOUT_NOT_CHECKED`, `BLOCKOUT_NOT_MATCHED`) until the last `silhouette_compare` is 0.85 or more. Fix the
block-out; do not pass `skip_blockout_check` to get round it unless the reference cannot be scored.

**After the block-out matches:**

- Secondary forms as geometry, largest first: `cut_details` for ports, slots, panels and grooves that change
  the outline or catch light at viewing distance; separate small objects for levers, pins and sights.
- Tertiary detail in the texture: `surface_pattern` (diamond, ribs, dots, grooves) for checkering, knurling,
  stippling. Do not cut fine repeating texture as geometry; it breaks later cuts.
- Judge relief in a lit three-quarter view (`studio_shot`, or `render_view` clay). Head-on views hide it.

## 4. The loop

Repeat until done:

1. **Compare every view**, not only the one you just worked on: `silhouette_compare` per reference with a
   `label` saying what changed. A fix in one view often breaks another.
2. **Look at the overlay** (green = match, red = model sticks out, blue = model is missing there) and read:
   - `extents.delta`: how far each side of the model's outline is from the reference's, in meters.
   - `regions`: the largest mismatches, each with `center_world`, `bbox_world` and a `fix` hint.
3. **Fix the largest discrepancy first**, and only that one. Order of work:
   primary volumes (overall size and position of the big masses), then secondary forms (tapers, slopes,
   cut-outs, the widths of individual parts), then tertiary detail (small parts, bevels). Do not add
   detail while a primary volume is still wrong.
4. Use the numbers. A `reference_only` strip from x 0.050 to 0.060 means the part should be 0.01 m wider
   on that side. Do not eyeball what the tool has measured.
5. `validate_mesh` on anything you edited. Fix problems when they appear, not at the end.

**Stop when** every scoreable view has IoU >= 0.92, or when the improvement over the last three
iterations is under 0.005 (`flattened: true`). When it flattens below the threshold, stop and report the
remaining regions instead of grinding. `compare_history` gives the whole log for the report.

Also look from where the references do not: `render_view` with `view: "three_quarter"` and
`mode: "clay"` (form), `"normals"` (shading errors, flipped faces), or `render_contact_sheet`. Silhouettes
say nothing about surfaces facing the camera.

## 4b. Photos taken from an angle

`reference_load` is for drawings and photos shot straight from the front, side or top. A three-quarter photo, a
product shot on a table or a phone picture goes through the photo tools instead:

1. `photo_load`, then look at the preview: only the subject should be tinted. If not, `photo_outline` with
   `subject_px` (a box) or `outline_px` (a traced outline).
2. `subject_facts` with the real size, then block out every part at that size, including the parts that break the
   symmetry (spout, handle, door): the camera is found from the outline.
3. `photo_outline parts={...}` for two to four distinctive parts, named like the objects.
4. `photo_match_camera`, then `photo_compare` and look at the ghost image. Wrong side or mirrored: solve again with
   `view_hint`, `yaw` or `landmarks`.
5. `photo_fit` to fit the parts' sizes and places, then the loop of section 4 with `photo_compare` in place of
   `silhouette_compare`. Check the depth with `render_contact_sheet`: one photo cannot see it.
6. `photo_point` turns a pixel into a 3D point, `line_compare` finds missing creases and seams, and
   `texture_project reference=<photo>` projects the photo's colours.

Stop when `photo_compare` scores 0.9 or more for every photo and the parts report no move or scale.

## 5. Choosing tools

| Need | Tool |
|---|---|
| A box, cylinder, sphere of known size | `create_primitive` |
| A round profile (vase, bottle, wheel) | `create_profile_mesh` method `lathe` |
| A flat outline with thickness | `create_profile_mesh` method `extrude` |
| Change a part's overall size | `set_transform` with `dimensions`, then `apply_transforms` |
| Move one side of a part | `select_elements` (by `normal_direction` or `box`), then `edit_transform` |
| Add a taper or slope | `edit_loop_cut`, then select and move the new verts |
| Add a step, panel or recess | `select_elements`, `edit_inset`, `edit_extrude` |
| Cut a hole or notch | `modifier_add` BOOLEAN with a cutter object |
| Symmetric object | model one half, `modifier_add` MIRROR |
| Rounded organic mass | block out, `join_objects`, `voxel_remesh`, then `sculpt_stroke` |
| Bulge or dent a region smoothly | `edit_transform` with `falloff_radius`, or sculpt `grab` / `inflate` |

## 6. Sculpting

Use sculpting for organic form, after the block-out matches in silhouette.

1. Clean base first: `join_objects`, then `voxel_remesh` with a voxel size around 1/60 of the object's
   size. Check `validate_mesh` reports watertight.
2. `sculpt_stroke` takes world-space points on or near the surface, a `radius` in meters, `strength`, and
   `symmetry`. Brushes: `clay_strips` and `draw` to build up, `inflate` to swell, `grab` and `snake_hook`
   to move mass, `crease` and `pinch` for lines, `flatten` for planes, `smooth` to calm, `mask` to protect.
3. Work large to small: big radius and `grab` for proportion, then build-up, then creases. Smooth lightly
   between passes.
4. After every few strokes: `render_view` clay from two angles and `silhouette_compare`. A stroke that
   made things worse is undone with `restore`.
5. When the surface gets stretched, `voxel_remesh` again. For added detail while sculpting use
   `sculpt_dyntopo` (needs a Blender window; leaves triangles, so finish with `voxel_remesh`).
6. `multires_setup` is for detail on a clean quad base you want to keep. Native strokes edit its top level.
7. With no Blender window the strokes use a built-in engine that moves existing vertices only. It reports
   `engine: "numpy"`. It cannot add geometry, so remesh finer first if you need more detail.

## 7. Quality bar before calling it done

- Quads wherever possible. `validate_mesh` should show no n-gons on deforming or curved surfaces and
  no non-manifold edges, loose geometry, zero-area faces or flipped normals. Flat caps may stay n-gons
  if nothing will bend them; say so.
- Edge flow follows the form: loops run around limbs and openings, not across them.
- No perfectly sharp edges on anything meant to look real: `select_elements` by `sharp_edges`, then
  `edit_bevel` with a small width (about 1% of the part's size) and 2 segments.
- `shade` with `mode: "auto"`, `angle_deg: 30`, `weighted_normals: true`.
- Real-world scale. `measure` with `kind: "bounds_vs_target"` against the known dimension.
- No unapplied scale: `apply_transforms` (object_info lists `unapplied`).
- Origin at bottom center for props, at the base between the feet for characters: `set_origin`.
- Named parts, parented to one root, no leftover cutters or helpers.

## 8. Report

Tell the user, with numbers:

- IoU per view for the last iteration, and whether it reached the threshold or flattened.
- The iteration log (`compare_history`): what changed each step and what it did to the score.
- What you assumed: missing views, estimated scale, anything a reference could not show.
- What is still off: the remaining regions, with where they are.
- Validation: watertight or not, quad ratio, any problems left and why.

## When a tool fails

Every failure returns `error.code`, `error.message`, `error.hint`, the arguments you sent, Blender's own
reports and a traceback. Read the hint first. A failed change is rolled back automatically
(`rolled_back: true`), so the scene is as it was before the call. Common ones:

- `NOTHING_SELECTED`: call `select_elements` first. Edit tools work on the stored selection.
- `OBJECT_NOT_FOUND`: the hint lists the names that exist.
- `STROKE_MISSED`: the stroke points were not near the surface. The hint gives the object's bounds.
- `NO_GUI`: the tool needs a Blender window. Use `render_view` instead of `viewport_capture`, and
  `engine: "auto"` for strokes.
- `UNKNOWN_SETTING` / `BAD_SETTING` on a modifier: the hint lists valid names or values.

If the scene is in a state you do not understand, `checkpoint_list` and `restore` to the last one you
trust, then `scene_summary`.
