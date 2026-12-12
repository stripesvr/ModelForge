# Loop 5: presentation and coverage

## Research
Three subagents (studio lighting, camera and framing, colour management). Raw: `research/raw/loop-5.json`.

Kept:
- (medium) Three-point key light sits 30 to 45 degrees to one side of the camera-subject axis and 30 to 45 degrees above it. The fill sits on the opposite side at 30 to 45 degrees, generally lower near camera height, and is often up to half the key's brightness. Too much fill flattens the image.  
  Source: https://en.wikipedia.org/wiki/Three-point_lighting
- (medium) Fill power is typically 1 to 2 stops below the key, which is a key-to-fill ratio of about 2:1 to 4:1. A lower fill raises the ratio and gives a more dramatic look. One worked example used about 2.5:1 key to fill.  
  Source: https://www.modelmayhem.com/education/?p=8923
- (medium) Softness is controlled by the light's size relative to the subject: the larger the softbox is relative to the subject, the softer the light. Softbox shape also matters; strip softboxes suit rim lights and long soft highlights.  
  Source: https://en.wikipedia.org/wiki/Softbox
- (medium) A normal lens on a full-frame 35 mm camera is about 50 mm, with an angle of view near 53 degrees diagonally. Telephoto lenses start around 85 mm and up. Short focal lengths foreshorten the subject, and long focal lengths flatten it and narrow the angle of view.  
  Source: https://en.wikipedia.org/wiki/Focal_length
- (medium) AgX became the default view transform for new files in Blender 4.0, replacing Filmic. It handles very bright, saturated highlights better than Filmic, and it avoids the hue shifts associated with ACES. The article gives no exposure or look settings for AgX, so exposure must still be tuned by test render.  
  Source: https://www.blendernation.com/2023/09/05/filmics-successor-new-agx-view-transform-in-blender-4-0/

Discarded: 2 (covered by 0 and 1), 4, 6, 7, 8 (no tool change).

## What changed
- New tool `studio_shot`: curved seamless backdrop turned to the camera, key, fill and rim area lights sized to the
  subject (ratio about 1 : 1/3.5 : 1.3), camera fitted to the subject for the picture's shape (portrait for tall
  subjects), Standard view transform, and an exposure pass that sets the backdrop's brightness without letting the
  brightest 2% of the picture pass 0.93. Stage objects are ignored by checks, export and later shots.
- `render_final`: for a single PNG it measures blown-out and black areas, corrects exposure and renders again,
  and warns when over 30% of the picture is black background. `lighting_preset three_point` uses a mid-grey world
  instead of near-black.
- Pictures can be written to paths over 260 characters on Windows.
- Coverage audit: `COVERAGE.md`.
- Tests: four in the `Presentation` class, `test_pictures_are_written_past_the_windows_path_limit`.

## Score change (blind "lighting" grade, pooled review, strong model)
Every strong final picture used `studio_shot`; lighting grades are 5 or 6 on all seven (baseline pooled: 3 to 5 on
six of seven). Reviewers still note a dark corner gradient and tight or small framing on three of them.

## What did not work
- The weak model did not call `studio_shot` in six of seven runs. The benchmark instructions name `render_final`,
  and it followed them. Its pictures kept black backgrounds (character lighting grade 3). The `render_final` and
  `lighting_preset` changes above target exactly this path but were made after the measured run.
- The first `studio_shot` overexposed everything; highlight protection fixed it.


How this loop was measured: the six loops were researched one after another but implemented in two passes and measured together (run sets `loop-a` and `final`), because one benchmark round with blind review costs about as much as a loop's implementation. Per-loop score deltas therefore do not exist; the deltas below are for the whole pass. See DECISIONS.md.
