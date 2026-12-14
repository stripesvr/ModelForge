"""0.13.0 tool definitions (craft: what good modelling looks like, measured and done). Imported by schema_v7.py."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schema_v7 import S, N, I, B, V3, LOOKS  # noqa: E402,F401

NAMES = {"$ref": "names", "description": "Objects that make up the model. Defaults to every visible mesh."}
CATEGORY = {"type": "string", "description": "What the model is (chair, mug, car, door, sword, person...), to compare with "
                                             "real sizes. Default: read from subject_facts, the requirements, collection and object names."}
ISSUES = "issues:[{severity, problem, objects, fix, why}], score, passed"

TOOLS = [
    {
        "name": "scale_check", "group": "analysis", "mutates": False,
        "description": "Is the model the size of the real thing? Compares the whole model with real ranges for about 75 kinds of "
                       "object (furniture, kitchenware, tools, weapons, electronics, vehicles, doors, people) and catches unit "
                       "mix-ups (built in centimetres, inches, 100x). Then checks parts found by name at real scale: grip and "
                       "handle thickness (a hand grips 30-40 mm), seat height, tabletop, shelf and door thickness, tyre size, "
                       "fastener heads against ISO sizes and against the model, door and window heads that do not line up, "
                       "and stairs (riser 150-197 mm, tread 250-330 mm, even risers). Skipped for toys and stylised models.",
        "args": {"objects": NAMES, "category": CATEGORY},
        "required": [],
        "returns": "{dimensions, sorted_extents, category, category_from, expected:[{extent, value, expected, off_by}], parts:[...], toy_or_stylised, %s}" % ISSUES,
        "example": {"objects": ["Chair_Seat", "Chair_Back", "Chair_Leg_FL"], "category": "chair"},
    },
    {
        "name": "thickness_check", "group": "analysis", "mutates": False,
        "description": "Measure wall thickness by casting rays inward from points spread over each part: single-sided surfaces "
                       "(no back), walls thinner than the material allows (plastic under 0.8 mm, glass under 1.5 mm, sheet metal "
                       "under 0.4 mm), cartoon-thick shells, uneven walls on moulded or cast parts, and hidden surfaces inside a "
                       "part. The material is read from the material preset and the names. Grounds, leaves, labels, cloth and "
                       "other parts that are thin on purpose are not flagged as single-sided.",
        "args": {
            "objects": NAMES, "category": CATEGORY,
            "samples": I(300, "Rays per part.", minimum=50, maximum=3000),
            "real_scale": B(True, "Judge against real material thicknesses (false for a miniature or a stylised model)."),
        },
        "required": [],
        "returns": "{objects:[{object, material, samples, open_share, thin_p10, median, thick_p90, shell, wall_ratio}], real_scale, %s}" % ISSUES,
        "example": {"objects": ["Kettle_Body", "Kettle_Lid"]},
    },
    {
        "name": "stability_check", "group": "analysis", "mutates": False,
        "description": "Would it stand? Finds the centre of mass with a real density for each part's material (metal is heavier "
                       "than plastic or wood), the footprint it rests on, and how far it can tip. Flags a model that would fall "
                       "over, a tippy one (furniture should take a 15 degree tilt), a model floating above or sunk into the "
                       "ground, and legs, feet or wheels that miss the floor. A model held well above the ground is treated as "
                       "hanging and not judged.",
        "args": {
            "objects": NAMES,
            "ground_z": N(None, "Height of the floor. Default: the top of a floor or backdrop under the model, else 0."),
        },
        "required": [],
        "returns": "{ground_z, lowest_z, height, centre_of_mass, mass_shares, resting, footprint_area, margin, margin_share, tip_angle_deg, %s}" % ISSUES,
        "example": {"objects": ["Lamp_Base", "Lamp_Arm", "Lamp_Shade"]},
    },
    {
        "name": "silhouette_read", "group": "analysis", "mutates": True,
        "description": "Read the outline the way designers judge a shape: from eight sides and from above, measuring how solid it is "
                       "(nothing sticking out), how complex the outline is, the gaps through it, and whether it survives at "
                       "thumbnail size. Reports which side reads best (put the hero camera there: studio_shot azimuth_deg) and "
                       "flags a plain blob outline or one that falls apart small. Box-shaped products are not flagged as blobs.",
        "args": {
            "objects": NAMES, "category": CATEGORY,
            "resolution": I(160, "Size of each outline render.", minimum=64, maximum=512),
            "elevation_deg": N(15, "Camera height for the eight views, degrees above the horizon.", minimum=-30, maximum=80),
        },
        "required": [],
        "returns": "{views:[{azimuth_deg, solidity, complexity, holes, pieces, thumbnail_iou, interest}], top, best_view, hero_view, flattest_view, hero_hint, %s}" % ISSUES,
        "example": {"objects": ["Robot"]},
    },
    {
        "name": "palette_check", "group": "analysis", "mutates": True,
        "description": "Judge the colour design from an unlit colour render: the value range (shapes read through light, middle "
                       "and dark values), how many hue families compete (one main colour, one secondary, one accent reads as "
                       "designed), colours that split the model evenly, large areas of fully saturated colour (toy look), and "
                       "touching parts with different materials that look the same (same tone and the same roughness).",
        "args": {"objects": NAMES, "resolution": I(256, "Size of the colour render.", minimum=96, maximum=1024)},
        "required": [],
        "returns": "{value_spread, hue_families, neutral_share, saturated_share, materials, similar_neighbours, %s}" % ISSUES,
        "example": {"objects": ["Toaster", "Toaster_Lever", "Toaster_Knob"]},
    },
    {
        "name": "delivery_check", "group": "analysis", "mutates": False,
        "description": "What a buyer, a rigger or a game engine trips over: negative or uneven unapplied scale under bevels, "
                       "modifier order (booleans before bevels, subdivision after the bevel, weighted normals last), "
                       "smooth-shading gradients across flat hard-surface faces, default names, stray origins, empty material "
                       "slots, image textures without UVs, missing image files, scene units, data maps (roughness, metallic, "
                       "normal, height) read as sRGB colour and colour maps marked Non-Color, and a triangle budget. For game, "
                       "marketplace and web it also checks texture sizes and power-of-two sizes, texel density that varies "
                       "between parts, n-gons (concave ones fold differently in each engine), hard edges with no UV seam on "
                       "normal-mapped parts, names with spaces, leftover hidden meshes, and the usual budget for the asset "
                       "class (PC: small prop 500-5000 triangles, medium 2-15k, large prop or vehicle 10-50k, character "
                       "30-100k). web adds the AR viewer limits: under 100k triangles (30-50k ideal), 10 materials, 200 parts, "
                       "2048 px textures, one UV map, about 10 MB.",
        "args": {
            "objects": NAMES,
            "target": S("render", "Where the model goes: render (stills), game (an engine), marketplace (sold as a file) or web (glTF "
                                  "for a browser or AR). game, marketplace and web check scale, origins, names and budgets strictly.",
                        enum=["render", "game", "marketplace", "web"]),
            "budget": I(None, "Triangle budget for the whole model. Default for game: the usual range for its asset class.", minimum=1),
            "category": CATEGORY,
            "engine": S(None, "Engine the asset goes to: unreal, unity, godot or gltf. Adds that engine's checks: collision hulls (10 or fewer; Unity convex colliders 255 triangles), the render mesh used as collision, LOD chains (each about half, same origin and bounds), SM_/SK_/M_ names for Unreal, sockets, the normal-map green channel and texture memory.", enum=["unreal", "unity", "godot", "gltf"]),
        },
        "required": [],
        "returns": "{target, objects:[{object, modifiers, smooth_shaded_share, flat_face_gradient_share}], triangles, textures, materials, texel_density_px_per_m, ngons, asset_class, usual_budget, estimated_mb, engine, engine_objects:[{object, triangles, collision, lods}], sockets, texture_memory_mb, texture_memory:[{image, size, role, format, mb}], units_note, %s}" % ISSUES,
        "example": {"objects": ["Crate"], "target": "game", "budget": 3000},
    },
    {
        "name": "shot_check", "group": "analysis", "mutates": False,
        "description": "Check the camera and lights of the final picture before rendering: lens for the subject (products 70-135 mm, "
                       "characters 50-105, vehicles 50-200, interiors and buildings 18-50; wide lenses close up distort), a "
                       "straight-on flat view, a tilted camera on architecture (converging verticals), focus that misses the "
                       "subject, the Standard view transform clipping highlights (AgX rolls them off), too few light bounces, "
                       "glass without transmission bounces, noise, low resolution, and the key-to-fill ratio and a key light "
                       "sitting at the camera.",
        "args": {
            "objects": NAMES, "category": CATEGORY,
            "camera": {"type": "string", "description": "Camera to check. Default: the scene camera."},
            "subject": S(None, "product, character, vehicle or environment. Default: from the category and size.",
                         enum=["product", "character", "vehicle", "environment"]),
            "final": B(True, "This is the final picture (judge resolution, angle and orthographic cameras)."),
        },
        "required": [],
        "returns": "{camera, subject, distance, lens_35mm_equivalent, yaw_off_axis_deg, camera_elevation_deg, focus_distance, view_transform, resolution, lights:[...], key, key_fill_ratio, %s}" % ISSUES,
        "example": {"objects": ["Headphones"]},
    },
    {
        "name": "anatomy_check", "group": "analysis", "mutates": False,
        "description": "Figures beyond the head count (it runs proportion_check too): a mirror-perfect body or face (real ones are "
                       "0.5-3% asymmetric), legs that are straight tubes (no calf, knee or thigh shape), feet and hands against "
                       "the head (a hand is about as long as the face, 0.8 heads), shoulders (about 1.7 heads for women, 2 for "
                       "men, judged when the arms hang down), eyes that are plain spheres (no cornea), and balance (the centre "
                       "of mass over the feet).",
        "args": {
            "objects": NAMES,
            "style": S("realistic", "Proportion style.", enum=["realistic", "heroic", "stylized", "chibi"]),
            "head": {"type": "string", "description": "The head object, when the figure is in parts."},
        },
        "required": [],
        "returns": "{height, head_height, heads_tall, asymmetry_share_of_head, leg_profile_variation, foot_length_heads, hand_length_heads, balance_margin, shoulder_width_heads, %s}" % ISSUES,
        "example": {"objects": ["Body", "Head", "Hand_L", "Hand_R"], "style": "realistic"},
    },
    {
        "name": "craft_review", "group": "quality", "mutates": True,
        "description": "The full review a senior artist gives, in one call: runs silhouette_read, scale_check, bevel_audit, "
                       "detail_hierarchy, part_read_check, material_audit, palette_check, thickness_check, stability_check, "
                       "topology_report, delivery_check and (with a camera) shot_check and render_audit (anatomy_check for "
                       "figures), and scores them on one rubric: silhouette 15, proportion and scale 15, edges 10, detail 15, "
                       "materials 15, construction 10, topology and delivery 10, presentation 10. Each axis is also rated 1-5: "
                       "below 3 on any axis means not done, below 3 on silhouette or proportion means start again from the "
                       "blockout. Name the destination: target print adds print_check; a skinned model adds rig_check. "
                       "Returns a grade, a verdict, whether it ships, the fixes in order and the one to do next (focus: fix only "
                       "that, then review again). Use it before finalize_asset.",
        "args": {
            "objects": NAMES, "category": CATEGORY,
            "figure": B(None, "The model is a character or creature figure. Default: from the category."),
            "style": S("realistic", "Proportion style for a figure.", enum=["realistic", "heroic", "stylized", "chibi"]),
            "target": S("render", "Where it goes: render, game, marketplace, web (as in delivery_check) or print (a 3D printer).",
                        enum=["render", "game", "marketplace", "web", "print"]),
            "process": S(None, "Printing process when target is print: fdm, sla, sls or mjf.", enum=["fdm", "sla", "sls", "mjf"]),
            "engine": S(None, "Engine for game delivery (as in delivery_check): unreal, unity, godot or gltf.", enum=["unreal", "unity", "godot", "gltf"]),
            "max_fixes": I(8, "How many fixes to list.", minimum=1, maximum=40),
        },
        "required": [],
        "returns": "{score, grade, shippable, verdict, target, categories:[{category, weight, score, rating, checks, issues}], fix_first:[{category, severity, problem, fix, check}], focus, all_issues, skipped, note}",
        "example": {"objects": ["Radio", "Radio_Grille", "Radio_Knob_L", "Radio_Knob_R"], "category": "radio"},
    },
    {
        "name": "add_fasteners", "group": "craft", "mutates": True,
        "description": "Put real screws, bolts or rivets on a side of a part, at real ISO sizes: socket cap screws (hex key "
                       "socket, sitting in a counterbore), button heads, hex bolts with a washer face, or domed rivets. size "
                       "auto picks the metric size from the part (heads about 3.5% of the side, M3 heads are 5.5 mm, M5 8.5 mm, "
                       "M8 13 mm). Patterns: corners, edges (round the perimeter at even spacing), row, centre, or your own "
                       "points. Each head is placed on the real surface, facing out, as one object parented to the part.",
        "args": {
            "object": {"type": "string", "description": "The part the fasteners go on."},
            "side": S("front", "Which side: front is -Y, back +Y, left -X, right +X, top +Z, bottom -Z.",
                      enum=["front", "back", "left", "right", "top", "bottom"]),
            "kind": S("socket_cap", "Head type.", enum=["socket_cap", "button", "hex_bolt", "rivet"]),
            "size": S("auto", "Metric size (M2-M24) or auto."),
            "pattern": S("corners", "Where they go.", enum=["corners", "edges", "row", "centre"]),
            "count": I(None, "Number of fasteners for pattern row.", minimum=1, maximum=64),
            "spacing": N(None, "Spacing in meters for pattern edges. Default: 40-100 mm by size.", minimum=0.002),
            "inset": N(None, "Distance from the edges in meters. Default: 1.6 head diameters or 6% of the side.", minimum=0),
            "points": {"type": "array", "items": {"type": "array"}, "description": "Your own positions as [u, v] pairs from 0 to 1 across the side (as in the mount tools). Overrides pattern."},
            "embed": N(0.15, "How much of the head height sinks into the surface (0-1).", minimum=0, maximum=1),
            "material": S("brushed_metal", "Look of the heads.", enum=LOOKS),
            "color": {"$ref": "vec3", "description": "Colour of the heads (sRGB 0-1), e.g. brass [0.86, 0.66, 0.3] with material brass."},
            "name": {"type": "string", "description": "Name of the fastener object. Default <object>_Fasteners."},
        },
        "required": ["object"],
        "returns": "{object, kind, size, head_diameter_mm, visible_height_mm, count, side, missed, note}",
        "example": {"object": "Housing", "side": "front", "kind": "socket_cap", "pattern": "corners"},
    },
    {
        "name": "clean_stack", "group": "craft", "mutates": True,
        "description": "Set up the modifier stack and shading the way hard-surface artists do: apply scale first, booleans, then "
                       "the bevel (adds a 2-segment angle-limited bevel with hardened normals if there is none, about 1.5% of "
                       "the smallest side), mirror and array, subdivision, triangulate, smooth by angle, and weighted normals "
                       "last so flat faces shade flat. Organic meshes just get smooth shading. Fixes what delivery_check reports "
                       "about modifier order and shading gradients.",
        "args": {
            "objects": NAMES,
            "kind": S("auto", "hard_surface or organic; auto decides from the mesh.", enum=["auto", "hard_surface", "organic"]),
            "bevel": B(True, "Add a bevel to hard-surface parts that have none."),
            "bevel_width": N(None, "Bevel width in meters. Default: 1.5% of the smallest side (at least 0.2 mm).", minimum=0),
            "segments": I(2, "Bevel segments (2-3 catch a soft highlight).", minimum=1, maximum=8),
            "angle_deg": N(30, "Edges sharper than this get the bevel and stay sharp in shading.", minimum=1, maximum=89),
            "apply_scale": B(True, "Apply the object's scale first so widths come out true."),
        },
        "required": [],
        "returns": "{objects:[{object, kind, changes, stack}]}",
        "example": {"objects": ["Housing", "Lid"]},
    },
    {
        "name": "turntable", "group": "eye", "mutates": True,
        "description": "Make a seamless 360 degree turntable: the model (or the camera and lights) turns on a pivot at its base "
                       "centre with linear motion, and the frame range leaves out the last frame so the loop has no hitch. "
                       "preview renders a strip of frames to check it. Render the animation as a PNG sequence afterwards.",
        "args": {
            "objects": NAMES,
            "seconds": N(6, "Length of one turn (6-12 s reads well).", minimum=1, maximum=120),
            "fps": I(None, "Frames per second. Default: the scene's.", minimum=1, maximum=120),
            "start_frame": I(1, "First frame.", minimum=0),
            "mode": S("object", "object turns the model under fixed lights (highlights travel over it); camera orbits the camera and lights.",
                      enum=["object", "camera"]),
            "direction": S("counterclockwise", "Turn direction seen from above.", enum=["counterclockwise", "clockwise"]),
            "lights_follow": B(True, "In camera mode, turn the lights with the camera."),
            "preview": B(True, "Render a strip of frames."),
            "preview_frames": I(6, "Frames in the preview strip.", minimum=2, maximum=12),
            "filepath": {"type": "string", "description": "Preview PNG path."},
        },
        "required": [],
        "returns": "{pivot, turned, skipped, frames, frame_range, fps, seconds, interpolation, mode, preview, next}",
        "example": {"objects": ["Sneaker"], "seconds": 8},
    },
    {
        "name": "breakdown_sheet", "group": "eye", "mutates": True,
        "description": "Make the portfolio breakdown sheet reviewers expect, in one picture: the beauty shot (through the scene "
                       "camera), a clay render, the wireframe over the clay (edge flow), flat black silhouettes from the front, "
                       "side and three-quarter at thumbnail size, unlit colour flats, the UV layout, a close-up of the "
                       "busiest detail, a scale reference (a 1.75 m person, or a 10 cm ruler for small things) and a caption "
                       "with triangles, vertices, objects, materials, size and textures. Showing only beauty renders hides the "
                       "craft; this shows form, topology and materials apart.",
        "args": {
            "objects": NAMES,
            "tile": I(480, "Size of each panel in pixels.", minimum=200, maximum=1200),
            "azimuth_deg": N(35, "Side the clay and wireframe panels look from.", minimum=-180, maximum=360),
            "title": {"type": "string", "description": "Title in the caption. Default: the model's name."},
            "filepath": {"type": "string", "description": "Output PNG path."},
        },
        "required": [],
        "returns": "{filepath, images, tiles, triangles, vertices, objects, materials, dimensions, wire_edges_drawn, beauty_from}",
        "example": {"objects": ["Camera_Body", "Camera_Lens"]},
    },
    {
        "name": "lookdev", "group": "eye", "mutates": True,
        "description": "Check the materials under three different lights side by side, as lookdev artists do: a studio softbox "
                       "rig, a soft overcast sky and hard sun, with an 18% grey ball and a chrome ball for reference. Reports "
                       "for each light how much of the model blows out to white, goes black or looks flat; a material tuned "
                       "under one light often breaks under another.",
        "args": {
            "objects": NAMES,
            "resolution": I(360, "Size of each panel.", minimum=128, maximum=1024),
            "balls": B(True, "Add the grey and chrome reference balls."),
            "engine": S("auto", "Render engine.", enum=["auto", "eevee", "cycles"]),
            "filepath": {"type": "string", "description": "Output PNG path."},
        },
        "required": [],
        "returns": "{filepath, images, lights:[{light, subject_median, clipped, crushed, contrast_p90_p10}], issues, passed, consistency, note}",
        "example": {"objects": ["Kettle"]},
    },
    {
        "name": "lod_generate", "group": "file", "mutates": True,
        "description": "Make lighter level-of-detail copies for games (default 50%, 25% and 10% of the triangles), named "
                       "<name>_LOD1, _LOD2... in their own hidden collection, with the surface error of each measured so a "
                       "LOD that breaks the outline shows up.",
        "args": {
            "objects": NAMES,
            "ratios": {"type": "array", "items": {"type": "number"}, "default": [0.5, 0.25, 0.1], "description": "Triangle share of each LOD."},
            "collection": {"type": "string", "description": "Collection for the copies. Default LODs."},
            "hide": B(True, "Hide the copies in the viewport."),
        },
        "required": [],
        "returns": "{objects:[{object, lods:[{lod, object, ratio, triangles, surface_error_share}]}], collection, worst_surface_error_share, warning, note}",
        "example": {"objects": ["Barrel"]},
    },
    {
        "name": "collision_generate", "group": "file", "mutates": True,
        "description": "Make simple collision for game engines: a convex hull around each object (or each separate part, or a box), "
                       "kept under the engines' vertex limit, named UCX_<name>_00 so Unreal and most importers read it as "
                       "collision, shown as wire and hidden from renders.",
        "args": {
            "objects": NAMES,
            "shape": S("convex", "convex hull of the whole object, per_part (a hull for each separate piece), or box.",
                       enum=["convex", "per_part", "box"]),
            "max_vertices": I(64, "Most vertices per hull (engines allow up to 255).", minimum=8, maximum=255),
            "max_hulls": I(16, "Most hulls per object for per_part.", minimum=1, maximum=64),
        },
        "required": [],
        "returns": "{hulls:[{object, for, vertices, faces}], count, note}",
        "example": {"objects": ["Crate"], "shape": "convex"},
    },
    {
        "name": "print_check", "group": "analysis", "mutates": False,
        "description": "Will it 3D print? The checks a slicer makes, in its order: watertight (no open edges), no edges shared "
                       "by three faces or pinched vertices, faces turned inside out, zero-area faces, the model crossing itself, "
                       "wall thickness against the process minimum (FDM 0.8 mm, SLA 0.5, SLS 0.8, MJF 0.7; 1.0 free-standing, "
                       "design 20% above), pieces smaller than the process resolves, enclosed cavities that need escape holes "
                       "(SLA and SLS 3.5 mm, MJF 3 mm), parts printed together closer than the process can keep apart, overhangs "
                       "past 45 degrees that need support (with the orientation that needs least), and a size that is a unit "
                       "mix-up or bigger than a printer bed. Assumes 1 Blender unit = scale_mm millimetres.",
        "args": {
            "objects": NAMES,
            "process": S("fdm", "fdm (filament), sla (resin), sls (nylon powder) or mjf (HP Multi Jet Fusion).", enum=["fdm", "sla", "sls", "mjf"]),
            "scale_mm": N(1000, "Millimetres per Blender unit: 1000 when modelled in metres (the default).", minimum=1e-6),
            "assembled": B(False, "The parts are printed together and must move (hinges, chains): check their clearance."),
            "samples": I(400, "Wall thickness samples per object.", minimum=50, maximum=5000),
        },
        "required": [],
        "returns": "{process, size_mm, support_share, best_orientation, support_by_orientation, objects:[{object, open_edges, non_manifold_edges, non_manifold_vertices, flipped_neighbours, degenerate_faces, self_intersections, volume_mm3, cavities, wall_min_mm, wall_median_mm}], pieces, note, %s}" % ISSUES,
        "example": {"objects": ["Bracket"], "process": "fdm"},
    },
    {
        "name": "rig_check", "group": "analysis", "mutates": True,
        "description": "Is the skin ready to animate and export? Vertices with no bone weight (they stay behind), more than 4 "
                       "bone influences (glTF and most engines keep 4), weights that do not sum to 1, weights leaking across to "
                       "the other side (one thigh following the other), joints outside the mesh (a limb bends round the wrong "
                       "point), IK chains drawn dead straight (no bend direction), left bones that do not mirror a right bone, "
                       "unapplied or negative scale on the armature or the mesh, and over 254 bones for AR. fix=true keeps the "
                       "strongest 4 weights per vertex and renormalises.",
        "args": {
            "objects": NAMES,
            "max_influences": I(4, "Bone influences allowed per vertex.", minimum=1, maximum=16),
            "target": S("game", "render, game or web (web also checks the 254-bone limit; game and web make extra influences medium).",
                        enum=["render", "game", "web"]),
            "fix": B(False, "Limit influences and normalise the weights."),
        },
        "required": [],
        "returns": "{meshes:[{object, armature, vertices, unweighted, over_limit, max_influences, not_normalised, leaks_across}], armatures, bones, joints_outside, vertices_fixed, %s}" % ISSUES,
        "example": {"objects": ["Character_Body"], "target": "game"},
    },
    {
        "name": "uv_check", "group": "analysis", "mutates": False,
        "description": "The UV validation a technical artist runs before a bake, per object: collapsed UV faces, stretch inside "
                       "islands (over 20% off), islands at half or double the texel density of the rest, islands outside 0-1 "
                       "or across a tile border, overlap, a layout that fills too little of the texture, too many tiny islands, "
                       "islands closer than the padding a mipmap needs at the final size (2 px at 256, 4 at 512, 8 at 1K, 16 at "
                       "2K, 32 at 4K), baked textures whose gutter is empty instead of dilated, mirrored islands, and a second "
                       "UV map (lightmap) that overlaps or leaves 0-1.",
        "args": {
            "objects": NAMES,
            "resolution": I(None, "Final texture size in pixels: sets the padding and the texel density figures. Default: the largest texture on each object, else 1024 (what auto_uv packs for).", minimum=64, maximum=8192),
            "padding_px": I(None, "Padding wanted between islands at that size. Default: RizomUV's standard for the size.", minimum=1),
            "allow_overlap": B(False, "Mirrored or stacked islands share texture on purpose."),
            "tiling": B(False, "UVs leave 0-1 on purpose (a tiling material or trim sheet)."),
            "check_textures": B(True, "Also check that baked textures fill the gutter around the islands."),
        },
        "required": [],
        "returns": "{objects:[{object, uv_maps, islands, faces, resolution, padding_px, collapsed_uv_faces, stretched_share, texel_density_px_per_m, off_density_share, islands_outside_0_1, overlap_share, coverage, closest_islands_px, undilated_textures, mirrored_islands, lightmap}], %s}" % ISSUES,
        "example": {"objects": ["SM_Crate"], "resolution": 2048},
    },
    {
        "name": "socket_add", "group": "rigging", "mutates": True,
        "description": "Add a named attachment point for the engine: an empty called SOCKET_<name> parented to the mesh (or to a "
                       "bone), which Unreal's FBX import turns into a static-mesh socket and other engines keep as a child node. "
                       "Use it for where a weapon, muzzle flash, light, handle or held item attaches. Place it at the attachment "
                       "pivot, not at the part's centre.",
        "args": {
            "object": S(None, "Mesh (or armature) the socket belongs to."),
            "name": S(None, "Socket name, e.g. Muzzle, Grip, Light, Weapon_R."),
            "at": S("top", "Where on the bounding box: center, top, bottom, front, back, left or right (ignored with location or bone).", enum=["center", "top", "bottom", "front", "back", "left", "right"]),
            "location": V3("World position; overrides at.", None),
            "offset": V3("Added to the position, metres.", [0, 0, 0]),
            "rotation_deg": V3("Orientation of the socket (its X axis is forward in Unreal).", [0, 0, 0]),
            "bone": S(None, "Bone to attach to on a skinned mesh or armature; the socket starts at the bone's tail."),
        },
        "required": ["object", "name"],
        "returns": "{socket, parent, location, note}",
        "example": {"object": "SM_Rifle", "name": "Muzzle", "at": "front"},
    },
    {
        "name": "asset_card", "group": "file", "mutates": False,
        "description": "Write the short readme a finished asset ships with (Markdown, beside the .blend or in the output folder): "
                       "size, triangles per mesh, materials, textures with their format and video memory, LODs, collision, "
                       "sockets, pivot, units for the engine, the rig, texel density, and the open items delivery_check still "
                       "finds. Returns the text too.",
        "args": {
            "objects": NAMES,
            "name": S(None, "Asset name for the title. Default: its collection or biggest object."),
            "purpose": S(None, "One line on what it is and where it is used."),
            "target": S("game", "Destination, as in delivery_check.", enum=["render", "game", "marketplace", "web"]),
            "engine": S(None, "unreal, unity, godot or gltf.", enum=["unreal", "unity", "godot", "gltf"]),
            "category": CATEGORY,
            "budget": I(None, "Triangle budget from the brief, shown next to the actual count.", minimum=1),
            "notes": S(None, "Known limitations or anything the next artist should know."),
            "filepath": S(None, "Where to write the .md. Default: <name>_README.md beside the .blend."),
        },
        "required": [],
        "returns": "{filepath, title, triangles, materials, texture_memory_mb, lods, collision, sockets, open_items, text}",
        "example": {"objects": ["SM_Crate"], "purpose": "Climbable cover crate, 100 cm, one socket on top.", "engine": "unreal"},
    },
]


def _tool(tools, name):
    return next(t for t in tools if t["name"] == name)


def patch(tools):
    t = _tool(tools, "finalize_asset")
    t["description"] += (" It also runs the 0.13.0 craft checks that catch what real objects never do: a unit mix-up "
                         "(scale_check), a model that would tip over (stability_check) and single-sided walls "
                         "(thickness_check). craft_review gives the full graded review.")
    t = _tool(tools, "critique")
    t["description"] += " For the full graded review with real-world sizes, wall thickness, balance and presentation, use craft_review."
