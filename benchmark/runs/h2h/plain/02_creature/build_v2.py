import bpy, bmesh, math
from mathutils import Matrix, Vector

# clear previous attempt
for o in list(bpy.data.objects):
    if o.type in ('MESH', 'META'):
        bpy.data.objects.remove(o, do_unlink=True)
for m in list(bpy.data.metaballs):
    bpy.data.metaballs.remove(m)
for m in list(bpy.data.meshes):
    bpy.data.meshes.remove(m)

S = 0.82  # overall scale so the body is about 0.40 m long
bm = bmesh.new()

def ell(c, r, seg=24, rings=14):
    # ellipsoid: centre c, half-extents r (unscaled brief units, multiplied by S)
    cc = [v * S for v in c]
    rr = [v * S for v in r]
    M = Matrix.Translation(Vector(cc)) @ Matrix.Diagonal(Vector((rr[0], rr[1], rr[2], 1.0)))
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=rings, radius=1.0, matrix=M, calc_uvs=False)

# body, belly sag, wide head, cheeks
ell((0, 0.03, 0.14), (0.13, 0.16, 0.10))
ell((0, 0.03, 0.10), (0.12, 0.15, 0.07))
ell((0, -0.12, 0.12), (0.15, 0.10, 0.09))
for s in (-1, 1):
    ell((s * 0.08, -0.15, 0.09), (0.05, 0.05, 0.05))

# brow ridges, bulging eyes, wide mouth line
for s in (-1, 1):
    ell((s * 0.075, -0.19, 0.20), (0.05, 0.022, 0.02))
    ell((s * 0.075, -0.20, 0.16), (0.045, 0.045, 0.045))
ell((0, -0.205, 0.105), (0.10, 0.012, 0.012))

# front legs
for s in (-1, 1):
    ell((s * 0.11, -0.08, 0.09), (0.045, 0.05, 0.05))
    ell((s * 0.17, -0.13, 0.05), (0.035, 0.05, 0.035))
    ell((s * 0.20, -0.18, 0.02), (0.04, 0.05, 0.02))

# back legs folded: thigh, calf, foot
for s in (-1, 1):
    ell((s * 0.15, 0.04, 0.10), (0.08, 0.09, 0.07))
    ell((s * 0.15, 0.13, 0.04), (0.05, 0.06, 0.035))
    ell((s * 0.11, 0.20, 0.02), (0.045, 0.04, 0.02))

# bumpy back: small bumps sitting on the back surface
bx, by_c, bz_c = 0.13, 0.03, 0.14
bz_r = 0.10
for i in range(-3, 4):
    for j in range(0, 6):
        x = i * 0.038
        y = -0.04 + j * 0.05 + (0.012 if i % 2 else 0.0)
        u = (x / bx) ** 2 + ((y - by_c) / 0.16) ** 2
        if u >= 0.85:
            continue
        z = bz_c + bz_r * math.sqrt(1 - u) - 0.006
        rad = 0.018 + 0.006 * ((i * 7 + j * 3) % 3) / 2
        ell((x, y, z), (rad, rad, rad), seg=12, rings=8)

me = bpy.data.meshes.new("Creature_Toad_Raw")
bm.to_mesh(me)
bm.free()
obj = bpy.data.objects.new("Creature_Toad", me)
bpy.context.collection.objects.link(obj)
bpy.context.view_layer.objects.active = obj
for o in bpy.context.view_layer.objects:
    o.select_set(o == obj)

# fuse all parts into one organic surface
me.remesh_voxel_size = 0.0035
bpy.ops.object.voxel_remesh()
obj = bpy.context.view_layer.objects.active
me = obj.data
bpy.ops.object.shade_smooth()

# ground: lowest point at z = 0
minz = min((obj.matrix_world @ v.co).z for v in me.vertices)
me.transform(Matrix.Translation((0, 0, -minz)))
me.update()

# two materials: green skin, lighter belly (faces on the lower middle body)
mat_green = bpy.data.materials.new("Toad_Skin_Green")
mat_green.use_nodes = True
bsdf = next(n for n in mat_green.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
bsdf.inputs['Base Color'].default_value = (0.10, 0.42, 0.08, 1.0)
bsdf.inputs['Roughness'].default_value = 0.55
mat_belly = bpy.data.materials.new("Toad_Belly_Light")
mat_belly.use_nodes = True
bsdf2 = next(n for n in mat_belly.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
bsdf2.inputs['Base Color'].default_value = (0.62, 0.74, 0.34, 1.0)
bsdf2.inputs['Roughness'].default_value = 0.6
me.materials.clear()
me.materials.append(mat_green)
me.materials.append(mat_belly)
for p in me.polygons:
    c = p.center
    belly = (abs(c.x) < 0.12 * S and c.z < (0.09 * S + 0.0) + 0.0
             and -0.12 * S < c.y - 0 * S and c.y < 0.16 * S and c.z - minz*0 > 0.0)
    p.material_index = 1 if belly else 0

tris = sum(len(p.vertices) - 2 for p in me.polygons)
dims = obj.dimensions
print("verts", len(me.vertices), "polys", len(me.polygons), "tris", tris)
print("dims", tuple(round(d, 3) for d in dims))
