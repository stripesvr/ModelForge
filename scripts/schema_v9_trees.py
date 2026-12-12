"""0.9.0 tool definitions (trees). Imported by schema_v7.py."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schema_v7 import S, N, I, B, V3  # noqa: E402,F401

TOOLS = [
    {
        "name": "create_tree",
        "group": "generate",
        "mutates": True,
        "description": "Grow a tree or bush that looks grown, not assembled: a curved trunk with root flare and taper, branches that leave the trunk at species-specific heights and angles (whorls for pine and spruce, spiral spacing elsewhere), pipe-model radii so children are thinner than their parent, gravity and curvature so tips bend, and a crown shape (round oak, narrow birch, conical pine and spruce, dome bush). Leaves are clumps of cards at twig ends. Species: oak, birch, pine, spruce, palm (ringed trunk with arching fronds), bush, dead (bare, broken branches). Makes two objects in a collection named after the tree: <name>_Trunk (all branches as one mesh) and <name>_Leaves (one mesh). Same seed, same tree.",
        "args": {
            "name": S("Tree", "Base name of the objects and collection."),
            "species": S("oak", "Tree type.", enum=["oak", "birch", "pine", "spruce", "palm", "bush", "dead"]),
            "height": N(None, "Height in metres. Default by species: oak 9, birch 12, pine 16, spruce 14, palm 8, bush 1.6, dead 7.", exclusiveMinimum=0),
            "seed": I(0, "Random seed. Same arguments give the same tree.", minimum=0),
            "leaves": S("full", "full: dense clumps. sparse: about 40% of the clumps. none: bare (dead is always bare).", enum=["full", "sparse", "none"]),
            "lod": S("medium", "Detail: ring sides, segments per branch and leaf cards. low is about half the triangles of medium, high about one and a half times.", enum=["low", "medium", "high"]),
            "location": V3("Where the base of the trunk sits (it stands on the ground at z = 0 plus this).", [0, 0, 0]),
            "material": B(True, "Give the bark and leaves Principled materials (bark noise, leaf colour variation per card)."),
            "bark_color": {"type": "array", "items": {"type": "number", "minimum": 0, "maximum": 1}, "minItems": 3, "maxItems": 4,
                           "description": "Bark colour as sRGB 0 to 1. Default by species."},
            "leaf_color": {"type": "array", "items": {"type": "number", "minimum": 0, "maximum": 1}, "minItems": 3, "maxItems": 4,
                           "description": "Leaf colour as sRGB 0 to 1 (variation is made around it). Default green by species."},
        },
        "required": [],
        "returns": "{objects:[trunk, leaves], collection, dimensions:[x,y,z], triangles, branch_count, leaf_count, species, height, seed, lod, leaves, location}",
        "example": {"name": "Oak", "species": "oak", "height": 9, "seed": 4, "leaves": "full", "lod": "medium"},
    },
]
