import bpy, bmesh, math

H = 0.9
SEG_H = 192
NZ = 241
HOOPS = [0.12, 0.24, 0.66, 0.78]
HOOP_HALF = 0.016
HOOP_RAISE = 0.012
PLANKS = 24
GAP_RAD = 0.03
GROOVE = 0.008


def base_r(z):
    return 0.225 + 0.075 * math.sin(math.pi * z / H) ** 0.8


def bump(z):
    b = 0.0
    for zh in HOOPS:
        t = (HOOP_HALF - abs(z - zh)) / 0.004
        b = max(b, min(1.0, max(0.0, t)))
    return HOOP_RAISE * b


def groove(a):
    frac = (a / (2 * math.pi) * PLANKS) % 1.0
    d = min(frac, 1 - frac) * (2 * math.pi / PLANKS)
    return GROOVE * max(0.0, 1 - d / GAP_RAD)


bm = bmesh.new()
rows = []
for k in range(NZ):
    z = H * k / (NZ - 1)
    row = []
    for i in range(SEG_H):
        a = 2 * math.pi * i / SEG_H
        r = base_r(z) + bump(z)
        r -= groove(a)
        row.append(bm.verts.new((r * math.cos(a), r * math.sin(a), z)))
    rows.append(row)
for k in range(NZ - 1):
    for i in range(SEG_H):
        j = (i + 1) % SEG_H
        bm.faces.new((rows[k][i], rows[k][j], rows[k + 1][j], rows[k + 1][i]))
bm.faces.new(rows[0])
bm.faces.new(rows[-1])
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
me = bpy.data.meshes.new("Barrel_High")
bm.to_mesh(me)
bm.free()
for p in me.polygons:
    p.use_smooth = True
obj = bpy.data.objects.new("Barrel_High", me)
bpy.context.scene.collection.objects.link(obj)
print("high poly built: faces", len(me.polygons), "verts", len(me.vertices))
