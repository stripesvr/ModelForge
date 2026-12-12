"""0.9.0 tool definitions (built). Imported by schema_v7.py."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schema_v7 import S, N, I, B, V3  # noqa: E402,F401

TOOLS = [
    {
        "name": "create_building", "group": "generate", "mutates": True,
        "description": "Make a building that reads as architecture, built from a facade grammar in one call: a plinth band, a ground floor taller than the rest (doors, and for shops large display windows under an awning and sign band), upper floors split into bays with real recessed windows (reveals 0.13 to 0.2 m deep, glass set at the back, frames and mullions, sills that stick out), floor bands, a cornice, and a parapet with a cap on flat roofs (with AC boxes, stair housing and a water tank on towers). Gable or hip roofs have an overhang and fascia. Window units vary with the seed and variation: shutters open or closed, AC units, balconies on apartments and towers, and some lit or dark windows. Corners keep piers so windows never reach them. Returns separate meshes (walls, trim, roof, details) in a collection named after the building. Sits on the ground at location (bottom centre of the footprint).",
        "args": {
            "name": S("Building", "Name of the building; the parts get suffixes (_Trim, _Roof, _Details) and the collection takes this name."),
            "style": S("apartment", "house: two floors with a gable roof and a centre door. apartment: five floors of brick with a flat parapet roof, balconies and rooftop clutter. shop: two floors with a display front, awning and sign band. tower: fourteen floors of plaster with a water tank on the roof. warehouse: one tall storey of concrete with a roller door and a strip of high windows.",
                       enum=["house", "apartment", "shop", "tower", "warehouse"]),
            "floors": {"type": "integer", "minimum": 1, "maximum": 40, "description": "Number of storeys, the ground floor included. Default by style: house 2, apartment 5, shop 2, tower 14, warehouse 1."},
            "width": {"type": "number", "minimum": 3, "maximum": 200, "description": "Front width in metres (X). Default by style: house 9, apartment 14, shop 10, tower 18, warehouse 24."},
            "depth": {"type": "number", "minimum": 3, "maximum": 200, "description": "Depth in metres (Y). Default by style: house 8, apartment 12, shop 9, tower 18, warehouse 30."},
            "floor_height": {"type": "number", "minimum": 2.4, "maximum": 8, "description": "Height of an upper floor in metres. Default 3.2 (warehouse 6). The ground floor is 1.25 times this."},
            "roof": {"type": "string", "enum": ["flat", "gable", "hip"], "description": "Roof form. Default by style: house gable, the others flat with a parapet."},
            "seed": I(0, "Seed for window variation, roof overhang and clutter. Same seed, same building.", minimum=0),
            "variation": N(0.3, "Share of window units altered (shutters, AC units, balconies, lit or dark glass). 0 gives a plain repeat; 1 alters them all.", minimum=0, maximum=1),
            "location": V3("Bottom centre of the footprint on the ground.", [0, 0, 0]),
            "material": B(True, "Give the parts finished materials: brick or render or concrete walls, trim, glass, frames, roof."),
            "wall_color": V3("Wall colour as seen on screen (sRGB 0-1). Default by style: brick red-brown, render cream or grey, concrete grey."),
        },
        "required": [],
        "returns": "{object, objects, collection, style, floors, roof, dimensions, height, windows, altered_windows, faces, triangles, note}",
        "example": {"name": "Flats", "style": "apartment", "seed": 3, "location": [0, 0, 0]},
    },
    {
        "name": "create_cable", "group": "generate", "mutates": True,
        "description": "Make a cable, rope or chain of lights hanging between two points in one call: a true catenary through both ends (given the length, or the sag you want), swept as a round tube with tapered clamps and a slight sway. Give start and end points, or the names of two objects to hang between (their top centre is used). kind rope twists three strands; chain_lights adds emissive bulbs along the curve. count makes parallel runs spaced sideways, each with its own sag (0.9 to 1.1 times). Returns the real sag and length so you can check them.",
        "args": {
            "name": S("Cable", "Name of the cable; parallel runs are named _01, _02 ... in a collection with this name."),
            "start": V3("One end, as a world point (metres)."),
            "end": V3("The other end, as a world point (metres)."),
            "start_object": {"type": "string", "description": "Hang from this object's top centre instead of the start point."},
            "end_object": {"type": "string", "description": "Hang to this object's top centre instead of the end point."},
            "length": N(None, "Cable length in metres. Default: 1.03 times the distance between the ends. Must be longer than that distance.", exclusiveMinimum=0),
            "sag": N(None, "Sag in metres: how far the cable dips below the straight line between the ends. If given, it overrides length.", exclusiveMinimum=0),
            "radius": N(0.01, "Radius of the cable in metres.", minimum=0.001, maximum=0.2),
            "count": I(1, "Number of parallel cables, spaced sideways by spacing.", minimum=1, maximum=60),
            "spacing": N(0.25, "Distance between parallel cables in metres.", minimum=0.01),
            "segments": I(48, "Samples along each cable.", minimum=4, maximum=400),
            "kind": S("cable", "cable: plain round cable. rope: three twisted strands. chain_lights: thin wire with small emissive bulbs along it.", enum=["cable", "rope", "chain_lights"]),
            "seed": I(0, "Seed for the sag variation and sway. Same seed, same cables.", minimum=0),
            "material": B(True, "Give the cables materials (black cable, hemp rope, emissive bulbs)."),
        },
        "required": [],
        "returns": "{object, objects, collection, kind, span, length, sag, lengths, sags, dimensions, faces, triangles, start, end}",
        "example": {"name": "String_Lights", "start_object": "Pole_L", "end_object": "Pole_R", "sag": 1.2, "kind": "chain_lights", "count": 1},
    },
]
