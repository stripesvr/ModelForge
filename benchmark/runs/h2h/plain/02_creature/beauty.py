import bpy, math
from mathutils import Vector

RUN = "<repo>/benchmark/runs/h2h/plain/02_creature"
obj = bpy.data.objects["Creature_Toad"]
center = Vector((0, 0, 0.11))

# camera: three-quarter front view framing the creature
cam = bpy.data.objects["Camera"]
cam.location = Vector((0.55, -0.85, 0.42))
d = center - cam.location
cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
cam.data.lens = 70
bpy.context.scene.camera = cam

# key light and fill light
key = bpy.data.objects["Light"]
key.data.energy = 900
key.location = Vector((1.2, -1.0, 1.4))
fill = bpy.data.objects.new("Fill", bpy.data.lights.new("FillLight", 'AREA'))
fill.data.energy = 250
fill.data.size = 2.0
fill.location = Vector((-1.0, -0.6, 0.6))
bpy.context.collection.objects.link(fill)
d2 = center - fill.location
fill.rotation_euler = d2.to_track_quat('-Z', 'Y').to_euler()

# ground plane for contact shadow
ground = bpy.data.objects.new("Ground", bpy.data.meshes.new("GroundMesh"))
bpy.context.collection.objects.link(ground)
import bmesh
bm = bmesh.new()
bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=2.0)
bm.to_mesh(ground.data); bm.free()
gm = bpy.data.materials.new("Ground_Mat")
gm.use_nodes = True
gb = next(n for n in gm.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
gb.inputs['Base Color'].default_value = (0.25, 0.25, 0.27, 1.0)
ground.data.materials.append(gm)

scene = bpy.context.scene
for eng in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE', 'CYCLES'):
    try:
        scene.render.engine = eng
        break
    except TypeError:
        pass
print("engine", scene.render.engine)
scene.render.resolution_x = 1280
scene.render.resolution_y = 960
scene.render.image_settings.file_format = 'PNG'
scene.render.filepath = RUN + "/beauty.png"
bpy.ops.render.render(write_still=True)
print("rendered", scene.render.filepath)
