import bpy, math
from mathutils import Vector

RUN = "<repo>/benchmark/runs/h2h/plain/03_character"
scene = bpy.context.scene

# clear default cube and its material
for o in list(scene.objects):
    if o.type == 'MESH':
        bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.materials):
    bpy.data.materials.remove(m)


def make_mat(name, rgb):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Base Color'].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
    bsdf.inputs['Roughness'].default_value = 0.8
    m.diffuse_color = (rgb[0], rgb[1], rgb[2], 1.0)
    return m


SKIN = make_mat("Skin", (0.95, 0.74, 0.58))
BLUE = make_mat("Blue Shirt", (0.10, 0.30, 0.90))
BROWN = make_mat("Brown Trousers", (0.38, 0.22, 0.10))
SHOE = make_mat("Brown Shoe", (0.20, 0.12, 0.06))

# ---------- armature (11 bones) ----------
bpy.ops.object.armature_add(location=(0, 0, 0))
arm = bpy.context.active_object
arm.name = "Character_Rig"
bpy.ops.object.mode_set(mode='EDIT')
ebs = arm.data.edit_bones
hips = ebs[0]
hips.name = "Hips"
hips.head = (0, 0, 0.50)
hips.tail = (0, 0, 0.62)


def add_bone(name, head, tail, parent):
    b = ebs.new(name)
    b.head = head
    b.tail = tail
    b.parent = ebs[parent]
    return b


add_bone("Spine", (0, 0, 0.62), (0, 0, 0.74), "Hips")
add_bone("Head", (0, 0, 0.74), (0, 0, 1.00), "Spine")
for side, x in (("L", 0.19), ("R", -0.19)):
    add_bone("UpperArm." + side, (x, 0, 0.70), (x, 0, 0.50), "Spine")
    add_bone("ForeArm." + side, (x, 0, 0.50), (x, 0, 0.34), "UpperArm." + side)
for side, x in (("L", 0.07), ("R", -0.07)):
    add_bone("UpperLeg." + side, (x, 0, 0.50), (x, 0, 0.27), "Hips")
    add_bone("LowerLeg." + side, (x, 0, 0.27), (x, 0, 0.05), "UpperLeg." + side)
bpy.ops.object.mode_set(mode='OBJECT')


# ---------- body parts (each skinned rigidly to one bone) ----------
def make_part(kind, loc, dims, name, bone, mat):
    if kind == 'sphere':
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=dims, location=loc)
    elif kind == 'cyl':
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=dims[0], depth=dims[1], location=loc)
    else:
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
        bpy.context.active_object.scale = dims
    obj = bpy.context.active_object
    obj.name = name
    obj.data.materials.append(mat)
    vg = obj.vertex_groups.new(name=bone)
    vg.add(list(range(len(obj.data.vertices))), 1.0, 'REPLACE')
    return obj


parts = []
parts.append(make_part('sphere', (0, 0, 0.85), 0.15, "Head", "Head", SKIN))
parts.append(make_part('cube', (0, 0, 0.62), (0.28, 0.16, 0.24), "Torso", "Spine", BLUE))
parts.append(make_part('cube', (0, 0, 0.50), (0.26, 0.14, 0.08), "Pelvis", "Hips", BROWN))
for side, x in (("L", 0.19), ("R", -0.19)):
    parts.append(make_part('cyl', (x, 0, 0.60), (0.05, 0.20), "UpperArm." + side, "UpperArm." + side, BLUE))
    parts.append(make_part('cyl', (x, 0, 0.42), (0.04, 0.16), "ForeArm." + side, "ForeArm." + side, SKIN))
for side, x in (("L", 0.07), ("R", -0.07)):
    parts.append(make_part('cyl', (x, 0, 0.385), (0.06, 0.23), "UpperLeg." + side, "UpperLeg." + side, BROWN))
    parts.append(make_part('cyl', (x, 0, 0.16), (0.05, 0.22), "LowerLeg." + side, "LowerLeg." + side, BROWN))
    parts.append(make_part('cube', (x, -0.04, 0.03), (0.09, 0.18, 0.06), "Foot." + side, "LowerLeg." + side, SHOE))

# join into one mesh (vertex groups carry over by name)
bpy.ops.object.select_all(action='DESELECT')
for o in parts:
    o.select_set(True)
bpy.context.view_layer.objects.active = parts[0]
bpy.ops.object.join()
body = bpy.context.active_object
body.name = "Character_Body"
bpy.ops.object.shade_flat()

body.parent = arm
mod = body.modifiers.new("Armature", 'ARMATURE')
mod.object = arm

# ---------- walk cycle, frames 1-24, loops ----------
scene.frame_start = 1
scene.frame_end = 24
# degrees about X; negative = forward (-Y), positive = back (+Y)
pose_a = {
    "UpperLeg.L": -25, "LowerLeg.L": 0, "UpperLeg.R": 25, "LowerLeg.R": 0,
    "UpperArm.L": 20, "UpperArm.R": -20, "ForeArm.L": -15, "ForeArm.R": -15,
}
pose_b = {
    "UpperLeg.L": 0, "LowerLeg.L": 0, "UpperLeg.R": 0, "LowerLeg.R": 25,
    "UpperArm.L": 0, "UpperArm.R": 0, "ForeArm.L": -15, "ForeArm.R": -15,
}
pose_c = {
    "UpperLeg.L": 25, "LowerLeg.L": 0, "UpperLeg.R": -25, "LowerLeg.R": 0,
    "UpperArm.L": -20, "UpperArm.R": 20, "ForeArm.L": -15, "ForeArm.R": -15,
}
pose_d = {
    "UpperLeg.L": 0, "LowerLeg.L": 25, "UpperLeg.R": 0, "LowerLeg.R": 0,
    "UpperArm.L": 0, "UpperArm.R": 0, "ForeArm.L": -15, "ForeArm.R": -15,
}
keys = [(1, pose_a), (7, pose_b), (13, pose_c), (19, pose_d), (24, pose_a)]
bone_names = [b.name for b in arm.data.bones]
for frame, vals in keys:
    for name in bone_names:
        pb = arm.pose.bones[name]
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = (math.radians(vals.get(name, 0)), 0, 0)
        pb.keyframe_insert("rotation_euler", frame=frame)
scene.frame_set(1)

# ---------- camera and beauty render ----------
cam = scene.camera
target = Vector((0, 0, 0.5))
cam.location = (2.4, -2.9, 1.3)
direction = target - cam.location
cam.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()

sun_data = bpy.data.lights.new("Sun", 'SUN')
sun_data.energy = 3.0
sun = bpy.data.objects.new("Sun", sun_data)
scene.collection.objects.link(sun)
sun.rotation_euler = (math.radians(50), 0, math.radians(35))

# lowest point and tri count check
zs = [(body.matrix_world @ v.co).z for v in body.data.vertices]
print("min z:", round(min(zs), 4), "max z:", round(max(zs), 4))
tris = sum(len(p.vertices) - 2 for p in body.data.polygons)
print("triangles:", tris, "bones:", len(arm.data.bones))
print("frames:", scene.frame_start, "-", scene.frame_end)
