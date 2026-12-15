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

## 0.13.0: craft checks

No builder benchmark was rerun for this release. What was measured:

**Kits under `craft_review`** (the new rubric, 0-100; the tool's own scores, not an outside review). Each kit is
built with its defaults and reviewed with its category.

| Kit | Before | After | Medium findings before | after |
|---|---|---|---|---|
| Radio (housing, grille, knob, handle) | 96 | 99 | 2 | 0 |
| Car (sedan) | 89 | 94 | 2 | 0 |
| Person | 98 | 98 | 0 | 0 |
| Creature | 94 | 98 | 2 | 0 |
| Barrel | 87 | 97 | 5 | 0 |
| Table | 89 | 98 | 5 | 0 |
| Bookcase | 91 | 95 | 2 | 0 |
| Crate | 99 | 99 | 0 | 0 |

15 of the 18 medium findings were real and fixed in the kits:
- sharp edges on trims, legs, mouldings, books, staves and hoops;
- smeared shading on knobs and car details;
- single-sheet car glass;
- the barrel's core cutting through its staves;
- dark iron with no real metal in it;
- trim and core colours darker than any real material.

3 were false alarms, fixed in the checks: a one-wood table counted as "one tone", a one-colour creature the same, and
rounded feet not counted as touching the ground. A test now keeps the radio and barrel kits free of high and medium
findings.

**What the checks get right in the tests:**
- a chair modelled in centimetres;
- a mug three times too big with a 2 mm handle;
- stairs with a 25 cm riser;
- coin-sized screws;
- a single-sided shell;
- a top-heavy column;
- a short leg;
- a sphere blob against a figure with limbs;
- two neighbouring parts in one value;
- a smooth-shaded panel;
- an 18 mm lens on a product close-up;
- tube legs.

Toys, single-wood furniture, curved smooth surfaces and hanging objects are left alone.

**Running the new destination checks on the kits** found two kit faults, both fixed:
- **The car was 454k triangles**, almost all in the door shut lines: a thin strip's grid was sized by its width, so
  it ran hundreds of rows tall. It is now about 64k and looks the same. That is still above the 10-50k usual for a
  game vehicle, so `delivery_check target=game` reports it (low); the windows are most of it, and a coarser window
  grid made the glass rims paper-thin, so they stay as they are. The body also had 85 concave five-sided faces (each
  engine triangulates those its own way); they are now split into triangles. The concave test ignores corners that
  turn in by less than 5 degrees, which had flagged 41 harmless ones.
- **Stylised character joints sat outside the limbs.** Elbows, wrists and ankles were 3-11 cm from the limb's middle,
  because the body is merged and smoothed after the joints are placed. They are now centred in the limb as built. The
  skin also had up to 7 influences per vertex and 60-170 vertices following a bone on the other side; it now keeps 4
  with none crossing. Both rigged characters pass `rig_check` with no findings, and the walk cycle still deforms
  cleanly.

`print_check` reports what a render model would need before printing: on a 10 cm barrel the hoops are 0.14 mm
thick and the staves overlap; the radio's trim is an open frame. That is correct, and the kits stay render models.
`print_check` and `rig_check` also flag, in the tests: an open sheet, a 0.3 mm wall, a sealed cavity with no escape
hole for SLA, a T-shape that needs support upright but not upside down (and not on SLS), vertices with no weight,
weights that do not sum to 1, a straight IK chain and joints placed beside the mesh. `delivery_check` flags a
roughness map read as colour and a 300 px texture.

**Game pipeline checks.** In the tests, `uv_check` finds:
- a missing UV map;
- faces stacked on one island;
- one island at a third of the density;
- a face squeezed to a point;
- islands packed closer than the padding asked for;
- a baked texture whose gutter is black instead of dilated.

`delivery_check engine=unity` finds a collision copy as dense as the render mesh, a hull over Unity's 255 triangles
and a LOD with a moved origin. `engine=unreal` finds missing SM_ prefixes and an OpenGL normal map. The texture memory
of a 2K colour map plus a 2K normal map comes out at 8.0 MB (BC1 and BC5 with mips), as the formats give.

Measuring `auto_uv` with `uv_check` showed it did not leave the padding it promised: Blender's unwrap scales its
margin, giving 4-5 px between islands on a cube and a sphere where 8 were asked, and 15 px on a wheel. Islands are
now packed again with an exact margin, and the cube and the sphere hold the full 8 px. The wheel still fills only
about 30% of its texture: smart projection cuts it into 510 islands, and `uv_check` says so. The cost is time: `auto_uv` on the sedan's seven meshes went from 6 to 31 seconds.

**Not measured:** whether a builder that runs `craft_review` produces better models than one that does not. That
needs the benchmark, which was not rerun.

## 0.12.0: modelling from photos taken at an angle

**Briefs.** Four new briefs in `benchmark/briefs_photo/` (kettle, watering can, spray bottle, bar stool), each one
photo of a hidden object shot at an angle on a wall-and-table background with a shadow, with its real size in the
brief. The hidden objects, cameras and the scorer stay out of the repository so builders cannot see them.

**Score.** Each result is aligned to the hidden object (centre, floor, best of four turns) and its outline compared
(IoU) through the photo's true camera, and from front, side, top and the opposite three-quarter view, which the
photo never shows.

| Brief | 0.11.0 photo | 0.11.0 hidden views | new photo | new hidden views |
|---|---|---|---|---|
| Kettle | 0.80 | 0.85 | 0.76 | 0.80 |
| Watering can | 0.63 | 0.76 | 0.65 | 0.69 |

One Haiku run per brief and version, same prompt as every other benchmark, no mention of the new tools. **The new
tools did not help these runs.** Why: the automatic cut-out failed on the photos (IoU 0.28 against the true outline
for the watering can), so the camera was fitted to the wrong outline, and the kettle builder traced the outline by
hand. The other two briefs were not run.

**Fixed after the runs, measured without builders.**

| Photo | Cut-out IoU before | after |
|---|---|---|
| Kettle | 0.91 | 0.99 |
| Watering can | 0.28 | 0.97 |
| Spray bottle | 0.20 | 0.97 |
| Bar stool | 0.11 | 0.94 |

`photo_fit` (fits the parts' sizes and places to the photo) also came after the runs. Neither has been measured with
builders yet, so whether a builder now ends up closer to the object is open.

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

## 0.5.0: surfaces and parts

The 0.3.0 reviews marked down flat, uniform surfaces and plain parts more than anything else. 0.5.0 adds
`material_preset` (finished materials in one call) and `create_wheel`, makes `cut_details` refuse cuts that would wreck
a part, and fixes a 0.4.0 fault that dropped thin separate parts from reference outlines. All seven strong builds were
rewritten to use them (`benchmark/builds_v5.py`), still with typed tools only.

### Blind review, strong builds, 0.3.0 against 0.5.0 (pooled, one reviewer per picture)

The seven 0.3.0 pictures and the seven 0.5.0 pictures were shuffled into 14 unnamed packets and graded with the same
unchanged instructions (`benchmark/REVIEW_PROMPT.md`).

| Brief | 0.3.0 | 0.5.0 | Change |
|---|---|---|---|
| Radio | 7.00 | 7.83 | +0.83 |
| Toad | 6.67 | 5.83 | -0.83 |
| Character | 5.67 | 7.00 | +1.33 |
| Car | 4.50 | 5.67 | +1.17 |
| Bookcase | 5.50 | 6.83 | +1.33 |
| Truck | 5.33 | 6.17 | +0.83 |
| Barrel | 6.00 | 7.33 | +1.33 |
| Mean | 5.81 | 6.67 | +0.86 |

Read this plainly:
- Six of seven went up and the mean rose by 0.86. On this scale 7 is "a competent professional asset"; three of the
  seven reach it. None is near 9.
- The toad got worse. Its new build has stepped shading on the legs and a muddy mouth line, and the reviewer said so.
- Earlier rounds showed unchanged pictures moving by up to 0.83 between reviews, so single-brief changes of that size
  (radio, truck, toad) are within reviewer noise. The character, car, bookcase and barrel gains are larger than that.
- The same 0.3.0 pictures averaged 5.95 in the last review and 5.81 in this one.

Automatic checks for the 0.5.0 builds: rubric 96.3 to 99.8; every measurable requirement met except the radio's badge
text, which has one open edge. The truck matches its three reference pictures at 0.98 overlap.

The scorer changed in one way: it now reads the main colour of a procedural material (it used to see no colour at
all on them, so a walnut bookcase failed "warm brown wood"). Blind grades do not depend on it.

What the reviewers still see: the car is boxy with flat glass; the truck's cab and box are plain slabs; limb joints on
the character are visible capsules; wood grain repeats on large panels; the toad needs a cleaner sculpt.

### Head-to-head: ModelForge against plain Python in Blender (0.5.0)

The usual Blender MCP lets the AI write free Python that runs in Blender and look at a screenshot. To compare the two
ways of working, each of the seven briefs was built twice by **Claude Haiku 5.5**: once through ModelForge's tools
(`benchmark/AGENT_PROMPT.md`, `mf.py`) and once by writing Python scripts with a screenshot and a scene listing
(`benchmark/PLAIN_PROMPT.md`, `plain.py`). Same brief, same limit of 70 commands, one run each. `plain.py` is a small
stand-in written for this test; it is not the Blender MCP add-on itself. The 14 pictures, plus the seven built by
**Claude Fable 5.2** with ModelForge above, were shuffled into 21 unnamed packets and graded by **Claude Sonnet 5.5**
with the unchanged instructions.

| Brief | Plain Python (Haiku 5.5) | ModelForge (Haiku 5.5) | ModelForge (Fable 5.2) |
|---|---|---|---|
| Radio | 5.50 | 4.67 | 8.33 |
| Toad | 3.17 | 2.67 | 6.33 |
| Character | 4.17 | 4.17 | 6.83 |
| Car | 4.00 | 5.00 | 6.83 |
| Bookcase | 3.17 | 4.67 | 7.83 |
| Truck | 3.83 | 3.50 | 6.83 |
| Barrel | 5.67 | 6.67 | 7.67 |
| Mean | 4.22 | 4.48 | 7.24 |
| Requirements met | 53 of 69 | 51 of 69 | 66 of 69 |
| Commands, failed | 51, 3 | 435, 8 | 1473, 0 |

Read this plainly:
- With a small model the two ways scored about the same. ModelForge is ahead by 0.26 on the mean, behind on
  requirements met by two, and wins three briefs, loses three and ties one. Unchanged pictures have moved by 0.83
  between reviews, so this is not a demonstrated advantage.
- The plain-Python agents stopped after 4 to 11 commands; the ModelForge agents used 32 to 153. The limit was the same
  but the effort was not, and nothing here shows what either would do with more.
- The Fable 5.2 column has no plain-Python counterpart, so it says nothing about ModelForge against plain Python. It
  shows what a stronger model, taking far more steps, got out of the same tools. Those builds were written by the
  model that also wrote the tools, over several tries.
- The same seven Fable pictures scored 6.67 in the review above and 7.24 here: the reviewer's scale moves with what
  else is in the pool.

### 0.7.0: does a small model do better with kits? (re-benchmark)

0.7.0 added subject kits, parts that mount on surfaces, `critique` and per-subject recipes, aimed at the gap above
between Haiku (4.48) and Fable (7.24). To measure it, **Claude Haiku 5.5** built each of the seven briefs again with
0.7.0 through the unchanged builder instructions (`benchmark/AGENT_PROMPT.md`, `mf.py`, 70 commands), plus three new
held-out briefs written after the kits (`08_toaster`, `09_fox`, `10_desk_lamp`). There is no fox or lamp kit, and the
toaster has no kit of its own. The held-out briefs were also built by Haiku with 0.6.0 (the code before the kits) as a
baseline. All 34 pictures (the 21 from the head-to-head above, the ten 0.7.0 builds and the three 0.6.0 builds) were
shuffled into one blind pool and graded by five **Claude Sonnet 5.5** reviewers with the unchanged `REVIEW_PROMPT.md`.
Packet map: `benchmark/runs/_pool_map_v7.json`; the reviews of the older runs from this round are the
`review_v7pool.json` files next to them.

| Brief | Plain Python (Haiku) | ModelForge 0.5 (Haiku) | ModelForge 0.7 (Haiku) | ModelForge 0.5 (Fable 5.2) |
|---|---|---|---|---|
| Radio | 4.83 | 5.83 | 6.83 | 7.83 |
| Toad | 3.67 | 3.17 | 6.83 | 6.67 |
| Character | 4.67 | 4.00 | 5.67 | 7.17 |
| Car | 3.83 | 4.33 | 6.83 | 6.00 |
| Bookcase | 4.00 | 4.50 | 7.00 | 6.67 |
| Truck | 4.00 | 4.50 | 4.17 | 7.00 |
| Barrel | 5.33 | 5.33 | 6.50 | 7.83 |
| Mean | 4.33 | 4.52 | **6.26** | 7.02 |
| Requirements met | 53 of 69 | 52 of 69 | 63 of 69 | 65 of 69 |

| Held-out brief | ModelForge 0.6 (Haiku) | ModelForge 0.7 (Haiku) |
|---|---|---|
| Toaster | 4.67 | 5.67 |
| Fox | 5.50 | 4.50 |
| Desk lamp | 4.00 | 7.00 |
| Mean | 4.72 | 5.72 |

Read this plainly:
- On the seven briefs, Haiku went from 4.52 to 6.26 (+1.74, 1.38 times) and from 52 to 63 requirements met. In this
  pool the gap between Haiku and Fable shrank from 2.50 to 0.76. Haiku with 0.7 scored above that Fable column on the
  toad, the car and the bookcase. It is not a tenfold improvement and should not be described as one.
- Each cell is one build and one review. Unchanged pictures have moved by up to 0.83 between reviews, so differences on
  a single brief mean little; the mean over seven briefs means more.
- The biggest gains are where a kit fits the subject (toad, car, bookcase, radio). The truck from reference pictures
  has no kit and did not improve.
- On the held-out briefs the mean rose by 1.0, but not evenly. The lamp gained 3.0, partly because the 0.6.0 lamp had
  no beauty shot (lighting graded 1). The toaster gained 1.0. The fox lost 1.0: Haiku found the four-legged creature
  kit too dog-like, rebuilt it from blobs, and its procedural fur showed rings. With three single runs this shows
  that the gains carry over to subjects without a kit only partly, if at all.
- The Fable column is the 0.5.0 build set (`benchmark/runs/r5`), not rebuilt with 0.7.0.
- Process: four earlier 0.7.0 builds (radio, toad, character, car) were pilots. The builders' reports showed four flaws:
  - the character's triangle budget did not count face and hair;
  - the car's size order was easy to get backwards;
  - grilles were open meshes;
  - face and hair followed the head as parented parts rather than skinned meshes, so binding them again sent them to
    the feet.

  These were fixed, regression tests added, the pilots discarded, and every brief built again on the final code. The
  pilots are not in the table.
- The 0.7.0 lamp builder wrote a small Python script (`benchmark/runs/v7/mf/10_desk_lamp/gen.py`) that computed the
  springs' helix points into a calls file. It does not talk to Blender: every change to the scene still went through
  typed tools. It used 71 commands against the limit of 70.

### 0.7.1: four-legged species (fox and cat re-benchmark)

0.7.1 replaced the generic four-legged creature with species presets (fox, wolf, dog, cat, bear), each with its own
ears, tail, snout, eyes and coat markings, after the 0.7.0 fox lost a point. **Claude Haiku 5.5** built the fox and a
new cat brief (`11_cat`, written for this round) with the unchanged builder instructions. Two **Claude Sonnet 5.5**
reviewers graded each blind pool with the unchanged `REVIEW_PROMPT.md`, one review per picture. Each run's grades
from these pools are the `review_v71pool.json` and `review_v72pool.json` files next to it. Both pools also held
all ten 0.7.0 builds and a 0.7.0 cat built from a checkout of the 0.7.0 code.

- **Pool 1** (`_pool_map_v71.json`): the first species kit, `v71` and `v71b` (two fox builds).
- **Pool 2** (`_pool_map_v72.json`): rebuilt after the first reviews, `v72`. The first reviews called the legs stilts,
  the body a tube, the tail lumpy and the eyes tiny, and the skin showed a grid of straight lines from the voxel fuse.

Between the pools the legs got shorter and sturdier, the torso more compact, the eyes sized per species and the tail
tufts softer. The grid was fixed (the next paragraph explains how).

The grid came from the parts, not the renderer. Spheres and capsules were built with a fixed 24 or 32 segments, so a
large part such as the torso had facets wider than the voxels. The facets survived the voxel fuse as long straight
lines and rings. A rotated remesh and smoothing did not remove them. Building each part with segments sized to the
voxel did. This also changes `blob_blockout`, the toad and the character.

| Brief | 0.7.0 | 0.7.1 first kit | 0.7.1 final |
|---|---|---|---|
| Fox, pool 1 | 4.50 | 4.67, 4.67 | not built yet |
| Fox, pool 2 | 4.33 | 5.50, 6.00 | **6.83** (8 of 8 met) |
| Cat, pool 1 | 4.33 | 4.17 | not built yet |
| Cat, pool 2 | 4.67 | 5.00 | 5.17 (6 of 8 met) |

What the numbers show:
- **Each cell is one build and one review, and the reviewers are noisy.** The same v71 fox pictures scored 4.67 in
  pool 1 and 5.50 and 6.00 in pool 2. Unchanged 0.7.0 pictures moved by up to 1.33: the toaster went from 5.83 to 4.67
  and the car from 5.17 to 6.00. So only a difference well above about 1.3 means much.
- **Fox:** in pool 2 the final kit scored 2.50 above the 0.7.0 fox. That is above the noise, but it is one build. The
  kit was tuned while looking at the fox, so this brief is no longer held out.
- **Cat:** 4.67 to 5.17 is within the noise, so the cat shows no measured gain. Reviewers still marked down the
  drooping head with its low, bulbous muzzle, the thin straight legs and stripes that smear along the back.
- The radio, toad, character, car, bookcase, truck, barrel, toaster and lamp were not rebuilt. Their pool-2 grades
  (7.0, 6.83, 4.83, 6.0, 7.0, 3.67, 6.5, 4.67, 6.5) are re-reviews of the 0.7.0 pictures.

### 0.8.0: staged building (truck, toaster and lamp re-benchmark)

0.8.0 added `build_stage` (plan, blockout, forms, details, surface, finish, each with a measured gate and a picture),
checks Blender has no button for, and guides drawn from 16 Blender tutorials. **Claude Haiku 5.5** built the truck,
toaster and desk lamp three times with the unchanged builder instructions and tools from the 0.8.0 branch:

- `v8`: the first 0.8.0 tools.
- `v8b`: after the `start` guide, hints and a reminder were changed to point at `build_stage`.
- `v8s`: the brief also said "Build in stages with the build_stage tool".

Two **Claude Sonnet 5.5** reviewers graded one blind pool (`_pool_map_v8.json`, 12 packets: these nine builds and the
three 0.7.0 builds of the same briefs, shuffled, the second reviewer in reverse order) with the unchanged
`REVIEW_PROMPT.md`. Each cell is the mean of the two reviewers' six grades. Each run folder holds them as
`review_v8pool_a.json` and `review_v8pool_b.json`.

| Brief | 0.7.0 | 0.8.0 `v8` | 0.8.0 `v8b` | 0.8.0 `v8s` (told to stage) |
|---|---|---|---|---|
| Truck | 3.75 | 5.17 | 3.42 | 4.58 |
| Toaster | 6.00 | 5.58 | 6.08 | **6.92** |
| Desk lamp | 6.92 | 4.92 | 6.50 | 4.75 |
| Mean | 5.56 | 5.22 | 5.33 | 5.42 |

What the numbers show:
- **No measured gain.** Every 0.8.0 mean is within 0.35 of 0.7.0, well inside the noise seen in earlier pools (up to
  1.33 for the same picture).
- **The small model did not stage on its own.** In `v8` and `v8b` Haiku read the guide but called `build_stage` in
  0 of 6 builds. Told to in `v8s`, it went through every gate in all three (11 to 18 `build_stage` calls each), and
  the truck matched the reference closely (silhouette IoU 0.98 side, 0.99 top). Staging cost calls: the lamp took 114
  commands against 71 to 78 without it.
- **What reviewers marked down is not what the gates check.** The truck lost points for a pole sticking up from the
  cab and wheels hidden under the body. The `v8` and `v8s` lamps lost points for a beauty shot where the lamp is small
  in a flat dark frame (lighting 3 to 4) and a spring made of rings. The toasters lost points for the lever and dark
  chrome. Framing, reflections and the read of a part are what 0.9.0's audits (`render_audit`, `material_audit`) aim at.

### 0.9.0: audits that run without being asked (truck, toaster and lamp re-benchmark)

0.9.0 added artist audits (`topology_report`, `material_audit`, `bevel_audit`, `render_audit`, `detail_hierarchy`,
`proportion_check`) and runs them inside `build_stage` gates and `finalize_asset`, after 0.8.0 showed the small model
skips optional checks. **Claude Haiku 5.5** built the truck, toaster and lamp once each with the unchanged builder
instructions (`v9`, no instruction to stage). Two **Claude Sonnet 5.5** reviewers graded one blind pool
(`_pool_map_v9.json`, 9 packets: these builds, the 0.7.0 builds and the staged 0.8.0 builds of the same briefs) with
the unchanged `REVIEW_PROMPT.md`. Each run folder holds the reviews as `review_v9pool_a.json` and `review_v9pool_b.json`.

| Brief | 0.7.0 | 0.8.0 `v8s` (told to stage) | 0.9.0 `v9` |
|---|---|---|---|
| Truck | 4.00 | 4.83 | 4.67 |
| Toaster | 5.75 | 6.17 | 5.58 |
| Desk lamp | 6.92 | 5.08 | 5.92 |
| Mean | 5.56 | 5.36 | 5.39 |

What the numbers show:
- **No measured gain.** The three means are within 0.2 of each other, well inside the noise. (The same 0.7.0 and
  0.8.0 pictures moved by up to 0.5 between this pool and the 0.8.0 pool.)
- **The audits were used.** Each builder called `finalize_asset` two to four times and fixed what it reported before
  finishing; the lamp's beauty shot now fills the frame, where the staged 0.8.0 lamp lost points for a small subject.
  Builds took 44 to 55 commands.
- **What reviewers still mark down is the read of a part:** the truck's exhaust stack as a thin pole, the toaster's
  lever as a flat slab, the lamp's tiny hinge discs. No audit measures whether a part looks like what it is.
- The terrain, rock, tree, building, cable and wear generators are not covered by any benchmark brief yet.

### 0.10.0: realism (eight realistic briefs, 0.9.0 against 0.10.0)

**How.** A new blind review asks one question: how close is this to a photograph? A lookdev reviewer
(`benchmark/REALISM_PROMPT.md`) grades shape, surface, lighting and photorealism from 1 (toy or blockout) through 5 to 6
(game asset) and 7 to 8 (film) to 10 (indistinguishable from a photo). Eight briefs were rewritten to ask for realism
(`benchmark/briefs_real/`): radio, character, car, bookcase, toaster, fox, desk lamp, cat. The four that said
"stylized" (character, car, fox, cat) now ask for the real thing; the character drops its 3,000-triangle limit.
Claude Haiku built each brief twice from the same prompt: once on 0.9.0 (a clean worktree at that commit) and once on
0.10.0. Every result was then re-shot with the same `studio_shot` photo look, so the lighting is identical and only the
models differ. Four Sonnet reviewers each saw all eight briefs once, with the versions alternating across reviewers.
(Shown two versions of one model side by side, reviewers gave them identical grades, so a reviewer never sees both.)
Each packet therefore has two reviews.

| Brief | Photoreal 0.9.0 | Photoreal 0.10.0 | Mean of four grades 0.9.0 | 0.10.0 |
|---|---|---|---|---|
| radio | 4.0 | 4.5 | 4.50 | 4.88 |
| character | 2.0 | 2.0 | 2.75 | 2.75 |
| car | 3.0 | 3.0 | 3.38 | 3.88 |
| bookcase | 5.0 | 5.0 | 5.38 | 5.62 |
| toaster | 4.0 | 5.0 | 4.62 | 5.25 |
| fox | 3.0 | 3.5 | 3.50 | 4.00 |
| desk lamp | 4.0 | 4.0 | 4.50 | 4.38 |
| cat | 3.0 | 3.0 | 3.12 | 3.50 |
| **mean** | **3.50** | **3.75** | **3.97** | **4.28** |

**Reading it honestly.** A real but modest step: seven of eight briefs level or better, the lamp 0.12 lower. With two
reviews per packet, a single brief moves by up to a point on reviewer disagreement alone, so only the mean is worth
quoting. The scale also shows how far there is to go. Nothing here reaches "film" (7): the best are the bookcase and
toaster at 5, the level of a good game asset.

**Lighting alone does not do it.** Before the model changes, the old 0.7 builds were re-shot with the new photo look and
reviewed blind against their original renders (pool `rl0x`, four reviewers, eleven briefs): photoreal 3.91 before, 4.00
after, within noise. Only the toaster's chrome clearly gained (4.5 to 6.0). The gains above therefore come from the
models and materials, not the camera.

**What reviewers still name**, by how often:
- The character still reads as a mannequin: tube limbs, a stiff torso, no musculature. The new head, eyes, lips and
  hair do not show at full-body framing. This is the weakest subject by far.
- Chrome and glass reflect a featureless grey studio, so they read as CG.
- The car body is soft and inflated, with no crisp feature lines. The shut lines help, but the loft is too round.
- Paint is clean and uniform: no orange peel, micro texture or wear (the imperfections are subtle at this size).
- Fur reads better than paint but still "painted with a fuzzy fringe" at thumbnail size. Up close it reads as fur.

**Found on the way.** With about ten Blenders rendering Cycles on one 8 GB card, the photo look's renders ran for
15 minutes and more: graphics memory was full, and two builds failed and were rebuilt. With the card free, a photo
`studio_shot` takes 13 s, `render_final` 9 s and `finalize_asset` 5 s. The photo look now caps sampling at 75 seconds,
so a busy card slows the picture down but cannot stall the call.

### After 0.10.0: anatomy, reflection cards and car feature lines (measured flat)

**What changed.** The three gaps reviewers named most were targeted. (1) A realistic `create_character` body is now
built from anatomy: ribcage, shoulder girdle, deltoids, chest, arm and leg muscle masses, a relaxed 12-degree elbow,
hands with fingers and thumb, a shirt that hangs from the chest and straight trouser legs. The parts are joined by a
new smooth signed-distance union (`sdf_fuse`, surface nets with a polynomial smooth-minimum) instead of a hard voxel
union, so they meet like flesh rather than as welded tubes. (2) `studio_shot`'s photo look adds seven stage cards that
only reflections see: strip softboxes and black flags, so chrome and glass show crisp light and dark bands
(`reflection_cards`, on by default). (3) `create_vehicle` samples its sections by arc length at 128 points (was 48), sets
the glass inboard of a shoulder line, tucks the sides under to the sill and sharpens the body crease.

**How it was measured.** Exactly as for 0.10.0: Haiku built the same eight realistic briefs from the same prompt on the
new code (`rl2`), every result was re-shot with the same photo look, and four Sonnet reviewers judged `rl1` (0.10.0)
against `rl2` blind, versions alternating (pool `rx2`, two reviews per packet).

| Brief | Photoreal 0.10.0 | Photoreal new | Mean of four grades 0.10.0 | new |
|---|---|---|---|---|
| radio | 5.0 | 5.0 | 5.12 | 5.25 |
| character | 2.5 | 3.0 | 2.88 | 3.12 |
| car | 4.0 | 3.5 | 4.12 | 3.88 |
| bookcase | 5.0 | 5.0 | 5.25 | 5.25 |
| toaster | 5.0 | 5.0 | 5.12 | 5.50 |
| fox | 3.5 | 4.0 | 4.00 | 4.25 |
| desk lamp | 4.0 | 3.5 | 4.25 | 3.88 |
| cat | 3.0 | 3.0 | 3.38 | 3.12 |
| **mean** | **4.00** | **4.00** | **4.27** | **4.28** |

**Reading it honestly: no measurable gain.** The means are level. The cat, lamp and bookcase use code this round did
not touch, yet two of them moved by a quarter to four tenths of a point, so that is the noise; the character (+0.25)
and toaster (+0.38) gains sit inside it, and the car's −0.25 does too. Note also that the same 0.10.0 builds scored
higher here (4.00 photoreal) than in the 0.10.0 review (3.75): reviewers differ by pool, so only same-pool comparisons
mean anything.

**Why it did not show**, from the reviews and the pictures:
- The character's body changed, but reviewers judge a full-body shot where the head is a few dozen pixels: they still
  name "a blocky head" and "a faceted hair cap". This builder deleted the strand hair (it tried to skin the strands to
  the rig, failed, and removed them; no check asked it to), so the person was graded with only the solid cap.
- The car's shoulder line and inboard glass are real (half-width 0.875 m at the belt, 0.80 m at the glass base) but
  do not read at photo size. Reviewers still say "blobby, no crisp shut lines": the soft overall loft and the flat
  front fascia dominate.
- Chrome now shows dark flag bands, and one reviewer gave the toaster's lighting a 6, but the other still called the
  reflections "a soft grey studio".

The work stays in because it is no worse and is better up close (the walk cycle, the reflections, the hems), but it is
not claimed as a realism gain.

## 0.14.0: bodies

No builder benchmark was rerun for this release. What was measured: each kit built with its defaults, rigged and
walking, then judged by the new checks (the tools' own scores, not an outside review). Findings are counted as
medium/low.

**Before the kit fixes**, the new checks found real faults in the kits:
- the realistic person was 8.3 heads tall with the crotch at 43% of the height (short legs) and hands 9.5% of it;
- `walk_cycle` left the feet off the ground for most of each step: each foot carried weight about 38% of the cycle, and
  the loop popped 216 mm where it restarted;
- the bear stood on its toes like a dog, its hind feet touching only at the toes, and its belly 14% of its shoulder
  height off the ground;
- every animal defaulted to the same 0.4 m body, so a bear was the size of a cat;
- the animal walk keyed 32 frames but looped on 31, so the feet jumped 16-83 mm at every repeat, and at a trot the legs
  could not reach the stride, so the dog's trot read as four irregular beats;
- `rig_check` judged an animated rig mid-step and reported 8 joints outside the fox;
- the animal rig's floor root bone took skin weights.

**After:**

| Kit | Anatomy check | pose_test | Weakest pose | gait_check | craft_review |
|---|---|---|---|---|---|
| Person (realistic) | figure_check 100 (7.1 heads, crotch 47%, knee 30%, hand 11%) | 82, 0 medium / 6 low | arm raise (3% of faces pinch, 79% volume kept) | 100, biped walk, feet down 54% of the cycle, body bob 4.7 cm | 93 |
| Fox (walk) | species_check 100 | 85, 0/5 | hind leg lift | 100, lateral walk, 4 beats | 94 |
| Wolf (walk) | 100 | 88, 0/4 | hind leg lift | 100, lateral walk | 94 |
| Dog (trot) | 100 | 85, 0/5 | hind leg lift | 100, trot, 2 beats | 92 |
| Cat (walk) | 100 | 94, 0/2 | hind leg lift | 100, lateral walk | 93 |
| Bear (walk) | 100 (flat soles, belly 32% of shoulder height) | 88, 0/4 | head turn | 100, lateral walk | 94 |

What is still weak, honestly:
- `pose_test` still finds low-level faults in every kit: edges stretching 3-7 times at the hip, shoulder and neck in
  the extreme poses, some skin through skin inside a full crouch or leg lift, and a pinch in the person's armpit at a
  full arm raise. The kits have no twist bones; the forearm twist test keeps its ring in these bodies, but a thinner
  limb would need them.
- The person's walk is forward kinematics with the hips planted by height: the planted foot is grounded, but it still
  drifts at an uneven speed under the body, which shows if root motion is added.
- The animal gait is an in-place loop. The trot's stride is shorter than a real dog's because the kit's legs are
  nearly straight at rest; the walk crouches the body a little (up to 11% of the leg) to reach its stride.
- The creature skin without fur still shows the seams between its blended shapes in clay renders.
- Belly clearance, trunk length and the species ranges are approximate checks. The trunk is read from a slice through
  the lower chest, which a very bushy tail or a very wide pose can confuse.

**What the checks get right in the tests:**
- a dog judged as a bear (toes only, no sole down);
- a front foot lifted 6% of the shoulder height;
- a chibi judged as a realistic adult;
- a trot labelled as a walk;
- a misspelt and side-flipped ARKit shape;
- an empty shape;
- a rig with its root at the hips and only 3 bones;
- a pose test that leaves the rig exactly as it found it.

## 0.17.0: Blender mastery

No builder benchmark was rerun for this release. What was measured: the 18 new tools run on what the existing kits
make (the person kit with a walk, the fox kit, a sedan, a three-floor building, a bookcase with LODs and box
collision, a VR avatar, a new wall kit, a toon-shaded person with an orbit camera), judged by the tools' own scores,
not an outside review.

**Before the fixes**, running the checks on the kits and in the tests found these faults:
- `joint_check` counted 65-146 "loops" at each joint of the person kit and 810 poles at a shoulder: its skin is
  remeshed (21% quads), so there are no loops to count. It now says so once and reads the weights alone;
- `roundtrip_check` reported the person kit 2.05 times bigger after a glb round trip: the glTF importer adds a
  2 m bone-shape mesh, and it was counted. Only the meshes that were exported are measured now;
- the round trip left the imported actions behind (another check then found clips for bones that do not exist) and
  blamed Blender's .001 renaming of reimported clips on the export; both are fixed;
- the hinge limit did nothing on a door with no parent (Blender's Limit Rotation in local space does not clamp an
  unparented object), so a door opened to 170 degrees; it now uses world space when there is no parent;
- gears read their driver's rotation in a space that returned 0 and never turned; they now read the raw rotation;
- Child Of was reported as missing its inverse on every new constraint, though Blender sets it on the next update;
- two rigid cubes pushed 30 cm into each other were not seen as overlapping: only their corners were tested, and
  none sat more than 2 mm inside the other cube. Face centres are tested too now;
- a Python driver was reported only as "invalid" instead of saying it needs Python;
- the mobile material count (12 on the person kit, 8 allowed) was marked high; it is a guideline beside draw calls
  and memory and is now medium.

**After:**

| Subject | Tool | Result |
|---|---|---|
| Person kit with a walk | `rig_logic_check`, `action_check`, `modifier_audit` | 100, 97 (24 fps for a game), 100 |
| Person kit | `joint_check` | 97: one note that the skin is remeshed; weights hand over at every joint |
| Person kit | `roundtrip_check` glb and fbx | 100 and 100; size ratio 1.000 |
| Person kit on mobile | `scene_budget` | 90: 12 materials against 8 |
| Sedan | `modifier_audit`, `render_plan`, `roundtrip_check` | 97 (Weighted Normal at 100 on the glass), 100, 100 |
| Bookcase with LODs and box collision | `lod_check` | 90: the box sticks out 8.6 cm past the crown moulding |
| New wall kit (interior) | `kit_check`, `roundtrip_check` fbx | 100, 100 |
| Fox kit with a walk | `rig_logic_check`, `simulation_check` | 100, 100 |
| Toon person with an orbit camera | `render_plan` | 100 |

What is still weak, honestly:
- `joint_check` finds loops as rings of edges around the limb; on a mesh with spiralling or broken loops it undercounts.
- `fit_check` measures the current pose only; it does not pose the rig itself.
- `render_plan`'s estimate scales one small frame: scene sync and shader compile do not scale with pixels, so the
  first frame and very short renders are off.
- `level_check` samples floors on a grid with rays; it is a blockout check, not a navigation mesh.
- `toon_setup` replaces materials with emission-based ones: they do not take Cycles light.
- `create_wall_kit` makes plain pieces for blocking out, with no trim, baseboards or detail.

**What the checks get right in the tests:**
- missing images, actions about to be lost, a 25% resolution and Simplify are found; a clean file passes;
- Python drivers and a compositor with no Render Layers are found;
- wasteful Cycles settings and a level-6 subdivision are found; sensible settings pass; the estimate restores the
  resolution;
- 90 draw calls break a mobile budget and not a PC one;
- a glb round trip matches and leaves no data behind; shape keys lost to applied modifiers are found;
- a doubled mirror, a coplanar visible cutter and a curve deform with two loops are found; a clean stack passes;
- a 15 mm bake gap is measured; a high mesh in the wrong place finds nothing;
- an LOD that saves nothing, an LOD off origin and collision that sticks out are found;
- overlapping bodies and Mesh shapes are found; a crate resting on the ground is not an overlap; cloth with no
  collider and long edges is found;
- IK chain 0, Child Of with a cleared inverse, a limit above the IK, a Python driver and a dependency cycle are found;
  a plain rig passes;
- clips for deleted bones, keys between frames, quaternion flips and NLA cuts with no blend are found;
- a well-looped limb passes, a bare one does not, and a triangulated one is read by its weights;
- a shirt inside the body and a poncho floating off it are found; a fitted tee passes;
- a wheel rolls without skating, a hinge stops at its limit and gears turn at the ratio;
- a built kit passes its own check; off-grid, centred and mixed pieces fail;
- a narrow, low corridor is found; an open room with a spawn passes;
- toon materials, the outline and the scene; an orbit camera with handheld drift and rack focus.

## 0.16.0: animation

No builder benchmark was rerun for this release. What was measured: the new tools run on the person and fox kits and
on a VR avatar, judged by `animation_check`, `skeleton_check` and `vr_check` (the tools' own scores, not an outside
review), and contact sheets of every motion looked at.

**Before the fixes**, running the tools on the kits found these faults:
- `walk_cycle` moved the legs and arms and bobbed the hips, but the pelvis never turned and the chest, neck and head
  rode the hips as one piece: `animation_check` called it stiff with no overlap. The walk now turns and tilts the pelvis,
  the chest counters it and the head steadies: torso rotation 10 degrees, upper body moving 9.3 degrees on its own,
  score 100;
- the check itself counted the key that closes a cycle as a played frame and reported a 79 mm gap on a clean walk; it
  now reads the loop's period;
- the heavy attack twisted the chest the wrong way, so the punch went out sideways (seen on the contact sheet); the
  fist now travels forward;
- the hit reaction started with the head already thrown back (bones keyed only later held that pose from frame 1) and
  whipped 54 degrees in all; every reacting bone now starts at rest and the head whips 8-12 degrees;
- the heavy follow-through overshot and came back inside three frames, a 52 mm spike at frame 16; it is now spread
  over more frames and the clip has no pops;
- springs on the fox's tail jumped 41 mm at the loop seam at 60 fps because three passes were not enough to settle; the
  simulation now runs until the springs repeat (4 passes at 24 fps, 9 at 60);
- the first VR avatar tipped 90 degrees (a rotated root applied before parenting) and its head floated 9 cm above the
  torso.

**After:**

| Subject | Tool | Result |
|---|---|---|
| Person kit, walk | `animation_check` | 100; arms against legs -0.91; feet within 1.4 mm of the floor; no pops |
| Person kit, 6 s idle | `idle_animate`, `animation_check` | 100; no dead hold; seam 2.2 mm |
| Person kit, heavy attack at 24 fps | `combat_animate` | 8 startup, 3 active, 2 hitstop, 11 recovery; markers on the impact and window frames; no pops |
| Person kit, hit reaction | `combat_animate` | full weight on the frame after impact; 100 |
| Fox kit, walk with springs | `secondary_motion` | 100; tail swings up to 38 degrees, ears 34 |
| Person and fox skeletons | `skeleton_check` | person 91 (no twist bones, arms bound 78 degrees below horizontal); fox 88 (root 3 cm off the origin) |
| VR avatar with demo | `vr_check` | 97 at 24 fps (the only finding: preview under 72 fps); body tilt 0; hand error 0 |

What is still weak, honestly:
- `combat_animate` and `idle_animate` make starting points by turning bones about world axes: no fingers, weapon
  grips or footwork, and the feet do not step. An animator's pass is still needed for character.
- `animation_check` judges motion from bone positions; it does not read tangent handles, and it measures overlap as the
  upper body moving on its own, not the exact lag.
- `secondary_motion` springs have no collision: a tail can pass through a leg.
- `create_vr_avatar` is for blocking out and preview: its behaviour is built from Blender constraints, and the real
  solver, input and networking live in the engine.
- `skeleton_check` reports missing twist bones; no kit adds them yet.

**What the checks get right in the tests:**
- a clean walk passes;
- a one-frame pop, a loop that does not close, a dead hold, linear keys and an Euler flip are each found;
- a walk with no torso motion is called stiff with no overlap;
- four legs are not treated as arms;
- clip memory matches the formula;
- names with spaces, locomotion with no foot events and attacks with no hit window are found;
- tail springs swing and close their loop at any frame rate;
- an 8 s idle passes with irregular blinks;
- fighting frame data (4 / 3 / 7 at 60 fps) and its markers;
- a heavy attack takes longer and the fist goes forward;
- a hit reaction is at full weight on the next frame;
- the chest turns against the pelvis;
- a bad skeleton's roots, scale, unpaired bones and spaces are found;
- the VR body follows yaw only, the hand stops at the arm's reach and the arm stretches to it;
- a tilted body and a wrong eye height are found.

## 0.15.0: texturing

No builder benchmark was rerun for this release. What was measured: the new tools run on the kits (crate, barrel,
person) and on a pistol blocked out from boxes with the new finishes, then judged by `texture_review` and
`weapon_check` (the tools' own scores, not an outside review), and the renders looked at.

**Before the fixes**, running the tools on real kits found these faults:
- painting a mark on a `material_preset` material flattened its look to one colour: the pistol grip's roughness map
  varied by 0.00 afterwards and the wood grain of the crate was gone. The first mark now bakes the procedural colour,
  roughness, metallic and bump into the new maps;
- `grime_paint kind=hand_wear` wore 41% of the painted area of a blued slide through to bare steel (a box has no
  concave faces, so every face counted as an edge). It now measures the distance to sharp convex edges: 2.7%, along
  the edges near the hand;
- the finish presets put bare-steel patches in the middle of flat faces, which read as camouflage; they are now an
  even film and the wear is painted where it belongs;
- mud was a grey speckle over the lower half; it is now brown, solid below a ragged line with flecks above it;
- a blood pool's soft edge was 30% of its radius (7.5 cm on a 25 cm pool on stone); edges are now capped at
  millimetres per surface (0.4 mm on metal, 3 mm on stone, 8 mm wicking on cloth);
- on a figure with skin and clothes, blood on the shirt went into the skin's maps, and the shirt's new set overwrote
  the skin's colour map (the skin rendered black). Marks now go to the material under them and `pbr_create` keeps one
  set per material.

**After:**

| Subject | What was painted | Result |
|---|---|---|
| Pistol (boxes, `blued_steel` slide and barrel, `polymer` frame and grip) | hand wear on the slide, carbon at the muzzle, spatter on the grip | `weapon_check` 97 (one low finding: 243 mm long, just over the real 170-230 mm); `texture_review` 5/5/5/5/5, delivery 4 (separate grey maps to pack) |
| Crate kit | dust, grime, mud | `texture_review` all 5; low findings: 312 px/m at 1024 (under the 512 a third-person camera needs), grey maps to pack |
| Barrel kit | dust, grime, mud | scale 4: 203 px/m at 1024 on a 0.8 m barrel |
| Person kit | an 8 mm deep cut on the forearm, a 3-day bruise on the cheek, a drop on the shirt | cut reaches epidermis, dermis and fat, bleeds a 33 mm run; bruise reads dark blue-violet; the shirt stain lands on the shirt |

What is still weak, honestly:
- Marks are as sharp as the map: one 2048 map over a whole body is about a millimetre per texel, so a blood run a few
  millimetres wide shows stair steps up close. Use a separate, denser set for a hero area.
- A mark lands on one material: a stain that crosses from skin onto a shirt is painted on the material under its
  first point only.
- Painting works in the UV layout, so mirrored or overlapping UVs receive the mark on both halves.
- The first mark on a procedural material bakes it with Cycles: a call took 3-7 s at 1024 here and about 20 s at
  2048 on a full figure.
- Spatter drops are the real 1-3 mm, so they hardly show from two metres; `size` and `count` make them read at game
  distances.
- `texture_review` on materials with no image maps reads node values only (it says so); the scale and story passes
  need maps to measure.

**What the checks get right in the tests:**
- a pool that is red, glossy and metallic 0, and a dry one that is dark and matte;
- a drip that runs down a wall but stays put on a table top;
- spatter downrange of its source;
- cloth stains with a halo past the edge and metal stains without one;
- a deep cut that reaches fat and bleeds while a scratch does not;
- bruises by age;
- a scar with no pores;
- a charred fourth-degree burn;
- dust on top and not on the sides;
- rust that is not metal;
- heat tint that needs a source;
- hand wear through a blued finish;
- BC5 normals at 1.33 MB for 1024 px;
- an inverted green channel caught and named the first thing to fix;
- a real-size pistol against a double-size one;
- a polymer rail at metallic 1 and a real brand name;
- skin at the wrong IOR, gold that is grey, pink blood and metallic rust.
