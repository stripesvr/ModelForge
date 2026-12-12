import bpy, math
from mathutils import Vector

RUN = "<repo>/benchmark/runs/h2h/plain/05_bookcase"

# Viewport colour for the materials (shader colour already set in build script)
for mat in bpy.data.materials:
    if mat.use_nodes:
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is not None:
            c = bsdf.inputs["Base Color"].default_value
            mat.diffuse_color = (c[0], c[1], c[2], 1.0)

# Remove the default light and add a soft key light plus a fill
for ob in list(bpy.data.objects):
    if ob.type == 'LIGHT':
        bpy.data.objects.remove(ob, do_unlink=True)

def add_light(name, kind, loc, rot, energy):
    ld = bpy.data.lights.new(name, kind)
    ld.energy = energy
    ob = bpy.data.objects.new(name, ld)
    bpy.context.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = rot
    return ob

add_light("Key_Sun", 'SUN', (0, 0, 0), (math.radians(50), 0, math.radians(35)), 3.0)
add_light("Fill_Area", 'AREA', (-2.5, -3.0, 2.2), (math.radians(60), 0, math.radians(-40)), 250.0)
add_light("Rim_Area", 'AREA', (2.5, 3.0, 2.5), (math.radians(-60), 0, math.radians(140)), 200.0)

# Camera framed on the bookcase
cam = next((o for o in bpy.data.objects if o.type == 'CAMERA'), None)
if cam is None:
    cd = bpy.data.cameras.new("Camera")
    cam = bpy.data.objects.new("Camera", cd)
    bpy.context.collection.objects.link(cam)
cam.location = Vector((2.6, -3.4, 1.45))
target = Vector((0.0, 0.0, 1.0))
direction = target - cam.location
cam.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
cam.data.lens = 50
bpy.context.scene.camera = cam

# Background and renderer
scene = bpy.context.scene
world = scene.world or bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Color"].default_value = (0.78, 0.76, 0.72, 1.0)
bg.inputs["Strength"].default_value = 0.6

engine_set = None
for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "BLENDER_EEVE", "CYCLES"):
    try:
        scene.render.engine = eng
        engine_set = eng
        break
    except TypeError as e:
        print("engine not available:", eng)
print("engine:", engine_set)

scene.render.resolution_x = 1280
scene.render.resolution_y = 960
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.filepath = RUN + "/beauty.png"
bpy.ops.render.render(write_still=True)
print("beauty written:", scene.render.filepath)
