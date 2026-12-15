# ModelForge tool reference

Generated from `schema/tools.json` (schema version 0.9.0) by `python scripts/build.py`. Do not edit by hand.

232 tools. Lengths are meters, angles are degrees, coordinates are world space unless an argument says otherwise.

## Every response

Each call returns one JSON object:

| Field | Meaning |
|---|---|
| `ok` | `true` or `false` |
| `result` | The tool's own return value (when `ok`) |
| `error` | `code`, `type`, `message`, `hint`, `details`, `traceback`, `arguments` (when not `ok`) |
| `diff` | For tools that change the scene: objects added, removed and changed, with before and after counts, bounds and transforms |
| `checkpoint_id` | The automatic checkpoint taken before a change; pass it to `restore` to undo the call |
| `rolled_back` | `true` when a failed change was undone automatically |
| `reports` | Blender's own info, warning and error reports raised during the call |
| `stdout`, `stderr` | Anything Blender printed during the call |
| `mode`, `active_object` | Blender's mode and active object after the call |
| `duration_ms` | Time spent inside Blender |

Tools that render also list the PNG paths in `result.images`; the MCP bridge attaches those images to the reply.

## Contents

- **One-call good practice**: [`bevel_hard_edges`](#bevel_hard_edges), [`shape_section`](#shape_section), [`surface_pattern`](#surface_pattern), [`material_preset`](#material_preset), [`create_wheel`](#create_wheel), [`cut_details`](#cut_details), [`retopologize`](#retopologize), [`blob_blockout`](#blob_blockout), [`auto_uv`](#auto_uv), [`walk_cycle`](#walk_cycle), [`studio_shot`](#studio_shot), [`requirements`](#requirements), [`finalize_asset`](#finalize_asset), [`shape_along_axis`](#shape_along_axis), [`scatter_on_surface`](#scatter_on_surface), [`apply_wear`](#apply_wear), [`add_fasteners`](#add_fasteners), [`clean_stack`](#clean_stack)
- **Inspection**: [`scene_summary`](#scene_summary), [`object_info`](#object_info), [`validate_mesh`](#validate_mesh), [`measure`](#measure), [`asset_check`](#asset_check), [`guide`](#guide)
- **Creating objects**: [`create_primitive`](#create_primitive), [`create_profile_mesh`](#create_profile_mesh)
- **Objects, transforms and hierarchy**: [`delete_object`](#delete_object), [`duplicate_object`](#duplicate_object), [`join_objects`](#join_objects), [`set_transform`](#set_transform), [`apply_transforms`](#apply_transforms), [`set_origin`](#set_origin), [`rename_object`](#rename_object), [`set_parent`](#set_parent), [`collection_manage`](#collection_manage), [`shade`](#shade)
- **Edit-mode geometry**: [`select_elements`](#select_elements), [`edit_extrude`](#edit_extrude), [`edit_inset`](#edit_inset), [`edit_bevel`](#edit_bevel), [`edit_loop_cut`](#edit_loop_cut), [`edit_subdivide`](#edit_subdivide), [`edit_bridge`](#edit_bridge), [`edit_fill`](#edit_fill), [`edit_merge_by_distance`](#edit_merge_by_distance), [`edit_dissolve`](#edit_dissolve), [`edit_delete`](#edit_delete), [`edit_transform`](#edit_transform), [`edit_normals`](#edit_normals), [`edit_convert_faces`](#edit_convert_faces)
- **Modifiers**: [`modifier_add`](#modifier_add), [`modifier_configure`](#modifier_configure), [`modifier_apply`](#modifier_apply), [`modifier_reorder`](#modifier_reorder), [`modifier_remove`](#modifier_remove)
- **UVs and materials**: [`uv_unwrap`](#uv_unwrap), [`material_create`](#material_create), [`material_assign`](#material_assign)
- **Sculpting**: [`sculpt_mode`](#sculpt_mode), [`sculpt_dyntopo`](#sculpt_dyntopo), [`multires_setup`](#multires_setup), [`voxel_remesh`](#voxel_remesh), [`sculpt_stroke`](#sculpt_stroke), [`sculpt_mask`](#sculpt_mask)
- **Reference images**: [`reference_load`](#reference_load), [`reference_calibrate`](#reference_calibrate), [`subject_facts`](#subject_facts), [`reference_list`](#reference_list), [`reference_remove`](#reference_remove), [`camera_preset`](#camera_preset), [`photo_load`](#photo_load), [`photo_outline`](#photo_outline), [`photo_match_camera`](#photo_match_camera), [`photo_compare`](#photo_compare), [`photo_fit`](#photo_fit), [`photo_point`](#photo_point), [`line_compare`](#line_compare)
- **Rendering and comparison**: [`render_view`](#render_view), [`viewport_capture`](#viewport_capture), [`silhouette_compare`](#silhouette_compare), [`compare_history`](#compare_history), [`render_contact_sheet`](#render_contact_sheet), [`color_compare`](#color_compare), [`animation_contact_sheet`](#animation_contact_sheet), [`turntable`](#turntable), [`breakdown_sheet`](#breakdown_sheet), [`lookdev`](#lookdev)
- **Checkpoints and log**: [`checkpoint`](#checkpoint), [`restore`](#restore), [`checkpoint_list`](#checkpoint_list), [`tool_log`](#tool_log)
- **Files**: [`save_blend`](#save_blend), [`export_model`](#export_model), [`render_final`](#render_final), [`import_model`](#import_model), [`lod_generate`](#lod_generate), [`collision_generate`](#collision_generate), [`asset_card`](#asset_card)
- **Textures**: [`texture_create`](#texture_create), [`material_set_texture`](#material_set_texture), [`material_procedural`](#material_procedural), [`texture_paint`](#texture_paint), [`texture_fill`](#texture_fill), [`texture_project`](#texture_project), [`texture_adjust`](#texture_adjust), [`texture_inspect`](#texture_inspect), [`texture_save`](#texture_save), [`texture_bake`](#texture_bake), [`pbr_generate`](#pbr_generate), [`pbr_create`](#pbr_create), [`texture_height_to_normal`](#texture_height_to_normal), [`pbr_inspect`](#pbr_inspect), [`pbr_export`](#pbr_export), [`blood_paint`](#blood_paint), [`wound_paint`](#wound_paint), [`grime_paint`](#grime_paint)
- **Video editing**: [`sequence_add`](#sequence_add), [`sequence_edit`](#sequence_edit), [`sequence_info`](#sequence_info)
- **Animation**: [`fcurve_edit`](#fcurve_edit), [`nla_edit`](#nla_edit), [`frame_set`](#frame_set), [`keyframe_insert`](#keyframe_insert), [`keyframe_delete`](#keyframe_delete), [`animation_info`](#animation_info), [`shape_key`](#shape_key), [`constraint_add`](#constraint_add), [`gait_check`](#gait_check), [`animation_check`](#animation_check), [`animation_budget`](#animation_budget), [`secondary_motion`](#secondary_motion), [`idle_animate`](#idle_animate), [`combat_animate`](#combat_animate), [`rig_logic_check`](#rig_logic_check), [`action_check`](#action_check), [`mechanism_add`](#mechanism_add)
- **Motion tracking**: [`motion_track`](#motion_track)
- **Grease pencil**: [`grease_pencil_draw`](#grease_pencil_draw)
- **Physics**: [`hair_create`](#hair_create), [`fluid_setup`](#fluid_setup), [`physics_add`](#physics_add), [`simulation_run`](#simulation_run), [`simulation_check`](#simulation_check)
- **Add-ons and preferences**: [`addon_manage`](#addon_manage), [`preferences`](#preferences)
- **Anything else in Blender**: [`blender_search`](#blender_search), [`operator_describe`](#operator_describe), [`operator_call`](#operator_call), [`data_describe`](#data_describe), [`data_get`](#data_get), [`data_set`](#data_set), [`node_edit`](#node_edit), [`node_inspect`](#node_inspect)
- **Lights, cameras and world**: [`light_create`](#light_create), [`lighting_preset`](#lighting_preset), [`camera_create`](#camera_create), [`world_set`](#world_set), [`render_settings`](#render_settings), [`camera_rig`](#camera_rig)
- **Curves and text**: [`curve_create`](#curve_create), [`text_create`](#text_create), [`object_convert`](#object_convert)
- **Rigging**: [`armature_create`](#armature_create), [`armature_bind`](#armature_bind), [`pose_bone`](#pose_bone), [`vertex_group`](#vertex_group), [`socket_add`](#socket_add), [`pose_test`](#pose_test), [`face_shapes_check`](#face_shapes_check), [`create_vr_avatar`](#create_vr_avatar)
- **Kits**: [`create_housing`](#create_housing), [`create_grille`](#create_grille), [`create_knob`](#create_knob), [`create_handle`](#create_handle), [`surface_panel`](#surface_panel), [`snap_to_surface`](#snap_to_surface), [`create_container`](#create_container), [`create_furniture`](#create_furniture), [`create_vehicle`](#create_vehicle), [`create_character`](#create_character), [`create_creature`](#create_creature)
- **Quality**: [`critique`](#critique), [`craft_review`](#craft_review)
- **Building in stages (start here)**: [`build_stage`](#build_stage)
- **Checks Blender does not have**: [`symmetry_check`](#symmetry_check), [`surface_scan`](#surface_scan), [`edge_analysis`](#edge_analysis), [`repetition_check`](#repetition_check), [`topology_report`](#topology_report), [`material_audit`](#material_audit), [`bevel_audit`](#bevel_audit), [`render_audit`](#render_audit), [`detail_hierarchy`](#detail_hierarchy), [`proportion_check`](#proportion_check), [`part_read_check`](#part_read_check), [`scale_check`](#scale_check), [`thickness_check`](#thickness_check), [`stability_check`](#stability_check), [`silhouette_read`](#silhouette_read), [`palette_check`](#palette_check), [`delivery_check`](#delivery_check), [`shot_check`](#shot_check), [`anatomy_check`](#anatomy_check), [`print_check`](#print_check), [`rig_check`](#rig_check), [`uv_check`](#uv_check), [`figure_check`](#figure_check), [`species_check`](#species_check), [`texture_budget`](#texture_budget), [`texture_review`](#texture_review), [`weapon_check`](#weapon_check), [`vr_check`](#vr_check), [`skeleton_check`](#skeleton_check), [`file_check`](#file_check), [`render_plan`](#render_plan), [`scene_budget`](#scene_budget), [`roundtrip_check`](#roundtrip_check), [`modifier_audit`](#modifier_audit), [`bake_check`](#bake_check), [`lod_check`](#lod_check), [`joint_check`](#joint_check), [`fit_check`](#fit_check), [`kit_check`](#kit_check), [`level_check`](#level_check)
- **Generators: terrain, rocks, trees, buildings, cables**: [`create_rock`](#create_rock), [`create_terrain`](#create_terrain), [`create_tree`](#create_tree), [`create_building`](#create_building), [`create_cable`](#create_cable)
- **Modeling**: [`create_wall_kit`](#create_wall_kit)
- **Materials**: [`toon_setup`](#toon_setup)
- **Escape hatch**: [`execute_python`](#execute_python)

## One-call good practice

### bevel_hard_edges

Bevel every hard edge of the objects and fix the shading, in one call. Use on hard-surface parts (boxes, panels, machined shapes) once their shape is final; razor-sharp edges look fake. Not for organic or already smooth meshes. Width defaults to 2% of each object's smallest side.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Object names. Defaults to every visible mesh. |
| `width` | number |  |  | Bevel width in meters. Default: 2% of the object's smallest dimension. |
| `segments` | integer |  | `2` | 2 for most props, 3 for close-ups, 1 for background props. |
| `angle_deg` | number |  | `30` | Edges sharper than this are bevelled. |

**Returns:** {objects:[{object, width, sharp_edges, new_faces}], segments}

**Example:**

```json
{"tool": "bevel_hard_edges", "args": {"objects": ["Body"], "segments": 2}}
```

### shape_section

Give a flat extruded part a real cross-section. A profile traced from a side view and extruded is a slab with square edges; real parts are rounded, chamfered or tapered across their thickness. This rounds or chamfers the rim between the part's two flat faces and its sides, on all sides or only the ones named (top for a chamfered top, front and back for an oval handle), optionally only inside a box, and can taper the thickness along another axis. Use it on every create_profile_mesh part during the block-out, before details.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `axis` | one of `auto`, `x`, `y`, `z` |  | `"auto"` | Thickness axis: the one the two flat faces point along. auto picks the thinnest. |
| `shape` | one of `round`, `chamfer` |  | `"round"` | round is a curved edge, chamfer a single flat cut. |
| `width` | number |  |  | How far the shaping reaches in from the edge, in meters. Default a quarter of the thickness. Close to half the thickness gives an oval section. |
| `segments` | integer |  | `4` | Steps in a round edge. |
| `sides` | list of string |  |  | Which sides of the rim to shape: all (default), or any of top, bottom, front, back, left, right. |
| `face` | one of `both`, `plus`, `minus` |  | `"both"` | Shape the rim of both flat faces, or only the one on the + or - end of the thickness axis. |
| `box_min` | [number, number, number] |  |  | Only shape rim edges inside this world-space box (with box_max). |
| `box_max` | [number, number, number] |  |  | See box_min. |
| `taper_axis` | one of `x`, `y`, `z` |  |  | Scale the thickness along this world axis, from taper_start at its low end to taper_end at its high end. |
| `taper_start` | number |  | `1.0` | Thickness factor at the low end of taper_axis. |
| `taper_end` | number |  | `1.0` | Thickness factor at the high end of taper_axis. |

**Returns:** {object, thickness_axis, shape, sides, width, edges_shaped, new_faces, tapered, open_edges, dimensions, warning}

**Example:**

```json
{"tool": "shape_section", "args": {"object": "Handle", "shape": "round", "width": 0.012, "sides": ["front", "back"]}}
```

### surface_pattern

Put fine repeating surface detail where it belongs: in the normal map, not the mesh. diamond is checkering or knurling (rows of small pyramids), ribs are parallel raised ridges, dots are stippling, grooves are thin sunk lines. Draw the area in a view plane like cut_details (rect, circle or points; omit for the whole side) and give the repeat size and depth in real meters. The object gets UVs and a PBR set if it has none. Use this for anything smaller than about 2 mm at hand scale or repeated more than a few times; use cut_details for the few details large enough to change the outline.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `view` | one of `front`, `back`, `right`, `left`, `top`, `bottom` |  | `"front"` | Side of the object the pattern is applied to. front is -Y, right is +X, top is +Z. |
| `pattern` | one of `diamond`, `ribs`, `dots`, `grooves` |  | `"diamond"` | Pattern. |
| `pitch` | number | yes |  | Size of one repeat in meters. |
| `depth` | number |  |  | Peak-to-valley depth in meters. Default a quarter of pitch. |
| `angle_deg` | number |  | `0.0` | Rotation of the pattern in the view plane. 45 turns diamond into classic diagonal checkering. |
| `rect` | [number, number, number, number] |  |  | Area as [u0, v0, u1, v1] in world meters on the view plane. |
| `corner_radius` | number |  |  | Round the rect's corners by this radius. |
| `circle` | [number, number, number] |  |  | Area as [u, v, radius]. |
| `points` | list of [number, number] |  |  | Area as polygon corners. |
| `size` | one of `512`, `1024`, `2048` |  | `2048` | Texture size if the object has no PBR set yet. |
| `feather` | number |  | `2.0` | Softness of the area's edge in texels. |
| `darken` | number |  | `0.25` | How much the valleys darken the colour, which helps the pattern read at a distance. 0 is off. |
| `facing` | number |  | `0.35` | How squarely a surface must face the view to take the pattern (cosine): lower wraps further around curved edges. |
| `skip_blockout_check` | boolean |  | `false` | Add detail even though the block-out has not been matched to the loaded reference. |

**Returns:** {object, pattern, view, texels, texture_size, surface_fraction, pitch, depth, texels_per_pitch, steepest_slope_deg, maps, made_uvs, made_pbr_set, note, warning}

**Example:**

```json
{"tool": "surface_pattern", "args": {"object": "Grip", "view": "right", "pattern": "diamond", "pitch": 0.0016, "angle_deg": 45, "points": [[0.02, 0.01], [0.06, 0.01], [0.05, 0.08], [0.01, 0.08]]}}
```

### material_preset

Give a part a realistic material in one call, instead of a flat single colour (flat colour is the commonest reason a finished model looks primitive). Each preset is a procedural material with the variation a real surface has: wood has grain running along each part's length, metals have wear and brushing, paint has a clear coat, rubber and leather have fine texture. The pattern is sized to the objects it is assigned to, and every object gets its own offset so neighbouring parts do not match. Use it for every visible part of a finished model; use material_create only for a plain flat colour on purpose. For hand-painted or baked textures use pbr_create.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string | yes |  | Material name; created or rebuilt. Wood and brushed metal may add _X or _Y variants so the grain follows each part. |
| `preset` | one of `wood`, `car_paint`, `painted_metal`, `chrome`, `brushed_metal`, `worn_metal`, `brass`, `rubber`, `plastic`, `bakelite`, `glass`, `clear_glass`, `ceramic`, `fabric`, `leather`, `skin`, `paper`, `stone`, `emissive`, `blued_steel`, `parkerized`, `anodized`, `polymer`, `blade_steel`, `blood`, `dried_blood` | yes |  | The look. glass is dark tinted and glossy (car and building windows); clear_glass is see-through. Weapon finishes: blued_steel (blue-black semi-gloss oxide, wears to bright steel), parkerized (matte charcoal phosphate), anodized (even matte black aluminium), polymer (matte stippled moulding), blade_steel (polished steel with grind lines along the blade). blood (wet: glossy, opaque, #8D0000) and dried_blood (brown-black, matte) for blood meshes. |
| `color` | [number, number, number] |  |  | Main colour as seen on screen. Defaults to the preset's natural colour. |
| `assign_to` | any |  |  | Object name, or a list of object names, to assign the material to. |
| `selected_faces` | boolean |  | `false` | With assign_to: only the selected faces get the material (in a new slot). |
| `slot` | integer |  |  | With assign_to: material slot to fill. Defaults to the first. |
| `scale` | number |  | `1.0` | Pattern density. 2 makes the grain or texture twice as fine. |
| `size` | number |  |  | Size in meters the pattern is sized for. Defaults to the largest dimension of the assigned objects together. |
| `grain_axis` | one of `auto`, `x`, `y`, `z` |  | `"auto"` | Direction of wood grain or metal brushing, in the object's own axes. auto follows each object's longest side. |
| `bump` | number |  | `1.0` | Strength of the fine surface relief; 0 is perfectly smooth. |
| `roughness_offset` | number |  | `0.0` | Make the whole surface glossier (negative) or more matte (positive). |
| `pristine` | boolean |  | `false` | false (default): the surface has the imperfections a real object has (gloss smudged in patches, fine scratches on metal and glossy paint, a little grime where surfaces meet). true: perfectly clean, for a brand-new showroom object. |

**Returns:** {materials:[names], preset, look, color, pattern_size_m, assigned:{object: material}, note}

**Example:**

```json
{"tool": "material_preset", "args": {"name": "Oak", "preset": "wood", "color": [0.5, 0.32, 0.16], "assign_to": ["Shelf", "SideL", "SideR"]}}
```

### create_wheel

Make a finished vehicle wheel as one object: a tyre with rounded shoulders, sidewall and tread blocks, a rim with a lip, spokes or a dished disc, a hub cap and lug nuts, with rubber and metal materials already on it. Use it for cars, trucks, carts and toys instead of a plain cylinder. location is the wheel's center; axis is the axle direction and facing says which way the detailed outer face points.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Wheel"` | Object name. |
| `radius` | number | yes |  | Outer radius of the tyre in meters. |
| `width` | number | yes |  | Tyre width in meters. |
| `location` | [number, number, number] |  | `[0, 0, 0]` | World position of the wheel's center. |
| `axis` | one of `x`, `y`, `z` |  | `"x"` | Axle direction. |
| `facing` | one of `+`, `-` |  | `"+"` | Side of the axle the outer face (spokes, hub cap) points to. For a car with its length along Y, right-side wheels are + and left-side wheels are -. |
| `rim_ratio` | number |  | `0.62` | Rim radius as a fraction of the tyre radius. 0.62 is a road car; 0.5 a truck or off-road tyre. |
| `style` | one of `spokes`, `disc` |  | `"spokes"` | spokes: an alloy wheel. disc: a steel wheel or hub cap with a dished face. |
| `spokes` | integer |  | `5` | Number of spokes. |
| `lug_nuts` | integer |  | `5` | Number of lug nuts on the hub. |
| `tread_blocks` | integer |  | `36` | Tread blocks around the tyre; 0 for a smooth tyre. |
| `segments` | integer |  | `48` | Radial segments. |
| `rim_material` | one of `chrome`, `brushed_metal`, `worn_metal`, `painted_metal`, `plastic`, `brass` |  | `"brushed_metal"` | Look of the rim. |
| `rim_color` | [number, number, number] |  |  | Rim colour as seen on screen. Defaults to the look's own. |
| `material_prefix` | string |  | `"Wheel"` | Materials are named <prefix>_Tyre, <prefix>_Rim and <prefix>_Dark, and shared by wheels with the same prefix. |

**Returns:** {object, dimensions, verts, faces, materials:[names], axis, outer_face, note}

**Example:**

```json
{"tool": "create_wheel", "args": {"name": "WheelFL", "radius": 0.32, "width": 0.21, "location": [-0.75, -1.2, 0.32], "axis": "x", "facing": "-"}}
```

### cut_details

Cut windows, panels, door lines, vents and holes into a hard-surface part as real geometry, in one call. Draw each shape in a view plane; it is pressed into the surface seen from that side. recess sinks the shape (windows, grilles, panels; give material for glass or a dark inset), groove cuts a thin line along its outline (door and panel lines), hole goes right through (wheel arches, handles). Use this instead of sticking thin boxes on a body. When a reference is loaded, the block-out must first pass silhouette_compare (IoU 0.85): form before detail. For fine repeating texture use surface_pattern instead.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object to cut. Defaults to the active object. |
| `view` | one of `front`, `back`, `right`, `left`, `top`, `bottom` |  | `"front"` | Side of the object the shapes are pressed into. front is -Y, right is +X, top is +Z. |
| `shapes` | list of object | yes |  | Shapes in world meters on the view plane: front/back [x, z], left/right [y, z], top/bottom [x, y]. |
| `skip_blockout_check` | boolean |  | `false` | Add detail even though the block-out has not been matched to the loaded reference. |

**Returns:** {object, view, cuts_made, shapes:[{shape, kind, cut, depth, volume_removed, note}], faces, plane_axes, advice}

**Example:**

```json
{"tool": "cut_details", "args": {"object": "Body", "view": "front", "shapes": [{"kind": "recess", "rect": [-0.3, -0.3, 0.3, 0.3], "depth": 0.05}, {"kind": "groove", "circle": [0, 0, 0.6]}]}}
```

### retopologize

Turn a dense sculpt into a clean low-poly mesh of about target_faces quads, in one call: remesh, pull the new surface onto the sculpt, unwrap it, and bake the sculpt's detail into a normal map and its colours into a texture. Call after sculpting and before painting or export; a raw sculpt is far too heavy to ship. The object keeps its name.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | The sculpted mesh. Defaults to the active object. |
| `target_faces` | integer |  | `5000` | Faces in the new mesh. 2000-5000 for a game prop or creature, 10000-20000 for a hero character. |
| `method` | one of `auto`, `quads`, `decimate` |  | `"auto"` | quads: even quad flow (needs a closed mesh). decimate: triangle reduction, works on anything. auto tries quads first. |
| `symmetry` | boolean |  | `false` | Keep the quad flow mirrored left to right. |
| `bake_normal` | boolean |  | `true` | Bake the sculpt's surface detail into a normal map on the new mesh. |
| `bake_color` | boolean |  | `true` | Bake the sculpt's materials and textures into a colour texture on the new mesh. |
| `texture_size` | integer |  | `1024` | Size of the baked textures in pixels. |
| `cage_extrusion` | number |  |  | How far outward bake rays start, in meters. Default 2% of the object's size. |
| `keep_original` | boolean |  | `false` | Keep the sculpt as a hidden object named <name>_High instead of deleting it. |

**Returns:** {object, method, faces_before, triangles_before, faces, triangles, reduction, surface_deviation:{mean, max, relative_max}, maps, original, note, warning}

**Example:**

```json
{"tool": "retopologize", "args": {"object": "Cube", "target_faces": 300, "bake_normal": false}}
```

### blob_blockout

Make one smooth sculpt-ready mesh from overlapping spheres and capsules (body, head, limbs), fused and smoothed. Use to start any organic form (creature, character, rock, fruit) instead of joining primitives by hand; then refine with sculpt_stroke. Not for hard-surface parts. mirror_x on a part adds its twin on the other side.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Blockout"` | Name of the new object. |
| `parts` | list of object | yes |  | Shapes: {shape:'sphere', center:[x,y,z], size:[x,y,z] or number, rotation_deg, mirror_x} or {shape:'capsule', start:[x,y,z], end:[x,y,z], radius, end_radius, mirror_x}. Overlap them so they fuse. |
| `voxel_size` | number |  |  | Detail size in meters. Default: 1/110 of the largest dimension. |
| `smooth` | integer |  | `3` | Smoothing passes that blend the joins. 0 keeps creases between parts. |

**Returns:** {object, verts, faces, voxel_size, dimensions, lowest_z, parts}

**Example:**

```json
{"tool": "blob_blockout", "args": {"name": "Creature", "parts": [{"shape": "sphere", "center": [0, 0, 0.1], "size": [0.2, 0.3, 0.18]}, {"shape": "capsule", "start": [0.08, -0.08, 0.08], "end": [0.1, -0.1, 0.0], "radius": 0.03, "mirror_x": true}]}}
```

### auto_uv

Unwrap objects and pack the islands with the right padding for the texture size, in one call, and report overlap, stretch and texel density. Use before any texture painting, pbr_create or baking. Use uv_unwrap instead only when you need a specific projection.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Object names. Defaults to every visible mesh. |
| `texture_size` | integer |  | `1024` | Texture size in pixels the UVs are meant for. |
| `texel_density` | number |  |  | Target pixels per meter (512 background prop, 1024 hero prop). Omit to fill the UV square. |
| `margin_px` | integer |  |  | Padding between islands in pixels. Default: 4 at 512, 8 at 1024, 16 at 2048. |
| `method` | one of `smart_project`, `angle_based`, `conformal`, `cube`, `cylinder`, `sphere` |  | `"smart_project"` | Projection. smart_project suits hard-surface shapes; angle_based suits organic shapes with seams. |

**Returns:** {objects:[{object, coverage, overlap_fraction, stretch_ratio, texel_density_px_per_m, warning}], texture_size, margin_px}

**Example:**

```json
{"tool": "auto_uv", "args": {"objects": ["Crate"], "texture_size": 1024}}
```

### walk_cycle

Animate a looping walk in place on a biped armature: contact, down, passing and up poses for both legs, arms swinging opposite the legs, hips bobbing, curves set to repeat. Finds thigh, shin, upper arm, forearm and hips bones by name (.L/.R). Use instead of posing each frame by hand; check the result with animation_contact_sheet. The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The upper body moves too (torso): the pelvis turns, tilts and shifts, the chest counters it a frame later and the head steadies after that, so the body overlaps instead of moving as a board. The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet). The hips are keyed every frame so the lowest foot stays on the ground (plant_feet).

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `armature` | string | yes |  | Armature object. |
| `cycle_frames` | integer |  | `24` | Frames for two steps. 24 at 24 fps is a normal walk; 16 is brisk; 32 is a stroll. |
| `start_frame` | integer |  | `1` | First frame of the cycle. |
| `stride_deg` | number |  | `22` | How far each thigh swings forward and back. 22 gives a normal step (about 0.7 of the leg length) and a body that rises and falls about 5 cm; 30 is a long stride. |
| `arm_swing_deg` | number |  | `25` | How far each upper arm swings. |
| `knee_bend_deg` | number |  | `50` | Knee bend while the leg swings through. |
| `elbow_bend_deg` | number |  | `12` | Constant elbow bend. |
| `bounce` | number |  | `0.04` | Extra hip drop on the down pose as a fraction of leg length (with plant_feet the feet decide the height). |
| `forward` | [number, number, number] |  | `[0, -1, 0]` | World direction the character faces. The front is -Y by convention. |
| `bones` | object |  |  | Bone names when they are not recognised: {thigh_l, thigh_r, shin_l, shin_r, upper_arm_l, upper_arm_r, forearm_l, forearm_r, hips}. |
| `set_scene_range` | boolean |  | `true` | Set the scene frame range to exactly one cycle. |
| `plant_feet` | boolean |  | `true` | Key the hips height on every frame so the lowest foot stands on the ground: no floating or sinking feet, and the body rises and falls as the legs pass. |
| `torso` | number |  | `1.0` | How much the body above the legs moves, 0-2 (0 turns it off): the pelvis turns 5 degrees with the forward leg, drops 4 degrees on the swinging side and shifts over the standing foot; the chest turns and tilts against it 1.5 frames later; the neck and head steady the gaze and nod 3 frames later. |

**Returns:** {armature, bones_used, not_found, cycle_frames, frame_range, poses:{contact, down, passing, up, contact_other_foot}, looping_curves, keyed_bones, feet_planted}

**Example:**

```json
{"tool": "walk_cycle", "args": {"armature": "Rig", "cycle_frames": 24}}
```

### studio_shot

Take a presentable picture of the model in one call: a seamless backdrop, key, fill and rim lights sized to the subject, a camera that frames it with a margin in a picture shape that suits it, exposure set automatically, then a render. The default look=photo renders like a product photograph: Cycles (on the graphics card when there is one), a real studio environment that metal, glass and paint reflect, film-like AgX colour and a lens aperture that keeps the subject sharp while the backdrop softens. Use for every beauty shot and to show the user the result. Not for checking shape (use render_view or render_contact_sheet, which are neutral).

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Object names. Defaults to every visible mesh. |
| `filepath` | string |  |  | Where to save the PNG. Defaults to the session output folder. |
| `style` | one of `studio`, `light`, `dark` |  | `"studio"` | studio: mid-grey backdrop, suits most models. light: near-white, for dark models. dark: near-black, for bright or glowing models. |
| `azimuth_deg` | number |  | `35` | Camera angle around the subject from its front (-Y). 35 is a three-quarter view; negative shows the other side. |
| `elevation_deg` | number |  | `18` | Camera height angle. 15 to 30 suits most models. |
| `lens` | number |  | `70` | Focal length in mm. 50 to 85 keeps proportions natural. |
| `margin` | number |  | `0.1` | Empty border around the subject as a fraction of the frame. |
| `resolution` | [integer, integer] |  |  | [width, height]. Default: 1280x960, or 960x1280 for a tall subject. |
| `engine` | one of `eevee`, `cycles` |  |  | Default: cycles for look=photo, eevee for look=clean. eevee is fast; cycles is slower and more accurate. |
| `strength` | number |  | `1.0` | Light strength multiplier. |
| `backdrop` | boolean |  | `true` | Add the curved backdrop. |
| `auto_exposure` | boolean |  | `true` | Set exposure from a quick test render. |
| `frame` | integer |  |  | Frame to render (for animated models). |
| `look` | one of `photo`, `clean` |  | `"photo"` | photo: photographic (Cycles, environment reflections, AgX, depth of field). clean: the older flat studio look (EEVEE, grey world, Standard colour), faster. |
| `environment` | one of `studio`, `courtyard`, `forest`, `city`, `interior`, `sunrise`, `sunset`, `night` |  | `"studio"` | With look=photo: the surroundings that light the model and show in its reflections (images that ship with Blender). With backdrop=false they are also the background. |
| `depth_of_field` | boolean |  | `true` | With look=photo: focus on the subject with an aperture that keeps all of it sharp. |
| `reflection_cards` | boolean |  | `true` | With look=photo: strip softboxes and black flags round the subject that only reflections see, so chrome, glass and gloss paint show crisp light and dark bands as in a product photograph. They do not light the model or appear in the picture. |

**Returns:** {filepath, images:[filepath], resolution, camera, stage_objects, exposure, clipped_fraction, subject_fill:[x, y], mean_color, style, look, engine, warning}

**Example:**

```json
{"tool": "studio_shot", "args": {"objects": ["Radio"], "style": "studio"}}
```

### requirements

Keep the user's request as an explicit checklist. action=set first, before modelling: one item per thing asked for (style, proportions, colours, parts, scale), with a measurable check where one fits. action=check measures what can be measured; look at renders for the rest and record each with action=mark. finalize_asset will not report finished while items are open or not met.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `action` | one of `set`, `check`, `mark`, `list`, `clear` |  | `"list"` | What to do. |
| `request` | string |  |  | set: the user's request in their words. |
| `items` | list of any |  |  | set: requirements, each {text, kind: style\|proportion\|color\|part\|scale\|other, check}. check is optional: {type:'dimension', axis:'x'\|'y'\|'z'\|'max', value, tolerance (a fraction, default 0.08), object (measure this one part; default the whole model)} \| {type:'colour', families:['red']} (red, orange, yellow, brown, green, blue, purple, white, grey, black) \| {type:'triangles_max', value} \| {type:'triangles_min', value} \| {type:'part', name:'wheel', count:4} \| {type:'rigged', min_bones} \| {type:'animated', frames}. mark: several verdicts at once, each {id, status, evidence}. |
| `id` | string |  |  | mark: requirement id, e.g. R3. |
| `status` | one of `met`, `partly`, `not met` |  |  | mark: your verdict after looking at a render. |
| `evidence` | string |  |  | mark: what shows it. |
| `objects` | list of string |  |  | Object names. Defaults to every visible mesh. |

**Returns:** {request, items:[{id, text, kind, status, evidence}], counts:{met, partly, not met, open}, all_met, look_and_mark:[ids]}

**Example:**

```json
{"tool": "requirements", "args": {"action": "set", "request": "a red toy car 0.2 m long with four wheels", "items": [{"text": "red body", "kind": "color", "check": {"type": "colour", "families": ["red"]}}, {"text": "0.2 m long", "kind": "scale", "check": {"type": "dimension", "axis": "max", "value": 0.2}}, {"text": "four wheels", "kind": "part", "check": {"type": "part", "name": "wheel", "count": 4}}]}}
```

### finalize_asset

Finish a model: apply rotation and scale, remove loose and duplicate vertices, turn normals outward, sit it on the ground, name parts, then validate and check the requirements. Call when the model looks done and before export_model. finished is false while critical issues or unmet requirements remain; each comes with the call that fixes it. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review. It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up (scale_check), a model that would tip over (stability_check) and single-sided walls (thickness_check). craft_review gives the full graded review.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Object names. Defaults to every visible mesh. |
| `name_prefix` | string |  |  | Rename parts still called Cube, Sphere.001 and so on to <prefix>_Part01. |
| `ground` | boolean |  | `true` | Move the model so its lowest point is at z = 0. |
| `merge_distance` | number |  | `1e-05` | Vertices closer than this are merged. |
| `audits` | boolean |  | `true` | Also run bevel_audit, material_audit, detail_hierarchy, part_read_check and (with a camera) render_audit. High-severity findings and a subject that fills too little of the frame block finished; medium ones come back as quality_issues. |

**Returns:** {finished, objects:[{object, changes}], critical_issues:[{object, issue, fix}], warnings:[{object, problems, score}], requirements_not_met:[{id, text, status, evidence}], quality_issues:[{audit, severity, problem, fix}], blocked_because}

**Example:**

```json
{"tool": "finalize_asset", "args": {"name_prefix": "Radio"}}
```

### shape_along_axis

Reshape a mesh along one axis by numbers, the way artists use loop cuts plus proportional editing: taper, bulge, waist, flare or point the cross-section with a profile, bend it into an arc, twist it, or curve its centre line. Adds loops along the axis first when the mesh has too few to show the shape. Use for horns, tails, legs, bottles, columns, handles, tusks, barrels, tree trunks.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh to reshape. Defaults to the active object. |
| `axis` | one of `x`, `y`, `z` |  | `"z"` | The axis it runs along (local). |
| `preset` | one of `none`, `taper`, `bulge`, `waist`, `flare`, `point` |  | `"none"` | A ready profile scaled by amount: taper (narrows to the far end), bulge (wider in the middle), waist (narrower in the middle), flare (wider at the base), point (closes to a tip). |
| `amount` | number |  | `0.4` | Strength of the preset. |
| `profile` | list of [number, number] |  |  | Points [t, scale] or [t, scale_a, scale_b]: t runs 0 to 1 along the axis (from its low end), scale multiplies the cross-section there (1 = unchanged). Smooth between points. |
| `offset` | list of [number, number] |  |  | Points [t, d_a, d_b] moving the centre line sideways in meters at t (a in the first other axis, b the second: for axis z, x then y). |
| `bend_deg` | number |  | `0.0` | Bend the whole length into an arc of this many degrees. |
| `bend_toward` | one of `+x`, `-x`, `+y`, `-y`, `+z`, `-z` |  | `"+y"` | Which way the far end bends. |
| `twist_deg` | number |  | `0.0` | Twist the far end by this many degrees about the axis. |
| `center` | one of `bbox`, `origin` |  | `"bbox"` | Scale and twist about the bounding-box centre line, or the object origin. |
| `reverse` | boolean |  | `false` | Run t from the high end of the axis instead. |
| `interpolation` | one of `smooth`, `linear` |  | `"smooth"` | smooth or linear between profile points. |
| `loops` | integer |  |  | Loops to add along the axis first. Default: enough for the shape (none if there are already enough). |

**Returns:** {object, axis, loops_added, vertices, dimensions_before, dimensions, profile_used}

**Example:**

```json
{"tool": "shape_along_axis", "args": {"object": "Horn", "axis": "z", "preset": "point", "amount": 0.6, "bend_deg": 70, "bend_toward": "+y"}}
```

### scatter_on_surface

Scatter copies of one or more objects over a surface with the variation that hides repetition: random size, turn and tilt, standing up or following the surface, only where it is flat enough or faces a direction (moss on the sun side, snow on top), thinned by a vertex group or by distance from a point, kept apart, and kept out of other objects. Copies share their mesh (linked) and sit on the surface by their base. vary_color gives them 4 colour variants. Use for grass, stones, trees, rooftop clutter, rivets, spots, debris.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `target` | string | yes |  | Surface to scatter on. |
| `sources` | list of string | yes |  | Objects to copy; several are picked at random. |
| `count` | integer |  |  | How many copies. Default from density. |
| `density` | number |  |  | Copies per square meter when count is not given. Default 20. |
| `seed` | integer |  | `1` | Random seed. |
| `scale_range` | [number, number] |  | `[0.8, 1.2]` | Random size range, times the source's size. |
| `rotation_deg` | number |  | `360.0` | Random turn about the up axis, total range. |
| `tilt_deg` | number |  | `0.0` | Random lean up to this many degrees. |
| `align_to_normal` | number |  | `0.0` | 0 stands copies straight up (grass, trees), 1 follows the surface (rivets, moss), between leans partly. |
| `max_slope_deg` | number |  | `90.0` | Only where the surface is at most this steep (0 = flat ground only). |
| `facing` | [number, number, number] |  |  | Only where the surface faces this direction (with facing_angle_deg), e.g. toward the sun. |
| `facing_angle_deg` | number |  | `60.0` | How far from facing a face may turn. |
| `vertex_group` | string |  |  | Target vertex group whose weights set the density. |
| `falloff_center` | [number, number, number] |  |  | Density fades with distance from this point (e.g. thinner away from the camera). |
| `falloff_radius` | number |  |  | Distance at which density reaches zero. |
| `min_distance` | number |  |  | Keep copies at least this far apart, in meters. |
| `avoid` | list of string |  |  | Keep copies out of these objects. |
| `sink` | number |  | `0.02` | Sink each copy into the surface by this share of its height, so no gap shows. |
| `mode` | one of `linked`, `copy` |  | `"linked"` | linked copies share one mesh (light); copy gives each its own. |
| `vary_color` | number |  | `0.0` | Give copies 4 colour variants differing by up to this much in brightness (0.1-0.25 is natural). |
| `collection` | string |  |  | Collection for the copies. Default <target>_Scatter. |
| `name` | string |  |  | Name stem for the copies. Default the source's name. |
| `hide_sources` | boolean |  | `true` | Hide the source objects (they are templates). |
| `max_instances` | integer |  | `5000` | Upper limit on copies. |

**Returns:** {collection, placed, asked, surface_area, objects, rejected:{too_close, falloff, avoid}, colour_variants, note}

**Example:**

```json
{"tool": "scatter_on_surface", "args": {"target": "Ground", "sources": ["Rock_A", "Rock_B"], "count": 40, "scale_range": [0.5, 1.4], "tilt_deg": 15, "vary_color": 0.15, "min_distance": 0.3}}
```

### apply_wear

Make a clean model look used and real by putting wear where it naturally happens. Masks come from the geometry: convex edges and corners (edge), cavities (cavity), upward-facing surfaces (up) and low ground (low), written as colour attributes mf_edge, mf_cavity, mf_up, mf_low. Each material then gets a labelled MF Wear node frame: paint lifts on edges (to bare metal under painted-metal names or presets), dirt collects in creases and near the bottom, dust sits on upward faces, rust grows in cavities and streaks down metal materials, scratches are thin lines that polish the surface. All wear is broken up by noise into patches, never an even outline. A second call replaces the wear; an amount of 0 removes that layer. Shared materials are copied per object first. Masks come from the base mesh; coarse objects (large faces) need subdivide_for_masks or a bevel first.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to wear. Defaults to the selected meshes, or every visible mesh if none are selected. |
| `edge_wear` | number |  | `0.4` | Paint or polish loss on protruding edges and corners, 0 to 1. |
| `dirt` | number |  | `0.3` | Grime in creases and near the ground, 0 to 1. |
| `dust` | number |  | `0.0` | Dust on upward-facing surfaces, 0 to 1. |
| `rust` | number |  | `0.0` | Rust in cavities and on lower edges of metal materials (ignored on non-metal materials), 0 to 1. |
| `scratches` | number |  | `0.0` | Thin scuff lines that polish the surface, 0 to 1. |
| `seed` | integer |  | `0` | Pattern seed for the noise breakup. |
| `edge_color` | list of number |  |  | Colour where the edges wear. Default: a lighter, desaturated version of the base colour; bare metal under painted-metal names. |
| `dirt_color` | list of number |  |  | Colour of the dirt. Default warm dark brown-grey, sRGB [0.27, 0.24, 0.20]. |
| `subdivide_for_masks` | one of `auto`, `always`, `never` |  | `"auto"` | auto: when the the 75th-percentile edge is over 3% of the object's size, add edge cuts (surface unchanged) until it is about 1%, so wear runs along every edge. always: do it regardless. never: keep the base vertices (masks smear across big faces). |

**Returns:** {objects:[{object, vertices, vertices_before, subdivided, coarse, edge_ratio, masks, materials_changed, mask_means, materials:[{material, changed, layers, reveal_metal, rust_on, skipped}]}], layers, subdivide_for_masks, seed, note}

**Example:**

```json
{"tool": "apply_wear", "args": {"objects": ["Crate"], "edge_wear": 0.5, "dirt": 0.35, "dust": 0.2, "rust": 0.0, "scratches": 0.2, "seed": 3}}
```

### add_fasteners

Put real screws, bolts or rivets on a side of a part, at real ISO sizes: socket cap screws (hex key socket, sitting in a counterbore), button heads, hex bolts with a washer face, or domed rivets. size auto picks the metric size from the part (heads about 3.5% of the side, M3 heads are 5.5 mm, M5 8.5 mm, M8 13 mm). Patterns: corners, edges (round the perimeter at even spacing), row, centre, or your own points. Each head is placed on the real surface, facing out, as one object parented to the part.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string | yes |  | The part the fasteners go on. |
| `side` | one of `front`, `back`, `left`, `right`, `top`, `bottom` |  | `"front"` | Which side: front is -Y, back +Y, left -X, right +X, top +Z, bottom -Z. |
| `kind` | one of `socket_cap`, `button`, `hex_bolt`, `rivet` |  | `"socket_cap"` | Head type. |
| `size` | string |  | `"auto"` | Metric size (M2-M24) or auto. |
| `pattern` | one of `corners`, `edges`, `row`, `centre` |  | `"corners"` | Where they go. |
| `count` | integer |  | `null` | Number of fasteners for pattern row. |
| `spacing` | number |  |  | Spacing in meters for pattern edges. Default: 40-100 mm by size. |
| `inset` | number |  |  | Distance from the edges in meters. Default: 1.6 head diameters or 6% of the side. |
| `points` | list of [number, number] |  |  | Your own positions as [u, v] pairs from 0 to 1 across the side (as in the mount tools). Overrides pattern. |
| `embed` | number |  | `0.15` | How much of the head height sinks into the surface (0-1). |
| `material` | one of `wood`, `car_paint`, `painted_metal`, `chrome`, `brushed_metal`, `worn_metal`, `brass`, `rubber`, `plastic`, `bakelite`, `glass`, `clear_glass`, `ceramic`, `fabric`, `leather`, `skin`, `paper`, `stone`, `emissive` |  | `"brushed_metal"` | Look of the heads. |
| `color` | [number, number, number] |  |  | Colour of the heads (sRGB 0-1), e.g. brass [0.86, 0.66, 0.3] with material brass. |
| `name` | string |  |  | Name of the fastener object. Default <object>_Fasteners. |

**Returns:** {object, kind, size, head_diameter_mm, visible_height_mm, count, side, missed, note}

**Example:**

```json
{"tool": "add_fasteners", "args": {"object": "Housing", "side": "front", "kind": "socket_cap", "pattern": "corners"}}
```

### clean_stack

Set up the modifier stack and shading the way hard-surface artists do: apply scale first, booleans, then the bevel (adds a 2-segment angle-limited bevel with hardened normals if there is none, about 1.5% of the smallest side), mirror and array, subdivision, triangulate, smooth by angle, and weighted normals last so flat faces shade flat. Organic meshes just get smooth shading. Fixes what delivery_check reports about modifier order and shading gradients.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `kind` | one of `auto`, `hard_surface`, `organic` |  | `"auto"` | hard_surface or organic; auto decides from the mesh. |
| `bevel` | boolean |  | `true` | Add a bevel to hard-surface parts that have none. |
| `bevel_width` | number |  |  | Bevel width in meters. Default: 1.5% of the smallest side (at least 0.2 mm). |
| `segments` | integer |  | `2` | Bevel segments (2-3 catch a soft highlight). |
| `angle_deg` | number |  | `30` | Edges sharper than this get the bevel and stay sharp in shading. |
| `apply_scale` | boolean |  | `true` | Apply the object's scale first so widths come out true. |

**Returns:** {objects:[{object, kind, changes, stack}]}

**Example:**

```json
{"tool": "clean_stack", "args": {"objects": ["Housing", "Lid"]}}
```

## Inspection

### scene_summary

List every object with its type, parent, collection, dimensions and vertex count, plus units, the active object, the current mode, the selection mode and loaded references. Call this first in a session.

*read-only*

No arguments.

**Returns:** {units, unit_scale, mode, active_object, mesh_select_mode, object_count, objects:[{name,type,parent,collections,location,dimensions,verts,faces,visible}], collections:[{name,parent,objects}], references:[names]}

**Example:**

```json
{"tool": "scene_summary", "args": {}}
```

### object_info

Full detail for one object: transforms, world bounding box, mesh statistics (verts, edges, faces, tris, quads, n-gons), material slots, modifier stack with settings, and whether scale or rotation are unapplied.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object name. Defaults to the active object. |

**Returns:** {name,type,location,rotation_deg,scale,dimensions,bbox_world:{min,max,center},mesh:{verts,edges,faces,tris,quads,ngons,uv_layers,selected:{verts,edges,faces}},materials:[names],modifiers:[{name,type,settings}],unapplied:{scale,rotation},parent,children,collections}

**Example:**

```json
{"tool": "object_info", "args": {"object": "Cube"}}
```

### validate_mesh

Check a mesh for non-manifold edges, loose vertices, zero-area faces, flipped normals, duplicate vertices, degenerate triangles, n-gons and unapplied transforms. Every problem lists element indices and world coordinates so it can be fixed directly. Returns a 0-100 topology score.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object name. Defaults to the active object. |
| `max_report` | integer |  | `20` | Most elements listed per problem type (counts are always complete). |
| `merge_distance` | number |  | `1e-05` | Distance in meters under which two vertices count as duplicates. |

**Returns:** {ok, score, stats:{verts,edges,faces,tris,quads,ngons,quad_ratio}, problems:{<kind>:{count, items:[{index, co:[x,y,z]}]}}, unapplied:{scale,rotation}, notes:[text]}. Kinds: non_manifold_edges, boundary_edges, loose_verts, loose_edges, zero_area_faces, flipped_normals, duplicate_verts, degenerate_tris, ngons.

**Example:**

```json
{"tool": "validate_mesh", "args": {"object": "Cube"}}
```

### measure

Measure in meters and degrees. distance: between two points. angle: at the middle of three points. bounds: world bounding box of an object. bounds_vs_target: compare an object's dimensions with reference measurements and report the error per axis.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `kind` | one of `distance`, `angle`, `bounds`, `bounds_vs_target` | yes |  | What to measure. |
| `points` | list of object |  |  | Point specs: {"object":"Name"} (its origin), {"object":"Name","vertex":12}, or {"point":[x,y,z]} in world space. Two for distance, three for angle. |
| `object` | string |  |  | Object for bounds and bounds_vs_target. |
| `objects` | list of string |  |  | Several objects measured as one model (their combined bounds), instead of object. |
| `target_dimensions` | object |  |  | Reference size in meters for bounds_vs_target, any of {"x":..,"y":..,"z":..}. |

**Returns:** distance: {distance, delta:[x,y,z], points}. angle: {angle_deg}. bounds: {min,max,center,dimensions}. bounds_vs_target: {axes:{x:{actual,target,error,ratio}}, max_abs_error}

**Example:**

```json
{"tool": "measure", "args": {"kind": "distance", "points": [{"object": "Cube", "vertex": 0}, {"object": "Cube", "vertex": 7}]}}
```

### asset_check

One-call quality gate for finished assets: mesh health, scale, normals, UVs, materials and textures, each as pass, warn or fail with the tool call that fixes it. Run before exporting or calling the work done.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to check. Defaults to all visible meshes. |
| `target` | one of `game`, `film`, `print` |  | `"game"` | What the asset is for; sets the budgets. |
| `max_triangles` | integer |  |  | Triangle budget for the whole asset. Defaults: game 50000, film and print none. |
| `needs_texture` | boolean |  | `true` | Fail when a mesh has no UVs, material or texture. |

**Returns:** {ready, score, summary, checks:[{object, check, status, detail, fix}], totals:{objects, triangles, materials, textures}}

**Example:**

```json
{"tool": "asset_check", "args": {"objects": ["Cube"], "needs_texture": false}}
```

### guide

How to do good work with these tools, written for any AI model: step-by-step workflows and per-subject recipes with the exact tool calls and proportions, and the flaws reviewers mark down. Read 'start' first in a new session, then 'kits' and the recipe for your subject (hard_surface_prop, vehicle, character, creature, furniture, container).

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `topic` | one of `start`, `kits`, `common_flaws`, `workflow`, `scenes`, `hard_surface_prop`, `vehicle`, `character`, `creature`, `furniture`, `container`, `modeling`, `reference`, `texturing`, `pbr`, `sculpting`, `lighting_rendering`, `animation`, `rigging`, `physics`, `video`, `effects`, `anything_else`, `quality`, `topology`, `pbr_values`, `proportions`, `presentation`, `nature_and_cities`, `craft`, `game_pipeline`, `printing`, `real_world`, `delivery`, `human_anatomy`, `animals`, `rigging_bodies`, `texturing_craft`, `blood_and_gore`, `weapons`, `animation_craft`, `game_animation`, `vr_bodies`, `pipeline_checks`, `game_budgets`, `modifier_craft`, `levels_and_kits`, `rigs_and_mechanisms`, `toon_and_cameras`, `realism` |  | `"start"` | Which guide. |

**Returns:** {topic, text, topics:[names]}

**Example:**

```json
{"tool": "guide", "args": {"topic": "texturing"}}
```

## Creating objects

### create_primitive

Add a mesh primitive whose bounding box has exactly the given size in meters. The origin is placed at the bottom center by default, so location is where the object stands.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `type` | one of `cube`, `plane`, `circle`, `uv_sphere`, `ico_sphere`, `cylinder`, `cone`, `torus` | yes |  | Primitive shape. |
| `name` | string |  |  | Object name. |
| `dimensions` | [number, number, number] |  | `[1, 1, 1]` | Bounding box size [x, y, z] in meters. For a torus z is the tube diameter. |
| `location` | [number, number, number] |  | `[0, 0, 0]` | World position of the origin. |
| `rotation_deg` | [number, number, number] |  | `[0, 0, 0]` | Euler XYZ rotation in degrees. |
| `segments` | integer |  | `32` | Radial segments for round shapes; ico_sphere detail is derived from it. |
| `rings` | integer |  | `16` | Rings for uv_sphere, tube segments for torus. |
| `origin` | one of `bottom_center`, `center` |  | `"bottom_center"` | Where the origin sits. |
| `collection` | string |  |  | Collection to link into. Created if missing. Defaults to the scene collection. |

**Returns:** {object, dimensions, location, verts, faces}

**Example:**

```json
{"tool": "create_primitive", "args": {"type": "cylinder", "name": "Leg", "dimensions": [0.05, 0.05, 0.7], "location": [0.4, 0.3, 0], "segments": 16}}
```

### create_profile_mesh

Build a mesh from a 2D outline. lathe: revolve (radius, height) points around Z, for vases, bottles, wheels. extrude: extrude a closed outline drawn in a view plane to a depth, centered on that plane. With reference, the outline is traced from a loaded reference image's silhouette, so the part has the reference's real shape instead of a box; region traces one part of it.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `method` | one of `lathe`, `extrude` | yes |  | How the outline becomes a solid. |
| `points` | list of [number, number] |  |  | lathe: [radius, z] pairs from bottom to top. extrude: outline corners in view-plane meters (front: [x, z], right: [y, z], top: [x, y]). |
| `name` | string |  |  | Object name. |
| `segments` | integer |  | `32` | Radial segments for lathe. |
| `view` | one of `front`, `right`, `top` |  | `"front"` | Plane the extrude outline is drawn in. |
| `depth` | number |  | `1.0` | Extrude thickness in meters. |
| `cap_ends` | boolean |  | `true` | Close the lathe at top and bottom. |
| `location` | [number, number, number] |  | `[0, 0, 0]` | World offset. |
| `reference` | string |  |  | extrude only: trace the outline from this loaded reference's silhouette instead of points. The view is the reference's. |
| `region` | [number, number, number, number] |  |  | With reference: trace only the silhouette inside [u0, v0, u1, v1], in the view plane's meters (front: x, z; right: y, z; top: x, y). Use it to make the cab, the bed and each wheel as separate parts. |
| `detail` | number |  |  | With reference: outline tolerance in meters; smaller keeps more corners. Default: about 1.6 pixels of the reference. |

**Returns:** {object, dimensions, verts, faces; with reference also view, points, other_outlines_ignored}

**Example:**

```json
{"tool": "create_profile_mesh", "args": {"method": "lathe", "name": "Vase", "points": [[0.05, 0], [0.09, 0.08], [0.06, 0.2], [0.04, 0.3]], "segments": 24}}
```

## Objects, transforms and hierarchy

### delete_object

Delete an object and its mesh data. Restorable with restore.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string | yes |  | Object name. |
| `delete_children` | boolean |  | `false` | Also delete all descendants. |

**Returns:** {deleted:[names]}

**Example:**

```json
{"tool": "delete_object", "args": {"object": "Cube"}}
```

### duplicate_object

Copy an object. With linked=false the mesh is copied too.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string | yes |  | Object to copy. |
| `name` | string |  |  | Name for the copy. |
| `linked` | boolean |  | `false` | Share mesh data with the original. |
| `offset` | [number, number, number] |  | `[0, 0, 0]` | World translation applied to the copy. |

**Returns:** {object, location}

**Example:**

```json
{"tool": "duplicate_object", "args": {"object": "Cube", "name": "Cube.R", "offset": [-0.8, 0, 0]}}
```

### join_objects

Join mesh objects into the first one in the list. Geometry is not merged; follow with edit_merge_by_distance or a boolean when the parts must be one surface.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string | yes |  | Objects to join; the first survives. |
| `name` | string |  |  | Optional new name for the result. |

**Returns:** {object, verts, faces}

**Example:**

```json
{"tool": "join_objects", "args": {"objects": ["Cube", "Cube.R"]}}
```

### set_transform

Set or offset an object's location, rotation, scale or dimensions.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object name. Defaults to the active object. |
| `location` | [number, number, number] |  |  | Location in meters. |
| `rotation_deg` | [number, number, number] |  |  | Euler XYZ rotation in degrees. |
| `scale` | [number, number, number] |  |  | Scale factors. |
| `dimensions` | [number, number, number] |  |  | Target bounding size in meters (sets scale). Not valid with relative. |
| `relative` | boolean |  | `false` | Add location and rotation to the current values and multiply scale. |

**Returns:** {object, location, rotation_deg, scale, dimensions}

**Example:**

```json
{"tool": "set_transform", "args": {"object": "Cube", "location": [0, 0, 0.5], "rotation_deg": [0, 0, 45]}}
```

### apply_transforms

Bake rotation and scale (optionally location) into the mesh so the object reads scale 1 and rotation 0. Do this before bevels, UVs and export.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object name. Defaults to the active object. |
| `location` | boolean |  | `false` | Apply location. |
| `rotation` | boolean |  | `true` | Apply rotation. |
| `scale` | boolean |  | `true` | Apply scale. |

**Returns:** {object, location, rotation_deg, scale}

**Example:**

```json
{"tool": "apply_transforms", "args": {"object": "Cube"}}
```

### set_origin

Move the object's origin without moving its geometry in the world.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object name. Defaults to the active object. |
| `to` | one of `bottom_center`, `center`, `top_center`, `center_of_mass`, `world_origin`, `point` |  | `"bottom_center"` | Target position, based on the world bounding box. |
| `point` | [number, number, number] |  |  | World point, used when to=point. |

**Returns:** {object, origin}

**Example:**

```json
{"tool": "set_origin", "args": {"object": "Cube", "to": "bottom_center"}}
```

### rename_object

Rename an object and, by default, its mesh data.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string | yes |  | Current name. |
| `name` | string | yes |  | New name. |
| `rename_data` | boolean |  | `true` | Rename the mesh data to match. |

**Returns:** {object, previous}

**Example:**

```json
{"tool": "rename_object", "args": {"object": "Cube", "name": "Crate_Body"}}
```

### set_parent

Parent an object to another, or clear its parent, keeping its world position by default.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string | yes |  | Child object. |
| `parent` | string |  |  | Parent object. Omit or pass an empty string to clear. |
| `keep_transform` | boolean |  | `true` | Keep the world transform. |

**Returns:** {object, parent}

**Example:**

```json
{"tool": "set_parent", "args": {"object": "Cube.R", "parent": "Cube"}}
```

### collection_manage

Create a collection, move objects into one, or remove a collection (its objects go to the scene collection).

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `action` | one of `create`, `move`, `remove` | yes |  | What to do. |
| `collection` | string | yes |  | Collection name. |
| `objects` | list of string |  |  | Objects to move (action=move). |
| `parent_collection` | string |  |  | Parent for a created collection. Defaults to the scene collection. |

**Returns:** {collection, objects:[names]}

**Example:**

```json
{"tool": "collection_manage", "args": {"action": "move", "collection": "Props", "objects": ["Cube"]}}
```

### shade

Set shading. auto smooths faces and keeps edges sharper than angle_deg hard, the right default for hard-surface work. weighted_normals adds a Weighted Normal modifier for clean bevel shading.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object name. Defaults to the active object. |
| `mode` | one of `smooth`, `flat`, `auto` |  | `"auto"` | Shading mode. |
| `angle_deg` | number |  | `30` | Sharp-edge angle for auto. |
| `weighted_normals` | boolean |  | `false` | Add a Weighted Normal modifier. |

**Returns:** {object, mode, smooth_faces, sharp_edges}

**Example:**

```json
{"tool": "shade", "args": {"object": "Cube", "mode": "auto", "angle_deg": 30, "weighted_normals": true}}
```

## Edit-mode geometry

### select_elements

Select vertices, edges or faces by a criterion. Edit tools act on this selection. Coordinates are world space unless space=local.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `domain` | one of `VERT`, `EDGE`, `FACE` |  | `"FACE"` | Element type to select. |
| `by` | one of `all`, `none`, `invert`, `indices`, `plane_side`, `normal_direction`, `box`, `radius`, `boundary`, `sharp_edges`, `edge_loop`, `edge_ring` | yes |  | Criterion. plane_side: elements whose center is on the positive side of a plane. normal_direction: normals within angle_deg of direction. box / radius: element centers inside. sharp_edges: edges whose face angle exceeds angle_deg. edge_loop / edge_ring: grow from the edges in indices. |
| `action` | one of `replace`, `add`, `remove`, `intersect` |  | `"replace"` | How to combine with the current selection. |
| `indices` | list of integer |  |  | Element indices for by=indices, edge_loop, edge_ring. |
| `plane_point` | [number, number, number] |  |  | A point on the plane. |
| `plane_normal` | [number, number, number] |  |  | Plane normal; the positive side is selected. |
| `direction` | [number, number, number] |  |  | Direction for normal_direction. |
| `angle_deg` | number |  | `30` | Angle tolerance for normal_direction, threshold for sharp_edges. |
| `box_min` | [number, number, number] |  |  | Box minimum corner. |
| `box_max` | [number, number, number] |  |  | Box maximum corner. |
| `center` | [number, number, number] |  |  | Sphere center for radius. |
| `radius` | number |  |  | Sphere radius in meters. |
| `space` | one of `world`, `local` |  | `"world"` | Coordinate space of the inputs. |

**Returns:** {domain, selected:{verts,edges,faces}, indices:[first 50 of the domain], bbox_world:{min,max}}

**Example:**

```json
{"tool": "select_elements", "args": {"object": "Cube", "domain": "FACE", "by": "normal_direction", "direction": [0, 0, 1], "angle_deg": 10}}
```

### edit_extrude

Extrude the selected faces. Give vector to move the new faces along a world vector, or distance to move them along their normals. The new faces stay selected.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `distance` | number |  |  | Distance along normals in meters. |
| `vector` | [number, number, number] |  |  | World-space offset; overrides distance. |
| `individual` | boolean |  | `false` | Extrude every face separately along its own normal. |

**Returns:** {new_faces, verts, faces, selected:{verts,edges,faces}}

**Example:**

```json
{"tool": "edit_extrude", "args": {"object": "Cube", "distance": 0.2}}
```

### edit_inset

Inset the selected faces, optionally pushing the inner faces in or out by depth.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `thickness` | number | yes |  | Inset width in meters. |
| `depth` | number |  | `0` | Offset of the inner faces along the normal. |
| `individual` | boolean |  | `false` | Inset every face separately. |

**Returns:** {new_faces, verts, faces, selected:{verts,edges,faces}}

**Example:**

```json
{"tool": "edit_inset", "args": {"object": "Cube", "thickness": 0.05, "depth": -0.02}}
```

### edit_bevel

Bevel the selected edges (or vertices). Use 2-3 segments on hard edges of hero assets, 1 on background props.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `width` | number | yes |  | Bevel width in meters. |
| `segments` | integer |  | `1` | Number of segments. |
| `profile` | number |  | `0.5` | 0.5 is round; lower is concave, higher is squarer. |
| `affect` | one of `EDGES`, `VERTICES` |  | `"EDGES"` | Bevel edges or vertices. |
| `clamp_overlap` | boolean |  | `true` | Stop the bevel before it overlaps itself. |

**Returns:** {new_faces, verts, faces}

**Example:**

```json
{"tool": "edit_bevel", "args": {"object": "Cube", "width": 0.02, "segments": 2}}
```

### edit_loop_cut

Insert an edge loop across the ring of edges that contains the given edge. fraction places the loop along that edge, measured in the world direction given by toward. With cuts > 1 the loops are evenly spaced. The new loop is selected.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `edge` | integer | yes |  | Index of an edge the new loop should cross. |
| `fraction` | number |  | `0.5` | Position along the edge, 0-1. |
| `toward` | [number, number, number] |  |  | World direction that fraction increases along. Defaults to the edge's own vertex order. |
| `cuts` | integer |  | `1` | Number of loops. |

**Returns:** {ring_edges, new_verts, loop_center:[x,y,z], verts, faces, selected:{verts,edges,faces}}

**Example:**

```json
{"tool": "edit_loop_cut", "args": {"object": "Cube", "edge": 0, "fraction": 0.25, "toward": [0, 0, 1]}}
```

### edit_subdivide

Subdivide the selected edges and the faces between them.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `cuts` | integer |  | `1` | Cuts per edge. |
| `smoothness` | number |  | `0` | 0 keeps the shape; 1 rounds it. |

**Returns:** {verts, faces}

**Example:**

```json
{"tool": "edit_subdivide", "args": {"object": "Cube", "cuts": 2}}
```

### edit_bridge

Bridge two selected open edge loops with faces.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |

**Returns:** {new_faces, faces}

**Example:**

```json
{"tool": "edit_bridge", "args": {"object": "Tube"}}
```

### edit_fill

Fill a hole bounded by the selected edges. grid gives quads on an even loop; ngon gives one face; triangles triangulates; holes fills every open hole in the mesh.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `method` | one of `ngon`, `grid`, `triangles`, `holes` |  | `"ngon"` | Fill method. |

**Returns:** {new_faces, faces}

**Example:**

```json
{"tool": "edit_fill", "args": {"object": "Tube", "method": "ngon"}}
```

### edit_merge_by_distance

Weld vertices closer than distance. Fixes duplicate vertices and seams after joins and mirrors.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `distance` | number |  | `0.0001` | Merge distance in meters. |
| `selected_only` | boolean |  | `false` | Only weld selected vertices. |

**Returns:** {removed_verts, verts}

**Example:**

```json
{"tool": "edit_merge_by_distance", "args": {"object": "Cube", "distance": 0.0001}}
```

### edit_dissolve

Dissolve selected vertices, edges or faces without leaving holes. LIMITED dissolves everything flatter than angle_deg across the selected faces.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `domain` | one of `VERT`, `EDGE`, `FACE`, `LIMITED` |  | `"EDGE"` | What to dissolve. |
| `angle_deg` | number |  | `5` | Angle limit for LIMITED. |

**Returns:** {verts, edges, faces}

**Example:**

```json
{"tool": "edit_dissolve", "args": {"object": "Cube", "domain": "EDGE"}}
```

### edit_delete

Delete the selected elements. ONLY_FACE removes faces and keeps their edges.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `domain` | one of `VERT`, `EDGE`, `FACE`, `ONLY_FACE` |  | `"FACE"` | What to delete. |

**Returns:** {verts, edges, faces}

**Example:**

```json
{"tool": "edit_delete", "args": {"object": "Cube", "domain": "FACE"}}
```

### edit_transform

Move, scale or rotate the selected elements. With falloff_radius, nearby unselected vertices follow with a smooth falloff, which is the main tool for nudging a silhouette toward a reference.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `translate` | [number, number, number] |  |  | Offset in meters. |
| `scale` | [number, number, number] |  |  | Scale factors about the pivot. |
| `rotate_deg` | [number, number, number] |  |  | Euler XYZ rotation about the pivot, degrees. |
| `pivot` | one of `selection_center`, `origin`, `point` |  | `"selection_center"` | Pivot for scale and rotation. |
| `pivot_point` | [number, number, number] |  |  | Pivot when pivot=point. |
| `falloff_radius` | number |  | `0` | Proportional editing radius in meters; 0 turns it off. |
| `space` | one of `world`, `local` |  | `"world"` | Coordinate space. |

**Returns:** {moved_verts, bbox_world:{min,max}}

**Example:**

```json
{"tool": "edit_transform", "args": {"object": "Cube", "translate": [0, 0, 0.1]}}
```

### edit_normals

Recalculate face normals to point outside (or inside), or flip them.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `action` | one of `recalculate_outside`, `recalculate_inside`, `flip` |  | `"recalculate_outside"` | What to do. |
| `selected_only` | boolean |  | `false` | Only affect selected faces. |

**Returns:** {faces_changed}

**Example:**

```json
{"tool": "edit_normals", "args": {"object": "Cube"}}
```

### edit_convert_faces

Triangulate faces, or join triangles back into quads where the result is reasonably flat and square.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `to` | one of `triangles`, `quads` | yes |  | Target face type. |
| `selected_only` | boolean |  | `false` | Only affect selected faces. |

**Returns:** {tris, quads, ngons}

**Example:**

```json
{"tool": "edit_convert_faces", "args": {"object": "Cube", "to": "triangles"}}
```

## Modifiers

### modifier_add

Add a modifier and set its properties. Object-valued settings take an object name. An unknown setting returns the list of valid ones.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object name. Defaults to the active object. |
| `type` | one of `SUBSURF`, `MIRROR`, `BOOLEAN`, `BEVEL`, `SOLIDIFY`, `ARRAY`, `REMESH`, `DECIMATE`, `SHRINKWRAP`, `WEIGHTED_NORMAL`, `TRIANGULATE` | yes |  | Modifier type. |
| `name` | string |  |  | Modifier name. Defaults to the type's usual name. |
| `settings` | object |  | `{}` | Property values by Blender property name, e.g. {"levels": 2} for SUBSURF, {"operation": "DIFFERENCE", "object": "Cutter"} for BOOLEAN, {"width": 0.01, "segments": 2} for BEVEL, {"use_axis": [true, false, false]} for MIRROR. |

**Returns:** {object, modifier, type, settings, stack:[names]}

**Example:**

```json
{"tool": "modifier_add", "args": {"object": "Cube", "type": "BEVEL", "settings": {"width": 0.02, "segments": 2, "limit_method": "ANGLE"}}}
```

### modifier_configure

Change properties of an existing modifier.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object name. Defaults to the active object. |
| `modifier` | string | yes |  | Modifier name. |
| `settings` | object | yes |  | Property values by Blender property name. |

**Returns:** {object, modifier, settings}

**Example:**

```json
{"tool": "modifier_configure", "args": {"object": "Cube", "modifier": "Bevel", "settings": {"segments": 3}}}
```

### modifier_apply

Apply one modifier, or all of them in stack order with modifier="ALL".

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object name. Defaults to the active object. |
| `modifier` | string |  | `"ALL"` | Modifier name or ALL. |

**Returns:** {object, applied:[names], verts, faces}

**Example:**

```json
{"tool": "modifier_apply", "args": {"object": "Cube", "modifier": "Bevel"}}
```

### modifier_reorder

Move a modifier to a position in the stack (0 is first).

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object name. Defaults to the active object. |
| `modifier` | string | yes |  | Modifier name. |
| `index` | integer | yes |  | New position. |

**Returns:** {object, stack:[names]}

**Example:**

```json
{"tool": "modifier_reorder", "args": {"object": "Cube", "modifier": "Bevel", "index": 0}}
```

### modifier_remove

Remove a modifier without applying it.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object name. Defaults to the active object. |
| `modifier` | string | yes |  | Modifier name. |

**Returns:** {object, stack:[names]}

**Example:**

```json
{"tool": "modifier_remove", "args": {"object": "Cube", "modifier": "Bevel"}}
```

## UVs and materials

### uv_unwrap

Unwrap the whole mesh with a named method and optionally scale the UVs to a texel density. angle_based and conformal use seams; pass seam_angle_deg to mark seams on sharp edges first.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `method` | one of `smart_project`, `angle_based`, `conformal`, `cube`, `cylinder`, `sphere` |  | `"smart_project"` | Unwrap method. |
| `angle_limit_deg` | number |  | `66` | Smart project angle limit. |
| `island_margin` | number |  | `0.02` | Space between islands, 0-1. |
| `seam_angle_deg` | number |  |  | Mark edges sharper than this as seams before unwrapping. |
| `texel_density` | number |  |  | Target pixels per meter. UVs are scaled to match and may leave the 0-1 square (reported). |
| `texture_size` | integer |  | `1024` | Texture width in pixels the density refers to. |

**Returns:** {object, uv_layer, method, texel_density, uv_bounds:{min,max}, fits_unit_square, uv_area}

**Example:**

```json
{"tool": "uv_unwrap", "args": {"object": "Cube", "method": "smart_project", "texel_density": 512, "texture_size": 1024}}
```

### material_create

Create (or update) a Principled BSDF material and optionally assign it to an object.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string | yes |  | Material name. |
| `base_color` | list of number |  | `[0.8, 0.8, 0.8, 1.0]` | RGB or RGBA 0-1, as seen on screen (sRGB, the same numbers as a hex colour divided by 255). |
| `metallic` | number |  | `0` | Metallic. |
| `roughness` | number |  | `0.5` | Roughness. |
| `emission_color` | [number, number, number] |  |  | Emission RGB, as seen on screen. |
| `emission_strength` | number |  | `0` | Emission strength. |
| `alpha` | number |  | `1` | Opacity. |
| `assign_to` | any |  |  | Object name, or a list of object names, to assign the material to. |
| `selected_faces` | boolean |  | `false` | With assign_to: only the selected faces get the material (in a new slot). |

**Returns:** {material, created, assigned_to, slot}

**Example:**

```json
{"tool": "material_create", "args": {"name": "Paint_Red", "base_color": [0.6, 0.05, 0.04], "roughness": 0.4, "assign_to": "Cube"}}
```

### material_assign

Assign an existing material to an object's slot or to its selected faces.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object name. Defaults to the active object. |
| `material` | string | yes |  | Material name. |
| `slot` | integer |  |  | Slot to replace. Defaults to slot 0, or a new slot when selected_faces is set. |
| `selected_faces` | boolean |  | `false` | Only the selected faces get the material. |

**Returns:** {object, material, slot, faces_assigned}

**Example:**

```json
{"tool": "material_assign", "args": {"object": "Cube", "material": "Paint_Red"}}
```

## Sculpting

### sculpt_mode

Enter or leave sculpt mode on an object. sculpt_stroke enters it on its own; use this to leave sculpt mode when done.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `action` | one of `enter`, `exit` |  | `"enter"` | Enter or exit. |

**Returns:** {object, mode, dyntopo}

**Example:**

```json
{"tool": "sculpt_mode", "args": {"object": "Cube", "action": "enter"}}
```

### sculpt_dyntopo

Turn dynamic topology on or off for an object. While on, native strokes add geometry at detail_size (and the mesh becomes triangles), which suits going from block-out to sculpt. Follow with voxel_remesh to clean up.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `enabled` | boolean |  | `true` | On or off. |
| `detail_size` | number |  | `0.02` | Constant detail edge length in meters. |

**Returns:** {object, dyntopo, detail_size}

**Example:**

```json
{"tool": "sculpt_dyntopo", "args": {"object": "Cube", "enabled": true, "detail_size": 0.015}}
```

### multires_setup

Add a Multiresolution modifier and subdivide it, for sculpting detail on a clean base mesh without destroying it.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `levels` | integer |  | `2` | Subdivision levels to add. |

**Returns:** {object, modifier, total_levels, sculpt_level}

**Example:**

```json
{"tool": "multires_setup", "args": {"object": "Cube", "levels": 2}}
```

### voxel_remesh

Rebuild the mesh as an even, mostly-quad surface at voxel_size. Use after block-out joins and after dyntopo sculpting. Discards UVs.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `voxel_size` | number | yes |  | Voxel edge length in meters. About 1/50 to 1/100 of the object's size is a good start. |
| `smooth_shading` | boolean |  | `true` | Shade the result smooth. |

**Returns:** {object, voxel_size, verts, faces, method}

**Example:**

```json
{"tool": "voxel_remesh", "args": {"object": "Cube", "voxel_size": 0.1}}
```

### sculpt_stroke

Apply one brush stroke through world-space points on or near the surface. engine=native uses Blender's sculpt brushes and needs a visible 3D view; engine=numpy is a built-in deterministic brush that works headless on the existing vertices; auto picks native when a 3D view exists.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `brush` | one of `clay_strips`, `draw`, `inflate`, `grab`, `smooth`, `crease`, `pinch`, `flatten`, `snake_hook`, `mask` |  | `"draw"` | Brush preset. |
| `points` | list of [number, number, number] | yes |  | Stroke path in world space. For grab and snake_hook the surface under the first point is dragged to the last. |
| `pressures` | list of number |  |  | Optional pressure 0-1 per point. |
| `radius` | number |  | `0.05` | Brush radius in meters. |
| `strength` | number |  | `0.5` | Brush strength. |
| `auto_smooth` | number |  | `0` | Smoothing blended into the stroke. |
| `symmetry` | list of X/Y/Z |  | `[]` | Local axes to mirror the stroke across. |
| `direction` | one of `add`, `subtract` |  | `"add"` | Push out or carve in. |
| `engine` | one of `auto`, `native`, `numpy` |  | `"auto"` | Which brush implementation to use. |

**Returns:** {object, engine, brush, points, moved_verts, max_displacement, verts, bbox_world:{min,max}}

**Example:**

```json
{"tool": "sculpt_stroke", "args": {"object": "Cube", "brush": "draw", "points": [[0, 0, 1.0], [0.1, 0, 1.0]], "radius": 0.4, "strength": 0.6, "engine": "numpy"}}
```

### sculpt_mask

Clear, fill or invert the sculpt mask.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `action` | one of `clear`, `fill`, `invert` |  | `"clear"` | Mask operation. |

**Returns:** {object, masked_verts, verts}

**Example:**

```json
{"tool": "sculpt_mask", "args": {"object": "Cube", "action": "clear"}}
```

## Reference images

### reference_load

Attach a reference image to an orthographic view as an image empty. The image is placed in the view plane with its center at center and its height equal to height meters. right is the side view. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails. For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use photo_load instead. A busy background is cut out by colour inside subject_px; trace it with outline_px when that fails.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `filepath` | string | yes |  | Path to the image file. |
| `axis` | one of `front`, `back`, `right`, `left`, `top`, `bottom` | yes |  | View the image was drawn or photographed from. |
| `name` | string |  |  | Reference name. Defaults to Ref_<axis>. |
| `height` | number |  | `1.0` | World height of the full image in meters (for top and bottom: its extent along Y). |
| `center` | [number, number, number] |  | `[0, 0, 0]` | World position of the image center. |
| `opacity` | number |  | `0.5` | Display opacity. |
| `camera_background` | boolean |  | `false` | Also add it as the background image of a matching orthographic camera. |
| `subject_px` | [number, number, number, number] |  |  | Where the subject is in the image, [x0, y0, x1, y1] in pixels from the top-left. Give it when the automatic box (silhouette.bbox_px) includes glow, shadow or text. |
| `outline_px` | list of [number, number] |  |  | The subject traced as a polygon, [[x, y], ...] in image pixels from the top-left (or a list of polygons for a subject in pieces). Overrides the automatic cut-out. 12-40 points is plenty; an empty list removes it. |

**Returns:** {reference, axis, image_size:[w,h], world_size:[w,h], center, silhouette:{extractable, method, coverage, bbox_px, aspect, parts, stray_fraction, bbox_world}, inventory_note, check}

**Example:**

```json
{"tool": "reference_load", "args": {"filepath": "refs/front.png", "axis": "front", "height": 1.2, "center": [0, 0, 0.6]}}
```

### reference_calibrate

Rescale a reference so a known measurement matches. Give two image pixels and the real distance between them, or omit the pixels to use the silhouette's full extent along measure_axis. Without target_length the size is estimated from category and recorded as an assumption. Check subject_px in the result against the picture: a wrong box means a wrong scale.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `reference` | string | yes |  | Reference name. |
| `target_length` | number |  |  | Real length in meters. |
| `pixel_a` | [number, number] |  |  | First image point [x, y], origin top-left. |
| `pixel_b` | [number, number] |  |  | Second image point [x, y]. |
| `measure_axis` | one of `vertical`, `horizontal` |  | `"vertical"` | Silhouette extent to use when no pixels are given. |
| `category` | string |  |  | Object category used to estimate a size when target_length is missing, e.g. chair, table, mug, car, human, door, bottle, sword, tree, house. |
| `ground` | boolean |  | `true` | For front, back and side views, move the image so the silhouette's bottom sits on Z=0 and its horizontal center on the axis. |
| `apply_to_all` | boolean |  | `false` | Apply the same meters-per-pixel scale to every loaded reference. |
| `subject_px` | [number, number, number, number] |  |  | Where the subject is in the image, [x0, y0, x1, y1] in pixels from the top-left. Give it when the automatic box (silhouette.bbox_px) includes glow, shadow or text. |
| `outline_px` | list of [number, number] |  |  | The subject traced as a polygon, [[x, y], ...] in image pixels from the top-left (or a list of polygons for a subject in pieces). Overrides the automatic cut-out. 12-40 points is plenty; an empty list removes it. |

**Returns:** {reference, meters_per_pixel, world_size:[w,h], center, measured_px, target_length, assumption, subject_px, subject_aspect, also_scaled:[names]}

**Example:**

```json
{"tool": "reference_calibrate", "args": {"reference": "Ref_front", "target_length": 0.9, "measure_axis": "vertical"}}
```

### subject_facts

Record what is really known about the thing being modelled before building it: its name, real width (X), depth (Y, front to back) and height (Z) in meters, and where the numbers came from. A single picture never shows all three dimensions, so look the missing ones up (maker's specifications, a manual, other photos) rather than inventing them; list any that are still guesses in guessed. get reports what is unknown and whether each loaded picture's proportions agree with the numbers. check compares the model's size with them.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `action` | one of `set`, `get`, `check` |  | `"get"` | set records facts, get reports them, check also measures the model against them. |
| `name` | string |  |  | What the subject is, as exactly as known (make and model). |
| `width` | number |  |  | Real size along X in meters. |
| `depth` | number |  |  | Real size along Y (front to back) in meters. For a side view this is the picture's horizontal size. |
| `height` | number |  |  | Real size along Z in meters. |
| `guessed` | list of string |  |  | Dimensions that are estimates, not looked up: any of width, depth, height. |
| `source` | string |  |  | Where the dimensions came from. |
| `notes` | string |  |  | Other facts worth keeping: cross-section shapes, materials, what the unseen sides look like. |
| `objects` | list of string |  |  | For check: objects to measure. Defaults to every visible mesh. |
| `tolerance` | number |  | `0.03` | For check: allowed relative error per dimension. |

**Returns:** {name, source, notes, dimensions:{width, depth, height}, guessed, unknown, pictures:[{reference, axis, shows, picture_aspect, facts_aspect, mismatch, warning}], not_shown_in_any_picture, todo, model_check:[{dimension, model, fact, error, ok, guessed}], model_matches}

**Example:**

```json
{"tool": "subject_facts", "args": {"action": "set", "name": "Office chair", "width": 0.62, "depth": 0.6, "height": 1.1, "source": "maker's specification sheet"}}
```

### reference_list

Inventory of loaded references: view, resolution, world size, whether a clean silhouette can be extracted, and which standard views are missing.

*read-only*

No arguments.

**Returns:** {references, photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}], photos:[{photo, filepath, image_size, camera_solved, pose, parts}]:[{reference, axis, filepath, image_size, world_size, center, silhouette_extractable, assumption}], missing_views:[names], notes:[text]}

**Example:**

```json
{"tool": "reference_list", "args": {}}
```

### reference_remove

Remove a loaded reference.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `reference` | string | yes |  | Reference name. |

**Returns:** {removed}

**Example:**

```json
{"tool": "reference_remove", "args": {"reference": "Ref_front"}}
```

### camera_preset

Create or update a camera for a standard view, framed to the given objects. Orthographic by default.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `view` | one of `front`, `back`, `right`, `left`, `top`, `bottom`, `three_quarter`, `three_quarter_back` | yes |  | View direction. |
| `objects` | list of string |  |  | Objects to frame. Defaults to all visible meshes. |
| `name` | string |  |  | Camera name. Defaults to Cam_<view>. |
| `orthographic` | boolean |  | `true` | Orthographic or perspective. |
| `margin` | number |  | `1.15` | Framing margin factor. |
| `set_active` | boolean |  | `true` | Make it the scene camera. |

**Returns:** {camera, view, location, ortho_scale, framed:{min,max}}

**Example:**

```json
{"tool": "camera_preset", "args": {"view": "three_quarter", "objects": ["Cube"]}}
```

### photo_load

Load an ordinary photograph as a reference: any angle, perspective, a busy or uneven background. It becomes a camera object holding the picture (look through it to see the photo behind the model). The subject is cut out automatically (transparency, a plain background, or colour segmentation inside subject_px) and a preview shows the cut. Use reference_load instead only for drawings or photos taken straight from the front, side or top. Next: block out the model at its real size, then photo_match_camera.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `filepath` | string | yes |  | Path to the photo. |
| `name` | string |  |  | Name for the photo. Default Photo_<file name>. |
| `subject_px` | [number, number, number, number] |  |  | Where the subject is, [x0, y0, x1, y1] in image pixels from the top-left. The cut-out stays inside it. |
| `outline_px` | list of [number, number] |  |  | The subject traced as a polygon, [[x, y], ...] in image pixels from the top-left (or a list of polygons for a subject in pieces). Overrides the automatic cut-out. 12-40 points is plenty; an empty list removes it. |
| `lens` | number |  |  | Focal length in mm (35 mm equivalent) when known: phones about 26, product shots 70-150. Default: solved by photo_match_camera. |

**Returns:** {photo, image_size, subject:{method, extractable, bbox_px, aspect, coverage}, preview, solved, next, warning}

**Example:**

```json
{"tool": "photo_load", "args": {"filepath": "C:/refs/kettle.jpg", "subject_px": [120, 80, 980, 900]}}
```

### photo_outline

Correct a photo's subject cut-out, and mark parts in it. subject_px limits the cut to a box; outline_px replaces it with a traced polygon. parts names regions of the photo by what they are ({"spout": [[x, y], ...], "handle": [...]}): photo_compare then scores each part against the objects named after it, and says how far to move or scale it. Returns a preview with the cut and the parts coloured in.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `photo` | string |  |  | Photo name (from photo_load). May be left out when only one photo is loaded. |
| `subject_px` | [number, number, number, number] |  |  | Where the subject is, [x0, y0, x1, y1] in image pixels from the top-left. The cut-out stays inside it. |
| `outline_px` | list of [number, number] |  |  | The subject traced as a polygon, [[x, y], ...] in image pixels from the top-left (or a list of polygons for a subject in pieces). Overrides the automatic cut-out. 12-40 points is plenty; an empty list removes it. |
| `parts` | object |  |  | Part name -> polygon [[x, y], ...] in image pixels. Name parts as the model's objects are named (a part matches every object whose name contains it). An empty polygon removes the part. |

**Returns:** {photo, changed, subject, parts:[{part, area_px, inside_subject}], preview}

**Example:**

```json
{"tool": "photo_outline", "args": {"photo": "Photo_kettle", "parts": {"spout": [[610, 300], [700, 260], [720, 290], [640, 360]]}}}
```

### photo_match_camera

Find where the camera stood when the photo was taken: yaw, pitch, roll, distance, lens and framing, by fitting the model's outline to the subject's outline (and to landmarks, when given). Needs a rough model at the real size first; the better the block-out, the better the camera, so solve again after big changes. Puts the photo's camera there and reports the pose in words. Outlines of near-symmetric objects match from opposite sides: check the result with photo_compare's ghost image, and pass view_hint, yaw or landmarks when it picked the wrong side.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `photo` | string |  |  | Photo name (from photo_load). May be left out when only one photo is loaded. |
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `view_hint` | one of `front`, `front_right`, `right`, `back_right`, `back`, `back_left`, `left`, `front_left` |  |  | Roughly where the camera was, named like the views (right = camera on the +X side; the model's front faces -Y). |
| `yaw` | number |  |  | Known camera yaw in degrees (0 = in front at -Y, 90 = on the +X side); searched +-12. |
| `pitch` | number |  |  | Known camera height angle in degrees (0 = level, 90 = straight down); searched +-6. |
| `lens` | number |  |  | Known focal length in mm; held fixed. |
| `landmarks` | list of object |  |  | Points you are sure of: [{"world": [x, y, z], "px": [x, y]}, ...] or {"object": name, "px": [x, y]} (the object's centre). Four or more pin the camera even when the outline is ambiguous. |
| `allow_below_floor` | boolean |  | `false` | Allow a camera lower than the model's lowest point (a photo taken from under a table, a hanging object). |
| `use_silhouette` | boolean |  | `true` | Fit the outline. false = landmarks only (needs 4 or more). |
| `landmark_weight` | number |  | `1.0` | How much landmarks count against the outline. |
| `part_weight` | number |  | `0.5` | How much parts marked with photo_outline count against the outline. Marked parts (a spout, a handle, a door) settle which side the photo was taken from. |
| `part_objects` | object |  |  | Part name -> object names, when the objects are not named after the parts. |
| `starts` | integer |  | `8` | Different starting angles refined. |
| `iterations` | integer |  | `140` | Refinement steps per start. |

**Returns:** {photo, pose:{yaw, pitch, roll, distance, lens, shift, target, fit_iou}, description, fit_iou, parts_used, ambiguous, landmark_error_px, warning, note}

**Example:**

```json
{"tool": "photo_match_camera", "args": {"photo": "Photo_kettle", "view_hint": "front_right"}}
```

### photo_compare

Compare the model with a photo through its solved camera: outline overlap (IoU), the largest mismatches with the object responsible, where they are in the world, how many meters are too much or missing, and the pixel box to look at in the photo; per-part placement and scale for parts marked with photo_outline. Writes the photo with the difference tinted on it, and a ghost image (the clay model laid over the photo) that shows wrong proportions, positions and angles inside the outline at a glance. silhouette_compare given a photo name does the same.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `photo` | string |  |  | Photo name (from photo_load). May be left out when only one photo is loaded. |
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `resolution` | integer |  | `512` | Long side of the comparison in pixels. |
| `max_regions` | integer |  | `6` | Mismatch regions to report. |
| `threshold` | number |  | `0.92` | IoU at which the photo counts as matched. |
| `ghost` | boolean |  | `true` | Also write the clay model over the photo. |
| `part_objects` | object |  |  | Part name -> object names, when the objects are not named after the parts. |
| `label` | string |  |  | Note stored with this iteration in the log. |
| `log` | boolean |  | `true` | Record this call in the iteration log (compare_history). |
| `filepath` | string |  |  | Overlay PNG path. |

**Returns:** {photo, iou, iteration, reached_threshold, flattened, done, regions:[{kind, area_fraction, photo_px, object, world, thickness_m, size_m, fix}], parts:[{part, objects, iou, move_m, move_length_m, scale, fix}], overlay, ghost, note, warning}

**Example:**

```json
{"tool": "photo_compare", "args": {"photo": "Photo_kettle"}}
```

### photo_fit

Fit the block-out to a photo automatically: moves and resizes each part (along X, Y and Z, keeping its shape) and refines the photo's camera, until the model's outline and its marked parts match the photo, while the overall size stays at the real size recorded with subject_facts. Use it once the parts exist and the camera is solved, before shaping details; then look at photo_compare's ghost and reshape what sizes and places cannot fix. Parts centred on the middle plane x = 0 stay centred.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `photo` | string |  |  | Photo name (from photo_load). May be left out when only one photo is loaded. |
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `lock` | list of string |  |  | Objects to leave where they are (already measured, or exact). |
| `sweeps` | integer |  | `3` | Passes over all parts. |
| `iterations` | integer |  | `60` | Refinement steps per part and pass. |
| `max_scale_change` | number |  | `1.8` | Largest factor a part may grow or shrink by along an axis. |
| `max_move` | number |  | `0.25` | Largest move of a part, as a share of the model's size. |
| `size_weight` | number |  | `1.0` | How firmly the overall size is held to the real size. |
| `refine_camera` | boolean |  | `true` | Refine the camera between passes. |
| `resolution` | integer |  | `192` | Long side of the comparison in pixels. |

**Returns:** {photo, applied, iou_before, iou_after, changes:[{object, scale, move_m}], camera, overall_size_held_to, size_source, note, warning}

**Example:**

```json
{"tool": "photo_fit", "args": {"photo": "Photo_kettle"}}
```

### photo_point

Turn picture pixels into world points and world points into pixels. For a solved photo, a pixel becomes a ray from the camera that lands on the model's surface (onto=model), the ground, the symmetry plane x=0, or any plane: use it to place a part where the photo shows it ("the handle starts at pixel 412, 230"). For an orthographic reference it gives the two world coordinates that view measures.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `photo` | string | yes |  | A photo (photo_load) or an orthographic reference (reference_load). |
| `px` | list of [number, number] |  |  | Pixels [x, y] from the top-left. |
| `world` | list of [number, number, number] |  |  | World points to project into the picture. |
| `onto` | one of `model`, `ground`, `symmetry`, `plane` |  | `"model"` | Where a photo pixel's ray lands. |
| `height` | number |  | `0.0` | onto=ground: height of the ground plane. |
| `plane` | object |  |  | onto=plane: {"point": [x, y, z], "normal": [x, y, z]}. |
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |

**Returns:** {photo, points:[{px, world, object, unknown_axis, in_frame, note}]}

**Example:**

```json
{"tool": "photo_point", "args": {"photo": "Photo_kettle", "px": [[412, 230]], "onto": "symmetry"}}
```

### line_compare

Compare the lines inside the outline between a picture and the model: creases, panel seams, steps, part boundaries, window and door edges. Lines are found in the picture and in a normals render of the model from the same view; the result lists picture lines the model lacks (with the object and world point to add them on) and model edges the picture does not show (a hard edge where the real surface is smooth, a seam in the wrong place). Works with a solved photo or an orthographic reference. Picture lines also come from colour changes, reflections and shadows, so look before cutting.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `reference` | string | yes |  | A solved photo or an orthographic reference. |
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `resolution` | integer |  | `512` | Long side in pixels. |
| `tolerance` | number |  | `0.012` | How far apart two lines may be and still match, as a share of the picture's long side. |
| `percentile` | number |  | `88.0` | Only picture edges stronger than this percentile inside the subject count as lines. |
| `max_regions` | integer |  | `8` | Missing lines to list. |
| `filepath` | string |  |  | Overlay PNG path. |

**Returns:** {reference, recall, precision, picture_lines_px, model_lines_px, tolerance_px, missing:[{picture_px, length_m, runs, object, world, fix}], extra:[...], overlay, note}

**Example:**

```json
{"tool": "line_compare", "args": {"reference": "Photo_kettle"}}
```

## Rendering and comparison

### render_view

Render the model offscreen and return the image. clay is best for judging form, normals for surface direction and dents, silhouette for outline, shaded for materials under light, albedo for textures and colours with no lighting.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `view` | one of `front`, `back`, `right`, `left`, `top`, `bottom`, `three_quarter`, `three_quarter_back` |  | `"three_quarter"` | Standard view to render, framed to the objects. Ignored when camera is given. |
| `camera` | string |  |  | Existing camera to render from. |
| `objects` | list of string |  |  | Objects to frame. Defaults to all visible meshes. |
| `isolate` | boolean |  | `false` | Hide everything except objects. |
| `mode` | one of `clay`, `shaded`, `silhouette`, `normals`, `albedo` |  | `"clay"` | Render style. albedo is the surface colour and textures with no lighting. |
| `resolution` | integer |  | `1024` | Long side in pixels. |
| `orthographic` | boolean |  | `true` | Orthographic view; set false for a perspective beauty shot. |
| `engine` | one of `auto`, `eevee`, `workbench`, `cycles` |  | `"auto"` | Render engine; auto falls back if one fails. |
| `filepath` | string |  |  | Output PNG path. Defaults to the session output folder. |

**Returns:** {filepath, view, mode, engine, resolution:[w,h], coverage, images:[filepath]}

**Example:**

```json
{"tool": "render_view", "args": {"view": "front", "objects": ["Cube"], "mode": "clay", "resolution": 256}}
```

### viewport_capture

Capture the 3D viewport as it is on screen, with wireframe overlay if wanted, to inspect topology. Needs Blender running with a window; in background mode it returns error code NO_GUI and render_view should be used.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `view` | one of `front`, `back`, `right`, `left`, `top`, `bottom`, `three_quarter`, `three_quarter_back` |  |  | Optionally snap the viewport to a standard view first. |
| `objects` | list of string |  |  | Objects to frame when view is given. |
| `shading` | one of `keep`, `solid`, `wireframe`, `material` |  | `"keep"` | Viewport shading. |
| `wireframe_overlay` | boolean |  | `false` | Draw mesh wires over the shading. |
| `resolution` | integer |  | `1024` | Long side in pixels. |
| `filepath` | string |  |  | Output PNG path. |

**Returns:** {filepath, resolution:[w,h], images:[filepath]}

**Example:**

```json
{"tool": "viewport_capture", "args": {"view": "three_quarter", "shading": "solid", "wireframe_overlay": true}}
```

### silhouette_compare

Render the model's silhouette from a reference's view, pixel-aligned with the reference, and score the overlap (IoU). Returns an overlay image (green match, red model-only, blue reference-only), the largest mismatch regions with world coordinates and a proposed fix, and the edge-by-edge extent difference. Each call is logged so convergence can be judged.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `reference` | string | yes |  | Reference name, or a photo name (compares through the photo's solved camera, as photo_compare). |
| `objects` | list of string |  |  | Objects that make up the model. Defaults to all visible meshes. |
| `resolution` | integer |  | `512` | Long side of the comparison in pixels. |
| `max_regions` | integer |  | `5` | Mismatch regions to report. |
| `threshold` | number |  | `0.92` | IoU at which the view counts as done. |
| `label` | string |  |  | Note stored with this iteration in the log. |
| `log` | boolean |  | `true` | Record this call in the iteration log. |
| `filepath` | string |  |  | Overlay PNG path. |

**Returns:** {reference, axis, iou, iteration, reached_threshold, flattened, done, areas:{reference_px, model_px, intersection_px, model_only_px, reference_only_px}, extents:{axes:[h,v], reference:{min,max}, model:{min,max}, delta:{left,right,bottom,top}}, regions:[{kind, area_px, area_fraction, center_world, bbox_world:{min,max}, fix}], overlay, images:[overlay]}

**Example:**

```json
{"tool": "silhouette_compare", "args": {"reference": "Ref_front", "objects": ["Cube"]}}
```

### compare_history

The IoU log of silhouette_compare calls per reference, with the convergence verdict. Use it to write the iteration log.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `reference` | string |  |  | Limit to one reference. |
| `clear` | boolean |  | `false` | Clear the log after reading. |

**Returns:** {history:{<reference>:[{iteration, iou, label, time}]}, verdict:{<reference>:{best, last, reached_threshold, flattened}}}

**Example:**

```json
{"tool": "compare_history", "args": {}}
```

### render_contact_sheet

Render several standard views into one grid image, for a final review or a turntable-style check.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to frame. Defaults to all visible meshes. |
| `views` | list of front/back/right/left/top/bottom/three_quarter/three_quarter_back |  | `["front", "right", "back", "left", "top", "three_quarter"]` | Views, in grid order (left to right, top to bottom). |
| `mode` | one of `clay`, `shaded`, `silhouette`, `normals`, `albedo` |  | `"clay"` | Render style. albedo is the surface colour and textures with no lighting. |
| `tile_resolution` | integer |  | `384` | Size of each tile. |
| `isolate` | boolean |  | `false` | Hide everything except objects. |
| `filepath` | string |  |  | Output PNG path. |

**Returns:** {filepath, views, grid:[cols,rows], images:[filepath]}

**Example:**

```json
{"tool": "render_contact_sheet", "args": {"objects": ["Cube"], "views": ["front", "right", "top", "three_quarter"], "tile_resolution": 128}}
```

### color_compare

Score how well the model's colours match a reference image, seen from the reference's direction with no lighting. Returns a 0-1 score, the worst-matching areas with the colour the reference has there, the 3D point on the surface and a ready texture_paint fix, plus a side-by-side overlay. Use after silhouette_compare says the shape matches.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `reference` | string | yes |  | A loaded, calibrated reference. |
| `objects` | list of string |  |  | Objects to compare. Defaults to all visible meshes. |
| `resolution` | integer |  | `256` | Long side of the comparison in pixels. |
| `grid` | integer |  | `6` | The view is split into grid x grid areas. |
| `tolerance` | number |  | `0.08` | Areas differing less than this (0-1) are not reported. |
| `max_regions` | integer |  | `8` | Most areas returned. |
| `threshold` | number |  | `0.9` | Score that counts as done. |
| `log` | boolean |  | `true` | Record this comparison in the history. |
| `label` | string |  |  | Note stored with the history entry. |
| `filepath` | string |  |  | Overlay PNG path. |

**Returns:** {reference, axis, score, mean_difference, iteration, history:[score], reached_threshold, flattened, done, compared_px, regions:[{difference, reference_rgb, model_rgb, plane_point, surface_point, object, size_m, fix}], overlay, images:[overlay], warning}

**Example:**

```json
{"tool": "color_compare", "args": {"reference": "Ref_front", "objects": ["Cube"]}}
```

### animation_contact_sheet

See motion: render several frames of the animation side by side in one image, in frame order left to right, top to bottom, and report how far each object moved between the first and last frame. Rigid-body motion is shown as simulated.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `frames` | list of integer |  |  | Frames to show. Defaults to 6 spread over the scene range. |
| `view` | one of `front`, `back`, `right`, `left`, `top`, `bottom`, `three_quarter`, `three_quarter_back` |  | `"front"` | View direction. |
| `objects` | list of string |  |  | Objects to frame. Defaults to all visible meshes. |
| `mode` | one of `clay`, `shaded`, `silhouette`, `normals`, `albedo` |  | `"clay"` | Render style. |
| `resolution` | integer |  | `256` | Pixels per tile. |
| `filepath` | string |  |  | Output PNG path. |

**Returns:** {filepath, frames, columns, rows, moved:{object: distance}, images:[filepath]}

**Example:**

```json
{"tool": "animation_contact_sheet", "args": {"frames": [1, 12, 24], "objects": ["Cube"]}}
```

### turntable

Make a seamless 360 degree turntable: the model (or the camera and lights) turns on a pivot at its base centre with linear motion, and the frame range leaves out the last frame so the loop has no hitch. preview renders a strip of frames to check it. Render the animation as a PNG sequence afterwards.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `seconds` | number |  | `6` | Length of one turn (6-12 s reads well). |
| `fps` | integer |  | `null` | Frames per second. Default: the scene's. |
| `start_frame` | integer |  | `1` | First frame. |
| `mode` | one of `object`, `camera` |  | `"object"` | object turns the model under fixed lights (highlights travel over it); camera orbits the camera and lights. |
| `direction` | one of `counterclockwise`, `clockwise` |  | `"counterclockwise"` | Turn direction seen from above. |
| `lights_follow` | boolean |  | `true` | In camera mode, turn the lights with the camera. |
| `preview` | boolean |  | `true` | Render a strip of frames. |
| `preview_frames` | integer |  | `6` | Frames in the preview strip. |
| `filepath` | string |  |  | Preview PNG path. |

**Returns:** {pivot, turned, skipped, frames, frame_range, fps, seconds, interpolation, mode, preview, next}

**Example:**

```json
{"tool": "turntable", "args": {"objects": ["Sneaker"], "seconds": 8}}
```

### breakdown_sheet

Make the portfolio breakdown sheet reviewers expect, in one picture: the beauty shot (through the scene camera), a clay render, the wireframe over the clay (edge flow), flat black silhouettes from the front, side and three-quarter at thumbnail size, unlit colour flats, the UV layout, a close-up of the busiest detail, a scale reference (a 1.75 m person, or a 10 cm ruler for small things) and a caption with triangles, vertices, objects, materials, size and textures. Showing only beauty renders hides the craft; this shows form, topology and materials apart.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `tile` | integer |  | `480` | Size of each panel in pixels. |
| `azimuth_deg` | number |  | `35` | Side the clay and wireframe panels look from. |
| `title` | string |  |  | Title in the caption. Default: the model's name. |
| `filepath` | string |  |  | Output PNG path. |

**Returns:** {filepath, images, tiles, triangles, vertices, objects, materials, dimensions, wire_edges_drawn, beauty_from}

**Example:**

```json
{"tool": "breakdown_sheet", "args": {"objects": ["Camera_Body", "Camera_Lens"]}}
```

### lookdev

Check the materials under three different lights side by side, as lookdev artists do: a studio softbox rig, a soft overcast sky and hard sun, with an 18% grey ball and a chrome ball for reference. Reports for each light how much of the model blows out to white, goes black or looks flat; a material tuned under one light often breaks under another.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `resolution` | integer |  | `360` | Size of each panel. |
| `balls` | boolean |  | `true` | Add the grey and chrome reference balls. |
| `engine` | one of `auto`, `eevee`, `cycles` |  | `"auto"` | Render engine. |
| `filepath` | string |  |  | Output PNG path. |

**Returns:** {filepath, images, lights:[{light, subject_median, clipped, crushed, contrast_p90_p10}], issues, passed, consistency, note}

**Example:**

```json
{"tool": "lookdev", "args": {"objects": ["Kettle"]}}
```

## Checkpoints and log

### checkpoint

Save a named restore point. Every mutating tool also saves one automatically before it runs; at most 50 are kept.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `label` | string |  | `"manual"` | Label for the checkpoint. |
| `objects` | list of string |  |  | Objects to snapshot. Defaults to every object in the scene. |

**Returns:** {checkpoint_id, label, objects:[names], kept}

**Example:**

```json
{"tool": "checkpoint", "args": {"label": "before bevels"}}
```

### restore

Return the snapshotted objects to a checkpoint exactly: mesh, transforms, modifiers, materials, parenting. Objects created after the checkpoint are removed and deleted ones come back.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `checkpoint_id` | integer |  |  | Checkpoint to restore. Defaults to the most recent. |
| `remove_new_objects` | boolean |  | `true` | Remove objects created after the checkpoint. |

**Returns:** {checkpoint_id, label, restored:[names], removed:[names], recreated:[names]}

**Example:**

```json
{"tool": "restore", "args": {}}
```

### checkpoint_list

List the stored checkpoints, newest last.

*read-only*

No arguments.

**Returns:** {checkpoints:[{checkpoint_id, label, auto, objects:[names], time}], max}

**Example:**

```json
{"tool": "checkpoint_list", "args": {}}
```

### tool_log

The most recent tool calls with arguments, outcome and duration.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `limit` | integer |  | `20` | Number of calls. |

**Returns:** {calls:[{tool, args, ok, error, duration_ms, time}]}

**Example:**

```json
{"tool": "tool_log", "args": {"limit": 5}}
```

## Files

### save_blend

Save the scene to a .blend file. If the file already exists a timestamped copy is written to backups/ first.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `filepath` | string |  |  | Target .blend path. Defaults to the currently open file. |

**Returns:** {filepath, backup, size_bytes, textures_packed:[names]}

**Example:**

```json
{"tool": "save_blend", "args": {"filepath": "out/scene.blend"}}
```

### export_model

Export objects to glTF (.glb/.gltf), FBX, OBJ or STL, chosen by file extension. An existing file is copied to backups/ first.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `filepath` | string | yes |  | Target path with extension. |
| `objects` | list of string |  |  | Objects to export. Defaults to all visible meshes. |
| `apply_modifiers` | boolean |  | `true` | Export with modifiers applied. |
| `allow_issues` | boolean |  | `false` | Export even when critical issues remain (inward normals, unapplied scale, zero-area faces). |

**Returns:** {filepath, format, objects:[names], backup (copy of the file that was overwritten, or null), scene_backup (.blend of the scene saved before exporting), size_bytes}

**Example:**

```json
{"tool": "export_model", "args": {"filepath": "out/model.glb", "objects": ["Cube"]}}
```

### render_final

Render the scene through its camera with its own lights and materials and write the result: one image, or with animation a numbered image sequence or an MP4. An existing file is copied to backups/ first. For a presentation picture of a model prefer studio_shot (backdrop, lights, framing, exposure in one call). Use render_view for quick looks while working.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `filepath` | string | yes |  | Output path: .png, .jpg, .exr, or .mp4 (animation only). For an image sequence, frame numbers are added before the extension. |
| `frame` | integer |  |  | Frame to render. Defaults to the current frame. |
| `animation` | boolean |  | `false` | Render frame_start to frame_end. |
| `frame_start` | integer |  |  | First frame. Defaults to the scene's. |
| `frame_end` | integer |  |  | Last frame. Defaults to the scene's. |
| `camera` | string |  |  | Camera to use. Defaults to the scene camera. |
| `auto_exposure` | boolean |  | `true` | For a single PNG: if the picture comes out blown out or very dark, correct the scene's exposure and render again (a few times at most). The result's picture field reports clipped and black fractions. |
| `auto_background` | boolean |  | `true` | For a single PNG: if over 30% of the picture is black or near-black because the world is, set the world to a neutral grey and render again. The result's picture.background_changed says so. |

**Returns:** {filepath | files:[paths], frames, engine, resolution, backup, seconds, images:[first path]}

**Example:**

```json
{"tool": "render_final", "args": {"filepath": "out/render.png"}}
```

### import_model

Bring a model file into the scene: glTF/GLB, FBX, OBJ, STL, PLY, or objects from another .blend. Reports what arrived and its size, since imports come in at arbitrary scale.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `filepath` | string | yes |  | File to import. |
| `scale_to_height` | number |  |  | Uniformly scale the import so it is this tall in meters. |
| `on_ground` | boolean |  | `false` | Move the import so it rests on z=0. |

**Returns:** {filepath, format, objects:[names], bounds:{min,max,dimensions}}

**Example:**

```json
{"tool": "import_model", "args": {"filepath": "assets/chair.glb"}}
```

### lod_generate

Make lighter level-of-detail copies for games (default 50%, 25% and 10% of the triangles), named <name>_LOD1, _LOD2... in their own hidden collection, with the surface error of each measured so a LOD that breaks the outline shows up.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `ratios` | list of number |  | `[0.5, 0.25, 0.1]` | Triangle share of each LOD. |
| `collection` | string |  |  | Collection for the copies. Default LODs. |
| `hide` | boolean |  | `true` | Hide the copies in the viewport. |

**Returns:** {objects:[{object, lods:[{lod, object, ratio, triangles, surface_error_share}]}], collection, worst_surface_error_share, warning, note}

**Example:**

```json
{"tool": "lod_generate", "args": {"objects": ["Barrel"]}}
```

### collision_generate

Make simple collision for game engines: a convex hull around each object (or each separate part, or a box), kept under the engines' vertex limit, named UCX_<name>_00 so Unreal and most importers read it as collision, shown as wire and hidden from renders.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `shape` | one of `convex`, `per_part`, `box` |  | `"convex"` | convex hull of the whole object, per_part (a hull for each separate piece), or box. |
| `max_vertices` | integer |  | `64` | Most vertices per hull (engines allow up to 255). |
| `max_hulls` | integer |  | `16` | Most hulls per object for per_part. |

**Returns:** {hulls:[{object, for, vertices, faces}], count, note}

**Example:**

```json
{"tool": "collision_generate", "args": {"objects": ["Crate"], "shape": "convex"}}
```

### asset_card

Write the short readme a finished asset ships with (Markdown, beside the .blend or in the output folder): size, triangles per mesh, materials, textures with their format and video memory, LODs, collision, sockets, pivot, units for the engine, the rig, texel density, and the open items delivery_check still finds. Returns the text too.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `name` | string |  | `null` | Asset name for the title. Default: its collection or biggest object. |
| `purpose` | string |  | `null` | One line on what it is and where it is used. |
| `target` | one of `render`, `game`, `marketplace`, `web` |  | `"game"` | Destination, as in delivery_check. |
| `engine` | one of `unreal`, `unity`, `godot`, `gltf` |  | `null` | unreal, unity, godot or gltf. |
| `category` | string |  |  | What the model is (chair, mug, car, door, sword, person...), to compare with real sizes. Default: read from subject_facts, the requirements, collection and object names. |
| `budget` | integer |  | `null` | Triangle budget from the brief, shown next to the actual count. |
| `notes` | string |  | `null` | Known limitations or anything the next artist should know. |
| `filepath` | string |  | `null` | Where to write the .md. Default: <name>_README.md beside the .blend. |

**Returns:** {filepath, title, triangles, materials, texture_memory_mb, lods, collision, sockets, open_items, text}

**Example:**

```json
{"tool": "asset_card", "args": {"objects": ["SM_Crate"], "purpose": "Climbable cover crate, 100 cm, one socket on top.", "engine": "unreal"}}
```

## Textures

### texture_create

Create a blank texture image and, when object is given, plug it into that object's material (a material is made if there is none). Do this after uv_unwrap; then paint with texture_fill, texture_paint and texture_project.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string | yes |  | Name of the new image. |
| `width` | integer |  | `1024` | Width in pixels. |
| `height` | integer |  |  | Height in pixels. Defaults to width. |
| `color` | list of number |  | `[0.5, 0.5, 0.5, 1.0]` | Starting colour. RGB 0-1 as seen on screen (a hex colour divided by 255). |
| `object` | string |  |  | Mesh object to give the texture to. |
| `channel` | one of `base_color`, `roughness`, `metallic`, `normal`, `emission`, `alpha`, `ao` |  | `"base_color"` | Material channel the image drives. |
| `pixel_art` | boolean |  | `false` | Show hard pixels (nearest filtering) instead of smooth ones. |

**Returns:** {image, size:[w,h], assigned:{object, material, channel, material_created}|null, texel_size_m, uv_coverage, notes:[text]}

**Example:**

```json
{"tool": "texture_create", "args": {"name": "Crate_Color", "width": 256, "object": "Cube", "color": [0.4, 0.3, 0.2]}}
```

### material_set_texture

Plug an image (a texture made here, or an image file such as a PBR map) into one channel of a material. Roughness, metallic, normal and ao maps are set to non-colour data automatically; a normal map gets its Normal Map node.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `material` | string | yes |  | Material name. |
| `channel` | one of `base_color`, `roughness`, `metallic`, `normal`, `emission`, `alpha`, `ao` | yes |  | Channel to drive. |
| `image` | string |  |  | Name of a texture already in Blender. |
| `filepath` | string |  |  | Image file to load instead. |
| `interpolation` | one of `linear`, `closest` |  | `"linear"` | Texture filtering; closest gives hard pixels. |
| `uv_scale` | [number, number] |  | `[1.0, 1.0]` | Repeat the image this many times across the UVs. |
| `strength` | number |  | `1.0` | Normal map strength, emission strength, or ao amount. |

**Returns:** {material, channel, image, size, colorspace, interpolation}

**Example:**

```json
{"tool": "material_set_texture", "args": {"material": "Crate", "channel": "roughness", "image": "Crate_Rough"}}
```

### material_procedural

Build a procedural material: a pattern (noise, voronoi, wave, brick, checker, gradient, magic) coloured through a ramp of your colours, with optional roughness variation and bump. Needs no UVs when coordinates=object. Shows in shaded renders; bake it with texture_bake to turn it into an image.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `material` | string | yes |  | Material name; created or rebuilt. |
| `pattern` | one of `noise`, `voronoi`, `wave`, `brick`, `checker`, `gradient`, `magic` | yes |  | Pattern. |
| `colors` | list of [number, number, number] | yes |  | Two or more colours, as seen on screen, spread across the pattern from its low to its high values. |
| `scale` | number |  | `5.0` | Pattern repeats per meter (object coordinates) or per UV square. |
| `detail` | number |  | `2.0` | Fine detail for noise and wave. |
| `distortion` | number |  | `0.0` | Warp for noise and wave. |
| `roughness` | number |  | `0.5` | Roughness. |
| `roughness_range` | [number, number] |  |  | Roughness from the pattern's low to high values, instead of one roughness. |
| `metallic` | number |  | `0.0` | Metallic. |
| `bump` | number |  | `0.0` | Bump strength driven by the pattern; 0 is off. |
| `coordinates` | one of `object`, `uv`, `generated` |  | `"object"` | Where the pattern is anchored. |
| `object` | string |  |  | Mesh object to assign the material to. |

**Returns:** {material, created, pattern, assigned_to, note}

**Example:**

```json
{"tool": "material_procedural", "args": {"material": "Stone", "pattern": "noise", "colors": [[0.3, 0.3, 0.32], [0.6, 0.58, 0.55]], "bump": 0.3}}
```

### texture_paint

Paint a brush stroke onto a texture through world-space points on the surface. The stroke is a soft tube around the path; only the side of the surface the points are on is painted unless through is set. Works in a background Blender. With a PBR set (pbr_create) one call can write colour, roughness, metallic and height together.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `image` | string |  |  | Texture to change. Defaults to the object's base colour texture. |
| `points` | list of [number, number, number] | yes |  | Stroke path in world space, on or near the surface. One point paints a dot. |
| `color` | list of number |  |  | Paint colour. RGB 0-1 as seen on screen (a hex colour divided by 255). Optional when painting only roughness, metallic or height. |
| `radius` | number |  | `0.02` | Brush radius in meters. |
| `hardness` | number |  | `0.5` | 0 is a soft edge, 1 a hard edge. |
| `strength` | number |  | `1.0` | Opacity of the stroke. |
| `blend` | one of `mix`, `multiply`, `add` |  | `"mix"` | How the colour is applied. |
| `through` | boolean |  | `false` | Paint every surface inside the brush, including back faces. |
| `margin` | integer |  | `4` | Pixels the paint is grown past UV island edges, to hide seams. |
| `roughness` | number |  |  | PBR: also write this roughness where the paint goes (0 mirror-smooth, 1 matte). Needs pbr_create. |
| `metallic` | number |  |  | PBR: also write this metallic value (1 bare metal, 0 everything else). Needs pbr_create. |
| `height` | number |  |  | PBR: also write this height (0.5 is the surface, lower is a dent or groove, higher a bump). The normal map is rebuilt from the height map. Needs pbr_create. |

**Returns:** {object, image, channels, texels_painted, surface_fraction, bbox_world:{min,max}}

**Example:**

```json
{"tool": "texture_paint", "args": {"object": "Cube", "points": [[0, -1, 0.2], [0.4, -1, 0.2]], "color": [0.9, 0.1, 0.1], "radius": 0.15}}
```

### texture_fill

Fill part of a texture chosen in 3D: everything, the selected faces, a material slot, faces pointing one way, or a world-space box. Optional gradient along an axis and noise for natural variation. With a PBR set (pbr_create) one call can write colour, roughness, metallic and height together.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `image` | string |  |  | Texture to change. Defaults to the object's base colour texture. |
| `color` | list of number |  |  | Fill colour. RGB 0-1 as seen on screen (a hex colour divided by 255). Optional when painting only roughness, metallic or height. |
| `where` | one of `all`, `selected_faces`, `material_slot`, `normal_direction`, `box` |  | `"all"` | Which part of the surface. |
| `slot` | integer |  |  | Material slot for where=material_slot. |
| `direction` | [number, number, number] |  |  | World direction for where=normal_direction, e.g. [0,0,1] for faces pointing up. |
| `angle_deg` | number |  | `45.0` | Faces within this angle of direction are filled. |
| `box_min` | [number, number, number] |  |  | Lower corner for where=box. |
| `box_max` | [number, number, number] |  |  | Upper corner for where=box. |
| `color_b` | list of number |  |  | Second colour: makes a gradient from color to color_b. RGB 0-1 as seen on screen (a hex colour divided by 255). |
| `gradient_axis` | one of `x`, `y`, `z` |  | `"z"` | World axis of the gradient. |
| `gradient_range` | [number, number] |  |  | World coordinates where the gradient starts and ends. Defaults to the filled area's extent. |
| `noise` | number |  | `0.0` | Brightness variation, 0 to 1. |
| `noise_scale` | number |  | `0.1` | Size of the noise blotches in meters. |
| `opacity` | number |  | `1.0` | Opacity of the fill. |
| `blend` | one of `mix`, `multiply`, `add` |  | `"mix"` | How the colour is applied. |
| `margin` | integer |  | `4` | Pixels the paint is grown past UV island edges. |
| `roughness` | number |  |  | PBR: also write this roughness where the paint goes (0 mirror-smooth, 1 matte). Needs pbr_create. |
| `metallic` | number |  |  | PBR: also write this metallic value (1 bare metal, 0 everything else). Needs pbr_create. |
| `height` | number |  |  | PBR: also write this height (0.5 is the surface, lower is a dent or groove, higher a bump). The normal map is rebuilt from the height map. Needs pbr_create. |
| `feather` | number |  |  | Softness of the filled region's edge in texels. Default: 1/256 of the texture width (4 at 1024), which hides pixel steps. 0 for a hard edge. |

**Returns:** {object, image, channels, texels_filled, surface_fraction, bbox_world:{min,max}}

**Example:**

```json
{"tool": "texture_fill", "args": {"object": "Cube", "color": [0.2, 0.5, 0.2], "where": "normal_direction", "direction": [0, 0, 1]}}
```

### texture_project

Project a reference image onto the texture from the direction the reference was taken, like a slide projector. Only surfaces that face that view and are not hidden behind other geometry are painted. Project front, side and top references in turn to texture a model from photos or drawings.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `image` | string |  |  | Texture to change. Defaults to the object's base colour texture. |
| `reference` | string |  |  | A loaded reference, or a photo with a solved camera (photo_match_camera): its colours are projected through the camera that took it, onto the surfaces the photo sees. |
| `filepath` | string |  |  | Or: an image file, stretched over the object's extent as seen from view. |
| `view` | one of `front`, `back`, `right`, `left`, `top`, `bottom`, `three_quarter`, `three_quarter_back` |  |  | View the image file is seen from; needed with filepath. |
| `use_silhouette` | boolean |  | `true` | Only project the subject of the reference, not its background. |
| `facing_limit_deg` | number |  | `75.0` | Surfaces turned further than this from the view are left alone. |
| `occlusion` | boolean |  | `true` | Skip surfaces hidden behind other geometry. |
| `opacity` | number |  | `1.0` | Opacity. |
| `margin` | integer |  | `4` | Pixels the paint is grown past UV island edges. |

**Returns:** {object, image, source, texels_projected, surface_fraction, note}

**Example:**

```json
{"tool": "texture_project", "args": {"object": "Cube", "filepath": "refs/front.png", "view": "front"}}
```

### texture_adjust

Change a whole texture: brightness, contrast, saturation, hue, gamma, blur, pixelate, reduce to a palette, posterize, invert. Pixelate plus palette gives a low-resolution retro look.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `image` | string | yes |  | Texture name. |
| `brightness` | number |  | `0.0` | Added to every channel. |
| `contrast` | number |  | `1.0` | 1 is unchanged. |
| `saturation` | number |  | `1.0` | 1 is unchanged, 0 is grey. |
| `hue_shift_deg` | number |  | `0.0` | Rotate hues. |
| `gamma` | number |  | `1.0` | 1 is unchanged; above 1 brightens midtones. |
| `blur` | integer |  | `0` | Box blur radius in pixels. |
| `pixelate` | integer |  | `0` | Block size in pixels; 0 or 1 is off. |
| `palette` | integer |  | `0` | Reduce to this many colours; 0 is off. |
| `posterize` | integer |  | `0` | Levels per channel; 0 is off. |
| `invert` | boolean |  | `false` | Invert colours. |

**Returns:** {image, applied:[text]}

**Example:**

```json
{"tool": "texture_adjust", "args": {"image": "Crate_Color", "pixelate": 8, "palette": 12}}
```

### texture_inspect

Look at a texture: saves a preview PNG (with the UV layout drawn over it when object is given) and reports its colours, whether it is still one flat colour, whether it is saved, and UV quality: coverage, overlap, texel density and stretch.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object whose UVs and texture to inspect. |
| `image` | string |  |  | Texture name. Defaults to the object's base colour texture. |
| `uv_overlay` | boolean |  | `true` | Draw the UV wireframe over the preview. |
| `resolution` | integer |  | `512` | Long side of the preview. |
| `filepath` | string |  |  | Output PNG path. Defaults to the session output folder. |

**Returns:** {image, size, mean_color, distinct_colors, is_flat, saved, colorspace, object, uv:{coverage, overlap_fraction, out_of_bounds_loops, texel_density_px_per_m:{min,median,max}, stretch_ratio, unmapped_triangles}, texel_size_m, filepath, images:[filepath]}

**Example:**

```json
{"tool": "texture_inspect", "args": {"object": "Cube"}}
```

### texture_save

Keep a painted texture: write it to a PNG file (an existing file is copied to backups/ first), or with no filepath pack it inside the .blend. Textures that were never saved are also packed automatically by save_blend.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `image` | string | yes |  | Texture name. |
| `filepath` | string |  |  | Target PNG path. Omit to pack into the .blend. |

**Returns:** {image, filepath, backup, packed, size_bytes}

**Example:**

```json
{"tool": "texture_save", "args": {"image": "Crate_Color", "filepath": "out/crate_color.png"}}
```

### texture_bake

Bake lighting or surface detail into a texture with Cycles: ambient occlusion, a normal map from high-poly objects onto a low-poly one, or a material's colour, roughness or emission. A normal bake from high_poly also darkens the creases in the object's colour texture (cavity) so the detail shows at render size, and reports how much detail arrived.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object that receives the bake; needs UVs. Defaults to the active object. |
| `type` | one of `color`, `ao`, `normal`, `roughness`, `emission`, `combined` |  | `"ao"` | What to bake. |
| `image` | string |  |  | Image to bake into; created if missing. Defaults to <object>_<type>. |
| `size` | integer |  | `1024` | Size of a new image in pixels. |
| `samples` | integer |  | `16` | Cycles samples. |
| `margin` | integer |  | `8` | Pixels of bleed around UV islands. |
| `high_poly` | list of string |  |  | High-detail objects to bake from onto object (for normal maps and detail transfer). |
| `cage_extrusion` | number |  | `0.05` | How far outward rays start when baking from high_poly, in meters. |
| `connect` | boolean |  | `true` | Plug the result into the object's material. |
| `strength` | number |  | `1.0` | Normal bakes: how strongly the normal map bends the light. Raise to 1.5-2 for shallow detail. |
| `cavity` | number |  |  | Normal bakes: how much to darken creases and grooves in the colour, roughness and AO textures, 0-1. Default 0.6 when baking from high_poly, else 0. |

**Returns:** {object, image, type, size, connected, mean_color, seconds; normal bakes add detail, cavity:{amount, covered_fraction, darkened}, warning}

**Example:**

```json
{"tool": "texture_bake", "args": {"object": "Cube", "type": "ao", "size": 128, "samples": 4}}
```

### pbr_generate

Generate a complete, seamlessly tiling PBR material: base colour, roughness, metallic, height, normal and ambient-occlusion maps that agree with each other, wired into a material. Patterns: bricks, tiles, planks, stone, concrete, metal_plates, rusty_metal, fabric. Works in a background Blender; the same seed gives the same texture.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `pattern` | one of `bricks`, `tiles`, `planks`, `stone`, `concrete`, `metal_plates`, `rusty_metal`, `fabric` | yes |  | Surface type. |
| `name` | string |  |  | Name of the material and prefix of its images. Defaults to the pattern name. |
| `size` | one of `64`, `128`, `256`, `512`, `1024`, `2048` |  | `512` | Pixels per side. |
| `colors` | list of [number, number, number] |  |  | Main and secondary colour as seen on screen (e.g. brick and mortar, wood dark and light, steel and rust). Defaults suit the pattern. |
| `scale` | integer |  |  | Pattern repeats across the texture (e.g. bricks per row). Defaults suit the pattern. |
| `seed` | integer |  | `0` | Random seed. |
| `normal_strength` | number |  |  | Depth of the surface relief in the normal map. Defaults suit the pattern. |
| `roughness_offset` | number |  |  | Shift the whole roughness map, e.g. -0.3 for a wet or polished look. |
| `uv_scale` | [number, number] |  | `[1.0, 1.0]` | How many times the texture repeats across the UV square. |
| `pixel_art` | boolean |  | `false` | Hard pixels instead of smooth filtering. |
| `object` | string |  |  | Mesh object to assign the material to. |

**Returns:** {material, pattern, size, tileable, seed, maps:{base_color, roughness, metallic, height, ao, normal}, assigned_to, stats, note}

**Example:**

```json
{"tool": "pbr_generate", "args": {"pattern": "bricks", "object": "Wall", "size": 512, "uv_scale": [2, 2]}}
```

### pbr_create

Give an object a paintable PBR set: roughness, metallic, height, normal and AO maps beside its colour texture (which is kept, or created), all one size and wired into its material. After this, texture_fill and texture_paint accept roughness, metallic and height.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `name` | string |  |  | Prefix for the new images. Defaults to the object name. |
| `size` | one of `64`, `128`, `256`, `512`, `1024`, `2048` |  | `512` | Pixels per side when there is no colour texture yet; otherwise the colour texture's size is used. |
| `color` | [number, number, number] |  | `[0.6, 0.6, 0.6]` | Starting colour when a colour texture is created. |
| `roughness` | number |  | `0.6` | Starting roughness. |
| `metallic` | number |  | `0.0` | Starting metallic. |
| `normal_strength` | number |  | `1.0` | How strongly painted height shows in the normal map. |
| `pixel_art` | boolean |  | `false` | Hard pixels instead of smooth filtering. |

**Returns:** {object, material, size, maps, kept, created, paint_with, note}

**Example:**

```json
{"tool": "pbr_create", "args": {"object": "Crate", "roughness": 0.7}}
```

### texture_height_to_normal

Build a tangent-space normal map from a height (bump) image, and optionally connect it to a material. OpenGL convention (green up), which Blender and glTF use.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `height` | string | yes |  | Height image name: white is high, black is low. |
| `normal` | string |  |  | Name for the normal map. Defaults to the height name with Normal. |
| `strength` | number |  | `1.0` | Depth of the relief. |
| `tileable` | boolean |  | `false` | Treat the image as wrapping at its edges. |
| `invert` | boolean |  | `false` | Swap high and low. |
| `material` | string |  |  | Material to connect the normal map to. |

**Returns:** {height, normal, size, connected, flatness}

**Example:**

```json
{"tool": "texture_height_to_normal", "args": {"height": "Wall_Height", "strength": 1.5, "material": "Wall"}}
```

### pbr_inspect

Check a PBR material and show it: which maps exist, colour spaces, plausible colour range, roughness variation, metallic that is cleanly 0 or 1, a valid normal map, seamless tiling. Returns a picture with every map in a row and the material on a lit sphere.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `material` | string |  |  | Material name. Defaults to the first material of object. |
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `tileable` | boolean |  | `false` | Also test that the maps tile without seams (always tested for pbr_generate materials). |
| `repeat` | number |  | `1.0` | Texture repeats on the preview sphere. |
| `tile` | integer |  | `192` | Pixel size of each map in the picture. |
| `filepath` | string |  |  | Where to write the picture. Defaults to the output folder. |

**Returns:** {material, maps, size, ok, checks:[{check, status, detail, fix}], seam_ratio, sheet_order, filepath, images, note}

**Example:**

```json
{"tool": "pbr_inspect", "args": {"material": "Bricks"}}
```

### pbr_export

Write a material's PBR maps to PNG files for a game engine or another program: <prefix>_BaseColor, _Normal, _Height and either separate _Roughness, _Metallic, _AO or one packed _ORM (AO in red, roughness in green, metallic in blue: the glTF and Unreal layout). Existing files are copied to backups/ first.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `material` | string |  |  | Material name. Defaults to the first material of object. |
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `directory` | string | yes |  | Folder to write into; created if missing. |
| `prefix` | string |  |  | File name prefix. Defaults to the material name. |
| `packing` | one of `separate`, `orm` |  | `"separate"` | Separate grey maps, or one packed ORM image. |
| `normal_format` | one of `opengl`, `directx` |  | `"opengl"` | opengl for Blender, glTF, Unity, Godot; directx for Unreal (green flipped). |

**Returns:** {material, directory, files:{label: path}, backups, packing, normal_format, note}

**Example:**

```json
{"tool": "pbr_export", "args": {"material": "Bricks", "directory": "out/bricks", "packing": "orm"}}
```

### blood_paint

Paint blood into an object's PBR set as texture artists build it: one of three states (wet: bright to dark red #910000-#770000, glossy, roughness 0.05-0.15, raised with a meniscus; tacky: dark red-brown, semi-gloss; dry: brown to near-black, matte, cracked, with a darker tide mark where solids collect), on a surface that takes it its own way (skin holds a film, cloth soaks it darker with a soft wicking edge and a lighter halo, polished metal beads it glossy, stone and ground absorb it with a fuzzy edge and throw secondary droplets). Patterns follow a cause: drop (4-6 mm), drip (runs downhill over the surface and beads at the end), pool (lobed, dark rim), spatter (ellipses whose length is 1/sin of the impact angle, tails pointing the way they travelled, fine mist near the source), spray (arterial pulses along an arc), smear and wipe (streaks along the motion; a wipe leaves a thin film with a clean band), trail (drops spaced along a path). Writes colour, roughness, metallic 0 and height together; makes UVs and a PBR set if the object has none.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `points` | list of [number, number, number] | yes |  | World positions on or near the surface (they are snapped to it). |
| `pattern` | one of `drop`, `drip`, `pool`, `spatter`, `spray`, `smear`, `wipe`, `trail` |  | `"drop"` | drop: one drop per point. drip: runs from each point down the surface. pool: centred on the first point. spatter: the first point is where it struck (direction: the way it flew). spray, smear, wipe, trail: the points are a path along the motion. |
| `state` | one of `wet`, `tacky`, `dry` |  | `"wet"` | wet: fresh, glossy. tacky: tens of minutes, dark red-brown. dry: hours, brown-black, cracked. |
| `surface` | one of `auto`, `skin`, `cloth`, `metal`, `glass`, `stone`, `ground`, `wood`, `hard` |  | `"auto"` | How the surface takes blood. auto reads the object and material names (metallic 1 counts as metal). |
| `size` | number |  |  | In meters: drop radius (drop, trail, spray; default 2.5 mm), drip width (3 mm), pool radius (0.12), spatter field radius (0.25), smear or wipe width (0.04 / 0.03). |
| `direction` | [number, number, number] |  |  | spatter and spray: the direction the blood travelled. Default: spatter spreads all round. |
| `length` | number |  | `0.08` | drip: how far it runs down, in meters (it stops where the surface levels out). |
| `count` | integer |  | `40` | spatter: number of drops (mist is added separately). |
| `spacing` | number |  |  | trail: distance between drops. Default: 0.7 m on the ground (stride length), else the path / 12. |
| `amount` | number |  | `1.0` | Opacity of the blood, 0-1. |
| `seed` | integer |  | `1` | Random seed: the same seed paints the same marks. |
| `texture_size` | one of `512`, `1024`, `2048` |  | `2048` | Size of the PBR set made when the object has none (UVs are made too). An existing set keeps its size. |

**Returns:** {object, texels, surface_fraction, area_cm2, texture_size, texel_mm, maps:{channel: image}, made_uvs, made_pbr_set, pattern, state, surface, drops, size, roughness, runs, source, spacing, read_it, warning}

**Example:**

```json
{"tool": "blood_paint", "args": {"object": "Blade", "points": [[0.02, 0, 0.35]], "pattern": "drip", "state": "tacky", "length": 0.12}}
```

### wound_paint

Paint a wound, bruise, burn or scar into an object's PBR set with the anatomy that makes it read. Cuts are holes through named layers: a pale epidermis edge (0.05-1.5 mm, does not bleed), pink-red dermis, yellow lobulated fat, a white glistening fascia, dark red striated muscle, ivory bone; the colour at each texel is the layer at that depth, so the wall shows the bands, with a raised red rim, a wet glossy floor, blood pooled at the lowest point and, once the dermis is reached, a run of blood down the skin. Shapes follow the weapon: cut (tapered both ends, deepest where the blade entered), stab (a slit with a bruise at the hilt line), chop (wide, crushed and bruised edges, into bone), tear (ragged, with skin bridges), bite (two arcs of punctures), graze (parallel scratches, epidermis gone). bruise follows the clinical colour sequence by age (red, blue-violet, purple, green, yellow, fading), diffuse with no sharp line. burn by degree (1 red and dry, 2 glossy blisters, 3 blotchy red and white, 4 black char with cracks and soot). scar by age (clot, inflammation, granulation, remodelling, mature): no pores inside (the height is smoothed), lower roughness, a pale centre and a red rim while new.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `points` | list of [number, number, number] | yes |  | The wound's path on the surface, from where the blade entered to where it left (one point: a short wound across it, or the centre of a bite, bruise or burn). |
| `kind` | one of `cut`, `stab`, `chop`, `tear`, `bite`, `graze`, `bruise`, `burn`, `scar` |  | `"cut"` | What made it. |
| `width` | number |  |  | Width in meters (cut 5 mm, stab 4, chop 12, tear 9, graze 30, scar 5; bite, bruise, burn: diameter 45, 60, 50 mm). |
| `depth` | number |  |  | Depth in meters (cut 6 mm, stab 40, chop 40, tear 8, bite 4, graze 0.6). scar: a depression; negative for a raised ridge. |
| `length` | number |  |  | With one point: the wound's length (stab default 20 mm). |
| `direction` | [number, number, number] |  |  | With one point: the direction the wound runs (stab, cut) or the jaw axis (bite). Default: across the slope. |
| `age_days` | number |  |  | bruise (default 1), scar (default 400: mature) and blood colour; a fresh cut is 0. |
| `burn_degree` | integer |  | `2` | burn: 1 superficial, 2 blisters, 3 deep dermal, 4 full thickness (char). |
| `bleed` | boolean |  | `true` | Cuts that reach the dermis pool blood at their lowest point and send a run down the skin. |
| `fat_mm` | number |  | `8.0` | Thickness of the fat layer under the skin, 1-50 mm by body. |
| `muscle_mm` | number |  | `25.0` | Muscle thickness before bone. |
| `amount` | number |  | `1.0` | Strength of a bruise or bite bruise, 0-1. |
| `seed` | integer |  | `1` | Random seed. |
| `texture_size` | one of `512`, `1024`, `2048` |  | `2048` | Size of the PBR set made when the object has none (UVs are made too). An existing set keeps its size. |

**Returns:** {object, texels, surface_fraction, area_cm2, texture_size, texel_mm, maps:{channel: image}, made_uvs, made_pbr_set, kind, layers_reached, depth, width, length, blood_run_m, age_days, colour_stage, stage, burn_degree, look}

**Example:**

```json
{"tool": "wound_paint", "args": {"object": "Arm", "points": [[0.21, -0.05, 1.22], [0.25, -0.06, 1.13]], "kind": "cut", "depth": 0.008}}
```

### grime_paint

Paint dirt and use where they really collect, into colour, roughness, metallic and height together, broken up at two scales so it is never uniform. where=auto places each kind by its cause: dust on surfaces that face up and in corners, mud low down and in crevices (dries light grey-brown, matte, cracked where thick; wet=true for dark glossy mud), grime in creases (browner than a shadow), rust in crevices and low areas running down with water (three zones: a thin orange stain, rust, dark crust; rust is metallic 0, roughness 0.7-0.9), wetness lower down (darker, roughness 0.2). Kinds that need a source take points: carbon (black, greasy fouling at the muzzle, gas block, ejection port), soot (dry, matte), heat_tint (steel's tempering bands from the hot spot out: grey, light blue, blue, purple, brown, straw), sweat (beads 0.3-3 mm with a thin oily film), oil (dark, glossy), hand_wear (polished 0.1-0.2 smoother and darkened by skin oil, uneven like a real hand; on a finish such as bluing or paint the high points wear to bright steel).

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `kind` | one of `dust`, `mud`, `grime`, `rust`, `wet`, `carbon`, `soot`, `heat_tint`, `sweat`, `oil`, `hand_wear` |  | `"grime"` | What to paint. |
| `where` | one of `auto`, `points`, `all` |  | `"auto"` | auto: where this kind collects (points are used when given). points: around points within radius. all: everywhere. |
| `points` | list of [number, number, number] |  |  | World positions on or near the surface (they are snapped to it). |
| `radius` | number |  |  | Reach around each point in meters. Default: 15% of the object's size (at least 2 cm). |
| `amount` | number |  | `0.6` | How much, 0-1. |
| `wet` | boolean |  | `false` | mud: wet (dark, glossy) instead of dry (light, matte, cracked). |
| `seed` | integer |  | `1` | Random seed. |
| `texture_size` | one of `512`, `1024`, `2048` |  | `2048` | Size of the PBR set made when the object has none (UVs are made too). An existing set keeps its size. |

**Returns:** {object, texels, surface_fraction, area_cm2, texture_size, texel_mm, maps:{channel: image}, made_uvs, made_pbr_set, kind, where, radius, bands, beads, zones, bare_metal_texels}

**Example:**

```json
{"tool": "grime_paint", "args": {"object": "Rifle_Receiver", "kind": "carbon", "points": [[0.42, 0, 0.03]], "radius": 0.04}}
```

## Video editing

### sequence_add

Add a strip to the video sequencer: a movie file (with its sound), an image, a sound file, a solid colour, a text title, another scene, or an adjustment layer. Strips on higher channels cover lower ones.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `type` | one of `movie`, `image`, `sound`, `color`, `text`, `scene`, `adjustment` | yes |  | Kind of strip. |
| `filepath` | string |  |  | File for movie, image or sound. |
| `name` | string |  |  | Strip name. |
| `channel` | integer |  |  | Channel (row). Defaults to the lowest free one. |
| `frame_start` | integer |  | `1` | First frame. |
| `length` | integer |  |  | Length in frames. Movies and sounds default to their own length; others to 50. |
| `color` | [number, number, number] |  | `[1.0, 1.0, 1.0]` | Colour of a colour or text strip, as seen on screen. |
| `text` | string |  |  | Text of a text strip. |
| `font_size` | number |  | `60.0` | Text size. |
| `scene` | string |  |  | Scene name for a scene strip. |
| `with_sound` | boolean |  | `true` | For movies, also add the audio track. |
| `properties` | object |  |  | Extra strip settings by path, e.g. {"blend_alpha": 0.5, "transform.scale_x": 0.5}. |
| `set_scene_range` | boolean |  | `true` | Set the scene's frame range to cover all strips. |

**Returns:** {strip:{name, type, channel, start, end, duration, muted, opacity, volume, filepath}, also_added, scene_range, fps, note}

**Example:**

```json
{"tool": "sequence_add", "args": {"type": "text", "text": "The End", "frame_start": 100, "length": 48}}
```

### sequence_edit

Edit a strip in the video sequencer: move, trim, split (cut), delete, set properties (volume, opacity, position, text...), crossfade into another strip, fade in or out, or put an effect on it.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `strip` | string | yes |  | Strip name. |
| `action` | one of `move`, `trim`, `split`, `delete`, `set`, `crossfade`, `fade`, `effect` | yes |  | What to do. |
| `frame_start` | integer |  |  | New first frame (move, trim). |
| `frame_end` | integer |  |  | New end frame (trim). |
| `channel` | integer |  |  | New channel (move). |
| `frame` | integer |  |  | Frame to cut at (split). |
| `strip_b` | string |  |  | The other strip (crossfade). The two must overlap in time. |
| `fade_in` | integer |  |  | Frames to fade in over (fade). |
| `fade_out` | integer |  |  | Frames to fade out over (fade). |
| `effect` | one of `GAUSSIAN_BLUR`, `GLOW`, `SPEED`, `WIPE`, `COLORMIX`, `MULTIPLY`, `ADD`, `SUBTRACT`, `ALPHA_OVER` |  |  | Effect type for action=effect. |
| `properties` | object |  |  | Settings by path for set and effect, e.g. {"volume": 0.5}, {"blend_alpha": 0.8}, {"transform.offset_x": 100}, {"size_x": 20}. |
| `set_scene_range` | boolean |  | `true` | Set the scene's frame range to cover all strips. |

**Returns:** {action, strip, new_strip, deleted, keyed, faded, strips:[strip]}

**Example:**

```json
{"tool": "sequence_edit", "args": {"strip": "Clip", "action": "split", "frame": 48}}
```

### sequence_info

List the video sequencer's strips, the timeline length and any gaps with no picture. With preview_frames it renders those frames of the edit into one contact sheet so the cut can be looked at.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `preview_frames` | list of integer |  |  | Frames to render into a contact sheet. |
| `tile` | integer |  | `240` | Width of each frame in the sheet, in pixels. |
| `filepath` | string |  |  | Where to write the sheet. |

**Returns:** {strips, scene_range, fps, resolution, seconds, gaps, frame_mean_color, filepath, images}

**Example:**

```json
{"tool": "sequence_info", "args": {"preview_frames": [1, 24, 48, 72]}}
```

## Animation

### fcurve_edit

Work on animation curves the way the graph editor does: change interpolation and easing, handle types, extrapolation; add curve modifiers (CYCLES repeats, NOISE shakes, STEPPED holds); shift or stretch timing; smooth; remove needless keys; bake to plain keys. action=info only reports. sample_frames returns the curve's value at those frames.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Animated object. Defaults to the active object. |
| `target` | one of `object`, `data`, `shape_keys`, `material` |  | `"object"` | Which animation: the object's own, its data (camera, light, mesh), its shape keys, or its first material. |
| `property` | string |  |  | Only curves whose path contains this, e.g. location or rotation_euler. |
| `index` | integer |  |  | Only this component (0 = X, 1 = Y, 2 = Z). |
| `action` | one of `info`, `interpolation`, `handles`, `extrapolation`, `add_modifier`, `remove_modifiers`, `shift`, `scale_time`, `smooth`, `decimate`, `bake` | yes |  | What to do. |
| `interpolation` | one of `CONSTANT`, `LINEAR`, `BEZIER`, `SINE`, `QUAD`, `CUBIC`, `QUART`, `QUINT`, `EXPO`, `CIRC`, `BACK`, `BOUNCE`, `ELASTIC` |  | `"BEZIER"` | For action=interpolation. |
| `easing` | one of `AUTO`, `EASE_IN`, `EASE_OUT`, `EASE_IN_OUT` |  |  | For action=interpolation. |
| `handle_type` | one of `FREE`, `ALIGNED`, `VECTOR`, `AUTO`, `AUTO_CLAMPED` |  | `"AUTO_CLAMPED"` | For action=handles. |
| `extrapolation` | one of `CONSTANT`, `LINEAR` |  | `"CONSTANT"` | For action=extrapolation: hold the last value, or continue the slope. |
| `modifier` | one of `CYCLES`, `NOISE`, `STEPPED`, `LIMITS`, `GENERATOR`, `FNGENERATOR`, `ENVELOPE` |  |  | For action=add_modifier. |
| `properties` | object |  |  | Modifier settings by path, e.g. {"strength": 0.2, "scale": 5} for NOISE, {"frame_step": 4} for STEPPED. |
| `offset` | number |  | `0.0` | Frames to shift by (shift). |
| `factor` | number |  | `1.0` | Time stretch factor (scale_time); 2 is half speed. |
| `pivot` | number |  |  | Frame that stays put (scale_time). Defaults to the first key. |
| `iterations` | integer |  | `1` | Smoothing passes. |
| `tolerance` | number |  | `0.001` | decimate: remove keys that sit within this distance of the straight line between their neighbours. |
| `frame_start` | integer |  |  | bake: first frame. |
| `frame_end` | integer |  |  | bake: last frame. |
| `step` | integer |  | `1` | bake: one key every this many frames. |
| `sample_frames` | list of integer |  |  | Frames at which to report each curve's value. |

**Returns:** {object, action, curves:[{data_path, index, keys, frames, values, interpolation, extrapolation, modifiers, samples}]}

**Example:**

```json
{"tool": "fcurve_edit", "args": {"object": "Ball", "property": "location", "action": "add_modifier", "modifier": "CYCLES"}}
```

### nla_edit

Layer and reuse animations with the NLA: push the object's current animation down into a strip, add a saved action as a strip, change a strip (repeat, scale, blend_type, influence), or remove a track.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Animated object. Defaults to the active object. |
| `action` | one of `info`, `push`, `add_strip`, `set`, `remove_track` | yes |  | What to do. |
| `name` | string |  |  | Strip name (set; optional for push and add_strip). |
| `track` | string |  |  | Track name. |
| `clip` | string |  |  | Name of the action to add (add_strip). |
| `frame_start` | integer |  | `1` | Where the strip starts (add_strip). |
| `properties` | object |  |  | Strip settings for set, e.g. {"repeat": 3, "scale": 0.5, "blend_type": "ADD"}. |

**Returns:** {object, action, tracks:[{track, muted, strips:[{name, action, start, end, repeat, scale, blend_type, influence}]}], active_action}

**Example:**

```json
{"tool": "nla_edit", "args": {"object": "Arm", "action": "push"}}
```

### frame_set

Go to a frame and optionally set the frame range and frame rate.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `frame` | integer |  |  | Frame to go to. |
| `frame_start` | integer |  |  | First frame of the animation. |
| `frame_end` | integer |  |  | Last frame. |
| `fps` | integer |  |  | Frames per second. |

**Returns:** {frame, frame_start, frame_end, fps, seconds}

**Example:**

```json
{"tool": "frame_set", "args": {"frame": 1, "frame_start": 1, "frame_end": 48}}
```

### keyframe_insert

Animate a property: insert keyframes with values at frames. property is relative to the object (location, rotation_euler, scale, hide_render, data.lens for a camera, data.energy for a light, modifiers["Bevel"].width, data.shape_keys.key_blocks["Smile"].value) or, with bone, to that pose bone. Angles are degrees.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object. Defaults to the active object. |
| `bone` | string |  |  | Pose bone to animate instead of the object. |
| `property` | string |  | `"location"` | Property path. |
| `keys` | list of object | yes |  | Keyframes: {frame, value}. value is a number or a list; omit it to key the current value. Rotation values are in degrees. |
| `interpolation` | one of `BEZIER`, `LINEAR`, `CONSTANT` |  | `"BEZIER"` | How values move between these keys. |

**Returns:** {object, property, keys_inserted, frame_range, fcurves}

**Example:**

```json
{"tool": "keyframe_insert", "args": {"object": "Cube", "property": "location", "keys": [{"frame": 1, "value": [0, 0, 0]}, {"frame": 24, "value": [0, 0, 2]}]}}
```

### keyframe_delete

Remove keyframes of a property, at given frames or all of them.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object. Defaults to the active object. |
| `bone` | string |  |  | Pose bone. |
| `property` | string |  | `"location"` | Property path. |
| `frames` | list of integer |  |  | Frames to clear. Omit to remove the whole animation of this property. |

**Returns:** {object, property, removed}

**Example:**

```json
{"tool": "keyframe_delete", "args": {"object": "Cube", "property": "location"}}
```

### animation_info

Read an object's animation: every animated property with its keyframes, plus the scene frame range and rate.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object. Defaults to the active object. |
| `max_keys` | integer |  | `40` | Most keys listed per curve. |

**Returns:** {object, scene:{frame, frame_start, frame_end, fps}, curves:[{owner, property, index, keys:[[frame, value]], interpolation}], frame_range}

**Example:**

```json
{"tool": "animation_info", "args": {"object": "Cube"}}
```

### shape_key

Shape keys (morph targets): add one from vertex offsets, set its value, remove it, or list them. Animate the value with keyframe_insert.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `action` | one of `add`, `set`, `remove`, `list` |  | `"list"` | What to do. |
| `name` | string |  |  | Shape key name. |
| `value` | number |  | `1.0` | Influence 0-1. |
| `offsets` | list of object |  |  | For add: vertex moves that define the shape, [{index, offset:[x,y,z]}] in object space. |

**Returns:** {object, shape_keys:[{name, value}]}

**Example:**

```json
{"tool": "shape_key", "args": {"object": "Cube", "action": "add", "name": "Tall", "offsets": [{"index": 1, "offset": [0, 0, 0.5]}]}}
```

### constraint_add

Add a constraint to an object or pose bone: track to, copy location/rotation/scale, limit, follow path, inverse kinematics, child of, and so on. Find types with blender_search kind=constraints.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object. Defaults to the active object. |
| `bone` | string |  |  | Pose bone to constrain instead. |
| `type` | string | yes |  | Constraint type, e.g. TRACK_TO, COPY_LOCATION, IK, FOLLOW_PATH. |
| `target` | string |  |  | Target object. |
| `subtarget` | string |  |  | Target bone when the target is an armature. |
| `name` | string |  |  | Constraint name. |
| `properties` | object |  |  | Other constraint properties by name, e.g. {"chain_count": 2}. |

**Returns:** {object, bone, constraint, type}

**Example:**

```json
{"tool": "constraint_add", "args": {"object": "Cube", "type": "LIMIT_LOCATION", "properties": {"use_min_z": true, "min_z": 0.0}}}
```

### gait_check

Read a walk or run off the animation: when each foot is planted (duty factor), the order the feet strike and the number of beats, named as a lateral-sequence walk, a trot (diagonal pairs), a pace, a gallop or a biped step. Flags planted feet that skate (moving rigs) or move back at different speeds (in-place cycles), a walk with fewer than two feet down, a body that never rises and falls, a foot that never lands or sinks, and a pop where the loop restarts.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `armature` | string | yes | `null` | The rig (armature object). |
| `feet` | list of string |  |  | Foot bones (the end that meets the ground). Default: found by name (foot.L/R, front_paw/hind_paw .L/.R). |
| `frame_start` | integer |  | `null` | First frame. Default: the scene range inside the action. |
| `frame_end` | integer |  | `null` | Last frame. |
| `expect` | one of `walk`, `trot` |  |  | Gait the animal should be doing. |
| `ground_z` | number |  |  | Ground height. Default: the lowest a foot gets. |
| `contact_tolerance` | number |  | `0.03` | A foot counts as planted within this share of the leg length above the ground. |

**Returns:** {armature, frames, gait, beats, feet:[{foot, bone, duty_factor, strike_phase, stance_speed, slide_in_contact}], in_place, root_travel, min_feet_down, max_feet_down, body_bob, loop_seam, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "gait_check", "args": {"armature": "Wolf_Rig", "expect": "walk"}}
```

### animation_check

Review a clip the way an animation lead does in dailies: pops (a body part that jumps in one frame), a loop that does not close or holds a doubled frame at the seam, mostly linear keys (even spacing reads as mechanical), dead holds (nothing moving for over 16 frames at 24 fps: make it a moving hold), a stiff torso (limbs swing while the hips and spine stay still), no overlap (the head peaks on the same frame as the hips; it should trail by 2-3 frames), Euler rotations that turn past 180 degrees between keys, hips that drift in an in-place loop, feet that never reach the ground or sink into it, and arms that swing with the same-side leg. Reports the key interpolation mix (stepped keys count as a blocking pass), holds, root travel and the overlap lag.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `armature` | string |  |  | Armature object (or a mesh it deforms). Defaults to the only armature in the scene. |
| `frame_start` | integer |  | `null` | First frame. Defaults to the action's range. |
| `frame_end` | integer |  | `null` | Last frame. Defaults to the action's range. |
| `loop` | one of `auto`, `yes`, `no` |  | `"auto"` | Is it a cycle? auto: yes when the curves repeat (Cycles modifier) or the name says walk, run, idle, loop, cycle. |
| `ground_z` | number |  |  | Height of the ground. Defaults to the lowest point of the rest skeleton. |

**Returns:** {armature, action, frames, frame_count, fps, seconds, loops, interpolation:{type: share}, pops:[{bone, frame, mm}], seam_step_mm, seam_vs_normal_step, holds, torso_motion, overlap:{head_after_hips_frames}, root_motion_m, hips_drift_mm, feet, arm_leg_correlation, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "animation_check", "args": {"armature": "Hero_Rig"}}
```

### animation_budget

The animation data contract and memory budget for every clip on a skeleton: length in frames and seconds, loops, root motion or in place, events (pose markers) with their times, animated versus constant tracks, and memory: raw = bones x samples x 10 floats x 4 bytes, with estimates at 20:1 (ACL-class compression) and a safe 10:1. Flags names with spaces, default, duplicate or versioned names, names that do not say the action (use <Character>_<Category>_<Action>_<Direction>_<Variant>), attacks with no hit-window or impact event, locomotion with no foot-contact events, unnamed events, loops whose curves end on a different value, a scaled armature or scene unit scale, more bones than a mobile or VR mesh section skins (75), and an odd frame rate.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `armature` | string |  |  | Armature object (or a mesh it deforms). Defaults to the only armature in the scene. |
| `sample_rate` | number |  |  | Samples per second the engine stores. Defaults to the scene rate; games often keep 30. |
| `budget_mb` | number |  |  | Memory budget for these clips in MB, checked against the 10:1 estimate. |
| `platform` | one of `desktop`, `console`, `mobile`, `vr` |  | `"desktop"` | Target platform: mobile and vr cap a skinned section at 75 bones. |

**Returns:** {armature, bones, sample_rate, actions:[{action, frames, seconds, loops, root_motion, bones_keyed, tracks_animated, tracks_constant_share, raw_kb, est_kb_20_to_1, est_kb_10_to_1, events}], raw_mb, est_mb_20_to_1, est_mb_10_to_1, formula, contract, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "animation_budget", "args": {"armature": "Hero_Rig", "sample_rate": 30, "platform": "mobile"}}
```

### secondary_motion

Add follow-through and drag to an animated character. Soft chains (tail, ear, hair, ponytail, braid, strap, antenna, cape, tie, tentacle, trunk, chain: found by name, or pass bones) are simulated as damped springs that chase the pose the body carries them to, with gravity and a swing limit, and baked to keys (two passes on a loop so the end meets the start, then the curves repeat). overlap=true also delays the spine, chest, neck, head and arms behind the hips (chest 1, neck 2, head 3, arms 3 frames at 24 fps) so the body moves in order instead of as a board.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `armature` | string |  |  | Armature object (or a mesh it deforms). Defaults to the only armature in the scene. |
| `bones` | list of string |  |  | Root bone of each soft chain. Default: found by name. |
| `stiffness` | number |  | `120.0` | Spring stiffness: higher follows tighter (a short ear 200-400), lower swings looser (a long tail 40-100). |
| `damping` | number |  | `12.0` | Damping: 2 x sqrt(stiffness) settles without bouncing; lower bounces more. |
| `gravity` | number |  | `0.3` | How much gravity pulls the chain, 0-1 (hair and straps 0.5-1, a tail held up 0-0.3). |
| `max_angle_deg` | number |  | `45.0` | Never swing further than this from the animated pose. |
| `overlap` | boolean |  | `false` | Also delay the spine, chest, neck, head and arms behind the hips. |
| `overlap_scale` | number |  | `1.0` | Multiply the overlap delays. |
| `frame_start` | integer |  | `null` | First frame. Defaults to the action's range. |
| `frame_end` | integer |  | `null` | Last frame. Defaults to the action's range. |

**Returns:** {armature, frames, loops, chains:[{root, bones, max_swing_deg}], keys, stiffness, damping, damping_ratio, overlap_delays_frames, note}

**Example:**

```json
{"tool": "secondary_motion", "args": {"armature": "Fox_Rig", "stiffness": 80, "damping": 10, "overlap": true}}
```

### idle_animate

Animate a looping idle that never looks frozen: breathing in the chest and shoulders (a breath about every 40 frames at 24 fps), a slow weight shift with the hips sliding and tilting over the standing leg and the shoulders answering the other way, the head drifting to a point of interest and holding there, the arms hanging and swaying a little; the chest trails the hips by 2 frames, the arms by 3 and the head by 4 (overlap). Blink shape keys on the body's meshes are keyed at irregular times, 2-4.5 s apart, with an occasional double blink. Makes a new action (the old one is kept) and makes the curves repeat.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `armature` | string |  |  | Armature object (or a mesh it deforms). Defaults to the only armature in the scene. |
| `seconds` | number |  | `6.0` | Loop length. Idles run 4-10 s so the repeat is hard to spot. |
| `breath_cm` | number |  | `0.6` | How far the chest rises with a breath, in cm. |
| `sway_cm` | number |  | `1.5` | How far the hips shift side to side, in cm. |
| `head_deg` | number |  | `8.0` | How far the head turns to look around. |
| `arm_sway_deg` | number |  | `2.0` | How far the hanging arms swing. |
| `blinks` | boolean |  | `true` | Key blink shape keys (any shape key named with 'blink'). |
| `forward` | [number, number, number] |  | `[0, -1, 0]` | The way the character faces. Default -Y, Blender's front view. |
| `start_frame` | integer |  | `1` | First frame. |
| `name` | string |  |  | Action name. Default <Armature>_Idle_Breathe_01. |
| `seed` | integer |  | `1` | Random seed for blink times. |
| `set_scene_range` | boolean |  | `true` | Set the scene's frame range to the loop. |

**Returns:** {armature, action, previous_action, frames, seconds, breaths, bones, blinks:[{object, shapes, seconds}], keys}

**Example:**

```json
{"tool": "idle_animate", "args": {"armature": "Hero_Rig", "seconds": 6}}
```

### combat_animate

Key a melee attack or a hit reaction with game timing. attack: a guard, an anticipation that winds the chest and arm away from the target, the hips leading the strike by a frame, the strike (the eyes stay on the target), hitstop (the pose freezes on contact), follow-through past the strike, a settle with a small overshoot and the return to guard. Frame counts come from shipped data: style=fighting uses Street Fighter 6 at 60 fps (light 4 startup, 3 active, 7 recovery; medium 6/4/11; heavy 10/5/18), style=action uses seconds (light 0.13/0.07/0.2, heavy 0.33/0.13/0.44). hit_react: snaps to the reaction on the next frame (zero blend time, so the hit lands), bends away from the hit direction, the head whips a frame later, then recovers with an overshoot. Markers: Attack_Start, Impact, HitWindow_Open, HitWindow_Close, Cancel_Open, Attack_End (or Hit_Impact, Cancel_Open, React_End). Makes a new action; the old one is kept.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `armature` | string |  |  | Armature object (or a mesh it deforms). Defaults to the only armature in the scene. |
| `kind` | one of `attack`, `hit_react` |  | `"attack"` | attack or hit_react. |
| `weight` | one of `light`, `medium`, `heavy` |  | `"medium"` | light, medium or heavy: longer wind-up, bigger motion, longer hitstop and recovery. |
| `style` | one of `action`, `fighting` |  | `"action"` | fighting: Street Fighter 6 frame data at 60 fps, scaled to the scene rate. action: action-game seconds. |
| `hand` | one of `right`, `left` |  | `"right"` | The striking hand. |
| `direction` | one of `front`, `back`, `left`, `right` |  | `"front"` | hit_react: where the hit came from. |
| `hitstop_frames` | integer |  | `null` | Frames the pose freezes on impact. Default light 2, medium 4, heavy 6 at 60 fps (scaled to the scene rate). |
| `forward` | [number, number, number] |  | `[0, -1, 0]` | The way the character faces. Default -Y, Blender's front view. |
| `start_frame` | integer |  | `1` | First frame. |
| `name` | string |  |  | Action name. Default <Armature>_Combat_Attack_<Weight>_01. |
| `set_scene_range` | boolean |  | `true` | Set the scene's frame range to the clip. |

**Returns:** {armature, action, previous_action, kind, weight, frames, fps, timing:{startup, active, hitstop, recovery, total, seconds}, markers:[{name, frame, seconds}], keys}

**Example:**

```json
{"tool": "combat_animate", "args": {"armature": "Hero_Rig", "kind": "attack", "weight": "heavy"}}
```

### rig_logic_check

Audit a rig's constraints and drivers: invalid constraints and ones with no target, IK with chain length 0 (the spine follows the hand) or 1 on a limb, IK chains with no pole, Child Of with no inverse (the bone jumps), Limit constraints above a constraint that overrides them, tracks before Copy Location, two full-strength copies on one bone, Euler limits past 180 degrees, controls that deform, drivers that are invalid, have empty variables or need Python (they stop when auto-run is off), correctives reading world space or not zero at rest, dependency cycles, and for game targets live constraints on deform bones and drivers an engine will not run.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `armature` | string |  |  | Armature object (or a mesh it deforms). Defaults to the only armature in the scene. |
| `target` | one of `game`, `film`, `web` |  | `"game"` | Where the work goes: game (an engine), film (rendered frames) or web. |

**Returns:** {armature, constraints, drivers, live_constraints_on_deform, meshes, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "rig_logic_check", "args": {"armature": "Hero_Rig", "target": "game"}}
```

### action_check

Audit the clips and the NLA as data: channels for bones that no longer exist (a renamed bone stops moving), keys between whole frames, F-curve modifiers that must be baked for an engine, quaternion keys that flip sign (the bone spins the long way), actions with no user and no fake user, game clip lengths against the handbook's set (at 30 fps idle 90-150, walk 30-36, run 20-24, attack 20-40, hit 12-20, death 45-70), one-shots that start or end far from the idle pose, muted tracks, strips outside the range, strips that cut into each other with no blend, Hold extrapolation on later strips, Replace tracks fighting at full influence, and a frame rate unusual for the target.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Animated objects. Defaults to every object with an action or NLA tracks. |
| `target` | one of `game`, `film`, `web` |  | `"game"` | Where the work goes: game (an engine), film (rendered frames) or web. |

**Returns:** {fps, actions:[{action, curves, frames, length, seconds, fake_user, users, dead_bones, expected_frames, start_end_vs_idle_deg}], nla, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "action_check", "args": {"objects": ["Hero_Rig"], "target": "game"}}
```

### mechanism_add

Wire a mechanical part so it moves by itself, with drivers that need no Python and limits on the parts: wheel (spins from how far the driver object travels: angle = distance / radius, checked by moving it 1 m and measuring the arc, so wheels never skate), hinge (puts the pivot on a chosen edge and limits rotation to one axis, door 0-110 degrees by default), piston (rod and cylinder each aim at the other with Damped Track), gear (turns opposite to the driving gear at teeth_driver / teeth_this).

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `kind` | one of `wheel`, `hinge`, `piston`, `gear` | yes | `"wheel"` | What to build. |
| `object` | string | yes |  | The part that moves (wheel, door, rod, driven gear). |
| `driver` | string |  |  | wheel: the body whose travel turns it; piston: the cylinder; gear: the driving gear. |
| `forward` | one of `X`, `Y`, `Z`, `-X`, `-Y`, `-Z` |  | `"Y"` | wheel: the body's forward axis (prefix - for negative). |
| `radius` | number |  |  | wheel: rolling radius in metres. Defaults to half the wheel's diameter. |
| `axis` | one of `X`, `Y`, `Z` |  | `"Z"` | hinge or gear: rotation axis. |
| `limits` | [number, number] |  |  | hinge: [min, max] degrees. Default [0, 110] (door); a boot 0-90, a bonnet 0-45. |
| `hinge_side` | one of `origin`, `-X`, `+X`, `-Y`, `+Y`, `-Z`, `+Z` |  | `"-X"` | hinge: the bounding-box side the hinge sits on (origin keeps the current origin). |
| `track_axis` | one of `TRACK_X`, `TRACK_Y`, `TRACK_Z`, `TRACK_NEGATIVE_X`, `TRACK_NEGATIVE_Y`, `TRACK_NEGATIVE_Z` |  | `"TRACK_Y"` | piston: the axis of each part that points along the piston. |
| `ratio` | number |  |  | gear: teeth on the driving gear / teeth on this gear. Default 1. |

**Returns:** {kind, object, axis, radius, expression, test_move_m, test_arc_m, skate_percent, limits_deg, pivot, drivers, runs_without_python}

**Example:**

```json
{"tool": "mechanism_add", "args": {"kind": "wheel", "object": "Wheel_FL", "driver": "Car_Body", "forward": "-Y"}}
```

## Motion tracking

### motion_track

Camera tracking from footage, step by step: load a movie or image sequence, detect features, track them through the shot, solve the camera, then setup a scene camera that follows the solved motion (with the 3D points it found).

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `action` | one of `load`, `detect`, `track`, `solve`, `setup`, `info` | yes |  | Step. |
| `filepath` | string |  |  | load: movie file, or the first image of a numbered sequence. |
| `clip` | string |  |  | Clip name. Optional when only one clip is loaded. |
| `frame` | integer |  |  | Frame to detect on or start tracking from. Defaults to the clip's first frame. |
| `threshold` | number |  | `0.3` | detect: lower finds more features. |
| `min_distance` | integer |  | `40` | detect: minimum pixels between features. |
| `margin` | integer |  | `16` | detect: keep this many pixels away from the frame edge. |
| `both_directions` | boolean |  | `false` | track: also track backwards from the start frame. |
| `min_length` | integer |  |  | track: delete tracks shorter than this many frames afterwards. |
| `keyframe_a` | integer |  |  | solve: first of two frames with clearly different camera positions. |
| `keyframe_b` | integer |  |  | solve: the second frame. |
| `focal_length` | number |  |  | solve: lens focal length in mm, if known. |
| `sensor_width` | number |  |  | solve: sensor width in mm, if known. |
| `camera` | string |  |  | setup: name of the camera to create. |
| `pattern_size` | integer |  | `21` | detect: size in pixels of the patch each track follows. |
| `search_size` | integer |  | `91` | detect: how far, in pixels, a track looks for its patch in the next frame. Raise it for fast camera moves. |

**Returns:** {action, clip, size, frames, tracks, track_length_mean, track_length_max, full_length_tracks, solved, solve_error_px, bundles, new_tracks, camera, points_3d, camera_path, note}

**Example:**

```json
{"tool": "motion_track", "args": {"action": "detect", "threshold": 0.2}}
```

## Grease pencil

### grease_pencil_draw

Draw 2D or 3D strokes with grease pencil: lines through world-space points, with a radius in meters and a colour; closed filled shapes with fill. Creates the object and layer when missing. Drawing on different frame numbers makes frame-by-frame animation.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  | `"Drawing"` | Grease pencil object; created when missing. |
| `layer` | string |  | `"Lines"` | Layer name. |
| `frame` | integer |  |  | Frame the drawing belongs to. Defaults to the current frame. |
| `strokes` | list of object |  |  | Each stroke: {points: [[x,y,z],...], radius, color: [r,g,b], cyclic, fill, opacity}. radius and color default to the tool's. |
| `radius` | number |  | `0.01` | Default stroke radius in meters. |
| `color` | [number, number, number] |  | `[0.0, 0.0, 0.0]` | Default colour, as seen on screen. |
| `clear` | boolean |  | `false` | Remove the strokes already on this frame of the layer first. |

**Returns:** {object, layer, frame, strokes_added, points_added, strokes_on_frame, frames_on_layer, layers, bbox_world, note}

**Example:**

```json
{"tool": "grease_pencil_draw", "args": {"object": "Sketch", "strokes": [{"points": [[0, 0, 0], [1, 0, 1], [2, 0, 0]], "radius": 0.02, "color": [0.8, 0.1, 0.1]}]}}
```

## Physics

### hair_create

Grow hair, fur or grass on a mesh: strand count, length, children per strand for thickness, where it grows (density_group), colour. Reports how many strands there are and where the tips reach.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh to grow on. Defaults to the active object. |
| `name` | string |  | `"Hair"` | Hair system name. |
| `count` | integer |  | `1000` | Guide strands. |
| `length` | number |  | `0.2` | Strand length in meters. |
| `segments` | integer |  | `5` | Segments per strand. |
| `children` | integer |  | `0` | Extra strands rendered around each guide. |
| `root_radius` | number |  | `1.0` | Strand thickness at the root (relative). |
| `tip_radius` | number |  | `0.0` | Strand thickness at the tip (relative). |
| `density_group` | string |  |  | Vertex group that limits where hair grows. |
| `color` | [number, number, number] |  |  | Hair colour, as seen on screen. |
| `properties` | object |  |  | Extra particle settings by path, e.g. {"clump_factor": 0.5, "kink": "CURL", "roughness_1": 0.05}. |
| `remove` | boolean |  | `false` | Remove the named hair system instead. |

**Returns:** {object, system, strands, children_per_strand, rendered_strands, mean_length, tips_bbox_world, removed, systems, note}

**Example:**

```json
{"tool": "hair_create", "args": {"object": "Head", "count": 2000, "length": 0.15, "children": 20, "color": [0.25, 0.15, 0.08]}}
```

### fluid_setup

Set up smoke, fire or liquid: a domain box the simulation lives in, flow objects that emit, and obstacles. With measure_frames it runs the simulation and reports how much smoke or liquid there is and where, per frame.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `domain` | string | yes |  | Mesh box that bounds the simulation. |
| `type` | one of `gas`, `liquid` | yes |  | gas for smoke and fire, liquid for water. |
| `resolution` | integer |  | `32` | Grid cells along the longest side. 24-48 is quick; 64+ is detailed and slow. |
| `flows` | list of object |  |  | Emitters: {object, flow_type: smoke\|fire\|both\|liquid, behavior: inflow\|geometry\|outflow}. They must sit inside the domain. |
| `obstacles` | list of string |  |  | Meshes the fluid collides with. |
| `smoke_density` | number |  | `8.0` | How thick the smoke renders. |
| `smoke_color` | [number, number, number] |  |  | Smoke colour, as seen on screen. |
| `properties` | object |  |  | Extra domain settings by path, e.g. {"vorticity": 0.3, "use_adaptive_domain": true}. |
| `measure_frames` | list of integer |  |  | Run the simulation up to the last of these frames and measure at each. |

**Returns:** {domain, type, resolution, flows, obstacles, domain_bbox_world, frames, warning, measured:[{frame, smoke_amount, filled_fraction, smoke_z_range, fire_amount, liquid_particles, liquid_z_range}], note}

**Example:**

```json
{"tool": "fluid_setup", "args": {"domain": "Box", "type": "gas", "flows": [{"object": "Emitter", "flow_type": "smoke"}], "measure_frames": [10, 30]}}
```

### physics_add

Give an object physics: rigid_body_active (falls and collides), rigid_body_passive (static collider), cloth, soft_body, or collision (so cloth and soft bodies hit it). Run it with simulation_run.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `type` | one of `rigid_body_active`, `rigid_body_passive`, `cloth`, `soft_body`, `collision` | yes |  | Physics type. |
| `mass` | number |  | `1.0` | Mass in kg. |
| `friction` | number |  | `0.5` | Friction 0-1. |
| `bounciness` | number |  | `0.0` | Restitution 0-1. |
| `collision_shape` | one of `BOX`, `SPHERE`, `CAPSULE`, `CYLINDER`, `CONE`, `CONVEX_HULL`, `MESH` |  | `"CONVEX_HULL"` | Rigid body shape. |
| `pin_group` | string |  |  | Cloth: vertex group that stays pinned. |
| `properties` | object |  |  | Other settings of the physics type by name. |

**Returns:** {object, type, settings}

**Example:**

```json
{"tool": "physics_add", "args": {"object": "Cube", "type": "rigid_body_active", "mass": 2.0}}
```

### simulation_run

Run the physics simulation from frame_start to frame_end and report where each object ends up, sampled along the way. Leaves the scene on the last frame.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `frame_start` | integer |  |  | First frame. Defaults to the scene's. |
| `frame_end` | integer |  |  | Last frame. Defaults to the scene's. |
| `objects` | list of string |  |  | Objects to report. Defaults to objects with physics. |
| `samples` | integer |  | `5` | How many positions to report per object. |

**Returns:** {frames:[start, end], objects:{name: {path:[{frame, location, lowest_z}], travelled, at_rest}}}

**Example:**

```json
{"tool": "simulation_run", "args": {"frame_start": 1, "frame_end": 40}}
```

### simulation_check

Read the scene's simulations for the settings that make them explode, jitter or tunnel: rigid bodies that overlap at the start frame, Mesh collision shapes on moving bodies, small bodies with the default 0.04 m margin, the default 1 kg on large objects, stacks with fewer than 20 solver iterations, animated passive bodies not marked Animated, few substeps for small fast objects; cloth with quality under 5, no collider in the scene, collision distance outside 2-30 mm, edges too long to fold (2-4 cm for a cape, 10 cm for a flag), an empty pin group, no pre-roll; fluid domains under resolution 64, flows within 2 cells of the wall, oversized domains, gas with no volume material; hair dynamics with no collision on the head.

*read-only*

No arguments.

**Returns:** {rigid_body:{substeps_per_frame, solver_iterations, active, passive}, cloth:[...], fluid:[...], issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "simulation_check", "args": {}}
```

## Add-ons and preferences

### addon_manage

List the add-ons installed in this Blender, or switch one on or off for the session. Enabling an add-on makes its operators available to blender_search and operator_call. Installing new add-ons is not offered.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `action` | one of `list`, `enable`, `disable` | yes |  | What to do. |
| `module` | string |  |  | Add-on module or display name (enable, disable). |
| `filter` | string |  |  | list: only add-ons whose name contains this. |

**Returns:** {action, count, addons:[{module, name, category, enabled, description}], module, name, enabled, operator_groups_changed, note}

**Example:**

```json
{"tool": "addon_manage", "args": {"action": "enable", "module": "rigify"}}
```

### preferences

Read or change Blender's application preferences for this session (interface, editing, system, input, experimental). Path and script settings are refused, and nothing is written to the saved preferences.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `action` | one of `list`, `get`, `set` | yes |  | What to do. |
| `section` | one of `view`, `edit`, `system`, `inputs`, `experimental` | yes |  | Preferences section. |
| `path` | string |  |  | Setting name, e.g. undo_steps. For list, a filter. |
| `value` | any |  |  | New value (set). |

**Returns:** {section, settings:[{path, value, type, description}], path, value, previous, note}

**Example:**

```json
{"tool": "preferences", "args": {"action": "set", "section": "edit", "path": "undo_steps", "value": 64}}
```

## Anything else in Blender

### blender_search

Find things in Blender by keyword: operators (every command in every editor), node types, modifier and constraint types, and ModelForge tools. Use it to discover what exists before operator_call, node_edit or data_set.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `query` | string | yes |  | Words to look for, e.g. 'bevel', 'particle', 'noise texture'. |
| `kind` | one of `all`, `operators`, `nodes`, `modifiers`, `constraints`, `tools` |  | `"all"` | What to search. |
| `limit` | integer |  | `30` | Most results. |

**Returns:** {results:[{kind, name, label, description}], total}

**Example:**

```json
{"tool": "blender_search", "args": {"query": "subdivide", "kind": "operators"}}
```

### operator_describe

Describe one Blender operator: what it does, every argument with type, default, range and choices, and whether it can run right now.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `operator` | string | yes |  | Operator id such as mesh.subdivide or object.shade_smooth. |

**Returns:** {operator, label, description, allowed, can_run_now, arguments:[{name, type, default, choices, min, max, description}]}

**Example:**

```json
{"tool": "operator_describe", "args": {"operator": "mesh.subdivide"}}
```

### operator_call

Run any Blender operator with checked arguments: the route to every feature that has no dedicated tool (hair, grease pencil, sequencer, UV editing, and so on). Sets the active and selected objects and the mode for the call, then returns to object mode. Operators that run scripts, change preferences, or read and write files are refused; use the file and render tools for those. Commands that live in another editor (video sequencer, graph editor, dope sheet, NLA, image and UV editor, node editor, movie clip editor) run there: the editor is picked from the command's group or the editor argument, also in a background Blender.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `operator` | string | yes |  | Operator id, e.g. mesh.subdivide. |
| `args` | object |  |  | Operator arguments by name; see operator_describe. |
| `object` | string |  |  | Object made active for the call. Defaults to the active object. |
| `objects` | list of string |  |  | Objects selected for the call. Defaults to just the active one. |
| `mode` | one of `OBJECT`, `EDIT`, `SCULPT`, `POSE`, `VERTEX_PAINT`, `WEIGHT_PAINT`, `TEXTURE_PAINT` |  | `"OBJECT"` | Mode the operator needs. |
| `select_all` | boolean |  | `false` | In edit mode, select everything first. |
| `editor` | one of `clip`, `dopesheet`, `graph`, `image`, `nla`, `node_compositor`, `node_geometry`, `node_shader`, `outliner`, `properties`, `sequencer`, `uv`, `view3d` |  |  | Editor the command belongs to. Chosen automatically for sequencer, graph, action, nla, clip, image, uv and node commands. |
| `image` | string |  |  | Image to show in the image or UV editor for this command. |
| `clip` | string |  |  | Movie clip to show in the clip editor for this command. |

**Returns:** {operator, result:[text], mode_used, editor_used}

**Example:**

```json
{"tool": "operator_call", "args": {"operator": "mesh.subdivide", "args": {"number_cuts": 1}, "object": "Cube", "mode": "EDIT", "select_all": true}}
```

### data_describe

List what is at a data path: for a datablock or struct, every property with type, current value, range and choices; for a collection, its items. This is how to discover any setting in Blender.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `path` | string | yes |  | Path from Blender's data, e.g. objects["Cube"].modifiers["Bevel"].width, materials["Steel"].node_tree.nodes, scene.render.resolution_x, scene.cycles.samples, world.color. Use an empty string for the top level. |
| `filter` | string |  |  | Only properties whose name contains this. |
| `limit` | integer |  | `80` | Most entries. |

**Returns:** {path, type, properties:[{name, type, value, choices, min, max, readonly, description}] | items:[name], count}

**Example:**

```json
{"tool": "data_describe", "args": {"path": "scene.render", "filter": "resolution"}}
```

### data_get

Read one or more values at data paths.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `paths` | list of string | yes |  | Paths to read. Path from Blender's data, e.g. objects["Cube"].modifiers["Bevel"].width, materials["Steel"].node_tree.nodes, scene.render.resolution_x, scene.cycles.samples, world.color. |

**Returns:** {values:{path: value}}

**Example:**

```json
{"tool": "data_get", "args": {"paths": ["scene.render.resolution_x", "scene.frame_end"]}}
```

### data_set

Set any property in Blender by path, with the value checked against the property's type, range and choices. To point a property at another datablock give its path as the value (e.g. objects["Target"]). Returns the previous values so a change can be put back. Script-carrying properties (driver expressions, text blocks, script nodes) are refused.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `values` | object | yes |  | Map of path to new value. Path from Blender's data, e.g. objects["Cube"].modifiers["Bevel"].width, materials["Steel"].node_tree.nodes, scene.render.resolution_x, scene.cycles.samples, world.color. |
| `object` | string |  |  | Object the change belongs to, so it is checkpointed. |

**Returns:** {set:{path: {previous, value}}}

**Example:**

```json
{"tool": "data_set", "args": {"values": {"scene.render.resolution_x": 1280, "scene.render.resolution_y": 720}}}
```

### node_edit

Build or change any node graph: shader nodes of a material or the world, Geometry Nodes on an object, the compositor, or a node group. Give exactly one owner and a list of operations run in order. Operations: {op:'add', type, name, inputs:{socket: value}, props:{property: value}, location:[x,y]}, {op:'set', node, inputs, props}, {op:'link', from:'Node.Socket', to:'Node.Socket'}, {op:'unlink', to:'Node.Socket'}, {op:'remove', node}, {op:'clear'}, {op:'interface', name, in_out:'INPUT'|'OUTPUT', socket_type} for group sockets. Sockets are named by label or by index. Find node types with blender_search kind=nodes.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `material` | string |  |  | Edit this material's shader nodes. |
| `world` | boolean |  | `false` | Edit the scene world's shader nodes. |
| `object` | string |  |  | With modifier: edit a Geometry Nodes modifier on this object. |
| `modifier` | string |  |  | Geometry Nodes modifier name; created if missing. |
| `compositor` | boolean |  | `false` | Edit the scene's compositor nodes. |
| `node_group` | string |  |  | Edit a node group by name. |
| `operations` | list of object | yes |  | Operations in order; see the tool description. |

**Returns:** {owner, tree, created, nodes:[{name, type}], links, applied}

**Example:**

```json
{"tool": "node_edit", "args": {"material": "Glow", "operations": [{"op": "set", "node": "Principled BSDF", "inputs": {"Roughness": 0.2}}]}}
```

### node_inspect

Read a node graph: every node with its type and input values, and every link.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `material` | string |  |  | Edit this material's shader nodes. |
| `world` | boolean |  | `false` | Edit the scene world's shader nodes. |
| `object` | string |  |  | With modifier: edit a Geometry Nodes modifier on this object. |
| `modifier` | string |  |  | Geometry Nodes modifier name; created if missing. |
| `compositor` | boolean |  | `false` | Edit the scene's compositor nodes. |
| `node_group` | string |  |  | Edit a node group by name. |

**Returns:** {owner, tree, nodes:[{name, type, label, inputs:[{name, type, value, linked_from}], outputs:[name]}], links:[{from, to}]}

**Example:**

```json
{"tool": "node_inspect", "args": {"material": "Glow"}}
```

## Lights, cameras and world

### light_create

Add a light, optionally aimed at a point.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Light"` | Light name. |
| `type` | one of `POINT`, `SUN`, `SPOT`, `AREA` |  | `"AREA"` | Light type. |
| `location` | [number, number, number] |  | `[2.0, -2.0, 3.0]` | World position. |
| `look_at` | [number, number, number] |  |  | Point the light aims at. |
| `energy` | number |  |  | Watts (sun: strength). Defaults to 500 W, or 3 for a sun. |
| `color` | list of number |  | `[1.0, 1.0, 1.0]` | Light colour. RGB 0-1 as seen on screen (a hex colour divided by 255). |
| `size` | number |  | `1.0` | Size in meters: softer shadows when larger. |
| `spot_angle_deg` | number |  | `45.0` | Cone angle for spot lights. |

**Returns:** {object, type, energy, location, rotation_deg}

**Example:**

```json
{"tool": "light_create", "args": {"name": "Key", "type": "AREA", "location": [2, -2, 3], "look_at": [0, 0, 0]}}
```

### lighting_preset

Light the objects with a ready setup sized to them: three_point (key, fill, rim), studio_soft (large soft lights, even), outdoor_sun (sun and sky colour), product (bright top light and bounce). Replaces lights made by an earlier preset.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `preset` | one of `three_point`, `studio_soft`, `outdoor_sun`, `product` |  | `"three_point"` | Setup. |
| `objects` | list of string |  |  | Objects to light. Defaults to all visible meshes. |
| `strength` | number |  | `1.0` | Brightness multiplier. |
| `world_color` | list of number |  |  | Background colour. Defaults to the preset's. RGB 0-1 as seen on screen (a hex colour divided by 255). |

**Returns:** {preset, lights:[names], world_color}

**Example:**

```json
{"tool": "lighting_preset", "args": {"preset": "three_point", "objects": ["Cube"]}}
```

### camera_create

Add a camera, either at a location looking at a point, or framing objects from a standard view, and make it the scene camera.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Camera"` | Camera name. |
| `location` | [number, number, number] |  |  | World position. |
| `look_at` | [number, number, number] |  |  | Point to look at. |
| `view` | one of `front`, `back`, `right`, `left`, `top`, `bottom`, `three_quarter`, `three_quarter_back` |  |  | Instead of location: frame objects from this view. |
| `objects` | list of string |  |  | Objects to frame with view. Defaults to all visible meshes. |
| `lens` | number |  | `50.0` | Focal length in mm. |
| `orthographic` | boolean |  | `false` | Orthographic camera. |
| `make_active` | boolean |  | `true` | Make it the scene camera. |
| `dof_distance` | number |  |  | Focus distance in meters; turns on depth of field. |
| `fstop` | number |  | `2.8` | Aperture for depth of field. |

**Returns:** {object, location, rotation_deg, lens, orthographic, active}

**Example:**

```json
{"tool": "camera_create", "args": {"name": "Shot", "view": "three_quarter", "objects": ["Cube"], "orthographic": false}}
```

### world_set

Set the background and ambient light: a colour, or an HDRI image file.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `color` | list of number |  |  | Background colour. RGB 0-1 as seen on screen (a hex colour divided by 255). |
| `strength` | number |  | `1.0` | Brightness. |
| `hdri` | string |  |  | HDRI image file (.hdr/.exr) used for lighting and background. |
| `rotation_deg` | number |  | `0.0` | Rotate the HDRI about the vertical axis. |

**Returns:** {world, color, strength, hdri}

**Example:**

```json
{"tool": "world_set", "args": {"color": [0.05, 0.05, 0.06], "strength": 1.0}}
```

### render_settings

Read or change final-render settings. Every argument is optional; the current settings are returned.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `engine` | one of `eevee`, `cycles`, `workbench` |  |  | Render engine. |
| `resolution` | [integer, integer] |  |  | Width and height in pixels. |
| `samples` | integer |  |  | Samples per pixel. |
| `transparent` | boolean |  |  | Transparent background. |
| `fps` | integer |  |  | Frames per second. |
| `frame_start` | integer |  |  | First frame. |
| `frame_end` | integer |  |  | Last frame. |
| `view_transform` | string |  |  | Colour view transform, e.g. Standard, Filmic, AgX. |
| `exposure` | number |  |  | Exposure in stops. |
| `denoise` | boolean |  |  | Cycles denoising. |
| `device` | one of `cpu`, `gpu` |  |  | Cycles render device. gpu picks the best graphics card backend available and fails with NO_GPU when there is none. |

**Returns:** {engine, resolution, samples, transparent, fps, frame_start, frame_end, view_transform, exposure, camera, cycles_device}

**Example:**

```json
{"tool": "render_settings", "args": {"engine": "eevee", "resolution": [640, 360]}}
```

### camera_rig

Build a camera rig instead of keying the camera: the camera aims at an AIM empty and the move runs on a rig empty, on one axis with ease in and out. Kinds: dolly (tracks sideways), push_in (moves toward the subject), orbit (turns around it), crane (a boom limited to -25..60 degrees), static. handheld adds drift to the aim (0.6 degrees at scale 30 plus 0.15 at scale 6, a different phase per axis); rack_focus moves a FOCUS empty from one object to another over 8-14 frames (never animate the f-stop).

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `kind` | one of `dolly`, `push_in`, `orbit`, `crane`, `static` |  | `"dolly"` | Move. |
| `name` | string |  | `"ShotCam"` | Prefix for the rig objects. |
| `subject` | string |  |  | Object to frame and aim at. |
| `target` | [number, number, number] |  |  | Point to aim at when there is no subject. |
| `lens` | number |  | `50` | Focal length (mm). |
| `distance` | number |  |  | Camera distance (m). Defaults from the subject's size and the lens. |
| `height` | number |  |  | Camera height relative to the aim point (m). Default level with it. |
| `amount` | number |  |  | Size of the move: metres for dolly and push_in, degrees for orbit and crane. |
| `frame_start` | integer |  | `null` | First frame of the move. Default scene start. |
| `frame_end` | integer |  | `null` | Last frame of the move. Default scene end. |
| `handheld` | number |  | `0` | Handheld drift strength (0 off, 1 the handbook's amount). |
| `dof` | boolean |  | `false` | Turn on depth of field focused on the subject. |
| `fstop` | number |  | `2.8` | Aperture for depth of field (portrait 1.4-2.8, product 5.6-8, landscape 11+). |
| `rack_focus` | boolean |  | `false` | Pull focus from focus_from (or the subject) to focus_to. |
| `focus_from` | string |  |  | Rack focus start object. |
| `focus_to` | string |  |  | Rack focus end object. |
| `rack_frame` | integer |  | `null` | Frame the focus pull starts. Default the middle of the move. |
| `rack_frames` | integer |  | `12` | Length of the focus pull in frames (8-14; under 8 reads as a cut). |
| `make_active` | boolean |  | `true` | Make it the scene camera. |

**Returns:** {camera, collection, rig, kind, frames, distance, lens, moves, focus, notes}

**Example:**

```json
{"tool": "camera_rig", "args": {"kind": "orbit", "subject": "Statue", "amount": 60, "lens": 85, "dof": true}}
```

## Curves and text

### curve_create

Create a curve through points: a path, pipe, cable or profile. bevel_depth turns it into a tube; extrude into a ribbon.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Curve"` | Object name. |
| `points` | list of [number, number, number] | yes |  | Points in world space. |
| `kind` | one of `bezier`, `poly`, `nurbs` |  | `"bezier"` | Curve type. |
| `closed` | boolean |  | `false` | Join the last point to the first. |
| `bevel_depth` | number |  | `0.0` | Tube radius in meters. |
| `bevel_resolution` | integer |  | `4` | Roundness of the tube. |
| `extrude` | number |  | `0.0` | Ribbon half-width in meters. |
| `fill_caps` | boolean |  | `true` | Close the tube ends. |

**Returns:** {object, kind, points, length}

**Example:**

```json
{"tool": "curve_create", "args": {"name": "Pipe", "points": [[0, 0, 0], [0, 0, 1], [1, 0, 1]], "bevel_depth": 0.05}}
```

### text_create

Create 3D text.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Text"` | Object name. |
| `text` | string | yes |  | The text. |
| `size` | number |  | `1.0` | Letter height in meters. |
| `extrude` | number |  | `0.0` | Depth in meters. |
| `bevel_depth` | number |  | `0.0` | Edge bevel in meters. |
| `align` | one of `LEFT`, `CENTER`, `RIGHT` |  | `"CENTER"` | Horizontal alignment. |
| `location` | [number, number, number] |  | `[0.0, 0.0, 0.0]` | World position. |
| `rotation_deg` | [number, number, number] |  | `[90.0, 0.0, 0.0]` | Rotation; [90,0,0] stands the text upright facing the front view. |
| `to_mesh` | boolean |  | `false` | Convert to a mesh so mesh tools work on it. |

**Returns:** {object, type, dimensions}

**Example:**

```json
{"tool": "text_create", "args": {"name": "Sign", "text": "OPEN", "size": 0.3, "extrude": 0.02}}
```

### object_convert

Convert an object to a mesh (curves, text, surfaces, metaballs; modifiers applied) or a mesh to a curve.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Object. Defaults to the active object. |
| `target` | one of `MESH`, `CURVE` |  | `"MESH"` | Result type. |

**Returns:** {object, type, verts}

**Example:**

```json
{"tool": "object_convert", "args": {"object": "Pipe", "target": "MESH"}}
```

## Rigging

### armature_create

Create a skeleton from a list of bones with head and tail positions in world space.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Armature"` | Armature name. |
| `bones` | list of object | yes |  | Bones: {name, head:[x,y,z], tail:[x,y,z], parent, connect, roll_deg}. Parents must come before children. |

**Returns:** {object, bones:[{name, parent, length}]}

**Example:**

```json
{"tool": "armature_create", "args": {"name": "Rig", "bones": [{"name": "Root", "head": [0, 0, 0], "tail": [0, 0, 0.5]}, {"name": "Tip", "head": [0, 0, 0.5], "tail": [0, 0, 1], "parent": "Root", "connect": true}]}}
```

### armature_bind

Skin a mesh to an armature so the bones deform it. automatic picks for you: a mesh made of separate simple blocks is bound by parts (each block follows the bone running through it and bends only where a joint crosses it), anything else gets smooth weights. envelope uses bone radii; empty makes empty groups to fill with vertex_group. Reports the method used and vertices per bone.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `armature` | string | yes |  | Armature object. |
| `method` | one of `automatic`, `parts`, `smooth`, `envelope`, `empty` |  | `"automatic"` | How weights are made. parts: rigid jointed pieces (blocky characters, robots, toys). smooth: one continuous skin (organic characters). |

**Returns:** {object, armature, method, groups:{bone: vertex_count}, unweighted_vertices, parts:{rigid, jointed}, note}

**Example:**

```json
{"tool": "armature_bind", "args": {"object": "Cube", "armature": "Rig"}}
```

### pose_bone

Pose a bone: set its rotation, location or scale, optionally keyframing at a frame. reset clears the pose of the bone, or of every bone when no bone is given.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `armature` | string | yes |  | Armature object. |
| `bone` | string |  |  | Bone name. |
| `rotation_deg` | [number, number, number] |  |  | Rotation in degrees, XYZ, in the bone's own axes. |
| `location` | [number, number, number] |  |  | Offset from rest, bone axes. |
| `scale` | [number, number, number] |  |  | Scale. |
| `frame` | integer |  |  | Insert keyframes for what was set at this frame. |
| `reset` | boolean |  | `false` | Return to the rest pose. |

**Returns:** {armature, bone, rotation_deg, location, scale, keyed_frame, tail_world}

**Example:**

```json
{"tool": "pose_bone", "args": {"armature": "Rig", "bone": "Tip", "rotation_deg": [45, 0, 0]}}
```

### vertex_group

Vertex groups and weights: assign a weight to the selected vertices (or all), remove a group, or list groups with their vertex counts.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh object. Defaults to the active object. |
| `action` | one of `assign`, `remove`, `list` |  | `"list"` | What to do. |
| `name` | string |  |  | Group name. |
| `weight` | number |  | `1.0` | Weight 0-1. |
| `vertices` | one of `selected`, `all` |  | `"selected"` | Which vertices. |
| `indices` | list of integer |  |  | Explicit vertex indices instead. |

**Returns:** {object, groups:[{name, vertices}]}

**Example:**

```json
{"tool": "vertex_group", "args": {"object": "Cube", "action": "assign", "name": "Top", "indices": [1, 3, 5, 7]}}
```

### socket_add

Add a named attachment point for the engine: an empty called SOCKET_<name> parented to the mesh (or to a bone), which Unreal's FBX import turns into a static-mesh socket and other engines keep as a child node. Use it for where a weapon, muzzle flash, light, handle or held item attaches. Place it at the attachment pivot, not at the part's centre.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string | yes | `null` | Mesh (or armature) the socket belongs to. |
| `name` | string | yes | `null` | Socket name, e.g. Muzzle, Grip, Light, Weapon_R. |
| `at` | one of `center`, `top`, `bottom`, `front`, `back`, `left`, `right` |  | `"top"` | Where on the bounding box: center, top, bottom, front, back, left or right (ignored with location or bone). |
| `location` | [number, number, number] |  |  | World position; overrides at. |
| `offset` | [number, number, number] |  | `[0, 0, 0]` | Added to the position, metres. |
| `rotation_deg` | [number, number, number] |  | `[0, 0, 0]` | Orientation of the socket (its X axis is forward in Unreal). |
| `bone` | string |  | `null` | Bone to attach to on a skinned mesh or armature; the socket starts at the bone's tail. |

**Returns:** {socket, parent, location, note}

**Example:**

```json
{"tool": "socket_add", "args": {"object": "SM_Rifle", "name": "Muzzle", "at": "front"}}
```

### pose_test

Bend a skinned body to the extreme poses reviewers use and measure what breaks, then put it back. People: elbow 120 degrees, arm raised 150, crouch, forearm twist 90, head turn, spine bend. Four-legged animals: front and hind leg lifts, the gallop curve of the back, head turn, jaw open, tail swing. For each pose: skin that passes through itself, faces that collapse, volume lost at the joint, the candy-wrapper collapse of a twisted limb (it needs twist bones), and stretched edges. image=true renders the poses on one sheet.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the body. Defaults to every visible mesh. |
| `poses` | list of string |  |  | Poses to test. Default: all for the rig type. People: elbow_bend, arm_raise, knee_crouch, forearm_twist, head_turn, spine_bend. Animals: front_leg_lift, hind_leg_lift, gallop_curve, head_turn, jaw_open, tail_swing. |
| `strength` | number |  | `1.0` | Scale every angle (0.5 tests halfway, as face and body shapes should be). |
| `image` | boolean |  | `false` | Render the posed body for each pose on one sheet. |
| `filepath` | string |  | `null` | PNG path for the sheet. Default: pose_test.png in the output folder. |

**Returns:** {object, armature, rig, poses:[{pose, bones, faces, collapsed_share, max_stretch, min_squash, volume_kept, self_intersecting_share, twist_ring_kept}], worst, image, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "pose_test", "args": {"objects": ["Person"], "image": true}}
```

### face_shapes_check

Check facial blend shapes (shape keys) against Apple's 52 ARKit shapes that face capture and engines drive by name: which are present by group (brow 5, cheek 3, eye 14, jaw 4, mouth 23, nose 2, tongue 1), shapes under another spelling, shapes whose Left moves the face's right (left and right are the face's own sides), shapes that move nothing or move vertices too far, and left/right pairs of unequal strength.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the body. Defaults to every visible mesh. |
| `standard` | one of `arkit`, `none` |  | `"arkit"` | arkit: report the 52-shape coverage. none: only names, sides and strength. |
| `facing` | one of `-Y`, `+Y` |  | `"-Y"` | Which way the face looks (ModelForge kits look down -Y, so their left is +X). |
| `target` | one of `animation`, `capture` |  | `"animation"` | capture: missing ARKit shapes are a medium finding. |

**Returns:** {objects, shapes:[{object, shape, arkit, rename_to, max_move, moves_side, face_side, side_flipped, empty}], arkit_found, coverage, missing, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "face_shapes_check", "args": {"objects": ["Head"]}}
```

### create_vr_avatar

Build a VR body driven by three tracked points (headset and two controllers) that has nothing to get wrong: a head, two hands and arms, cut off at the waist with no legs (nothing to slide or pop). The body hangs under the head and turns with the head's yaw only, so the horizon never tilts. Each hand copies its controller, clamped to the arm's reach from the shoulder; each arm is a capsule that stretches from shoulder to hand every frame (arm scale = distance / rest length). style=primate adds a muzzle, a brow ridge and ears for an ape-like look. Adds a hidden body collider. demo=true keys the hands pushing the ground in turn. Original design: drive the <name>_VR_Head and <name>_VR_Hand.L/.R empties from your engine's tracking.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Avatar"` | Name prefix for the avatar's objects. |
| `height` | number |  | `1.75` | The player's real height in meters: the eye height is set from it (about 93.6%). |
| `arm_length` | number |  |  | Shoulder to palm reach in meters. Default 0.45 x height (long, ape-like arms). |
| `arm_thickness` | number |  | `1.0` | Multiply the arm radius. |
| `arm_style` | one of `volume`, `rubber` |  | `"volume"` | volume: the arm thins as it stretches. rubber: keeps its thickness. |
| `style` | one of `primate`, `simple` |  | `"primate"` | primate: muzzle, brow ridge, ears. simple: a round head. |
| `torso` | boolean |  | `true` | Add an upper torso cut at the waist. |
| `color` | [number, number, number] |  | `[0.24, 0.2, 0.18]` | Body colour, sRGB 0-1. |
| `face_color` | [number, number, number] |  | `[0.05, 0.05, 0.05]` | Eye colour, sRGB 0-1. |
| `demo` | boolean |  | `false` | Key a looping push with the hands so the rig can be seen working. |
| `demo_frames` | integer |  | `48` | Length of the demo loop. |

**Returns:** {name, collection, height, eye_height, arm_length, max_reach_from_head, tracked:{head, left_hand, right_hand}, body, arms:{l|r:{shoulder, hand_follow, hand, arm, tracked}}, collider, triangles, demo, how_it_works}

**Example:**

```json
{"tool": "create_vr_avatar", "args": {"name": "Ape", "height": 1.7, "demo": true}}
```

## Kits

### create_housing

Make the body of a device or appliance (radio, speaker, console, toaster, phone, box) as a finished rounded shell in one call, instead of a cube: real rounded corners and softened edges, an optional metal trim band round the front, and optional rubber feet, with finished materials. Then mount parts on it with create_grille, create_knob, create_handle and surface_panel (on=<body>). Sits on location (bottom centre) at ground level.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Housing"` | Name of the body object; parts get suffixes (_Trim, _Feet). |
| `size` | [number, number, number] | yes |  | Width (X), depth (Y), height (Z) of the shell in meters, without feet. |
| `location` | [number, number, number] |  | `[0, 0, 0]` | Bottom centre of the housing (feet included). |
| `corner_radius` | number |  |  | Radius of the vertical corners in meters. Default: 12% of the smaller of width and depth. |
| `edge_radius` | number |  |  | Radius of the top and bottom edges in meters. Default: 8% of the smallest dimension. |
| `taper` | number |  | `0.0` | Narrow the top by this fraction (0.05 is a slight lean-in). |
| `segments` | integer |  | `4` | Segments per rounded edge. |
| `preset` | one of `wood`, `car_paint`, `painted_metal`, `chrome`, `brushed_metal`, `worn_metal`, `brass`, `rubber`, `plastic`, `bakelite`, `glass`, `clear_glass`, `ceramic`, `fabric`, `leather`, `skin`, `paper`, `stone`, `emissive` |  | `"painted_metal"` | Look of the shell. |
| `color` | [number, number, number] |  |  | Shell colour as seen on screen (sRGB 0-1). |
| `trim` | boolean |  | `false` | Add a thin metal band round the front face. |
| `trim_preset` | one of `wood`, `car_paint`, `painted_metal`, `chrome`, `brushed_metal`, `worn_metal`, `brass`, `rubber`, `plastic`, `bakelite`, `glass`, `clear_glass`, `ceramic`, `fabric`, `leather`, `skin`, `paper`, `stone`, `emissive` |  | `"chrome"` | Look of the trim band. |
| `feet` | boolean |  | `true` | Add four small rubber feet under the corners. |
| `foot_height` | number |  | `0.008` | Feet height in meters. |
| `foot_radius` | number |  |  | Feet radius in meters. Default: 6% of the smaller of width and depth. |
| `collection` | boolean |  | `true` | Put the parts in a collection named after the housing. |

**Returns:** {objects, body, dimensions, lowest_z, front_y, top_z, note}

**Example:**

```json
{"tool": "create_housing", "args": {"name": "Radio", "size": [0.3, 0.12, 0.17], "corner_radius": 0.03, "preset": "painted_metal", "color": [0.36, 0.62, 0.6], "trim": true}}
```

### create_grille

Make a speaker grille, vent or guard as a finished part mounted on a surface: a rounded frame, slats or bars or a perforated plate, and a dark backing so the openings read. Use for radios, speakers, heaters, fans, computer cases, car grilles. Give on=<object>, side and at to put it on that object's surface.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Grille"` | Object name. |
| `size` | [number, number] | yes |  | Width and height of the grille in meters. |
| `style` | one of `slats_horizontal`, `slats_vertical`, `bars`, `holes` |  | `"slats_horizontal"` | slats_horizontal or slats_vertical: flat rounded slats. bars: round rods. holes: a perforated plate. |
| `count` | integer |  | `9` | Number of slats or bars, or holes across for the perforated plate. |
| `fill` | number |  | `0.55` | How much of each pitch is solid (slat thickness or plate between holes). |
| `slat_angle_deg` | number |  | `0.0` | Tilt of each slat, like louvres. |
| `depth` | number |  | `0.008` | How far the grille stands out of the surface, in meters. |
| `frame_width` | number |  |  | Frame width in meters; 0 for no frame. Default: 7% of the smaller side. |
| `corner_ratio` | number |  | `0.15` | Frame corner radius as a fraction of the smaller side. |
| `frame_preset` | one of `wood`, `car_paint`, `painted_metal`, `chrome`, `brushed_metal`, `worn_metal`, `brass`, `rubber`, `plastic`, `bakelite`, `glass`, `clear_glass`, `ceramic`, `fabric`, `leather`, `skin`, `paper`, `stone`, `emissive` |  | `"chrome"` | Look of the frame. |
| `frame_color` | [number, number, number] |  |  | Frame colour (sRGB). |
| `slat_preset` | one of `wood`, `car_paint`, `painted_metal`, `chrome`, `brushed_metal`, `worn_metal`, `brass`, `rubber`, `plastic`, `bakelite`, `glass`, `clear_glass`, `ceramic`, `fabric`, `leather`, `skin`, `paper`, `stone`, `emissive` |  | `"bakelite"` | Look of the slats, bars or plate. |
| `slat_color` | [number, number, number] |  |  | Slat colour (sRGB). |
| `backing_color` | [number, number, number] |  | `[0.13, 0.13, 0.13]` | Colour behind the openings. |
| `on` | string |  |  | Object to mount the part on. The part is placed on that object's real surface, facing out, with no gap. Leave out to place it freely at location. |
| `side` | one of `front`, `back`, `left`, `right`, `top`, `bottom` |  | `"front"` | Which side of the on object: front is -Y, back +Y, left -X, right +X, top +Z. |
| `at` | [number, number] |  | `[0.5, 0.5]` | Where on that side, as (u, v) from 0 to 1 across that side's bounding box: u left to right as you face that side, v bottom to top (on top: front to back). [0.5, 0.5] is the middle. |
| `location` | [number, number, number] |  | `[0, 0, 0]` | Free placement when on is not given: the part's base point. |
| `embed` | number |  | `0.0005` | How far the part sinks into the surface, in meters, so no gap shows. |
| `parent` | boolean |  | `true` | Parent the part to the on object so they move together. |

**Returns:** {object, style, count, dimensions, placement, center}

**Example:**

```json
{"tool": "create_grille", "args": {"name": "Grille", "on": "Radio", "side": "front", "at": [0.33, 0.5], "size": [0.14, 0.11], "style": "slats_horizontal", "count": 8}}
```

### create_knob

Make a control as a finished part mounted on a surface: knob (skirt, knurled body, domed cap, pointer), dial (bezel ring, face with tick marks, needle, glass), button or toggle switch. Use for radios, amplifiers, ovens, dashboards, machines, cabinet knobs. Give on=<object>, side and at to put it on that object's surface.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Knob"` | Object name. |
| `style` | one of `knob`, `dial`, `button`, `toggle` |  | `"knob"` | knob, dial, button or toggle. |
| `radius` | number | yes |  | Radius in meters (a dial's face radius). |
| `height` | number |  |  | How far it stands out, in meters. Default: 0.9 x radius for a knob, 0.25 x radius for a dial. |
| `flutes` | integer |  | `24` | Knurling grooves round a knob; 0 for smooth. |
| `ticks` | integer |  | `21` | Tick marks on a dial. |
| `needle_deg` | number |  | `-30.0` | Dial needle angle, 0 straight up. |
| `segments` | integer |  | `40` | Round segments. |
| `preset` | one of `wood`, `car_paint`, `painted_metal`, `chrome`, `brushed_metal`, `worn_metal`, `brass`, `rubber`, `plastic`, `bakelite`, `glass`, `clear_glass`, `ceramic`, `fabric`, `leather`, `skin`, `paper`, `stone`, `emissive` |  | `"bakelite"` | Look of the knob or the dial's bezel. |
| `color` | [number, number, number] |  |  | Main colour (sRGB). |
| `accent_preset` | one of `wood`, `car_paint`, `painted_metal`, `chrome`, `brushed_metal`, `worn_metal`, `brass`, `rubber`, `plastic`, `bakelite`, `glass`, `clear_glass`, `ceramic`, `fabric`, `leather`, `skin`, `paper`, `stone`, `emissive` |  | `"chrome"` | Look of the pointer, ticks or toggle base. |
| `accent_color` | [number, number, number] |  |  | Accent colour (sRGB). |
| `face_color` | [number, number, number] |  |  | Dial face colour (sRGB). |
| `glass` | boolean |  | `false` | Cover a dial with a clear glass dome (shows best in Cycles). |
| `on` | string |  |  | Object to mount the part on. The part is placed on that object's real surface, facing out, with no gap. Leave out to place it freely at location. |
| `side` | one of `front`, `back`, `left`, `right`, `top`, `bottom` |  | `"front"` | Which side of the on object: front is -Y, back +Y, left -X, right +X, top +Z. |
| `at` | [number, number] |  | `[0.5, 0.5]` | Where on that side, as (u, v) from 0 to 1 across that side's bounding box: u left to right as you face that side, v bottom to top (on top: front to back). [0.5, 0.5] is the middle. |
| `location` | [number, number, number] |  | `[0, 0, 0]` | Free placement when on is not given: the part's base point. |
| `embed` | number |  | `0.0005` | How far the part sinks into the surface, in meters, so no gap shows. |
| `parent` | boolean |  | `true` | Parent the part to the on object so they move together. |

**Returns:** {object, style, dimensions, placement, center}

**Example:**

```json
{"tool": "create_knob", "args": {"name": "TuningDial", "on": "Radio", "side": "front", "at": [0.72, 0.6], "style": "dial", "radius": 0.035, "preset": "chrome"}}
```

### create_handle

Make a carry handle, bail or pull as a finished part on top of (or on any side of) an object: arc (a curved bail), bar (a U-shaped pull with rounded bends) or strap (a flat leather band), with mounting blocks at both ends. Use for radios, cases, bags, drawers, doors, buckets, lanterns.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Handle"` | Object name. |
| `style` | one of `arc`, `bar`, `strap` |  | `"arc"` | arc, bar or strap. |
| `span` | number | yes |  | Distance between the two ends, in meters. |
| `height` | number | yes |  | How high the handle rises above the surface, in meters. |
| `radius` | number |  | `0.006` | Thickness (radius) of the grip in meters. |
| `mounts` | boolean |  | `true` | Add a rounded mounting block at each end. |
| `preset` | one of `wood`, `car_paint`, `painted_metal`, `chrome`, `brushed_metal`, `worn_metal`, `brass`, `rubber`, `plastic`, `bakelite`, `glass`, `clear_glass`, `ceramic`, `fabric`, `leather`, `skin`, `paper`, `stone`, `emissive` |  | `"chrome"` | Look of the grip. |
| `color` | [number, number, number] |  |  | Grip colour (sRGB). |
| `mount_preset` | one of `wood`, `car_paint`, `painted_metal`, `chrome`, `brushed_metal`, `worn_metal`, `brass`, `rubber`, `plastic`, `bakelite`, `glass`, `clear_glass`, `ceramic`, `fabric`, `leather`, `skin`, `paper`, `stone`, `emissive` |  | `"chrome"` | Look of the mounting blocks. |
| `mount_color` | [number, number, number] |  |  | Mount colour (sRGB). |
| `on` | string |  |  | Object to mount the part on. The part is placed on that object's real surface, facing out, with no gap. Leave out to place it freely at location. |
| `side` | one of `front`, `back`, `left`, `right`, `top`, `bottom` |  | `"top"` | Which side of the on object (top by default). |
| `at` | [number, number] |  | `[0.5, 0.5]` | Where on that side, as (u, v) from 0 to 1 across that side's bounding box: u left to right as you face that side, v bottom to top (on top: front to back). [0.5, 0.5] is the middle. |
| `location` | [number, number, number] |  | `[0, 0, 0]` | Free placement when on is not given: the part's base point. |
| `embed` | number |  | `0.0005` | How far the part sinks into the surface, in meters, so no gap shows. |
| `parent` | boolean |  | `true` | Parent the part to the on object so they move together. |

**Returns:** {object, style, dimensions, placement}

**Example:**

```json
{"tool": "create_handle", "args": {"name": "Handle", "on": "Radio", "side": "top", "span": 0.2, "height": 0.05, "radius": 0.006, "style": "arc"}}
```

### surface_panel

Lay a thin panel onto the real surface of an object, following its curves: windows and windscreens on a car body, a screen or label on a device, a glass face, a badge, a painted stripe or a decal-like patch. Give a rounded rectangle (size, corner_radius) or any outline. It sits offset mm above the surface so it never z-fights.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Panel"` | Object name. |
| `on` | string | yes |  | Object to lay the panel on. |
| `side` | one of `front`, `back`, `left`, `right`, `top`, `bottom` |  | `"front"` | Which side of the on object. |
| `at` | [number, number] |  | `[0.5, 0.5]` | Centre of the panel as (u, v) on that side, 0 to 1 (see create_grille). |
| `size` | [number, number] |  | `[0.1, 0.1]` | Width and height of the panel in meters (ignored when outline is given). |
| `corner_radius` | number |  | `0.005` | Corner radius in meters. |
| `outline` | list of [number, number] |  |  | Optional outline as [x, y] points in meters around the at point, counter-clockwise, x to the right and y up as you face that side. |
| `normal` | one of `side`, `surface` |  | `"side"` | side: project straight along the side's direction (best for windows). surface: tilt to the surface at the centre. |
| `offset` | number |  | `0.0015` | Height above the surface in meters. |
| `thickness` | number |  | `0.0` | Give the panel a thickness in meters (0 = a single sheet). |
| `resolution` | integer |  | `28` | Grid cells across; more follows curves more closely. |
| `preset` | one of `wood`, `car_paint`, `painted_metal`, `chrome`, `brushed_metal`, `worn_metal`, `brass`, `rubber`, `plastic`, `bakelite`, `glass`, `clear_glass`, `ceramic`, `fabric`, `leather`, `skin`, `paper`, `stone`, `emissive`, `flat` |  | `"glass"` | Material look, or flat for a plain colour. |
| `color` | [number, number, number] |  |  | Colour (sRGB). |
| `roughness` | number |  | `0.4` | Roughness for preset=flat. |
| `emission` | number |  | `0.0` | Glow strength for preset=flat (screens, lamps). |
| `parent` | boolean |  | `true` | Parent the panel to the object. |

**Returns:** {object, faces, dimensions, normal, note}

**Example:**

```json
{"tool": "surface_panel", "args": {"name": "Screen", "on": "Console", "side": "front", "at": [0.5, 0.6], "size": [0.12, 0.07], "preset": "flat", "color": [0.1, 0.4, 0.5], "emission": 2}}
```

### snap_to_surface

Move an object until it touches another object's surface (or the ground) with no gap, optionally sinking it in a little. Fixes the commonest assembly mistake: parts floating next to what they belong to. With no target it sits the object on z = 0. The direction defaults to straight at the target's centre.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string | yes |  | Object to move. |
| `target` | string |  |  | Object to touch. Leave out to sit on the ground (z = 0). |
| `direction` | [number, number, number] |  |  | Direction to move in (world). Default: toward the target's centre, or down to the ground. |
| `embed` | number |  | `0.0` | Sink this far into the target, in meters, so the joint has no visible seam. |
| `with_children` | boolean |  | `true` | Measure the object together with its children. |

**Returns:** {object, moved, distance, onto, note}

**Example:**

```json
{"tool": "snap_to_surface", "args": {"object": "Head", "target": "Body", "direction": [0, 0, -1], "embed": 0.01}}
```

### create_container

Make a barrel or a wooden crate as a finished prop in one call. barrel: bulging staves with real grooves between them and a little variation, recessed board lids, raised metal hoops with rivets. crate: planks with gaps, corner posts and diagonal braces. Materials included (wood with grain, worn metal).

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Barrel"` | Name of the main object. |
| `kind` | one of `barrel`, `crate` |  | `"barrel"` | barrel or crate. |
| `height` | number | yes |  | Height in meters. |
| `radius` | number | yes |  | Barrel radius at the ends, or half the crate's width, in meters. |
| `depth` | number |  |  | Crate depth in meters (default: same as width). |
| `location` | [number, number, number] |  | `[0, 0, 0]` | Bottom centre. |
| `bulge` | number |  | `1.12` | Barrel belly radius as a multiple of the end radius. |
| `staves` | integer |  | `18` | Number of barrel staves. |
| `stave_gap_deg` | number |  | `0.5` | Groove between staves, in degrees. |
| `hoops` | integer |  | `4` | Number of metal hoops. |
| `planks` | integer |  | `4` | Crate planks per side. |
| `board` | number |  |  | Crate board thickness in meters. |
| `color` | [number, number, number] |  |  | Wood colour (sRGB). |
| `metal_preset` | one of `wood`, `car_paint`, `painted_metal`, `chrome`, `brushed_metal`, `worn_metal`, `brass`, `rubber`, `plastic`, `bakelite`, `glass`, `clear_glass`, `ceramic`, `fabric`, `leather`, `skin`, `paper`, `stone`, `emissive` |  | `"worn_metal"` | Look of the hoops. |
| `metal_color` | [number, number, number] |  |  | Hoop colour (sRGB). |
| `seed` | integer |  | `1` | Variation seed. |
| `collection` | boolean |  | `true` | Put the parts in a collection. |

**Returns:** {objects, kind, dimensions, lowest_z, note}

**Example:**

```json
{"tool": "create_container", "args": {"name": "Barrel", "kind": "barrel", "height": 0.9, "radius": 0.28, "hoops": 4}}
```

### create_furniture

Make a piece of furniture as finished parts in one call: bookcase (sides, back, shelves with front lips, plinth, crown moulding, optionally filled with varied books), cupboard (panelled doors with knobs), drawers (a chest with panelled drawer fronts and knobs) or table (top, tapered legs, aprons). Every board is its own object, bevelled, with wood grain running along its length. Crown profiles: stepped, cove, ogee.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Bookcase"` | Name prefix of the parts. |
| `kind` | one of `bookcase`, `cupboard`, `drawers`, `table` |  | `"bookcase"` | bookcase, cupboard, drawers or table. |
| `size` | [number, number, number] | yes |  | Width (X), depth (Y), height (Z) in meters, crown included. |
| `location` | [number, number, number] |  | `[0, 0, 0]` | Bottom centre. |
| `board` | number |  | `0.019` | Board thickness in meters. |
| `shelves` | integer |  | `4` | Shelves between bottom and top (a bookcase with 5 shelves counting the bottom has shelves=4). |
| `plinth_height` | number |  | `0.08` | Height of the plinth (base) in meters; 0 for none. |
| `crown` | one of `none`, `stepped`, `cove`, `ogee` |  | `"cove"` | Crown moulding profile at the top. |
| `crown_height` | number |  | `0.08` | Crown moulding height in meters. |
| `crown_depth` | number |  |  | How far the crown overhangs, in meters. Default: 0.9 x its height. |
| `fill` | one of `books`, `none` |  | `"books"` | Bookcase contents: books or none. |
| `fill_density` | number |  | `0.85` | How full the shelves are, 0 to 1. |
| `doors` | integer |  | `2` | Cupboard doors. |
| `drawers` | integer |  | `4` | Number of drawers. |
| `leg_size` | number |  |  | Table leg thickness in meters. |
| `color` | [number, number, number] |  |  | Wood colour (sRGB). Warm brown by default. |
| `handle_preset` | one of `wood`, `car_paint`, `painted_metal`, `chrome`, `brushed_metal`, `worn_metal`, `brass`, `rubber`, `plastic`, `bakelite`, `glass`, `clear_glass`, `ceramic`, `fabric`, `leather`, `skin`, `paper`, `stone`, `emissive` |  | `"brass"` | Look of knobs. |
| `seed` | integer |  | `3` | Variation seed for books. |
| `collection` | boolean |  | `true` | Put the parts in a collection. |

**Returns:** {objects, kind, dimensions, lowest_z, collection, note}

**Example:**

```json
{"tool": "create_furniture", "args": {"name": "Bookcase", "kind": "bookcase", "size": [0.9, 0.3, 2.0], "shelves": 4, "crown": "cove", "fill": "books"}}
```

### create_vehicle

Make a finished road vehicle in one call: hatchback, sedan, coupe, suv, van or pickup. A smooth lofted body with the right side profile for the kind, cab that leans in above the belt line, real cut wheel arches, recessed dark windows with pillars and frames, glowing head and tail lights, grille, number plates, dark bumpers and sills, door handles, mirrors, and four detailed wheels touching the ground. Front is -Y. Give size to match a brief; everything scales with it.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Car"` | Name of the body; parts get suffixes. |
| `kind` | one of `hatchback`, `sedan`, `coupe`, `suv`, `van`, `pickup` |  | `"hatchback"` | Body style. |
| `size` | [number, number, number] |  |  | Length (Y), width (X), height (Z) in meters (a larger width is taken as the length), wheels and mirrors excluded from width. Default per kind (hatchback 3.9 x 1.75 x 1.48). |
| `location` | [number, number, number] |  | `[0, 0, 0]` | Point on the ground under the middle of the car. |
| `color` | [number, number, number] |  |  | Paint colour (sRGB). Default red. |
| `paint_preset` | one of `wood`, `car_paint`, `painted_metal`, `chrome`, `brushed_metal`, `worn_metal`, `brass`, `rubber`, `plastic`, `bakelite`, `glass`, `clear_glass`, `ceramic`, `fabric`, `leather`, `skin`, `paper`, `stone`, `emissive` |  | `"car_paint"` | Look of the paint. |
| `glass_color` | [number, number, number] |  |  | Window colour (sRGB). Default near-black tint. |
| `wheel_radius` | number |  |  | Tyre radius in meters. Default from the height and kind. |
| `wheel_style` | one of `spokes`, `disc` |  | `"spokes"` | spokes (alloy) or disc (steel / hub cap). |
| `ground_clearance` | number |  |  | Gap under the body in meters. Default 0.42 x wheel radius. |
| `arch_ratio` | number |  | `1.14` | Wheel arch radius as a multiple of the tyre radius. |
| `tumblehome` | number |  | `0.2` | How much the cab leans in above the belt line, 0 to 0.4. |
| `boxiness` | number |  | `5.0` | Cross-section squareness: 2.5 rounded, 5 a modern car, 8 very boxy. |
| `light_glow` | number |  | `0.0` | How strongly the head and tail lights glow. 0 (default): off, as in a daylight photograph, clear lenses over chrome reflectors. 2 to 4: switched on, for night scenes. |
| `detail` | integer |  | `36` | Body smoothness (stations along the length = 2 x detail). |
| `collection` | boolean |  | `true` | Put the parts in a collection. |

**Returns:** {objects, body, kind, dimensions, lowest_z, body_clearance, wheel_radius, axles_y, glass_faces, note}

**Example:**

```json
{"tool": "create_vehicle", "args": {"name": "Hatchback", "kind": "hatchback", "size": [3.6, 1.6, 1.5], "color": [0.75, 0.05, 0.04]}}
```

### create_character

Make a whole humanoid character in one call, with correct proportions from the head-count canon (realistic 7.5 heads tall, stylised 5.5, chibi 3.5): head on a real neck, shoulders, chest, waist, hips, arms that reach mid-thigh, hands with thumbs, legs and shoes, fused into one smooth skin and reduced to a triangle budget. Coloured by zone (skin, shirt with short or long sleeves, trousers, shoes), with eyes, mouth and hair. Optionally rigged (17 bones with standard names, skinned) and given a looping walk. Front is -Y, feet on z = 0. With realistic proportions (heads_tall 6.5 or more) the body is a real adult's (ribcage, shoulder girdle, chest, arm and leg muscle masses joined smoothly like flesh, a relaxed bent elbow, hands with fingers and thumb, a shirt that hangs from the chest, straight trouser legs, shaped shoes), the head is built from its anatomy (jaw, chin, cheekbones, brow ridge, nose), the eyes are life-size with a clear cornea under eyelids, the lips are shaped, hair is real strands over the scalp, and the clothes end in clean hems and sit just off the skin.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Character"` | Name of the body; parts get suffixes (_Face, _Hair, _Rig). |
| `height` | number |  | `1.75` | Total height in meters. |
| `heads_tall` | number |  | `7.5` | Proportion: 7.5 realistic adult, 6.5 heroic teen, 5.5 stylised, 4.5 cartoon, 3.5 chibi. |
| `build` | one of `slim`, `average`, `heavy`, `muscular` |  | `"average"` | Body build. |
| `body_type` | one of `neutral`, `masculine`, `feminine` |  | `"neutral"` | Body shape. |
| `location` | [number, number, number] |  | `[0, 0, 0]` | Point between the feet on the ground. |
| `arm_spread_deg` | number |  | `12.0` | Arms out from the sides (an A-pose of 10 to 20 degrees skins best). |
| `sleeves` | one of `none`, `short`, `long` |  | `"short"` | Shirt sleeves. |
| `skin_color` | [number, number, number] |  |  | Skin colour (sRGB). |
| `shirt_color` | [number, number, number] |  |  | Shirt colour (sRGB). Default blue. |
| `trousers_color` | [number, number, number] |  |  | Trousers colour (sRGB). Default brown. |
| `shoes_color` | [number, number, number] |  |  | Shoes colour (sRGB). |
| `hair` | one of `none`, `short`, `long` |  | `"short"` | Hair style. |
| `hair_color` | [number, number, number] |  |  | Hair colour (sRGB). |
| `eye_color` | [number, number, number] |  |  | Iris colour (sRGB). |
| `max_tris` | integer |  | `40000` | Triangle budget for the whole character: face and hair come out of it, and under 8,000 they are built lighter. Use 2500 for a game-ready low-poly character. Default 40000, enough to keep the face (jaw, cheekbones, nose, lips, eyelids); 3000 to 8000 for game characters. |
| `flat_shading` | boolean |  | `false` | Flat shading for a faceted low-poly look. |
| `voxel_size` | number |  |  | Detail size of the fused skin in meters. Default height / 120 (stylised / 95). |
| `rig` | boolean |  | `true` | Add an armature (hips, spine, chest, neck, head, shoulder/upper_arm/forearm/hand and thigh/shin/foot .L/.R) and skin the body to it. |
| `walk` | boolean |  | `false` | Also key a looping walk cycle (needs rig). |
| `walk_frames` | integer |  | `24` | Frames for one walk cycle (two steps). |
| `strand_hair` | boolean |  | `true` | With realistic proportions: grow real hair strands over the hair cap. false: the solid cap alone. |

**Returns:** {objects, body, body_tris, total_tris, dimensions, lowest_z, heads_tall, armature, bones, bind, walk_frames, note}

**Example:**

```json
{"tool": "create_character", "args": {"name": "Hero", "height": 1.0, "heads_tall": 5.5, "max_tris": 2500, "shirt_color": [0.15, 0.3, 0.7], "walk": true}}
```

### create_creature

Make a whole creature in one call as one fused, symmetric skin with real eyes set under a brow. toad: a sitting amphibian with a wide head, bulging eyes, a pressed-in mouth line, glands, folded back legs with webbed toes, front legs, warts, a lighter belly and mottling. quadruped: a four-legged animal from a species preset (fox, wolf, dog, cat, bear) that sets the head and snout, the ears (tall cupped pointed ears, floppy or round), the tail (big tufted bushy tail, thin, plain or stub), leg length, bulk and the coat markings: a fox gets a narrow snout with a black nose, tall pointed ears with dark backs, a bushy tail with a white tip, a white chest, muzzle and cheeks and dark socks; a wolf a grey coat with a darker saddle; a cat tabby stripes and slit pupils. Front is -Y, feet on z = 0. Quadrupeds come with real fur (fur=true, the default): several hundred thousand hair strands grown over the skin, coloured from the coat and its markings, short on the face, legs and paws, longer on the body, a ruff on foxes and wolves and a full brush on a bushy tail, combed back along the body and down the legs, rendered with a hair shader. Eyes have a clear cornea over a flecked iris, so they catch real reflections. Look at fur with studio_shot (look=photo); the neutral render_view modes show the skin under it. With rig=true the animal gets a game rig and, with walk=true, a walk or trot with the species' footfall order.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Creature"` | Name of the body. |
| `body_plan` | one of `toad`, `quadruped` |  | `"toad"` | Body plan. |
| `species` | one of `fox`, `wolf`, `dog`, `cat`, `bear` |  | `"dog"` | Quadruped species preset. |
| `size` | number |  |  | Body length (nose to rump, tail extra) in meters. Default: life size for the species (fox 0.65, wolf 1.15, dog 0.85, cat 0.46, bear 1.9) and 0.12 for the toad. |
| `location` | [number, number, number] |  | `[0, 0, 0]` | Point on the ground under the creature. |
| `color` | [number, number, number] |  |  | Main coat or back colour (sRGB). Default per species. |
| `belly_color` | [number, number, number] |  |  | Light colour: a toad's belly; a quadruped's chest, muzzle and tail tip markings (sRGB). |
| `spot_color` | [number, number, number] |  |  | Dark colour: a toad's mottling; a quadruped's socks, ear backs, saddle or stripes (sRGB). |
| `eye_color` | [number, number, number] |  |  | Iris colour (sRGB). |
| `markings` | boolean |  | `true` | Quadruped: paint the species' markings (white chest and muzzle, dark socks, tail tip, stripes). |
| `ear_style` | one of `pointed`, `floppy`, `round` |  |  | Quadruped ears, overriding the species: pointed (tall and cupped), floppy or round. |
| `tail_style` | one of `bushy`, `thin`, `plain`, `stub` |  |  | Quadruped tail, overriding the species: bushy (big and tufted), thin, plain or stub. |
| `bumps` | integer |  | `40` | Warts on a toad's back (each mirrored). |
| `bulk` | number |  |  | Quadruped heaviness, overriding the species: 0.75 a cat or fox, 1.0 a dog, 1.5 a bear. |
| `leg_length` | number |  |  | Quadruped leg length factor, overriding the species. |
| `snout` | number |  |  | Quadruped snout length factor, overriding the species: 0.45 a cat, 1.0 a dog, 1.35 a fox. |
| `roughness` | number |  |  | Skin roughness: 0.3 wet, 0.7 dry or furry. Default 0.45 for a toad, per species for fur. |
| `max_tris` | integer |  | `30000` | Triangle budget. |
| `voxel_size` | number |  |  | Detail size in meters. Default size / 150. |
| `seed` | integer |  | `7` | Variation seed for warts. |
| `fur` | boolean |  | `true` | Quadruped only: grow strand fur over the body (the realistic default). false: a bare sculpted skin with painted coat, faster and lighter, for stylised or low-poly work. |
| `fur_length` | number |  |  | Body fur length in meters. Default from the species (fox 4.5%, wolf 5%, dog 2.8%, cat 3%, bear 6% of the body length). Face, legs and paws are shorter in proportion. |
| `fur_density` | number |  | `1.0` | Strand density relative to the default (1). 2 doubles the strand count; 0.5 halves it. |
| `rig` | boolean |  | `false` | Quadruped only: add a 34-bone game rig (root on the floor, scapulae that slide, spine, chest, neck, head, a jaw hinged under the eye, ears, a 5-bone tail, and legs that bend the real way: elbow back, stifle forward, hock back), skinned with 4 clean influences. Fur follows the skin. |
| `walk` | boolean |  | `false` | With rig=true: key a looping in-place gait (see gait). |
| `gait` | one of `walk`, `trot` |  | `"walk"` | walk: 4 beats, left hind, left fore, right hind, right fore, 2-3 feet always down. trot: 2 beats, diagonal pairs together. |
| `walk_frames` | integer |  | `32` | Frames in one gait cycle. |

**Returns:** {objects, body, body_plan, species, body_tris, total_tris, dimensions, lowest_z, fur: {object, strands, length} when fur is grown, shoulder_height, armature, bones, gait, fur_follows_skin (with rig), note}

**Example:**

```json
{"tool": "create_creature", "args": {"name": "Toad", "body_plan": "toad", "size": 0.4, "color": [0.3, 0.45, 0.15], "belly_color": [0.85, 0.8, 0.55]}}
```

## Quality

### critique

Automatic art review: measures the model for the flaws reviewers mark down most and returns each with the tool call that fixes it, most serious first. Checks: parts floating free of everything (even by a few millimetres), the model hovering above or sinking below the ground, raw primitives with knife-sharp unbevelled edges, faceted curves, missing or flat colour-only materials, one material everywhere, too little detail, the camera framing (subject small, off-centre or cut off), and open requirements. Call it before finishing, fix from the top, and call it again. For the full graded review with real-world sizes, wall thickness, balance and presentation, use craft_review.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to review. Default: every visible mesh except the studio stage. |
| `expect_ground` | boolean |  | `true` | The model should stand on z = 0. |
| `contact_tolerance` | number |  |  | Gap in meters that still counts as touching. Default 0.4% of the model's size (at least 1.5 mm). |
| `low_poly_style` | boolean |  | `false` | The model is meant to be low-poly and faceted: don't report flat shading or low triangle counts. |
| `min_triangles` | integer |  | `800` | Fewer triangles than this is reported as too simple. |
| `max_islands_per_object` | integer |  | `400` | Skip the detached-piece check on objects with more separate pieces than this (scatter, particles). |
| `check_camera` | boolean |  | `true` | Check how the scene camera frames the model. |

**Returns:** {score 0-100, issues: [{severity, problem, objects, why, fix: {tool, args}}], passed, dimensions, triangles, objects, framing, next}

**Example:**

```json
{"tool": "critique", "args": {}}
```

### craft_review

The full review a senior artist gives, in one call: runs silhouette_read, scale_check, bevel_audit, detail_hierarchy, part_read_check, material_audit, palette_check, thickness_check, stability_check, topology_report, delivery_check and (with a camera) shot_check and render_audit (anatomy_check for figures), and scores them on one rubric: silhouette 15, proportion and scale 15, edges 10, detail 15, materials 15, construction 10, topology and delivery 10, presentation 10. Each axis is also rated 1-5: below 3 on any axis means not done, below 3 on silhouette or proportion means start again from the blockout. Name the destination: target print adds print_check; a skinned model adds rig_check. Returns a grade, a verdict, whether it ships, the fixes in order and the one to do next (focus: fix only that, then review again). Use it before finalize_asset.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `category` | string |  |  | What the model is (chair, mug, car, door, sword, person...), to compare with real sizes. Default: read from subject_facts, the requirements, collection and object names. |
| `figure` | boolean |  | `null` | The model is a character or creature figure. Default: from the category. |
| `style` | one of `realistic`, `heroic`, `stylized`, `chibi` |  | `"realistic"` | Proportion style for a figure. |
| `target` | one of `render`, `game`, `marketplace`, `web`, `print` |  | `"render"` | Where it goes: render, game, marketplace, web (as in delivery_check) or print (a 3D printer). |
| `process` | one of `fdm`, `sla`, `sls`, `mjf` |  | `null` | Printing process when target is print: fdm, sla, sls or mjf. |
| `engine` | one of `unreal`, `unity`, `godot`, `gltf` |  | `null` | Engine for game delivery (as in delivery_check): unreal, unity, godot or gltf. |
| `max_fixes` | integer |  | `8` | How many fixes to list. |

**Returns:** {score, grade, shippable, verdict, target, categories:[{category, weight, score, rating, checks, issues}], fix_first:[{category, severity, problem, fix, check}], focus, all_issues, skipped, note}

**Example:**

```json
{"tool": "craft_review", "args": {"objects": ["Radio", "Radio_Grille", "Radio_Knob_L", "Radio_Knob_R"], "category": "radio"}}
```

## Building in stages (start here)

### build_stage

Build a model in stages, from simple to full quality, and verify each stage before going on: plan (requirements, size, reference), blockout (primary forms at real size), forms (how parts meet, tapers, symmetry), details (bevels, panels, small parts on every side), surface (materials and colours), finish (critique, requirements, picture). action=check runs that stage's measured checks and renders a contact sheet you must open; action=advance moves on only when the check passed, nothing changed since, and you looked (looked=true, notes=what you saw). Silhouettes are kept when blockout, forms and details pass, and later checks fail if the approved form changed. Tools from a later stage add a stage_note to their result.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `action` | one of `start`, `status`, `check`, `advance`, `back`, `reset` |  | `"status"` | start: begin (gives the whole plan). check: run the current stage's gate and render it. advance: go to the next stage. back: return to an earlier stage. status: where you are. reset: forget the staged build. |
| `subject` | string |  |  | start: what you are making, in the user's words. |
| `kind` | one of `hard_surface`, `vehicle`, `character`, `creature`, `furniture`, `organic`, `scene`, `other` |  | `"other"` | start: kind of subject; hard_surface, vehicle, character, creature and furniture are checked for symmetry. |
| `destination` | one of `render`, `game`, `print`, `animation` |  | `"render"` | start: where it will be used. game sets a triangle budget; print checks for closed solids. |
| `symmetric` | boolean |  |  | Whether the subject should mirror left to right. Default from kind. |
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |
| `reference` | string |  |  | check at blockout: reference image name to compare the silhouette with. |
| `looked` | boolean |  | `false` | advance: true once you have opened the check's picture and judged it. |
| `notes` | string |  |  | advance: what you saw in the picture (or with force, why the gate is skipped). Recorded in the history. |
| `force` | boolean |  | `false` | advance despite a failed gate; the reason in notes is recorded. |
| `stage` | one of `plan`, `blockout`, `forms`, `details`, `surface`, `finish` |  | `"blockout"` | back: the stage to return to. |

**Returns:** {stage, now:{goal, do, avoid, look_for}, checks:[{check, status, detail, fix}], passed, image, look_for, history, next}

**Example:**

```json
{"tool": "build_stage", "args": {"action": "start", "subject": "a red retro radio, 30 cm wide", "kind": "hard_surface", "destination": "render"}}
```

## Checks Blender does not have

### symmetry_check

Measure how far a model is from mirror symmetry: every surface point's mirror image must land on the surface. Reports the share of the surface with no match, the worst places and which side they are on, per object. fix=snap pulls small drift back into symmetry (pairs averaged, centre-line vertices put on the plane). One-sided parts on purpose (a knob, a handle) show up as worst places; that is expected.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |
| `axis` | one of `x`, `y`, `z` |  | `"x"` | Mirror across this axis (x = left/right). |
| `plane` | one of `auto`, `world`, `bbox` |  | `"auto"` | auto: world 0 if the model is centred there, else its bounding-box centre. world or bbox to force one. |
| `plane_offset` | number |  |  | Exact plane position along the axis, in meters. |
| `tolerance` | number |  |  | Distance in meters that still counts as matching. Default 0.5% of the model's diagonal. |
| `max_fraction_off` | number |  | `0.02` | Share of unmatched surface still called symmetric. |
| `max_locations` | integer |  | `8` | Worst places to report. |
| `fix` | one of `none`, `snap` |  | `"none"` | snap: move each vertex with a mirror partner to the average of the pair. |

**Returns:** {symmetric, fraction_off, max_deviation, mean_deviation, plane, objects:[{object, max_deviation, fraction_off}], worst:[{at, object, deviation, meaning}], fixed}

**Example:**

```json
{"tool": "symmetry_check", "args": {"objects": ["Car_Body"], "axis": "x"}}
```

### surface_scan

Find the shading and surface artifacts artists look for by eye, on what actually renders (modifiers included): z-fighting (coplanar faces of two objects overlapping), a surface passing through itself, smooth shading stretched over hard edges (dark smears), warped n-gons on curved areas, 6+ edge poles that pinch under subdivision, spikes, and needle-thin triangles. Each issue gives a count, world locations and the fix.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |
| `hard_angle_deg` | number |  | `60.0` | Edges sharper than this that are smooth shaded count as smears. |
| `coplanar_tolerance` | number |  | `0.0001` | Distance between two faces, as a share of the model size, that counts as the same plane. |
| `max_faces_for_intersections` | integer |  | `150000` | Objects with more faces skip the intersection checks (they are slow). |
| `max_locations` | integer |  | `6` | Locations reported per issue. |

**Returns:** {clean, score, issues:[{severity, problem, objects, where, fix, why}], passed, faces_scanned, skipped}

**Example:**

```json
{"tool": "surface_scan", "args": {"objects": ["Radio"]}}
```

### edge_analysis

Read a mesh's edges the way a hard-surface artist does: a histogram of the angle between faces (by edge length), what kind of surface it is (flat panels, curved, mixed), and the angle that best separates the hard corners from the curves. mark=crease, bevel_weight, sharp or seam marks every edge above that angle; add_modifiers=true then adds the matching stack (crease: subdivision that keeps those edges crisp; bevel_weight: a bevel limited to them plus weighted normals; sharp: smooth shading with hard corners).

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string |  |  | Mesh to analyse. Defaults to the active object. |
| `angle_deg` | number |  |  | Hard-edge angle. Default: the suggested one. |
| `mark` | one of `none`, `crease`, `bevel_weight`, `sharp`, `seam` |  | `"none"` | What to mark the hard edges as. |
| `value` | number |  | `1.0` | Crease or bevel weight to give the marked edges. |
| `clear_others` | boolean |  | `true` | Unmark the edges below the angle. |
| `add_modifiers` | boolean |  | `false` | Add the modifier stack that uses the marks. |
| `bevel_width` | number |  |  | Bevel width in meters for mark=bevel_weight. Default 2% of the smallest dimension. |

**Returns:** {object, kind, suggested_angle_deg, hard_edges, hard_edge_length, share_by_length, histogram_deg, boundary_edges, marked, modifiers_added}

**Example:**

```json
{"tool": "edge_analysis", "args": {"object": "Hull", "mark": "bevel_weight", "add_modifiers": true}}
```

### repetition_check

Find copies that read as a repeated stamp: groups of identical objects that all face the same way at the same size with the same material (rocks, plants, crates, buildings). fix=vary turns and resizes them a little so the pattern hides.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |
| `min_copies` | integer |  | `3` | Smallest group to report. |
| `min_turn_deg` | number |  | `8.0` | Turn spread (about the vertical) below which a group is stamped. |
| `min_scale_variation` | number |  | `0.03` | Relative size spread below which a group is stamped. |
| `fix` | one of `none`, `vary` |  | `"none"` | vary: turn and resize the stamped groups. |
| `turn` | boolean |  | `true` | fix=vary: turn each copy about the vertical. |
| `scale_jitter` | number |  | `0.12` | fix=vary: size change up to this fraction. |
| `seed` | integer |  | `1` | Random seed. |

**Returns:** {groups:[{copies, objects, turn_spread_deg, scale_variation, material_sets, stamped, varied}], stamped_groups}

**Example:**

```json
{"tool": "repetition_check", "args": {"fix": "vary"}}
```

### topology_report

Judge a mesh's edge flow for what it is for, the way a topology reviewer does: share of quads, triangles and n-gons, poles (vertices with 3, 5, or 6+ edges) and how many sit on curved areas where they pinch under subdivision, warped n-gons, long thin quads, abrupt changes of face size, open and non-manifold edges, and the triangles it renders with. purpose=auto treats a mesh with a Subdivision modifier as a subdivision cage.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |
| `purpose` | one of `auto`, `subdivision`, `animation`, `game`, `print`, `render` |  | `"auto"` | What the mesh is for: subdivision (smooth cage), animation (deforms), game (triangle budget), print (closed solid), render. |
| `budget` | integer |  |  | purpose=game: the triangle budget. |
| `curve_radius` | number |  | `1.0` | A vertex counts as on a curve when the surface there bends with a radius smaller than this share of the object's size. |
| `max_report` | integer |  | `5` | Locations listed per problem. |

**Returns:** {objects:[{object, purpose, faces, quads, triangles, ngons, quad_share, poles:{3,5,6_plus}, poles_on_curves, stretched_quad_share, density_jump_share, warped_ngons, non_manifold_edges, open_edges, render_triangles}], issues:[{severity, problem, objects, fix, why}], score 0-100, passed}

**Example:**

```json
{"tool": "topology_report", "args": {"objects": ["Body"], "purpose": "subdivision"}}
```

### material_audit

Check materials against measured real-world values (the PBR rules texture artists work to): non-metal colours between sRGB 30 and 240 (nothing real is blacker than charcoal or whiter than snow), metals bright (180-255) because their colour is their reflectance, metallic 0 or 1 and never a uniform half, roughness not left at the default 0.5, not one flat value, and in the usual range for the material its name suggests (chrome, rubber, wood, fabric, skin ...), fully saturated colours, metal-named materials that are not metallic. Image textures and colour ramps are sampled. fix=safe repairs what can be repaired without changing the look: clamps colours into range, snaps half-metals, and replaces constant roughness by a gentle noise around a sensible value. Also: skin at IOR 1.4 (F0 0.028, not the 1.5 default) with a subsurface radius of millimetres, named metals against their measured colour (iron, steel, aluminium, copper, brass, gold, chrome, nickel), rust and blood as non-metals, blood that is red and opaque, cornea and sclera values, and the handbook's roughness ranges (wet blood 0.05-0.15, silk 0.15-0.45, wool 0.8-0.98...).

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |
| `fix` | one of `none`, `safe` |  | `"none"` | none: report only. safe: repair the plain-value problems. |
| `strict` | boolean |  | `false` | Use the strict dark limit (sRGB 50) instead of the tolerant one (30). |

**Returns:** {materials:[{material, objects, base_color_srgb | base_color_range, metallic, roughness, issues}], fixed, issues:[{severity, problem, objects, fix, why}], score 0-100, passed}

**Example:**

```json
{"tool": "material_audit", "args": {"fix": "safe"}}
```

### bevel_audit

Check edge treatment: razor-sharp corners on hard-surface parts (nothing real has a perfectly sharp edge), bevels too small to catch light or so big the object reads as a toy (about 0.2-1.5% of the longest side is right for a real object), bevels eating a thin part, one-segment bevels without hardened or weighted normals, unapplied scale under a bevel, subdivision without creases or support loops that melts corners, and bevel sizes that vary a lot across one assembly.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |
| `kind` | one of `auto`, `hard_surface`, `organic` |  | `"auto"` | hard_surface or organic; auto decides from the mesh (flat panels and sharp corners = hard surface). |

**Returns:** {objects:[{object, kind, size, sharp_edge_share, bevel_modifiers:[{name, width, share_of_size, segments, harden_normals}], subdivision}], issues:[{severity, problem, objects, fix, why}], score 0-100, passed}

**Example:**

```json
{"tool": "bevel_audit", "args": {"objects": ["Housing", "Knob"]}}
```

### render_audit

Judge the final picture the way a portfolio reviewer does, with the model's exact outline from the camera as a mask: subject cut off by the frame, too small or cramped in the frame, highlights blown to white, shadows crushed to black, under- or over-exposure (with the exposure change in stops), the subject blending into the background at its edges, and lighting that is flat (no shape) or harsh (bright-to-dark ratio; 2:1 to 8:1 is the usual range). Leave image empty to render a small picture through the scene camera, or pass the path of a picture rendered from that camera.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |
| `image` | string |  |  | A picture rendered from the scene camera (render_final). Default: render one now. |
| `camera` | string |  |  | Camera the picture was rendered from. Default: the scene camera. |
| `max_size` | integer |  | `480` | Longest side the picture is analysed at. |

**Returns:** {image, rendered, size, subject_fill:[x,y], subject_area, touches_frame, subject_median, background_mean, clipped_share, crushed_share, light_ratio, edge_contrast, issues:[{severity, problem, objects, fix, why}], score 0-100, passed}

**Example:**

```json
{"tool": "render_audit", "args": {"objects": ["Toaster"]}}
```

### detail_hierarchy

Sort the parts of a model into big, medium and small forms (35% of the overall size and up, 10-35%, under 10%) and check the hierarchy artists design to: only primary shapes (still a blockout), no medium forms between big and small, every part the same size, and details covering the main surfaces with no calm areas left. A single object is split into its separate pieces.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |

**Returns:** {assembly_size, counts:{big, medium, small}, tiers:{big|medium|small:[{part, size}]}, detail_coverage, issues:[{severity, problem, objects, fix, why}], score 0-100, passed}

**Example:**

```json
{"tool": "detail_hierarchy", "args": {"objects": ["Radio_Body", "Radio_Knob", "Radio_Grille"]}}
```

### proportion_check

Measure a figure's proportions: height in heads (realistic 7-8, heroic 8-9, stylized 4-6.5, chibi 2-3.5), and with two eye objects where the eyes sit on the head (about halfway between the top of the skull and the chin) and how far apart they are (about one eye width). The head is the object named head, or found as the part above the narrowest slice (the neck) near the top.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |
| `style` | one of `realistic`, `heroic`, `stylized`, `chibi` |  | `"realistic"` | The intended proportions. |
| `head` | string |  |  | The head object, if separate. |
| `eyes` | list of string |  |  | The two eye objects. Default: objects named eye. |

**Returns:** {height, head_height, heads_tall, expected_heads, head_measured_by, eye_line_from_top, eye_gap_in_eye_widths, issues:[{severity, problem, objects, fix, why}], score 0-100, passed}

**Example:**

```json
{"tool": "proportion_check", "args": {"style": "stylized"}}
```

### part_read_check

Check that each part reads as what it is, the flaws reviewers name part by part: parts hidden from every side (wheels buried in the body), exhaust stacks and chimneys that are plain poles with no cap, flare or bend, levers, handles and knobs that are plain blocks, joints and hinges thinner than the parts they join, wheels too small for the body, stray thin sticks and untreated flat slabs. Uses each part's name (lever, handle, knob, dial, hinge, joint, wheel, tyre, stack, exhaust, chimney ...), its own axes and seven views. Name parts for what they are so the check knows what to expect.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |

**Returns:** {assembly_size, parts:[{part, kinds, extents, box_share, visible_share}], issues:[{severity, problem, objects, fix, why}], score 0-100, passed}

**Example:**

```json
{"tool": "part_read_check", "args": {"objects": ["Toaster_Body", "Toaster_Lever", "Toaster_Knob"]}}
```

### scale_check

Is the model the size of the real thing? Compares the whole model with real ranges for about 75 kinds of object (furniture, kitchenware, tools, weapons, electronics, vehicles, doors, people) and catches unit mix-ups (built in centimetres, inches, 100x). Then checks parts found by name at real scale: grip and handle thickness (a hand grips 30-40 mm), seat height, tabletop, shelf and door thickness, tyre size, fastener heads against ISO sizes and against the model, door and window heads that do not line up, and stairs (riser 150-197 mm, tread 250-330 mm, even risers). Skipped for toys and stylised models.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `category` | string |  |  | What the model is (chair, mug, car, door, sword, person...), to compare with real sizes. Default: read from subject_facts, the requirements, collection and object names. |

**Returns:** {dimensions, sorted_extents, category, category_from, expected:[{extent, value, expected, off_by}], parts:[...], toy_or_stylised, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "scale_check", "args": {"objects": ["Chair_Seat", "Chair_Back", "Chair_Leg_FL"], "category": "chair"}}
```

### thickness_check

Measure wall thickness by casting rays inward from points spread over each part: single-sided surfaces (no back), walls thinner than the material allows (plastic under 0.8 mm, glass under 1.5 mm, sheet metal under 0.4 mm), cartoon-thick shells, uneven walls on moulded or cast parts, and hidden surfaces inside a part. The material is read from the material preset and the names. Grounds, leaves, labels, cloth and other parts that are thin on purpose are not flagged as single-sided.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `category` | string |  |  | What the model is (chair, mug, car, door, sword, person...), to compare with real sizes. Default: read from subject_facts, the requirements, collection and object names. |
| `samples` | integer |  | `300` | Rays per part. |
| `real_scale` | boolean |  | `true` | Judge against real material thicknesses (false for a miniature or a stylised model). |

**Returns:** {objects:[{object, material, samples, open_share, thin_p10, median, thick_p90, shell, wall_ratio}], real_scale, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "thickness_check", "args": {"objects": ["Kettle_Body", "Kettle_Lid"]}}
```

### stability_check

Would it stand? Finds the centre of mass with a real density for each part's material (metal is heavier than plastic or wood), the footprint it rests on, and how far it can tip. Flags a model that would fall over, a tippy one (furniture should take a 15 degree tilt), a model floating above or sunk into the ground, and legs, feet or wheels that miss the floor. A model held well above the ground is treated as hanging and not judged.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `ground_z` | number |  |  | Height of the floor. Default: the top of a floor or backdrop under the model, else 0. |

**Returns:** {ground_z, lowest_z, height, centre_of_mass, mass_shares, resting, footprint_area, margin, margin_share, tip_angle_deg, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "stability_check", "args": {"objects": ["Lamp_Base", "Lamp_Arm", "Lamp_Shade"]}}
```

### silhouette_read

Read the outline the way designers judge a shape: from eight sides and from above, measuring how solid it is (nothing sticking out), how complex the outline is, the gaps through it, and whether it survives at thumbnail size. Reports which side reads best (put the hero camera there: studio_shot azimuth_deg) and flags a plain blob outline or one that falls apart small. Box-shaped products are not flagged as blobs.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `category` | string |  |  | What the model is (chair, mug, car, door, sword, person...), to compare with real sizes. Default: read from subject_facts, the requirements, collection and object names. |
| `resolution` | integer |  | `160` | Size of each outline render. |
| `elevation_deg` | number |  | `15` | Camera height for the eight views, degrees above the horizon. |

**Returns:** {views:[{azimuth_deg, solidity, complexity, holes, pieces, thumbnail_iou, interest}], top, best_view, hero_view, flattest_view, hero_hint, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "silhouette_read", "args": {"objects": ["Robot"]}}
```

### palette_check

Judge the colour design from an unlit colour render: the value range (shapes read through light, middle and dark values), how many hue families compete (one main colour, one secondary, one accent reads as designed), colours that split the model evenly, large areas of fully saturated colour (toy look), and touching parts with different materials that look the same (same tone and the same roughness).

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `resolution` | integer |  | `256` | Size of the colour render. |

**Returns:** {value_spread, hue_families, neutral_share, saturated_share, materials, similar_neighbours, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "palette_check", "args": {"objects": ["Toaster", "Toaster_Lever", "Toaster_Knob"]}}
```

### delivery_check

What a buyer, a rigger or a game engine trips over: negative or uneven unapplied scale under bevels, modifier order (booleans before bevels, subdivision after the bevel, weighted normals last), smooth-shading gradients across flat hard-surface faces, default names, stray origins, empty material slots, image textures without UVs, missing image files, scene units, data maps (roughness, metallic, normal, height) read as sRGB colour and colour maps marked Non-Color, and a triangle budget. For game, marketplace and web it also checks texture sizes and power-of-two sizes, texel density that varies between parts, n-gons (concave ones fold differently in each engine), hard edges with no UV seam on normal-mapped parts, names with spaces, leftover hidden meshes, and the usual budget for the asset class (PC: small prop 500-5000 triangles, medium 2-15k, large prop or vehicle 10-50k, character 30-100k). web adds the AR viewer limits: under 100k triangles (30-50k ideal), 10 materials, 200 parts, 2048 px textures, one UV map, about 10 MB.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `target` | one of `render`, `game`, `marketplace`, `web` |  | `"render"` | Where the model goes: render (stills), game (an engine), marketplace (sold as a file) or web (glTF for a browser or AR). game, marketplace and web check scale, origins, names and budgets strictly. |
| `budget` | integer |  | `null` | Triangle budget for the whole model. Default for game: the usual range for its asset class. |
| `category` | string |  |  | What the model is (chair, mug, car, door, sword, person...), to compare with real sizes. Default: read from subject_facts, the requirements, collection and object names. |
| `engine` | one of `unreal`, `unity`, `godot`, `gltf` |  | `null` | Engine the asset goes to: unreal, unity, godot or gltf. Adds that engine's checks: collision hulls (10 or fewer; Unity convex colliders 255 triangles), the render mesh used as collision, LOD chains (each about half, same origin and bounds), SM_/SK_/M_ names for Unreal, sockets, the normal-map green channel and texture memory. |

**Returns:** {target, objects:[{object, modifiers, smooth_shaded_share, flat_face_gradient_share}], triangles, textures, materials, texel_density_px_per_m, ngons, asset_class, usual_budget, estimated_mb, engine, engine_objects:[{object, triangles, collision, lods}], sockets, texture_memory_mb, texture_memory:[{image, size, role, format, mb}], units_note, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "delivery_check", "args": {"objects": ["Crate"], "target": "game", "budget": 3000}}
```

### shot_check

Check the camera and lights of the final picture before rendering: lens for the subject (products 70-135 mm, characters 50-105, vehicles 50-200, interiors and buildings 18-50; wide lenses close up distort), a straight-on flat view, a tilted camera on architecture (converging verticals), focus that misses the subject, the Standard view transform clipping highlights (AgX rolls them off), too few light bounces, glass without transmission bounces, noise, low resolution, and the key-to-fill ratio and a key light sitting at the camera.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `category` | string |  |  | What the model is (chair, mug, car, door, sword, person...), to compare with real sizes. Default: read from subject_facts, the requirements, collection and object names. |
| `camera` | string |  |  | Camera to check. Default: the scene camera. |
| `subject` | one of `product`, `character`, `vehicle`, `environment` |  | `null` | product, character, vehicle or environment. Default: from the category and size. |
| `final` | boolean |  | `true` | This is the final picture (judge resolution, angle and orthographic cameras). |

**Returns:** {camera, subject, distance, lens_35mm_equivalent, yaw_off_axis_deg, camera_elevation_deg, focus_distance, view_transform, resolution, lights:[...], key, key_fill_ratio, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "shot_check", "args": {"objects": ["Headphones"]}}
```

### anatomy_check

Figures beyond the head count (it runs proportion_check too): a mirror-perfect body or face (real ones are 0.5-3% asymmetric), legs that are straight tubes (no calf, knee or thigh shape), feet and hands against the head (a hand is about as long as the face, 0.8 heads), shoulders (about 1.7 heads for women, 2 for men, judged when the arms hang down), eyes that are plain spheres (no cornea), and balance (the centre of mass over the feet).

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `style` | one of `realistic`, `heroic`, `stylized`, `chibi` |  | `"realistic"` | Proportion style. |
| `head` | string |  |  | The head object, when the figure is in parts. |

**Returns:** {height, head_height, heads_tall, asymmetry_share_of_head, leg_profile_variation, foot_length_heads, hand_length_heads, balance_margin, shoulder_width_heads, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "anatomy_check", "args": {"objects": ["Body", "Head", "Hand_L", "Hand_R"], "style": "realistic"}}
```

### print_check

Will it 3D print? The checks a slicer makes, in its order: watertight (no open edges), no edges shared by three faces or pinched vertices, faces turned inside out, zero-area faces, the model crossing itself, wall thickness against the process minimum (FDM 0.8 mm, SLA 0.5, SLS 0.8, MJF 0.7; 1.0 free-standing, design 20% above), pieces smaller than the process resolves, enclosed cavities that need escape holes (SLA and SLS 3.5 mm, MJF 3 mm), parts printed together closer than the process can keep apart, overhangs past 45 degrees that need support (with the orientation that needs least), and a size that is a unit mix-up or bigger than a printer bed. Assumes 1 Blender unit = scale_mm millimetres.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `process` | one of `fdm`, `sla`, `sls`, `mjf` |  | `"fdm"` | fdm (filament), sla (resin), sls (nylon powder) or mjf (HP Multi Jet Fusion). |
| `scale_mm` | number |  | `1000` | Millimetres per Blender unit: 1000 when modelled in metres (the default). |
| `assembled` | boolean |  | `false` | The parts are printed together and must move (hinges, chains): check their clearance. |
| `samples` | integer |  | `400` | Wall thickness samples per object. |

**Returns:** {process, size_mm, support_share, best_orientation, support_by_orientation, objects:[{object, open_edges, non_manifold_edges, non_manifold_vertices, flipped_neighbours, degenerate_faces, self_intersections, volume_mm3, cavities, wall_min_mm, wall_median_mm}], pieces, note, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "print_check", "args": {"objects": ["Bracket"], "process": "fdm"}}
```

### rig_check

Is the skin ready to animate and export? Vertices with no bone weight (they stay behind), more than 4 bone influences (glTF and most engines keep 4), weights that do not sum to 1, weights leaking across to the other side (one thigh following the other), joints outside the mesh (a limb bends round the wrong point), IK chains drawn dead straight (no bend direction), left bones that do not mirror a right bone, unapplied or negative scale on the armature or the mesh, and over 254 bones for AR. fix=true keeps the strongest 4 weights per vertex and renormalises.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `max_influences` | integer |  | `4` | Bone influences allowed per vertex. |
| `target` | one of `render`, `game`, `web` |  | `"game"` | render, game or web (web also checks the 254-bone limit; game and web make extra influences medium). |
| `fix` | boolean |  | `false` | Limit influences and normalise the weights. |

**Returns:** {meshes:[{object, armature, vertices, unweighted, over_limit, max_influences, not_normalised, leaks_across}], armatures, bones, joints_outside, vertices_fixed, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "rig_check", "args": {"objects": ["Character_Body"], "target": "game"}}
```

### uv_check

The UV validation a technical artist runs before a bake, per object: collapsed UV faces, stretch inside islands (over 20% off), islands at half or double the texel density of the rest, islands outside 0-1 or across a tile border, overlap, a layout that fills too little of the texture, too many tiny islands, islands closer than the padding a mipmap needs at the final size (2 px at 256, 4 at 512, 8 at 1K, 16 at 2K, 32 at 4K), baked textures whose gutter is empty instead of dilated, mirrored islands, and a second UV map (lightmap) that overlaps or leaves 0-1.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the model. Defaults to every visible mesh. |
| `resolution` | integer |  | `null` | Final texture size in pixels: sets the padding and the texel density figures. Default: the largest texture on each object, else 1024 (what auto_uv packs for). |
| `padding_px` | integer |  | `null` | Padding wanted between islands at that size. Default: RizomUV's standard for the size. |
| `allow_overlap` | boolean |  | `false` | Mirrored or stacked islands share texture on purpose. |
| `tiling` | boolean |  | `false` | UVs leave 0-1 on purpose (a tiling material or trim sheet). |
| `check_textures` | boolean |  | `true` | Also check that baked textures fill the gutter around the islands. |

**Returns:** {objects:[{object, uv_maps, islands, faces, resolution, padding_px, collapsed_uv_faces, stretched_share, texel_density_px_per_m, off_density_share, islands_outside_0_1, overlap_share, coverage, closest_islands_px, undilated_textures, mirrored_islands, lightmap}], issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "uv_check", "args": {"objects": ["SM_Crate"], "resolution": 2048}}
```

### figure_check

Measure a human figure against the head-unit landmark rail, the way anatomy teachers check a figure: head count, the half-height line against the crotch (short legs are the commonest error), the knee joint at about 28% of the height, the elbow level with the navel when the arms hang, hand length about 11% of the height, upper arm equal to elbow-to-knuckles, arm span about the height, life-size eyes (24 mm) and spacing (50-75 mm), the eye line at half the head, and an adult height. Reads the joints from the rig when the body is skinned (in the rest pose), else from the mesh. image=true draws front and side silhouettes with the rail across them.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the body. Defaults to every visible mesh. |
| `style` | one of `realistic`, `heroic`, `stylized`, `chibi` |  | `"realistic"` | realistic: about 7.5 heads, adult measurements; heroic: 8-8.5 heads; stylized and chibi: only the measurements a style keeps (legs and contact) are judged. |
| `sex` | one of `any`, `male`, `female` |  | `"any"` | Shoulder width differs: about 2 heads for men, 1 2/3 for women. |
| `image` | boolean |  | `false` | Write the rail image (front and side, head units, canon lines, measured landmarks). |
| `filepath` | string |  | `null` | PNG path for the image. Default: figure_rail.png in the output folder. |

**Returns:** {height, height_cm, unreal_units, unity_units, head_height, heads_tall, rail:{crown, chin, nipples, navel, crotch, ...}, landmarks:{crotch, knee, elbow, ankle}, crotch_share, knee_share, hand_share_of_height, upper_arm, forearm, arm_span, eyeball_mm, ipd_mm, image, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "figure_check", "args": {"objects": ["Person"], "image": true}}
```

### species_check

Audit a four-legged animal against its species, the way an animal sculptor reviews one: feet that float, foot posture (a dog or horse stands on its toes with the hock high; a bear lays the whole sole down), hind legs that bend like a human knee, front legs that do not drop straight, shoulder height against the species (a wolf 0.6-0.9 m, a cat 0.2-0.28 m, a horse 0.5-1.9 m...), trunk or body length over height where it is documented, a thin tail root, a dead straight back, a wide shallow chest. On a rig it also checks the shoulder blades, spine and tail bones, a root on the floor and elbow back, stifle forward, hock back. The species is read from the argument, the kit's tag or the names.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the body. Defaults to every visible mesh. |
| `species` | one of `dog`, `wolf`, `fox`, `cat`, `lion`, `bear`, `horse`, `cow`, `deer` |  |  | Which animal. Default: read from create_creature's tag or the object names. |
| `style` | one of `realistic`, `stylized` |  | `"realistic"` | stylized: sizes and ratios are not judged; posture, joints and contact still are. |
| `ground_z` | number |  |  | Height of the ground, to judge floating or sinking. Default: not judged. |

**Returns:** {species, posture_expected, shoulder_height, shoulder_range, belly_height, legs:[{leg, lowest_above_floor, footprint_length}], hock_height_share, trunk_over_shoulder_height, nose_rump_over_shoulder_height, tail_root_share, topline_shape, chest_width_over_depth, bones, spine_bones, tail_bones, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "species_check", "args": {"objects": ["Wolf"], "species": "wolf"}}
```

### texture_budget

Count texture memory on paper the way a technical artist does at the start, not in a profiler at the end: every map's compressed format by what it is (colour BC1 or BC7, normal BC5, single grey channels BC4, packed masks BC1, HDR emission BC6H; ASTC on mobile), MB = width x height x bytes per pixel x 1.33 for mips, the total against a budget with the maps to halve first, the import settings per map for the engine (sRGB flag, compression, green channel), wrong colour spaces, non-power-of-two and oversize maps (source 4096 at most, cooked 2048), grey maps that should be packed into ORM, materials over the sampler limit (Unreal about 13 usable, mobile 6), texel density against the camera, parts that differ from their neighbours by more than 20%, and the padding each size needs.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |
| `engine` | one of `generic`, `unreal`, `unity`, `godot`, `gltf` |  | `"generic"` | Target engine: its import settings, sampler limit and normal-map convention. |
| `platform` | one of `pc`, `console`, `mobile` |  | `"pc"` | pc and console use BC formats; mobile ASTC, at most 2048 px and 6 textures per material. |
| `camera` | one of `first_person`, `third_person`, `top_down`, `hero`, `background` |  | `"third_person"` | The camera the asset is seen through: sets the texel density it needs (first person 1024 px/m, third person 512, top down 256, hero close-ups 2048, background 128). |
| `budget_mb` | number |  |  | Memory budget for these textures in MB. Omit to report only. |

**Returns:** {engine, platform, camera, maps:[{image, size, map, format, mb, mb_uncompressed, padding_px, objects, import:{srgb, mips, streaming, compression}}], total_mb, uncompressed_mb, budget_mb, samplers:{material: n}, texel_density_px_per_m, target_px_per_m, formula, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "texture_budget", "args": {"engine": "unreal", "camera": "first_person", "budget_mb": 64}}
```

### texture_review

Review the texturing in the five passes studios run, in their fixed order, and fill the score sheet (identity, value, scale, story, technical, delivery, each 1-5). 1 technical: colour spaces, normal maps that are really tangent-space and follow the green convention (checked against the height map), UV padding and overlap. 2 material: material_audit's measured values, roughness that varies by at least 0.15, metallic maps that are 0 or 1, AO painted into the albedo. 3 scale: texel density for the camera and detail present at the macro (over 10 cm), meso (1-10 cm) and micro (1-10 mm) scales. 4 story: wear and dirt exist and follow the form (edges and crevices) instead of an even noise. 5 delivery: memory, formats, packing and sampler limits (texture_budget). Returns the pass to fix first: the earliest that fails.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |
| `camera` | one of `first_person`, `third_person`, `top_down`, `hero`, `background` |  | `"third_person"` | The camera the asset is seen through: sets the texel density it needs (first person 1024 px/m, third person 512, top down 256, hero close-ups 2048, background 128). |
| `engine` | one of `generic`, `unreal`, `unity`, `godot`, `gltf` |  | `"generic"` | Target engine: its import settings, sampler limit and normal-map convention. |
| `platform` | one of `pc`, `console`, `mobile` |  | `"pc"` | pc and console use BC formats; mobile ASTC, at most 2048 px and 6 textures per material. |
| `budget_mb` | number |  |  | Memory budget in MB, judged in the delivery pass. |

**Returns:** {score_sheet:{identity, value, scale, story, technical, delivery}, total, passes:{pass: {score, issues}}, fix_first, texture_mb, texel_density_px_per_m, target_px_per_m, detail_scales:{object: {macro, meso, micro}}, story, maps, measured, rule, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "texture_review", "args": {"camera": "third_person", "engine": "unity"}}
```

### weapon_check

Hold a weapon to reality the way a reviewer who knows weapons does (the scale error in two seconds, the texture error in ten): overall length against published dimensions (Glock 17 204 mm, M1911A1 219, MP5 555-700, AKM 869, SCAR-L 889, AR-15 991, Mosin 1232; swords, daggers, axes, spears 2-3 m, round shields 42-94 cm with 5-12 mm boards), grips sized to a hand, Picatinny rails at 21.2 mm, bare metal at metallic 1 and polymer, wood, paint and rust at 0, finishes separated by roughness instead of one grey, wear that exists, small dim emissive sights, no real manufacturer names, roll marks 2-5 mm tall, no mirrored UVs on sights, and texel density for the view (first person 1200-1700 px/m).

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects that make up the weapon. Defaults to every visible mesh. |
| `kind` | one of `auto`, `pistol`, `smg`, `rifle`, `bolt_action`, `shotgun`, `sword`, `katana`, `dagger`, `axe`, `spear`, `shield` |  | `"auto"` | Which weapon. auto reads the names. |
| `view` | one of `first_person`, `third_person` |  | `"first_person"` | first_person: held in front of the camera (1200-1700 px/m). third_person: carried by a character (512-1024). |

**Returns:** {kind, length_m, real_length_m, reference, grips, rails, board_mm, roughness_spread, materials:[{material, roughness, metallic, varied, area_share}], texel_density_px_per_m, target_px_per_m, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "weapon_check", "args": {"objects": ["Pistol_Slide", "Pistol_Frame", "Pistol_Barrel"], "kind": "pistol"}}
```

### vr_check

Review a VR body against the comfort and embodiment rules, across the scene's frame range: the body tilting with the head (it must follow yaw only: a tilting horizon makes players sick), hands that miss their controllers within reach (over 1 cm), no reach clamp on the hands, arms passing through the torso, legs on a three-point body (they slide; drop them or solve them with planted feet), eye height against the player's real height (5 cm is noticeable), triangle count against a standalone headset budget, a preview rate under 72 fps, and a camera animated on its own.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `head` | string |  |  | The object the headset drives. Default: found by name (VR_Head, HMD). |
| `left_hand` | string |  |  | The object the left controller drives. Default: found by name. |
| `right_hand` | string |  |  | The object the right controller drives. Default: found by name. |
| `player_height` | number |  |  | The player's real height in meters, to check the eye height. |
| `max_tris` | integer |  | `10000` | Triangle budget for one avatar. |

**Returns:** {head, hands, frames_checked, body_tilt_deg, hand_error_mm, frames_at_full_reach, fps, eye_height, triangles, materials, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "vr_check", "args": {"player_height": 1.75}}
```

### skeleton_check

Is the skeleton built the way game rigs are? Deforming bone count against the platform (mobile 20-30, VR 20-40, desktop 50-70, console up to 90, hero 100+), one root bone on the floor at the origin with the hips under it, unapplied armature scale, bones whose length axis does not point at their child, left bones with no right partner or with a roll that does not mirror, no twist bones on the arms and thighs (the candy-wrapper wrist), too many finger bones for mobile or VR, names with spaces or .001 duplicates, control bones with no CTL_/IK_/MCH_ prefix, and arms bound against the body instead of a T or A pose. Returns an LOD ladder (bones and influences per LOD) and the axis conventions of each engine.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `armature` | string |  |  | Armature object (or a mesh it deforms). Defaults to the only armature in the scene. |
| `platform` | one of `mobile`, `vr`, `desktop`, `console`, `hero` |  | `"desktop"` | Target: sets the bone budget. |

**Returns:** {armature, bones, deform_bones, platform, budget, roots, root_at, twist_bones, finger_bones, control_bones, arm_rest_deg_below_horizontal, lod_ladder, axes, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "skeleton_check", "args": {"armature": "Hero_Rig", "platform": "mobile"}}
```

### file_check

The audit a lead runs on a .blend before it goes to a render farm, a client or an archive: images and fonts that are missing, absolute or never saved, packed weight, Image Texture nodes with no image, linked libraries that are missing, orphan data, actions with no user or fake user (deleted on save), text blocks that run on load, drivers that need Python (they stop with auto-run off) or are invalid, simulation caches that are not baked or end before the scene does, fluid caches at absolute paths, and settings that travel with the file: resolution below 100%, Simplify capping renders, an exposure left from a test, a compositor with no Render Layers (renders black), no camera, output to /tmp, identical meshes stored as separate copies.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `target` | one of `share`, `farm`, `archive` |  | `"share"` | share (another artist), farm (a render farm: unbaked caches and absolute paths become serious) or archive. |

**Returns:** {file, saved, blender, images:{total, packed, packed_mb, missing, absolute, generated_unsaved}, fonts_not_packed, libraries, orphans, scripts_run_on_load, drivers:{total, need_python, invalid}, caches, settings, duplicated_meshes, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "file_check", "args": {"target": "farm"}}
```

### render_plan

Read the render settings for waste and risk before a long render, from the handbook's 'why a frame takes 40 minutes' list: adaptive sampling off, samples far past what the denoiser needs (final 512, animation 128, preview 64; noise threshold 0.01 / 0.02 / 0.05), bounces beyond the scene type (exterior 4/2/2/4, interior 8/4/3/8, studio 6/2/4/4, glass 16/4/8/16 total/diffuse/glossy/transmission), glass with too few transmission bounces, Clamp Indirect off or crushing bounce light, caustics with no glass, denoising twice, an Eevee scene lit only by glowing meshes, subdivision that multiplies the render mesh (x4 per level), hair strand count, fog density, shadow-casting lights, an animation rendered straight to a movie file, passes that a PNG throws away, Persistent Data off, the camera clip end short of the scene. With estimate, renders one small test frame and scales it to hours and disk for the whole range.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `purpose` | one of `auto`, `final`, `animation`, `preview` |  | `"auto"` | final (stills), animation, preview, or auto (animation when objects are keyed and the range is longer than one frame). |
| `scene_type` | one of `auto`, `exterior`, `interior`, `studio`, `glass` |  | `"auto"` | Sets the recommended bounces. auto: glass when 3+ transmissive materials, exterior with a sun, interior when the camera is boxed in, else studio. |
| `estimate` | boolean |  | `false` | Render one test frame at 25% (or less) and scale it up: test time x pixel ratio x frames x 1.2. Rough: scene sync and shader compile do not scale with pixels. |

**Returns:** {engine, purpose, scene_type, frames, resolution, cycles|eevee, recommended, render_faces, heaviest:[{object, faces}], hair_strands, volume_density, shadow_lights, output, camera_clip, estimate:{seconds_per_frame, hours_total, disk_gb_half_float_exr}, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "render_plan", "args": {"purpose": "animation", "estimate": true}}
```

### scene_budget

What a game engine pays per frame for this scene, against the handbook's platform tables: triangles, draw calls (one per material per object or instance, no batching), texture memory (compressed, about 1 byte per pixel with mips), materials, shadow-casting lights, skinned meshes and alpha-blended materials. Budgets: mobile_low 150k triangles / 120 calls / 250 MB, mobile 350k / 250 / 500 MB, mobile_high 800k / 400 / 900 MB, vr_standalone 200k / 200 / 300 MB and one shadow light, pc_vr 1.5M / 1,000, pc and console 900k / 900. Counts only what the camera sees when in_view is on.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `platform` | one of `mobile_low`, `mobile`, `mobile_high`, `vr_standalone`, `pc_vr`, `pc`, `console` |  | `"pc"` | Target platform. |
| `in_view` | boolean |  | `true` | Count only objects inside the active camera's view (off: everything visible). |
| `max_triangles` | integer |  | `null` | Override the triangle budget. |

**Returns:** {platform, camera, triangles, draw_calls_est, materials, unique_meshes, instances, texture_mb_compressed, texture_mb_uncompressed, shadow_lights, skinned_meshes, blended_materials, budget, heaviest, largest_textures, method, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "scene_budget", "args": {"platform": "vr_standalone"}}
```

### roundtrip_check

Prove the export works: export the objects (glb, fbx or obj) to a temporary file, import it into a scratch scene and compare with the originals: size (a 1.8 m object must measure 1.8 m) and axes, triangles, material slots, UV maps, shape key names and order (engines address morphs by index), bone count and extra leaf bones, objects that came back renamed, clips that came back as Action.001 or not at all. The scratch scene and everything imported are deleted afterwards; the scene is unchanged.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |
| `format` | one of `glb`, `fbx`, `obj` |  | `"glb"` | Export format to test. |
| `apply_modifiers` | boolean |  | `true` | Export with modifiers applied (as export_model does). |

**Returns:** {format, size_bytes, objects_out, objects_back, dimensions_before, dimensions_after, scale_ratio, objects:[{object, found, triangles, materials, uv_layers, shape_keys, bones}], actions_before, actions_back, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "roundtrip_check", "args": {"objects": ["Crate"], "format": "fbx"}}
```

### modifier_audit

Read every modifier stack for settings that cost or break: subdivision render levels and what they multiply (x4 per level), Subdivision before the Armature deform, a Mirror with geometry on the mirrored side, clipping off or a large merge distance, Mirror still live on a skinned or shape-keyed game mesh, bevels wider than 40% of the thinnest side, two identical bevels, Weighted Normal at 100 over tiny bevels, Shrinkwrap offsets that z-fight (under 2 mm), Displace on a sparse mesh, Curve and bend deforms with too few loops to bend (10+ and 6+), Screw under 24 steps, Wireframe on dense meshes, unparented lattices, Solidify before Cloth, and Boolean cutters that are open, inside out, coplanar with the base (the Fast solver fails on that), visible in renders or heavy. Also flags modifiers that differ between viewport and render.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |
| `target` | one of `render`, `game` |  | `"render"` | render or game (game also flags live Subdivision, Decimate and Mirror that must be applied). |

**Returns:** {objects:[{object, stack, base_faces, render_faces_est}], issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "modifier_audit", "args": {"objects": ["Hull"], "target": "game"}}
```

### bake_check

Before a high-to-low bake, measure how far the high mesh sits from the low one: rays from every low-poly vertex along and against its normal, giving the gap at the median, 95th and 99th percentile, the share of vertices whose rays find nothing (they bake flat or white) and the cage extrusion and max ray distance that catch 95% and 99% of the detail. Flags unapplied scale, a missing UV map, big gaps that need the low mesh reshaped, and a cage beyond texture_bake's default 0.05 m.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `low` | string | yes |  | Low-poly mesh that receives the bake. |
| `high` | list of string | yes |  | High-poly mesh(es) that carry the detail. |

**Returns:** {low, high, sampled_vertices, gap_mm:{median, p95, p99, max}, high_outside_share, high_inside_share, no_hit_share, recommended:{cage_extrusion, max_ray_distance, margin_px, samples_normal, samples_ao}, triangles, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "bake_check", "args": {"low": "Gun_Low", "high": ["Gun_High"]}}
```

### lod_check

Verify an LOD chain and its collision made anywhere (named Name_LOD0, Name_LOD1 ... and UCX_Name_01): each level cuts 40-60% of the triangles of the one before (little saving or a big drop pops), the same origin, the same bounds, the same material slots in the same order (one merged material allowed from LOD2), the same UV maps (never re-unwrap an LOD), no deep chains on props around 20 cm, and for VR props the 2 m rule. Collision hulls must be convex, under 255 triangles each, no more than 32, and inset rather than sticking out more than 3 cm past the render mesh.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Assets to check (any level's name or the base name). Defaults to every LOD chain in the scene. |
| `platform` | one of `pc`, `console`, `mobile`, `vr` |  | `"pc"` | pc, console, mobile or vr (vr adds the close-range rule). |

**Returns:** {assets:[{asset, levels:[{name, triangles}], collision}], issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "lod_check", "args": {"objects": ["Crate"]}}
```

### joint_check

Count the edge loops around every skinned joint and read where the weights hand over, the deformation rules of the topology and weight-painting chapters: at least 3 loops at a bend (2 either side for games, more for film), not a crowd of 10 (a slinky), the 50/50 weight point at the joint centre, a blend over 2-4 loops either side (not a jump between two loops, not a rubber band over ten), and poles kept out of the armpit, groin and back of the knee. Loops are found as rings of edges running around the limb.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `object` | string | yes |  | Skinned mesh (with an Armature modifier). |
| `target` | one of `game`, `film`, `web` |  | `"game"` | Where the work goes: game (an engine), film (rendered frames) or web. |

**Returns:** {object, armature, joints:[{joint, kind, limb_radius_cm, window_cm, loops_near_joint, loops_counted, weight_crossover_cm, transition_rings, poles_near_joint}], issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "joint_check", "args": {"object": "Body", "target": "game"}}
```

### fit_check

Measure garments, armour or accessories over a body in the current pose: signed distance from every garment vertex to the body (negative is inside), the share that pokes through, sits closer than the poke-through line (2 mm for cloth) or floats off (more than 3 cm for cloth, 9 cm for armour), Solidify thickness (fabric 3-8 mm, leather 1.5-3, over 1 cm reads as a life vest; plates 1-3 mm) and the clearance between layers (3-5 mm). Pose the rig in its extreme poses (pose_test) and check again.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string | yes |  | Garments or armour pieces, inner layer first. |
| `body` | string | yes |  | The body mesh they sit on. |
| `kind` | one of `auto`, `cloth`, `armour`, `accessory` |  | `"auto"` | cloth, armour or accessory; auto guesses from the names. |

**Returns:** {body, items:[{object, kind, sampled, gap_mm:{p5, median, p95}, inside_share, too_close_share, floating_share, solidify_mm}], method, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "fit_check", "args": {"objects": ["Shirt", "Jacket"], "body": "Body"}}
```

### kit_check

Audit modular kit pieces against the modular rules: every size of 0.6 m or more a multiple of the snap grid (1.98 m is not 2 m), the origin on a floor corner, rotations in 90-degree steps, scale applied, pieces placed on the snap grid, one wall thickness across the kit and none under 0.1 m (5 cm reads as cardboard), no single-plane walls, wall pieces under 2,000 triangles, one texel density (spread over 1.15x is visible at the seams), the whole kit under 10,000 triangles and 1-2 materials.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Kit pieces. Defaults to every visible mesh. |
| `grid` | number |  |  | Kit module (m). Defaults to the largest of 4, 2, 1, 0.5, 0.25 that most piece sizes fit. |
| `snap` | number |  | `0.25` | Snap grid for sizes and placement (m). |

**Returns:** {grid, snap, pieces:[{object, size, triangles, texel_px_per_m_at_1k}], triangles, materials, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "kit_check", "args": {"objects": ["Kit_Wall", "Kit_Wall_Door"], "snap": 0.5}}
```

### level_check

Walk a level blockout with the player's capsule: samples the walkable floors and casts rays for headroom (under a ceiling or arch, not furniture), passage width (the narrowest of four directions at 1 m height), slopes past the walkable limit, and checks PLAYER_START / SPAWN_ markers (0.1 m above the floor, 2 m clear around, scale 1, turned only around Z). Handbook metrics: capsule 1.8 m tall, 0.3 m radius, 0.3 m step; corridors 1.5 m wide (2.5-4 comfortable) and 2.4 m high; doors 1.0-1.2 x 2.1 m; under 0.9 m players get stuck.

*read-only*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Floor, ramp and stair objects to sample. Defaults to every visible mesh. |
| `player_height` | number |  | `1.8` | Capsule height (m). |
| `player_radius` | number |  | `0.3` | Capsule radius (m). |
| `step_height` | number |  | `0.3` | Highest step the player climbs without jumping (m). |
| `max_slope` | number |  | `45` | Steepest walkable slope (degrees). |
| `min_passage` | number |  | `1.5` | Passages narrower than this are reported (m). |
| `spacing` | number |  | `0.5` | Sample spacing on the floors (m). |

**Returns:** {samples, player, passage_width_m:{min, median}, low_headroom, tight, blocked, too_steep, markers, extent_m, issues:[{severity, problem, objects, fix, why}], score, passed}

**Example:**

```json
{"tool": "level_check", "args": {"player_height": 1.8, "player_radius": 0.35}}
```

## Generators: terrain, rocks, trees, buildings, cables

### create_rock

Make a boulder, stone, or cliff chunk in one call: an irregular lumpy mass with flat cut faces (1 to 3 plane cuts, more for chunks), small corner chips, and fine detail at two or three scales, with a stone material whose colour and roughness vary. It is set on the ground on its flattest face, lowest point at z=0, longest side equal to size. Use count>1 for a set of different rocks in a row (in a collection).

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Rock"` | Object name (the collection name when count > 1). |
| `size` | number |  | `1.0` | Longest side in metres. |
| `count` | integer |  | `1` | How many different rocks to make, in a row spaced 1.6 sizes apart, each with its own seed offset. Above 1 they go in a collection. |
| `seed` | integer |  | `0` | Random seed. Same arguments give the same rock. |
| `shape` | one of `boulder`, `flat`, `tall`, `chunk` |  | `"boulder"` | boulder: round-ish block. flat: slab with top and bottom faces (1 : 0.8 : 0.45). tall: column-like (0.7 : 0.7 : 1.3). chunk: a broken block with more and deeper cuts. |
| `roughness` | number |  | `0.5` | Strength of the surface noise: 0 is a smooth lump, 1 is very lumpy. |
| `cuts` | integer |  |  | Number of main planar cuts (flat faces). Default by shape: boulder 3, flat 2, tall 2, chunk 4. Small corner chips are always added. |
| `detail` | integer |  | `4` | Icosphere subdivisions, 2 to 5. 4 is about 5000 triangles per rock. |
| `location` | [number, number, number] |  | `[0, 0, 0]` | Centre of the rock on the ground (x, y) and the ground level z. |
| `material` | boolean |  | `true` | Give it a stone material. |
| `base_color` | [number, number, number] |  | `[0.42, 0.4, 0.37]` | Base colour of the stone, sRGB 0 to 1. The colour is varied about +-12% over the surface. |

**Returns:** {object or objects, collection, dimensions, lowest_z, shape, seed, faces, triangles, location, material}

**Example:**

```json
{"tool": "create_rock", "args": {"name": "Boulder", "size": 1.2, "shape": "boulder", "roughness": 0.55, "seed": 4}}
```

### create_terrain

Make a landscape tile in one call: a grid mesh of noise terrain in the style chosen (hills, mountains with sharp crests, a plateau with a terraced top, or dunes), eroded by talus (steep faces shed material into scree aprons) and a drainage pass (valleys that connect), with a grass / rock / snow material that follows slope and height. The lowest point is at z=0 and the highest at height. Optional water_level adds a flat water plane. Use for ground, hills, mountain backdrops, desert dunes.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Terrain"` | Object name. The water plane is named <name>_Water. |
| `size` | number |  | `100.0` | Tile width and depth in metres. |
| `height` | number |  | `18.0` | Maximum relief in metres (from the lowest to the highest point). |
| `resolution` | integer |  | `200` | Grid cells per side. 200 gives about 80k triangles; higher is slower and heavier. |
| `seed` | integer |  | `0` | Random seed. Same arguments give the same terrain. |
| `style` | one of `hills`, `mountains`, `plateau`, `dunes` |  | `"hills"` | hills: rolling. mountains: sharp ridges and deep valleys, snow high up. plateau: flat top with a steep edge. dunes: directional sine ridges. |
| `erosion` | integer |  | `40` | Thermal (talus) iterations. 0 turns off all erosion. The drainage pass runs with any value above 0. |
| `talus_deg` | number |  | `33.0` | Steepest slope the loose material keeps, in degrees; steeper faces shed material. |
| `water_level` | number |  |  | Add a flat water plane at this many metres above the lowest point. Leave out for no water. |
| `location` | [number, number, number] |  | `[0, 0, 0]` | Centre of the tile on the ground (x, y) and ground level z. |
| `material` | boolean |  | `true` | Give it a grass, rock and snow material. |

**Returns:** {object, dimensions, lowest_z, relief, style, seed, vertices, triangles, location, water}

**Example:**

```json
{"tool": "create_terrain", "args": {"name": "Peaks", "size": 120, "height": 30, "style": "mountains", "seed": 7}}
```

### create_tree

Grow a tree or bush that looks grown, not assembled: a curved trunk with root flare and taper, branches that leave the trunk at species-specific heights and angles (whorls for pine and spruce, spiral spacing elsewhere), pipe-model radii so children are thinner than their parent, gravity and curvature so tips bend, and a crown shape (round oak, narrow birch, conical pine and spruce, dome bush). Leaves are clumps of cards at twig ends. Species: oak, birch, pine, spruce, palm (ringed trunk with arching fronds), bush, dead (bare, broken branches). Makes two objects in a collection named after the tree: <name>_Trunk (all branches as one mesh) and <name>_Leaves (one mesh). Same seed, same tree.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Tree"` | Base name of the objects and collection. |
| `species` | one of `oak`, `birch`, `pine`, `spruce`, `palm`, `bush`, `dead` |  | `"oak"` | Tree type. |
| `height` | number |  |  | Height in metres. Default by species: oak 9, birch 12, pine 16, spruce 14, palm 8, bush 1.6, dead 7. |
| `seed` | integer |  | `0` | Random seed. Same arguments give the same tree. |
| `leaves` | one of `full`, `sparse`, `none` |  | `"full"` | full: dense clumps. sparse: about 40% of the clumps. none: bare (dead is always bare). |
| `lod` | one of `low`, `medium`, `high` |  | `"medium"` | Detail: ring sides, segments per branch and leaf cards. low is about half the triangles of medium, high about one and a half times. |
| `location` | [number, number, number] |  | `[0, 0, 0]` | Where the base of the trunk sits (it stands on the ground at z = 0 plus this). |
| `material` | boolean |  | `true` | Give the bark and leaves Principled materials (bark noise, leaf colour variation per card). |
| `bark_color` | list of number |  |  | Bark colour as sRGB 0 to 1. Default by species. |
| `leaf_color` | list of number |  |  | Leaf colour as sRGB 0 to 1 (variation is made around it). Default green by species. |

**Returns:** {objects:[trunk, leaves], collection, dimensions:[x,y,z], triangles, branch_count, leaf_count, species, height, seed, lod, leaves, location}

**Example:**

```json
{"tool": "create_tree", "args": {"name": "Oak", "species": "oak", "height": 9, "seed": 4, "leaves": "full", "lod": "medium"}}
```

### create_building

Make a building that reads as architecture, built from a facade grammar in one call: a plinth band, a ground floor taller than the rest (doors, and for shops large display windows under an awning and sign band), upper floors split into bays with real recessed windows (reveals 0.13 to 0.2 m deep, glass set at the back, frames and mullions, sills that stick out), floor bands, a cornice, and a parapet with a cap on flat roofs (with AC boxes, stair housing and a water tank on towers). Gable or hip roofs have an overhang and fascia. Window units vary with the seed and variation: shutters open or closed, AC units, balconies on apartments and towers, and some lit or dark windows. Corners keep piers so windows never reach them. Returns separate meshes (walls, trim, roof, details) in a collection named after the building. Sits on the ground at location (bottom centre of the footprint).

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Building"` | Name of the building; the parts get suffixes (_Trim, _Roof, _Details) and the collection takes this name. |
| `style` | one of `house`, `apartment`, `shop`, `tower`, `warehouse` |  | `"apartment"` | house: two floors with a gable roof and a centre door. apartment: five floors of brick with a flat parapet roof, balconies and rooftop clutter. shop: two floors with a display front, awning and sign band. tower: fourteen floors of plaster with a water tank on the roof. warehouse: one tall storey of concrete with a roller door and a strip of high windows. |
| `floors` | integer |  |  | Number of storeys, the ground floor included. Default by style: house 2, apartment 5, shop 2, tower 14, warehouse 1. |
| `width` | number |  |  | Front width in metres (X). Default by style: house 9, apartment 14, shop 10, tower 18, warehouse 24. |
| `depth` | number |  |  | Depth in metres (Y). Default by style: house 8, apartment 12, shop 9, tower 18, warehouse 30. |
| `floor_height` | number |  |  | Height of an upper floor in metres. Default 3.2 (warehouse 6). The ground floor is 1.25 times this. |
| `roof` | one of `flat`, `gable`, `hip` |  |  | Roof form. Default by style: house gable, the others flat with a parapet. |
| `seed` | integer |  | `0` | Seed for window variation, roof overhang and clutter. Same seed, same building. |
| `variation` | number |  | `0.3` | Share of window units altered (shutters, AC units, balconies, lit or dark glass). 0 gives a plain repeat; 1 alters them all. |
| `location` | [number, number, number] |  | `[0, 0, 0]` | Bottom centre of the footprint on the ground. |
| `material` | boolean |  | `true` | Give the parts finished materials: brick or render or concrete walls, trim, glass, frames, roof. |
| `wall_color` | [number, number, number] |  |  | Wall colour as seen on screen (sRGB 0-1). Default by style: brick red-brown, render cream or grey, concrete grey. |

**Returns:** {object, objects, collection, style, floors, roof, dimensions, height, windows, altered_windows, faces, triangles, note}

**Example:**

```json
{"tool": "create_building", "args": {"name": "Flats", "style": "apartment", "seed": 3, "location": [0, 0, 0]}}
```

### create_cable

Make a cable, rope or chain of lights hanging between two points in one call: a true catenary through both ends (given the length, or the sag you want), swept as a round tube with tapered clamps and a slight sway. Give start and end points, or the names of two objects to hang between (their top centre is used). kind rope twists three strands; chain_lights adds emissive bulbs along the curve. count makes parallel runs spaced sideways, each with its own sag (0.9 to 1.1 times). Returns the real sag and length so you can check them.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Cable"` | Name of the cable; parallel runs are named _01, _02 ... in a collection with this name. |
| `start` | [number, number, number] |  |  | One end, as a world point (metres). |
| `end` | [number, number, number] |  |  | The other end, as a world point (metres). |
| `start_object` | string |  |  | Hang from this object's top centre instead of the start point. |
| `end_object` | string |  |  | Hang to this object's top centre instead of the end point. |
| `length` | number |  |  | Cable length in metres. Default: 1.03 times the distance between the ends. Must be longer than that distance. |
| `sag` | number |  |  | Sag in metres: how far the cable dips below the straight line between the ends. If given, it overrides length. |
| `radius` | number |  | `0.01` | Radius of the cable in metres. |
| `count` | integer |  | `1` | Number of parallel cables, spaced sideways by spacing. |
| `spacing` | number |  | `0.25` | Distance between parallel cables in metres. |
| `segments` | integer |  | `48` | Samples along each cable. |
| `kind` | one of `cable`, `rope`, `chain_lights` |  | `"cable"` | cable: plain round cable. rope: three twisted strands. chain_lights: thin wire with small emissive bulbs along it. |
| `seed` | integer |  | `0` | Seed for the sag variation and sway. Same seed, same cables. |
| `material` | boolean |  | `true` | Give the cables materials (black cable, hemp rope, emissive bulbs). |

**Returns:** {object, objects, collection, kind, span, length, sag, lengths, sags, dimensions, faces, triangles, start, end}

**Example:**

```json
{"tool": "create_cable", "args": {"name": "String_Lights", "start_object": "Pole_L", "end_object": "Pole_R", "sag": 1.2, "kind": "chain_lights", "count": 1}}
```

## Modeling

### create_wall_kit

Build a modular architecture kit on a grid: a wall, a half wall, a wall with a door, a wall with a window, a corner post, a floor tile, stairs and a pillar. Each piece is a closed solid with real thickness and reveals, its origin on the floor corner, length along +X, sized to the grid, UVs at one texel density, one shared material and an optional bevel with weighted normals. Styles from the handbook: interior (1 m grid, 3 m walls, 0.15 m thick), exterior (2 m, 4 m, 0.30 m), scifi (2 m, 3 m, 0.25 m); door 1.0 x 2.1 m, window 1.2 x 1.2 m with a 0.9 m sill, stairs 0.18 m rise and about 0.28 m tread.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `name` | string |  | `"Kit"` | Prefix for the pieces and collection. |
| `style` | one of `interior`, `exterior`, `scifi` |  | `"interior"` | Grid, wall height and thickness preset. |
| `module` | number |  |  | Override the grid module (m). |
| `height` | number |  |  | Override the wall height (m). |
| `thickness` | number |  |  | Override the wall thickness (m). |
| `door` | [number, number] |  | `[1.0, 2.1]` | Door opening [width, height] in m (0.9 is the least a player capsule gets through). |
| `window` | [number, number, number] |  | `[1.2, 1.2, 0.9]` | Window opening [width, height, sill height] in m. |
| `stair_rise` | number |  | `0.18` | Stair riser height (m), 0.17-0.19. |
| `stair_tread` | number |  | `0.28` | Stair tread depth (m), 0.28-0.30; adjusted so the run lands on the grid. |
| `texel_density` | number |  | `512` | Pixels per metre for the UVs. |
| `texture_size` | integer |  | `1024` | Texture size the density refers to. |
| `bevel` | number |  | `0.01` | Bevel width on every piece (one width across the kit); 0 for none. |

**Returns:** {collection, style, module, piece_width, height, thickness, door, window, stairs, texel_density_px_per_m, material, pieces:[{object, size, triangles}], note}

**Example:**

```json
{"tool": "create_wall_kit", "args": {"name": "Bunker", "style": "scifi"}}
```

## Materials

### toon_setup

Cel-shade objects the way the stylized chapters build it: each material becomes Diffuse -> Shader to RGB -> a Constant color ramp (2 bands: stops 0.35/0.36; 3 bands: 0.25/0.26 and 0.6/0.61) choosing between the base colour and a shadow tint (hue moved toward blue, value cut 40%, never black) -> Emission; image textures on Base Color carry over; an optional Layer Weight rim. Adds an inverted-hull outline (Solidify outward, flipped normals, a black emission material with backface culling), about 0.2% of the subject's height thick. Sets the scene for it: Eevee (Shader to RGB does not work in Cycles), Standard view transform, a dark grey world at 0.05, one key sun at strength 3-5 with a 0.5 degree angle and fills without shadows.

*changes the scene (checkpointed)*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `objects` | list of string |  |  | Objects to include. Defaults to every visible mesh. |
| `bands` | one of `2`, `3` |  | `2` | Light bands: 2 for full-body shots, 3 for close-ups. |
| `shadow_darken` | number |  | `0.4` | How much darker the shadow tint is than the base (0-1). |
| `rim` | boolean |  | `false` | Add a light rim from Layer Weight Facing. |
| `outline` | boolean |  | `true` | Add the inverted-hull outline. |
| `outline_thickness` | number |  |  | Outline thickness in metres. Default 0.22% of the objects' height. |
| `outline_color` | [number, number, number] |  | `[0.02, 0.02, 0.025]` | Outline colour (sRGB 0-1). |
| `setup_scene` | boolean |  | `true` | Switch to Eevee, Standard view transform, a dim world and one key sun. |

**Returns:** {objects, bands, ramp_stops, shadow_tints, outline:{thickness_m, percent_of_height, material}, scene, notes}

**Example:**

```json
{"tool": "toon_setup", "args": {"objects": ["Hero"], "bands": 2, "rim": true}}
```

## Escape hatch

### execute_python

ESCAPE HATCH. Run arbitrary Python in Blender. Disabled unless MODELFORGE_ENABLE_PYTHON=1 is set for both Blender and the bridge. Every call is logged with its code. Prefer the structured tools; use this only when no tool can do the job. Assign to `result` to return a value.

*changes the scene (checkpointed); escape hatch: off unless `MODELFORGE_ENABLE_PYTHON=1`, every call logged*

| Argument | Type | Required | Default | Description |
|---|---|---|---|---|
| `code` | string | yes |  | Python source. bpy, bmesh and mathutils are imported. |

**Returns:** {result, log_file}

**Example:**

```json
{"tool": "execute_python", "args": {"code": "result = len(bpy.data.objects)"}}
```
