"""Real-world sizes, wall thicknesses, edge radii and hardware, for the 0.13.0 craft checks.

Every range is deliberately wide (retail and code sources disagree by 5-10%): a check flags only what falls outside it,
never what differs from a midpoint. Metres throughout. Sources: building codes (IRC 2018 stairs and guards), ISO 4762 /
4014 / 4032 hardware tables, injection-moulding and sheet-metal design guides (Protolabs and others), furniture and
anthropometry references (NASA anthropometry, CCOHS hand tools), physicallybased.info for material values. The numbers
were checked against the sources in December 2026; values marked approximate in the guide are rules of thumb.
"""
import re

# keyword(s): (sorted extents (largest, middle, smallest) as (lo, hi) ranges or None, height (Z) range or None)
# Orientation-free: the sorted extents of the bounding box are compared, so a model built along X or Y reads the same.
SIZES = [
    (("coffee table",), [(0.6, 1.4), (0.4, 0.9), (0.35, 0.52)], (0.35, 0.52)),
    (("side table", "end table"), [(0.4, 0.75), (0.35, 0.7), (0.3, 0.7)], (0.4, 0.75)),
    (("dining table", "kitchen table", "table"), [(0.8, 2.6), (0.6, 1.2), (0.7, 0.8)], (0.7, 0.8)),
    (("desk",), [(1.0, 1.9), (0.5, 0.85), (0.7, 0.8)], (0.7, 0.8)),
    (("armchair", "lounge chair"), [(0.75, 1.05), (0.65, 1.0), (0.6, 0.95)], (0.7, 1.05)),
    (("bar stool",), [(0.7, 1.1), (0.3, 0.5), (0.3, 0.5)], (0.6, 1.1)),
    (("stool",), [(0.4, 0.85), (0.28, 0.5), (0.28, 0.5)], (0.4, 0.85)),
    (("chair",), [(0.78, 1.05), (0.42, 0.65), (0.38, 0.62)], (0.78, 1.05)),
    (("bench",), [(1.0, 2.2), (0.4, 1.0), (0.3, 0.75)], None),
    (("sofa", "couch"), [(1.4, 2.6), (0.8, 1.05), (0.7, 1.0)], (0.7, 1.0)),
    (("bed",), [(1.9, 2.35), (0.85, 2.1), (0.35, 1.3)], (0.35, 1.3)),
    (("nightstand", "bedside table"), [(0.4, 0.7), (0.35, 0.65), (0.3, 0.5)], (0.4, 0.7)),
    (("wardrobe",), [(1.8, 2.5), (0.8, 2.5), (0.5, 0.7)], (1.8, 2.5)),
    (("bookshelf", "bookcase"), [(0.8, 2.4), (0.6, 1.2), (0.22, 0.42)], None),
    (("kitchen counter", "countertop"), [(0.6, 5.0), (0.55, 0.7), (0.55, 0.7)], (0.85, 0.95)),
    (("fridge", "refrigerator"), [(1.4, 2.0), (0.55, 0.95), (0.55, 0.8)], (1.4, 2.0)),
    (("washing machine", "dishwasher"), [(0.8, 0.9), (0.58, 0.65), (0.5, 0.65)], (0.8, 0.9)),
    (("microwave",), [(0.44, 0.6), (0.3, 0.45), (0.25, 0.36)], None),
    (("toaster",), [(0.22, 0.34), (0.15, 0.28), (0.15, 0.24)], None),
    (("kettle",), [(0.18, 0.30), (0.14, 0.28), (0.13, 0.22)], None),
    (("television", "tv"), [(0.7, 1.9), (0.42, 1.1), (0.03, 0.32)], None),
    (("monitor",), [(0.45, 0.8), (0.35, 0.6), (0.12, 0.30)], None),
    (("laptop",), [(0.29, 0.42), (0.19, 0.30), (0.012, 0.03)], None),
    (("keyboard",), [(0.28, 0.48), (0.10, 0.18), (0.015, 0.045)], None),
    (("computer mouse",), [(0.09, 0.13), (0.055, 0.08), (0.03, 0.045)], None),
    (("smartphone", "phone"), [(0.13, 0.17), (0.06, 0.08), (0.006, 0.013)], None),
    (("headphones",), [(0.15, 0.24), (0.14, 0.21), (0.06, 0.11)], None),
    (("mug",), [(0.10, 0.145), (0.08, 0.12), (0.075, 0.10)], None),
    (("cup",), [(0.06, 0.13), (0.06, 0.12), (0.055, 0.10)], None),
    (("wine glass", "tumbler", "drinking glass"), [(0.08, 0.24), (0.055, 0.10), (0.055, 0.10)], None),
    (("wine bottle",), [(0.28, 0.35), (0.07, 0.09), (0.07, 0.09)], None),
    (("bottle",), [(0.12, 0.40), (0.045, 0.12), (0.045, 0.12)], None),
    (("soda can", "can"), [(0.10, 0.17), (0.052, 0.07), (0.052, 0.07)], None),
    (("plate",), [(0.17, 0.32), (0.17, 0.32), (0.012, 0.04)], None),
    (("bowl",), [(0.10, 0.30), (0.10, 0.30), (0.04, 0.12)], None),
    (("teapot",), [(0.15, 0.32), (0.12, 0.22), (0.10, 0.22)], None),
    (("frying pan", "skillet"), [(0.36, 0.58), (0.2, 0.33), (0.035, 0.12)], None),
    (("fork",), [(0.15, 0.22), (0.02, 0.03), (0.003, 0.02)], None),
    (("spoon",), [(0.12, 0.21), (0.03, 0.05), (0.004, 0.025)], None),
    (("book",), [(0.17, 0.31), (0.11, 0.24), (0.008, 0.08)], None),
    (("hammer",), [(0.25, 0.45), (0.08, 0.17), (0.02, 0.045)], None),
    (("screwdriver",), [(0.15, 0.32), (0.02, 0.045), (0.02, 0.045)], None),
    (("wrench", "spanner"), [(0.10, 0.45), (0.02, 0.07), (0.004, 0.016)], None),
    (("drill",), [(0.17, 0.30), (0.16, 0.28), (0.055, 0.10)], None),
    (("axe", "hatchet"), [(0.33, 0.95), (0.11, 0.26), (0.015, 0.05)], None),
    (("sword",), [(0.80, 1.30), (0.12, 0.30), (0.02, 0.07)], None),
    (("dagger",), [(0.25, 0.45), (0.05, 0.12), (0.015, 0.04)], None),
    (("rifle",), [(0.80, 1.20), (0.17, 0.33), (0.04, 0.08)], None),
    (("pistol", "handgun"), [(0.15, 0.25), (0.11, 0.17), (0.022, 0.042)], None),
    (("guitar",), [(0.93, 1.10), (0.32, 0.43), (0.07, 0.14)], None),
    (("helmet",), [(0.24, 0.36), (0.19, 0.30), (0.17, 0.30)], None),
    (("backpack",), [(0.38, 0.62), (0.26, 0.40), (0.12, 0.32)], None),
    (("shoe", "boot", "sneaker"), [(0.23, 0.34), (0.08, 0.30), (0.07, 0.15)], None),
    (("camera",), [(0.09, 0.18), (0.055, 0.12), (0.035, 0.13)], None),
    (("lantern",), [(0.18, 0.48), (0.10, 0.25), (0.10, 0.25)], None),
    (("traffic cone",), [(0.28, 1.0), (0.22, 0.42), (0.22, 0.42)], None),
    (("pallet",), [(1.0, 1.25), (0.75, 1.05), (0.12, 0.16)], None),
    (("barrel", "drum"), [(0.75, 1.0), (0.5, 0.72), (0.5, 0.72)], None),
    (("shipping container",), [(5.9, 12.3), (2.4, 2.95), (2.4, 2.5)], None),
    (("door",), [(1.95, 2.15), (0.7, 1.0), (0.03, 0.065)], (1.95, 2.15)),
    (("bathtub",), [(1.4, 1.9), (0.7, 0.9), (0.45, 0.65)], None),
    (("toilet",), [(0.65, 0.85), (0.5, 0.75), (0.35, 0.45)], None),
    (("street lamp", "lamppost", "lamp post"), [(3.5, 12.0), (0.2, 2.5), (0.15, 1.0)], None),
    (("bicycle", "bike"), [(1.5, 1.95), (0.85, 1.25), (0.4, 0.75)], None),
    (("motorcycle", "motorbike"), [(1.9, 2.5), (0.95, 1.4), (0.7, 1.0)], None),
    (("pickup",), [(5.0, 6.3), (1.85, 2.15), (1.75, 2.1)], None),
    (("suv",), [(4.3, 5.3), (1.75, 2.1), (1.55, 1.95)], None),
    (("bus",), [(9.0, 18.8), (2.8, 4.3), (2.35, 2.6)], None),
    (("car", "sedan", "hatchback", "coupe"), [(3.5, 5.3), (1.55, 2.05), (1.2, 1.9)], (1.2, 1.9)),
    (("tyre", "tire"), [(0.5, 0.85), (0.5, 0.85), (0.14, 0.34)], None),
    (("human", "person", "man", "woman", "character"), [(1.45, 2.05), None, None], None),
]

# ISO 4762 socket head cap screws: nominal d -> (head diameter, head height = d, hex key)
SOCKET_CAP = {"M2": (0.0038, 0.002, 0.0015), "M2.5": (0.0045, 0.0025, 0.002), "M3": (0.0055, 0.003, 0.0025),
              "M4": (0.007, 0.004, 0.003), "M5": (0.0085, 0.005, 0.004), "M6": (0.010, 0.006, 0.005),
              "M8": (0.013, 0.008, 0.006), "M10": (0.016, 0.010, 0.008), "M12": (0.018, 0.012, 0.010),
              "M16": (0.024, 0.016, 0.014), "M20": (0.030, 0.020, 0.017), "M24": (0.036, 0.024, 0.019)}
# ISO 4014/4017 hex bolts: across flats, head height; ISO 4032 nut thickness (max) about 0.85-0.9 d
HEX_BOLT = {"M3": (0.0055, 0.002), "M4": (0.007, 0.0028), "M5": (0.008, 0.0035), "M6": (0.010, 0.004),
            "M8": (0.013, 0.0053), "M10": (0.016, 0.0064), "M12": (0.018, 0.0075), "M16": (0.024, 0.010),
            "M20": (0.030, 0.0125), "M24": (0.036, 0.015)}
NUT_THICKNESS = {"M6": 0.0052, "M8": 0.0068, "M10": 0.0084, "M12": 0.0108}
# ISO 7380 button heads: head diameter
BUTTON = {"M3": 0.0057, "M4": 0.0076, "M5": 0.0095, "M6": 0.0105, "M8": 0.014, "M10": 0.0175}
RIVET_SHANK = (0.0024, 0.0032, 0.004, 0.0048, 0.0064)   # common blind/solid rivet shanks; head about 2x shank


def nominal(size):
    return float(str(size).upper().lstrip("M"))


def head_diameter(kind, size):
    size = str(size).upper()
    if kind == "hex_bolt":
        return HEX_BOLT[size][0] * 1.1547         # across corners from across flats
    if kind == "button":
        return BUTTON[size]
    if kind == "rivet":
        return nominal(size) / 1000.0 * 2.0
    return SOCKET_CAP[size][0]


def nearest_fastener(head_d):
    """Closest ISO socket-cap size to a head diameter, and how far off it is (ratio)."""
    best = min(SOCKET_CAP.items(), key=lambda kv: abs(kv[1][0] - head_d))
    return best[0], head_d / best[1][0]


def pick_size(target_head_d, table=SOCKET_CAP):
    return min(table, key=lambda k: abs((table[k][0] if isinstance(table[k], tuple) else table[k]) - target_head_d))


# Wall / sheet thickness by material family, metres: (minimum believable, typical low, typical high, maximum believable)
WALLS = {
    "plastic": (0.0008, 0.0015, 0.003, 0.005),     # moulded housings; 2-2.5 mm is the common ABS wall
    "sheet_metal": (0.0004, 0.0008, 0.003, 0.006),
    "cast_metal": (0.002, 0.003, 0.008, 0.02),
    "glass": (0.0015, 0.003, 0.012, 0.02),        # glassware rims 1.5-3 mm, windows 4-6, tabletops 8-12
    "wood_panel": (0.003, 0.012, 0.025, 0.05),    # plywood back panels 3-6, carcass 18-19, tops 25-40
    "fabric": (0.0003, 0.0005, 0.003, 0.008),
    "leather": (0.0008, 0.001, 0.003, 0.006),
    "paper": (0.00005, 0.0001, 0.0005, 0.005),
    "ceramic": (0.002, 0.003, 0.008, 0.015),
    "rubber": (0.001, 0.002, 0.01, 0.05),
}

# Typical edge radius by material family (metres): what a real edge of that kind measures
EDGE_RADII = {
    "plastic": (0.0005, 0.003), "sheet_metal": (0.0005, 0.003), "machined_metal": (0.0002, 0.001),
    "cast_metal": (0.001, 0.003), "wood": (0.001, 0.006), "stone": (0.003, 0.010), "glass": (0.0005, 0.001),
    "ceramic": (0.001, 0.004), "rubber": (0.001, 0.005),
}

# Gaps between parts (metres)
GAPS = {"electronics": (0.0002, 0.0008), "moulded": (0.0003, 0.001), "car_panel": (0.003, 0.006),
        "cabinet_door": (0.002, 0.003), "tile_grout": (0.002, 0.004)}

# Part rules found by name, checked when the model is at real scale: word -> (measure, lo, hi, why)
PARTS = [
    ("grip", "cross_section", 0.028, 0.050, "a hand grips 30-40 mm best (30 mm minimum, 50 mm maximum for a power grip)"),
    ("handle", "cross_section", 0.008, 0.055, "pull bars are 10-16 mm, tool and door handles 25-40 mm"),
    ("handrail", "cross_section", 0.030, 0.052, "handrails are 32-51 mm across so a hand can close round them"),
    ("leg", "cross_section", 0.015, 0.10, "chair and table legs are 20-80 mm thick"),
    ("tabletop", "thickness", 0.016, 0.07, "table tops are 18-40 mm (50 mm for butcher block)"),
    ("shelf", "thickness", 0.012, 0.045, "shelf boards are 18-25 mm"),
    ("door", "thickness", 0.025, 0.07, "door leaves are 35-45 mm thick (front doors 45-50)"),
    ("seat", "top_height", 0.38, 0.50, "seat height is 43-48 cm for chairs (soft sofa seats 38-47)"),
    ("tyre", "diameter", 0.5, 0.85, "passenger tyres are 0.62-0.70 m across, SUVs 0.75-0.80"),
    ("tire", "diameter", 0.5, 0.85, "passenger tyres are 0.62-0.70 m across, SUVs 0.75-0.80"),
]

STAIRS = {"riser": (0.15, 0.197), "tread": (0.25, 0.33), "blondel": (0.60, 0.66), "riser_variation": 0.0095,
          "headroom": 2.0, "width": 0.91, "handrail": (0.86, 0.97)}

MATERIAL_WORDS = [
    ("glass", ("glass", "window", "lens", "windshield", "windscreen", "bottle")),
    ("rubber", ("rubber", "tyre", "tire", "grommet", "foot", "feet", "gasket")),
    ("fabric", ("fabric", "cloth", "cushion", "shirt", "coat", "cloak", "curtain", "upholster", "pillow", "sheet")),
    ("leather", ("leather", "strap", "belt")),
    ("paper", ("paper", "page", "card", "label", "sticker", "poster")),
    ("ceramic", ("ceramic", "porcelain", "mug", "plate", "bowl", "tile", "vase", "pot")),
    ("wood_panel", ("wood", "plank", "board", "shelf", "tabletop", "drawer", "cabinet", "oak", "pine", "walnut", "plywood")),
    ("sheet_metal", ("sheet", "panel", "bracket", "chassis", "fender", "hood", "bonnet", "door_skin", "enclosure")),
    ("cast_metal", ("cast", "iron", "engine", "block", "anvil")),
    ("plastic", ("plastic", "housing", "case", "shell", "casing", "bezel", "abs", "bakelite", "toy")),
]


def tokens(name):
    """Words of a name: CamelCase, snake_case, dots and digits split, lower case."""
    s = re.sub(r"\.\d+$", "", name or "")
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
    return [t for t in re.split(r"[^A-Za-z]+", s.lower()) if t]


def category(*names):
    """The SIZES entry whose keyword matches the given names best (multi-word keywords first)."""
    words = []
    for n in names:
        words += tokens(n)
    text = " " + " ".join(words) + " "
    best = None
    for keys, dims, z in SIZES:
        for k in keys:
            if " %s " % k in text:
                score = len(k.split())
                if best is None or score > best[0]:
                    best = (score, k, dims, z)
    return (best[1], best[2], best[3]) if best else (None, None, None)


def material_family(obj):
    """Guess a part's material family from its material and object names."""
    names = [obj.name] + [s.material.name for s in getattr(obj, "material_slots", []) if s.material]
    words = " ".join(" ".join(tokens(n)) for n in names)
    for mat in obj.material_slots if hasattr(obj, "material_slots") else []:
        m = mat.material
        if m and m.get("mf_preset"):
            p = str(m["mf_preset"])
            for fam, keys in (("glass", ("glass",)), ("rubber", ("rubber",)), ("fabric", ("fabric",)), ("leather", ("leather",)),
                              ("paper", ("paper",)), ("ceramic", ("ceramic",)), ("wood_panel", ("wood",)),
                              ("sheet_metal", ("painted_metal", "car_paint", "brushed_metal", "chrome", "brass", "worn_metal")),
                              ("plastic", ("plastic", "bakelite"))):
                if p in keys:
                    return fam
    for fam, keys in MATERIAL_WORDS:
        if any(" %s" % k in " " + words for k in keys):
            return fam
    return None


# ------------------------------------------------------------------------------------------------- bodies (0.14.0)
# From "How Good Human and Animal Models Are Made" (anatomy references, breed standards, engine docs) and the
# references it cites. Shoulder height in metres. posture: plantigrade (whole sole down), digitigrade (toes), unguligrade
# (hoof). digits: toes that carry weight per foot. vertebrae: cervical, thoracic, lumbar, sacral, caudal. trunk: point
# of shoulder to point of buttock over shoulder height; nose_rump: nose to rump (no tail) over shoulder height.
SPECIES = {
    "dog":   dict(shoulder=(0.15, 0.81), typical=0.55, posture="digitigrade", digits=4, vertebrae=(7, 13, 7, 3, 20),
                  trunk=(1.05, 1.2), gallop="rotary", tail_bones=(4, 6)),
    "wolf":  dict(shoulder=(0.6, 0.9), typical=0.75, posture="digitigrade", digits=4, vertebrae=(7, 13, 7, 3, 20),
                  trunk=(1.05, 1.25), gallop="rotary", tail_bones=(4, 6)),
    "fox":   dict(shoulder=(0.3, 0.5), typical=0.38, posture="digitigrade", digits=4, vertebrae=(7, 13, 7, 3, 20),
                  gallop="rotary", tail_bones=(4, 6)),
    "cat":   dict(shoulder=(0.2, 0.28), typical=0.25, posture="digitigrade", digits=4, vertebrae=(7, 13, 7, 3, 22),
                  nose_rump=(1.7, 2.3), gallop="rotary", tail_bones=(4, 6)),
    "lion":  dict(shoulder=(1.0, 1.3), typical=1.2, posture="digitigrade", digits=4, vertebrae=(7, 13, 7, 3, 22),
                  nose_rump=(1.4, 2.0), gallop="rotary", tail_bones=(4, 6)),
    "bear":  dict(shoulder=(0.7, 1.5), typical=1.0, posture="plantigrade", digits=5, vertebrae=(7, 14, 6, 5, 9),
                  gallop="rotary", tail_bones=(2, 3)),
    "horse": dict(shoulder=(0.51, 1.93), typical=1.6, posture="unguligrade", digits=1, vertebrae=(7, 18, 6, 5, 18),
                  trunk=(0.95, 1.1), gallop="transverse", tail_bones=(4, 6)),
    "cow":   dict(shoulder=(1.2, 1.5), typical=1.43, posture="unguligrade", digits=2, vertebrae=(7, 13, 6, 5, 19),
                  trunk=(1.1, 1.35), gallop="transverse", tail_bones=(4, 6)),
    "deer":  dict(shoulder=(0.8, 1.37), typical=1.0, posture="unguligrade", digits=2, vertebrae=(7, 13, 6, 5, 10),
                  gallop="transverse", tail_bones=(2, 3)),
}

# Human head and face at real size (metres), adult averages.
HUMAN = {"eyeball": 0.024, "ipd": (0.05, 0.075), "ipd_mean": 0.063, "head_height": 0.23, "head_width": 0.15,
         "nose_length": (0.051, 0.057), "nose_width": (0.031, 0.037), "mouth_width": 0.048, "ear_height": (0.055, 0.065),
         "height_adult": (1.45, 2.05), "height_mean": {"men": 1.71, "women": 1.59}}

# Apple ARKit's 52 face blend shapes, by group (left and right are the face's own sides).
ARKIT = {
    "brow": ["browDownLeft", "browDownRight", "browInnerUp", "browOuterUpLeft", "browOuterUpRight"],
    "cheek": ["cheekPuff", "cheekSquintLeft", "cheekSquintRight"],
    "eye": ["eyeBlinkLeft", "eyeBlinkRight", "eyeLookDownLeft", "eyeLookDownRight", "eyeLookInLeft", "eyeLookInRight",
            "eyeLookOutLeft", "eyeLookOutRight", "eyeLookUpLeft", "eyeLookUpRight", "eyeSquintLeft", "eyeSquintRight",
            "eyeWideLeft", "eyeWideRight"],
    "jaw": ["jawForward", "jawLeft", "jawOpen", "jawRight"],
    "mouth": ["mouthClose", "mouthDimpleLeft", "mouthDimpleRight", "mouthFrownLeft", "mouthFrownRight", "mouthFunnel",
              "mouthLeft", "mouthLowerDownLeft", "mouthLowerDownRight", "mouthPressLeft", "mouthPressRight", "mouthPucker",
              "mouthRight", "mouthRollLower", "mouthRollUpper", "mouthShrugLower", "mouthShrugUpper", "mouthSmileLeft",
              "mouthSmileRight", "mouthStretchLeft", "mouthStretchRight", "mouthUpperUpLeft", "mouthUpperUpRight"],
    "nose": ["noseSneerLeft", "noseSneerRight"],
    "tongue": ["tongueOut"],
}
