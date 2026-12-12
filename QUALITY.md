# Quality report

Version 0.2.0, Blender 5.1.1, Windows 11. Numbers come from `benchmark/scores.json`; pictures from `benchmark/compare/`
(baseline sheet above, final sheet below, per brief and model).

## How it was measured
Seven fixed briefs in `benchmark/briefs/`, each with a requirement checklist. Each run is scored three ways:

1. **Rubric** (0 to 100, automatic): mesh validity, applied transforms, naming, materials, UV overlap and stretch,
   texel-density consistency, weights, silhouette IoU where there are references, `asset_check`.
2. **Fidelity** (0 to 100): share of checklist items met; measurable ones automatically, visual ones by the reviewer.
3. **Blind review** (1 to 10): a reviewer that sees only the brief and the renders grades form, proportion, surface
   quality, materials, lighting and appeal and names three flaws. The number shown is the mean of the six.

Two builders: "strong" is this model writing the calls as code (`benchmark/strong_builds.py`); "weak" is Claude Haiku
driving the tools from `benchmark/AGENT_PROMPT.md`, which was the same before and after. Reviewers are Claude Sonnet.

For the final comparison, baseline and final renders were shuffled into one pool and reviewed together, so the
reviewer could not tell old from new. The baseline therefore has two blind scores: its first review and the pooled
one. Compare final against **pooled**.

Each cell is rubric / fidelity / blind mean.

## Strong model
| Brief | Baseline (first review) | Baseline (pooled review) | Final (pooled review) | Blind change |
|---|---|---|---|---|
| 01_radio | 96.8 / 100.0 / 6.0 | 96.8 / 95.5 / 6.33 | 96.8 / 100.0 / 6.67 | +0.34 |
| 02_creature | 96.6 / 68.2 / 4.5 | 96.6 / 68.2 / 4.67 | 96.6 / 86.4 / 6.0 | +1.33 |
| 03_character | 95.9 / 90.9 / 4.5 | 95.9 / 95.5 / 4.33 | 97.6 / 95.5 / 6.5 | +2.17 |
| 04_vehicle | 96.9 / 86.4 / 4.5 | 96.9 / 95.5 / 5.0 | 96.8 / 100.0 / 6.17 | +1.17 |
| 05_bookcase | 96.5 / 95.0 / 5.17 | 96.5 / 95.0 / 5.17 | 96.1 / 100.0 / 5.83 | +0.66 |
| 06_reference_truck | 97.3 / 100.0 / 4.67 | 97.3 / 100.0 / 4.5 | 97.3 / 100.0 / 5.0 | +0.50 |
| 07_pbr_barrel | 100.0 / 94.4 / 6.67 | 100.0 / 88.9 / 5.67 | 100.0 / 88.9 / 5.67 | +0.00 |
| **mean blind** | 5.14 | 5.10 | 5.98 | +0.88 |

## Weaker model (Haiku)
| Brief | Baseline (first review) | Baseline (pooled review) | Final (pooled review) | Blind change |
|---|---|---|---|---|
| 01_radio | 99.8 / 95.5 / 6.0 | 99.8 / 95.5 / 5.5 | 96.8 / 95.5 / 6.0 | +0.50 |
| 02_creature | 93.1 / 63.6 / 3.17 | 93.1 / 59.1 / 3.0 | 97.1 / 77.3 / 4.17 | +1.17 |
| 03_character | 96.6 / 86.4 / 4.33 | 96.6 / 77.3 / 3.5 | 75.7 / 90.9 / 4.0 | +0.50 |
| 04_vehicle | 99.8 / 100.0 / 5.0 | 99.8 / 95.5 / 4.67 | 99.6 / 95.5 / 4.33 | -0.34 |
| 05_bookcase | 100.0 / 85.0 / 4.0 | 100.0 / 90.0 / 4.33 | 96.7 / 85.0 / 4.67 | +0.34 |
| 06_reference_truck | 99.6 / 91.7 / 4.17 | 99.6 / 91.7 / 3.17 | 97.0 / 91.7 / 3.17 | +0.00 |
| 07_pbr_barrel | 100.0 / 88.9 / 5.67 | 100.0 / 94.4 / 5.0 | 100.0 / 94.4 / 4.83 | -0.17 |
| **mean blind** | 4.62 | 4.17 | 4.45 | +0.29 |

Failed tool calls, weak model: baseline 10 of 484 calls; final 7 of 402 calls. Strong model: none in either.
Both models completed all seven briefs in both rounds.

## Reading the numbers honestly
- The rubric was at 93 to 100 before any work. It cannot show improvement; it catches breakage, and it caught one
  (weak character, 96.6 to 75.7: the model scaled the armature and left the scale unapplied).
- Strong model: six of seven briefs improved in blind review, by 0.3 to 2.2 points. The PBR barrel did not move.
- Weak model: four up, one flat, two slightly down; mean +0.28. That is a small gain, inside reviewer noise for any
  single brief. The clear weak-model gains are the creature (+1.17) and fewer failed calls.
- Nothing here is good in an absolute sense. The best final result is 6.67 of 10, on a scale where 7 is "a competent
  professional asset". The reviewer's word for most of it is "primitive".
- One reviewer per packet, one sitting. The same baseline pictures moved by up to 1.0 between the first and pooled
  reviews. Treat differences under about 0.7 on a single brief as noise.
- Two sheet tiles (the three-quarter view on the truck and barrel) were missing in every review round, baseline and
  final alike, because of a long-path bug in the sheet builder. It is fixed in the files now on disk, but the
  scores were given without that view.
- These fixes were made after the measured runs and are covered only by unit tests, not by a benchmark round:
  `render_final` exposure correction and black-background warning, the lighter `three_point` world, rig-scale
  handling in `finalize_asset`, part-level size requirements, argument synonyms.

## Requirement checklists: what is still unmet in the final round
Strong: creature back bumps, mouth line and belly colour edge "partly"; character walk deformation "partly";
barrel plank gaps "not met". Everything else met.
Weak: creature five items "partly"; character head size and walk "partly"; vehicle wheel arches "partly"; bookcase
shelves, crown moulding and books "partly"; truck one item "partly"; radio one item "partly"; barrel hoops "partly".
Full lists with evidence are in `benchmark/scores.json` under each run's `checklist`.

## What still looks weak
1. **Normal-map detail does not read** (barrel): baked plank gaps are invisible at render size.
2. **Hard-surface models are assembled boxes** (truck, weak car): matching a silhouette is rewarded, shaping is not.
3. **Organic anatomy** depends on the model's own judgement (weak toad).
4. **Painted colour boundaries are jagged** (toad belly).
5. **Joints crumple** on blocky characters during the walk.
6. **The weak model takes the older picture path** and gets black backgrounds unless the tools stop it.
7. **No retopology tool**: sculpts ship dense.

## What to do next
1. Re-run the benchmark as it stands to measure the post-run fixes, with three reviewers per packet to cut noise.
2. A detail-bake helper that sizes high-poly features to the texel density, so baked detail survives.
3. A soft-edged paint mode (anti-aliased boundary) for `texture_fill` and `texture_paint`.
4. Joint loops: a tool that adds supporting edge loops at bone joints before binding.
5. A quad retopology helper (remesh to a target face count with a silhouette check).
6. Per-loop benchmark rounds, which this pass did not do.

## 0.3.0: fixes for the weak spots above

Each of the six tool-level items in "What still looks weak" was worked on. What was done, and what the evidence shows:

| Weak spot | Fix | Evidence |
|---|---|---|
| Hard-surface models are assembled boxes | `cut_details` (recess, groove, hole as real geometry); `create_profile_mesh reference=` traces a part's outline from a reference | Truck rebuilt from traced outlines with cut windows, doors, lamps, panels and hubs; silhouette IoU 0.987 / 0.993 / 0.990. Car door lines are cut in, not stuck on. The reviewer still called the truck "boxy and simple". |
| Baked normal detail does not read | Normal bakes darken creases in colour, roughness and AO (`cavity`), report `detail`, warn when flat, take `strength` | Barrel plank gaps and hoop edges are now visible in the renders; the reviewer judged requirement 07-05 met (was not met) but still called the gaps "faint at the front". |
| Painted colour edges are jagged | `texture_fill` feathers region edges and uses smooth normals; `texture_paint` edges fade over 1.5 texels | Toad belly boundary is smooth in every view. Hard edges between flat faces stay exact. |
| Blocky characters crumple at joints | `armature_bind` binds separate blocks by parts | Walk strip: torso no longer deforms, limbs bend only at the joint. The reviewer still marked the walk item "partly" (the figure is very simple). |
| No retopology tool | `retopologize` | Toad: 87,004 triangles to 15,726 for the whole model (body about 12,000 quads-as-triangles), detail baked to a normal map. |
| Weak model's dark backgrounds | `render_final auto_background`; near-black pixels are counted, not only pure black | The weaker model's seven saved scenes were re-rendered through `render_final`. The four that were 72-89% near-black (character, car, truck, barrel) came out with a grey background and under 3% dark pixels; the other three were unchanged. Pictures in `benchmark/runs/fix1/_weak_rerender/`. |

### Blind review, strong builds, 0.2.0 final against 0.3.0 (pooled, one reviewer per picture)

| Brief | 0.2.0 final | 0.3.0 | Build changed? |
|---|---|---|---|
| Radio | 6.00 | 6.83 | no |
| Toad | 5.83 | 6.83 | yes (retopology, soft edges) |
| Character | 5.67 | 5.17 | yes (binding only) |
| Car | 5.17 | 4.83 | yes (door lines cut in) |
| Bookcase | 5.67 | 6.50 | no |
| Truck | 4.67 | 5.17 | yes (traced parts, cut details) |
| Barrel | 6.50 | 6.33 | yes (crease darkening) |
| Mean | 5.64 | 5.95 | |

Read this plainly: two builds that did not change at all moved by +0.83, so differences of that size are reviewer
noise. Only the toad's gain is larger than that. The review does not show that the truck, car, character or barrel
got better as pictures, even though each specific defect is gone when you look at the renders. The same 0.2.0 pictures
scored a mean of 5.98 in the earlier pooled review and 5.64 in this one.

Rubric and fidelity for 0.3.0 are in `benchmark/scores.json` under `fix-0.3.0`; before-and-after sheets are
`benchmark/compare/*_strong_fix1.png`.

### Not done in 0.3.0
- The weaker model was not run again. Its dark-background fix was checked by re-rendering its saved scenes, not by a new run.
- Organic anatomy (item 3) depends on the caller's judgement and was not addressed.
- Still open from the reviews: the character is a set of plain blocks; wood has no grain; the truck's parts are still simple prisms.
- Retopology is automatic. On the toad the reviewer noticed ragged toes, which thin parts get at this face count.
