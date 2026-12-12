"""0.5.0 strong builds: the same seven briefs, built with material_preset, create_wheel and far more shaping.
Only typed tools are used (no execute_python)."""
import math
import os


def flat(call, name, rgb, rough=0.5, metal=0.0, to=(), **kw):
    call("material_create", name=name, base_color=list(rgb) + [1.0], roughness=rough, metallic=metal, **kw)
    for o in to:
        call("material_assign", object=o, material=name)


def look(call, name, preset, to, color=None, **kw):
    args = dict(name=name, preset=preset, assign_to=list(to), **kw)
    if color:
        args["color"] = list(color)
    call("material_preset", **args)


def bevel(call, obj, width, segments=2):
    call("bevel_hard_edges", objects=[obj], width=width, segments=segments)


def cbox(call, name, dims, center, rot=None, bev=None, seg=2):
    """A box by its centre; optional rotation (applied) and bevel."""
    args = dict(type="cube", name=name, dimensions=list(dims), location=list(center), origin="center")
    if rot:
        args["rotation_deg"] = list(rot)
    call("create_primitive", **args)
    if rot:
        call("apply_transforms", object=name, location=False, rotation=True, scale=True)
    if bev:
        bevel(call, name, bev, seg)
    return name


def cyl(call, name, dims, center, rot=(0, 0, 0), segments=32, bev=None):
    call("create_primitive", type="cylinder", name=name, dimensions=list(dims), location=list(center), rotation_deg=list(rot), origin="center", segments=segments)
    call("apply_transforms", object=name, location=False, rotation=True, scale=True)
    if bev:
        bevel(call, name, bev, 2)
    call("shade", object=name, mode="auto", angle_deg=30)
    return name


def lathe(call, name, prof, center, rot=None, segments=32, angle=35):
    """Revolve [radius, height] points; move the result to center and turn it."""
    call("create_profile_mesh", method="lathe", name=name, points=[list(p) for p in prof], segments=segments)
    args = dict(object=name, location=list(center))
    if rot:
        args["rotation_deg"] = list(rot)
    call("set_transform", **args)
    call("apply_transforms", object=name, location=False, rotation=True, scale=True)
    call("shade", object=name, mode="auto", angle_deg=angle)
    return name


def tube(call, name, pts, radius, kind="bezier", res=6):
    call("curve_create", name=name, points=[list(p) for p in pts], kind=kind, bevel_depth=radius, bevel_resolution=res)
    call("object_convert", object=name, target="MESH")
    call("shade", object=name, mode="smooth")
    return name


def shot(call, run, objs, prefix="Part", **kw):
    call("finalize_asset", objects=objs, name_prefix=prefix)
    call("studio_shot", objects=objs, filepath=os.path.join(run, "beauty.png"), **kw)


# ------------------------------------------------------------------------------------------------ 01 radio
def build_radio(call, run, brief):
    call("guide", topic="start")
    P = []                                   # every part
    F = -0.06                                # front of the body
    cbox(call, "Body", [0.30, 0.12, 0.17], [0, 0, 0.097])
    bevel(call, "Body", 0.024, 6)
    look(call, "CreamEnamel", "painted_metal", ["Body"], color=[0.90, 0.84, 0.68])
    # a two-tone fascia plate across the front, and cooling slots in both sides
    for side in ("right", "left"):
        call("cut_details", object="Body", view=side, shapes=[{"kind": "groove", "rect": [-0.03, 0.06 + 0.014 * i, 0.03, 0.063 + 0.014 * i], "depth": 0.004, "width": 0.003} for i in range(6)])
    call("shade", object="Body", mode="auto", angle_deg=35, weighted_normals=True)
    P.append("Body")
    cbox(call, "FasciaPlate", [0.262, 0.005, 0.136], [0, F - 0.0005, 0.097], bev=0.002)
    look(call, "Fascia", "plastic", ["FasciaPlate"], color=[0.30, 0.45, 0.44])
    P.append("FasciaPlate")
    fy = F - 0.003                           # fascia surface
    # speaker: cloth behind a chrome frame with round bars
    gx, gz, gw, gh = -0.064, 0.092, 0.110, 0.100
    cbox(call, "GrilleCloth", [gw, 0.004, gh], [gx, fy - 0.001, gz])
    cbox(call, "GrilleFrame", [gw + 0.014, 0.008, gh + 0.014], [gx, fy - 0.003, gz], bev=0.002)
    call("cut_details", object="GrilleFrame", view="front", shapes=[{"kind": "hole", "rect": [gx - gw / 2 + 0.002, gz - gh / 2 + 0.002, gx + gw / 2 - 0.002, gz + gh / 2 - 0.002], "corner_radius": 0.006}])
    P += ["GrilleCloth", "GrilleFrame"]
    bars = []
    for i in range(9):
        n = cyl(call, "GrilleBar%d" % i, [0.0045, 0.0045, gw + 0.004], [gx, fy - 0.0045, gz - gh / 2 + 0.012 + i * (gh - 0.024) / 8], rot=(0, 90, 0), segments=12)
        bars.append(n)
    P += bars
    # tuning dial: bezel ring, face, tick marks, needle, centre cap
    dx, dz, dr = 0.066, 0.113, 0.038
    cyl(call, "DialFace", [dr * 2, dr * 2, 0.004], [dx, fy - 0.002, dz], rot=(90, 0, 0), segments=64)
    call("create_primitive", type="torus", name="DialBezel", dimensions=[dr * 2 + 0.012, dr * 2 + 0.012, 0.009], location=[dx, fy - 0.004, dz], rotation_deg=[90, 0, 0], origin="center", segments=64, rings=16)
    call("apply_transforms", object="DialBezel", location=False, rotation=True, scale=True)
    call("shade", object="DialBezel", mode="smooth")
    ticks = []
    for i in range(21):
        ang = math.radians(-125 + 12.5 * i)
        big = i % 5 == 0
        ln = 0.009 if big else 0.005
        r = dr - 0.005 - ln / 2
        ticks.append(cbox(call, "Tick%02d" % i, [0.0016 if big else 0.001, 0.001, ln], [dx + r * math.sin(ang), fy - 0.0045, dz + r * math.cos(ang)], rot=(0, math.degrees(ang), 0)))
    cbox(call, "Needle", [0.0022, 0.0015, 0.036], [dx + 0.013 * math.sin(math.radians(38)), fy - 0.006, dz + 0.013 * math.cos(math.radians(38))], rot=(0, 38, 0))
    lathe(call, "DialCap", [[0, 0], [0.008, 0], [0.008, 0.003], [0.005, 0.006], [0, 0.007]], [dx, fy - 0.0045, dz], rot=(90, 0, 0), segments=24)
    P += ["DialFace", "DialBezel", "Needle", "DialCap"] + ticks
    # two knobs with a flared skirt, a grip and a pointer line
    knobs, lines, collars = [], [], []
    for i, x in enumerate((0.040, 0.094)):
        prof = [[0, 0], [0.0165, 0], [0.0165, 0.003], [0.0135, 0.0055], [0.0125, 0.017], [0.0105, 0.020], [0, 0.0205]]
        knobs.append(lathe(call, "Knob%d" % i, prof, [x, fy, 0.047], rot=(90, 0, 0), segments=32))
        collars.append(lathe(call, "KnobCollar%d" % i, [[0, 0], [0.019, 0], [0.019, 0.0015], [0, 0.0015]], [x, fy, 0.047], rot=(90, 0, 0), segments=32))
        lines.append(cbox(call, "KnobMark%d" % i, [0.0015, 0.001, 0.009], [x, fy - 0.0208, 0.047 + 0.006]))
    P += knobs + lines + collars
    # maker's name in raised letters above the knobs
    call("text_create", name="Badge", text="AURORA", size=0.0075, extrude=0.0012, location=[gx, fy - 0.0002, 0.1535], rotation_deg=[90, 0, 0], to_mesh=True)
    P.append("Badge")
    # carry handle: a round bar on two brackets, with a grip
    hz = 0.182
    tube(call, "HandleBar", [[-0.09, 0, hz - 0.004], [-0.09, 0, hz + 0.022], [-0.07, 0, hz + 0.042], [0, 0, hz + 0.047], [0.07, 0, hz + 0.042], [0.09, 0, hz + 0.022], [0.09, 0, hz - 0.004]], 0.0055)
    cyl(call, "HandleGrip", [0.019, 0.019, 0.085], [0, 0, hz + 0.047], rot=(0, 90, 0), segments=24, bev=0.003)
    for s, t in ((-1, "L"), (1, "R")):
        lathe(call, "HandleBase" + t, [[0, 0], [0.013, 0], [0.013, 0.003], [0.009, 0.007], [0, 0.007]], [s * 0.09, 0, hz], segments=24)
    P += ["HandleBar", "HandleGrip", "HandleBaseL", "HandleBaseR"]
    # feet
    feet = []
    for i, (x, y) in enumerate([(-0.115, -0.035), (0.115, -0.035), (-0.115, 0.035), (0.115, 0.035)]):
        feet.append(lathe(call, "Foot%d" % i, [[0, 0], [0.011, 0], [0.013, 0.003], [0.014, 0.014], [0, 0.014]], [x, y, 0], segments=20))
    P += feet
    # back: a pressboard panel with vent slots and four screws
    cbox(call, "BackPanel", [0.25, 0.004, 0.13], [0, 0.0605, 0.097], bev=0.001)
    call("cut_details", object="BackPanel", view="back", shapes=[{"kind": "hole", "rect": [-0.09 + 0.0, 0.07 + 0.012 * i, 0.09, 0.074 + 0.012 * i], "corner_radius": 0.002} for i in range(6)])
    cbox(call, "BackInner", [0.24, 0.002, 0.12], [0, 0.0575, 0.097])
    screws = []
    for i, (x, z) in enumerate([(-0.115, 0.04), (0.115, 0.04), (-0.115, 0.154), (0.115, 0.154)]):
        screws.append(lathe(call, "Screw%d" % i, [[0, 0], [0.004, 0], [0.0035, 0.0015], [0, 0.002]], [x, 0.0625, z], rot=(-90, 0, 0), segments=12))
    P += ["BackPanel", "BackInner"] + screws
    # materials
    look(call, "Chrome", "chrome", ["GrilleFrame", "DialBezel", "DialCap", "HandleBar", "HandleBaseL", "HandleBaseR", "Badge"] + bars + collars + screws)
    look(call, "GrilleCloth", "fabric", ["GrilleCloth"], color=[0.10, 0.085, 0.07], scale=1.6)
    look(call, "DialIvory", "ceramic", ["DialFace"], color=[0.93, 0.90, 0.80])
    look(call, "Bakelite", "bakelite", knobs + ["HandleGrip"])
    look(call, "FootRubber", "rubber", feet)
    look(call, "Pressboard", "paper", ["BackPanel"], color=[0.36, 0.25, 0.16])
    flat(call, "InkBlack", [0.03, 0.03, 0.03], 0.5, to=ticks + ["BackInner"])
    flat(call, "NeedleRed", [0.75, 0.06, 0.04], 0.35, to=["Needle"])
    flat(call, "MarkWhite", [0.92, 0.90, 0.85], 0.4, to=lines)
    shot(call, run, P, prefix="Radio", azimuth_deg=28, elevation_deg=16)


# ------------------------------------------------------------------------------------------------ 05 bookcase
def build_bookcase(call, run, brief):
    call("guide", topic="modeling")
    wood = []
    fy, by = -0.125, 0.145                    # carcass front and back; mouldings reach y = -0.15
    cy, dep = (fy + by) / 2, by - fy
    for s, t in ((-1, "L"), (1, "R")):
        n = cbox(call, "Side" + t, [0.03, dep, 1.86], [s * 0.435, cy, 1.01], bev=0.002, seg=1)
        # a sunk panel in the outer face of each side
        call("cut_details", object=n, view="right" if s > 0 else "left", shapes=[
            {"kind": "recess", "rect": [fy + 0.045, 0.16, by - 0.045, 1.02], "depth": 0.006, "corner_radius": 0.004},
            {"kind": "recess", "rect": [fy + 0.045, 1.10, by - 0.045, 1.86], "depth": 0.006, "corner_radius": 0.004}])
        wood.append(n)
        # a fluted stile on the front edge
        st = cbox(call, "Stile" + t, [0.05, 0.02, 1.80], [s * 0.425, fy - 0.006, 1.01], bev=0.003)
        call("cut_details", object=st, view="front", shapes=[{"kind": "recess", "rect": [s * 0.425 - 0.017 + 0.012 * i, 0.20, s * 0.425 - 0.011 + 0.012 * i, 1.80], "depth": 0.004, "corner_radius": 0.003} for i in range(3)])
        wood.append(st)
    # back made of tongue-and-groove boards
    for i in range(8):
        wood.append(cbox(call, "Back%d" % i, [0.1045, 0.010, 1.84], [-0.3675 + 0.105 * i, by - 0.007, 1.01], bev=0.0025, seg=1))
    # plinth and crown: moulded profiles drawn from the side and run across the width
    call("create_profile_mesh", method="extrude", name="Plinth", view="right", depth=0.90,
         points=[[-0.15, 0.0], [-0.15, 0.052], [-0.146, 0.060], [-0.138, 0.064], [-0.134, 0.072], [-0.134, 0.08], [0.15, 0.08], [0.15, 0.0]])
    call("cut_details", object="Plinth", view="front", shapes=[{"kind": "recess", "points": [[-0.30, -0.01], [-0.30, 0.012], [-0.22, 0.030], [0.22, 0.030], [0.30, 0.012], [0.30, -0.01]], "depth": 0.02}])
    crown = [[-0.125, 1.90], [-0.129, 1.905], [-0.129, 1.915]]
    for i in range(1, 8):                                                    # a cove, then a fillet and a cap
        t = math.pi / 2 * i / 7
        crown.append([-0.129 - 0.017 * (1 - math.cos(t)), 1.915 + 0.045 * math.sin(t)])
    crown += [[-0.15, 1.962], [-0.15, 1.975], [-0.146, 1.982], [-0.15, 1.988], [-0.15, 2.0], [0.15, 2.0], [0.15, 1.90]]
    call("create_profile_mesh", method="extrude", name="Crown", view="right", depth=0.94, points=crown)
    cbox(call, "TopRail", [0.82, 0.018, 0.075], [0, fy - 0.004, 1.865], bev=0.002)
    call("cut_details", object="TopRail", view="front", shapes=[{"kind": "recess", "rect": [-0.36, 1.842, 0.36, 1.888], "depth": 0.005, "corner_radius": 0.012}])
    cbox(call, "Top", [0.90, dep, 0.03], [0, cy, 1.915], bev=0.002, seg=1)
    wood += ["Plinth", "Crown", "TopRail", "Top"]
    levels = [0.08, 0.44, 0.80, 1.16, 1.52]
    for i, z in enumerate(levels):
        wood.append(cbox(call, "Shelf%d" % i, [0.84, dep - 0.012, 0.024], [0, cy - 0.004, z + 0.012], bev=0.004, seg=2))
    look(call, "Walnut", "wood", wood, color=[0.44, 0.26, 0.12], size=0.9)
    # books: a cover and a page block each, in several bindings; some lean, some lie in a stack
    cols = [("leather", [0.40, 0.08, 0.07]), ("leather", [0.09, 0.17, 0.32]), ("fabric", [0.13, 0.28, 0.17]), ("fabric", [0.62, 0.47, 0.17]),
            ("leather", [0.24, 0.11, 0.26]), ("paper", [0.78, 0.74, 0.64]), ("leather", [0.08, 0.08, 0.09]), ("fabric", [0.55, 0.26, 0.10]),
            ("leather", [0.30, 0.17, 0.09]), ("fabric", [0.16, 0.33, 0.38])]
    for i, (pre, c) in enumerate(cols):
        call("material_preset", name="Binding%d" % i, preset=pre, color=c, size=0.25)
    call("material_preset", name="Pages", preset="paper", color=[0.90, 0.86, 0.74], size=0.25)
    call("material_preset", name="GoldLeaf", preset="brass", color=[0.83, 0.66, 0.30], size=0.25)
    books = []
    state = {"k": 0}

    def book(x, z, t, h, d, lean=0.0, flat_stack=False):
        k = state["k"]
        state["k"] += 1
        n = "Book_%02d" % k
        if flat_stack:                                   # lying down: thickness is vertical, spine faces the front
            cbox(call, n, [h, d, t], [x, fy + 0.02 + d / 2, z + t / 2], bev=0.002, seg=1)
            cbox(call, n + "p", [h - 0.006, d - 0.004, t - 0.007], [x + 0.0035, fy + 0.02 + d / 2 + 0.0025, z + t / 2])
        else:
            cbox(call, n, [t, d, h], [x, fy + 0.018 + d / 2, z + h / 2], bev=0.002, seg=1)
            cbox(call, n + "p", [t - 0.007, d - 0.004, h - 0.006], [x, fy + 0.018 + d / 2 + 0.0025, z + h / 2 + 0.0035])
        call("material_assign", object=n, material="Binding%d" % ((k * 3) % len(cols)))
        call("material_assign", object=n + "p", material="Pages")
        parts = [n, n + "p"]
        if k % 3 != 1 and not flat_stack:                # gilt bands on the spine
            for j, zz in enumerate((0.16, 0.80)):
                b = cbox(call, "%sb%d" % (n, j), [t + 0.0006, 0.004, 0.006 + 0.004 * (k % 2)], [x, fy + 0.0185, z + h * zz])
                call("material_assign", object=b, material="GoldLeaf")
                parts.append(b)
        call("join_objects", objects=parts, name=n)
        if lean:
            call("set_transform", object=n, rotation_deg=[0, lean, 0], relative=True)
            call("apply_transforms", object=n, location=False, rotation=True, scale=True)
        books.append(n)

    rows = [(0, -0.40, 0.385, 0), (1, -0.40, 0.12, 1), (2, -0.40, 0.385, 2), (3, -0.14, 0.385, 3)]
    for si, x0, x1, seed in rows:
        z = levels[si] + 0.024
        x = x0
        j = 0
        while True:
            q = state["k"] * 7 + seed * 3 + j
            t = 0.022 + 0.009 * (q % 5)
            h = 0.19 + 0.022 * ((q * 5) % 6)
            d = 0.15 + 0.012 * (q % 4)
            if x + t > x1:
                break
            book(x + t / 2, z, t, h, d)
            x += t + 0.0015
            j += 1
    # shelf 1 (second from the bottom): a leaning book, a gap, then a stack lying flat
    z1 = levels[1] + 0.024
    book(0.165, z1 + 0.004, 0.03, 0.25, 0.17, lean=-12)
    for j, (t, h, d) in enumerate([(0.04, 0.26, 0.19), (0.032, 0.24, 0.18), (0.026, 0.21, 0.16)]):
        book(0.30, z1 + sum(v[0] for v in [(0.04,), (0.032,), (0.026,)][:j]), t, h, d, flat_stack=True)
    # shelf 3: books stop short of a vase; top shelf: a bowl, a framed picture and three books held by a bookend
    lathe(call, "Vase", [[0, 0], [0.035, 0], [0.04, 0.006], [0.062, 0.07], [0.066, 0.11], [0.05, 0.17], [0.028, 0.215], [0.026, 0.235], [0.036, 0.26], [0.031, 0.26], [0.022, 0.236], [0.022, 0.215], [0.0, 0.2]],
          [-0.29, cy - 0.02, levels[3] + 0.024], segments=40, angle=60)
    look(call, "VaseGlaze", "ceramic", ["Vase"], color=[0.15, 0.42, 0.47])
    z4 = levels[4] + 0.024
    lathe(call, "Bowl", [[0, 0], [0.04, 0], [0.045, 0.008], [0.10, 0.05], [0.112, 0.075], [0.106, 0.075], [0.094, 0.054], [0.04, 0.016], [0, 0.014]], [0.26, cy - 0.02, z4], segments=40, angle=60)
    look(call, "BowlBrass", "brass", ["Bowl"])
    cbox(call, "Frame", [0.17, 0.014, 0.22], [-0.02, cy + 0.045, z4 + 0.108], rot=(-9, 0, 0), bev=0.003)
    call("cut_details", object="Frame", view="front", shapes=[{"kind": "recess", "rect": [-0.085, z4 + 0.022, 0.045, z4 + 0.192], "depth": 0.006, "material": "Pages"}])
    look(call, "FrameBlack", "bakelite", ["Frame"], color=[0.05, 0.05, 0.055], slot=0)
    for j in range(3):
        book(-0.37 + 0.034 * j, z4, 0.03, 0.22 + 0.02 * j, 0.17)
    cbox(call, "Bookend", [0.012, 0.11, 0.15], [-0.268, cy - 0.03, z4 + 0.075], bev=0.003)
    look(call, "BookendIron", "worn_metal", ["Bookend"])
    extras = ["Vase", "Bowl", "Frame", "Bookend"]
    shot(call, run, wood + books + extras, prefix="Bookcase", azimuth_deg=26, elevation_deg=8, lens=85)


# ------------------------------------------------------------------------------------------------ 04 vehicle
def build_vehicle(call, run, brief):
    call("guide", topic="modeling")
    P = []
    # lower body: a smooth side outline (bonnet, belt line, tail) run across the width, corners rounded
    low = [[-1.76, 0.27], [-1.795, 0.40], [-1.80, 0.58], [-1.77, 0.70], [-1.66, 0.78], [-1.30, 0.835], [-0.86, 0.875], [-0.66, 0.90],
           [0.40, 0.93], [1.45, 0.94], [1.66, 0.92], [1.775, 0.84], [1.80, 0.62], [1.79, 0.40], [1.75, 0.27]]
    call("create_profile_mesh", method="extrude", name="CarBody", view="right", points=low, depth=1.60)
    bevel(call, "CarBody", 0.085, 5)
    # cabin: roof and pillars as one shell, narrower than the body, windows cut in as glass
    cab = [[-0.74, 0.86], [-0.30, 1.36], [-0.20, 1.44], [-0.02, 1.485], [0.60, 1.50], [1.10, 1.485], [1.26, 1.44], [1.40, 1.30], [1.70, 0.88]]
    call("create_profile_mesh", method="extrude", name="Cabin", view="right", points=cab, depth=1.42)
    bevel(call, "Cabin", 0.07, 5)
    look(call, "CarRed", "car_paint", ["CarBody", "Cabin"], color=[0.72, 0.045, 0.04], size=3.6)
    call("material_preset", name="Glass", preset="glass", size=3.6)
    call("material_preset", name="TrimBlack", preset="plastic", color=[0.045, 0.045, 0.05], size=3.6, roughness_offset=0.15)
    for side in ("right", "left"):
        call("cut_details", object="Cabin", view=side, shapes=[
            {"kind": "recess", "points": [[-0.52, 0.95], [-0.20, 1.32], [-0.10, 1.40], [0.30, 1.42], [0.30, 0.95]], "depth": 0.018, "material": "Glass"},
            {"kind": "recess", "points": [[0.37, 0.95], [0.37, 1.42], [0.95, 1.42], [1.10, 1.38], [1.20, 1.29], [1.42, 0.97], [1.40, 0.95]], "depth": 0.018, "material": "Glass"}])
    call("cut_details", object="Cabin", view="front", shapes=[{"kind": "recess", "points": [[-0.62, 0.96], [-0.55, 1.37], [-0.50, 1.41], [0.50, 1.41], [0.55, 1.37], [0.62, 0.96]], "depth": 0.016, "material": "Glass"}])
    call("cut_details", object="Cabin", view="back", shapes=[{"kind": "recess", "points": [[-0.60, 1.00], [-0.52, 1.36], [-0.47, 1.40], [0.47, 1.40], [0.52, 1.36], [0.60, 1.00]], "depth": 0.016, "material": "Glass"}])
    # wheel arches cut through the body, with dark liners
    R = 0.315
    wy = (-1.16, 1.14)
    for i, y in enumerate(wy):
        cyl(call, "ArchCut%d" % i, [0.82, 0.82, 2.0], [0, y, R + 0.02], rot=(0, 90, 0), segments=48)
        call("modifier_add", object="CarBody", type="BOOLEAN", name="Arch%d" % i, settings={"operation": "DIFFERENCE", "object": "ArchCut%d" % i})
        call("modifier_apply", object="CarBody", modifier="Arch%d" % i)
        call("delete_object", object="ArchCut%d" % i)
    call("shade", object="CarBody", mode="auto", angle_deg=35, weighted_normals=True)
    call("shade", object="Cabin", mode="auto", angle_deg=35, weighted_normals=True)
    cbox(call, "Underbody", [1.14, 3.30, 0.52], [0, 0, 0.53])
    P += ["CarBody", "Cabin", "Underbody"]
    wheels = []
    for i, (sx, y) in enumerate([(-1, wy[0]), (1, wy[0]), (-1, wy[1]), (1, wy[1])]):
        n = "Wheel%d" % i
        call("create_wheel", name=n, radius=R, width=0.20, location=[sx * 0.70, y, R], axis="x", facing="+" if sx > 0 else "-", spokes=5, rim_ratio=0.64, tread_blocks=44, rim_material="chrome", rim_color=[0.80, 0.80, 0.82])
        wheels.append(n)
    P += wheels
    # panel lines: doors, bonnet, tailgate, fuel flap
    for side in ("right", "left"):
        call("cut_details", object="CarBody", view=side, shapes=[
            {"kind": "groove", "rect": [-0.68, 0.43, 0.33, 0.895], "depth": 0.012, "width": 0.012, "corner_radius": 0.05},
            {"kind": "groove", "rect": [0.35, 0.43, 0.97, 0.905], "depth": 0.012, "width": 0.012, "corner_radius": 0.05}])
    call("cut_details", object="CarBody", view="right", shapes=[{"kind": "groove", "rect": [1.24, 0.70, 1.40, 0.82], "depth": 0.008, "width": 0.008, "corner_radius": 0.02}])
    call("cut_details", object="CarBody", view="top", shapes=[{"kind": "groove", "rect": [-0.64, -1.64, 0.64, -0.80], "depth": 0.010, "width": 0.012, "corner_radius": 0.05}])
    # bumpers, sills, grille, plates
    for t, y in (("F", -1.775), ("R", 1.775)):
        cbox(call, "Bumper" + t, [1.62, 0.13, 0.17], [0, y, 0.40], bev=0.045, seg=4)
        P.append("Bumper" + t)
    for s, t in ((-1, "L"), (1, "R")):
        cbox(call, "Sill" + t, [0.06, 1.48, 0.10], [s * 0.775, 0.0, 0.33], bev=0.02, seg=3)
        P.append("Sill" + t)
    cbox(call, "Grille", [0.74, 0.03, 0.13], [0, -1.80, 0.62], bev=0.012, seg=3)
    call("cut_details", object="Grille", view="front", shapes=[{"kind": "recess", "rect": [-0.345, 0.572 + 0.024 * i, 0.345, 0.584 + 0.024 * i], "depth": 0.012, "corner_radius": 0.004} for i in range(4)])
    cbox(call, "IntakeLow", [0.90, 0.02, 0.07], [0, -1.852, 0.37], bev=0.01)
    look(call, "TrimBlack", "plastic", ["BumperF", "BumperR", "SillL", "SillR", "Grille", "IntakeLow", "Underbody"], color=[0.045, 0.045, 0.05], size=3.6, roughness_offset=0.15)
    P += ["Grille", "IntakeLow"]
    plates = [cbox(call, "PlateF", [0.42, 0.012, 0.10], [0, -1.862, 0.47], bev=0.004), cbox(call, "PlateR", [0.42, 0.012, 0.10], [0, 1.862, 0.47], bev=0.004)]
    flat(call, "PlateWhite", [0.90, 0.90, 0.86], 0.45, to=plates)
    P += plates
    # lamps: lens in a chrome surround
    lamps, bez, tails, amber = [], [], [], []
    for s, t in ((-1, "R"), (1, "L")):
        bez.append(cbox(call, "HeadBezel" + t, [0.36, 0.05, 0.16], [s * 0.565, -1.775, 0.635], bev=0.03, seg=4))
        lamps.append(cbox(call, "Headlight" + t, [0.30, 0.05, 0.115], [s * 0.565, -1.79, 0.635], bev=0.024, seg=4))
        amber.append(cbox(call, "Indicator" + t, [0.10, 0.03, 0.045], [s * 0.66, -1.845, 0.44], bev=0.01))
        tails.append(cbox(call, "Taillight" + t, [0.24, 0.05, 0.20], [s * 0.60, 1.78, 0.74], bev=0.025, seg=4))
        amber.append(cbox(call, "RearIndicator" + t, [0.20, 0.052, 0.045], [s * 0.60, 1.781, 0.70], bev=0.008))
        # mirror: housing on a stalk with a glass face
        cbox(call, "MirrorArm" + t, [0.10, 0.05, 0.03], [s * 0.76, -0.62, 0.955], bev=0.008)
        cbox(call, "Mirror" + t, [0.07, 0.11, 0.105], [s * 0.835, -0.63, 0.99], bev=0.025, seg=4)
        cbox(call, "MirrorGlass" + t, [0.058, 0.004, 0.082], [s * 0.835, -0.574, 0.99])
        call("join_objects", objects=["Mirror" + t, "MirrorArm" + t], name="Mirror" + t)
        cbox(call, "Handle" + t + "F", [0.012, 0.13, 0.028], [s * 0.798, 0.20, 0.80], bev=0.005)
        cbox(call, "Handle" + t + "R", [0.012, 0.13, 0.028], [s * 0.798, 0.90, 0.81], bev=0.005)
        P += ["Mirror" + t, "MirrorGlass" + t, "Handle" + t + "F", "Handle" + t + "R"]
    P += lamps + bez + tails + amber
    look(call, "CarRed", "car_paint", ["MirrorL", "MirrorR"], color=[0.72, 0.045, 0.04], size=3.6)
    look(call, "Chrome", "chrome", bez + ["HandleLF", "HandleLR", "HandleRF", "HandleRR", "MirrorGlassL", "MirrorGlassR"], size=1.0)
    flat(call, "HeadlightLens", [0.95, 0.95, 0.90], 0.08, to=lamps, emission_color=[1.0, 0.96, 0.85], emission_strength=0.25)
    flat(call, "TailRed", [0.70, 0.02, 0.02], 0.15, to=tails, emission_color=[1.0, 0.04, 0.03], emission_strength=0.15)
    flat(call, "Amber", [1.0, 0.50, 0.05], 0.2, to=amber, emission_color=[1.0, 0.45, 0.05], emission_strength=0.12)
    # wipers, aerial, exhaust, badge
    for s in (-1, 1):
        P.append(cbox(call, "Wiper%d" % (s + 1), [0.44, 0.012, 0.012], [s * 0.26 - 0.05, -0.705, 0.955], rot=(0, 0, 0)))
    P.append(cyl(call, "Aerial", [0.008, 0.008, 0.20], [0.45, 0.95, 1.585], rot=(-18, 0, 0), segments=8))
    P.append(cyl(call, "Exhaust", [0.06, 0.06, 0.14], [-0.42, 1.80, 0.27], rot=(90, 0, 0), segments=20))
    look(call, "TrimBlack", "plastic", ["Wiper0", "Wiper2", "Aerial"], color=[0.045, 0.045, 0.05], size=3.6, roughness_offset=0.15)
    look(call, "ExhaustSteel", "brushed_metal", ["Exhaust"], size=0.2)
    shot(call, run, P, prefix="Car", azimuth_deg=-36, elevation_deg=11, lens=85, style="light")


# ------------------------------------------------------------------------------------------------ 06 truck from references
def build_reference_truck(call, run, brief):
    call("guide", topic="reference")
    for view in ("front", "right", "top"):
        call("reference_load", filepath=os.path.join(brief, view + ".png"), axis=view)
    call("reference_calibrate", reference="Ref_right", target_length=0.21)
    call("reference_calibrate", reference="Ref_front", target_length=0.21)
    call("reference_calibrate", reference="Ref_top", target_length=0.30)
    # block-out: each part takes its real outline from the side reference
    T = dict(method="extrude", reference="Ref_right")
    call("create_profile_mesh", name="Cab", depth=0.11, region=[-0.16, 0.0608, -0.0598, 0.16], **T)
    call("create_profile_mesh", name="Cargo", depth=0.12, region=[-0.0405, 0.0608, 0.16, 0.17], **T)
    call("create_profile_mesh", name="Chassis", depth=0.10, region=[-0.16, 0.029, 0.16, 0.0608], **T)
    call("create_profile_mesh", name="Stack", depth=0.016, region=[-0.0598, 0.0608, -0.0405, 0.22], location=[0.04, 0, 0], **T)
    wheels = []
    for i, (x, y) in enumerate([(-0.06, -0.10), (0.06, -0.10), (-0.06, 0.09), (0.06, 0.09)]):
        n = "Wheel%d" % i
        call("create_wheel", name=n, radius=0.03, width=0.025, location=[x, y, 0.03], axis="x", facing="+" if x > 0 else "-", style="disc", rim_ratio=0.56,
             tread_blocks=22, lug_nuts=6, segments=40, rim_material="chrome")
        wheels.append(n)
    for v in ("right", "front", "top"):
        call("silhouette_compare", reference="Ref_" + v, label="block-out")
    # shaping: generous rounded edges, like a moulded toy
    bevel(call, "Cab", 0.0025, 3)
    bevel(call, "Cargo", 0.004, 3)
    bevel(call, "Chassis", 0.003, 2)
    bevel(call, "Stack", 0.002, 2)
    look(call, "ToyRed", "car_paint", ["Cab"], color=[0.78, 0.09, 0.06], size=0.3)
    look(call, "ToyBlue", "painted_metal", ["Cargo"], color=[0.12, 0.28, 0.62], size=0.3)
    look(call, "ChassisGrey", "plastic", ["Chassis"], color=[0.13, 0.13, 0.145], size=0.3, roughness_offset=0.1)
    look(call, "StackChrome", "chrome", ["Stack"], size=0.3)
    call("material_preset", name="Glass", preset="glass", size=0.3)
    call("material_preset", name="GrilleDark", preset="plastic", color=[0.04, 0.04, 0.045], size=0.3)
    call("material_preset", name="TrimChrome", preset="chrome", size=0.3)
    flat(call, "LampYellow", [1.0, 0.93, 0.70], 0.1, emission_color=[1.0, 0.9, 0.6], emission_strength=0.3)
    flat(call, "LampRed", [0.75, 0.03, 0.03], 0.15, emission_color=[1.0, 0.05, 0.03], emission_strength=0.15)
    # details cut into the parts as real geometry
    for side in ("right", "left"):
        call("cut_details", object="Cab", view=side, shapes=[
            {"kind": "groove", "rect": [-0.118, 0.066, -0.068, 0.146], "depth": 0.0014, "width": 0.0014, "corner_radius": 0.004},
            {"kind": "recess", "points": [[-0.137, 0.111], [-0.120, 0.139], [-0.074, 0.139], [-0.074, 0.111]], "depth": 0.003, "material": "Glass"}])
        call("cut_details", object="Cargo", view=side, shapes=[
            {"kind": "recess", "rect": [-0.030 + 0.0335 * i, 0.070, -0.004 + 0.0335 * i, 0.150], "depth": 0.0022, "corner_radius": 0.003} for i in range(5)])
    call("cut_details", object="Cab", view="front", shapes=[
        {"kind": "recess", "rect": [-0.046, 0.110, 0.046, 0.145], "depth": 0.003, "material": "Glass", "corner_radius": 0.005},
        {"kind": "recess", "rect": [-0.024, 0.068, 0.024, 0.094], "depth": 0.003, "material": "GrilleDark", "corner_radius": 0.003}])
    call("cut_details", object="Cargo", view="back", shapes=[
        {"kind": "groove", "rect": [-0.053, 0.067, -0.0015, 0.152], "depth": 0.0016, "width": 0.0016, "corner_radius": 0.003},
        {"kind": "groove", "rect": [0.0015, 0.067, 0.053, 0.152], "depth": 0.0016, "width": 0.0016, "corner_radius": 0.003}])
    call("cut_details", object="Cargo", view="top", shapes=[{"kind": "recess", "rect": [-0.048, -0.030 + 0.028 * i, 0.048, -0.012 + 0.028 * i], "depth": 0.0018, "corner_radius": 0.003} for i in range(6)])
    for name in ("Cab", "Cargo"):
        call("shade", object=name, mode="auto", angle_deg=35, weighted_normals=True)
    # small fitted parts, all inside the outline of the references
    X = []
    fy = -0.15
    for s, t in ((-1, "R"), (1, "L")):
        lathe(call, "Lamp" + t, [[0, 0], [0.0085, 0], [0.0085, 0.0012], [0.006, 0.0024], [0, 0.0027]], [s * 0.038, fy + 0.0004, 0.079], rot=(90, 0, 0), segments=24)
        call("create_primitive", type="torus", name="LampRing" + t, dimensions=[0.0215, 0.0215, 0.0032], location=[s * 0.038, fy - 0.0004, 0.079], rotation_deg=[90, 0, 0], origin="center", segments=32, rings=10)
        call("apply_transforms", object="LampRing" + t, location=False, rotation=True, scale=True)
        call("shade", object="LampRing" + t, mode="smooth")
        cbox(call, "DoorHandle" + t, [0.0016, 0.012, 0.003], [s * 0.0553, -0.079, 0.100], bev=0.0006)
        cbox(call, "Step" + t, [0.004, 0.034, 0.004], [s * 0.052, -0.095, 0.0625], bev=0.001)
        cbox(call, "TailLamp" + t, [0.012, 0.0016, 0.007], [s * 0.040, 0.1503, 0.047], bev=0.0006)
        call("material_assign", object="Lamp" + t, material="LampYellow")
        call("material_assign", object="TailLamp" + t, material="LampRed")
        for n in ("LampRing" + t, "DoorHandle" + t, "Step" + t):
            call("material_assign", object=n, material="TrimChrome")
        X += ["Lamp" + t, "LampRing" + t, "DoorHandle" + t, "Step" + t, "TailLamp" + t]
    for i in range(4):
        X.append(cbox(call, "GrilleBar%d" % i, [0.044, 0.0014, 0.0022], [0, fy + 0.0016, 0.0725 + 0.0058 * i]))
        call("material_assign", object="GrilleBar%d" % i, material="TrimChrome")
    X.append(cbox(call, "Bumper", [0.104, 0.0035, 0.011], [0, fy - 0.0008, 0.046], bev=0.0015))
    call("material_assign", object="Bumper", material="TrimChrome")
    X.append(cbox(call, "RearBar", [0.10, 0.003, 0.006], [0, 0.1500, 0.036], bev=0.001))
    call("material_assign", object="RearBar", material="GrilleDark")
    for i, x in enumerate((-0.012, 0.012)):
        X.append(cbox(call, "DoorLatch%d" % i, [0.003, 0.0018, 0.022], [x, 0.1410, 0.108], bev=0.0006))
        call("material_assign", object="DoorLatch%d" % i, material="TrimChrome")
    for v in ("right", "front", "top"):
        call("silhouette_compare", reference="Ref_" + v, label="finish")
    for r in ("Ref_front", "Ref_right", "Ref_top"):
        call("reference_remove", reference=r)
    shot(call, run, ["Chassis", "Cab", "Cargo", "Stack"] + wheels + X, prefix="Truck", azimuth_deg=-38, elevation_deg=16, lens=85)


# ------------------------------------------------------------------------------------------------ 07 PBR barrel
def build_pbr_barrel(call, run, brief):
    call("guide", topic="pbr")
    H, N = 0.9, 18
    hoops = [(0.045, 0.105), (0.235, 0.285), (0.615, 0.665), (0.795, 0.855)]

    def r(z):
        return 0.236 + 0.064 * math.sin(math.pi * (0.08 + 0.84 * z / H))

    inset, lip = 0.028, 0.024                           # the heads sit below the ends of the staves
    low = [[0, inset], [r(0) - lip, inset], [r(0) - lip, 0.0]] + [[r(H * i / 12.0), H * i / 12.0] for i in range(13)] + [[r(H) - lip, H], [r(H) - lip, H - inset], [0, H - inset]]
    call("create_profile_mesh", method="lathe", name="Barrel", points=low, segments=36)
    call("shade", object="Barrel", mode="auto", angle_deg=50)
    # high-poly: raised hoops with rounded edges, sunk gaps between the staves, planks across the heads, rivets
    hi = [[0, inset], [r(0) - lip, inset], [r(0) - lip, 0.0]]
    for i in range(181):
        z = H * i / 180.0
        bump = 0.0
        for a, b in hoops:
            if a <= z <= b:
                edge = min(z - a, b - z)
                bump = 0.012 * min(1.0, edge / 0.006) ** 0.5
        hi.append([r(z) + bump, z])
    hi += [[r(H) - lip, H], [r(H) - lip, H - inset], [0, H - inset]]
    call("create_profile_mesh", method="lathe", name="BarrelHigh", points=hi, segments=216)
    for k in range(N):
        a = 2 * math.pi * (k + 0.5) / N
        pts = [[(r(z) + 0.002) * math.cos(a), (r(z) + 0.002) * math.sin(a), z] for z in [0.005 + 0.0445 * j for j in range(21)]]
        for _ in range(3):
            call("sculpt_stroke", object="BarrelHigh", brush="draw", direction="subtract", points=pts, radius=0.0065, strength=1.0, engine="numpy")
    call("shade", object="BarrelHigh", mode="smooth")
    high = ["BarrelHigh"]
    for hi_i, (a, b) in enumerate(hoops):
        zc = (a + b) / 2
        for j, da in enumerate((-0.07, 0.07)):
            ang = 0.4 + hi_i * 0.9 + da
            n = "Rivet%d_%d" % (hi_i, j)
            call("create_primitive", type="uv_sphere", name=n, dimensions=[0.022, 0.022, 0.012], origin="center", segments=16, rings=8,
                 location=[(r(zc) + 0.012) * math.cos(ang), (r(zc) + 0.012) * math.sin(ang), zc], rotation_deg=[0, 90, math.degrees(ang)])
            high.append(n)
    # colour: real wood grain baked to an image, each stave tinted a little differently, then worn iron hoops
    call("auto_uv", objects=["Barrel"], texture_size=2048)
    look(call, "BarrelOak", "wood", ["Barrel"], color=[0.47, 0.29, 0.14], scale=1.3)
    call("texture_bake", object="Barrel", type="color", size=2048, samples=4)
    call("pbr_create", object="Barrel", name="BarrelSet", size=2048, roughness=0.74, metallic=0.0)
    for k in range(N):
        a = 2 * math.pi * k / N
        tint = [0.50, 0.66, 0.84, 0.58, 0.92, 0.72][(k * 5) % 6]
        call("texture_fill", object="Barrel", color=[tint, tint * 0.96, tint * 0.90], where="normal_direction", direction=[math.cos(a), math.sin(a), 0],
             angle_deg=180.0 / N, blend="multiply", opacity=0.55, feather=1.0)
    call("texture_fill", object="Barrel", color=[0.62, 0.60, 0.56], where="normal_direction", direction=[0, 0, 1], angle_deg=20, blend="multiply", opacity=0.5, roughness=0.8)
    for x in (-0.16, -0.055, 0.05, 0.155):                # plank joints across the top head
        call("texture_fill", object="Barrel", color=[0.07, 0.04, 0.025], where="box", box_min=[x - 0.0025, -1, H - inset - 0.004], box_max=[x + 0.0025, 1, H - inset + 0.004],
             opacity=0.85, roughness=0.95, height=0.2)
    call("texture_fill", object="Barrel", color=[0.20, 0.12, 0.07], where="box", box_min=[-1, -1, -0.01], box_max=[1, 1, 0.03], opacity=0.45, noise=0.5, noise_scale=0.03)
    for a, b in hoops:
        call("texture_fill", object="Barrel", color=[0.36, 0.36, 0.38], where="box", box_min=[-1, -1, a], box_max=[1, 1, b], roughness=0.42, metallic=1.0, noise=0.35, noise_scale=0.012)
        call("texture_fill", object="Barrel", color=[0.30, 0.17, 0.09], where="box", box_min=[-1, -1, a], box_max=[1, 1, b], opacity=0.32, noise=1.0, noise_scale=0.035, roughness=0.6, metallic=1.0)
        # a dark line of grime where each hoop meets the wood
        for z0 in (a - 0.006, b):
            call("texture_fill", object="Barrel", color=[0.10, 0.06, 0.035], where="box", box_min=[-1, -1, z0], box_max=[1, 1, z0 + 0.006], opacity=0.6, roughness=0.9)
    call("texture_bake", object="Barrel", type="normal", high_poly=high, cage_extrusion=0.03, samples=8, strength=1.6, cavity=0.75)
    for n in high:
        call("delete_object", object=n)
    call("pbr_inspect", object="Barrel")
    call("texture_inspect", object="Barrel")
    shot(call, run, ["Barrel"], prefix="Barrel", elevation_deg=24, azimuth_deg=30, lens=85)


# ------------------------------------------------------------------------------------------------ 03 character
def build_character(call, run, brief):
    call("guide", topic="rigging")
    S = []

    def ball(name, dims, center, seg=12, rings=8):
        call("create_primitive", type="uv_sphere", name=name, dimensions=list(dims), location=list(center), origin="center", segments=seg, rings=rings)
        call("shade", object=name, mode="smooth")
        return name

    def limb(name, top, bottom, r_top, r_bot, seg=6):
        """A tapered limb segment between two points on a vertical line."""
        x, y, z0 = bottom
        h = top[2] - bottom[2]
        lathe(call, name, [[0, 0], [r_bot * 0.75, 0], [r_bot, h * 0.12], [r_top, h * 0.88], [r_top * 0.8, h], [0, h]], [x, y, z0], segments=seg, angle=60)
        return name

    # torso: a rounded, slightly pear-shaped body; hips in trouser colour, a belt between
    lathe(call, "Torso", [[0, 0], [0.10, 0], [0.128, 0.03], [0.135, 0.09], [0.125, 0.17], [0.115, 0.215], [0.085, 0.245], [0.045, 0.255], [0, 0.255]], [0, 0, 0.345], segments=12, angle=60)
    call("set_transform", object="Torso", scale=[1.0, 0.72, 1.0])
    call("apply_transforms", object="Torso", location=False, rotation=False, scale=True)
    lathe(call, "Hips", [[0, 0], [0.085, 0], [0.122, 0.03], [0.130, 0.075], [0, 0.075]], [0, 0, 0.285], segments=12, angle=60)
    call("set_transform", object="Hips", scale=[1.0, 0.72, 1.0])
    call("apply_transforms", object="Hips", location=False, rotation=False, scale=True)
    lathe(call, "Belt", [[0.131, 0], [0.136, 0.004], [0.136, 0.022], [0.131, 0.026]], [0, 0, 0.345], segments=12, angle=60)
    call("set_transform", object="Belt", scale=[1.0, 0.72, 1.0])
    call("apply_transforms", object="Belt", location=False, rotation=False, scale=True)
    cbox(call, "Buckle", [0.035, 0.008, 0.028], [0, -0.099, 0.358])
    lathe(call, "Neck", [[0, 0], [0.04, 0], [0.036, 0.04], [0, 0.04]], [0, 0, 0.59], segments=8, angle=60)
    lathe(call, "Collar", [[0.040, 0], [0.058, 0.004], [0.050, 0.022], [0.038, 0.024]], [0, 0, 0.588], segments=10, angle=60)
    # big head: rounded, with ears, a nose, eyes with highlights, brows, a smile and a swept fringe
    ball("Head", [0.36, 0.33, 0.35], [0, 0, 0.79], seg=12, rings=8)
    for s, t in ((-1, "R"), (1, "L")):
        ball("Ear" + t, [0.035, 0.06, 0.085], [s * 0.178, 0.01, 0.775], seg=6, rings=5)
        ball("Eye" + t, [0.058, 0.02, 0.078], [s * 0.075, -0.158, 0.80], seg=8, rings=5)
        ball("Glint" + t, [0.016, 0.008, 0.02], [s * 0.075 + 0.012, -0.169, 0.818], seg=6, rings=4)
        cbox(call, "Brow" + t, [0.07, 0.012, 0.014], [s * 0.078, -0.158, 0.862], rot=(0, s * 10, 0))
        ball("Cheek" + t, [0.05, 0.012, 0.03], [s * 0.118, -0.142, 0.745], seg=6, rings=4)
    ball("Nose", [0.04, 0.04, 0.035], [0, -0.172, 0.765], seg=6, rings=5)
    tube(call, "Mouth", [[-0.05, -0.158, 0.722], [-0.025, -0.166, 0.708], [0, -0.168, 0.704], [0.025, -0.166, 0.708], [0.05, -0.158, 0.722]], 0.006, res=1)
    ball("Hair", [0.385, 0.355, 0.24], [0, 0.012, 0.885], seg=12, rings=5)
    ball("HairBack", [0.375, 0.20, 0.30], [0, 0.085, 0.80], seg=10, rings=5)
    for i, (x, w, rz) in enumerate([(-0.11, 0.12, 14), (0.0, 0.14, -4), (0.115, 0.12, -18)]):
        ball("Fringe%d" % i, [w, 0.07, 0.10], [x, -0.142, 0.925 - abs(x) * 0.25], seg=6, rings=5)
    # arms: upper and lower arm with a cuff and a mitten hand; legs: thigh, shin, a rounded shoe with a sole
    for s, t in ((-1, "R"), (1, "L")):
        ax = s * 0.175
        ball("Shoulder" + t, [0.095, 0.095, 0.09], [ax, 0, 0.555], seg=6, rings=4)
        limb("UpperArm" + t, [ax, 0, 0.555], [ax, 0, 0.435], 0.042, 0.036)
        limb("LowerArm" + t, [ax, 0, 0.44], [ax, 0, 0.325], 0.036, 0.030)
        lathe(call, "Cuff" + t, [[0.040, 0], [0.044, 0.004], [0.044, 0.020], [0.040, 0.024]], [ax, 0, 0.430], segments=8, angle=60)
        ball("Hand" + t, [0.07, 0.08, 0.085], [ax, -0.004, 0.292], seg=6, rings=5)
        ball("Thumb" + t, [0.026, 0.03, 0.04], [ax - s * 0.012, -0.04, 0.305], seg=6, rings=4)
        lx = s * 0.068
        limb("Thigh" + t, [lx, 0, 0.30], [lx, 0, 0.165], 0.058, 0.048)
        limb("Shin" + t, [lx, 0, 0.17], [lx, 0, 0.05], 0.048, 0.042)
        ball("Shoe" + t, [0.105, 0.20, 0.085], [lx, -0.035, 0.0425], seg=8, rings=5)
    # shirt details
    for i in range(3):
        ball("Button%d" % i, [0.018, 0.01, 0.018], [0, -0.094 + 0.004 * i, 0.42 + 0.055 * i], seg=6, rings=4)
    names = {
        "Skin": ["Head", "Neck", "Nose", "EarL", "EarR", "HandL", "HandR", "ThumbL", "ThumbR"],
        "ShirtBlue": ["Torso", "ShoulderL", "ShoulderR", "UpperArmL", "UpperArmR", "LowerArmL", "LowerArmR"],
        "ShirtTrim": ["Collar", "CuffL", "CuffR", "Button0", "Button1", "Button2", "GlintL", "GlintR"],
        "TrousersBrown": ["Hips", "ThighL", "ThighR", "ShinL", "ShinR"],
        "BeltLeather": ["Belt"],
        "BuckleGold": ["Buckle"],
        "HairBrown": ["Hair", "HairBack", "Fringe0", "Fringe1", "Fringe2", "BrowL", "BrowR"],
        "EyeDark": ["EyeL", "EyeR", "Mouth"],
        "CheekPink": ["CheekL", "CheekR"],
        "ShoeRed": ["ShoeL", "ShoeR"],
    }
    cols = {"Skin": ([0.96, 0.76, 0.60], 0.6), "ShirtBlue": ([0.13, 0.36, 0.82], 0.7), "ShirtTrim": ([0.93, 0.94, 0.96], 0.6), "TrousersBrown": ([0.40, 0.25, 0.12], 0.8),
            "BeltLeather": ([0.14, 0.08, 0.04], 0.5), "BuckleGold": ([0.85, 0.65, 0.2], 0.3), "HairBrown": ([0.22, 0.11, 0.05], 0.65),
            "EyeDark": ([0.05, 0.035, 0.03], 0.3), "CheekPink": ([0.97, 0.60, 0.52], 0.6), "ShoeRed": ([0.72, 0.12, 0.10], 0.45)}
    for m, objs in names.items():
        flat(call, m, cols[m][0], cols[m][1], to=objs)
        S += objs
    call("join_objects", objects=["Torso"] + [o for o in S if o != "Torso"], name="Character")
    B = [{"name": "Hips", "head": [0, 0, 0.30], "tail": [0, 0, 0.45]},
         {"name": "Spine", "head": [0, 0, 0.45], "tail": [0, 0, 0.60], "parent": "Hips", "connect": True},
         {"name": "Head", "head": [0, 0, 0.60], "tail": [0, 0, 0.98], "parent": "Spine", "connect": True}]
    for s, t in ((1, "L"), (-1, "R")):
        B += [{"name": "UpperArm." + t, "head": [s * 0.175, 0, 0.555], "tail": [s * 0.175, 0, 0.437], "parent": "Spine"},
              {"name": "LowerArm." + t, "head": [s * 0.175, 0, 0.437], "tail": [s * 0.175, 0, 0.26], "parent": "UpperArm." + t, "connect": True},
              {"name": "Thigh." + t, "head": [s * 0.068, 0, 0.30], "tail": [s * 0.068, 0, 0.168], "parent": "Hips"},
              {"name": "Shin." + t, "head": [s * 0.068, 0, 0.168], "tail": [s * 0.068, 0, 0.01], "parent": "Thigh." + t, "connect": True}]
    call("armature_create", name="Rig", bones=B)
    call("armature_bind", object="Character", armature="Rig", method="parts")
    call("frame_set", frame=1, frame_start=1, frame_end=24, fps=24)
    call("walk_cycle", armature="Rig", cycle_frames=24, stride_deg=30, arm_swing_deg=30, knee_bend_deg=45, elbow_bend_deg=18)
    call("frame_set", frame=1)
    call("animation_contact_sheet", frames=[1, 4, 7, 10, 13, 19], objects=["Character"], view="right", filepath=os.path.join(run, "walk.png"))
    r = call("validate_mesh", object="Character")
    shot(call, run, ["Character"], prefix="Character", frame=4, azimuth_deg=32, elevation_deg=8, lens=85)


# ------------------------------------------------------------------------------------------------ 02 creature
def build_creature(call, run, brief):
    call("guide", topic="sculpting")
    S = dict(type="uv_sphere", segments=32, rings=16, origin="center")
    parts = [
        {"shape": "sphere", "center": [0, 0.05, 0.10], "size": [0.26, 0.30, 0.18]},                       # body
        {"shape": "sphere", "center": [0, -0.10, 0.105], "size": [0.245, 0.20, 0.15]},                    # head
        {"shape": "sphere", "center": [0.066, -0.135, 0.168], "size": 0.08, "mirror_x": True},            # eye sockets
        {"shape": "capsule", "start": [0.10, -0.08, 0.07], "end": [0.118, -0.115, 0.022], "radius": 0.027, "mirror_x": True},    # front legs
        {"shape": "sphere", "center": [0.124, -0.135, 0.014], "size": [0.06, 0.07, 0.026], "mirror_x": True},
        {"shape": "capsule", "start": [0.105, 0.145, 0.055], "end": [0.172, 0.02, 0.07], "radius": 0.046, "end_radius": 0.034, "mirror_x": True},   # thigh
        {"shape": "capsule", "start": [0.176, 0.02, 0.045], "end": [0.158, 0.125, 0.024], "radius": 0.026, "mirror_x": True},                        # shin, folded back
        {"shape": "sphere", "center": [0.172, 0.03, 0.013], "size": [0.065, 0.09, 0.024], "mirror_x": True}]
    for dx, dy in ((-0.022, -0.03), (0.0, -0.04), (0.022, -0.03)):                                          # front toes
        parts.append({"shape": "capsule", "start": [0.124 + dx * 0.4, -0.145, 0.012], "end": [0.124 + dx * 1.6, -0.145 + dy * 1.35, 0.009], "radius": 0.011, "end_radius": 0.0085, "mirror_x": True})
    for dx, dy in ((-0.02, -0.05), (0.004, -0.062), (0.028, -0.052), (0.046, -0.03)):                       # back toes
        parts.append({"shape": "capsule", "start": [0.172 + dx * 0.4, 0.0, 0.012], "end": [0.172 + dx * 1.5, 0.0 + dy * 1.3, 0.009], "radius": 0.011, "end_radius": 0.008, "mirror_x": True})
    call("blob_blockout", name="Toad", smooth=5, voxel_size=0.0032, parts=parts)
    K = dict(object="Toad", engine="numpy", symmetry=["X"])
    for pts in ([[0.0, -0.06, 0.17], [0.09, -0.05, 0.12]], [[0.11, -0.02, 0.06], [0.12, 0.08, 0.10]]):
        call("sculpt_stroke", brush="smooth", points=pts, radius=0.05, strength=0.7, **K)
    # brow ridges and eyelids
    brow = [[0.026 + 0.015 * i, -0.176 + 0.008 * i, 0.196 - 0.0035 * i] for i in range(7)]
    for _ in range(2):
        call("sculpt_stroke", brush="draw", points=brow, radius=0.019, strength=0.9, **K)
    call("sculpt_stroke", brush="crease", direction="subtract", points=[[0.03 + 0.014 * i, -0.19 + 0.006 * i, 0.176 - 0.002 * i] for i in range(6)], radius=0.008, strength=0.6, **K)
    # a wide mouth: a deep line round the front of the head, with a raised lip above it
    mouth = [[0.123 * math.sin(a), -0.10 - 0.101 * math.cos(a), 0.088 + 0.012 * (a / 1.25) ** 2] for a in [i * 0.125 for i in range(0, 11)]]
    for _ in range(4):
        call("sculpt_stroke", brush="draw", direction="subtract", points=mouth, radius=0.007, strength=1.0, **K)
    lip = [[p[0] * 1.01, p[1] - 0.001, p[2] + 0.013] for p in mouth]
    call("sculpt_stroke", brush="draw", points=lip, radius=0.011, strength=0.5, **K)
    for x in (0.018,):                                                                                    # nostrils
        call("sculpt_stroke", brush="draw", direction="subtract", points=[[x, -0.197, 0.118], [x + 0.003, -0.196, 0.121]], radius=0.0055, strength=1.0, **K)
    # warts over the back and thighs, in three sizes
    warts = [(0.04, 0.02, 0.19), (0.08, 0.08, 0.175), (0.03, 0.12, 0.18), (0.07, -0.01, 0.185), (0.035, 0.07, 0.19), (0.10, 0.04, 0.165), (0.015, 0.16, 0.16),
             (0.06, 0.14, 0.16), (0.10, 0.10, 0.15), (0.11, -0.01, 0.16), (0.02, -0.03, 0.19), (0.065, 0.045, 0.185), (0.012, 0.045, 0.192), (0.05, 0.10, 0.182),
             (0.09, 0.135, 0.135), (0.035, 0.175, 0.135), (0.125, 0.06, 0.135), (0.15, 0.09, 0.105), (0.165, 0.05, 0.10), (0.14, 0.12, 0.085), (0.05, -0.06, 0.178),
             (0.015, -0.085, 0.178), (0.09, -0.045, 0.165), (0.0, 0.10, 0.19), (0.0, 0.0, 0.192)]
    for i, (x, y, z) in enumerate(warts):
        call("sculpt_stroke", brush="draw", points=[[x, y, z]], radius=0.008 + 0.004 * (i % 3), strength=0.95, **K)
    call("sculpt_stroke", brush="inflate", points=[[0.0, -0.17, 0.05], [0.0, -0.19, 0.06]], radius=0.05, strength=0.4, object="Toad", engine="numpy")   # throat pouch
    eyes = []
    for sx, tag in ((-1, "R"), (1, "L")):
        call("create_primitive", name="Eye" + tag, dimensions=[0.058, 0.058, 0.058], location=[sx * 0.069, -0.151, 0.168], **S)
        call("create_primitive", name="Pupil" + tag, dimensions=[0.012, 0.034, 0.02], location=[sx * 0.0855, -0.1717, 0.1735], rotation_deg=[0, 0, -51.3 if sx > 0 else -128.7], **S)
        call("shade", object="Eye" + tag, mode="smooth")
        call("shade", object="Pupil" + tag, mode="smooth")
        eyes += ["Eye" + tag, "Pupil" + tag]
    call("retopologize", object="Toad", target_faces=14000, symmetry=True, texture_size=2048)
    call("pbr_create", object="Toad", name="ToadSkin", size=2048, color=[0.27, 0.46, 0.15], roughness=0.38)
    # pale belly blending up into a green back, darker mottling on top, lighter warty flecks, dark lips and toes
    call("texture_fill", object="Toad", color=[0.84, 0.82, 0.58], color_b=[0.26, 0.45, 0.14], gradient_axis="z", gradient_range=[0.02, 0.105], roughness=0.42)
    call("texture_fill", object="Toad", color=[0.11, 0.24, 0.07], where="normal_direction", direction=[0, 0, 1], angle_deg=62, opacity=0.6, noise=0.8, noise_scale=0.03)
    call("texture_fill", object="Toad", color=[0.50, 0.58, 0.20], where="normal_direction", direction=[0, 0, 1], angle_deg=50, opacity=0.35, noise=1.0, noise_scale=0.009)
    call("texture_fill", object="Toad", color=[0.16, 0.10, 0.05], where="box", box_min=[-0.14, -0.215, 0.080], box_max=[0.14, -0.06, 0.094], opacity=0.55, feather=6)
    look(call, "ToadEye", "ceramic", ["EyeL", "EyeR"], color=[0.86, 0.60, 0.12])
    flat(call, "PupilBlack", [0.01, 0.01, 0.01], 0.08, to=["PupilL", "PupilR"])
    shot(call, run, ["Toad"] + eyes, prefix="Toad", azimuth_deg=38, elevation_deg=20, lens=85)
