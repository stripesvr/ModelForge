import bpy, math, os
from mathutils import Vector

RUN = "<repo>/benchmark/runs/h2h/plain/07_pbr_barrel"
scene = bpy.context.scene

for n in ("Barrel_BaseColor", "Barrel_Roughness", "Barrel_Metallic", "Barrel_Normal"):
    img = bpy.data.images[n]
    if not img.packed_file:
        img.pack()


def add_light(name, ltype, loc, energy, rot=None, size=None):
    ld = bpy.data.lights.new(name, ltype)
    ld.energy = energy
    if size is not None and ltype == "AREA":
        ld.size = size
    lo = bpy.data.objects.new(name, ld)
    scene.collection.objects.link(lo)
    lo.location = loc
    if rot is not None:
        lo.rotation_euler = rot
    return lo


def aim(o, target):
    d = Vector(target) - o.location
    o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


for o in list(bpy.data.objects):
    if o.type == "LIGHT":
        bpy.data.objects.remove(o, do_unlink=True)

add_light("Key", "AREA", (1.6, -1.8, 1.6), 250, size=1.5)
aim(bpy.data.objects["Key"], (0, 0, 0.45))
add_light("Rim", "AREA", (-1.8, 1.4, 1.2), 150, size=1.0)
aim(bpy.data.objects["Rim"], (0, 0, 0.45))
add_light("Sun", "SUN", (0, 0, 5), 2.5, rot=(math.radians(55), 0, math.radians(35)))

cam = next(o for o in bpy.data.objects if o.type == "CAMERA")
cam.location = (1.35, -1.75, 0.8)
aim(cam, (0, 0, 0.42))
cam.data.lens = 55
scene.camera = cam

bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
floor = bpy.context.active_object
floor.name = "RenderFloor"

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 48
scene.render.resolution_x = 1200
scene.render.resolution_y = 900
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = os.path.join(RUN, "beauty.png")
bpy.ops.render.render(write_still=True)

fm = floor.data
bpy.data.objects.remove(floor, do_unlink=True)
bpy.data.meshes.remove(fm)
print("beauty rendered to", scene.render.filepath)
