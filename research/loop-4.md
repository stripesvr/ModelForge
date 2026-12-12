# Loop 4: rigging and animation

## Research
Three subagents (walk cycle poses, animation principles, skinning). Raw: `research/raw/loop-4.json`.

Kept:
- (medium) A 24 fps walk with 12 frames per step makes a 24-frame cycle with poses at contact 1, down 4, passing 7, up 10, opposite contact 13. Slower walks use 14-18 frames per step and faster walks 8-10.  
  Source: https://cursa.app/en/page/character-animation-starter-kit-building-a-walk-cycle-with-contacts-passing-and-extremes
- (high) The second half of a walk is the first half with the legs swapped: the frame 1 pose is pasted opposite at frame 13, frames 4, 7, 10 are pasted opposite at 16, 19, 22, and frame 25 copies frame 1 so the cycle loops.  
  Source: https://download.autodesk.com/us/3dsmax/2011/help/files/WS1a9193826455f5ff-e569a012180ce5891143f.htm
- (low) The hips are lowest at the down pose and highest at the up pose, drift toward the support leg during down and passing, and the drop should stay subtle so the walk does not read as a squat. The source gives no numeric hip amount.  
  Source: https://cursa.app/en/page/character-animation-starter-kit-building-a-walk-cycle-with-contacts-passing-and-extremes
- (medium) Each arm swings opposite its leg, forward at contact, moving like a pendulum with slight overlap; swing size reflects character attitude (larger for confident, tighter for sneaky).  
  Source: https://cursa.app/en/page/character-animation-starter-kit-building-a-walk-cycle-with-contacts-passing-and-extremes
- (high) Skinned meshes in Unity are capped at 4 bones per vertex unless the Auto setting is chosen, and the cap should be set on import rather than at runtime for performance.  
  Source: https://docs.unity.com/en-us/engine/current/manual/assets-and-media/asset-types/mesh/components-reference/class-skinned-mesh-renderer
- (medium) In Blender each vertex's bone transforms are divided by the sum of its weights, so every vertex always deforms by exactly 100 percent, and vertex group names must match bone names exactly, including capitalization.  
  Source: https://cs.trinity.edu/~jhowland/blender-documentation/x5248.html

Discarded: 2, 3 (sources disagree on frame numbering; the 1/4/7/10/13 layout was used), 4 (needs IK foot
controls the simple rigs do not have), 7 to 10 (general principles, no tool change).

## What changed
- New tool `walk_cycle`: finds leg, arm, hip and spine bones by name, keys contact, down, passing and up poses for
  both sides (frames 1, 4, 7, 10, 13 and mirrored), arms opposite the legs, hip bob, and makes the curves cyclic.
  Rotations are computed about world axes, so bone roll does not matter.
- `armature_bind` (automatic): vertices that Blender's automatic weights leave empty are weighted to the nearest
  bones, with separate pieces of the mesh held to the bone they sit on; weights are normalised to sum to 1.
- `finalize_asset` applies a uniform armature scale to bones, meshes and animated offsets, and blocks on a
  stretched rig.
- Tests: the two `walk_cycle` tests, `test_skinning_fills_vertices_automatic_weights_left_out`,
  `test_finalize_applies_a_scaled_rig_without_changing_the_animation`.

## Score change (character brief, pooled blind review)
Strong 4.33 to 6.50. Weak 3.50 to 4.00, with the automated rubric falling from 96.6 to 75.7.

## What did not work
- The weak model sized its character by scaling the armature, which left unapplied scale on every part and cost
  the rubric 21 points. `finalize_asset` reported "finished" anyway. That hole is now closed (see above), but the
  fix was made after the measured run and has only its unit test behind it.
- A first version of the nearest-bone fallback let the head follow an arm bone; the per-piece rule fixed it.
- First walk swung the legs backwards; fixed and pinned by a test on foot positions.
- `animation_contact_sheet` still reports `moved: 0` for a skinned mesh (it measures object transforms). Not fixed.
- Reviewers still see the torso crumple at some frames on the strong character: blocky parts with two-bone
  blending have no edge loops at the joints.


How this loop was measured: the six loops were researched one after another but implemented in two passes and measured together (run sets `loop-a` and `final`), because one benchmark round with blind review costs about as much as a loop's implementation. Per-loop score deltas therefore do not exist; the deltas below are for the whole pass. See DECISIONS.md.
