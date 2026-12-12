# PBR demo

Made by `demo/run_pbr_demo.py` with 104 typed tool calls (21 different tools), no free-form Python.

| Material | Checks passed | Warnings | Failures | Seam ratio |
|---|---|---|---|---|
| bricks | 6 | 0 | 0 | 0.078 |
| tiles | 6 | 0 | 0 | 0.009 |
| planks | 6 | 0 | 0 | 0.042 |
| stone | 6 | 0 | 0 | 0.088 |
| concrete | 6 | 0 | 0 | 0.373 |
| metal_plates | 6 | 0 | 0 | 0.103 |
| rusty_metal | 6 | 0 | 0 | 0.251 |
| fabric | 6 | 0 | 0 | 0.988 |
| Crate | 5 | 0 | 0 | not a tiling texture |

asset_check on the crate: 0 failed, 1 warnings, 6 passed

Files written by pbr_export for the crate: Crate_BaseColor.png, Crate_Height.png, Crate_Normal.png, Crate_ORM.png

Tools used: `asset_check`, `camera_create`, `create_primitive`, `delete_object`, `edit_bevel`, `export_model`, `lighting_preset`, `material_create`, `pbr_create`, `pbr_export`, `pbr_generate`, `pbr_inspect`, `render_final`, `render_settings`, `save_blend`, `select_elements`, `shade`, `texture_bake`, `texture_fill`, `texture_paint`, `uv_unwrap`
