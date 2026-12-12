import bpy, math, os
from mathutils import Vector

scene = bpy.context.scene
RUN = "<repo>/benchmark/runs/h2h/plain/06_reference_truck"

# engine: prefer EEVEE if available
for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "BLENDER_WORKBENCH"):
    try:
        scene.render.engine = eng
        break
    except TypeError:
        continue
print("engine:", scene.render.engine)

scene.render.resolution_x = 1280
scene.render.resolution_y = 960
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'

# a fill light from the other side so the dark wheels still read
fill = bpy.data.lights.new("Fill", type='AREA')
fill.energy = 150
fill.size = 0.5
fill_obj = bpy.data.objects.new("Fill", fill)
scene.collection.objects.link(fill_obj)
fill_obj.location = Vector((-0.5, 0.4, 0.45))
fill_obj.rotation_euler = (math.radians(60), 0.0, math.radians(-135))

cam = bpy.data.objects["Camera"]
cam.data.lens = 50
cam.location = Vector((0.42, -0.50, 0.30))
cam.rotation_euler = (Vector((0.0, 0.0, 0.08)) - cam.location).to_track_quat('-Z', 'Y').to_euler()

scene.render.filepath = os.path.join(RUN, "beauty.png")
bpy.ops.render.render(write_still=True)
print("saved:", scene.render.filepath)
