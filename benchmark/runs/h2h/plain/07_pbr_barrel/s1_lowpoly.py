import bpy, bmesh, math

H = 0.9
SEG = 32
HOOPS = [0.12, 0.24, 0.66, 0.78]
HOOP_HALF = 0.016
HOOP_IN = 0.012
HOOP_RAISE = 0.012
V_SIDE0 = 0.2
CAP_R_UV = 0.09
CAP_R_M = 0.3


def base_r(z):
    return 0.225 + 0.075 * math.sin(math.pi * z / H) ** 0.8


rings = {}


def add(z, raised=False):
    z = round(z, 6)
    rings[z] = base_r(z) + (HOOP_RAISE if raised else 0.0)


for i in range(9):
    add(H * i / 8)
for zh in HOOPS:
    add(zh - HOOP_HALF)
    add(zh - HOOP_IN, True)
    add(zh + HOOP_IN, True)
    add(zh + HOOP_HALF)
zs = sorted(rings)

bm = bmesh.new()
rows = []
for z in zs:
    r = rings[z]
    row = []
    for i in range(SEG):
        a = 2 * math.pi * i / SEG
        row.append(bm.verts.new((r * math.cos(a), r * math.sin(a), z)))
    rows.append(row)

vid = {}
for k, row in enumerate(rows):
    for i, v in enumerate(row):
        vid[v] = (k, i)
last = len(rows) - 1

side_faces = []
for k in range(last):
    for i in range(SEG):
        j = (i + 1) % SEG
        f = bm.faces.new((rows[k][i], rows[k][j], rows[k + 1][j], rows[k + 1][i]))
        f.smooth = True
        side_faces.append((f, i))
cap0 = bm.faces.new(rows[0])
cap1 = bm.faces.new(rows[last])
cap0.smooth = False
cap1.smooth = False
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])

uv = bm.loops.layers.uv.new("UVMap")
for f, i in side_faces:
    for loop in f.loops:
        k, vi = vid[loop.vert]
        u = (i if vi == i else i + 1) / SEG
        loop[uv].uv = (u, V_SIDE0 + (1 - V_SIDE0) * zs[k] / H)

for cap, c in ((cap0, (0.25, 0.1)), (cap1, (0.75, 0.1))):
    for loop in cap.loops:
        x, y, _ = loop.vert.co
        loop[uv].uv = (c[0] + x / CAP_R_M * CAP_R_UV, c[1] + y / CAP_R_M * CAP_R_UV)

for e in bm.edges:
    a, b = e.verts
    ka, ia = vid[a]
    kb, ib = vid[b]
    if (ka == kb and ka in (0, last)) or (ia == 0 and ib == 0 and abs(ka - kb) == 1):
        e.seam = True

tris = sum(len(f.verts) - 2 for f in bm.faces)

me = bpy.data.meshes.new("Barrel")
bm.to_mesh(me)
bm.free()
me.update()
for p in me.polygons:
    p.use_smooth = p.index < len(me.polygons) - 2
obj = bpy.data.objects.new("Barrel", me)
bpy.context.scene.collection.objects.link(obj)

cube = bpy.data.objects.get("Cube")
if cube:
    cmesh = cube.data
    bpy.data.objects.remove(cube, do_unlink=True)
    if cmesh and cmesh.users == 0:
        bpy.data.meshes.remove(cmesh)

print("low poly built: rings", len(zs), "triangles", tris, "dims", tuple(round(d, 3) for d in obj.dimensions))
