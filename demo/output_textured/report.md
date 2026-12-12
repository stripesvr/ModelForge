# Textured crate demo

Made by `demo/run_texture_demo.py` with 67 typed tool calls (27 different tools), no free-form Python.

| Check | Result |
|---|---|
| UV overlap | 0.000 |
| UV stretch ratio | 1.06 |
| Texel size | 3.6 mm |
| asset_check | 0 failed, 0 warnings, 7 passed, score 100 |
| Final render | 960x720, eevee, 0.5 s |
| Drop test | lowest point 1.167 m to 0.040 m, at rest: True |

Checks reported by asset_check:

- mesh_health: **pass** No non-manifold, loose, duplicate or degenerate geometry
- normals: **pass** Faces point outward
- scale_applied: **pass** Scale is applied
- material: **pass** Materials: ['Crate_Mat']
- uvs: **pass** No overlap, inside 0-1, even density (538 px/m at 1024)
- texture: **pass** Texture 'Crate_Color', 512x512, saved
- triangle_budget: **pass** 108 triangles, budget 50000

Tools used: `animation_contact_sheet`, `asset_check`, `camera_create`, `create_primitive`, `edit_bevel`, `export_model`, `frame_set`, `lighting_preset`, `material_create`, `node_edit`, `physics_add`, `render_contact_sheet`, `render_final`, `render_settings`, `save_blend`, `select_elements`, `set_origin`, `set_transform`, `shade`, `simulation_run`, `texture_bake`, `texture_create`, `texture_fill`, `texture_inspect`, `texture_paint`, `texture_save`, `uv_unwrap`
