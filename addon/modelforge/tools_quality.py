"""The quality gate (asset_check) and the built-in guide that tells any AI model how to work well."""
from . import core
from . import tools_texture as tex
from .core import ToolError, tool

GUIDES = {
    "start": """HOW TO WORK
1. scene_summary first. Distances are meters, angles degrees, colours are sRGB 0-1 as seen on screen (hex / 255).
2. Every result is data: ok, result, diff (what changed), checkpoint_id. On an error read error.hint; it says what to do next.
3. Look at your work after every few changes. render_view mode=clay shows form, normals shows dents and flipped faces,
   albedo shows colours and textures, shaded shows materials under light. Never claim something looks right without rendering it.
4. Measure instead of guessing: object_info, measure, validate_mesh, texture_inspect, asset_check.
5. Every change is checkpointed; restore undoes it exactly. Try things, compare, and restore if worse.
6. Prefer a dedicated tool. When none fits, use blender_search to find the operator, node or setting, then
   operator_call, node_edit or data_set (guide topic anything_else).
7. Finish with finalize_asset (it fixes what it can and lists what blocks a finished model), then studio_shot for
   the picture, then save_blend and export_model.

THE SHORT PATH (each is one call that encodes good practice)
- requirements action=set: write the request down as a checklist before modelling (sizes, colours, parts, style).
- blob_blockout: start any organic shape from overlapping spheres and capsules. Hard-surface: create_primitive and
  create_profile_mesh, sized in meters from the request.
- Hard-surface parts are rarely boxes: create_profile_mesh extrudes a real outline (reference=<name> traces it from a
  reference image), shape_section gives it a real cross-section (round, chamfered, tapered), then cut_details presses
  windows, panels, door lines and holes into it as real geometry. Fine repeating texture goes in the normal map:
  surface_pattern. From a reference image, read guide topic=reference first: facts, block-out, sections, then detail.
- bevel_hard_edges: bevel and shade every hard edge once a part's shape is final (before cut_details).
- retopologize: after sculpting, one call makes a light clean mesh and bakes the sculpt's detail and colour onto it.
- auto_uv: unwrap and pack before any texture work. walk_cycle: a looping walk on a biped armature.
- studio_shot: backdrop, lights, framed camera, exposure and the render. Open the picture and judge it.
- requirements action=check, then mark what you can only see; finalize_asset reports finished=true when nothing is open.
Every result ends with "next": the sensible following step.
Topics: modeling, reference, texturing, pbr, sculpting, lighting_rendering, animation, rigging, physics, video, effects,
anything_else, quality.""",

    "modeling": """MODELING A GOOD MESH
Plan: name the parts, their real sizes in meters, and which primitive each starts from. One object per rigid part.
Block out: create_primitive / create_profile_mesh (lathe or extrude a 2D outline) at real size. Check proportions with
  render_contact_sheet before adding any detail.
Refine: select_elements then edit_extrude, edit_inset, edit_loop_cut, edit_bevel. Mirror, array, solidify, subdivision and
  boolean go through modifier_add so they stay editable; apply only at the end.
Curved pipes and cables: curve_create with bevel_depth. Lettering: text_create.
Quality bar: quads where the surface bends, no n-gons on curved areas, bevel hard edges that catch light (even 2-5 mm),
  shade mode=auto at 30 degrees with weighted normals, apply scale (apply_transforms), origin at the bottom centre for props.
After each stage: validate_mesh (aim for score 100: no non-manifold edges, no loose or duplicate vertices, no flipped
  normals) and render_view mode=normals to spot shading errors.
Common mistakes: detail before proportions; unapplied scale (breaks bevels and UVs); booleans left as n-gon soup
  (follow with edit_convert_faces or a remesh); overlapping duplicate faces (edit_merge_by_distance).""",

    "reference": """MODELING FROM REFERENCE IMAGES (the order working artists use; each step gates the next)
1. Know the subject before touching geometry. Identify exactly what it is. One picture never shows all three
   dimensions: look up the real size (maker's specifications, manuals) and more angles (other photos, the far side,
   the top) instead of inventing them. subject_facts action=set records name, width (X), depth (Y), height (Z), the
   source, and guessed=[...] for anything still estimated. Say which numbers were guesses when you report.
2. reference_load each image with its view. LOOK at silhouette.bbox_px: it is where the subject was found. Glow,
   shadows and captions are not the subject: pass subject_px=[x0, y0, x1, y1] to reference_calibrate to correct it.
3. reference_calibrate to a real measurement. subject_facts then compares each picture's proportions with the
   recorded dimensions; a mismatch over 6% means the wrong variant or a wrong subject box. Fix it now.
4. Block out: one simple object per real part (a pistol is slide, frame, grip, trigger guard, magazine base, not one
   outline), named for what the part does. create_profile_mesh reference=<name> region=[...] traces a part's outline.
   No detail yet.
5. Give every part its cross-section with shape_section. An extruded outline is a slab with square edges; real parts
   are round, chamfered or tapered across their thickness (an oval grip, a chamfered slide top, a narrow dust cover).
   Thickness per part comes from subject_facts and other angles, not from one constant.
6. silhouette_compare against every reference; fix the largest region first; compare again. Detail tools (cut_details,
   surface_pattern) stay locked until IoU reaches 0.85. Also subject_facts action=check for the unseen dimension, and
   turn the model: render_contact_sheet, not only the reference's own view.
7. Secondary forms as geometry, largest first: cut_details for ports, slots, panels, grooves that change the outline or
   catch light at viewing distance; separate small parts for levers, pins and sights.
8. Tertiary detail in the texture: surface_pattern for checkering, knurling, stippling, ribs; engravings and wear when
   texturing. Do not cut fine repeating texture as geometry.
9. Bevels last and sized to how the part is made (moulded plastic is soft, machined steel is tight), judged in a lit
   three-quarter render: studio_shot. A head-on view hides relief.
10. Stop when IoU >= 0.92 in every view, or three iterations improve it by less than 0.005 (compare_history).
Then colour: texture_project from each reference and color_compare until score >= 0.9 (guide topic texturing).
Common mistakes: scaling from a wrong subject box; one extruded outline for the whole object; constant thickness;
detail before the block-out matches; judging cuts in a head-on view; checkering cut as geometry.""",

    "texturing": """TEXTURING A MODEL
Finished looks in one call: material_preset (wood with grain along each part, car paint, chrome, brushed metal, rubber,
glass, fabric, leather, ceramic and more). Use it before reaching for a flat colour: flat surfaces read as unfinished.
Flat colours only: material_create + material_assign (per object or per selected faces). Enough for stylised props.
Painted texture:
1. Apply scale first (apply_transforms), then uv_unwrap (smart_project is a safe default; texel_density keeps detail even).
2. texture_inspect: want overlap_fraction 0, out_of_bounds_loops 0, stretch_ratio under about 3. Fix UVs before painting.
3. texture_create with object set (256-1024 px for props; pixel_art=true for a hard-pixel look).
4. Base coat with texture_fill where=all. Then break it up by direction and place: where=normal_direction [0,0,1] for
   top faces, where=box for a region, color_b for a gradient, noise 0.1-0.3 so nothing is perfectly flat.
5. Details with texture_paint: points are world positions on the surface, radius in meters. One point is a dot, several a line.
6. From images: texture_project a calibrated reference (or any image file with a view) onto the faces that look that way.
   Do front, back, sides, top; fill what no view covers.
7. Depth: texture_bake type=ao, then keep it as the ao channel (it darkens crevices). For a low-poly from a sculpt,
   texture_bake type=normal with high_poly.
8. Surface response: material_create/material_set_texture for roughness and metallic. Real materials are rarely
   below 0.2 roughness; metals are metallic 1, everything else 0.
9. Style passes: texture_adjust (pixelate + palette for retro, saturation/contrast to taste).
10. Check: render_view mode=albedo from several views, then shaded after lighting_preset. With references, color_compare
    gives a 0-1 score plus the worst areas with the exact texture_paint call to fix each. Loop until >= 0.9.
11. texture_save (or save_blend, which packs unsaved textures) before finishing. export_model .glb carries the textures.
Wheels: create_wheel makes a tyre with tread, rim, spokes and hub in one call; do not use a plain cylinder.
No UVs needed: material_procedural (noise, brick, wave...) for stone, wood, metal wear; bake it with texture_bake
  type=color if it has to become an image.
Colour discipline: pick 3-5 base colours, vary value more than hue, darken downward-facing and crevice areas slightly,
  lighten top faces and edges slightly.""",

    "pbr": """PBR TEXTURES (maps that make a surface react to light like the real material)
The maps: base colour (no shadows or highlights painted in), roughness (0 mirror, 1 matte), metallic (1 bare metal, else 0),
  normal (fine surface direction), height (source of the normal map), ambient occlusion (dark crevices).
Ready-made tiling surface: pbr_generate pattern=bricks|tiles|planks|stone|concrete|metal_plates|rusty_metal|fabric with
  object set. Give the object UVs sized to the surface (uv_unwrap method cube); the uv scale argument sets the repeats.
Painted per object:
1. uv_unwrap, then pbr_create (keeps an existing colour texture, adds the other maps at the same size).
2. Paint material by material, not map by map. One texture_fill or texture_paint call takes color, roughness, metallic
   and height together, so a rust patch is color brown + roughness 0.9 + metallic 0 + height 0.55 in one stroke.
3. height: 0.5 is the surface. Grooves, seams and scratches 0.3-0.45; rivets, welds and raised trim 0.6-0.8. The normal
   map follows automatically. Keep changes small; big shapes belong in the mesh.
4. texture_bake type=ao to fill the AO map; type=normal with high_poly to take detail from a sculpt instead of painting it.
Values that look right: painted metal is metallic 0 (the paint is not metal); bare steel 1 with roughness 0.25-0.5;
  rust and dirt are metallic 0, roughness 0.8+; wood 0.5-0.8; plastic 0.3-0.5; rubber 0.9; polished stone 0.1-0.2.
  Base colour between 0.04 and 0.95; bare metals are bright (0.5-1.0), charcoal is about 0.04. Vary roughness: worn
  edges and touched areas smoother, crevices rougher (noise on texture_fill varies roughness too).
Check: pbr_inspect returns pass/warn/fail per rule and a picture of every map plus the material on a lit sphere.
  Look at the sphere: highlights should break up across the surface, relief should read without looking like plastic.
Deliver: pbr_export (packing=orm for glTF and Unreal, DirectX normals for Unreal), or export_model .glb which
  carries the maps; save_blend packs them.
Images from files: material_set_texture connects any image to a channel; texture_height_to_normal turns a bump image
  into a normal map.""",

    "sculpting": """SCULPTING
1. Start from a block-out mesh with roughly even faces (voxel_remesh makes it even).
2. sculpt_stroke: points are world positions on the surface, radius and strength in meters/0-1. Large radius and low
   strength first (grab, clay_strips, inflate); small radius later (crease, pinch). smooth between passes.
3. Detail needs geometry: sculpt_dyntopo while shaping, or multires_setup for levels of detail on clean topology.
4. Mirror symmetric work with the stroke's symmetry option rather than stroking twice.
5. Check often with render_view mode=clay and normals from two views; restore a stroke that made it worse.
6. To use the sculpt in a game: build or decimate a low-poly, uv_unwrap it, texture_bake type=normal with high_poly.
engine=native needs Blender open with a 3D view; engine=numpy works in the background on existing vertices.""",

    "lighting_rendering": """LIGHTING AND FINAL RENDERS
1. lighting_preset (three_point for most subjects, studio_soft for even product shots, outdoor_sun for exteriors).
   It sizes itself to the objects. Add or adjust single lights with light_create and data_set.
2. camera_create view=three_quarter orthographic=false frames the model and becomes the scene camera. Lens 50-85 mm
   flatters objects; below 35 mm distorts. dof_distance adds depth of field.
3. A ground plane (create_primitive plane, scaled up) gives the subject a shadow to sit on.
4. render_settings: eevee for speed, cycles for accurate light (samples 64-256). Set resolution here.
5. render_final writes the image (or animation=true for a sequence or .mp4). Look at the result; if it is dark raise the
   preset strength or exposure, if washed out lower it.
6. world_set for a background colour or an HDRI file. Compositor effects: node_edit with compositor=true.
render_view is for quick looks while working and ignores the scene camera; render_final is the real output.""",

    "animation": """ANIMATION
1. frame_set frame_start, frame_end and fps (24 is standard; 48 frames = 2 seconds).
2. keyframe_insert with a list of {frame, value}. property is location, rotation_euler (degrees), scale, or any
   property path such as data.energy on a light or modifiers["Wave"].height.
3. interpolation: BEZIER eases in and out (default), LINEAR for constant speed, CONSTANT for instant switches.
4. See the motion: animation_contact_sheet renders chosen frames side by side and reports how far things moved.
   animation_info lists every curve and key.
5. Principles: key the extremes first, then breakdowns; ease into and out of holds; offset parts by a few frames so they
   do not all move at once; a bounce squashes at contact and loses height each time.
6. Constraints do work for you: constraint_add TRACK_TO keeps a camera on a subject, FOLLOW_PATH moves along a curve.
7. Shapes that change: shape_key add, then key data.shape_keys.key_blocks["Name"].value.
8. Output with render_final animation=true.""",

    "rigging": """RIGGING A CHARACTER OR MECHANISM
1. Mesh first: clean, scale applied, enough edge loops at every joint (three at elbows and knees).
2. armature_create with bones placed inside the mesh, head at the joint that rotates, tail toward the next joint.
   Parents before children; connect=true where the child starts at the parent's tail.
3. armature_bind method=automatic. Read the result: every bone should move some vertices and unweighted_vertices
   should be 0. If automatic fails, try envelope, or empty plus vertex_group for rigid parts (weight 1 to one bone).
4. Test by posing: pose_bone rotation_deg on each joint, render_view, look for collapsing or stray vertices, fix weights
   with vertex_group, then pose_bone reset.
5. Animate with pose_bone frame=N (keys the bone) or keyframe_insert with bone set. IK: constraint_add type=IK on the
   last bone of a chain with a target and properties {"chain_count": 2}.
Rigid machines need no weights: parent parts to each other with set_parent and animate the objects.""",

    "physics": """PHYSICS
1. physics_add type=rigid_body_passive on the ground and anything static; rigid_body_active on what should fall or be hit.
   collision_shape: BOX or SPHERE are fast and stable; CONVEX_HULL for general shapes; MESH only for static concave colliders.
2. Cloth: a subdivided plane, physics_add type=cloth, pin_group for the vertices that hold it; colliders need type=collision.
3. simulation_run steps the frames in order and reports where each object ends and whether it came to rest.
   Objects must start apart: overlapping bodies explode on frame 1.
4. Look with animation_contact_sheet. Particles, hair and fluids: blender_search then operator_call and data_set.""",

    "video": """VIDEO EDITING AND CAMERA TRACKING
Editing (the video sequencer):
1. render_settings resolution and fps to match the footage. sequence_add each clip (movie, image, sound, color, text, scene).
   Higher channels cover lower ones; give each clip a start frame so they follow one another.
2. sequence_edit: split cuts a strip at a frame, trim changes its ends, move repositions it, delete removes it. For a
   crossfade, move the second strip so it overlaps the first on another channel, then action=crossfade. fade for fades
   to and from black or silence. effect for blur, glow and speed. set for volume, opacity, position and text.
3. sequence_info lists the timeline and its gaps; with frames to preview it renders them so you can look at the cut.
   Check a frame on each side of every cut and in the middle of every transition.
4. render_final with animation=true writes the edit (MP4 or image sequence). While strips exist it renders the edit,
   not the 3D scene; add the 3D scene as a scene strip to include it.
Camera tracking (matching a 3D camera to filmed footage):
1. motion_track load, then detect (lower threshold for more features; want 20+ spread over the frame).
2. track; then info: you need at least 8 tracks that last between the two solve keyframes.
3. solve with two keyframes far enough apart that the camera has clearly moved. An error under 1 pixel is good,
   under 0.3 excellent; above 3, delete short tracks and solve again.
4. setup makes the camera that follows the footage and returns the 3D points. Place models among those points.""",

    "effects": """HAIR, SMOKE, FIRE, LIQUID AND DRAWING
Hair, fur, grass: hair_create on the mesh. Start with count 500-2000 and children 10-50 rather than a huge count. Paint a
  vertex group (vertex_group) and pass it as the density group so it only grows where wanted. Check where the tips reach
  against the size you expect, then render_final. Style through properties (clumping, kink, roughness).
Smoke and fire: a box mesh as the domain, a small mesh inside it as the emitter. fluid_setup type=gas with flows and
  frames to measure; the smoke amount should grow and its height should rise frame by frame. Resolution 32 to test, 64+
  to finish. Fire: flow type fire or both. Then light it and render_final at a frame where there is smoke.
Liquid: fluid_setup type=liquid; the emitter mesh is the starting volume of liquid (behavior geometry) or a tap (inflow).
  Add the floor and walls as obstacles. The liquid's height range should fall and settle.
Cloth and rigid bodies: guide topic physics.
Drawing: grease_pencil_draw makes lines and filled shapes from world-space points; use it for 2D animation (one drawing
  per frame number), annotations and outlines. render_view shows it.
Geometry nodes (scattering, procedural shapes): node_edit on a geometry-nodes modifier; node_inspect to read back.""",

    "anything_else": """ANYTHING IN BLENDER THAT HAS NO DEDICATED TOOL
Every feature of Blender is reachable through four checked calls:
- blender_search "words": finds operators, node types, modifiers, constraints and tools by keyword.
- operator_describe then operator_call: run any command. Pass object and mode (EDIT, POSE...) so it has the context it
  needs. Commands from another editor (sequencer, graph, dope sheet, NLA, image, UV, node, clip) run in that editor
  automatically; name the editor when the automatic choice is wrong. Tools a person drags with the mouse (move, rotate,
  bevel...) work by number: pass the value arguments instead of dragging.
- data_describe then data_set / data_get: read or change any setting by path, e.g.
  objects["Cube"].modifiers["Bevel"].segments, scene.eevee.use_raytracing, materials["M"].node_tree.nodes["X"].inputs[0].default_value.
  data_describe with an empty path lists the top level; describe a collection to list its items.
- node_edit / node_inspect: build shader, geometry-nodes, world and compositor graphs node by node.
- addon_manage switches installed add-ons on (their commands then show up in blender_search); preferences reads and
  changes application settings for the session; render_settings can put Cycles on the graphics card.
Method: search, describe, change one thing, then look (render_view) or read back (data_get). Operators that run scripts
or touch files are refused on purpose; files go through save_blend, export_model, import_model,
texture_save and render_final, which make backups.""",

    "quality": """WHAT DONE MEANS
Run asset_check; every check should pass. It covers:
- Mesh: validate_mesh score 100, no non-manifold or loose geometry, no flipped normals, scale applied.
- Shape: silhouette_compare IoU >= 0.92 per reference view (when working from references).
- UVs: no overlap, nothing outside the 0-1 square, stretch ratio under about 3-4, even texel density.
- Surface: every mesh has a material; textures are not one flat colour and are saved; color_compare >= 0.9 with references.
- Budget: triangle count fits the target (game props: hundreds to a few thousand; hero assets up to tens of thousands).
- Presentation: render_final under lighting_preset from a three-quarter camera, looked at and judged.
Then save_blend and export_model. Report what was checked and anything that is still a warning.""",
}


def _check(checks, obj, name, status, detail, fix=None):
    checks.append({"object": obj, "check": name, "status": status, "detail": detail, "fix": fix})


@tool("asset_check")
def asset_check(a):
    objs = [o for o in core.get_objs(a.get("objects")) if o.type == "MESH"]
    if not objs:
        raise ToolError("NO_MESHES", "There are no mesh objects to check")
    checks = []
    budget = a.get("max_triangles") or (50000 if a["target"] == "game" else None)
    tris = 0
    mats, images = set(), set()
    validate = core.HANDLERS["validate_mesh"]
    for o in objs:
        n = o.name
        v = validate(core.validate(core.TOOLS["validate_mesh"], {"object": n, "max_report": 1}))
        pr = {k: d["count"] for k, d in v["problems"].items() if d["count"]}
        tris += sum(len(p.vertices) - 2 for p in o.data.polygons)
        broken = {k: c for k, c in pr.items() if k in ("non_manifold_edges", "loose_verts", "loose_edges", "zero_area_faces", "degenerate_tris", "duplicate_verts")}
        if broken:
            _check(checks, n, "mesh_health", "fail", "Broken geometry: %s" % broken,
                   "edit_merge_by_distance for duplicates; validate_mesh lists each element with coordinates")
        else:
            _check(checks, n, "mesh_health", "pass", "No non-manifold, loose, duplicate or degenerate geometry")
        if pr.get("boundary_edges"):
            _check(checks, n, "watertight", "fail" if a["target"] == "print" else "warn", "%d open boundary edges" % pr["boundary_edges"],
                   "edit_fill or edit_bridge closes holes" if a["target"] == "print" else "Fine for open shapes such as planes and shells")
        if pr.get("flipped_normals"):
            _check(checks, n, "normals", "fail", "%d faces point inward" % pr["flipped_normals"], "edit_normals action=recalculate")
        else:
            _check(checks, n, "normals", "pass", "Faces point outward")
        un = v.get("unapplied") or {}
        if un.get("scale"):
            _check(checks, n, "scale_applied", "fail", "Object scale is not 1", "apply_transforms object=%s scale=true" % n)
        else:
            _check(checks, n, "scale_applied", "pass", "Scale is applied")
        if pr.get("ngons"):
            _check(checks, n, "ngons", "warn", "%d faces have more than four sides" % pr["ngons"],
                   "Fine on flat caps; elsewhere edit_convert_faces to triangles or quads")
        dims = o.dimensions
        if max(dims) < 0.001 or max(dims) > 1000:
            _check(checks, n, "real_size", "warn", "Largest side is %.4g m" % max(dims), "Check the units; set_transform or reference_calibrate")
        has_uv = bool(o.data.uv_layers)
        slots = [m for m in o.data.materials if m is not None]
        mats.update(m.name for m in slots)
        img = tex.base_image(o) if slots else None
        need = "fail" if a["needs_texture"] else "warn"
        if not slots:
            _check(checks, n, "material", need, "No material", "material_create with object=%s, or texture_create" % n)
        else:
            _check(checks, n, "material", "pass", "Materials: %s" % [m.name for m in slots])
        if not has_uv:
            _check(checks, n, "uvs", need if (a["needs_texture"] or img) else "warn", "No UV map", "uv_unwrap object=%s" % n)
        else:
            tm = tex.texel_map(o, 256, 256)
            st = tex.uv_stats(o, tm, 256, 256)
            issues = []
            if st["overlap_fraction"] > 0.02:
                issues.append("%.0f%% of the UVs overlap" % (st["overlap_fraction"] * 100))
            if st["out_of_bounds_loops"]:
                issues.append("%d UV corners lie outside the 0-1 square" % st["out_of_bounds_loops"])
            if st["stretch_ratio"] > 4:
                issues.append("texel density varies %.1fx across the surface" % st["stretch_ratio"])
            if st["unmapped_triangles"]:
                issues.append("%d triangles have no UV area" % st["unmapped_triangles"])
            if issues:
                _check(checks, n, "uvs", "warn", "; ".join(issues), "uv_unwrap object=%s method=smart_project (apply scale first)" % n)
            else:
                _check(checks, n, "uvs", "pass", "No overlap, inside 0-1, even density (%.0f px/m at 1024)" % (st["texel_density_px_per_m"]["median"] * 4))
        if img is not None:
            images.add(img.name)
            arr = tex.read(img)
            if arr[..., :3].reshape(-1, 3).std(axis=0).max() < 0.01:
                _check(checks, n, "texture", "warn", "Texture %r is one flat colour" % img.name, "texture_fill, texture_paint or texture_project")
            elif not (img.packed_file or (img.filepath and not img.is_dirty)):
                _check(checks, n, "texture", "warn", "Texture %r is painted but not saved" % img.name, "texture_save image=%s (save_blend also packs it)" % img.name)
            else:
                _check(checks, n, "texture", "pass", "Texture %r, %dx%d, saved" % (img.name, img.size[0], img.size[1]))
        elif a["needs_texture"]:
            procedural = any(m.use_nodes and any(x.type.startswith("TEX_") for x in m.node_tree.nodes) for m in slots)
            if procedural:
                _check(checks, n, "texture", "warn", "Procedural material only; it will not export as an image", "texture_bake type=color")
            elif slots:
                _check(checks, n, "texture", "warn", "Flat-colour material, no texture", "texture_create object=%s if it should be textured" % n)
    if budget:
        if tris > budget:
            _check(checks, None, "triangle_budget", "fail", "%d triangles, budget %d" % (tris, budget), "modifier_add type=DECIMATE, or model with fewer segments")
        else:
            _check(checks, None, "triangle_budget", "pass", "%d triangles, budget %d" % (tris, budget))
    fails = [c for c in checks if c["status"] == "fail"]
    warns = [c for c in checks if c["status"] == "warn"]
    score = max(0, 100 - 15 * len(fails) - 4 * len(warns))
    order = {"fail": 0, "warn": 1, "pass": 2}
    checks.sort(key=lambda c: order[c["status"]])
    return {"ready": not fails, "score": score,
            "summary": "%d failed, %d warnings, %d passed" % (len(fails), len(warns), len(checks) - len(fails) - len(warns)),
            "checks": checks, "totals": {"objects": len(objs), "triangles": tris, "materials": len(mats), "textures": len(images)}}


@tool("guide")
def guide(a):
    return {"topic": a["topic"], "text": GUIDES[a["topic"]], "topics": list(GUIDES)}
