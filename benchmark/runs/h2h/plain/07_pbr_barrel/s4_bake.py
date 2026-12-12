import bpy, numpy as np

# Images with no users are dropped between exec calls, so make them in this same run.
exec(open("<repo>/benchmark/runs/h2h/plain/07_pbr_barrel/s3_textures.py", encoding="utf-8").read())

scene = bpy.context.scene
low = bpy.data.objects["Barrel"]
high = bpy.data.objects["Barrel_High"]

try:
    scene.render.engine = "CYCLES"
except TypeError as e:
    print("engine error:", e)
    raise
scene.cycles.device = "CPU"
scene.cycles.samples = 4

mat = bpy.data.materials.get("Barrel_PBR") or bpy.data.materials.new("Barrel_PBR")
mat.use_nodes = True
nt = mat.node_tree
nodes = nt.nodes
links = nt.links
nodes.clear()

out = nodes.new("ShaderNodeOutputMaterial")
out.location = (600, 0)
bsdf = nodes.new("ShaderNodeBsdfPrincipled")
bsdf.location = (250, 0)
links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

uvn = nodes.new("ShaderNodeUVMap")
uvn.uv_map = "UVMap"
uvn.location = (-1000, 0)


def img_node(name, x, y):
    n = nodes.new("ShaderNodeTexImage")
    n.image = bpy.data.images[name]
    n.location = (x, y)
    n.label = name
    links.new(uvn.outputs["UV"], n.inputs["Vector"])
    return n


col = img_node("Barrel_BaseColor", -650, 350)
links.new(col.outputs["Color"], bsdf.inputs["Base Color"])
rgh = img_node("Barrel_Roughness", -650, 50)
links.new(rgh.outputs["Color"], bsdf.inputs["Roughness"])
met = img_node("Barrel_Metallic", -650, -250)
links.new(met.outputs["Color"], bsdf.inputs["Metallic"])
nrm = img_node("Barrel_Normal", -650, -550)
nmap = nodes.new("ShaderNodeNormalMap")
nmap.location = (-250, -550)
links.new(nrm.outputs["Color"], nmap.inputs["Color"])
links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

low.data.materials.clear()
low.data.materials.append(mat)
nodes.active = nrm

bpy.ops.object.select_all(action="DESELECT")
high.select_set(True)
low.select_set(True)
bpy.context.view_layer.objects.active = low
bpy.ops.object.bake(
    type="NORMAL",
    use_selected_to_active=True,
    cage_extrusion=0.03,
    max_ray_distance=0.15,
    margin=16,
    normal_space="TANGENT",
)
bpy.ops.object.select_all(action="DESELECT")

img = bpy.data.images["Barrel_Normal"]
px = np.array(img.pixels[:]).reshape(-1, 4)
moved = np.mean(np.abs(px[:, 0] - 0.5) > 0.01) + np.mean(np.abs(px[:, 1] - 0.5) > 0.01)
print("normal bake done; share of pixels with tilted normals", round(float(moved) / 2, 3))

hm = high.data
bpy.data.objects.remove(high, do_unlink=True)
bpy.data.meshes.remove(hm)
om = bpy.data.materials.get("Material")
if om and om.users == 0:
    bpy.data.materials.remove(om)
bpy.context.view_layer.objects.active = low
print("high-poly source removed; low poly kept as Barrel")
