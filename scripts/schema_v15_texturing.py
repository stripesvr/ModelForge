"""0.15.0 tool definitions (texturing: materials, blood, wounds, weapons, budgets and review). Imported by schema_v7.py."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schema_v7 import S, N, I, B, V3  # noqa: E402,F401

NAMES = {"$ref": "names", "description": "Objects to include. Defaults to every visible mesh."}
ISSUES = "issues:[{severity, problem, objects, fix, why}], score, passed"
POINTS = {"type": "array", "items": {"$ref": "vec3"},
          "description": "World positions on or near the surface (they are snapped to it)."}
TEX_SIZE = {"type": "integer", "enum": [512, 1024, 2048], "default": 2048,
            "description": "Size of the PBR set made when the object has none (UVs are made too). An existing set keeps its size."}
PAINTED = "{object, texels, surface_fraction, area_cm2, texture_size, texel_mm, maps:{channel: image}, made_uvs, made_pbr_set"
CAMERA = {"type": "string", "enum": ["first_person", "third_person", "top_down", "hero", "background"], "default": "third_person",
          "description": "The camera the asset is seen through: sets the texel density it needs (first person 1024 px/m, "
                         "third person 512, top down 256, hero close-ups 2048, background 128)."}
ENGINE = {"type": "string", "enum": ["generic", "unreal", "unity", "godot", "gltf"], "default": "generic",
          "description": "Target engine: its import settings, sampler limit and normal-map convention."}
PLATFORM = {"type": "string", "enum": ["pc", "console", "mobile"], "default": "pc",
            "description": "pc and console use BC formats; mobile ASTC, at most 2048 px and 6 textures per material."}

TOOLS = [
    {
        "name": "blood_paint", "group": "texture", "mutates": True,
        "description": "Paint blood into an object's PBR set as texture artists build it: one of three states (wet: "
                       "bright to dark red #910000-#770000, glossy, roughness 0.05-0.15, raised with a meniscus; tacky: "
                       "dark red-brown, semi-gloss; dry: brown to near-black, matte, cracked, with a darker tide mark "
                       "where solids collect), on a surface that takes it its own way (skin holds a film, cloth soaks "
                       "it darker with a soft wicking edge and a lighter halo, polished metal beads it glossy, stone and "
                       "ground absorb it with a fuzzy edge and throw secondary droplets). Patterns follow a cause: "
                       "drop (4-6 mm), drip (runs downhill over the surface and beads at the end), pool (lobed, dark "
                       "rim), spatter (ellipses whose length is 1/sin of the impact angle, tails pointing the way they "
                       "travelled, fine mist near the source), spray (arterial pulses along an arc), smear and wipe "
                       "(streaks along the motion; a wipe leaves a thin film with a clean band), trail (drops spaced "
                       "along a path). Writes colour, roughness, metallic 0 and height together; makes UVs and a PBR "
                       "set if the object has none.",
        "args": {
            "object": {"type": "string", "description": "Mesh object. Defaults to the active object."},
            "points": POINTS,
            "pattern": S("drop", "drop: one drop per point. drip: runs from each point down the surface. pool: centred on the first "
                                 "point. spatter: the first point is where it struck (direction: the way it flew). spray, smear, wipe, "
                                 "trail: the points are a path along the motion.",
                         enum=["drop", "drip", "pool", "spatter", "spray", "smear", "wipe", "trail"]),
            "state": S("wet", "wet: fresh, glossy. tacky: tens of minutes, dark red-brown. dry: hours, brown-black, cracked.",
                       enum=["wet", "tacky", "dry"]),
            "surface": S("auto", "How the surface takes blood. auto reads the object and material names (metallic 1 counts as metal).",
                         enum=["auto", "skin", "cloth", "metal", "glass", "stone", "ground", "wood", "hard"]),
            "size": N(None, "In meters: drop radius (drop, trail, spray; default 2.5 mm), drip width (3 mm), pool radius (0.12), "
                            "spatter field radius (0.25), smear or wipe width (0.04 / 0.03)."),
            "direction": V3("spatter and spray: the direction the blood travelled. Default: spatter spreads all round."),
            "length": N(0.08, "drip: how far it runs down, in meters (it stops where the surface levels out)."),
            "count": I(40, "spatter: number of drops (mist is added separately).", minimum=1, maximum=400),
            "spacing": N(None, "trail: distance between drops. Default: 0.7 m on the ground (stride length), else the path / 12."),
            "amount": N(1.0, "Opacity of the blood, 0-1.", minimum=0, maximum=1),
            "seed": I(1, "Random seed: the same seed paints the same marks."),
            "texture_size": TEX_SIZE,
        },
        "required": ["points"],
        "returns": PAINTED + ", pattern, state, surface, drops, size, roughness, runs, source, spacing, read_it, warning}",
        "example": {"object": "Blade", "points": [[0.02, 0, 0.35]], "pattern": "drip", "state": "tacky", "length": 0.12},
    },
    {
        "name": "wound_paint", "group": "texture", "mutates": True,
        "description": "Paint a wound, bruise, burn or scar into an object's PBR set with the anatomy that makes it read. "
                       "Cuts are holes through named layers: a pale epidermis edge (0.05-1.5 mm, does not bleed), "
                       "pink-red dermis, yellow lobulated fat, a white glistening fascia, dark red striated muscle, "
                       "ivory bone; the colour at each texel is the layer at that depth, so the wall shows the bands, "
                       "with a raised red rim, a wet glossy floor, blood pooled at the lowest point and, once the "
                       "dermis is reached, a run of blood down the skin. Shapes follow the weapon: cut (tapered both "
                       "ends, deepest where the blade entered), stab (a slit with a bruise at the hilt line), chop "
                       "(wide, crushed and bruised edges, into bone), tear (ragged, with skin bridges), bite (two arcs "
                       "of punctures), graze (parallel scratches, epidermis gone). bruise follows the clinical colour "
                       "sequence by age (red, blue-violet, purple, green, yellow, fading), diffuse with no sharp line. "
                       "burn by degree (1 red and dry, 2 glossy blisters, 3 blotchy red and white, 4 black char with "
                       "cracks and soot). scar by age (clot, inflammation, granulation, remodelling, mature): no pores "
                       "inside (the height is smoothed), lower roughness, a pale centre and a red rim while new.",
        "args": {
            "object": {"type": "string", "description": "Mesh object. Defaults to the active object."},
            "points": dict(POINTS, description="The wound's path on the surface, from where the blade entered to where it left "
                                               "(one point: a short wound across it, or the centre of a bite, bruise or burn)."),
            "kind": S("cut", "What made it.", enum=["cut", "stab", "chop", "tear", "bite", "graze", "bruise", "burn", "scar"]),
            "width": N(None, "Width in meters (cut 5 mm, stab 4, chop 12, tear 9, graze 30, scar 5; bite, bruise, burn: diameter 45, 60, 50 mm)."),
            "depth": N(None, "Depth in meters (cut 6 mm, stab 40, chop 40, tear 8, bite 4, graze 0.6). scar: a depression; negative "
                             "for a raised ridge."),
            "length": N(None, "With one point: the wound's length (stab default 20 mm)."),
            "direction": V3("With one point: the direction the wound runs (stab, cut) or the jaw axis (bite). Default: across the slope."),
            "age_days": N(None, "bruise (default 1), scar (default 400: mature) and blood colour; a fresh cut is 0."),
            "burn_degree": I(2, "burn: 1 superficial, 2 blisters, 3 deep dermal, 4 full thickness (char).", minimum=1, maximum=4),
            "bleed": B(True, "Cuts that reach the dermis pool blood at their lowest point and send a run down the skin."),
            "fat_mm": N(8.0, "Thickness of the fat layer under the skin, 1-50 mm by body.", minimum=0),
            "muscle_mm": N(25.0, "Muscle thickness before bone.", minimum=0),
            "amount": N(1.0, "Strength of a bruise or bite bruise, 0-1.", minimum=0, maximum=1),
            "seed": I(1, "Random seed."),
            "texture_size": TEX_SIZE,
        },
        "required": ["points"],
        "returns": PAINTED + ", kind, layers_reached, depth, width, length, blood_run_m, age_days, colour_stage, stage, burn_degree, look}",
        "example": {"object": "Arm", "points": [[0.21, -0.05, 1.22], [0.25, -0.06, 1.13]], "kind": "cut", "depth": 0.008},
    },
    {
        "name": "grime_paint", "group": "texture", "mutates": True,
        "description": "Paint dirt and use where they really collect, into colour, roughness, metallic and height "
                       "together, broken up at two scales so it is never uniform. where=auto places each kind by its "
                       "cause: dust on surfaces that face up and in corners, mud low down and in crevices (dries light "
                       "grey-brown, matte, cracked where thick; wet=true for dark glossy mud), grime in creases (browner "
                       "than a shadow), rust in crevices and low areas running down with water (three zones: a thin "
                       "orange stain, rust, dark crust; rust is metallic 0, roughness 0.7-0.9), wetness lower down "
                       "(darker, roughness 0.2). Kinds that need a source take points: carbon (black, greasy fouling at "
                       "the muzzle, gas block, ejection port), soot (dry, matte), heat_tint (steel's tempering bands "
                       "from the hot spot out: grey, light blue, blue, purple, brown, straw), sweat (beads 0.3-3 mm with "
                       "a thin oily film), oil (dark, glossy), hand_wear (polished 0.1-0.2 smoother and darkened by skin "
                       "oil, uneven like a real hand; on a finish such as bluing or paint the high points wear to bright "
                       "steel).",
        "args": {
            "object": {"type": "string", "description": "Mesh object. Defaults to the active object."},
            "kind": S("grime", "What to paint.", enum=["dust", "mud", "grime", "rust", "wet", "carbon", "soot", "heat_tint", "sweat", "oil", "hand_wear"]),
            "where": S("auto", "auto: where this kind collects (points are used when given). points: around points within radius. all: everywhere.",
                       enum=["auto", "points", "all"]),
            "points": POINTS,
            "radius": N(None, "Reach around each point in meters. Default: 15% of the object's size (at least 2 cm)."),
            "amount": N(0.6, "How much, 0-1.", minimum=0, maximum=1),
            "wet": B(False, "mud: wet (dark, glossy) instead of dry (light, matte, cracked)."),
            "seed": I(1, "Random seed."),
            "texture_size": TEX_SIZE,
        },
        "required": [],
        "returns": PAINTED + ", kind, where, radius, bands, beads, zones, bare_metal_texels}",
        "example": {"object": "Rifle_Receiver", "kind": "carbon", "points": [[0.42, 0, 0.03]], "radius": 0.04},
    },
    {
        "name": "texture_budget", "group": "analysis", "mutates": False,
        "description": "Count texture memory on paper the way a technical artist does at the start, not in a profiler "
                       "at the end: every map's compressed format by what it is (colour BC1 or BC7, normal BC5, single "
                       "grey channels BC4, packed masks BC1, HDR emission BC6H; ASTC on mobile), MB = width x height x "
                       "bytes per pixel x 1.33 for mips, the total against a budget with the maps to halve first, the "
                       "import settings per map for the engine (sRGB flag, compression, green channel), wrong colour "
                       "spaces, non-power-of-two and oversize maps (source 4096 at most, cooked 2048), grey maps that "
                       "should be packed into ORM, materials over the sampler limit (Unreal about 13 usable, mobile 6), "
                       "texel density against the camera, parts that differ from their neighbours by more than 20%, "
                       "and the padding each size needs.",
        "args": {
            "objects": NAMES, "engine": ENGINE, "platform": PLATFORM, "camera": CAMERA,
            "budget_mb": N(None, "Memory budget for these textures in MB. Omit to report only."),
        },
        "required": [],
        "returns": "{engine, platform, camera, maps:[{image, size, map, format, mb, mb_uncompressed, padding_px, objects, import:{srgb, mips, streaming, compression}}], total_mb, uncompressed_mb, budget_mb, samplers:{material: n}, texel_density_px_per_m, target_px_per_m, formula, %s}" % ISSUES,
        "example": {"engine": "unreal", "camera": "first_person", "budget_mb": 64},
    },
    {
        "name": "texture_review", "group": "analysis", "mutates": False,
        "description": "Review the texturing in the five passes studios run, in their fixed order, and fill the score "
                       "sheet (identity, value, scale, story, technical, delivery, each 1-5). 1 technical: colour "
                       "spaces, normal maps that are really tangent-space and follow the green convention (checked "
                       "against the height map), UV padding and overlap. 2 material: material_audit's measured values, "
                       "roughness that varies by at least 0.15, metallic maps that are 0 or 1, AO painted into the "
                       "albedo. 3 scale: texel density for the camera and detail present at the macro (over 10 cm), "
                       "meso (1-10 cm) and micro (1-10 mm) scales. 4 story: wear and dirt exist and follow the form "
                       "(edges and crevices) instead of an even noise. 5 delivery: memory, formats, packing and sampler "
                       "limits (texture_budget). Returns the pass to fix first: the earliest that fails.",
        "args": {
            "objects": NAMES, "camera": CAMERA, "engine": ENGINE, "platform": PLATFORM,
            "budget_mb": N(None, "Memory budget in MB, judged in the delivery pass."),
        },
        "required": [],
        "returns": "{score_sheet:{identity, value, scale, story, technical, delivery}, total, passes:{pass: {score, issues}}, fix_first, texture_mb, texel_density_px_per_m, target_px_per_m, detail_scales:{object: {macro, meso, micro}}, story, maps, measured, rule, %s}" % ISSUES,
        "example": {"camera": "third_person", "engine": "unity"},
    },
    {
        "name": "weapon_check", "group": "analysis", "mutates": False,
        "description": "Hold a weapon to reality the way a reviewer who knows weapons does (the scale error in two "
                       "seconds, the texture error in ten): overall length against published dimensions (Glock 17 204 "
                       "mm, M1911A1 219, MP5 555-700, AKM 869, SCAR-L 889, AR-15 991, Mosin 1232; swords, daggers, "
                       "axes, spears 2-3 m, round shields 42-94 cm with 5-12 mm boards), grips sized to a hand, "
                       "Picatinny rails at 21.2 mm, bare metal at metallic 1 and polymer, wood, paint and rust at 0, "
                       "finishes separated by roughness instead of one grey, wear that exists, small dim emissive "
                       "sights, no real manufacturer names, roll marks 2-5 mm tall, no mirrored UVs on sights, and "
                       "texel density for the view (first person 1200-1700 px/m).",
        "args": {
            "objects": dict(NAMES, description="Objects that make up the weapon. Defaults to every visible mesh."),
            "kind": S("auto", "Which weapon. auto reads the names.",
                      enum=["auto", "pistol", "smg", "rifle", "bolt_action", "shotgun", "sword", "katana", "dagger", "axe", "spear", "shield"]),
            "view": S("first_person", "first_person: held in front of the camera (1200-1700 px/m). third_person: carried by a character (512-1024).",
                      enum=["first_person", "third_person"]),
        },
        "required": [],
        "returns": "{kind, length_m, real_length_m, reference, grips, rails, board_mm, roughness_spread, materials:[{material, roughness, metallic, varied, area_share}], texel_density_px_per_m, target_px_per_m, %s}" % ISSUES,
        "example": {"objects": ["Pistol_Slide", "Pistol_Frame", "Pistol_Barrel"], "kind": "pistol"},
    },
]

NEW_LOOKS = ["blued_steel", "parkerized", "anodized", "polymer", "blade_steel", "blood", "dried_blood"]


def _tool(tools, name):
    return next(t for t in tools if t["name"] == name)


def patch(tools):
    mp = _tool(tools, "material_preset")
    en = mp["args"]["preset"]["enum"]
    for k in NEW_LOOKS:
        if k not in en:
            en.append(k)
    mp["args"]["preset"]["description"] = (
        "The look. glass is dark tinted and glossy (car and building windows); clear_glass is see-through. Weapon finishes: "
        "blued_steel (blue-black semi-gloss oxide, wears to bright steel), parkerized (matte charcoal phosphate), anodized "
        "(even matte black aluminium), polymer (matte stippled moulding), blade_steel (polished steel with grind lines along "
        "the blade). blood (wet: glossy, opaque, #8D0000) and dried_blood (brown-black, matte) for blood meshes.")
    ma = _tool(tools, "material_audit")
    ma["description"] += (" Also: skin at IOR 1.4 (F0 0.028, not the 1.5 default) with a subsurface radius of millimetres, "
                          "named metals against their measured colour (iron, steel, aluminium, copper, brass, gold, chrome, "
                          "nickel), rust and blood as non-metals, blood that is red and opaque, cornea and sclera values, "
                          "and the handbook's roughness ranges (wet blood 0.05-0.15, silk 0.15-0.45, wool 0.8-0.98...).")
    g = _tool(tools, "guide")["args"]["topic"]
    for t in ("texturing_craft", "blood_and_gore", "weapons"):
        if t not in g["enum"]:
            g["enum"].append(t)
