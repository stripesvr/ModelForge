import json, math
def unit(v):
    n = math.sqrt(sum(c*c for c in v)); return [c/n for c in v]
def cross(a,b): return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
def helix(A, B, R, turns, f0, f1, per_turn=14):
    d = [B[i]-A[i] for i in range(3)]
    L = math.sqrt(sum(c*c for c in d)); du = unit(d)
    u = unit(cross(du,[1,0,0])); v = cross(du,u)
    pts = []
    n = int(turns*per_turn)
    for k in range(n+1):
        t = k/n
        s = L*(f0 + (f1-f0)*t)
        th = 2*math.pi*turns*t
        p = [A[i] + du[i]*s + R*(math.cos(th)*u[i] + math.sin(th)*v[i]) for i in range(3)]
        pts.append([round(c,5) for c in p])
    return pts
P1=[0,0,0.055]; E=[0,0.07,0.27]; W=[0,-0.06,0.43]
calls = []
calls.append(["requirements", {"action":"set","request":"Articulated desk lamp about 0.45 m tall: round weighted base, two arm segments with visible hinge joints, a spring along each arm, conical metal shade angled down with a bulb inside, painted metal in one colour with darker joints, power cable leaving the base.",
 "items":[
  {"text":"about 0.45 m tall","kind":"proportion","check":{"type":"dimension","axis":"z","value":0.45,"tolerance":0.08}},
  {"text":"round weighted base","kind":"part","check":{"type":"part","name":"Base","count":1}},
  {"text":"two arm segments","kind":"part","check":{"type":"part","name":"Arm","count":2}},
  {"text":"hinge joints base arms shade","kind":"part","check":{"type":"part","name":"Joint","count":3}},
  {"text":"spring along each arm","kind":"part","check":{"type":"part","name":"Spring","count":2}},
  {"text":"conical shade angled down","kind":"part"},
  {"text":"bulb visible inside shade","kind":"part"},
  {"text":"power cable leaving base","kind":"part","check":{"type":"part","name":"Cable","count":1}},
  {"text":"painted metal orange-red","kind":"color","check":{"type":"colour","families":["red","orange"]}},
  {"text":"darker joints","kind":"color"},
  {"text":"clean mesh applied transforms","kind":"other","check":{"type":"triangles_min","value":100}}
 ]}])
calls.append(["create_profile_mesh", {"method":"lathe","name":"Base","points":[[0,0],[0.085,0],[0.093,0.006],[0.095,0.02],[0.088,0.03],[0.075,0.035],[0,0.035]],"segments":40,"cap_ends":True}])
calls.append(["create_primitive", {"type":"cylinder","name":"Base_Yoke","dimensions":[0.05,0.05,0.035],"location":[0,0,0.035],"segments":24}])
calls.append(["create_primitive", {"type":"cylinder","name":"Joint_Base","dimensions":[0.04,0.04,0.07],"location":P1,"rotation_deg":[0,90,0],"origin":"center","segments":24}])
calls.append(["curve_create", {"name":"Arm_Lower","points":[P1,E],"kind":"poly","bevel_depth":0.011,"bevel_resolution":8}])
calls.append(["create_primitive", {"type":"cylinder","name":"Joint_Elbow","dimensions":[0.04,0.04,0.06],"location":E,"rotation_deg":[0,90,0],"origin":"center","segments":24}])
calls.append(["curve_create", {"name":"Arm_Upper","points":[E,W],"kind":"poly","bevel_depth":0.01,"bevel_resolution":8}])
calls.append(["create_primitive", {"type":"cylinder","name":"Joint_Wrist","dimensions":[0.034,0.034,0.05],"location":W,"rotation_deg":[0,90,0],"origin":"center","segments":24}])
calls.append(["create_profile_mesh", {"method":"lathe","name":"Shade","points":[[0.092,0.0],[0.04,0.115],[0.02,0.13]],"segments":40,"cap_ends":False}])
calls.append(["modifier_add", {"object":"Shade","type":"SOLIDIFY","name":"Shade_Thickness","settings":{"thickness":0.002,"offset":-1}}])
calls.append(["modifier_apply", {"object":"Shade","modifier":"ALL"}])
calls.append(["set_transform", {"object":"Shade","location":[0,-0.135,0.324],"rotation_deg":[-35,0,0]}])
calls.append(["create_primitive", {"type":"uv_sphere","name":"Bulb","dimensions":[0.055,0.055,0.055],"location":[0,-0.106,0.365],"origin":"center","segments":24,"rings":12}])
calls.append(["curve_create", {"name":"Spring_Lower","points":helix(P1,E,0.017,8,0.25,0.85),"kind":"poly","bevel_depth":0.0028,"bevel_resolution":4}])
calls.append(["curve_create", {"name":"Spring_Upper","points":helix(E,W,0.015,8,0.2,0.8),"kind":"poly","bevel_depth":0.0028,"bevel_resolution":4}])
calls.append(["curve_create", {"name":"Cable","points":[[0.05,0.09,0.004],[0.12,0.16,0.004],[0.25,0.22,0.004],[0.4,0.25,0.004]],"kind":"bezier","bevel_depth":0.004,"bevel_resolution":4}])
calls.append(["material_create", {"name":"Paint_Lamp","base_color":[0.8,0.3,0.12],"metallic":0.35,"roughness":0.4,"assign_to":["Base","Arm_Lower","Arm_Upper","Shade"]}])
calls.append(["material_create", {"name":"Joint_Dark","base_color":[0.07,0.07,0.08],"metallic":0.8,"roughness":0.35,"assign_to":["Base_Yoke","Joint_Base","Joint_Elbow","Joint_Wrist"]}])
calls.append(["material_create", {"name":"Spring_Steel","base_color":[0.75,0.75,0.78],"metallic":1.0,"roughness":0.25,"assign_to":["Spring_Lower","Spring_Upper"]}])
calls.append(["material_create", {"name":"Cable_Black","base_color":[0.02,0.02,0.02],"metallic":0,"roughness":0.6,"assign_to":["Cable"]}])
calls.append(["material_create", {"name":"Bulb_Glass","base_color":[1,0.95,0.85],"emission_color":[1,0.9,0.7],"emission_strength":8,"assign_to":["Bulb"]}])
json.dump(calls, open("calls.json","w"), indent=1)
print(len(calls))
