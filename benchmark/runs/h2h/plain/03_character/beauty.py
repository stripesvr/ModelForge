import bpy

RUN = "<repo>/benchmark/runs/h2h/plain/03_character"
scene = bpy.context.scene
scene.frame_set(1)
try:
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
except TypeError:
    scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 960
scene.render.resolution_y = 1080
scene.render.image_settings.file_format = 'PNG'
scene.render.filepath = RUN + "/beauty.png"
world = scene.world
if world is None:
    world = bpy.data.worlds.new("World")
    scene.world = world
world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == 'BACKGROUND')
bg.inputs['Color'].default_value = (0.55, 0.62, 0.72, 1.0)
bg.inputs['Strength'].default_value = 0.8
bpy.ops.render.render(write_still=True)
print("rendered", scene.render.filepath, scene.render.engine)
