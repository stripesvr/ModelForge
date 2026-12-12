"""The strong-model builds: the tool calls the strongest model chose for each brief, kept as code so every loop can
re-run them against the changed add-on. Only typed tools are used (no execute_python). When a loop adds a better
tool or default, the build is updated to use it, and the run folder keeps the calls that were made (calls.jsonl).
"""
import math
import os


def mat(call, name, rgb, rough=0.5, metal=0.0, to=(), **kw):
    call("material_create", name=name, base_color=list(rgb) + [1.0], roughness=rough, metallic=metal, **kw)
    for o in to:
        call("material_assign", object=o, material=name)


def bevel(call, obj, width, segments=2):
    call("bevel_hard_edges", objects=[obj], width=width, segments=segments)


def box(call, name, dims, loc, **kw):
    call("create_primitive", type="cube", name=name, dimensions=list(dims), location=list(loc), **kw)


def cyl(call, name, dims, loc, rot=(0, 0, 0), segments=32):
    call("create_primitive", type="cylinder", name=name, dimensions=list(dims), location=list(loc), rotation_deg=list(rot), origin="center", segments=segments)
    call("apply_transforms", object=name, location=False, rotation=True, scale=True)
    call("shade", object=name, mode="auto", angle_deg=30)


def shot(call, run, objs, size, lens=70, prefix="Part", **kw):
    call("finalize_asset", objects=objs, name_prefix=prefix)
    call("studio_shot", objects=objs, filepath=os.path.join(run, "beauty.png"), lens=lens, **kw)


# ------------------------------------------------------------------------------------------------ 01 radio
def build_radio(call, run, brief):
    call("guide", topic="start")
    box(call, "Body", [0.30, 0.12, 0.17], [0, 0, 0.012])
    bevel(call, "Body", 0.012, 3)
    box(call, "Grille", [0.13, 0.006, 0.11], [-0.065, -0.061, 0.04])
    slats = []
    for i in range(7):
        n = "Slat%d" % i
        box(call, n, [0.122, 0.008, 0.005], [-0.065, -0.064, 0.05 + i * 0.014])
        slats.append(n)
    cyl(call, "Dial", [0.085, 0.085, 0.008], [0.075, -0.063, 0.118], rot=(90, 0, 0), segments=48)
    cyl(call, "DialRing", [0.095, 0.095, 0.005], [0.075, -0.061, 0.118], rot=(90, 0, 0), segments=48)
    box(call, "Needle", [0.003, 0.003, 0.036], [0.075, -0.068, 0.118])
    box(call, "GrilleFrame", [0.142, 0.004, 0.122], [-0.065, -0.0605, 0.034])
    ticks = []
    for i in range(9):
        ang = math.radians(-120 + 30 * i)
        n = "Tick%d" % i
        box(call, n, [0.002, 0.002, 0.007], [0.075 + 0.034 * math.sin(ang), -0.0675, 0.118 + 0.034 * math.cos(ang) - 0.0035], rotation_deg=[0, math.degrees(ang), 0])
        call("apply_transforms", object=n, location=False, rotation=True, scale=True)
        ticks.append(n)
    box(call, "BackPanel", [0.26, 0.004, 0.13], [0, 0.0605, 0.032])
    box(call, "Badge", [0.05, 0.003, 0.012], [-0.065, -0.0612, 0.158])
    knobs = []
    for i, x in enumerate((0.045, 0.105)):
        n = "Knob%d" % i
        cyl(call, n, [0.028, 0.028, 0.018], [x, -0.068, 0.045], rot=(90, 0, 0), segments=24)
        knobs.append(n)
    box(call, "HandlePostL", [0.012, 0.012, 0.03], [-0.08, 0, 0.182])
    box(call, "HandlePostR", [0.012, 0.012, 0.03], [0.08, 0, 0.182])
    box(call, "HandleBar", [0.172, 0.014, 0.012], [0, 0, 0.21])
    call("join_objects", objects=["HandleBar", "HandlePostL", "HandlePostR"], name="Handle")
    bevel(call, "Handle", 0.003, 2)
    feet = []
    for i, (x, y) in enumerate([(-0.12, -0.04), (0.12, -0.04), (-0.12, 0.04), (0.12, 0.04)]):
        n = "Foot%d" % i
        call("create_primitive", type="cylinder", name=n, dimensions=[0.022, 0.022, 0.012], location=[x, y, 0], segments=16)
        feet.append(n)
    mat(call, "BodyCream", [0.93, 0.87, 0.72], 0.35, to=["Body"])
    mat(call, "Chrome", [0.85, 0.85, 0.86], 0.15, 1.0, to=["DialRing", "Handle", "GrilleFrame", "Badge"] + slats)
    mat(call, "BackBrown", [0.30, 0.20, 0.12], 0.8, to=["BackPanel"])
    mat(call, "GrilleDark", [0.06, 0.05, 0.05], 0.8, to=["Grille"])
    mat(call, "DialFace", [0.95, 0.93, 0.85], 0.4, to=["Dial"])
    mat(call, "KnobBrown", [0.25, 0.13, 0.07], 0.3, to=knobs + ["Needle"] + ticks)
    mat(call, "Rubber", [0.03, 0.03, 0.03], 0.9, to=feet)
    parts = ["Body", "Grille", "GrilleFrame", "BackPanel", "Badge", "Dial", "DialRing", "Needle", "Handle"] + slats + knobs + feet + ticks
    for k in knobs:
        bevel(call, k, 0.002, 2)
    shot(call, run, parts, 0.3, prefix="Radio")


# ------------------------------------------------------------------------------------------------ 02 creature
def build_creature(call, run, brief):
    call("guide", topic="sculpting")
    S = dict(type="uv_sphere", segments=32, rings=16)
    call("blob_blockout", name="Toad", smooth=6, parts=[
        {"shape": "sphere", "center": [0, 0.05, 0.10], "size": [0.26, 0.30, 0.18]},
        {"shape": "sphere", "center": [0, -0.10, 0.105], "size": [0.24, 0.20, 0.15]},
        {"shape": "sphere", "center": [0.065, -0.135, 0.165], "size": 0.075, "mirror_x": True},
        {"shape": "capsule", "start": [0.10, -0.08, 0.07], "end": [0.115, -0.11, 0.02], "radius": 0.028, "mirror_x": True},
        {"shape": "sphere", "center": [0.125, -0.135, 0.014], "size": [0.075, 0.10, 0.028], "mirror_x": True},
        {"shape": "capsule", "start": [0.11, 0.14, 0.06], "end": [0.165, 0.03, 0.065], "radius": 0.045, "end_radius": 0.035, "mirror_x": True},
        {"shape": "capsule", "start": [0.165, 0.03, 0.045], "end": [0.15, 0.12, 0.025], "radius": 0.028, "mirror_x": True},
        {"shape": "sphere", "center": [0.17, 0.01, 0.014], "size": [0.08, 0.13, 0.028], "mirror_x": True}])
    sym = ["X"]
    K = dict(object="Toad", engine="numpy", symmetry=sym)
    # soften the joins, then secondary forms
    for pts in ([[0.0, -0.06, 0.17], [0.09, -0.05, 0.12]], [[0.11, -0.02, 0.06], [0.12, 0.08, 0.10]], [[0.08, -0.10, 0.08], [0.10, -0.08, 0.03]]):
        call("sculpt_stroke", brush="smooth", points=pts, radius=0.05, strength=0.8, **K)
    brow = [[0.03 + 0.014 * i, -0.17 + 0.006 * i, 0.193 - 0.003 * i] for i in range(6)]
    call("sculpt_stroke", brush="draw", points=brow, radius=0.02, strength=0.9, **K)
    mouth = [[0.118 * math.sin(t), -0.10 - 0.098 * math.cos(t), 0.088] for t in [i * 0.15 for i in range(0, 9)]]
    for _ in range(2):
        call("sculpt_stroke", brush="draw", direction="subtract", points=mouth, radius=0.009, strength=0.9, **K)
    call("sculpt_stroke", brush="draw", points=[[0.02, -0.197, 0.11], [0.0, -0.2, 0.11]], radius=0.006, strength=0.5, direction="subtract", **K)
    for i, (x, y, z) in enumerate([(0.04, 0.02, 0.19), (0.08, 0.08, 0.175), (0.03, 0.12, 0.18), (0.07, -0.01, 0.185), (0.035, 0.07, 0.19), (0.10, 0.04, 0.165),
                                   (0.015, 0.16, 0.16), (0.06, 0.14, 0.16), (0.10, 0.10, 0.15), (0.11, -0.01, 0.16), (0.02, -0.03, 0.19), (0.065, 0.045, 0.185)]):
        call("sculpt_stroke", brush="draw", points=[[x, y, z]], radius=0.011 + 0.003 * (i % 3), strength=0.9, **K)
    call("sculpt_stroke", brush="inflate", points=[[0.0, -0.17, 0.05], [0.0, -0.19, 0.06]], radius=0.05, strength=0.4, object="Toad", engine="numpy")
    eyes = []
    for sx, tag in ((-1, "R"), (1, "L")):
        call("create_primitive", name="Eye" + tag, dimensions=[0.056, 0.056, 0.056], location=[sx * 0.068, -0.15, 0.139], **S)
        call("create_primitive", name="Pupil" + tag, dimensions=[0.022, 0.012, 0.034], location=[sx * 0.078, -0.176, 0.152], **S)
        call("shade", object="Eye" + tag, mode="smooth")
        call("shade", object="Pupil" + tag, mode="smooth")
        eyes += ["Eye" + tag, "Pupil" + tag]
    call("retopologize", object="Toad", target_faces=6000, symmetry=True, texture_size=1024)
    call("pbr_create", object="Toad", name="ToadSkin", size=1024, color=[0.25, 0.45, 0.14], roughness=0.45)
    # belly to back as a soft gradient up the body, then darker mottling on top
    call("texture_fill", object="Toad", color=[0.80, 0.80, 0.56], color_b=[0.24, 0.44, 0.13], gradient_axis="z", gradient_range=[0.02, 0.10], roughness=0.5)
    call("texture_fill", object="Toad", color=[0.13, 0.27, 0.08], where="normal_direction", direction=[0, 0, 1], angle_deg=55, opacity=0.55, noise=0.7, noise_scale=0.025)
    mat(call, "EyeYellow", [0.9, 0.7, 0.15], 0.15, to=["EyeL", "EyeR"])
    mat(call, "PupilBlack", [0.02, 0.02, 0.02], 0.1, to=["PupilL", "PupilR"])
    shot(call, run, ["Toad"] + eyes, 0.4, prefix="Toad", azimuth_deg=40, elevation_deg=22)


# ------------------------------------------------------------------------------------------------ 03 character
def build_character(call, run, brief):
    call("guide", topic="rigging")
    box(call, "Torso", [0.30, 0.18, 0.30], [0, 0, 0.30])
    box(call, "Head", [0.36, 0.32, 0.38], [0, 0, 0.62])
    box(call, "LegL", [0.12, 0.14, 0.30], [0.08, 0, 0])
    box(call, "LegR", [0.12, 0.14, 0.30], [-0.08, 0, 0])
    box(call, "ArmL", [0.09, 0.10, 0.28], [0.20, 0, 0.31])
    box(call, "ArmR", [0.09, 0.10, 0.28], [-0.20, 0, 0.31])
    for n in ("LegL", "LegR", "ArmL", "ArmR", "Torso"):
        call("select_elements", object=n, by="all")
        call("edit_subdivide", object=n, cuts=2)
    bevel(call, "Head", 0.04, 1)
    box(call, "Hair", [0.38, 0.34, 0.12], [0, 0.01, 0.89])
    box(call, "HairBack", [0.38, 0.06, 0.22], [0, 0.15, 0.70])
    box(call, "EyeL", [0.045, 0.02, 0.06], [0.085, -0.16, 0.79])
    box(call, "EyeR", [0.045, 0.02, 0.06], [-0.085, -0.16, 0.79])
    box(call, "Mouth", [0.09, 0.02, 0.018], [0, -0.16, 0.70])
    box(call, "ShoeL", [0.13, 0.20, 0.06], [0.08, -0.025, 0])
    box(call, "ShoeR", [0.13, 0.20, 0.06], [-0.08, -0.025, 0])
    box(call, "SleeveL", [0.10, 0.11, 0.12], [0.20, 0, 0.475])
    box(call, "SleeveR", [0.10, 0.11, 0.12], [-0.20, 0, 0.475])
    mat(call, "Skin", [0.95, 0.76, 0.60], 0.6, to=["Head", "ArmL", "ArmR"])
    mat(call, "ShirtBlue", [0.15, 0.35, 0.80], 0.7, to=["Torso", "SleeveL", "SleeveR"])
    mat(call, "TrousersBrown", [0.36, 0.22, 0.10], 0.8, to=["LegL", "LegR"])
    mat(call, "HairDark", [0.16, 0.09, 0.05], 0.7, to=["Hair", "HairBack"])
    mat(call, "FaceDark", [0.05, 0.04, 0.04], 0.4, to=["EyeL", "EyeR", "Mouth"])
    mat(call, "ShoeBlack", [0.06, 0.06, 0.07], 0.5, to=["ShoeL", "ShoeR"])
    call("join_objects", objects=["Torso", "Head", "LegL", "LegR", "ArmL", "ArmR", "Hair", "HairBack", "EyeL", "EyeR", "Mouth", "ShoeL", "ShoeR", "SleeveL", "SleeveR"],
         name="Character")
    B = [{"name": "Hips", "head": [0, 0, 0.30], "tail": [0, 0, 0.45]},
         {"name": "Spine", "head": [0, 0, 0.45], "tail": [0, 0, 0.60], "parent": "Hips", "connect": True},
         {"name": "Head", "head": [0, 0, 0.60], "tail": [0, 0, 0.98], "parent": "Spine", "connect": True}]
    for s, t in ((1, "L"), (-1, "R")):
        B += [{"name": "UpperArm." + t, "head": [s * 0.20, 0, 0.58], "tail": [s * 0.20, 0, 0.45], "parent": "Spine"},
              {"name": "LowerArm." + t, "head": [s * 0.20, 0, 0.45], "tail": [s * 0.20, 0, 0.31], "parent": "UpperArm." + t, "connect": True},
              {"name": "Thigh." + t, "head": [s * 0.08, 0, 0.30], "tail": [s * 0.08, 0, 0.16], "parent": "Hips"},
              {"name": "Shin." + t, "head": [s * 0.08, 0, 0.16], "tail": [s * 0.08, 0, 0.01], "parent": "Thigh." + t, "connect": True}]
    call("armature_create", name="Rig", bones=B)
    call("armature_bind", object="Character", armature="Rig", method="automatic")
    call("frame_set", frame=1, frame_start=1, frame_end=24, fps=24)
    w = call("walk_cycle", armature="Rig", cycle_frames=24, stride_deg=32, arm_swing_deg=28)
    call("frame_set", frame=1)
    call("animation_contact_sheet", frames=[1, 4, 7, 10, 13, 19], objects=["Character"], view="right", filepath=os.path.join(run, "walk.png"))
    shot(call, run, ["Character"], 1.0, prefix="Character", frame=4, azimuth_deg=40)


# ------------------------------------------------------------------------------------------------ 04 vehicle
def build_vehicle(call, run, brief):
    call("guide", topic="modeling")
    prof = [[-1.8, 0.35], [-1.8, 0.75], [-1.65, 0.85], [-0.7, 0.95], [-0.2, 1.45], [1.2, 1.5], [1.7, 1.0], [1.8, 0.8], [1.8, 0.35]]
    call("create_profile_mesh", method="extrude", name="CarBody", view="right", points=prof, depth=1.6)
    bevel(call, "CarBody", 0.07, 3)
    glass = [[-0.55, 1.0], [-0.17, 1.38], [1.12, 1.42], [1.45, 1.05]]
    call("create_profile_mesh", method="extrude", name="SideGlass", view="right", points=glass, depth=1.62)
    call("create_profile_mesh", method="extrude", name="Windscreen", view="right", depth=1.36,
         points=[[-0.665, 1.0], [-0.235, 1.43], [-0.215, 1.41], [-0.645, 0.98]])
    call("create_profile_mesh", method="extrude", name="RearGlass", view="right", depth=1.3,
         points=[[1.27, 1.445], [1.66, 1.055], [1.64, 1.035], [1.25, 1.425]])
    box(call, "BumperF", [1.5, 0.10, 0.16], [0, -1.80, 0.36])
    box(call, "BumperR", [1.5, 0.10, 0.16], [0, 1.80, 0.36])
    box(call, "Grille", [0.7, 0.04, 0.12], [0, -1.80, 0.60])
    wheels, hubs, wells = [], [], []
    for i, (x, y) in enumerate([(-0.72, -1.15), (0.72, -1.15), (-0.72, 1.15), (0.72, 1.15)]):
        cyl(call, "Wheel%d" % i, [0.64, 0.64, 0.22], [x, y, 0.32], rot=(0, 90, 0), segments=32)
        cyl(call, "Hub%d" % i, [0.36, 0.36, 0.24], [x, y, 0.32], rot=(0, 90, 0), segments=24)
        wheels.append("Wheel%d" % i)
        hubs.append("Hub%d" % i)
    for i, y in enumerate((-1.15, 1.15)):
        cyl(call, "WheelWell%d" % i, [0.80, 0.80, 1.9], [0, y, 0.34], rot=(0, 90, 0), segments=32)
        call("modifier_add", object="CarBody", type="BOOLEAN", name="Arch%d" % i, settings={"operation": "DIFFERENCE", "object": "WheelWell%d" % i})
        call("modifier_apply", object="CarBody", modifier="Arch%d" % i)
        call("delete_object", object="WheelWell%d" % i)
    box(call, "Floor", [1.5, 3.3, 0.06], [0, 0, 0.30])
    for i, y in enumerate((-1.15, 1.15)):
        cyl(call, "Axle%d" % i, [0.08, 0.08, 1.5], [0, y, 0.32], rot=(0, 90, 0), segments=12)
        wells.append("Axle%d" % i)
    wells.append("Floor")
    lights = []
    for s, t in ((-1, "R"), (1, "L")):
        box(call, "Headlight" + t, [0.30, 0.05, 0.13], [s * 0.55, -1.79, 0.60])
        box(call, "Taillight" + t, [0.26, 0.05, 0.12], [s * 0.57, 1.79, 0.70])
        box(call, "Mirror" + t, [0.14, 0.08, 0.09], [s * 0.86, -0.5, 0.98])
        lights += ["Headlight" + t, "Taillight" + t, "Mirror" + t]
    mat(call, "CarRed", [0.80, 0.06, 0.05], 0.25, to=["CarBody", "MirrorL", "MirrorR"])
    mat(call, "Glass", [0.04, 0.06, 0.08], 0.08, to=["SideGlass", "Windscreen", "RearGlass"])
    mat(call, "Trim", [0.05, 0.05, 0.055], 0.5, to=["BumperF", "BumperR", "Grille"])
    mat(call, "Tyre", [0.03, 0.03, 0.03], 0.85, to=wheels)
    mat(call, "HubSilver", [0.8, 0.8, 0.82], 0.25, 1.0, to=hubs)
    mat(call, "WellBlack", [0.02, 0.02, 0.02], 0.9, to=wells)
    mat(call, "HeadlightGlass", [1.0, 0.95, 0.8], 0.1, to=["HeadlightL", "HeadlightR"], emission_color=[1.0, 0.95, 0.8], emission_strength=1.0)
    mat(call, "TailRed", [0.9, 0.02, 0.02], 0.2, to=["TaillightL", "TaillightR"], emission_color=[1.0, 0.05, 0.05], emission_strength=0.6)
    parts = ["CarBody", "SideGlass", "Windscreen", "RearGlass", "BumperF", "BumperR", "Grille"] + wheels + hubs + wells + lights
    for side in ("right", "left"):                     # door and fuel-flap lines cut into the body, not stuck on
        call("cut_details", object="CarBody", view=side, shapes=[
            {"kind": "groove", "rect": [-0.62, 0.44, 0.0, 0.97], "depth": 0.012, "width": 0.012, "corner_radius": 0.04},
            {"kind": "groove", "rect": [0.03, 0.44, 0.62, 0.97], "depth": 0.012, "width": 0.012, "corner_radius": 0.04},
            {"kind": "recess", "rect": [-0.12, 0.84, -0.03, 0.87], "depth": 0.01},
            {"kind": "recess", "rect": [0.50, 0.84, 0.59, 0.87], "depth": 0.01}])
    call("cut_details", object="CarBody", view="top", shapes=[{"kind": "groove", "rect": [-0.62, -1.62, 0.62, -0.78], "depth": 0.01, "width": 0.012, "corner_radius": 0.05}])
    call("shade", object="CarBody", mode="auto", angle_deg=30, weighted_normals=True)
    shot(call, run, parts, 3.6, prefix="Car", azimuth_deg=-38, elevation_deg=14)


# ------------------------------------------------------------------------------------------------ 05 bookcase
def build_bookcase(call, run, brief):
    call("guide", topic="modeling")
    box(call, "SideL", [0.03, 0.30, 1.86], [-0.435, 0, 0.08])
    box(call, "SideR", [0.03, 0.30, 1.86], [0.435, 0, 0.08])
    box(call, "Back", [0.90, 0.012, 1.86], [0, 0.144, 0.08])
    box(call, "Plinth", [0.90, 0.29, 0.08], [0, 0.005, 0])
    box(call, "Top", [0.90, 0.30, 0.03], [0, 0, 1.91])
    wood = ["SideL", "SideR", "Back", "Plinth", "Top"]
    levels = [0.08, 0.45, 0.82, 1.19, 1.56]
    for i, z in enumerate(levels):
        box(call, "Shelf%d" % i, [0.84, 0.28, 0.025], [0, -0.004, z])
        wood.append("Shelf%d" % i)
    crown = [[-0.15, 1.94], [-0.15, 1.955], [-0.165, 1.965], [-0.165, 1.985], [-0.18, 2.0], [0.15, 2.0], [0.15, 1.94]]
    call("create_profile_mesh", method="extrude", name="Crown", view="right", points=crown, depth=0.96)
    wood.append("Crown")
    for n in wood:
        if n != "Crown":
            bevel(call, n, 0.002, 1)
    mat(call, "WoodBrown", [0.42, 0.25, 0.11], 0.55, to=wood)
    cols = [[0.7, 0.1, 0.1], [0.1, 0.3, 0.6], [0.15, 0.45, 0.2], [0.85, 0.7, 0.2], [0.4, 0.15, 0.45], [0.9, 0.9, 0.85], [0.1, 0.1, 0.12], [0.8, 0.4, 0.1]]
    for i, c in enumerate(cols):
        mat(call, "Book%d" % i, c, 0.6)
    books = []
    k = 0
    for si, z in enumerate(levels[:4]):
        x = -0.40
        while x < 0.36 - (0.12 if si % 2 else 0.0):
            t = 0.026 + 0.011 * ((k * 7) % 5)
            h = 0.20 + 0.028 * ((k * 5) % 5)
            n = "Book_%02d" % k
            box(call, n, [t, 0.17 + 0.01 * (k % 3), h], [x + t / 2, -0.03, z + 0.025])
            call("material_assign", object=n, material="Book%d" % (k % len(cols)))
            books.append(n)
            x += t + 0.002
            k += 1
    box(call, "LeaningBook", [0.035, 0.18, 0.24], [0.31, -0.03, 0.845], rotation_deg=[0, -18, 0])
    call("apply_transforms", object="LeaningBook", location=False, rotation=True, scale=True)
    call("material_assign", object="LeaningBook", material="Book0")
    cyl(call, "Vase", [0.10, 0.10, 0.22], [0.25, -0.02, 1.695], segments=24)
    call("material_assign", object="Vase", material="Book1")
    books += ["LeaningBook", "Vase"]
    for n in books[:-1]:
        call("bevel_hard_edges", objects=[n], width=0.003, segments=1)
    shot(call, run, wood + books, 2.0, prefix="Bookcase", azimuth_deg=28, elevation_deg=10)


# ------------------------------------------------------------------------------------------------ 06 truck from references
def build_reference_truck(call, run, brief):
    call("guide", topic="reference")
    for view in ("front", "right", "top"):
        call("reference_load", filepath=os.path.join(brief, view + ".png"), axis=view)
    call("reference_calibrate", reference="Ref_right", target_length=0.21)
    call("reference_calibrate", reference="Ref_front", target_length=0.21)
    call("reference_calibrate", reference="Ref_top", target_length=0.30)
    # each part takes its real outline from the side reference instead of being a box
    P = dict(method="extrude", reference="Ref_right")
    call("create_profile_mesh", name="Cab", depth=0.11, region=[-0.16, 0.0595, -0.0595, 0.16], **P)
    call("create_profile_mesh", name="Cargo", depth=0.12, region=[-0.041, 0.0595, 0.16, 0.17], **P)
    call("create_profile_mesh", name="Chassis", depth=0.10, region=[-0.16, 0.029, 0.16, 0.0595], **P)
    call("create_profile_mesh", name="Stack", depth=0.016, region=[-0.0595, 0.0595, -0.041, 0.22], location=[0.04, 0, 0], **P)
    wheels = []
    for i, (x, y) in enumerate([(-0.06, -0.10), (0.06, -0.10), (-0.06, 0.09), (0.06, 0.09)]):
        cyl(call, "Wheel%d" % i, [0.06, 0.06, 0.025], [x, y, 0.03], rot=(0, 90, 0))
        wheels.append("Wheel%d" % i)
    for v in ("right", "front", "top"):
        call("silhouette_compare", reference="Ref_" + v, label="block-out")
    for name in ("Chassis", "Cab", "Cargo"):
        bevel(call, name, 0.002, 2)
    bevel(call, "Stack", 0.001, 1)
    mat(call, "TruckRed", [0.75, 0.12, 0.08], 0.4, to=["Cab"])
    mat(call, "CargoBlue", [0.15, 0.3, 0.6], 0.5, to=["Cargo"])
    mat(call, "ChassisGrey", [0.2, 0.2, 0.22], 0.6, to=["Chassis", "Stack"])
    mat(call, "TyreBlack", [0.03, 0.03, 0.03], 0.85, to=wheels)
    mat(call, "Glass", [0.05, 0.08, 0.11], 0.08)
    mat(call, "LampYellow", [1.0, 0.9, 0.55], 0.2, emission_color=[1.0, 0.9, 0.6], emission_strength=1.5)
    mat(call, "GrilleDark", [0.05, 0.05, 0.055], 0.6)
    mat(call, "HubGrey", [0.75, 0.75, 0.78], 0.3, 1.0)
    # windows, doors, lamps and panels are cut into the parts as real geometry
    for side in ("right", "left"):
        call("cut_details", object="Cab", view=side, shapes=[
            {"kind": "groove", "rect": [-0.116, 0.066, -0.068, 0.144], "depth": 0.0012, "width": 0.0012},
            {"kind": "recess", "points": [[-0.136, 0.110], [-0.118, 0.138], [-0.074, 0.138], [-0.074, 0.110]], "depth": 0.0025, "material": "Glass"},
            {"kind": "recess", "rect": [-0.084, 0.098, -0.074, 0.102], "depth": 0.0015, "material": "GrilleDark"}])
        call("cut_details", object="Cargo", view=side, shapes=[
            {"kind": "groove", "rect": [-0.032, 0.068, 0.046, 0.150], "depth": 0.0015, "width": 0.0015, "corner_radius": 0.004},
            {"kind": "groove", "rect": [0.054, 0.068, 0.132, 0.150], "depth": 0.0015, "width": 0.0015, "corner_radius": 0.004}])
        for i in (0, 1, 2, 3):
            if (side == "right") == (i % 2 == 1):
                y = -0.10 if i < 2 else 0.09
                call("cut_details", object="Wheel%d" % i, view=side, shapes=[{"kind": "recess", "circle": [y, 0.03, 0.017], "depth": 0.004, "material": "HubGrey"}])
    call("cut_details", object="Cab", view="front", shapes=[
        {"kind": "recess", "rect": [-0.046, 0.111, 0.046, 0.143], "depth": 0.0025, "material": "Glass", "corner_radius": 0.004},
        {"kind": "recess", "circle": [-0.038, 0.078, 0.009], "depth": 0.003, "material": "LampYellow"},
        {"kind": "recess", "circle": [0.038, 0.078, 0.009], "depth": 0.003, "material": "LampYellow"},
        {"kind": "recess", "rect": [-0.022, 0.068, 0.022, 0.092], "depth": 0.003, "material": "GrilleDark", "corner_radius": 0.003}])
    call("cut_details", object="Cargo", view="back", shapes=[
        {"kind": "groove", "rect": [-0.052, 0.068, -0.002, 0.151], "depth": 0.0015, "width": 0.0015},
        {"kind": "groove", "rect": [0.002, 0.068, 0.052, 0.151], "depth": 0.0015, "width": 0.0015}])
    call("cut_details", object="Cargo", view="top", shapes=[{"kind": "groove", "rect": [-0.05, -0.03, 0.05, 0.13], "depth": 0.0015, "width": 0.0015, "corner_radius": 0.006}])
    for v in ("right", "front", "top"):
        call("silhouette_compare", reference="Ref_" + v, label="finish")
    for r in ("Ref_front", "Ref_right", "Ref_top"):
        call("reference_remove", reference=r)
    shot(call, run, ["Chassis", "Cab", "Cargo", "Stack"] + wheels, 0.3, prefix="Truck", azimuth_deg=-40)


# ------------------------------------------------------------------------------------------------ 07 PBR barrel
def build_pbr_barrel(call, run, brief):
    call("guide", topic="pbr")
    H = 0.9
    hoops = [(0.08, 0.14), (0.27, 0.33), (0.57, 0.63), (0.76, 0.82)]

    def r(z):
        return 0.238 + 0.06 * math.sin(math.pi * z / H)

    low = [[r(H * i / 10.0), H * i / 10.0] for i in range(11)]
    call("create_profile_mesh", method="lathe", name="Barrel", points=low, segments=24)
    call("shade", object="Barrel", mode="auto", angle_deg=40)
    hi = []
    for i in range(91):
        z = H * i / 90.0
        hi.append([r(z) + (0.014 if any(a <= z <= b for a, b in hoops) else 0.0), z])
    call("create_profile_mesh", method="lathe", name="BarrelHigh", points=hi, segments=128)
    for k in range(14):
        a = 2 * math.pi * k / 14
        pts = [[(r(z) + 0.002) * math.cos(a), (r(z) + 0.002) * math.sin(a), z] for z in [0.02 + 0.043 * j for j in range(21)]]
        for _ in range(2):
            call("sculpt_stroke", object="BarrelHigh", brush="draw", direction="subtract", points=pts, radius=0.007, strength=1.0, engine="numpy")
    call("shade", object="BarrelHigh", mode="smooth")
    call("auto_uv", objects=["Barrel"], texture_size=1024)
    call("pbr_create", object="Barrel", name="BarrelSet", size=1024, color=[0.40, 0.24, 0.11], roughness=0.8, metallic=0.0)
    call("texture_fill", object="Barrel", color=[0.30, 0.17, 0.08], noise=0.6, noise_scale=0.04, opacity=0.6, roughness=0.85)
    for a, b in hoops:
        call("texture_fill", object="Barrel", color=[0.45, 0.45, 0.47], where="box", box_min=[-1, -1, a], box_max=[1, 1, b], roughness=0.35, metallic=1.0)
    call("texture_bake", object="Barrel", type="normal", high_poly=["BarrelHigh"], cage_extrusion=0.03, samples=8)
    call("delete_object", object="BarrelHigh")
    call("pbr_inspect", object="Barrel")
    call("texture_inspect", object="Barrel")
    shot(call, run, ["Barrel"], 0.9, prefix="Barrel", elevation_deg=24)


if not os.environ.get("MF_OLD_BUILDS"):
    from builds_v5 import *  # noqa: E402,F401,F403  the 0.5.0 builds replace the ones above
