"""What to do next: one short line added to every mutating tool's result, and a fallback hint for every error.

A caller that does not know the craft can follow these lines from an empty scene to a finished, checked model.
"""

NEXT = {
    "create_rock": "Look with studio_shot or render_view. Vary seeds and sizes; scatter_on_surface spreads copies over terrain.",
    "create_terrain": "Look from a low three-quarter view. Then scatter_on_surface for rocks and plants, create_tree for trees.",
    "create_tree": "Look at it from 20 m and close up. Mix species, sizes and seeds; group trees with gaps between groups.",
    "create_building": "Look with studio_shot. A street is several buildings with different seeds and types; apply_wear ages them.",
    "create_cable": "Look with render_view view=front to judge the sag; attach ends to objects with start_object and end_object.",
    "apply_wear": "Render with studio_shot and judge it at the final picture size; amount 0 removes a layer, calling again replaces it.",
    "material_audit": "Fix what it lists (fix=safe repairs the numbers), then render_view mode=shaded.",
    "render_audit": "Fix the frame or the light it names, render again and open the picture.",
    "part_read_check": "Fix each part it names (a round pipe for a stack, a shaped grip for a lever, joints thicker than the arms), then look with render_view view=three_quarter.",
    "create_primitive": "Shape it (edit_* tools, modifier_add), or add the next part. A box is rarely the real shape: create_profile_mesh gives a true outline, cut_details adds windows, panels and lines. Then bevel_hard_edges.",
    "create_profile_mesh": "This is a flat slab: shape_section gives it its real cross-section (round, chamfer, taper). Then silhouette_compare; cut_details and surface_pattern come after the block-out matches.",
    "shape_section": "Look with render_view view=three_quarter. Then silhouette_compare against the reference; details after that.",
    "surface_pattern": "Look with render_view mode=shaded view=three_quarter, or studio_shot. It does not show in clay.",
    "subject_facts": "Work through todo. Then build_stage action=start (if not started) and block out at the recorded size; reference_calibrate first when you have a picture.",
    "cut_details": "Look with render_view. Cuts that report cut=false missed the surface: check the coordinates against the object's bounds.",
    "retopologize": "Look with render_view mode=shaded. Then pbr_create and texture_fill / texture_paint on the new mesh, or finalize_asset.",
    "blob_blockout": "Look with render_contact_sheet, refine forms with sculpt_stroke (grab for proportions first, then draw/crease for detail).",
    "join_objects": "Continue shaping, or validate_mesh to check the joined mesh.",
    "edit_bevel": "shade mode=auto weighted_normals=true for clean bevel shading (bevel_hard_edges does both).",
    "bevel_hard_edges": "Look with render_view. Then materials (material_create), or finalize_asset when the model is done.",
    "modifier_add": "Look with render_view; modifier_apply when the result is final.",
    "voxel_remesh": "Sculpt with sculpt_stroke; remesh again with a smaller voxel_size before fine detail.",
    "sculpt_stroke": "Look with render_view mode=clay after every few strokes; smooth where strokes overlap. When the sculpt is done: retopologize.",
    "uv_unwrap": "texture_inspect shows overlap and stretch. Then pbr_create or texture_create.",
    "auto_uv": "pbr_create (a full texture set) or texture_create, then texture_fill / texture_paint, or texture_bake.",
    "material_create": "Assign it with material_assign (or assign_to here), then look with render_view mode=shaded.",
    "material_assign": "Look with render_view mode=shaded.",
    "pbr_create": "texture_fill and texture_paint take color, roughness, metallic and height together; pbr_inspect checks the set.",
    "pbr_generate": "Look with render_view mode=shaded; pbr_inspect checks value ranges.",
    "texture_fill": "Look with render_view mode=shaded; add variation with noise or texture_paint.",
    "texture_paint": "Look with render_view mode=shaded.",
    "texture_bake": "Look with render_view mode=shaded. If detail is under 0.03 the bake is faint: deepen the high-poly detail or raise strength.",
    "armature_create": "armature_bind to skin the mesh, then pose_bone to test a bend.",
    "armature_bind": "Check method in the result (parts = rigid jointed pieces, smooth = one skin). Test a bend with pose_bone and look; fix unweighted vertices with vertex_group. Then walk_cycle or keyframe_insert.",
    "pose_bone": "Look with render_view; pose_bone reset=true returns to rest.",
    "walk_cycle": "Check it with animation_contact_sheet (frames from poses). Adjust stride_deg, knee_bend_deg or bounce and call again.",
    "keyframe_insert": "animation_contact_sheet shows the motion; fcurve_edit sets easing or makes it loop.",
    "lighting_preset": "For a finished picture use studio_shot, which also frames the camera and sets exposure.",
    "camera_create": "render_final, or studio_shot for lights, backdrop and exposure in one call.",
    "studio_shot": "Open the picture and judge it. If the subject is small or cut off change margin; if washed out lower strength.",
    "requirements": "Next: build_stage action=start subject=... kind=... (staged build: blockout, forms, details, surface, finish, each checked before going on). Before finishing: requirements action=check, action=mark the rest, then finalize_asset.",
    "finalize_asset": "If finished is false, run each listed fix and call finalize_asset again. When true: studio_shot, then export_model or save_blend.",
    "apply_transforms": "Continue; finalize_asset checks the whole model at the end.",
    "import_model": "scene_summary to see what arrived; imported models are often at a different scale.",
    "export_model": "Done. Tell the user where the file is.",
    "reference_load": "Look at silhouette.bbox_px against the picture. subject_facts action=set with the real dimensions, reference_calibrate, then block out part by part and silhouette_compare.",
    "reference_calibrate": "Check subject_px against the picture. subject_facts compares the picture's proportions with the real dimensions.",
    "silhouette_compare": "Fix the largest region first (each has a fix line), then compare again.",
    "build_stage": None,
    "shape_along_axis": "Look with render_view view=front and view=right; adjust the profile and call again on a restored checkpoint if it went too far.",
    "scatter_on_surface": "Look with render_view mode=shaded. repetition_check confirms nothing reads as a stamp.",
    "symmetry_check": None,
    "edge_analysis": None,
    "repetition_check": None,
    "photo_load": "LOOK at the preview. Fix the cut with photo_outline if needed, block out the parts at real size, mark distinctive parts (photo_outline parts=...), then photo_match_camera.",
    "photo_outline": "LOOK at the preview, then photo_match_camera (marked parts help it pick the right side).",
    "photo_match_camera": "photo_compare, and LOOK at the ghost image: wrong side or mirrored means solve again with view_hint, yaw or landmarks.",
    "photo_compare": "Fix the largest region or part first, then compare again. Solve the camera again after big proportion changes.",
    "photo_fit": "photo_compare and LOOK at the ghost; then render_contact_sheet to check the depth the photo cannot see.",
    "photo_point": "Use the world point to place or size the part (set_transform, edit_transform).",
    "line_compare": "Look at each missing line in the picture before adding it: creases, seams and part boundaries are geometry; colour edges and reflections are not.",
}

BY_GROUP = {
    "edit": "Look with render_view, or validate_mesh to check the mesh is still clean.",
    "object": "Continue; scene_summary lists what is in the scene.",
    "modifier": "Look with render_view.",
    "sculpt": "Look with render_view mode=clay.",
    "texture": "Look with render_view mode=shaded.",
    "animation": "animation_contact_sheet shows the motion.",
    "rigging": "Test with pose_bone and look.",
    "scene": "Look with render_view, or studio_shot for a finished picture.",
    "physics": "simulation_run to see the result.",
}

ERRORS = {
    "BAD_ARGUMENT": "Fix the argument named in the message and call again. operator_describe / docs list each tool's arguments.",
    "UNKNOWN_ARGUMENT": "Use one of the valid arguments listed.",
    "MISSING_ARGUMENT": "Add the missing argument and call again.",
    "UNKNOWN_TOOL": "Call guide topic=start for the list of tools.",
    "OBJECT_NOT_FOUND": "Call scene_summary to list object names.",
    "NO_ACTIVE_OBJECT": "Pass the object name; scene_summary lists them.",
    "NO_OBJECTS": "Create or import a model first (create_primitive, blob_blockout, import_model).",
    "NOT_A_MESH": "Use a mesh object, or object_convert to turn this one into a mesh.",
    "EXCEPTION": "Blender refused this. The scene was rolled back. Check the arguments, look at scene_summary, or try a different tool for the same goal.",
    "NEEDS_WINDOW": "This needs a Blender window; use the typed tool suggested in the message instead.",
    "CANNOT_RUN": "The command does not apply here. Use a typed tool, or operator_describe to see what it needs.",
    "RENDER_FAILED": "Try engine=workbench, or pass an explicit filepath in a folder you can write to.",
    "NOT_FINISHED": "Call finalize_asset and follow its fix lines.",
}


def for_result(tool_name, spec, result):
    if not spec.get("mutates"):
        return None
    return NEXT.get(tool_name) or BY_GROUP.get(spec.get("group"))


def for_error(code):
    return ERRORS.get(code, "Read the message, fix the call, and try again; guide topic=start lists how to work.")
