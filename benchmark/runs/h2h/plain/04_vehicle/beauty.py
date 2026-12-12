import bpy, math, os
from mathutils import Vector

scene = bpy.context.scene

# ground for the shot only (flat, lowest point at z = 0)
if "Ground" not in bpy.data.objects:
    bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
    g = bpy.context.object
    g.name = "Ground"
    gm = bpy.data.materials.new("Ground_Grey")
    gm.use_nodes = True
    b = next(n for n in gm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (0.55, 0.56, 0.58, 1.0)
    b.inputs["Roughness"].default_value = 0.9
    g.data.materials.append(gm)

# key light and fill
for o in list(bpy.data.objects):
    if o.type == "LIGHT":
        bpy.data.objects.remove(o, do_unlink=True)
for name, loc, energy, size in [("Key", (4.5, -4.0, 6.0), 900.0, 4.0), ("Fill", (-5.0, 3.0, 3.0), 250.0, 6.0)]:
    bpy.ops.object.light_add(type="AREA", location=loc)
    L = bpy.context.object
    L.name = name
    L.data.energy = energy
    L.data.size = size
    d = Vector((0, 0, 0.7)) - Vector(loc)
    L.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()

# camera framed on the car
cam = bpy.data.objects.get("Camera")
if cam is None:
    cam_data = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera", cam_data)
    scene.collection.objects.link(cam)
cam.location = (6.2, -6.6, 3.0)
cam.data.lens = 50
d = Vector((0, 0, 0.7)) - cam.location
cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
scene.camera = cam

# render settings: read engine names, try the first that works
for eng in ["BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"]:
    try:
        scene.render.engine = eng
        break
    except TypeError:
        pass
print("engine", scene.render.engine)
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
scene.render.image_settings.file_format = "PNG"
try:
    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.72, 0.76, 0.82, 1.0)
    bg.inputs["Strength"].default_value = 0.9
except Exception as e:
    print("world", e)

scene.render.filepath = os.path.join(r"<repo>\benchmark\runs\h2h\plain\04_vehicle", "beauty.png")
bpy.ops.render.render(write_still=True)
print("beauty saved", scene.render.filepath)
