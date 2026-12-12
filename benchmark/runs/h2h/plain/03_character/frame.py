import bpy, math
from mathutils import Vector
scene = bpy.context.scene
cam = scene.camera
target = Vector((0, 0, 0.5))
cam.location = (1.35, -1.75, 1.05)
cam.data.lens = 50
d = target - cam.location
cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
print("cam set")
