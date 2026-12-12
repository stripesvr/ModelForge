# Coverage of Blender

covered = a dedicated, tested tool. partial = works for common cases, the rest through the general tools
(`operator_call`, `data_set`, `node_edit`, found with `blender_search`). not covered = no route that was tested.

| Area | Status | Tools | Gaps and reason |
|---|---|---|---|
| Mesh modeling | covered | `create_primitive`, `create_profile_mesh`, `edit_*` (extrude, inset, bevel, loop cut, bridge, merge, normals...), `bevel_hard_edges`, `cut_details`, `join_objects`, `validate_mesh` | Knife, bisect and vertex slide only through `operator_call`. |
| Curves and text | partial | `curve_create`, `text_create`, conversion to mesh | No curve point editing tool after creation; NURBS surfaces only through general tools. |
| Modifiers | covered | `modifier_add`, `modifier_apply`, `modifier_remove` with settings checked against Blender | Any modifier type is accepted; only the common ones have tests. |
| Geometry nodes | partial | `node_edit` on a geometry node tree, `modifier_add` NODES | No high-level builder; the caller must know node names (`blender_search` finds them). |
| Sculpting | covered | `sculpt_stroke` (ten brushes), `voxel_remesh`, `sculpt_dyntopo`, `multires_setup`, `blob_blockout`, `retopologize` (quad remesh or decimate to a face count, detail and colour baked) | Native brushes need a Blender window; the built-in engine stands in headless. Retopology is automatic only: no hand-placed edge flow. |
| UVs | covered | `uv_unwrap` (with packing and a stretch and overlap report), `auto_uv` | No seam-marking helper beyond angle-based; no UDIM. |
| Shading nodes | covered | `material_create`, `material_assign`, `material_procedural`, `node_edit`, `pbr_generate` | Unusual node graphs through `node_edit` only. |
| Texture paint | covered | `texture_fill`, `texture_paint`, `texture_project`, `pbr_create` channel painting | Hard-edged boundaries; no soft brush falloff across a colour edge. |
| Baking | covered | `texture_bake` (AO, normal from high poly, roughness, diffuse) | Baked fine detail can be too faint to see (see QUALITY.md). No cage controls beyond distance. |
| Armatures and constraints | covered | `armature_create`, `armature_bind`, `pose_bone`, `constraint_add` | No IK rig generator; no Rigify. |
| Weight paint | partial | `armature_bind` automatic weights with nearest-bone fallback and a per-bone report | No brush-style weight painting tool; weights can be set through `data_set` only. |
| Keyframes and NLA | covered | `keyframe_insert`, `fcurve_edit`, `nla_edit`, `walk_cycle`, `animation_contact_sheet` | Contact sheet reports motion of objects, not of skinned vertices. |
| Shape keys | covered | `shape_key` (add, set, keyframe) | No corrective or driver helper. |
| Lighting | covered | `lighting_preset`, `light_create`, `world_set`, `studio_shot` | HDRI needs a file the user supplies; none is bundled. |
| Cameras | covered | `camera_create` (fitted framing), `studio_shot` | No depth of field helper; set through `data_set`. |
| Render settings | covered | `render_settings`, `render_final`, `render_view` | Render passes and view layers through general tools. |
| Compositing basics | partial | `node_edit` on the compositor tree | No dedicated tool or test beyond node creation. |
| Physics basics | covered | `physics_add` (rigid body, cloth), `fluid_setup` (smoke, liquid) with measurements | Soft body and force fields through general tools; high-resolution bakes untested. |
| Import and export | partial | `import_model`, `export_model`: glTF, FBX, OBJ tested; USD accepted | USD round trip is not tested. Export is blocked while critical issues remain. |
| Video, tracking, grease pencil, hair | covered | `sequence_*`, `motion_track`, `grease_pencil_draw`, `hair_create` | Real footage, hair dynamics untested. |

Filled in this pass because they affected the benchmark: one-call bevel, blockout, UV packing, walk cycle,
presentation shot, requirement tracking and the finish gate. Left as they were: curve editing, geometry-node
builder, compositing, USD tests; none of the seven briefs depends on them.
