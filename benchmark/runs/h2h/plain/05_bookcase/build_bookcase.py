import bpy, bmesh, random

# Remove the default cube (keep camera and light)
for ob in list(bpy.data.objects):
    if ob.type == 'MESH':
        bpy.data.objects.remove(ob, do_unlink=True)

def wood_material():
    mat = bpy.data.materials.get("Warm_Brown_Wood") or bpy.data.materials.new("Warm_Brown_Wood")
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (0.42, 0.24, 0.11, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.55
    return mat

def book_material(name, rgb):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
    bsdf.inputs["Roughness"].default_value = 0.6
    return mat

def make_box(name, x0, x1, y0, y1, z0, z1, mat):
    verts = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
             (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    me.materials.append(mat)
    return ob

W = wood_material()
T = 0.02          # board thickness
H = 2.0           # total height
HALF_W = 0.45     # outer half width
HALF_D = 0.15     # half depth
BACK_Y = 0.285    # inner face of back panel

# Plinth at base
make_box("Plinth", -0.43, 0.43, -0.13, 0.13, 0.0, 0.10, W)
# Two sides
make_box("Side_Left", -HALF_W, -HALF_W + T, -HALF_D, HALF_D, 0.10, 1.90, W)
make_box("Side_Right", HALF_W - T, HALF_W, -HALF_D, HALF_D, 0.10, 1.90, W)
# Back panel (thin, set into the rear)
make_box("Back_Panel", -0.43, 0.43, BACK_Y, 0.30, 0.10, 1.90, W)
# Base board and top panel
make_box("Base_Board", -0.43, 0.43, -HALF_D, BACK_Y, 0.10, 0.12, W)
make_box("Top_Panel", -0.43, 0.43, -HALF_D, BACK_Y, 1.88, 1.90, W)

# Five shelves evenly spaced between base board and top panel
shelf_z = []
for k in range(1, 6):
    zc = 0.12 + k * (1.76 / 6.0)
    shelf_z.append(zc)
    make_box(f"Shelf_{k}", -0.43, 0.43, -HALF_D, BACK_Y, zc, zc + 0.02, W)

# Crown moulding: stepped profile on top
make_box("Crown_Moulding_Lower", -0.46, 0.46, -0.16, 0.16, 1.90, 1.94, W)
make_box("Crown_Moulding_Upper", -0.44, 0.44, -0.14, 0.14, 1.94, 2.00, W)

# Books: ten books across the compartments
rng = random.Random(7)
palette = [
    (0.70, 0.12, 0.10), (0.12, 0.25, 0.60), (0.90, 0.75, 0.20),
    (0.15, 0.50, 0.25), (0.85, 0.85, 0.80), (0.30, 0.10, 0.45),
    (0.10, 0.10, 0.10), (0.95, 0.50, 0.15), (0.55, 0.35, 0.20),
    (0.20, 0.60, 0.65),
]
# compartment bottoms (top surface of the board below) and tops
bottoms = [0.12] + [zc + 0.02 for zc in shelf_z]
tops = [zc for zc in shelf_z] + [1.88]
book_count = 0
for comp in range(6):
    n = 2 if comp in (0, 1, 2, 3, 4) else 2
    x = -0.42
    for i in range(n):
        if book_count >= 10:
            break
        bw = rng.uniform(0.025, 0.045)
        bh = rng.uniform(0.17, 0.23)
        bh = min(bh, tops[comp] - bottoms[comp] - 0.02)
        bd = rng.uniform(0.20, 0.24)
        y0 = -0.13 + rng.uniform(0.0, 0.02)
        x0 = x
        x1 = min(x0 + bw, 0.42)
        z0 = bottoms[comp]
        mat = book_material(f"Book_{book_count+1}", palette[book_count % len(palette)])
        make_box(f"Book_{book_count+1:02d}", x0, x1, y0, y0 + bd, z0, z0 + bh, mat)
        x = x1 + rng.uniform(0.003, 0.012)
        book_count += 1

print("built objects:", len(bpy.data.objects))
print("books:", book_count)
