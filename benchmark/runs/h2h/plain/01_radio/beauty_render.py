import bpy, os
from mathutils import Vector

scene = bpy.context.scene
for eng in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE', 'CYCLES'):
    try:
        scene.render.engine = eng
        break
    except TypeError:
        continue
print("Engine:", scene.render.engine)

scene.render.resolution_x = 1280
scene.render.resolution_y = 960
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'

# Soft neutral studio backdrop
if scene.world is None:
    scene.world = bpy.data.worlds.new("World")
scene.world.use_nodes = True
bg = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Color"].default_value = (0.09, 0.09, 0.10, 1.0)
bg.inputs["Strength"].default_value = 1.0

# Fill light from the other side so the dark grille and chrome both read
fill_data = bpy.data.lights.new("Fill_Area", type='AREA')
fill_data.energy = 120
fill_data.size = 1.2
fill = bpy.data.objects.new("Fill_Light", fill_data)
scene.collection.objects.link(fill)
fill.location = (-0.9, -0.6, 0.5)
d = Vector((0.0, 0.0, 0.11)) - fill.location
fill.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()

# Tighter framing on the radio
cam = bpy.data.objects["Camera"]
cam.data.lens = 60
scene.camera = cam

if hasattr(scene, "eevee"):
    try:
        scene.eevee.taa_render_samples = 64
    except AttributeError:
        pass
if scene.render.engine == 'CYCLES':
    scene.cycles.samples = 64

out = os.path.join(r"<repo>\benchmark\runs\h2h\plain\01_radio", "beauty.png")
scene.render.filepath = out
bpy.ops.render.render(write_still=True)
print("Saved beauty:", out, os.path.exists(out))
