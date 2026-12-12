import bpy
from mathutils import Vector
obj = bpy.data.objects["Creature_Toad"]
me = obj.data
zs = [v.co.z for v in me.vertices]
zmin, zmax = min(zs), max(zs)
print("z range", round(zmin, 3), round(zmax, 3))
# belly = underside of the body and the lower sides, between head and back legs
n = 0
for p in me.polygons:
    c = p.center
    body_under = (abs(c.x) < 0.10 and -0.10 < c.y < 0.13 and c.z < zmin + 0.085)
    side_low = (abs(c.x) < 0.13 and -0.10 < c.y < 0.13 and c.z < zmin + 0.05)
    p.material_index = 1 if (body_under or side_low) else 0
    n += p.material_index
print("belly faces", n, "of", len(me.polygons))
# softer, less washed-out green
mat = me.materials[0]
mat.node_tree.nodes.get
bsdf = next(x for x in mat.node_tree.nodes if x.type == 'BSDF_PRINCIPLED')
bsdf.inputs['Base Color'].default_value = (0.05, 0.32, 0.06, 1.0)
