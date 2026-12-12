import bpy, bmesh, math
from mathutils import Vector

scene = bpy.context.scene

# remove the default cube and any other mesh left in the scene
for o in [o for o in bpy.data.objects if o.type == 'MESH']:
    bpy.data.objects.remove(o, do_unlink=True)


def make_mat(name, rgb, rough):
    m = bpy.data.materials.get(name)
    if m is None:
        m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    m.diffuse_color = (rgb[0], rgb[1], rgb[2], 1.0)
    return m


RED = make_mat("Truck_Red", (0.80, 0.08, 0.06), 0.45)
BLACK = make_mat("Wheel_Black", (0.02, 0.02, 0.025), 0.6)


def prism_yz(name, pts, x0, x1, material):
    """Extrude a closed polygon given as (y, z) points along X from x0 to x1."""
    me = bpy.data.meshes.new(name)
    n = len(pts)
    verts = [(x0, y, z) for (y, z) in pts] + [(x1, y, z) for (y, z) in pts]
    faces = [list(range(n)), list(range(2 * n - 1, n - 1, -1))]
    for i in range(n):
        j = (i + 1) % n
        faces.append([i, j, n + j, n + i])
    me.from_pydata(verts, [], faces)
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    me.materials.append(material)
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    return o


def rect(y0, y1, z0, z1):
    return [(y0, z0), (y1, z0), (y1, z1), (y0, z1)]


def circle(yc, zc, r, n=32):
    return [(yc + r * math.cos(2 * math.pi * i / n), zc + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def join(objs, name):
    bpy.ops.object.mode_set(mode='OBJECT') if bpy.context.object and bpy.context.object.mode != 'OBJECT' else None
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = name
    return o


# ---- body (side profile is Y-Z, Y = length, +Y = back, Z = up) ----
body_parts = [
    # chassis frame, z 0.03 to 0.06
    prism_yz("Chassis", rect(-0.15, 0.15, 0.03, 0.06), -0.05, 0.05, RED),
    # cab: sloped windscreen, z up to 0.15
    prism_yz("Cab", [(-0.15, 0.03), (-0.15, 0.105), (-0.12, 0.15), (-0.06, 0.15), (-0.06, 0.03)], -0.06, 0.06, RED),
    # cargo bed, z 0.06 to 0.16
    prism_yz("Cargo_Bed", rect(-0.04, 0.14, 0.06, 0.16), -0.06, 0.06, RED),
    # exhaust stack on the right side, up to z 0.21
    prism_yz("Exhaust_Stack", rect(-0.06, -0.04, 0.15, 0.21), 0.032, 0.048, RED),
]
body = join(body_parts, "Truck_Body")

# ---- wheels: radius 0.03, centre z 0.03, 0.025 wide, at x = +-0.06, y = -0.10 (front) and 0.09 (rear) ----
wheel_parts = []
for x0 in (-0.0725, 0.0475):
    for yc in (-0.10, 0.09):
        wheel_parts.append(prism_yz("Wheel", circle(yc, 0.03, 0.03), x0, x0 + 0.025, BLACK))
wheels = join(wheel_parts, "Truck_Wheels")

# ---- world, light, camera ----
if scene.world is None:
    scene.world = bpy.data.worlds.new("World")
scene.world.use_nodes = True
bg = scene.world.node_tree.nodes.get("Background")
if bg:
    bg.inputs[0].default_value = (0.75, 0.77, 0.80, 1.0)
    bg.inputs[1].default_value = 1.0

light = bpy.data.objects.get("Light")
if light:
    light.data.type = 'SUN'
    light.data.energy = 4.0
    light.rotation_euler = (math.radians(50), 0.0, math.radians(35))

cam = bpy.data.objects.get("Camera")
if cam:
    cam.location = Vector((0.42, -0.50, 0.30))
    direction = Vector((0.0, 0.0, 0.08)) - cam.location
    cam.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    scene.camera = cam

print("objects:", [(o.name, tuple(round(v, 4) for v in o.dimensions)) for o in scene.objects if o.type == 'MESH'])
