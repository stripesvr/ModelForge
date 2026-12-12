# Loop 3: UVs, texturing and shading

## Research
Three subagents (PBR value ranges, texel density and padding, baking). Raw: `research/raw/loop-3.json`.

Kept:
- (high) Non-metal (dielectric) albedo should stay within about 50-240 sRGB; Adobe's strict dark floor is 50 sRGB (30 tolerated) and bright albedo must not exceed 240 sRGB.  
  Source: https://www.adobe.com/learn/substance-3d-designer/web/the-pbr-guide-part-2?ntd=1
- (high) Metal base colour is reflectance: raw metal sits at roughly 70-100% reflectance, which is 180-255 sRGB; a metal's base colour is its specular tint, not a diffuse colour, so it must not be checked against the dielectric albedo band.  
  Source: https://www.adobe.com/learn/substance-3d-designer/web/the-pbr-guide-part-2?ntd=1
- (high) Metallic should be treated as binary: pure surfaces use 0 or 1, and only hybrid surfaces such as corroded or rusty metal use in-between values.  
  Source: https://dev.epicgames.com/documentation/unreal-engine/physically-based-materials-in-unreal-engine?lang=en-US
- (high) Texel density is px/m = texture pixels divided by the real-world metres covered by the UVs; a 256 px texture spanning 1 m over 2 UV units gives 512 px/m, and the same density on a 1024 texture needs half the UV units.  
  Source: https://learn.foundry.com/modo/Content/help/pages/uving/texel_density.html
- (high) Padding (dilation) fills the empty space around UV islands by extending border pixels outward so lower mip levels do not pull in wrong colours from neighbouring islands; the bake step must include this pass.  
  Source: https://experienceleague.adobe.com/en/docs/substance-3d-painter/using/technical-support/workflow-issues/export-issues/texture-dilation-or-padding
- (high) OpenGL normal maps use Y+ with the origin at the bottom-left, and DirectX normal maps use Y- with the origin at the top-left; the difference is only in the green channel, so converting requires inverting G.  
  Source: https://experienceleague.adobe.com/en/docs/substance-3d/bakers/common-questions/what-is-the-difference-between-the-opengl-and-directx-normal-format

Discarded as changing nothing: 1, 4 (already encoded in `pbr_inspect` ranges), 6 (target densities vary by
project; reported, not enforced), 8 (low confidence padding formula; a fixed size/128 rule was used instead),
10, 11 (no tool change followed).

## What changed
- New tool `auto_uv`: unwrap, pack with a margin of texture size / 128 pixels (8 px at 1024), and report overlap,
  stretch and texel density per object.
- `texture_fill` gradient (`color_b`, `gradient_axis`, `gradient_range`) used for the toad's belly.
- `material_create assign_to` takes a list.
- Benchmark rubric measures UV overlap, stretch and texel-density consistency.
- Test: `test_auto_uv_packs_without_overlap_and_reports_density`, `test_material_goes_to_several_objects_at_once`.

## Score change
PBR barrel, pooled blind review: strong 5.67 to 5.67 (no change), weak 5.00 to 4.83 (no real change).

## What did not work
- The barrel did not improve. The baked normal map carries plank gaps, but they are not visible at render size, and
  the reviewer marks "plank gaps" not met for the strong model. The bake works; the high-poly source has gaps that
  are too shallow and narrow for a 1024 map on a 0.9 m barrel. This is the clearest remaining texturing weakness.
- Flat untextured wood on the bookcase is still named as a flaw.


How this loop was measured: the six loops were researched one after another but implemented in two passes and measured together (run sets `loop-a` and `final`), because one benchmark round with blind review costs about as much as a loop's implementation. Per-loop score deltas therefore do not exist; the deltas below are for the whole pass. See DECISIONS.md.
