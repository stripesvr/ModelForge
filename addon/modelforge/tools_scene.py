"""Scene building: lights, cameras, world, final renders, imports, curves and text."""
import glob
import math
import os
import time

import bpy
from mathutils import Matrix, Vector

from . import core
from . import tools_eye as eye
from .core import ToolError, tool, rnd

LIGHT_PREFIX = "MF_Light_"


def _link(obj):
    core.scene().collection.objects.link(obj)
    return obj


def _aim(obj, target):
    d = Vector(target) - obj.location
    if d.length > 1e-9:
        obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def _deg(e):
    return rnd([math.degrees(x) for x in e], 3)


def _new_light(name, kind, loc, look_at, energy, color, size, spot=45.0):
    d = bpy.data.lights.new(name, kind)
    d.energy = energy
    d.color = core.to_linear(list(color)[:3])
    if kind == "AREA":
        d.size = size
    elif kind == "SUN":
        d.angle = math.radians(min(60.0, max(0.1, size * 5)))
    else:
        d.shadow_soft_size = size / 2
    if kind == "SPOT":
        d.spot_size = math.radians(spot)
    o = _link(bpy.data.objects.new(name, d))
    o.location = loc
    if look_at is not None:
        _aim(o, look_at)
    return o


@tool("light_create")
def light_create(a):
    energy = a.get("energy")
    if energy is None:
        energy = 3.0 if a["type"] == "SUN" else 500.0
    o = _new_light(a["name"], a["type"], a["location"], a.get("look_at"), energy, a["color"], a["size"], a["spot_angle_deg"])
    return {"object": o.name, "type": a["type"], "energy": energy, "location": rnd(o.location), "rotation_deg": _deg(o.rotation_euler)}


def set_world(color=None, strength=1.0, hdri=None, rotation_deg=0.0):
    sc = core.scene()
    w = sc.world
    if w is None:
        w = sc.world = bpy.data.worlds.new("World")
    w.use_nodes = True
    nt = w.node_tree
    bg = next((n for n in nt.nodes if n.type == "BACKGROUND"), None)
    out = next((n for n in nt.nodes if n.type == "OUTPUT_WORLD"), None)
    if bg is None or out is None:
        nt.nodes.clear()
        bg, out = nt.nodes.new("ShaderNodeBackground"), nt.nodes.new("ShaderNodeOutputWorld")
        out.location = (250, 0)
        nt.links.new(bg.outputs[0], out.inputs["Surface"])
    for n in [n for n in nt.nodes if n.name.startswith("mf_env")]:
        nt.nodes.remove(n)
    bg.inputs["Strength"].default_value = strength
    if hdri:
        path = os.path.abspath(bpy.path.abspath(hdri))
        if not os.path.isfile(core.long_path(path)):
            raise ToolError("FILE_NOT_FOUND", "No HDRI file at %s" % path)
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        mp, tc = nt.nodes.new("ShaderNodeMapping"), nt.nodes.new("ShaderNodeTexCoord")
        env.name, mp.name, tc.name = "mf_env", "mf_env_map", "mf_env_coord"
        env.location, mp.location, tc.location = (-300, 0), (-500, 0), (-700, 0)
        env.image = bpy.data.images.load(path, check_existing=True)
        mp.inputs["Rotation"].default_value = (0, 0, math.radians(rotation_deg))
        nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    elif color is not None:
        lin = core.to_linear(list(color)[:3])
        for link in list(bg.inputs["Color"].links):
            nt.links.remove(link)
        bg.inputs["Color"].default_value = lin + [1.0]
        w.color = lin
    return w


@tool("world_set")
def world_set(a):
    if a.get("color") is None and not a.get("hdri"):
        raise ToolError("MISSING_ARGUMENT", "Pass color or hdri")
    w = set_world(a.get("color"), a["strength"], a.get("hdri"), a["rotation_deg"])
    return {"world": w.name, "color": a.get("color"), "strength": a["strength"], "hdri": a.get("hdri")}


_PRESETS = {
    # name: world colour, [(suffix, type, direction from the subject, watts per m2 at the subject, size factor, colour)]
    "three_point": ((0.32, 0.32, 0.34), [("Key", "AREA", (-1.0, -1.2, 1.1), 55, 1.0, (1.0, 0.96, 0.9)),
                                         ("Fill", "AREA", (1.3, -0.8, 0.3), 16, 1.6, (0.85, 0.9, 1.0)),
                                         ("Rim", "AREA", (0.4, 1.2, 0.9), 45, 0.8, (1.0, 1.0, 1.0))]),
    "studio_soft": ((0.35, 0.35, 0.36), [("Left", "AREA", (-1.2, -0.8, 0.6), 30, 2.2, (1, 1, 1)),
                                         ("Right", "AREA", (1.2, -0.8, 0.6), 30, 2.2, (1, 1, 1)),
                                         ("Top", "AREA", (0.0, 0.0, 1.5), 25, 2.5, (1, 1, 1))]),
    "outdoor_sun": ((0.55, 0.72, 0.95), [("Sun", "SUN", (-0.6, -0.8, 1.3), 4.0, 0.3, (1.0, 0.95, 0.85))]),
    "product": ((0.8, 0.8, 0.8), [("Top", "AREA", (0.0, -0.3, 1.6), 60, 2.0, (1, 1, 1)),
                                  ("Front", "AREA", (0.0, -1.5, 0.4), 18, 2.0, (1, 1, 1))]),
}


@tool("lighting_preset")
def lighting_preset(a):
    objs = core.get_objs(a.get("objects"))
    lo, hi = core.world_bbox(objs)
    center = (lo + hi) / 2
    radius = max(0.05, (hi - lo).length / 2)
    dist = radius * 3.0
    for o in list(core.scene_objects()):
        if o.name.startswith(LIGHT_PREFIX) and o.type == "LIGHT":
            data = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if data.users == 0:
                bpy.data.lights.remove(data)
    world_col, lights = _PRESETS[a["preset"]]
    made = []
    for suffix, kind, direction, power, size_f, color in lights:
        d = Vector(direction).normalized()
        if kind == "SUN":
            energy = power * a["strength"]
        else:   # an area light's brightness at the subject falls with distance squared
            energy = power * a["strength"] * dist * dist
        o = _new_light(LIGHT_PREFIX + suffix, kind, center + d * dist, center, energy, color, radius * size_f)
        made.append(o.name)
    col = a.get("world_color") or world_col
    set_world(col, 1.0)
    return {"preset": a["preset"], "lights": made, "world_color": list(col), "distance": round(dist, 4)}


@tool("camera_create")
def camera_create(a):
    cd = bpy.data.cameras.new(a["name"])
    cd.lens = a["lens"]
    cam = _link(bpy.data.objects.new(a["name"], cd))
    if a.get("view"):
        objs = core.get_objs(a.get("objects"))
        cs = eye.camera_setup(a["view"], objs, 1.2, a["orthographic"], a["lens"])
        cam.matrix_world = cs["matrix"]
        if a["orthographic"]:
            cd.type = "ORTHO"
            cd.ortho_scale = cs["ortho_scale"]
        else:
            # fit every corner of the subject into the frame for this picture shape (a tall subject in a wide frame
            # used to be cut off)
            from . import tools_craft as craft
            m = cs["matrix"]
            right, up, d = m.col[0].to_3d(), m.col[1].to_3d(), m.col[2].to_3d()
            r = core.scene().render
            pts = craft._corners(objs)
            dist = craft.fit_distance(pts, cs["center"], d, right, up, a["lens"], r.resolution_x / float(max(1, r.resolution_y)), 0.08)
            cam.matrix_world = eye.basis_matrix(right, up, d, cs["center"] + d * dist)
            cd.clip_end = max(cd.clip_end, dist * 4 + 10.0)
        cd.clip_end = max(cd.clip_end, cs["clip_end"])
    elif a.get("location") is not None:
        cam.location = a["location"]
        if a.get("look_at") is not None:
            _aim(cam, a["look_at"])
        if a["orthographic"]:
            cd.type = "ORTHO"
    else:
        raise ToolError("MISSING_ARGUMENT", "Pass view (to frame objects) or location (with look_at)")
    if a.get("dof_distance"):
        cd.dof.use_dof = True
        cd.dof.focus_distance = a["dof_distance"]
        cd.dof.aperture_fstop = a["fstop"]
    if a["make_active"]:
        core.scene().camera = cam
    core.view_layer().update()
    return {"object": cam.name, "location": rnd(cam.matrix_world.translation), "rotation_deg": _deg(cam.matrix_world.to_euler()),
            "lens": cd.lens, "orthographic": cd.type == "ORTHO", "active": core.scene().camera is cam}


def _settings():
    sc = core.scene()
    r = sc.render
    eng = r.engine
    name = {"CYCLES": "cycles", "BLENDER_WORKBENCH": "workbench"}.get(eng, "eevee")
    samples = sc.cycles.samples if eng == "CYCLES" else getattr(sc.eevee, "taa_render_samples", None) if name == "eevee" else None
    return {"engine": name, "resolution": [r.resolution_x, r.resolution_y], "samples": samples, "transparent": r.film_transparent,
            "fps": r.fps, "frame_start": sc.frame_start, "frame_end": sc.frame_end, "view_transform": sc.view_settings.view_transform,
            "exposure": round(sc.view_settings.exposure, 3), "camera": sc.camera.name if sc.camera else None,
            "cycles_device": sc.cycles.device if hasattr(sc, "cycles") else None}


@tool("render_settings")
def render_settings(a):
    sc = core.scene()
    r = sc.render
    if a.get("engine"):
        r.engine = {"eevee": eye._eevee_id(), "cycles": "CYCLES", "workbench": "BLENDER_WORKBENCH"}[a["engine"]]
    if a.get("resolution"):
        r.resolution_x, r.resolution_y = a["resolution"]
        r.resolution_percentage = 100
    if a.get("samples"):
        if r.engine == "CYCLES":
            sc.cycles.samples = a["samples"]
        elif hasattr(sc.eevee, "taa_render_samples"):
            sc.eevee.taa_render_samples = a["samples"]
    if a.get("transparent") is not None:
        r.film_transparent = a["transparent"]
    if a.get("fps"):
        r.fps = a["fps"]
    if a.get("frame_start") is not None:
        sc.frame_start = a["frame_start"]
    if a.get("frame_end") is not None:
        sc.frame_end = a["frame_end"]
    if a.get("view_transform"):
        try:
            sc.view_settings.view_transform = a["view_transform"]
        except TypeError:
            ids = [e.identifier for e in sc.view_settings.bl_rna.properties["view_transform"].enum_items]
            raise ToolError("BAD_ARGUMENT", "No view transform %r" % a["view_transform"], hint="Available: %s" % ids)
    if a.get("exposure") is not None:
        sc.view_settings.exposure = a["exposure"]
    if a.get("denoise") is not None:
        sc.cycles.use_denoising = a["denoise"]
    if a.get("device"):
        from . import tools_editors
        tools_editors.set_cycles_device(a["device"])
    return _settings()


_FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".exr": "OPEN_EXR", ".mp4": "FFMPEG"}


def _world_brightness(sc):
    w = sc.world
    if w is None:
        return 0.0, False
    if not w.use_nodes or w.node_tree is None:
        return float(max(w.color)), False
    bg = next((n for n in w.node_tree.nodes if n.type == "BACKGROUND"), None)
    if bg is None:
        return 0.0, False
    if bg.inputs["Color"].links:
        return 1.0, True                                    # an HDRI or other texture: leave it alone
    return float(max(bg.inputs["Color"].default_value[:3])) * float(bg.inputs["Strength"].default_value), False


def _fix_background(sc, path, info):
    """A subject floating in a black void is the commonest failed presentation picture. When most of the frame is black
    and the world itself is black, give the world a neutral studio grey and render again."""
    if info["black_fraction"] <= 0.3 or sc.render.film_transparent:
        return False
    level, textured = _world_brightness(sc)
    gain = 2.0 ** sc.view_settings.exposure               # strong lights push exposure down, which darkens the world too
    if textured or level * gain > 0.02:                    # linear light as it reaches the screen; about 0.15 displayed
        return False
    set_world((0.45, 0.45, 0.47), max(1.0, min(64.0, 1.0 / gain)))
    sc.render.filepath = core.render_target(path)
    bpy.ops.render.render(write_still=True)
    core.land_file(sc.render.filepath, path)
    return True


def _check_picture(sc, path, fix, background=False):
    info = _check_exposure(sc, path, fix)
    if background and _fix_background(sc, path, info):
        was = info["black_fraction"]
        info = _check_exposure(sc, path, fix)
        info["background_changed"] = ("%d%% of the picture was black or near-black empty background, so the world colour was set to a neutral "
                                      "grey [0.45, 0.45, 0.47]. Pass auto_background=false to keep a black world." % round(was * 100))
    return info


def _check_exposure(sc, path, fix):
    """Measure a rendered still. Blown-out or near-black pictures are the most common presentation failure, so when
    fix is on the exposure is corrected and the picture rendered again (at most twice)."""
    import math
    import numpy as np
    r = sc.render
    start = sc.view_settings.exposure
    info = {}
    for attempt in range(5):
        img = eye.read_png(path)[..., :3]
        top = img.max(axis=2)
        clipped = float((top > 0.985).mean())
        black = float((top < 0.1).mean())                 # black or nearly black on screen
        high = float(np.percentile(top, 98))
        info = {"clipped_fraction": round(clipped, 4), "black_fraction": round(black, 4), "exposure": round(sc.view_settings.exposure, 2)}
        stops = 0.0
        if clipped > 0.02:
            stops = -min(2.5, 0.8 + 4.0 * clipped)
        elif high < 0.45 and high > 1e-3:
            stops = min(3.0, 2.2 * math.log2(0.8 / high))
        if not fix or attempt == 4 or abs(stops) < 0.1:
            break
        sc.view_settings.exposure = max(-6.0, min(6.0, sc.view_settings.exposure + stops))
        r.filepath = core.render_target(path)
        bpy.ops.render.render(write_still=True)
        core.land_file(r.filepath, path)
    if abs(sc.view_settings.exposure - start) > 1e-6:
        info["exposure_changed_from"] = round(start, 2)
    warn = []
    if info["clipped_fraction"] > 0.02:
        warn.append("parts of the picture are blown out to white: lower the light strength")
    if info["black_fraction"] > 0.3:
        warn.append("%d%% of the picture is black or near-black: studio_shot adds a backdrop, lights and framing in one call"
                    % round(info["black_fraction"] * 100))
    if warn:
        info["warnings"] = warn
    return info


@tool("render_final")
def render_final(a):
    sc = core.scene()
    r = sc.render
    path = os.path.abspath(bpy.path.abspath(a["filepath"]))
    base, ext = os.path.splitext(path)
    fmt = _FORMATS.get(ext.lower())
    if fmt is None:
        raise ToolError("BAD_ARGUMENT", "Unsupported output type %r" % ext, hint="Use .png, .jpg, .exr, or .mp4 with animation.")
    if fmt == "FFMPEG" and not a["animation"]:
        raise ToolError("BAD_ARGUMENT", "An .mp4 needs animation=true")
    cam = core.get_obj(a["camera"]) if a.get("camera") else sc.camera
    se = sc.sequence_editor
    strips = list(getattr(se, "strips", None) or getattr(se, "sequences", [])) if se else []
    edit_only = bool(strips) and not any(s.type == "SCENE" for s in strips)      # a video edit needs no 3D camera
    if (cam is None or cam.type != "CAMERA") and not edit_only:
        raise ToolError("NO_CAMERA", "The scene has no camera to render through",
                        hint="Call camera_create (view=three_quarter frames the model) and lighting_preset first.")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    f0 = a.get("frame_start", sc.frame_start) if a["animation"] else a.get("frame", sc.frame_current)
    f1 = a.get("frame_end", sc.frame_end) if a["animation"] else f0
    if f1 < f0:
        raise ToolError("BAD_ARGUMENT", "frame_end is before frame_start")
    ims = r.image_settings
    saved = {"filepath": r.filepath, "ext": r.use_file_extension, "camera": sc.camera, "frame": sc.frame_current,
             "range": (sc.frame_start, sc.frame_end), "media": getattr(ims, "media_type", None), "fmt": ims.file_format, "mode": ims.color_mode}
    t0 = time.time()
    backups, files = [], []
    picture = None
    try:
        sc.camera = cam
        if hasattr(ims, "media_type"):
            ims.media_type = "VIDEO" if fmt == "FFMPEG" else "IMAGE"
        ims.file_format = fmt
        if fmt == "FFMPEG":
            r.ffmpeg.format = "MPEG4"
            r.ffmpeg.codec = "H264"
        else:
            ims.color_mode = "RGBA" if (r.film_transparent and fmt != "JPEG") else "RGB"
        if not a["animation"]:
            backups.append(core.backup_existing(path))
            r.use_file_extension = False
            r.filepath = core.render_target(path)
            sc.frame_set(f0)
            bpy.ops.render.render(write_still=True)
            core.land_file(r.filepath, path)
            files = [path]
            if fmt == "PNG" and not edit_only:
                picture = _check_picture(sc, path, a["auto_exposure"], a["auto_background"])
        else:
            sc.frame_start, sc.frame_end = f0, f1
            if fmt == "FFMPEG":
                backups.append(core.backup_existing(path))
                r.use_file_extension = False
                r.filepath = path
                before = set(glob.glob(base + "*"))
                bpy.ops.render.render(animation=True)
                if not os.path.isfile(core.long_path(path)):   # some versions add the frame range to the name
                    new = sorted(set(glob.glob(base + "*")) - before)
                    if new:
                        os.replace(new[0], path)
                files = [path]
            else:
                expected = ["%s_%04d%s" % (base, f, ext) for f in range(f0, f1 + 1)]
                backups += [core.backup_existing(p) for p in expected]
                r.use_file_extension = True
                r.filepath = base + "_"
                bpy.ops.render.render(animation=True)
                files = expected
        missing = [p for p in files if not os.path.isfile(p)]
        if missing:
            raise ToolError("RENDER_FAILED", "The render finished but %d file(s) were not written, e.g. %s" % (len(missing), missing[0]))
    finally:
        r.filepath, r.use_file_extension, sc.camera = saved["filepath"], saved["ext"], saved["camera"]
        sc.frame_start, sc.frame_end = saved["range"]
        try:
            if saved["media"] is not None:
                ims.media_type = saved["media"]
            ims.file_format = saved["fmt"]
            ims.color_mode = saved["mode"]
        except TypeError:
            pass
        sc.frame_set(saved["frame"])
    out = {"frames": [f0, f1], "engine": _settings()["engine"], "resolution": [r.resolution_x, r.resolution_y],
           "backup": [b for b in backups if b] or None, "seconds": round(time.time() - t0, 2)}
    if len(files) == 1:
        out["filepath"] = files[0]
        out["size_bytes"] = os.path.getsize(files[0])
    else:
        out["files"] = files
    out["images"] = [files[0]] if fmt != "FFMPEG" else []
    if picture:
        out["picture"] = picture
    framing = _framing_warning(cam)
    if framing:
        out["warning"] = framing
    return out


def _framing_warning(cam):
    """A beauty render where the subject is small or off-centre is the commonest presentation mark-down."""
    try:
        from bpy_extras.object_utils import world_to_camera_view
        from .tools_craft import subjects
        cam = cam or core.scene().camera
        objs = [o for o in subjects(None) if o.type == "MESH" and o.visible_get() and not o.name.startswith("MF_Stage")]
        if cam is None or not objs:
            return None
        lo, hi = core.world_bbox(objs)
        pts = [world_to_camera_view(core.scene(), cam, Vector((x, y, z))) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
        if any(p.z <= 0 for p in pts):
            return "Part of the model is behind the camera. studio_shot filepath=... frames it properly."
        xs, ys = [p.x for p in pts], [p.y for p in pts]
        fill = max(min(1, max(xs)) - max(0, min(xs)), min(1, max(ys)) - max(0, min(ys)))
        cx = (max(0, min(xs)) + min(1, max(xs))) / 2 - 0.5
        cy = (max(0, min(ys)) + min(1, max(ys))) / 2 - 0.5
        if min(xs) < -0.02 or max(xs) > 1.02 or min(ys) < -0.02 or max(ys) > 1.02:
            return "The model is cut off at the frame edge. studio_shot filepath=... frames the whole model."
        if fill < 0.5 or abs(cx) > 0.15 or abs(cy) > 0.15:
            return ("The model fills only %d%% of the frame%s: reviewers mark that down. Use studio_shot filepath=... instead, "
                    "which frames and lights it." % (round(fill * 100), " and is off-centre" if abs(cx) > 0.15 or abs(cy) > 0.15 else ""))
    except Exception:
        return None
    return None


@tool("import_model")
def import_model(a):
    path = os.path.abspath(bpy.path.abspath(a["filepath"]))
    if not os.path.isfile(core.long_path(path)):
        raise ToolError("FILE_NOT_FOUND", "No file at %s" % path)
    ext = os.path.splitext(path)[1].lower()
    before = set(core.scene().objects)
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    elif ext == ".stl":
        bpy.ops.wm.stl_import(filepath=path)
    elif ext == ".ply":
        bpy.ops.wm.ply_import(filepath=path)
    elif ext == ".blend":
        if bpy.data.filepath and os.path.normcase(os.path.abspath(bpy.data.filepath)) == os.path.normcase(path):
            raise ToolError("BAD_ARGUMENT", "That is the file that is open now")
        with bpy.data.libraries.load(path, link=False) as (src, dst):
            dst.objects = list(src.objects)
        for o in dst.objects:
            if o is not None:
                _link(o)
    else:
        raise ToolError("BAD_ARGUMENT", "Cannot import %r files" % ext, hint="Supported: .glb .gltf .fbx .obj .stl .ply .blend")
    core.ensure_object_mode()
    new = [o for o in core.scene().objects if o not in before]
    if not new:
        raise ToolError("IMPORT_EMPTY", "The file loaded but added no objects")
    core.view_layer().update()
    roots = [o for o in new if o.parent not in new]
    geo = [o for o in new if o.type in ("MESH", "CURVE", "SURFACE", "FONT", "META")] or new
    if a.get("scale_to_height"):
        lo, hi = core.world_bbox(geo)
        h = hi.z - lo.z
        if h > 1e-9:
            m = Matrix.Scale(a["scale_to_height"] / h, 4)
            for o in roots:
                o.matrix_world = m @ o.matrix_world
            core.view_layer().update()
    if a["on_ground"]:
        lo, _hi = core.world_bbox(geo)
        for o in roots:
            o.matrix_world = Matrix.Translation((0, 0, -lo.z)) @ o.matrix_world
        core.view_layer().update()
    return {"filepath": path, "format": ext[1:], "objects": [o.name for o in new], "bounds": core.bbox_dict(geo)}


@tool("curve_create")
def curve_create(a):
    pts = a["points"]
    cd = bpy.data.curves.new(a["name"], "CURVE")
    cd.dimensions = "3D"
    kind = a["kind"].upper()
    sp = cd.splines.new(kind)
    if kind == "BEZIER":
        sp.bezier_points.add(len(pts) - 1)
        for bp, p in zip(sp.bezier_points, pts):
            bp.co = p
            bp.handle_left_type = bp.handle_right_type = "AUTO"
    else:
        sp.points.add(len(pts) - 1)
        for sp_p, p in zip(sp.points, pts):
            sp_p.co = (p[0], p[1], p[2], 1.0)
        if kind == "NURBS":
            sp.use_endpoint_u = True
            sp.order_u = min(4, len(pts))
    sp.use_cyclic_u = a["closed"]
    cd.bevel_depth = a["bevel_depth"]
    cd.bevel_resolution = a["bevel_resolution"]
    cd.extrude = a["extrude"]
    cd.use_fill_caps = a["fill_caps"]
    o = _link(bpy.data.objects.new(a["name"], cd))
    core.view_layer().update()
    return {"object": o.name, "kind": a["kind"], "points": len(pts), "length": round(sp.calc_length(), 5)}


def _convert(o, target):
    for x in core.scene_objects():
        x.select_set(False)
    core.set_active(o)
    o.select_set(True)
    bpy.ops.object.convert(target=target)
    return core.active_object()


@tool("text_create")
def text_create(a):
    cd = bpy.data.curves.new(a["name"], "FONT")
    cd.body = a["text"]
    cd.size = a["size"]
    cd.extrude = a["extrude"]
    cd.bevel_depth = a["bevel_depth"]
    cd.align_x = a["align"]
    o = _link(bpy.data.objects.new(a["name"], cd))
    o.location = a["location"]
    o.rotation_euler = [math.radians(x) for x in a["rotation_deg"]]
    core.view_layer().update()
    if a["to_mesh"]:
        o = _convert(o, "MESH")
    return {"object": o.name, "type": o.type, "dimensions": rnd(o.dimensions)}


@tool("object_convert")
def object_convert(a):
    o = core.get_obj(a, required=True)
    if o.type == a["target"]:
        raise ToolError("BAD_ARGUMENT", "%r is already a %s" % (o.name, o.type))
    try:
        o = _convert(o, a["target"])
    except RuntimeError as e:
        raise ToolError("CANNOT_CONVERT", "%r (%s) cannot become a %s: %s" % (o.name, o.type, a["target"], str(e).strip()[:160]))
    return {"object": o.name, "type": o.type, "verts": len(o.data.vertices) if o.type == "MESH" else None}
