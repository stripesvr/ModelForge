import json, math
C = "Desk_Lamp"
calls = []
def add(t, a): calls.append([t, a])
add("create_primitive", {"type":"cylinder","name":"Lamp_Base","dimensions":[0.18,0.18,0.022],"location":[0,0,0],"segments":48,"collection":C})
add("create_primitive", {"type":"cylinder","name":"Lamp_BaseColumn","dimensions":[0.05,0.05,0.035],"location":[0,0,0.022],"segments":32,"collection":C})
add("create_primitive", {"type":"uv_sphere","name":"Lamp_BaseJoint","dimensions":[0.06,0.06,0.06],"location":[0,0,0.05],"origin":"center","segments":32,"rings":16,"collection":C})
add("create_primitive", {"type":"cylinder","name":"Lamp_LowerArm","dimensions":[0.035,0.035,0.25],"location":[0,0,0.05],"rotation_deg":[-30,0,0],"segments":24,"collection":C})
add("create_primitive", {"type":"uv_sphere","name":"Lamp_ElbowJoint","dimensions":[0.05,0.05,0.05],"location":[0,0.125,0.2665],"origin":"center","segments":32,"rings":16,"collection":C})
add("create_primitive", {"type":"cylinder","name":"Lamp_UpperArm","dimensions":[0.03,0.03,0.25],"location":[0,0.125,0.2665],"rotation_deg":[50,0,0],"segments":24,"collection":C})
add("create_primitive", {"type":"uv_sphere","name":"Lamp_WristJoint","dimensions":[0.05,0.05,0.05],"location":[0,-0.0665,0.42725],"origin":"center","segments":32,"rings":16,"collection":C})
add("create_profile_mesh", {"method":"lathe","name":"Lamp_Shade","points":[[0.072,0.0],[0.058,0.06],[0.04,0.11],[0.022,0.13],[0.016,0.13],[0.034,0.11],[0.05,0.06],[0.066,0.0]],"segments":48,"cap_ends":False,"location":[0,-0.1315,0.31467]})
add("set_transform", {"object":"Lamp_Shade","location":[0,-0.1315,0.31467],"rotation_deg":[-30,0,0]})
add("create_primitive", {"type":"uv_sphere","name":"Lamp_Bulb","dimensions":[0.06,0.06,0.06],"location":[0,-0.1115,0.34931],"origin":"center","segments":32,"rings":16,"collection":C})
P0 = (0,0,0.05); d1 = (0,0.5,math.sqrt(3)/2); u=(1,0,0); v=(0,math.sqrt(3)/2,-0.5)
N=240; turns=12; Rr=0.038
pts=[]
for i in range(N+1):
    t = i/N*turns*2*math.pi
    s = 0.05 + 0.15*i/N
    p = [P0[k]+s*d1[k]+Rr*(math.cos(t)*u[k]+math.sin(t)*v[k]) for k in range(3)]
    pts.append([round(x,5) for x in p])
add("curve_create", {"name":"Lamp_Spring","points":pts,"kind":"poly","bevel_depth":0.0045,"bevel_resolution":4,"collection":C})
add("curve_create", {"name":"Lamp_Cable","points":[[0.08,0.0,0.012],[0.1,0.0,0.01],[0.14,-0.01,0.006],[0.2,-0.04,0.005],[0.28,-0.09,0.005],[0.34,-0.13,0.005]],"kind":"bezier","bevel_depth":0.004,"bevel_resolution":4,"collection":C})
json.dump(calls, open(__import__("sys").argv[1],"w"))
print(len(calls), "calls written")
