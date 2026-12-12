---
name: texturing
description: Texture a 3D model in Blender through ModelForge - UVs, painted textures, projection from reference images, baking, and a colour score against references. Use when asked to texture, paint, colour or skin a model.
---

# Texturing with ModelForge

The same method is available to any model through the `guide` tool (topic `texturing`); this file is that
method for Claude skills. Colours are sRGB 0-1 as seen on screen. Distances are meters.

1. **Prepare.** `apply_transforms` (scale), then `uv_unwrap` (smart_project is a safe default).
   `texture_inspect` should report overlap 0, nothing out of bounds, stretch ratio under about 3.
2. **Create.** `texture_create` with `object` set: 256-1024 px for props, `pixel_art: true` for hard pixels.
3. **Base coat.** `texture_fill where=all` with `noise` 0.1-0.3 so nothing is perfectly flat.
4. **Break it up by place.** `texture_fill` with `where=normal_direction` (top faces lighter, undersides
   darker), `where=box` for regions, `color_b` for gradients.
5. **Details.** `texture_paint`: points are world positions on the surface, radius in meters. Paint large
   shapes first, small ones last; later strokes cover earlier ones.
6. **From references.** `texture_project` each calibrated reference onto the faces that look that way,
   then fill what no view covers.
7. **Depth.** `texture_bake type=ao`; for a low-poly from a sculpt, `type=normal` with `high_poly`.
8. **Surface.** Roughness and metallic through `material_create`, `material_set_texture` or `node_edit`.
9. **Look.** `render_view mode=albedo` from several views, then `lighting_preset` and `mode=shaded`.
10. **Score.** With references, `color_compare` until the score is at least 0.9. Each returned region
    carries the `texture_paint` call that fixes it. Stop when three rounds improve less than 0.005.
11. **Finish.** `texture_save`, `asset_check`, `save_blend`, `export_model`.

**PBR.** For a surface that reacts to light properly, see `guide` topic `pbr`: `pbr_generate` for tiling
materials, or `pbr_create` and then pass `roughness`, `metallic` and `height` to the same fill and paint
calls (painted metal is metallic 0; bare steel 1; height 0.5 is the surface). Check with `pbr_inspect`,
deliver with `pbr_export`.

Every paint call is checkpointed: `restore` puts the pixels back exactly. If a stroke reports
`PAINT_MISSED`, the points were off the surface or the radius was smaller than one texel; the error says
the object's bounds and the smallest useful radius.
