"""0.9.0 tool definitions (audit): the checks a senior artist makes before signing a model off. Imported by schema_v7.py."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schema_v7 import S, N, I, B, V3  # noqa: E402,F401

NAMES = {"$ref": "names", "description": "Objects to include. Defaults to every visible mesh."}
ISSUES = "issues:[{severity, problem, objects, fix, why}], score 0-100, passed"

TOOLS = [
    {
        "name": "topology_report", "group": "analysis", "mutates": False,
        "description": "Judge a mesh's edge flow for what it is for, the way a topology reviewer does: share of quads, triangles and n-gons, poles (vertices with 3, 5, or 6+ edges) and how many sit on curved areas where they pinch under subdivision, warped n-gons, long thin quads, abrupt changes of face size, open and non-manifold edges, and the triangles it renders with. purpose=auto treats a mesh with a Subdivision modifier as a subdivision cage.",
        "args": {
            "objects": NAMES,
            "purpose": S("auto", "What the mesh is for: subdivision (smooth cage), animation (deforms), game (triangle budget), print (closed solid), render.",
                         enum=["auto", "subdivision", "animation", "game", "print", "render"]),
            "budget": {"type": "integer", "minimum": 1, "description": "purpose=game: the triangle budget."},
            "curve_radius": N(1.0, "A vertex counts as on a curve when the surface there bends with a radius smaller than this share of the object's size.", exclusiveMinimum=0, maximum=100),
            "max_report": I(5, "Locations listed per problem.", minimum=1, maximum=50),
        },
        "required": [],
        "returns": "{objects:[{object, purpose, faces, quads, triangles, ngons, quad_share, poles:{3,5,6_plus}, poles_on_curves, stretched_quad_share, density_jump_share, warped_ngons, non_manifold_edges, open_edges, render_triangles}], %s}" % ISSUES,
        "example": {"objects": ["Body"], "purpose": "subdivision"},
    },
    {
        "name": "material_audit", "group": "analysis", "mutates": True,
        "description": "Check materials against measured real-world values (the PBR rules texture artists work to): non-metal colours between sRGB 30 and 240 (nothing real is blacker than charcoal or whiter than snow), metals bright (180-255) because their colour is their reflectance, metallic 0 or 1 and never a uniform half, roughness not left at the default 0.5, not one flat value, and in the usual range for the material its name suggests (chrome, rubber, wood, fabric, skin ...), fully saturated colours, metal-named materials that are not metallic. Image textures and colour ramps are sampled. fix=safe repairs what can be repaired without changing the look: clamps colours into range, snaps half-metals, and replaces constant roughness by a gentle noise around a sensible value.",
        "args": {
            "objects": NAMES,
            "fix": S("none", "none: report only. safe: repair the plain-value problems.", enum=["none", "safe"]),
            "strict": B(False, "Use the strict dark limit (sRGB 50) instead of the tolerant one (30)."),
        },
        "required": [],
        "returns": "{materials:[{material, objects, base_color_srgb | base_color_range, metallic, roughness, issues}], fixed, %s}" % ISSUES,
        "example": {"fix": "safe"},
    },
    {
        "name": "bevel_audit", "group": "analysis", "mutates": False,
        "description": "Check edge treatment: razor-sharp corners on hard-surface parts (nothing real has a perfectly sharp edge), bevels too small to catch light or so big the object reads as a toy (about 0.2-1.5% of the longest side is right for a real object), bevels eating a thin part, one-segment bevels without hardened or weighted normals, unapplied scale under a bevel, subdivision without creases or support loops that melts corners, and bevel sizes that vary a lot across one assembly.",
        "args": {
            "objects": NAMES,
            "kind": S("auto", "hard_surface or organic; auto decides from the mesh (flat panels and sharp corners = hard surface).",
                      enum=["auto", "hard_surface", "organic"]),
        },
        "required": [],
        "returns": "{objects:[{object, kind, size, sharp_edge_share, bevel_modifiers:[{name, width, share_of_size, segments, harden_normals}], subdivision}], %s}" % ISSUES,
        "example": {"objects": ["Housing", "Knob"]},
    },
    {
        "name": "render_audit", "group": "analysis", "mutates": True,
        "description": "Judge the final picture the way a portfolio reviewer does, with the model's exact outline from the camera as a mask: subject cut off by the frame, too small or cramped in the frame, highlights blown to white, shadows crushed to black, under- or over-exposure (with the exposure change in stops), the subject blending into the background at its edges, and lighting that is flat (no shape) or harsh (bright-to-dark ratio; 2:1 to 8:1 is the usual range). Leave image empty to render a small picture through the scene camera, or pass the path of a picture rendered from that camera.",
        "args": {
            "objects": NAMES,
            "image": {"type": "string", "description": "A picture rendered from the scene camera (render_final). Default: render one now."},
            "camera": {"type": "string", "description": "Camera the picture was rendered from. Default: the scene camera."},
            "max_size": I(480, "Longest side the picture is analysed at.", minimum=64, maximum=2048),
        },
        "required": [],
        "returns": "{image, rendered, size, subject_fill:[x,y], subject_area, touches_frame, subject_median, background_mean, clipped_share, crushed_share, light_ratio, edge_contrast, %s}" % ISSUES,
        "example": {"objects": ["Toaster"]},
    },
    {
        "name": "detail_hierarchy", "group": "analysis", "mutates": False,
        "description": "Sort the parts of a model into big, medium and small forms (35% of the overall size and up, 10-35%, under 10%) and check the hierarchy artists design to: only primary shapes (still a blockout), no medium forms between big and small, every part the same size, and details covering the main surfaces with no calm areas left. A single object is split into its separate pieces.",
        "args": {"objects": NAMES},
        "required": [],
        "returns": "{assembly_size, counts:{big, medium, small}, tiers:{big|medium|small:[{part, size}]}, detail_coverage, %s}" % ISSUES,
        "example": {"objects": ["Radio_Body", "Radio_Knob", "Radio_Grille"]},
    },
    {
        "name": "proportion_check", "group": "analysis", "mutates": False,
        "description": "Measure a figure's proportions: height in heads (realistic 7-8, heroic 8-9, stylized 4-6.5, chibi 2-3.5), and with two eye objects where the eyes sit on the head (about halfway between the top of the skull and the chin) and how far apart they are (about one eye width). The head is the object named head, or found as the part above the narrowest slice (the neck) near the top.",
        "args": {
            "objects": NAMES,
            "style": S("realistic", "The intended proportions.", enum=["realistic", "heroic", "stylized", "chibi"]),
            "head": {"type": "string", "description": "The head object, if separate."},
            "eyes": {"type": "array", "items": {"type": "string"}, "description": "The two eye objects. Default: objects named eye."},
        },
        "required": [],
        "returns": "{height, head_height, heads_tall, expected_heads, head_measured_by, eye_line_from_top, eye_gap_in_eye_widths, %s}" % ISSUES,
        "example": {"style": "stylized"},
    },
    {
        "name": "part_read_check", "group": "analysis", "mutates": False,
        "description": "Check that each part reads as what it is, the flaws reviewers name part by part: parts hidden from every side (wheels buried in the body), exhaust stacks and chimneys that are plain poles with no cap, flare or bend, levers, handles and knobs that are plain blocks, joints and hinges thinner than the parts they join, wheels too small for the body, stray thin sticks and untreated flat slabs. Uses each part's name (lever, handle, knob, dial, hinge, joint, wheel, tyre, stack, exhaust, chimney ...), its own axes and seven views. Name parts for what they are so the check knows what to expect.",
        "args": {"objects": NAMES},
        "required": [],
        "returns": "{assembly_size, parts:[{part, kinds, extents, box_share, visible_share}], %s}" % ISSUES,
        "example": {"objects": ["Toaster_Body", "Toaster_Lever", "Toaster_Knob"]},
    },
]
