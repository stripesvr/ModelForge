"""Toon shading and camera rigs (0.17.0), from a Blender mastery handbook.

toon_setup turns materials into cel shading the way the stylized chapters build it (light read through Shader to RGB
into a constant ramp, a tinted rather than black shadow, an optional rim), adds an inverted-hull outline and sets the
scene for it (Eevee, Standard view transform, one sun, a dim world). camera_rig builds a real camera rig instead of
raw camera keys: a dolly, orbit, crane or push-in with an aim target, eased moves on one axis, handheld drift on the
aim with separate phases per axis, and a rack focus on a focus empty.
"""
import colorsys
import math

import bpy
from mathutils import Vector

from . import core
from .core import ToolError, rnd, tool

BANDS = {2: [(0.35, 0.0), (0.36, 1.0)], 3: [(0.25, 0.0), (0.26, 0.55), (0.6, 0.55), (0.61, 1.0)]}


def _base_input(mat):
    if not (mat and mat.use_nodes and mat.node_tree):
        return None, (0.8, 0.8, 0.8, 1)
    bs = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bs is None:
        return None, tuple(mat.diffuse_color)
    inp = bs.inputs["Base Color"]
    link = inp.links[0].from_socket if inp.is_linked else None
    return link, tuple(inp.default_value)


def _shadow_tint(rgba, shift=0.08, value_cut=0.4):
    h, s, v = colorsys.rgb_to_hsv(*rgba[:3])
    target = 0.62                                     # blue
    dh = ((target - h + 0.5) % 1.0) - 0.5
    h = (h + max(-shift, min(shift, dh))) % 1.0
    r, g, b = colorsys.hsv_to_rgb(h, min(1.0, s * 1.1 + 0.05), v * (1 - value_cut))
    return (r, g, b, 1.0)


def _toon_material(src, bands, rim, tint_cut):
    name = (src.name if src else "Toon") + "_Toon"
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    link_from, base = _base_input(src) if src else (None, (0.8, 0.8, 0.8, 1))
    if link_from is not None:
        # copy the texture chain feeding Base Color by reusing the node group-free path: rebuild the image node
        img = link_from.node
        if img.type == "TEX_IMAGE":
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = img.image
            tex.location = (-700, 200)
            base_sock = tex.outputs["Color"]
        else:
            base_sock = None
    else:
        base_sock = None
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (700, 0)
    dif = nt.nodes.new("ShaderNodeBsdfDiffuse")
    dif.inputs["Roughness"].default_value = 0.0
    dif.location = (-700, -100)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB")
    s2r.location = (-500, -100)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-300, -100)
    cr = ramp.color_ramp
    cr.interpolation = "CONSTANT"
    stops = BANDS[bands]
    while len(cr.elements) > len(stops):
        cr.elements.remove(cr.elements[-1])
    while len(cr.elements) < len(stops):
        cr.elements.new(0.5)
    for el, (pos, val) in zip(cr.elements, stops):
        el.position = pos
        el.color = (val, val, val, 1)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MIX"
    mix.location = (0, 100)
    tint = _shadow_tint(base, value_cut=tint_cut)
    mix.inputs["A"].default_value = tint
    mix.inputs["B"].default_value = base
    if base_sock is not None:
        mul = nt.nodes.new("ShaderNodeMix")
        mul.data_type = "RGBA"
        mul.blend_type = "MULTIPLY"
        mul.inputs["Factor"].default_value = 1.0
        mul.inputs["B"].default_value = (tint[0] / max(1e-3, base[0]) if base[0] > 0.05 else 0.6,
                                         tint[1] / max(1e-3, base[1]) if base[1] > 0.05 else 0.6,
                                         tint[2] / max(1e-3, base[2]) if base[2] > 0.05 else 0.7, 1)
        mul.location = (-300, 250)
        nt.links.new(base_sock, mul.inputs["A"])
        nt.links.new(mul.outputs["Result"], mix.inputs["A"])
        nt.links.new(base_sock, mix.inputs["B"])
    nt.links.new(dif.outputs["BSDF"], s2r.inputs["Shader"])
    nt.links.new(s2r.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], mix.inputs["Factor"])
    em = nt.nodes.new("ShaderNodeEmission")
    em.location = (450, 0)
    em.inputs["Strength"].default_value = 1.0
    col = mix.outputs["Result"]
    if rim:
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.3
        lw.location = (-300, -400)
        rr = nt.nodes.new("ShaderNodeValToRGB")
        rr.location = (-100, -400)
        rr.color_ramp.interpolation = "CONSTANT"
        rr.color_ramp.elements[0].position = 0.0
        rr.color_ramp.elements[0].color = (0, 0, 0, 1)
        rr.color_ramp.elements[1].position = 0.7
        rr.color_ramp.elements[1].color = (0.25, 0.25, 0.25, 1)
        nt.links.new(lw.outputs["Facing"], rr.inputs["Fac"])
        add = nt.nodes.new("ShaderNodeMix")
        add.data_type = "RGBA"
        add.blend_type = "ADD"
        add.inputs["Factor"].default_value = 1.0
        add.location = (250, 0)
        nt.links.new(col, add.inputs["A"])
        nt.links.new(rr.outputs["Color"], add.inputs["B"])
        col = add.outputs["Result"]
    nt.links.new(col, em.inputs["Color"])
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    m["mf_toon"] = True
    return m, tint


def _outline_material(color):
    m = bpy.data.materials.get("Toon_Outline") or bpy.data.materials.new("Toon_Outline")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = tuple(core.to_linear(color)) + (1,)
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    m.use_backface_culling = True
    if hasattr(m, "use_backface_culling_shadow"):
        m.use_backface_culling_shadow = True
    m["mf_toon_outline"] = True
    return m


@tool("toon_setup")
def toon_setup(a):
    objs = [o for o in core.get_objs(a.get("objects")) if o.type == "MESH"]
    bands = a["bands"]
    made = {}
    report = []
    lo, hi = core.world_bbox(objs, evaluated=False)
    height = max(hi - lo)
    thick = a.get("outline_thickness") or rnd(0.0022 * height, 5)
    outline = _outline_material(a["outline_color"]) if a["outline"] else None
    for o in objs:
        if not o.material_slots:
            o.data.materials.append(None)
        for sl in o.material_slots:
            src = sl.material
            if src is not None and src.get("mf_toon_outline"):
                continue
            key = src.name if src else None
            if key not in made:
                made[key] = _toon_material(src, bands, a["rim"], a["shadow_darken"])
            sl.material = made[key][0]
        if outline is not None:
            mod = next((m for m in o.modifiers if m.name == "Toon_Outline"), None)
            if not any(sl.material == outline for sl in o.material_slots):
                o.data.materials.append(outline)
            idx = next(i for i, sl in enumerate(o.material_slots) if sl.material == outline)
            if mod is None:
                mod = o.modifiers.new("Toon_Outline", "SOLIDIFY")
            mod.thickness = thick
            mod.offset = 1.0
            mod.use_flip_normals = True
            mod.use_rim = False
            mod.use_even_offset = False
            mod.material_offset = idx
            mod.material_offset_rim = idx
            mod.use_quality_normals = True
        report.append({"object": o.name, "materials": [sl.material.name if sl.material else None for sl in o.material_slots]})
    s = core.scene()
    scene_changes = {}
    if a["setup_scene"]:
        try:
            s.render.engine = "BLENDER_EEVEE_NEXT"
        except TypeError:
            s.render.engine = "BLENDER_EEVEE"
        s.view_settings.view_transform = "Standard"
        s.view_settings.look = "None"
        scene_changes["engine"] = s.render.engine
        scene_changes["view_transform"] = "Standard"
        w = s.world or bpy.data.worlds.new("World")
        s.world = w
        w.use_nodes = True
        bg = next((n for n in w.node_tree.nodes if n.type == "BACKGROUND"), None)
        if bg:
            bg.inputs["Color"].default_value = (0.05, 0.05, 0.055, 1)
            bg.inputs["Strength"].default_value = 1.0
        scene_changes["world"] = "dark grey 0.05"
        suns = [o for o in core.scene_objects() if o.type == "LIGHT" and o.data.type == "SUN"]
        if not suns:
            ld = bpy.data.lights.new("Toon_Key", "SUN")
            sun = bpy.data.objects.new("Toon_Key", ld)
            s.collection.objects.link(sun)
            sun.rotation_euler = (math.radians(50), 0, math.radians(35))
            suns = [sun]
        key = max(suns, key=lambda o: o.data.energy)
        key.data.energy = min(5.0, max(3.0, key.data.energy))
        key.data.angle = math.radians(0.5)
        for o in suns:
            if o is not key:
                o.data.use_shadow = False
                o.data.energy = min(o.data.energy, 1.0)
        scene_changes["key_sun"] = {"object": key.name, "strength": key.data.energy, "angle_deg": 0.5}
    tints = {k or "default": [rnd(c, 3) for c in v[1][:3]] for k, v in made.items()}
    return {"objects": report, "bands": bands, "ramp_stops": [p for p, _ in BANDS[bands]],
            "shadow_tints": tints, "outline": {"thickness_m": thick, "percent_of_height": rnd(100 * thick / height, 3),
                                               "material": outline.name if outline else None} if outline else None,
            "scene": scene_changes,
            "notes": ["Shader to RGB only works in Eevee; Cycles renders these materials flat.",
                      "Outline thickness: about 0.2% of the subject's height reads at medium shots; go thicker for wide shots and crowds "
                      "and thinner for close-ups, and keep one thickness across a set.",
                      "Shadows are tinted toward blue and darkened %d%%, never black." % round(a["shadow_darken"] * 100)]}


# ---------------------------------------------------------------- camera_rig
def _empty(name, loc, coll, size=0.25, shape="PLAIN_AXES"):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = shape
    e.empty_display_size = size
    e.location = loc
    coll.objects.link(e)
    return e


def _ease(obj):
    from .tools_motion import action_curves
    ad = obj.animation_data
    if ad and ad.action:
        for fc in action_curves(ad.action):
            for k in fc.keyframe_points:
                k.interpolation = "BEZIER"
                k.easing = "AUTO"
                k.handle_left_type = k.handle_right_type = "AUTO_CLAMPED"


def _noise(obj, path, idx, strength, scale, phase):
    from .tools_motion import action_curves
    fc = None
    if obj.animation_data and obj.animation_data.action:
        fc = next((c for c in action_curves(obj.animation_data.action) if c.data_path == path and c.array_index == idx), None)
    if fc is None:
        obj.keyframe_insert(path, index=idx, frame=core.scene().frame_start)
        fc = next(c for c in action_curves(obj.animation_data.action) if c.data_path == path and c.array_index == idx)
    m = fc.modifiers.new("NOISE")
    m.strength = strength
    m.scale = scale
    m.phase = phase
    return m


@tool("camera_rig")
def camera_rig(a):
    s = core.scene()
    kind = a["kind"]
    subj = core.get_obj(a, "subject", required=False) if a.get("subject") else None
    f0 = a.get("frame_start") or s.frame_start
    f1 = a.get("frame_end") or s.frame_end
    if f1 <= f0:
        raise ToolError("BAD_ARGUMENT", "frame_end must be after frame_start")
    if subj is not None:
        lo, hi = core.world_bbox([subj], evaluated=False)
        target = (lo + hi) / 2
        size = max(hi - lo)
    else:
        target = Vector(a.get("target") or (0, 0, 1))
        size = 2.0
    name = a["name"]
    coll = bpy.data.collections.new(name)
    s.collection.children.link(coll)
    root = _empty(name + "_ROOT", target.copy(), coll, size=0.5, shape="CIRCLE")
    aim = _empty(name + "_AIM", target.copy(), coll, size=0.2, shape="SPHERE")
    cd = bpy.data.cameras.new(name + "_Cam")
    cd.lens = a["lens"]
    cam = bpy.data.objects.new(name + "_Cam", cd)
    coll.objects.link(cam)
    dist = a.get("distance") or max(2.0, size * 2.2 * (a["lens"] / 50.0))
    h = a["height"] if a.get("height") is not None else 0.0
    tt = cam.constraints.new("TRACK_TO")
    tt.target = aim
    tt.track_axis = "TRACK_NEGATIVE_Z"
    tt.up_axis = "UP_Y"
    moves = []
    if kind == "orbit":
        cam.parent = root
        cam.location = (0, -dist, h)
        ang = math.radians(a["amount"] if a.get("amount") is not None else 90)
        root.rotation_euler = (0, 0, 0)
        root.keyframe_insert("rotation_euler", index=2, frame=f0)
        root.rotation_euler[2] = ang
        root.keyframe_insert("rotation_euler", index=2, frame=f1)
        _ease(root)
        moves.append("orbit %.0f degrees around Z" % math.degrees(ang))
    elif kind == "dolly":
        travel = a["amount"] if a.get("amount") is not None else dist * 0.6
        dolly = _empty(name + "_DOLLY", target + Vector((-travel / 2, -dist, h)), coll, size=0.3, shape="CUBE")
        cam.parent = dolly
        dolly.keyframe_insert("location", index=0, frame=f0)
        dolly.location.x += travel
        dolly.keyframe_insert("location", index=0, frame=f1)
        _ease(dolly)
        moves.append("track %.2f m along X (one axis)" % travel)
    elif kind == "push_in":
        travel = a["amount"] if a.get("amount") is not None else dist * 0.35
        dolly = _empty(name + "_DOLLY", target + Vector((0, -dist, h)), coll, size=0.3, shape="CUBE")
        cam.parent = dolly
        dolly.keyframe_insert("location", index=1, frame=f0)
        dolly.location.y += travel
        dolly.keyframe_insert("location", index=1, frame=f1)
        _ease(dolly)
        moves.append("push in %.2f m toward the subject" % travel)
    elif kind == "crane":
        boom = _empty(name + "_BOOM", target + Vector((0, 0, -target.z)), coll, size=0.6, shape="SINGLE_ARROW")
        cam.parent = boom
        cam.location = (0, -dist, max(0.5, target.z))
        lim = boom.constraints.new("LIMIT_ROTATION")
        lim.use_limit_x = True
        lim.min_x, lim.max_x = math.radians(-25), math.radians(60)
        lim.owner_space = "LOCAL"
        up = math.radians(a["amount"] if a.get("amount") is not None else 25)
        boom.rotation_euler = (0, 0, 0)
        boom.keyframe_insert("rotation_euler", index=0, frame=f0)
        boom.rotation_euler[0] = -up
        boom.keyframe_insert("rotation_euler", index=0, frame=f1)
        _ease(boom)
        moves.append("crane the boom %.0f degrees (limited -25 to 60)" % math.degrees(up))
    else:
        cam.location = target + Vector((0, -dist, h))
        moves.append("locked off")
    if a["handheld"] > 0:
        k = a["handheld"]
        amp1 = dist * math.tan(math.radians(0.6 * k))
        amp2 = dist * math.tan(math.radians(0.15 * k))
        aim.keyframe_insert("location", frame=f0)
        for i, ph in enumerate((0.0, 37.0, 81.0)):
            _noise(aim, "location", i, amp1, 30.0, ph)
            _noise(aim, "location", i, amp2, 6.0, ph * 1.7 + 11)
        moves.append("handheld drift on the aim: 0.6 deg at scale 30 plus 0.15 deg at scale 6, x%.1f, separate phase per axis" % k)
    focus = None
    if a["rack_focus"]:
        to = core.get_obj(a, "focus_to", required=True)
        frm = core.get_obj(a, "focus_from") if a.get("focus_from") else subj
        if frm is None:
            raise ToolError("MISSING_ARGUMENT", "rack_focus needs focus_from (or a subject) and focus_to")
        focus = _empty(name + "_FOCUS", frm.matrix_world.translation.copy(), coll, size=0.15, shape="SPHERE")
        cd.dof.use_dof = True
        cd.dof.focus_object = focus
        cd.dof.aperture_fstop = a["fstop"]
        cd.dof.aperture_blades = 7
        fr = a.get("rack_frame") or int((f0 + f1) / 2)
        n = a["rack_frames"]
        focus.keyframe_insert("location", frame=fr)
        focus.location = to.matrix_world.translation.copy()
        focus.keyframe_insert("location", frame=fr + n)
        _ease(focus)
        moves.append("rack focus from %s to %s over %d frames at frame %d" % (frm.name, to.name, n, fr))
    elif a["fstop"] and a.get("subject"):
        cd.dof.use_dof = a["dof"]
        if a["dof"]:
            focus = _empty(name + "_FOCUS", target.copy(), coll, size=0.15, shape="SPHERE")
            cd.dof.focus_object = focus
            cd.dof.aperture_fstop = a["fstop"]
    if a["make_active"]:
        s.camera = cam
    bpy.context.view_layer.update()
    return {"camera": cam.name, "collection": coll.name, "rig": [o.name for o in coll.objects], "kind": kind,
            "frames": [f0, f1], "distance": rnd(dist, 3), "lens": a["lens"], "moves": moves,
            "focus": focus.name if focus else None,
            "notes": ["Animate the rig, not the camera: the camera only aims at the AIM empty.",
                      "Move on one axis per shot with ease in and out; translation plus pan plus tilt in one move reads as a mistake.",
                      "Focus pulls move the FOCUS empty, never the f-stop."]}
