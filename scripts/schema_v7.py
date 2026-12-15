"""Adds or replaces the 0.7.0 tool definitions in schema/tools.json (run once after editing; idempotent)."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "schema", "tools.json")

S = lambda d, desc, **k: dict({"type": "string", "default": d, "description": desc}, **k)  # noqa: E731
N = lambda d, desc, **k: dict({"type": "number", "description": desc}, **({"default": d} if d is not None else {}), **k)  # noqa: E731
I = lambda d, desc, **k: dict({"type": "integer", "default": d, "description": desc}, **k)  # noqa: E731
B = lambda d, desc: {"type": "boolean", "default": d, "description": desc}  # noqa: E731
V3 = lambda desc, d=None: dict({"$ref": "vec3", "description": desc}, **({"default": d} if d is not None else {}))  # noqa: E731
V2 = lambda desc, d=None: dict({"$ref": "vec2", "description": desc}, **({"default": d} if d is not None else {}))  # noqa: E731

LOOKS = ["wood", "car_paint", "painted_metal", "chrome", "brushed_metal", "worn_metal", "brass", "rubber", "plastic", "bakelite",
         "glass", "clear_glass", "ceramic", "fabric", "leather", "skin", "paper", "stone", "emissive"]
SIDES = ["front", "back", "left", "right", "top", "bottom"]


def look(d, desc="Finished material look (as in material_preset)."):
    return S(d, desc, enum=LOOKS)


MOUNT = {
    "on": {"type": "string", "description": "Object to mount the part on. The part is placed on that object's real surface, facing out, with no gap. Leave out to place it freely at location."},
    "side": S("front", "Which side of the on object: front is -Y, back +Y, left -X, right +X, top +Z.", enum=SIDES),
    "at": V2("Where on that side, as (u, v) from 0 to 1 across that side's bounding box: u left to right as you face that side, v bottom to top (on top: front to back). [0.5, 0.5] is the middle.", [0.5, 0.5]),
    "location": V3("Free placement when on is not given: the part's base point.", [0, 0, 0]),
    "embed": N(0.0005, "How far the part sinks into the surface, in meters, so no gap shows.", minimum=0),
    "parent": B(True, "Parent the part to the on object so they move together."),
}

TOOLS = [
    {
        "name": "create_housing", "group": "kits", "mutates": True,
        "description": "Make the body of a device or appliance (radio, speaker, console, toaster, phone, box) as a finished rounded shell in one call, instead of a cube: real rounded corners and softened edges, an optional metal trim band round the front, and optional rubber feet, with finished materials. Then mount parts on it with create_grille, create_knob, create_handle and surface_panel (on=<body>). Sits on location (bottom centre) at ground level.",
        "args": {
            "name": S("Housing", "Name of the body object; parts get suffixes (_Trim, _Feet)."),
            "size": V3("Width (X), depth (Y), height (Z) of the shell in meters, without feet."),
            "location": V3("Bottom centre of the housing (feet included).", [0, 0, 0]),
            "corner_radius": N(None, "Radius of the vertical corners in meters. Default: 12% of the smaller of width and depth.", minimum=0),
            "edge_radius": N(None, "Radius of the top and bottom edges in meters. Default: 8% of the smallest dimension.", minimum=0),
            "taper": N(0.0, "Narrow the top by this fraction (0.05 is a slight lean-in).", minimum=0, maximum=0.4),
            "segments": I(4, "Segments per rounded edge.", minimum=1, maximum=12),
            "preset": look("painted_metal", "Look of the shell."),
            "color": V3("Shell colour as seen on screen (sRGB 0-1)."),
            "trim": B(False, "Add a thin metal band round the front face."),
            "trim_preset": look("chrome", "Look of the trim band."),
            "feet": B(True, "Add four small rubber feet under the corners."),
            "foot_height": N(0.008, "Feet height in meters.", minimum=0),
            "foot_radius": N(None, "Feet radius in meters. Default: 6% of the smaller of width and depth.", minimum=0),
            "collection": B(True, "Put the parts in a collection named after the housing."),
        },
        "required": ["size"],
        "returns": "{objects, body, dimensions, lowest_z, front_y, top_z, note}",
        "example": {"name": "Radio", "size": [0.30, 0.12, 0.17], "corner_radius": 0.03, "preset": "painted_metal", "color": [0.36, 0.62, 0.6], "trim": True},
    },
    {
        "name": "create_grille", "group": "kits", "mutates": True,
        "description": "Make a speaker grille, vent or guard as a finished part mounted on a surface: a rounded frame, slats or bars or a perforated plate, and a dark backing so the openings read. Use for radios, speakers, heaters, fans, computer cases, car grilles. Give on=<object>, side and at to put it on that object's surface.",
        "args": dict({
            "name": S("Grille", "Object name."),
            "size": V2("Width and height of the grille in meters."),
            "style": S("slats_horizontal", "slats_horizontal or slats_vertical: flat rounded slats. bars: round rods. holes: a perforated plate.",
                       enum=["slats_horizontal", "slats_vertical", "bars", "holes"]),
            "count": I(9, "Number of slats or bars, or holes across for the perforated plate.", minimum=2, maximum=200),
            "fill": N(0.55, "How much of each pitch is solid (slat thickness or plate between holes).", minimum=0.1, maximum=0.9),
            "slat_angle_deg": N(0.0, "Tilt of each slat, like louvres."),
            "depth": N(0.008, "How far the grille stands out of the surface, in meters.", exclusiveMinimum=0),
            "frame_width": N(None, "Frame width in meters; 0 for no frame. Default: 7% of the smaller side.", minimum=0),
            "corner_ratio": N(0.15, "Frame corner radius as a fraction of the smaller side.", minimum=0, maximum=0.5),
            "frame_preset": look("chrome", "Look of the frame."),
            "frame_color": V3("Frame colour (sRGB)."),
            "slat_preset": look("bakelite", "Look of the slats, bars or plate."),
            "slat_color": V3("Slat colour (sRGB)."),
            "backing_color": V3("Colour behind the openings.", [0.13, 0.13, 0.13]),
        }, **MOUNT),
        "required": ["size"],
        "returns": "{object, style, count, dimensions, placement, center}",
        "example": {"name": "Grille", "on": "Radio", "side": "front", "at": [0.33, 0.5], "size": [0.14, 0.11], "style": "slats_horizontal", "count": 8},
    },
    {
        "name": "create_knob", "group": "kits", "mutates": True,
        "description": "Make a control as a finished part mounted on a surface: knob (skirt, knurled body, domed cap, pointer), dial (bezel ring, face with tick marks, needle, glass), button or toggle switch. Use for radios, amplifiers, ovens, dashboards, machines, cabinet knobs. Give on=<object>, side and at to put it on that object's surface.",
        "args": dict({
            "name": S("Knob", "Object name."),
            "style": S("knob", "knob, dial, button or toggle.", enum=["knob", "dial", "button", "toggle"]),
            "radius": N(None, "Radius in meters (a dial's face radius).", exclusiveMinimum=0),
            "height": N(None, "How far it stands out, in meters. Default: 0.9 x radius for a knob, 0.25 x radius for a dial."),
            "flutes": I(24, "Knurling grooves round a knob; 0 for smooth.", minimum=0, maximum=96),
            "ticks": I(21, "Tick marks on a dial.", minimum=0, maximum=100),
            "needle_deg": N(-30.0, "Dial needle angle, 0 straight up."),
            "segments": I(40, "Round segments.", minimum=8, maximum=128),
            "preset": look("bakelite", "Look of the knob or the dial's bezel."),
            "color": V3("Main colour (sRGB)."),
            "accent_preset": look("chrome", "Look of the pointer, ticks or toggle base."),
            "accent_color": V3("Accent colour (sRGB)."),
            "face_color": V3("Dial face colour (sRGB)."),
            "glass": B(False, "Cover a dial with a clear glass dome (shows best in Cycles)."),
        }, **MOUNT),
        "required": ["radius"],
        "returns": "{object, style, dimensions, placement, center}",
        "example": {"name": "TuningDial", "on": "Radio", "side": "front", "at": [0.72, 0.6], "style": "dial", "radius": 0.035, "preset": "chrome"},
    },
    {
        "name": "create_handle", "group": "kits", "mutates": True,
        "description": "Make a carry handle, bail or pull as a finished part on top of (or on any side of) an object: arc (a curved bail), bar (a U-shaped pull with rounded bends) or strap (a flat leather band), with mounting blocks at both ends. Use for radios, cases, bags, drawers, doors, buckets, lanterns.",
        "args": dict({
            "name": S("Handle", "Object name."),
            "style": S("arc", "arc, bar or strap.", enum=["arc", "bar", "strap"]),
            "span": N(None, "Distance between the two ends, in meters.", exclusiveMinimum=0),
            "height": N(None, "How high the handle rises above the surface, in meters.", exclusiveMinimum=0),
            "radius": N(0.006, "Thickness (radius) of the grip in meters.", exclusiveMinimum=0),
            "mounts": B(True, "Add a rounded mounting block at each end."),
            "preset": look("chrome", "Look of the grip."),
            "color": V3("Grip colour (sRGB)."),
            "mount_preset": look("chrome", "Look of the mounting blocks."),
            "mount_color": V3("Mount colour (sRGB)."),
        }, **dict(MOUNT, side=S("top", "Which side of the on object (top by default).", enum=SIDES))),
        "required": ["span", "height"],
        "returns": "{object, style, dimensions, placement}",
        "example": {"name": "Handle", "on": "Radio", "side": "top", "span": 0.2, "height": 0.05, "radius": 0.006, "style": "arc"},
    },
    {
        "name": "surface_panel", "group": "kits", "mutates": True,
        "description": "Lay a thin panel onto the real surface of an object, following its curves: windows and windscreens on a car body, a screen or label on a device, a glass face, a badge, a painted stripe or a decal-like patch. Give a rounded rectangle (size, corner_radius) or any outline. It sits offset mm above the surface so it never z-fights.",
        "args": {
            "name": S("Panel", "Object name."),
            "on": {"type": "string", "description": "Object to lay the panel on."},
            "side": S("front", "Which side of the on object.", enum=SIDES),
            "at": V2("Centre of the panel as (u, v) on that side, 0 to 1 (see create_grille).", [0.5, 0.5]),
            "size": V2("Width and height of the panel in meters (ignored when outline is given).", [0.1, 0.1]),
            "corner_radius": N(0.005, "Corner radius in meters.", minimum=0),
            "outline": {"type": "array", "items": {"$ref": "vec2"}, "description": "Optional outline as [x, y] points in meters around the at point, counter-clockwise, x to the right and y up as you face that side."},
            "normal": S("side", "side: project straight along the side's direction (best for windows). surface: tilt to the surface at the centre.", enum=["side", "surface"]),
            "offset": N(0.0015, "Height above the surface in meters.", minimum=0),
            "thickness": N(0.0, "Give the panel a thickness in meters (0 = a single sheet).", minimum=0),
            "resolution": I(28, "Grid cells across; more follows curves more closely.", minimum=4, maximum=200),
            "preset": S("glass", "Material look, or flat for a plain colour.", enum=LOOKS + ["flat"]),
            "color": V3("Colour (sRGB)."),
            "roughness": N(0.4, "Roughness for preset=flat.", minimum=0, maximum=1),
            "emission": N(0.0, "Glow strength for preset=flat (screens, lamps).", minimum=0),
            "parent": B(True, "Parent the panel to the object."),
        },
        "required": ["on"],
        "returns": "{object, faces, dimensions, normal, note}",
        "example": {"name": "Screen", "on": "Console", "side": "front", "at": [0.5, 0.6], "size": [0.12, 0.07], "preset": "flat", "color": [0.1, 0.4, 0.5], "emission": 2},
    },
    {
        "name": "snap_to_surface", "group": "kits", "mutates": True,
        "description": "Move an object until it touches another object's surface (or the ground) with no gap, optionally sinking it in a little. Fixes the commonest assembly mistake: parts floating next to what they belong to. With no target it sits the object on z = 0. The direction defaults to straight at the target's centre.",
        "args": {
            "object": {"type": "string", "description": "Object to move."},
            "target": {"type": "string", "description": "Object to touch. Leave out to sit on the ground (z = 0)."},
            "direction": V3("Direction to move in (world). Default: toward the target's centre, or down to the ground."),
            "embed": N(0.0, "Sink this far into the target, in meters, so the joint has no visible seam.", minimum=0),
            "with_children": B(True, "Measure the object together with its children."),
        },
        "required": ["object"],
        "returns": "{object, moved, distance, onto, note}",
        "example": {"object": "Head", "target": "Body", "direction": [0, 0, -1], "embed": 0.01},
    },
    {
        "name": "create_container", "group": "kits", "mutates": True,
        "description": "Make a barrel or a wooden crate as a finished prop in one call. barrel: bulging staves with real grooves between them and a little variation, recessed board lids, raised metal hoops with rivets. crate: planks with gaps, corner posts and diagonal braces. Materials included (wood with grain, worn metal).",
        "args": {
            "name": S("Barrel", "Name of the main object."),
            "kind": S("barrel", "barrel or crate.", enum=["barrel", "crate"]),
            "height": N(None, "Height in meters.", exclusiveMinimum=0),
            "radius": N(None, "Barrel radius at the ends, or half the crate's width, in meters.", exclusiveMinimum=0),
            "depth": N(None, "Crate depth in meters (default: same as width).", exclusiveMinimum=0),
            "location": V3("Bottom centre.", [0, 0, 0]),
            "bulge": N(1.12, "Barrel belly radius as a multiple of the end radius.", minimum=1.0, maximum=1.4),
            "staves": I(18, "Number of barrel staves.", minimum=6, maximum=60),
            "stave_gap_deg": N(0.5, "Groove between staves, in degrees.", minimum=0, maximum=4),
            "hoops": I(4, "Number of metal hoops.", minimum=0, maximum=10),
            "planks": I(4, "Crate planks per side.", minimum=2, maximum=12),
            "board": N(None, "Crate board thickness in meters.", exclusiveMinimum=0),
            "color": V3("Wood colour (sRGB)."),
            "metal_preset": look("worn_metal", "Look of the hoops."),
            "metal_color": V3("Hoop colour (sRGB)."),
            "seed": I(1, "Variation seed.", minimum=0),
            "collection": B(True, "Put the parts in a collection."),
        },
        "required": ["height", "radius"],
        "returns": "{objects, kind, dimensions, lowest_z, note}",
        "example": {"name": "Barrel", "kind": "barrel", "height": 0.9, "radius": 0.28, "hoops": 4},
    },
    {
        "name": "create_furniture", "group": "kits", "mutates": True,
        "description": "Make a piece of furniture as finished parts in one call: bookcase (sides, back, shelves with front lips, plinth, crown moulding, optionally filled with varied books), cupboard (panelled doors with knobs), drawers (a chest with panelled drawer fronts and knobs) or table (top, tapered legs, aprons). Every board is its own object, bevelled, with wood grain running along its length. Crown profiles: stepped, cove, ogee.",
        "args": {
            "name": S("Bookcase", "Name prefix of the parts."),
            "kind": S("bookcase", "bookcase, cupboard, drawers or table.", enum=["bookcase", "cupboard", "drawers", "table"]),
            "size": V3("Width (X), depth (Y), height (Z) in meters, crown included."),
            "location": V3("Bottom centre.", [0, 0, 0]),
            "board": N(0.019, "Board thickness in meters.", exclusiveMinimum=0),
            "shelves": I(4, "Shelves between bottom and top (a bookcase with 5 shelves counting the bottom has shelves=4).", minimum=0, maximum=20),
            "plinth_height": N(0.08, "Height of the plinth (base) in meters; 0 for none.", minimum=0),
            "crown": S("cove", "Crown moulding profile at the top.", enum=["none", "stepped", "cove", "ogee"]),
            "crown_height": N(0.08, "Crown moulding height in meters.", minimum=0),
            "crown_depth": N(None, "How far the crown overhangs, in meters. Default: 0.9 x its height.", minimum=0),
            "fill": S("books", "Bookcase contents: books or none.", enum=["books", "none"]),
            "fill_density": N(0.85, "How full the shelves are, 0 to 1.", minimum=0, maximum=1),
            "doors": I(2, "Cupboard doors.", minimum=1, maximum=6),
            "drawers": I(4, "Number of drawers.", minimum=1, maximum=12),
            "leg_size": N(None, "Table leg thickness in meters.", exclusiveMinimum=0),
            "color": V3("Wood colour (sRGB). Warm brown by default."),
            "handle_preset": look("brass", "Look of knobs."),
            "seed": I(3, "Variation seed for books.", minimum=0),
            "collection": B(True, "Put the parts in a collection."),
        },
        "required": ["size"],
        "returns": "{objects, kind, dimensions, lowest_z, collection, note}",
        "example": {"name": "Bookcase", "kind": "bookcase", "size": [0.9, 0.3, 2.0], "shelves": 4, "crown": "cove", "fill": "books"},
    },
]


def main(extra=(), patches=()):
    with open(PATH, "r", encoding="utf-8") as fh:
        d = json.load(fh)
    names = {t["name"] for t in TOOLS + list(extra)}
    tools = [t for t in d["tools"] if t["name"] not in names]
    # new tools go just before guide, so the escape hatch stays last
    gi = next(i for i, t in enumerate(tools) if t["name"] == "asset_check")
    tools[gi:gi] = TOOLS + list(extra)
    # guide topics follow the add-on's GUIDES
    import ast
    src = open(os.path.join(ROOT, "addon", "modelforge", "tools_quality.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    keys = next([k.value for k in n.value.keys] for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "GUIDES")
    for n in tree.body:     # topics added later with GUIDES.update({...})
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and getattr(n.value.func, "attr", "") == "update" \
                and getattr(n.value.func.value, "id", "") == "GUIDES" and n.value.args and isinstance(n.value.args[0], ast.Dict):
            keys += [k.value for k in n.value.args[0].keys if k.value not in keys]
    g = next(t for t in tools if t["name"] == "guide")
    g["args"]["topic"]["enum"] = keys
    g["description"] = ("How to do good work with these tools, written for any AI model: step-by-step workflows and per-subject recipes with "
                        "the exact tool calls and proportions, and the flaws reviewers mark down. Read 'start' first in a new session, then "
                        "'kits' and the recipe for your subject (hard_surface_prop, vehicle, character, creature, furniture, container).")
    fa = next(t for t in tools if t["name"] == "finalize_asset")
    fa["args"]["audits"] = {"type": "boolean", "default": True,
                            "description": "Also run bevel_audit, material_audit, detail_hierarchy, part_read_check and (with a camera) render_audit. "
                                           "High-severity findings and a subject that fills too little of the frame block finished; "
                                           "medium ones come back as quality_issues."}
    if "quality_issues" not in fa["returns"]:
        fa["returns"] = fa["returns"].replace(", blocked_because}", ", quality_issues:[{audit, severity, problem, fix}], blocked_because}")
    for patch in patches:            # later modules that change tools defined elsewhere
        patch(tools)
    d["tools"] = tools
    with open(PATH, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(d, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    print("tools:", len(tools))


if __name__ == "__main__":
    import importlib.util
    extra, patches = [], []
    for mod in ("schema_v7_more", "schema_v8", "schema_v9_nature", "schema_v9_trees", "schema_v9_built", "schema_v9_wear", "schema_v9_audit", "schema_v12_ref", "schema_v13_craft",
                "schema_real", "schema_v14_bodies", "schema_v15_texturing", "schema_v16_motion", "schema_v17_mastery"):
        p = os.path.join(os.path.dirname(__file__), mod + ".py")
        if os.path.isfile(p):
            spec = importlib.util.spec_from_file_location(mod, p)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            extra += getattr(m, "TOOLS", [])
            if hasattr(m, "patch"):
                patches.append(m.patch)
    main(extra, patches)
