"""0.12.0 tool definitions (photos as references). Imported by schema_v7.py."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schema_v7 import S, N, I, B, V3  # noqa: E402,F401

NAMES = {"$ref": "names", "description": "Objects that make up the model. Defaults to every visible mesh."}
PX_BOX = {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4,
          "description": "Where the subject is, [x0, y0, x1, y1] in image pixels from the top-left. The cut-out stays inside it."}
OUTLINE = {"type": "array", "items": {"type": "array"},
           "description": "The subject traced as a polygon, [[x, y], ...] in image pixels from the top-left (or a list of polygons "
                          "for a subject in pieces). Overrides the automatic cut-out. 12-40 points is plenty; an empty list removes it."}
PHOTO = {"type": "string", "description": "Photo name (from photo_load). May be left out when only one photo is loaded."}

TOOLS = [
    {
        "name": "photo_load", "group": "reference", "mutates": True,
        "description": "Load an ordinary photograph as a reference: any angle, perspective, a busy or uneven background. It "
                       "becomes a camera object holding the picture (look through it to see the photo behind the model). The "
                       "subject is cut out automatically (transparency, a plain background, or colour segmentation inside "
                       "subject_px) and a preview shows the cut. Use reference_load instead only for drawings or photos taken "
                       "straight from the front, side or top. Next: block out the model at its real size, then photo_match_camera.",
        "args": {
            "filepath": {"type": "string", "description": "Path to the photo."},
            "name": {"type": "string", "description": "Name for the photo. Default Photo_<file name>."},
            "subject_px": PX_BOX,
            "outline_px": OUTLINE,
            "lens": {"type": "number", "minimum": 8, "maximum": 600,
                     "description": "Focal length in mm (35 mm equivalent) when known: phones about 26, product shots 70-150. "
                                    "Default: solved by photo_match_camera."},
        },
        "required": ["filepath"],
        "returns": "{photo, image_size, subject:{method, extractable, bbox_px, aspect, coverage}, preview, solved, next, warning}",
        "example": {"filepath": "C:/refs/kettle.jpg", "subject_px": [120, 80, 980, 900]},
    },
    {
        "name": "photo_outline", "group": "reference", "mutates": True,
        "description": "Correct a photo's subject cut-out, and mark parts in it. subject_px limits the cut to a box; outline_px "
                       "replaces it with a traced polygon. parts names regions of the photo by what they are ({\"spout\": [[x, y], ...], "
                       "\"handle\": [...]}): photo_compare then scores each part against the objects named after it, and says how "
                       "far to move or scale it. Returns a preview with the cut and the parts coloured in.",
        "args": {
            "photo": PHOTO,
            "subject_px": PX_BOX,
            "outline_px": OUTLINE,
            "parts": {"type": "object", "additionalProperties": {"type": "array"},
                      "description": "Part name -> polygon [[x, y], ...] in image pixels. Name parts as the model's objects are named "
                                     "(a part matches every object whose name contains it). An empty polygon removes the part."},
        },
        "required": [],
        "returns": "{photo, changed, subject, parts:[{part, area_px, inside_subject}], preview}",
        "example": {"photo": "Photo_kettle", "parts": {"spout": [[610, 300], [700, 260], [720, 290], [640, 360]]}},
    },
    {
        "name": "photo_match_camera", "group": "reference", "mutates": True,
        "description": "Find where the camera stood when the photo was taken: yaw, pitch, roll, distance, lens and framing, by "
                       "fitting the model's outline to the subject's outline (and to landmarks, when given). Needs a rough model "
                       "at the real size first; the better the block-out, the better the camera, so solve again after big "
                       "changes. Puts the photo's camera there and reports the pose in words. Outlines of near-symmetric objects "
                       "match from opposite sides: check the result with photo_compare's ghost image, and pass view_hint, yaw or "
                       "landmarks when it picked the wrong side.",
        "args": {
            "photo": PHOTO,
            "objects": NAMES,
            "view_hint": {"type": "string", "enum": ["front", "front_right", "right", "back_right", "back", "back_left", "left", "front_left"],
                          "description": "Roughly where the camera was, named like the views (right = camera on the +X side; the model's front faces -Y)."},
            "yaw": {"type": "number", "description": "Known camera yaw in degrees (0 = in front at -Y, 90 = on the +X side); searched +-12."},
            "pitch": {"type": "number", "description": "Known camera height angle in degrees (0 = level, 90 = straight down); searched +-6."},
            "lens": {"type": "number", "minimum": 8, "maximum": 600, "description": "Known focal length in mm; held fixed."},
            "landmarks": {"type": "array", "items": {"type": "object"},
                          "description": "Points you are sure of: [{\"world\": [x, y, z], \"px\": [x, y]}, ...] or {\"object\": name, \"px\": [x, y]} "
                                         "(the object's centre). Four or more pin the camera even when the outline is ambiguous."},
            "allow_below_floor": B(False, "Allow a camera lower than the model's lowest point (a photo taken from under a table, a hanging object)."),
            "use_silhouette": B(True, "Fit the outline. false = landmarks only (needs 4 or more)."),
            "landmark_weight": N(1.0, "How much landmarks count against the outline.", minimum=0, maximum=100),
            "part_weight": N(0.5, "How much parts marked with photo_outline count against the outline. Marked parts (a spout, a "
                                  "handle, a door) settle which side the photo was taken from.", minimum=0, maximum=10),
            "part_objects": {"type": "object", "additionalProperties": {"type": "array"},
                             "description": "Part name -> object names, when the objects are not named after the parts."},
            "starts": I(8, "Different starting angles refined.", minimum=1, maximum=20),
            "iterations": I(140, "Refinement steps per start.", minimum=10, maximum=1000),
        },
        "required": [],
        "returns": "{photo, pose:{yaw, pitch, roll, distance, lens, shift, target, fit_iou}, description, fit_iou, parts_used, ambiguous, landmark_error_px, warning, note}",
        "example": {"photo": "Photo_kettle", "view_hint": "front_right"},
    },
    {
        "name": "photo_compare", "group": "reference", "mutates": False,
        "description": "Compare the model with a photo through its solved camera: outline overlap (IoU), the largest "
                       "mismatches with the object responsible, where they are in the world, how many meters are too much or "
                       "missing, and the pixel box to look at in the photo; per-part placement and scale for parts marked with "
                       "photo_outline. Writes the photo with the difference tinted on it, and a ghost image (the clay model "
                       "laid over the photo) that shows wrong proportions, positions and angles inside the outline at a glance. "
                       "silhouette_compare given a photo name does the same.",
        "args": {
            "photo": PHOTO,
            "objects": NAMES,
            "resolution": I(512, "Long side of the comparison in pixels.", minimum=64, maximum=2048),
            "max_regions": I(6, "Mismatch regions to report.", minimum=0, maximum=30),
            "threshold": N(0.92, "IoU at which the photo counts as matched.", minimum=0, maximum=1),
            "ghost": B(True, "Also write the clay model over the photo."),
            "part_objects": {"type": "object", "additionalProperties": {"type": "array"},
                             "description": "Part name -> object names, when the objects are not named after the parts."},
            "label": {"type": "string", "description": "Note stored with this iteration in the log."},
            "log": B(True, "Record this call in the iteration log (compare_history)."),
            "filepath": {"type": "string", "description": "Overlay PNG path."},
        },
        "required": [],
        "returns": "{photo, iou, iteration, reached_threshold, flattened, done, regions:[{kind, area_fraction, photo_px, object, world, thickness_m, size_m, fix}], parts:[{part, objects, iou, move_m, move_length_m, scale, fix}], overlay, ghost, note, warning}",
        "example": {"photo": "Photo_kettle"},
    },
    {
        "name": "photo_fit", "group": "reference", "mutates": True,
        "description": "Fit the block-out to a photo automatically: moves and resizes each part (along X, Y and Z, keeping its shape) "
                       "and refines the photo's camera, until the model's outline and its marked parts match the photo, while the "
                       "overall size stays at the real size recorded with subject_facts. Use it once the parts exist and the camera "
                       "is solved, before shaping details; then look at photo_compare's ghost and reshape what sizes and places "
                       "cannot fix. Parts centred on the middle plane x = 0 stay centred.",
        "args": {
            "photo": PHOTO,
            "objects": NAMES,
            "lock": {"$ref": "names", "description": "Objects to leave where they are (already measured, or exact)."},
            "sweeps": I(3, "Passes over all parts.", minimum=1, maximum=10),
            "iterations": I(60, "Refinement steps per part and pass.", minimum=10, maximum=400),
            "max_scale_change": N(1.8, "Largest factor a part may grow or shrink by along an axis.", minimum=1.05, maximum=4),
            "max_move": N(0.25, "Largest move of a part, as a share of the model's size.", minimum=0.01, maximum=1),
            "size_weight": N(1.0, "How firmly the overall size is held to the real size.", minimum=0, maximum=20),
            "refine_camera": B(True, "Refine the camera between passes."),
            "resolution": I(192, "Long side of the comparison in pixels.", minimum=64, maximum=512),
        },
        "required": [],
        "returns": "{photo, applied, iou_before, iou_after, changes:[{object, scale, move_m}], camera, overall_size_held_to, size_source, note, warning}",
        "example": {"photo": "Photo_kettle"},
    },
    {
        "name": "photo_point", "group": "reference", "mutates": False,
        "description": "Turn picture pixels into world points and world points into pixels. For a solved photo, a pixel becomes "
                       "a ray from the camera that lands on the model's surface (onto=model), the ground, the symmetry plane "
                       "x=0, or any plane: use it to place a part where the photo shows it (\"the handle starts at pixel 412, 230\"). "
                       "For an orthographic reference it gives the two world coordinates that view measures.",
        "args": {
            "photo": {"type": "string", "description": "A photo (photo_load) or an orthographic reference (reference_load)."},
            "px": {"type": "array", "items": {"$ref": "vec2"}, "description": "Pixels [x, y] from the top-left."},
            "world": {"type": "array", "items": {"$ref": "vec3"}, "description": "World points to project into the picture."},
            "onto": S("model", "Where a photo pixel's ray lands.", enum=["model", "ground", "symmetry", "plane"]),
            "height": N(0.0, "onto=ground: height of the ground plane."),
            "plane": {"type": "object", "description": "onto=plane: {\"point\": [x, y, z], \"normal\": [x, y, z]}."},
            "objects": NAMES,
        },
        "required": ["photo"],
        "returns": "{photo, points:[{px, world, object, unknown_axis, in_frame, note}]}",
        "example": {"photo": "Photo_kettle", "px": [[412, 230]], "onto": "symmetry"},
    },
    {
        "name": "line_compare", "group": "reference", "mutates": False,
        "description": "Compare the lines inside the outline between a picture and the model: creases, panel seams, steps, part "
                       "boundaries, window and door edges. Lines are found in the picture and in a normals render of the model "
                       "from the same view; the result lists picture lines the model lacks (with the object and world point to "
                       "add them on) and model edges the picture does not show (a hard edge where the real surface is smooth, a "
                       "seam in the wrong place). Works with a solved photo or an orthographic reference. Picture lines also come "
                       "from colour changes, reflections and shadows, so look before cutting.",
        "args": {
            "reference": {"type": "string", "description": "A solved photo or an orthographic reference."},
            "objects": NAMES,
            "resolution": I(512, "Long side in pixels.", minimum=128, maximum=2048),
            "tolerance": N(0.012, "How far apart two lines may be and still match, as a share of the picture's long side.", minimum=0.002, maximum=0.1),
            "percentile": N(88.0, "Only picture edges stronger than this percentile inside the subject count as lines.", minimum=50, maximum=99.5),
            "max_regions": I(8, "Missing lines to list.", minimum=1, maximum=40),
            "filepath": {"type": "string", "description": "Overlay PNG path."},
        },
        "required": ["reference"],
        "returns": "{reference, recall, precision, picture_lines_px, model_lines_px, tolerance_px, missing:[{picture_px, length_m, runs, object, world, fix}], extra:[...], overlay, note}",
        "example": {"reference": "Photo_kettle"},
    },
]


def _tool(tools, name):
    return next(t for t in tools if t["name"] == name)


def patch(tools):
    for name in ("reference_load", "reference_calibrate"):
        t = _tool(tools, name)
        t["args"]["outline_px"] = dict(OUTLINE)
    t = _tool(tools, "reference_load")
    t["description"] += (" For a photograph taken from an angle (a three-quarter view, perspective, a busy background) use "
                         "photo_load instead. A busy background is cut out by colour inside subject_px; trace it with "
                         "outline_px when that fails.")
    t = _tool(tools, "silhouette_compare")
    t["args"]["reference"]["description"] = "Reference name, or a photo name (compares through the photo's solved camera, as photo_compare)."
    t = _tool(tools, "texture_project")
    t["args"]["reference"]["description"] = ("A loaded reference, or a photo with a solved camera (photo_match_camera): its colours are "
                                             "projected through the camera that took it, onto the surfaces the photo sees.")
    t = _tool(tools, "reference_list")
    t["returns"] = t["returns"].replace("{references", "{references, photos:[{photo, filepath, image_size, camera_solved, pose, parts}]", 1) \
        if "{references" in t["returns"] else t["returns"]
