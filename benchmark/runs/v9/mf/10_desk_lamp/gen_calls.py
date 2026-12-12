import json, math

# Scratch generator: writes calls.json for the desk lamp build. It does not talk to Blender.
P0 = (0.0, 0.0, 0.045)   # base pivot
P1 = (0.0, 0.11, 0.30)   # elbow
P2 = (0.0, -0.02, 0.43)  # head hinge (shade apex)

d = [P1[i] - P0[i] for i in range(3)]
L = math.sqrt(sum(x * x for x in d))
u = [x / L for x in d]
e1 = (1.0, 0.0, 0.0)
e2 = (0.0, u[2], -u[1])  # u x e1, perpendicular to u

turns, per_turn = 9, 16
n = turns * per_turn + 1
r = 0.017
s0, s1 = 0.07, 0.22
helix = []
for i in range(n):
    t = i / (n - 1)
    s = s0 + (s1 - s0) * t
    a = 2 * math.pi * turns * t
    p = [P0[k] + s * u[k] + r * (math.cos(a) * e1[k] + math.sin(a) * e2[k]) for k in range(3)]
    helix.append([round(c, 5) for c in p])

def rnd(p):
    return [round(c, 5) for c in p]

calls = []
calls.append(["requirements", {"action": "set", "request": "Articulated desk lamp about 0.45 m tall: round weighted base, two arm segments with hinge joints, spring on an arm, conical shade angled down, bulb inside, power cable from base, painted metal one colour with darker joints, clean mesh.", "items": [
    {"text": "About 0.45 m tall", "kind": "scale", "check": {"type": "dimension", "axis": "z", "value": 0.45, "tolerance": 0.08}},
    {"text": "Round weighted base", "kind": "part"},
    {"text": "Two arm segments", "kind": "part", "check": {"type": "part", "name": "Arm", "count": 2}},
    {"text": "Visible hinge joints between base, arms and shade", "kind": "part", "check": {"type": "part", "name": "Joint", "count": 3}},
    {"text": "Spring along an arm", "kind": "part", "check": {"type": "part", "name": "Spring", "count": 1}},
    {"text": "Conical shade angled down", "kind": "part"},
    {"text": "Bulb visible inside the shade", "kind": "part", "check": {"type": "part", "name": "Bulb", "count": 1}},
    {"text": "Power cable leaving the base", "kind": "part", "check": {"type": "part", "name": "Power_Cable", "count": 1}},
    {"text": "Painted metal in one colour, darker joints", "kind": "color", "check": {"type": "colour", "families": ["yellow"]}},
    {"text": "Clean mesh with applied transforms", "kind": "other"}]}])

calls.append(["create_profile_mesh", {"method": "lathe", "name": "Base", "points": [[0, 0], [0.09, 0], [0.095, 0.012], [0.09, 0.03], [0.07, 0.035], [0, 0.035]], "segments": 48}])

calls.append(["curve_create", {"name": "Arm_Lower", "kind": "poly", "points": [rnd(P0), rnd(P1)], "bevel_depth": 0.011, "bevel_resolution": 6}])
calls.append(["curve_create", {"name": "Arm_Upper", "kind": "poly", "points": [rnd(P1), rnd(P2)], "bevel_depth": 0.011, "bevel_resolution": 6}])
calls.append(["curve_create", {"name": "Spring_Lower", "kind": "poly", "points": helix, "bevel_depth": 0.0025, "bevel_resolution": 3}])

for nm, p in [("Joint_Base", P0), ("Joint_Elbow", P1), ("Joint_Head", P2)]:
    calls.append(["create_primitive", {"type": "cylinder", "name": nm, "dimensions": [0.036, 0.036, 0.03], "location": rnd(p), "rotation_deg": [0, 90, 0], "origin": "center", "segments": 32}])

calls.append(["create_profile_mesh", {"method": "lathe", "name": "Shade", "points": [[0.07, 0.0], [0.025, 0.11], [0.02, 0.11], [0.064, 0.003]], "segments": 48, "cap_ends": False, "location": [0, -0.083, 0.34], }])
calls.append(["set_transform", {"object": "Shade", "rotation_deg": [-35, 0, 0]}])

calls.append(["create_primitive", {"type": "uv_sphere", "name": "Bulb", "dimensions": [0.044, 0.044, 0.044], "location": [0, -0.068, 0.36], "origin": "center"}])
calls.append(["create_cable", {"name": "Power_Cable", "start": [0.09, 0.0, 0.03], "end": [0.26, 0.06, 0.004], "sag": 0.012, "radius": 0.004, "kind": "cable", "count": 1}])

json.dump(calls, open("D:/ModelForge-v090/benchmark/runs/v9/mf/10_desk_lamp/calls_stage1.json", "w"), indent=1)
print("calls", len(calls), "helix points", len(helix), "u", [round(x, 4) for x in u])

# Stage 3: spring wraps the arm (coil radius = arm radius + wire radius), bulb gets a socket to the head joint.
r = 0.0135
helix = []
for i in range(n):
    t = i / (n - 1)
    s = s0 + (s1 - s0) * t
    a = 2 * math.pi * turns * t
    p = [P0[k] + s * u[k] + r * (math.cos(a) * e1[k] + math.sin(a) * e2[k]) for k in range(3)]
    helix.append(rnd(p))
bulb_c = (0.0, -0.068, 0.36)
bulb_top = (0.0, -0.068 + 0.022 * 0.574, 0.36 + 0.022 * 0.819)
stage3 = [
    ["delete_object", {"object": "Spring_Lower"}],
    ["curve_create", {"name": "Spring_Lower", "kind": "poly", "points": helix, "bevel_depth": 0.0025, "bevel_resolution": 3}],
    ["object_convert", {"object": "Spring_Lower", "target": "MESH"}],
    ["curve_create", {"name": "Bulb_Socket", "kind": "poly", "points": [rnd(P2), rnd(bulb_top)], "bevel_depth": 0.007, "bevel_resolution": 4}],
    ["object_convert", {"object": "Bulb_Socket", "target": "MESH"}],
    ["shade", {"object": "Base", "mode": "smooth"}],
    ["shade", {"object": "Bulb", "mode": "smooth"}],
    ["bevel_hard_edges", {"objects": ["Joint_Base", "Joint_Elbow", "Joint_Head"]}],
    ["material_preset", {"name": "Paint_Yellow", "preset": "painted_metal", "color": [0.95, 0.78, 0.12], "assign_to": ["Base", "Arm_Lower", "Arm_Upper", "Shade"]}],
    ["material_preset", {"name": "Joint_Dark", "preset": "brushed_metal", "color": [0.07, 0.07, 0.08], "assign_to": ["Joint_Base", "Joint_Elbow", "Joint_Head", "Spring_Lower", "Bulb_Socket"]}],
    ["material_preset", {"name": "Cable_Black", "preset": "rubber", "color": [0.02, 0.02, 0.02], "assign_to": ["Power_Cable"]}],
]
json.dump(stage3, open("D:/ModelForge-v090/benchmark/runs/v9/mf/10_desk_lamp/calls_stage3.json", "w"), indent=1)
print("stage3", len(stage3))
