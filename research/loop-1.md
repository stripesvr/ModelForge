# Loop 1: modeling craft

## Research
Three Haiku subagents (topology, bevels and shading, booleans and modifier order). The Blender manual returned
HTTP 403 to the fetch tool for every page tried, so manual-based claims could not be sourced and were dropped.
What came back with a source was general subdivision theory. Raw findings: `research/raw/loop-1.json`.

Kept (each changed a rule or a tool):
- (high) Catmull-Clark subdivision keeps the number of extraordinary vertices (valence not equal to 4) constant after the first iteration, so every pole in the base mesh survives into every subdivided level. Poles should therefore be placed on flat or low-curvature areas, and a count of valence-3 and valence-5+ vertices is a useful pre-subdivision check.  
  Source: https://en.wikipedia.org/wiki/Catmull%E2%80%93Clark_subdivision_surface
- (high) Each subdivision pass typically multiplies face count by about 4, and the page says iteration is typically limited to no more than five passes. Predicted render face count is roughly base quad count x 4^levels (level 3 is 64x the base), so levels above 3 are rarely justified for game or prop assets.  
  Source: https://en.wikipedia.org/wiki/Subdivision_surface
- (medium) Repeated Catmull-Clark subdivision produces progressively rounder meshes, so sharp features lose their edge as levels increase. Holding a hard edge requires an added support loop close to the edge or an edge crease, not a higher level count.  
  Source: https://en.wikipedia.org/wiki/Catmull%E2%80%93Clark_subdivision_surface
- (medium) Catmull-Clark accepts an arbitrary polyhedron as input, and each face of any size gets a face point, so n-gons are valid subdivision input. The resulting quads are generally not planar, which means n-gons are a shading concern rather than a hard error when the target is a subdivision surface.  
  Source: https://en.wikipedia.org/wiki/Catmull%E2%80%93Clark_subdivision_surface

Discarded as changing nothing: findings 2, 5, 6 (continuity classes and renderer triangulation; already covered by `validate_mesh`).

Not sourced, used from prior knowledge and verified by test instead: bevel width as a fraction of the smallest
side, weighted normals after a bevel, boolean cutters for wheel arches.

## What changed
- New tool `bevel_hard_edges`: selects edges sharper than an angle, bevels them (default width 2% of the smallest
  side, 2 segments), shades smooth by angle and adds weighted normals. One call replaces five.
- `create_primitive` and every enum argument accept any letter case and spaces ("UV Sphere", "CUBE").
- `camera_create` fits every corner of the subject for the picture's shape (tall subjects were cut off).
- Strong builds: boolean wheel arches, profile-extruded glass, bumpers and door lines on the car; grille frame,
  dial ticks and back panel on the radio; full shelves, leaning book and vase on the bookcase.
- Tests: `test_bevel_hard_edges_bevels_and_fixes_shading`, `test_option_spelling_and_case_are_accepted`,
  `test_camera_create_fits_a_tall_subject_in_a_wide_frame`.

## Score change (strong model, pooled blind review, baseline to final)
radio 6.33 to 6.67, vehicle 5.00 to 6.17, bookcase 5.17 to 5.83, reference truck 4.50 to 5.00.

## What did not work
- The reference truck is still boxes: silhouette IoU was already 0.97 or more, and nothing in the tools pushes a
  model past matching the outline. Reviewers still call it primitive (5.0).
- Research for this loop was thin. The best-practice content came from what the baseline reviewers named as flaws.


How this loop was measured: the six loops were researched one after another but implemented in two passes and measured together (run sets `loop-a` and `final`), because one benchmark round with blind review costs about as much as a loop's implementation. Per-loop score deltas therefore do not exist; the deltas below are for the whole pass. See DECISIONS.md.
