import bpy, math
from mathutils import Vector

def clear_scene():
    for o in list(bpy.data.objects):
        if o.type in ('MESH', 'LIGHT'):
            bpy.data.objects.remove(o, do_unlink=True)

def make_mat(name, rgba, metallic=0.0, rough=0.5):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = rough
    return m

def finish(o, name, material, smooth=False):
    o.name = name
    o.data.name = name
    o.data.materials.clear()
    o.data.materials.append(material)
    if smooth:
        for p in o.data.polygons:
            p.use_smooth = True
    return o

def box(name, loc, size, material, bevel=0.0, smooth=False):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.active_object
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel > 0:
        bm = o.modifiers.new("Bevel", 'BEVEL')
        bm.width = bevel
        bm.segments = 3
        bm.limit_method = 'ANGLE'
        bpy.ops.object.modifier_apply(modifier=bm.name)
    return finish(o, name, material, smooth)

def cyl(name, loc, radius, depth, material, axis='Y', verts=40):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc)
    o = bpy.context.active_object
    if axis == 'Y':
        o.rotation_euler = (math.radians(90), 0, 0)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return finish(o, name, material, smooth=True)

def aim(o, target):
    d = Vector(target) - o.location
    o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()

clear_scene()

cream = make_mat("Body_Cream", (0.86, 0.80, 0.66, 1.0), metallic=0.0, rough=0.38)
trim = make_mat("Trim_Chrome", (0.80, 0.80, 0.82, 1.0), metallic=1.0, rough=0.2)
dark = make_mat("Grille_Dark", (0.02, 0.02, 0.02, 1.0), metallic=0.0, rough=0.6)

# Body: 0.30 wide (X), 0.12 deep (Y), 0.18 tall (Z); bottom at z=0.02, feet below it
body = box("Body", (0.0, 0.0, 0.11), (0.30, 0.12, 0.18), cream, bevel=0.012, smooth=True)

# Speaker grille on the front face (-Y): dark panel with raised slats
box("Grille_Panel", (-0.04, -0.0595, 0.11), (0.14, 0.004, 0.10), dark)
for i in range(7):
    z = 0.066 + i * (0.088 / 6)
    box("Grille_Slat_%d" % i, (-0.04, -0.0625, z), (0.14, 0.006, 0.004), dark)

# Tuning dial (chrome ring with a dark pointer) and two knobs on the front right
cyl("Tuning_Dial", (0.075, -0.0625, 0.13), 0.03, 0.006, trim)
box("Dial_Pointer", (0.075, -0.0662, 0.15), (0.003, 0.002, 0.012), dark)
cyl("Knob_L", (0.075, -0.068, 0.07), 0.014, 0.012, trim)
cyl("Knob_R", (0.115, -0.068, 0.07), 0.014, 0.012, trim)

# Carry handle on top: two posts and a bar running across the width
box("Handle_Post_L", (-0.09, 0.0, 0.215), (0.012, 0.012, 0.03), trim, bevel=0.002)
box("Handle_Post_R", (0.09, 0.0, 0.215), (0.012, 0.012, 0.03), trim, bevel=0.002)
box("Carry_Handle", (0.0, 0.0, 0.23), (0.20, 0.012, 0.012), trim, bevel=0.003, smooth=True)

# Four small feet under the corners
cyl("Foot_FL", (-0.12, -0.045, 0.01), 0.012, 0.02, dark, axis='Z')
cyl("Foot_FR", (0.12, -0.045, 0.01), 0.012, 0.02, dark, axis='Z')
cyl("Foot_BL", (-0.12, 0.045, 0.01), 0.012, 0.02, dark, axis='Z')
cyl("Foot_BR", (0.12, 0.045, 0.01), 0.012, 0.02, dark, axis='Z')

# Lighting: one area key light, camera framing the radio
key = bpy.data.lights.new("Key_Area", type='AREA')
key.energy = 300
key.size = 0.8
key_obj = bpy.data.objects.new("Key_Light", key)
bpy.context.scene.collection.objects.link(key_obj)
key_obj.location = (0.9, -0.9, 0.9)
aim(key_obj, (0.0, 0.0, 0.11))

cam = bpy.data.objects.get("Camera")
if cam is None:
    cam_data = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera", cam_data)
    bpy.context.scene.collection.objects.link(cam)
cam.location = (0.75, -0.75, 0.38)
aim(cam, (0.0, 0.0, 0.11))
bpy.context.scene.camera = cam

print("Radio built. Objects:", [o.name for o in bpy.data.objects if o.type == 'MESH'])
