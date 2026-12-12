# Loop 2: sculpting and retopology

## Research
Two subagents. Only two findings survived with a source (`research/raw/loop-2.json`):
- (medium) A sculpting crash course lists the stage order as Blockout (Blobout), Basic Shapes, Silhouette, Sculpted Details, Texture Details. Reading this as primary, secondary and tertiary forms is the reviewer's interpretation, not the article's claim: blockout through silhouette is primary, sculpted details is secondary, texture details is tertiary.  
  Source: https://mipmap.substack.com/p/crash-course-digital-sculpting-in
- (low) The same article says Dyntopo adapts geometry continuously in the area under the brush, while Remesh is applied after a number of sculpt strokes. It gives no numeric detail sizes or voxel values.  
  Source: https://mipmap.substack.com/p/crash-course-digital-sculpting-in

## What changed
- New tool `blob_blockout`: overlapping spheres and capsules (with `mirror_x`), fused by voxel remesh and smoothed,
  giving one closed, evenly tessellated mesh. This is the "blockout first" stage as one call.
- `sculpt_stroke` moves stroke points onto the nearest surface when they are a little off it and says so. Before,
  a point 2 cm off the skin returned `STROKE_MISSED`; this was the largest source of failed sculpt calls.
- `symmetry` accepts lower-case axes.
- Tests: `test_blob_blockout_fuses_parts_into_one_closed_mesh`, `test_blob_blockout_explains_a_bad_part`,
  `test_stroke_points_off_the_surface_snap_onto_it`.

## Score change (creature brief, pooled blind review)
Strong 4.67 to 6.00 (fidelity 68.2 to 86.4). Weak 3.00 to 4.17 (fidelity 59.1 to 77.3).

## What did not work
- No retopology tool was added. The creature ships as a dense remeshed sculpt (about 87,000 triangles). `asset_check`
  flags it against a game budget; the brief sets none. Quad retopology remains manual (`modifier_add` decimate or
  remesh, or `operator_call`).
- The weak model's toad is still anatomically confused (blind 4.17): the tool gives it a clean mesh, not a sense
  of where a toad's legs go.
- The painted belly edge is still jagged in both models' results (vertex-position paint at texture resolution).


How this loop was measured: the six loops were researched one after another but implemented in two passes and measured together (run sets `loop-a` and `final`), because one benchmark round with blind review costs about as much as a loop's implementation. Per-loop score deltas therefore do not exist; the deltas below are for the whole pass. See DECISIONS.md.
