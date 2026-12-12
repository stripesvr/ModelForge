import bpy, bmesh, math

# clear the default scene objects
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)

col = bpy.context.scene.collection


def mat(name, color, rough=0.5, metallic=0.0, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1.0)
        b.inputs["Emission Strength"].default_value = strength
    return m


M_RED = mat("Paint_Red", (0.75, 0.05, 0.04), rough=0.35, metallic=0.2)
M_TYRE = mat("Tyre_Dark", (0.02, 0.02, 0.02), rough=0.8)
M_HUB = mat("Hub_Silver", (0.75, 0.76, 0.78), rough=0.25, metallic=1.0)
M_GLASS = mat("Glass_Dark", (0.01, 0.015, 0.02), rough=0.05, metallic=0.0)
M_TRIM = mat("Trim_Black", (0.03, 0.03, 0.03), rough=0.5)
M_HEAD = mat("Headlight", (1.0, 0.97, 0.85), rough=0.2, emit=(1.0, 0.95, 0.8), strength=3.0)
M_TAIL = mat("Taillight", (0.9, 0.02, 0.02), rough=0.2, emit=(1.0, 0.05, 0.02), strength=2.0)


def select_only(o):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o


def assign(o, m):
    o.data.materials.clear()
    o.data.materials.append(m)


def box(name, loc, size, m, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = size
    select_only(o)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    if bevel > 0:
        bv = o.modifiers.new("Bevel", "BEVEL")
        bv.width = bevel
        bv.segments = 2
        bpy.ops.object.modifier_apply(modifier=bv.name)
    assign(o, m)
    return o


def hull(name, pts, m):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in pts]
    bm.verts.ensure_lookup_table()
    bmesh.ops.convex_hull(bm, input=vs)
    unused = [v for v in bm.verts if not v.link_faces]
    if unused:
        bmesh.ops.delete(bm, geom=unused, context="VERTS")
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    assign(o, m)
    return o


def mirror_pts(pts):
    return pts + [(-x, y, z) for (x, y, z) in pts]


# ---- body: lower shell (sits 0.25 m above ground) ----
body = box("Body_Lower", (0, 0, 0.60), (1.6, 3.6, 0.70), M_RED, bevel=0.05)

# ---- cabin: sloped hatch roof, red shell ----
cabin_half = [
    (0.80, -0.60, 0.90), (0.80, 1.80, 0.90),
    (0.60, -0.50, 1.50), (0.60, 0.60, 1.50),
    (0.75, 1.75, 1.10),
]
cabin = hull("Body_Cabin", mirror_pts(cabin_half), M_RED)

# ---- glass: windscreen, side windows, rear hatch glass ----
glass_half = [
    (0.66, -0.53, 1.42), (0.66, 0.60, 1.42),
    (0.79, -0.62, 1.00), (0.79, 1.78, 1.00),
    (0.78, 1.78, 1.05),
]
glass = hull("Glass_Windows", mirror_pts(glass_half), M_GLASS)

# ---- lights ----
for sx in (-1, 1):
    box(f"Headlight_{'L' if sx < 0 else 'R'}", (0.55 * sx, -1.80, 0.68), (0.30, 0.05, 0.12), M_HEAD)
    box(f"Taillight_{'L' if sx < 0 else 'R'}", (0.55 * sx, 1.80, 0.72), (0.30, 0.05, 0.10), M_TAIL)

# ---- side mirrors ----
for sx in (-1, 1):
    box(f"Mirror_{'L' if sx < 0 else 'R'}", (0.84 * sx, -0.40, 1.05), (0.12, 0.14, 0.08), M_RED, bevel=0.02)

# ---- wheels: tyre, hub, arch ----
WHEEL_R = 0.32
wheel_spots = {
    "FL": (-0.72, -1.20), "FR": (0.72, -1.20),
    "RL": (-0.72, 1.20), "RR": (0.72, 1.20),
}
for tag, (x, y) in wheel_spots.items():
    z = WHEEL_R
    bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=WHEEL_R, depth=0.22,
                                        location=(x, y, z), rotation=(0, math.pi / 2, 0))
    t = bpy.context.object
    t.name = f"Tyre_{tag}"
    select_only(t)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    assign(t, M_TYRE)

    bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.17, depth=0.24,
                                        location=(x, y, z), rotation=(0, math.pi / 2, 0))
    h = bpy.context.object
    h.name = f"Hub_{tag}"
    select_only(h)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    assign(h, M_HUB)

    # arch: a ring around the wheel on the body side, clipped so nothing dips below the ground
    ax = 0.84 if x > 0 else -0.84
    bpy.ops.mesh.primitive_torus_add(major_radius=0.38, minor_radius=0.03,
                                     location=(ax, y, z), rotation=(0, math.pi / 2, 0))
    a = bpy.context.object
    a.name = f"Arch_{tag}"
    select_only(a)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bm = bmesh.new()
    bm.from_mesh(a.data)
    low = [v for v in bm.verts if v.co.z < 0.03]
    bmesh.ops.delete(bm, geom=low, context="VERTS")
    bm.to_mesh(a.data)
    bm.free()
    assign(a, M_TRIM)

# ---- report bounds ----
for o in bpy.data.objects:
    if o.type == "MESH":
        o.select_set(False)
xs, ys, zs = [], [], []
for o in bpy.data.objects:
    if o.type != "MESH":
        continue
    for v in o.data.vertices:
        w = o.matrix_world @ v.co
        xs.append(w.x); ys.append(w.y); zs.append(w.z)
print(f"bounds x {min(xs):.3f}..{max(xs):.3f}  y {min(ys):.3f}..{max(ys):.3f}  z {min(zs):.3f}..{max(zs):.3f}")
print(f"length {max(ys)-min(ys):.3f}  width {max(xs)-min(xs):.3f}  height {max(zs)-min(zs):.3f}")
