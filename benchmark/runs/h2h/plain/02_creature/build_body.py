import bpy
from mathutils import Vector

# remove default cube
for o in list(bpy.data.objects):
    if o.type == 'MESH':
        bpy.data.objects.remove(o, do_unlink=True)

mb = bpy.data.metaballs.new("ToadMeta")
mb.resolution = 0.012
mb.render_resolution = 0.012
mb.threshold = 0.6

def el(kind, co, r, size=None, stiff=2.0):
    e = mb.elements.new(type=kind)
    e.co = Vector(co)
    e.radius = r
    e.stiffness = stiff
    if size is not None:
        e.size_x, e.size_y, e.size_z = size
    return e

def chain(points, radii, stiff=2.0):
    for p, r in zip(points, radii):
        el('BALL', p, r, stiff=stiff)

# main body (rounded, long Y)
el('ELLIPSOID', (0, 0.03, 0.13), 0.12, size=(1.0, 1.25, 0.85))
# wide head blends into body
el('ELLIPSOID', (0, -0.12, 0.12), 0.11, size=(1.25, 0.8, 0.9))
# cheeks
for s in (-1, 1):
    el('BALL', (s * 0.085, -0.14, 0.09), 0.05)

# brow ridges
for s in (-1, 1):
    el('CAPSULE', (s * 0.07, -0.18, 0.19), 0.022, size=(0.05, 1, 1))
# bulging eyes
for s in (-1, 1):
    el('BALL', (s * 0.075, -0.185, 0.155), 0.045, stiff=2.5)
# wide mouth line
el('CAPSULE', (0, -0.205, 0.10), 0.011, size=(0.09, 1, 1), stiff=1.0)

# front legs (sitting, elbows out)
for s in (-1, 1):
    chain([(s*0.10, -0.07, 0.10), (s*0.16, -0.11, 0.06), (s*0.19, -0.15, 0.03)],
          [0.045, 0.035, 0.03])
    el('ELLIPSOID', (s*0.20, -0.17, 0.022), 0.03, size=(1.3, 1.0, 0.45))

# back legs folded: big thigh, calf folded back, foot
for s in (-1, 1):
    el('BALL', (s*0.14, 0.05, 0.085), 0.075)
    chain([(s*0.16, 0.08, 0.05), (s*0.13, 0.16, 0.03), (s*0.10, 0.19, 0.025)],
          [0.04, 0.03, 0.025])
    el('ELLIPSOID', (s*0.07, 0.20, 0.02), 0.035, size=(1.6, 1.0, 0.4))

# bumpy back: secondary detail
bump_pts = [
    (0.00, -0.02, 0.225), (0.05, 0.00, 0.22), (-0.05, 0.00, 0.22),
    (0.02, 0.06, 0.235), (-0.03, 0.07, 0.23), (0.06, 0.09, 0.215),
    (-0.06, 0.11, 0.215), (0.00, 0.14, 0.21), (0.04, 0.17, 0.19),
    (-0.04, 0.18, 0.19), (0.00, 0.20, 0.17),
]
for i, p in enumerate(bump_pts):
    el('BALL', p, 0.022 + 0.004 * (i % 3))

obj = bpy.data.objects.new("Toad", mb)
bpy.context.collection.objects.link(obj)
bpy.context.view_layer.objects.active = obj
obj.select_set(True)
bpy.ops.object.convert(target='MESH')
mesh_obj = bpy.context.view_layer.objects.active
mesh_obj.name = "Creature_Toad"
mesh_obj.data.name = "Creature_Toad_Mesh"
print("verts", len(mesh_obj.data.vertices), "faces", len(mesh_obj.data.polygons))
print("tris", sum(len(p.vertices) - 2 for p in mesh_obj.data.polygons))
