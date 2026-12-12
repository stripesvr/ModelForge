---
name: asset-quality
description: Make a finished, presentable 3D asset in Blender with the ModelForge MCP tools, from a text request to a checked model and a lit picture. Use for any "make me a model of X" request, with or without reference images.
---

# From request to finished asset

Every claim about the model has to come from a tool result or a render you opened. Meters, Z up, front faces -Y.

## 1. Write the request down
`requirements action=set` with one item per thing the user asked for: sizes, colours, parts, style, limits.
Give a `check` wherever a number or a name can decide it (dimension, colour, triangles_max, part, rigged,
animated). A size that belongs to one part takes `object`. Items without a check are judged by eye later.

## 2. Build
- Organic: `blob_blockout` from spheres and capsules, then `sculpt_stroke` for forms, then detail, then
  `retopologize` before painting or export (a raw sculpt is far too heavy to ship).
- Hard-surface: give each part its real outline (`create_profile_mesh`, with `reference` to trace it from an image),
  `bevel_hard_edges`, then `cut_details` for windows, panels, door lines and holes. Do not stick thin boxes on a body.
- Blocky characters: `armature_bind` binds separate blocks by parts, so joints stay clean.
- Hard surface: `create_primitive` and `create_profile_mesh` at real sizes; cut openings with a boolean modifier;
  `bevel_hard_edges` on each part once its shape is final. Nothing in the real world has a perfectly sharp edge.
- Look every few steps: `render_view mode=clay` for form, `shaded` for materials.
- Give parts real names and a material each. Non-metals: base colour between 0.05 and 0.9, metallic 0.
  Metals: metallic 1, bright base colour. Nothing in between unless it is rust or dirt.
- Textures: `auto_uv` first, then paint or `pbr_create`. Baked detail must be bold enough to see at picture size.
- Characters: build in the rest pose, `armature_create`, `armature_bind`, then `walk_cycle`. Size the character
  by its mesh and bones, never by scaling the armature.

## 3. Check
`requirements action=check`. Open a render and `mark` each item that only an eye can judge, with what you saw
as evidence. Mark honestly: "partly" is a valid answer. Fix what is not met.

## 4. Finish
`finalize_asset`. It applies transforms, cleans the mesh, grounds the model and lists what still blocks it.
Repeat until `finished` is true, or tell the user exactly what is unmet.

## 5. Show it
`studio_shot` makes the picture: backdrop, three lights, framing, exposure. Open it. If the subject is small,
cut off, blown out or lost in shadow, call it again with other `azimuth_deg`, `elevation_deg` or `style`.
Then `save_blend` and `export_model`.

## Report
Say what was built, the measured sizes, which requirements are met, partly met and not met, and what looks weak.
Do not call a result good unless you looked at it.
