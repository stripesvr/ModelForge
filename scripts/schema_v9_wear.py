"""0.9.0 tool definitions (wear). Imported by schema_v7.py."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schema_v7 import S, N, I, B, V3  # noqa: E402,F401

NAMES = {"$ref": "names", "description": "Objects to wear. Defaults to the selected meshes, or every visible mesh if none are selected."}
COLOUR = {"type": "array", "items": {"type": "number", "minimum": 0, "maximum": 1}, "minItems": 3, "maxItems": 4,
          "description": "sRGB colour, 0 to 1 per channel (the project convention, as in material_preset)."}

TOOLS = [
    {
        "name": "apply_wear", "group": "craft", "mutates": True,
        "description": "Make a clean model look used and real by putting wear where it naturally happens. Masks come from the geometry: convex edges and corners (edge), cavities (cavity), upward-facing surfaces (up) and low ground (low), written as colour attributes mf_edge, mf_cavity, mf_up, mf_low. Each material then gets a labelled MF Wear node frame: paint lifts on edges (to bare metal under painted-metal names or presets), dirt collects in creases and near the bottom, dust sits on upward faces, rust grows in cavities and streaks down metal materials, scratches are thin lines that polish the surface. All wear is broken up by noise into patches, never an even outline. A second call replaces the wear; an amount of 0 removes that layer. Shared materials are copied per object first. Masks come from the base mesh; coarse objects (large faces) need subdivide_for_masks or a bevel first.",
        "args": {
            "objects": NAMES,
            "edge_wear": N(0.4, "Paint or polish loss on protruding edges and corners, 0 to 1.", minimum=0, maximum=1),
            "dirt": N(0.3, "Grime in creases and near the ground, 0 to 1.", minimum=0, maximum=1),
            "dust": N(0.0, "Dust on upward-facing surfaces, 0 to 1.", minimum=0, maximum=1),
            "rust": N(0.0, "Rust in cavities and on lower edges of metal materials (ignored on non-metal materials), 0 to 1.", minimum=0, maximum=1),
            "scratches": N(0.0, "Thin scuff lines that polish the surface, 0 to 1.", minimum=0, maximum=1),
            "seed": I(0, "Pattern seed for the noise breakup.", minimum=0),
            "edge_color": dict(COLOUR, description="Colour where the edges wear. Default: a lighter, desaturated version of the base colour; bare metal under painted-metal names."),
            "dirt_color": dict(COLOUR, description="Colour of the dirt. Default warm dark brown-grey, sRGB [0.27, 0.24, 0.20]."),
            "subdivide_for_masks": S("auto", "auto: when the the 75th-percentile edge is over 3% of the object's size, add edge cuts (surface unchanged) until it is about 1%, so wear runs along every edge. always: do it regardless. never: keep the base vertices (masks smear across big faces).", enum=["auto", "always", "never"]),
        },
        "required": [],
        "returns": "{objects:[{object, vertices, vertices_before, subdivided, coarse, edge_ratio, masks, materials_changed, mask_means, materials:[{material, changed, layers, reveal_metal, rust_on, skipped}]}], layers, subdivide_for_masks, seed, note}",
        "example": {"objects": ["Crate"], "edge_wear": 0.5, "dirt": 0.35, "dust": 0.2, "rust": 0.0, "scratches": 0.2, "seed": 3},
    },
]
