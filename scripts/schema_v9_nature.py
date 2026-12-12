"""0.9.0 tool definitions (nature). Imported by schema_v7.py."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schema_v7 import S, N, I, B, V3  # noqa: E402,F401

TOOLS = [
    {
        "name": "create_rock", "group": "generate", "mutates": True,
        "description": "Make a boulder, stone, or cliff chunk in one call: an irregular lumpy mass with flat cut faces (1 to 3 plane cuts, more for chunks), small corner chips, and fine detail at two or three scales, with a stone material whose colour and roughness vary. It is set on the ground on its flattest face, lowest point at z=0, longest side equal to size. Use count>1 for a set of different rocks in a row (in a collection).",
        "args": {
            "name": S("Rock", "Object name (the collection name when count > 1)."),
            "size": N(1.0, "Longest side in metres.", minimum=0.01, maximum=100),
            "count": I(1, "How many different rocks to make, in a row spaced 1.6 sizes apart, each with its own seed offset. Above 1 they go in a collection.", minimum=1, maximum=30),
            "seed": I(0, "Random seed. Same arguments give the same rock.", minimum=0),
            "shape": S("boulder", "boulder: round-ish block. flat: slab with top and bottom faces (1 : 0.8 : 0.45). tall: column-like (0.7 : 0.7 : 1.3). chunk: a broken block with more and deeper cuts.",
                       enum=["boulder", "flat", "tall", "chunk"]),
            "roughness": N(0.5, "Strength of the surface noise: 0 is a smooth lump, 1 is very lumpy.", minimum=0, maximum=1),
            "cuts": {"type": "integer", "minimum": 0, "maximum": 6,
                     "description": "Number of main planar cuts (flat faces). Default by shape: boulder 3, flat 2, tall 2, chunk 4. Small corner chips are always added."},
            "detail": I(4, "Icosphere subdivisions, 2 to 5. 4 is about 5000 triangles per rock.", minimum=2, maximum=5),
            "location": V3("Centre of the rock on the ground (x, y) and the ground level z.", [0, 0, 0]),
            "material": B(True, "Give it a stone material."),
            "base_color": {"type": "array", "items": {"type": "number", "minimum": 0, "maximum": 1},
                           "minItems": 3, "maxItems": 3, "default": [0.42, 0.40, 0.37],
                           "description": "Base colour of the stone, sRGB 0 to 1. The colour is varied about +-12% over the surface."},
        },
        "required": [],
        "returns": "{object or objects, collection, dimensions, lowest_z, shape, seed, faces, triangles, location, material}",
        "example": {"name": "Boulder", "size": 1.2, "shape": "boulder", "roughness": 0.55, "seed": 4},
    },
    {
        "name": "create_terrain", "group": "generate", "mutates": True,
        "description": "Make a landscape tile in one call: a grid mesh of noise terrain in the style chosen (hills, mountains with sharp crests, a plateau with a terraced top, or dunes), eroded by talus (steep faces shed material into scree aprons) and a drainage pass (valleys that connect), with a grass / rock / snow material that follows slope and height. The lowest point is at z=0 and the highest at height. Optional water_level adds a flat water plane. Use for ground, hills, mountain backdrops, desert dunes.",
        "args": {
            "name": S("Terrain", "Object name. The water plane is named <name>_Water."),
            "size": N(100.0, "Tile width and depth in metres.", minimum=5, maximum=2000),
            "height": N(18.0, "Maximum relief in metres (from the lowest to the highest point).", minimum=0.1, maximum=1000),
            "resolution": I(200, "Grid cells per side. 200 gives about 80k triangles; higher is slower and heavier.", minimum=16, maximum=600),
            "seed": I(0, "Random seed. Same arguments give the same terrain.", minimum=0),
            "style": S("hills", "hills: rolling. mountains: sharp ridges and deep valleys, snow high up. plateau: flat top with a steep edge. dunes: directional sine ridges.",
                       enum=["hills", "mountains", "plateau", "dunes"]),
            "erosion": I(40, "Thermal (talus) iterations. 0 turns off all erosion. The drainage pass runs with any value above 0.", minimum=0, maximum=300),
            "talus_deg": N(33.0, "Steepest slope the loose material keeps, in degrees; steeper faces shed material.", minimum=5, maximum=80),
            "water_level": {"type": "number", "minimum": 0,
                            "description": "Add a flat water plane at this many metres above the lowest point. Leave out for no water."},
            "location": V3("Centre of the tile on the ground (x, y) and ground level z.", [0, 0, 0]),
            "material": B(True, "Give it a grass, rock and snow material."),
        },
        "required": [],
        "returns": "{object, dimensions, lowest_z, relief, style, seed, vertices, triangles, location, water}",
        "example": {"name": "Peaks", "size": 120, "height": 30, "style": "mountains", "seed": 7},
    },
]
