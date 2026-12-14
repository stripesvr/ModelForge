"""The "eye": cameras, references, offscreen renders and silhouette comparison."""
import json
import math
import os
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import core
from .core import ToolError, rnd, tool

IOU_THRESHOLD = 0.92
FLATTEN_DELTA = 0.005

# view -> (right, up) of the image; the camera sits along right x up and looks back at the model
_VIEWS = {
    "front": ((1, 0, 0), (0, 0, 1)),
    "back": ((-1, 0, 0), (0, 0, 1)),
    "right": ((0, 1, 0), (0, 0, 1)),
    "left": ((0, -1, 0), (0, 0, 1)),
    "top": ((1, 0, 0), (0, 1, 0)),
    "bottom": ((-1, 0, 0), (0, 1, 0)),
}
_OBLIQUE = {"three_quarter": (1.0, -1.0, 0.7), "three_quarter_back": (-1.0, 1.0, 0.7)}

CATEGORY_SIZES = {  # (height, width) in meters, typical values used only when no measurement is given
    "chair": (0.9, 0.5), "table": (0.75, 1.5), "desk": (0.75, 1.4), "mug": (0.1, 0.12), "cup": (0.1, 0.08),
    "bottle": (0.25, 0.08), "car": (1.45, 4.5), "truck": (2.0, 5.5), "human": (1.75, 0.5), "person": (1.75, 0.5),
    "character": (1.75, 0.5), "door": (2.0, 0.9), "sword": (1.0, 0.2), "tree": (6.0, 4.0), "house": (6.0, 10.0),
    "lamp": (0.5, 0.25), "vase": (0.3, 0.15), "barrel": (0.9, 0.6), "crate": (0.5, 0.5), "sofa": (0.85, 2.0),
    "bed": (0.6, 2.0), "phone": (0.15, 0.07), "book": (0.24, 0.16), "toy": (0.15, 0.2),
}


def view_basis(view):
    if view in _VIEWS:
        right, up = Vector(_VIEWS[view][0]), Vector(_VIEWS[view][1])
        return right, up, right.cross(up)
    if view in _OBLIQUE:
        d = Vector(_OBLIQUE[view]).normalized()
        right = Vector((0, 0, 1)).cross(d).normalized()
        return right, d.cross(right).normalized(), d
    raise ToolError("BAD_ARGUMENT", "Unknown view %r" % view, hint="Views: %s" % (list(_VIEWS) + list(_OBLIQUE)))


def basis_matrix(right, up, d, origin):
    m = Matrix.Identity(4)
    for i in range(3):
        m[i][0], m[i][1], m[i][2], m[i][3] = right[i], up[i], d[i], origin[i]
    return m


def axis_label(v):
    for i, n in enumerate("XYZ"):
        if abs(abs(v[i]) - 1.0) < 1e-6:
            return ("+" if v[i] > 0 else "-") + n
    return "oblique"


def _corners(lo, hi):
    return [Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]


def frame(view, objs, margin=1.15):
    """Center, width and height (meters, in the view plane) that enclose the objects."""
    right, up, d = view_basis(view)
    lo, hi = core.world_bbox(objs)
    pts = _corners(lo, hi)
    us, vs, ws = [p.dot(right) for p in pts], [p.dot(up) for p in pts], [p.dot(d) for p in pts]
    center = right * (min(us) + max(us)) / 2 + up * (min(vs) + max(vs)) / 2 + d * (min(ws) + max(ws)) / 2
    w, h = max(max(us) - min(us), 1e-4) * margin, max(max(vs) - min(vs), 1e-4) * margin
    return center, w, h, max(ws) - min(ws), (lo, hi)


# --------------------------------------------------------------------------- pixels

def image_to_array(img):
    """RGBA float array, row 0 at the top."""
    w, h = img.size
    if w == 0 or h == 0:
        raise ToolError("IMAGE_UNREADABLE", "Image %r has no pixels (missing file or unsupported format)" % img.filepath)
    ch = img.channels
    buf = np.empty(w * h * ch, dtype=np.float32)
    img.pixels.foreach_get(buf)
    arr = buf.reshape(h, w, ch)[::-1]
    if ch == 4:
        return arr
    out = np.ones((h, w, 4), dtype=np.float32)
    if ch == 1:
        out[..., :3] = arr
    else:
        out[..., :min(ch, 3)] = arr[..., :3]
    return out


def read_png(path):
    tmp = None
    if os.name == "nt" and len(os.path.abspath(path)) >= 240:
        import shutil
        import tempfile
        tmp = os.path.join(tempfile.gettempdir(), "mf_in_%d.png" % os.getpid())
        shutil.copyfile(core.long_path(path), tmp)
    img = bpy.data.images.load(tmp or path, check_existing=False)
    try:
        return image_to_array(img).copy()
    finally:
        bpy.data.images.remove(img)
        if tmp:
            os.remove(tmp)


def write_png(path, arr):
    """arr: (h, w, 3 or 4) float, row 0 at the top."""
    h, w = arr.shape[:2]
    if arr.shape[2] == 3:
        arr = np.concatenate([arr, np.ones((h, w, 1), dtype=arr.dtype)], axis=2)
    img = bpy.data.images.new("mf_tmp_out", w, h, alpha=True)
    try:
        img.pixels.foreach_set(np.ascontiguousarray(arr[::-1], dtype=np.float32).ravel())
        img.file_format = "PNG"
        if os.name == "nt" and len(os.path.abspath(path)) >= 240:
            # Blender cannot save past Windows' 260-character limit: save somewhere short, then move
            import shutil
            import tempfile
            tmp = os.path.join(tempfile.gettempdir(), "mf_%d_%d.png" % (os.getpid(), id(img) & 0xFFFF))
            img.filepath_raw = tmp
            img.save()
            os.makedirs(core.long_path(os.path.dirname(os.path.abspath(path))), exist_ok=True)
            shutil.move(tmp, core.long_path(path))
        else:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            img.filepath_raw = path
            img.save()
    finally:
        bpy.data.images.remove(img)
    return path


def label_regions(mask):
    """Connected regions of a boolean mask, largest first. Each: area, bbox (x0,x1,y0,y1 exclusive ends),
    centroid (x, y), border (touches the image edge), runs [(y, x0, x1)]."""
    h, w = mask.shape
    parent = []

    def find(i):
        root = i
        while parent[root] != root:
            root = parent[root]
        while parent[i] != root:
            parent[i], i = root, parent[i]
        return root

    prev, runs = [], []
    for y in range(h):
        row = mask[y]
        if not row.any():
            prev = []
            continue
        d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        cur = []
        for s, e in zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist()):
            rid = len(parent)
            parent.append(rid)
            for ps, pe, pid in prev:
                if ps < e and pe > s:
                    ra, rb = find(rid), find(pid)
                    if ra != rb:
                        parent[ra] = rb
            cur.append((s, e, rid))
            runs.append((y, s, e, rid))
        prev = cur
    comps = {}
    for y, s, e, rid in runs:
        c = comps.setdefault(find(rid), {"area": 0, "x0": w, "x1": 0, "y0": h, "y1": 0, "sx": 0.0, "sy": 0.0, "runs": []})
        n = e - s
        c["area"] += n
        c["x0"], c["x1"] = min(c["x0"], s), max(c["x1"], e)
        c["y0"], c["y1"] = min(c["y0"], y), max(c["y1"], y + 1)
        c["sx"] += n * (s + e - 1) / 2.0
        c["sy"] += n * y
        c["runs"].append((y, s, e))
    out = []
    for c in comps.values():
        c["centroid"] = (c["sx"] / c["area"], c["sy"] / c["area"])
        c["border"] = c["x0"] == 0 or c["y0"] == 0 or c["x1"] == w or c["y1"] == h
        out.append(c)
    out.sort(key=lambda c: -c["area"])
    return out


def extract_silhouette(arr, crop=None):
    """Boolean mask of the subject in a reference image, with how it was found and whether it is clean.
    crop = [x0, y0, x1, y1] in pixels limits the subject to that box (the caller knows where it is)."""
    h, w = arr.shape[:2]
    alpha = arr[..., 3]
    info = {}
    if alpha.min() < 0.5 and 0.002 < float((alpha > 0.5).mean()) < 0.998:
        mask = alpha > 0.5
        info["method"] = "alpha"
        clean = True
    else:
        border = np.concatenate([arr[0, :, :3], arr[-1, :, :3], arr[:, 0, :3], arr[:, -1, :3]])
        bg = np.median(border, axis=0)
        spread = float(np.abs(border - bg).max(axis=1).mean())
        mask = np.abs(arr[..., :3] - bg).max(axis=2) > 0.12
        info["method"] = "background_threshold"
        info["background_rgb"] = rnd(bg, 3)
        info["border_noise"] = round(spread, 4)
        clean = spread < 0.04
        small = 0.005 * h * w
        for c in label_regions(~mask):  # fill pinholes left by highlights that match the background
            if not c["border"] and c["area"] < small:
                for y, s, e in c["runs"]:
                    mask[y, s:e] = True
    if crop is not None:
        x0, y0, x1, y1 = [int(round(v)) for v in crop]
        keep = np.zeros_like(mask)
        keep[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = True
        mask = mask & keep
        info["subject_px"] = [x0, y0, x1, y1]
    cov = float(mask.mean())
    info["coverage"] = round(cov, 4)
    if cov < 0.002 or cov > 0.97:
        clean = False
    regs = label_regions(mask) if cov > 0 else []
    if regs:
        main = regs[0]
        total = int(mask.sum())
        # The subject is the largest region plus any other sizeable piece (a model drawn in two parts). Specks of
        # glow, shadow or compression noise are not the subject: they are dropped, so they neither stretch the
        # measured size nor count in silhouette comparisons.
        # A thin separate part (an exhaust stack, an aerial) is far bigger than a speck, so the cut-off is low.
        small = 0.015 * main["area"]
        kept = [c for c in regs if c["area"] >= small]
        stray = sum(c["area"] for c in regs if c["area"] < small)
        if stray:
            clean_mask = np.zeros_like(mask)
            for c in kept:
                for y, s_, e_ in c["runs"]:
                    clean_mask[y, s_:e_] = True
            mask = clean_mask
        info["stray_fraction"] = round(stray / max(1, total), 4)
        info["parts"] = len(kept)
        if regs[0]["border"] and crop is None:
            info["touches_border"] = True
            clean = False
        info["bbox_px"] = [min(c["x0"] for c in kept), min(c["y0"] for c in kept), max(c["x1"] for c in kept), max(c["y1"] for c in kept)]
        bw, bh = info["bbox_px"][2] - info["bbox_px"][0], info["bbox_px"][3] - info["bbox_px"][1]
        info["aspect"] = round(bw / max(1, bh), 4)
    info["extractable"] = bool(clean)
    return mask, info


def resample_mask(mask, w, h):
    sh, sw = mask.shape
    if (sh, sw) == (h, w):
        return mask
    if sh >= h and sw >= w:  # area average when shrinking
        ys = (np.arange(h + 1) * sh / h).astype(int)
        xs = (np.arange(w + 1) * sw / w).astype(int)
        integ = np.zeros((sh + 1, sw + 1), dtype=np.float64)
        integ[1:, 1:] = mask.astype(np.float64).cumsum(0).cumsum(1)
        tot = integ[ys[1:]][:, xs[1:]] - integ[ys[:-1]][:, xs[1:]] - integ[ys[1:]][:, xs[:-1]] + integ[ys[:-1]][:, xs[:-1]]
        area = np.maximum(1, np.outer(ys[1:] - ys[:-1], xs[1:] - xs[:-1]))
        return tot / area > 0.5
    yi = np.minimum(sh - 1, ((np.arange(h) + 0.5) * sh / h).astype(int))
    xi = np.minimum(sw - 1, ((np.arange(w) + 0.5) * sw / w).astype(int))
    return mask[yi][:, xi]


# --------------------------------------------------------------------------- rendering

def _eevee_id():
    ids = [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
    for cand in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        if cand in ids:
            return cand
    return None


def _engine_chain(mode, engine):
    ee = _eevee_id()
    named = {"eevee": ee, "workbench": "BLENDER_WORKBENCH", "cycles": "CYCLES"}
    if engine != "auto":
        if named[engine] is None:
            raise ToolError("ENGINE_UNAVAILABLE", "Engine %r is not available in this Blender" % engine)
        return [named[engine]]
    if mode in ("albedo", "ids"):
        return ["BLENDER_WORKBENCH"]
    if mode == "shaded":
        chain = [ee, "BLENDER_WORKBENCH", "CYCLES"]
    else:
        chain = ["BLENDER_WORKBENCH", ee, "CYCLES"]
    return [c for c in chain if c]


def _override_material(mode):
    mat = bpy.data.materials.new("mf_tmp_override")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    if mode == "normals":
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        mad = nt.nodes.new("ShaderNodeVectorMath")
        mad.operation = "MULTIPLY_ADD"
        mad.inputs[1].default_value = (0.5, 0.5, 0.5)
        mad.inputs[2].default_value = (0.5, 0.5, 0.5)
        em = nt.nodes.new("ShaderNodeEmission")
        nt.links.new(geo.outputs["Normal"], mad.inputs[0])
        nt.links.new(mad.outputs[0], em.inputs["Color"])
        nt.links.new(em.outputs[0], out.inputs["Surface"])
    else:
        bsdf = nt.nodes.new("ShaderNodeBsdfDiffuse")
        bsdf.inputs["Color"].default_value = (0.6, 0.6, 0.6, 1)
        nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return mat


def render_to_file(path, cam_matrix, ortho_scale, res, mode, engine="auto", objs=None, isolate=False,
                   perspective_lens=None, clip_end=1000.0, poses=None, shift=None, extra_objects=None, world_override=None,
                   scene_lights=True):
    """Render through a throwaway scene so the user's scene settings are never touched."""
    core.ensure_object_mode()
    src = core.scene()
    temp = bpy.data.scenes.new("mf_tmp_render")
    temp.frame_set(src.frame_current)
    made = []
    errors = []
    try:
        pool = objs if (isolate and objs) else [o for o in core.scene_objects()
                                                if o.type in ("MESH", "CURVE", "SURFACE", "META", "FONT", "GREASEPENCIL", "CURVES", "POINTCLOUD", "VOLUME") and not o.hide_render]
        if poses:   # simulated objects only move in their own scene: render stand-ins placed where the simulation put them
            dg = bpy.context.evaluated_depsgraph_get()
            stand_ins = []
            for o in pool:
                if o.name in poses and o.type == "MESH":
                    # a plain mesh object: copying the original would enrol the copy in the simulation and reset its cache
                    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
                    c = bpy.data.objects.new("mf_tmp_pose", me)
                    c.matrix_world = poses[o.name]
                    made += [c, me]
                    stand_ins.append(c)
                else:
                    stand_ins.append(o)
            pool = stand_ins
        has_light = False
        for o in pool:
            temp.collection.objects.link(o)
        for o in extra_objects or []:          # lights, calibration balls or a floor the caller made for this render only
            temp.collection.objects.link(o)
            has_light = has_light or o.type == "LIGHT"
        if mode == "shaded" and scene_lights:
            for o in core.scene_objects():
                if o.type == "LIGHT" and not o.hide_render:
                    temp.collection.objects.link(o)
                    has_light = True
        camd = bpy.data.cameras.new("mf_tmp_cam")
        cam = bpy.data.objects.new("mf_tmp_cam", camd)
        made += [cam, camd]
        if perspective_lens:
            camd.type = "PERSP"
            camd.lens = perspective_lens
            camd.sensor_fit = "AUTO"
            camd.sensor_width = 36.0
            if shift:
                camd.shift_x, camd.shift_y = float(shift[0]), float(shift[1])
        else:
            camd.type = "ORTHO"
            camd.ortho_scale = ortho_scale
        camd.clip_start = 0.001
        camd.clip_end = clip_end
        cam.matrix_world = cam_matrix
        temp.collection.objects.link(cam)
        temp.camera = cam
        world = bpy.data.worlds.new("mf_tmp_world")
        made.append(world)
        world.color = (0.05, 0.05, 0.055)
        temp.world = world_override or world
        r = temp.render
        r.resolution_x, r.resolution_y, r.resolution_percentage = int(res[0]), int(res[1]), 100
        r.film_transparent = mode in ("silhouette", "albedo", "ids")
        if mode in ("ids", "normals", "silhouette", "albedo"):
            r.dither_intensity = 0.0           # analysis renders: noise would read as edges and colours
        r.use_file_extension = False
        try:
            r.image_settings.file_format = "PNG"
            r.image_settings.color_mode = "RGBA"
            r.image_settings.color_depth = "8"
        except Exception:
            pass
        try:
            temp.view_settings.view_transform = "Standard"
            temp.view_settings.look = "None"
        except Exception:
            pass
        r.filepath = core.render_target(path)
        used = None
        for eng in _engine_chain(mode, engine):
            cleanup = []
            try:
                r.engine = eng
                vl = temp.view_layers[0]
                vl.material_override = None
                if eng == "BLENDER_WORKBENCH":
                    sh = temp.display.shading
                    sh.show_shadows = False
                    sh.show_xray = False
                    if mode == "silhouette":
                        sh.light, sh.color_type = "FLAT", "SINGLE"
                        sh.single_color = (1, 1, 1)
                        temp.display.render_aa = "OFF"
                    elif mode == "ids":         # every object in its own flat colour (object.color), set by the caller
                        sh.light, sh.color_type = "FLAT", "OBJECT"
                        sh.show_cavity = False
                        sh.show_object_outline = False
                        temp.display.render_aa = "OFF"
                    elif mode == "albedo":      # textures and material colours exactly as authored, no lighting
                        sh.light, sh.color_type = "FLAT", "TEXTURE"
                        sh.show_cavity = False
                        temp.display.render_aa = "OFF"
                    elif mode == "normals":
                        sh.light, sh.color_type = "MATCAP", "SINGLE"
                        sh.single_color = (1, 1, 1)
                        sh.studio_light = "check_normal+y.exr"
                        temp.display.render_aa = "8"
                    elif mode == "clay":
                        sh.light, sh.color_type = "STUDIO", "SINGLE"
                        sh.single_color = (0.75, 0.75, 0.75)
                        sh.show_cavity = True
                        sh.cavity_type = "BOTH"
                        sh.cavity_ridge_factor, sh.cavity_valley_factor = 1.5, 2.5
                        sh.curvature_ridge_factor, sh.curvature_valley_factor = 1.5, 2.0
                        sh.show_specular_highlight = True
                        # a raking shadow: shallow cuts and steps show even when the camera looks straight at the face
                        sh.show_shadows = True
                        sh.shadow_intensity = 0.45
                        temp.display.light_direction = tuple((cam_matrix.to_3x3() @ Vector((-0.45, 0.6, 0.66))).normalized())
                        temp.display.shadow_focus = 0.6
                        temp.display.render_aa = "8"
                    else:
                        sh.light, sh.color_type = "STUDIO", "MATERIAL"
                        sh.show_cavity = True
                        temp.display.render_aa = "8"
                else:
                    if mode in ("clay", "normals"):
                        mat = _override_material(mode)
                        cleanup.append(mat)
                        vl.material_override = mat
                    if mode in ("clay", "shaded") and not has_light and world_override is None:
                        world.color = (0.35, 0.35, 0.37)
                        try:
                            world.use_nodes = True
                            bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
                            bg.inputs[0].default_value = (0.35, 0.35, 0.37, 1)
                            bg.inputs[1].default_value = 1.0
                        except Exception:
                            pass
                        sun_d = bpy.data.lights.new("mf_tmp_sun", "SUN")
                        sun_d.energy = 3.0
                        sun = bpy.data.objects.new("mf_tmp_sun", sun_d)
                        right, up, d = (Vector(cam_matrix.col[i][:3]) for i in range(3))
                        key_dir = (d + right * 0.6 + up * 0.8).normalized()
                        sun.matrix_world = basis_matrix(key_dir.orthogonal().normalized(),
                                                        key_dir.cross(key_dir.orthogonal().normalized()), key_dir, (0, 0, 0))
                        temp.collection.objects.link(sun)
                        cleanup += [sun, sun_d]
                    if eng == "CYCLES":
                        temp.cycles.samples = 16 if mode != "silhouette" else 1
                        temp.cycles.device = "CPU"
                if os.path.exists(core.long_path(path)):
                    os.remove(core.long_path(path))
                with bpy.context.temp_override(scene=temp):
                    bpy.ops.render.render(write_still=True, scene=temp.name)
                if not core.land_file(r.filepath, path):
                    raise RuntimeError("render finished but wrote no file")
                used = eng
            except Exception as e:  # noqa: BLE001 - try the next engine
                errors.append("%s: %s" % (eng, e))
            finally:
                for idb in cleanup:
                    _remove_id(idb)
            if used:
                break
        if not used:
            raise ToolError("RENDER_FAILED", "No render engine could produce an image", errors=errors,
                            hint="On a machine with no GPU and no display, run Blender under xvfb-run or pass engine=cycles.")
        return used
    finally:
        bpy.data.scenes.remove(temp)
        for idb in made:
            _remove_id(idb)
        if bpy.context.window and bpy.context.window.scene != src and src.name in bpy.data.scenes:
            try:
                bpy.context.window.scene = src
            except Exception:
                pass


def _remove_id(idb):
    try:
        if isinstance(idb, bpy.types.Object):
            bpy.data.objects.remove(idb, do_unlink=True)
        elif isinstance(idb, bpy.types.Mesh):
            bpy.data.meshes.remove(idb)
        elif isinstance(idb, bpy.types.Camera):
            bpy.data.cameras.remove(idb)
        elif isinstance(idb, bpy.types.Light):
            bpy.data.lights.remove(idb)
        elif isinstance(idb, bpy.types.World):
            bpy.data.worlds.remove(idb)
        elif isinstance(idb, bpy.types.Material):
            bpy.data.materials.remove(idb)
    except Exception:
        pass


def camera_setup(view, objs, margin=1.15, orthographic=True, lens=50.0):
    """Camera matrix and framing numbers for a standard view of the objects."""
    right, up, d = view_basis(view)
    center, w, h, depth, bounds = frame(view, objs, margin)
    radius = max((bounds[1] - bounds[0]).length / 2, 1e-3)
    if orthographic:
        dist = radius * 2 + 1.0
        lens_out = None
    else:
        fov = 2 * math.atan(18.0 / lens)  # 36 mm sensor
        dist = radius * margin / math.sin(fov / 2)
        lens_out = lens
    m = basis_matrix(right, up, d, center + d * dist)
    return {"matrix": m, "ortho_scale": max(w, h), "width": w, "height": h, "lens": lens_out,
            "clip_end": dist + radius * 2 + 10.0, "center": center, "bounds": bounds, "distance": dist}


@tool("camera_preset")
def camera_preset(a):
    objs = core.get_objs(a.get("objects"))
    cs = camera_setup(a["view"], objs, a["margin"], a["orthographic"])
    name = a.get("name") or "Cam_%s" % a["view"]
    cam = core.scene().objects.get(name)
    if cam is not None and cam.type != "CAMERA":
        raise ToolError("NAME_TAKEN", "%r exists and is not a camera" % name)
    if cam is None:
        cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
        core.scene().collection.objects.link(cam)
    cam.data.type = "ORTHO" if a["orthographic"] else "PERSP"
    cam.data.ortho_scale = cs["ortho_scale"]
    cam.data.clip_start, cam.data.clip_end = 0.001, cs["clip_end"]
    cam.parent = None
    cam.matrix_world = cs["matrix"]
    if a["set_active"]:
        core.scene().camera = cam
    core.view_layer().update()
    return {"camera": cam.name, "view": a["view"], "location": rnd(cam.matrix_world.translation),
            "ortho_scale": round(cs["ortho_scale"], 5) if a["orthographic"] else None,
            "framed": {"min": rnd(cs["bounds"][0]), "max": rnd(cs["bounds"][1])}}


def _render_view(a, path):
    objs = core.get_objs(a.get("objects"))
    res = a["resolution"]
    if a.get("camera"):
        cam = core.get_obj(a["camera"])
        if cam.type != "CAMERA":
            raise ToolError("NOT_A_CAMERA", "%r is not a camera" % cam.name)
        core.view_layer().update()
        persp = cam.data.type != "ORTHO"
        eng = render_to_file(path, cam.matrix_world.copy(), cam.data.ortho_scale, (res, res), a["mode"], a["engine"],
                             objs, a["isolate"], perspective_lens=cam.data.lens if persp else None, clip_end=cam.data.clip_end)
        return eng, (res, res), cam.name
    cs = camera_setup(a["view"], objs, 1.15, a["orthographic"])
    if a["orthographic"]:
        long_side = max(cs["width"], cs["height"])
        rx = max(16, int(round(res * cs["width"] / long_side)))
        ry = max(16, int(round(res * cs["height"] / long_side)))
    else:
        rx = ry = res
    eng = render_to_file(path, cs["matrix"], cs["ortho_scale"], (rx, ry), a["mode"], a["engine"], objs, a["isolate"],
                         perspective_lens=cs["lens"], clip_end=cs["clip_end"])
    return eng, (rx, ry), a["view"]


@tool("render_view")
def render_view(a):
    path = core.out_path(a.get("filepath"), "render_%s_%s" % (a.get("camera") or a["view"], a["mode"]))
    eng, res, view = _render_view(a, path)
    out = {"filepath": path, "view": view, "mode": a["mode"], "engine": eng, "resolution": list(res), "images": [path]}
    if a["mode"] == "silhouette":
        out["coverage"] = round(float((read_png(path)[..., 3] > 0.5).mean()), 5)
    return out


@tool("render_contact_sheet")
def render_contact_sheet(a):
    views = a["views"]
    if not views:
        raise ToolError("BAD_ARGUMENT", "views is empty")
    t = a["tile_resolution"]
    cols = int(math.ceil(math.sqrt(len(views))))
    rows = int(math.ceil(len(views) / cols))
    sheet = np.full((rows * t, cols * t, 4), 0.08, dtype=np.float32)
    sheet[..., 3] = 1.0
    tmp = os.path.join(core.out_dir(), "_tile.png")
    for i, v in enumerate(views):
        sub = dict(a, view=v, resolution=t, orthographic=True, engine="auto", camera=None)
        _render_view(sub, tmp)
        tile = read_png(tmp)
        th, tw = tile.shape[:2]
        y0 = (i // cols) * t + (t - th) // 2
        x0 = (i % cols) * t + (t - tw) // 2
        alpha = tile[..., 3:4]
        sheet[y0:y0 + th, x0:x0 + tw, :3] = tile[..., :3] * alpha + sheet[y0:y0 + th, x0:x0 + tw, :3] * (1 - alpha)
    for c in range(1, cols):
        sheet[:, c * t - 1:c * t + 1, :3] = 0.3
    for r_ in range(1, rows):
        sheet[r_ * t - 1:r_ * t + 1, :, :3] = 0.3
    if os.path.exists(tmp):
        os.remove(tmp)
    path = core.out_path(a.get("filepath"), "contact_%s" % a["mode"])
    write_png(path, sheet)
    return {"filepath": path, "views": views, "grid": [cols, rows], "images": [path]}


@tool("viewport_capture")
def viewport_capture(a):
    ctx = core.gui_context()
    if ctx is None:
        raise ToolError("NO_GUI", "Blender is running without a window, so there is no viewport to capture",
                        hint="Use render_view instead; it works headless.")
    area = ctx["area"]
    space = area.spaces.active
    rv3d = space.region_3d
    sc = core.scene()
    r = sc.render
    saved = (r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath, space.shading.type,
             space.overlay.show_wireframes, rv3d.view_perspective, rv3d.view_rotation.copy(), rv3d.view_location.copy(),
             rv3d.view_distance, r.image_settings.file_format)
    path = core.out_path(a.get("filepath"), "viewport")
    try:
        if a.get("view"):
            objs = core.get_objs(a.get("objects"))
            cs = camera_setup(a["view"], objs)
            right, up, d = view_basis(a["view"])
            rv3d.view_perspective = "ORTHO"
            rv3d.view_rotation = basis_matrix(right, up, d, (0, 0, 0)).to_quaternion()
            rv3d.view_location = cs["center"]
            rv3d.view_distance = max(cs["width"], cs["height"]) * 0.6
        if a["shading"] != "keep":
            space.shading.type = {"solid": "SOLID", "wireframe": "WIREFRAME", "material": "MATERIAL"}[a["shading"]]
        space.overlay.show_wireframes = a["wireframe_overlay"]
        reg = ctx["region"]
        long_side = max(reg.width, reg.height, 1)
        r.resolution_x = max(16, int(a["resolution"] * reg.width / long_side))
        r.resolution_y = max(16, int(a["resolution"] * reg.height / long_side))
        r.resolution_percentage = 100
        r.image_settings.file_format = "PNG"
        r.filepath = core.render_target(path)
        rv3d.update()
        bpy.ops.render.opengl(write_still=True, view_context=True)
        core.land_file(r.filepath, path)
        res = [r.resolution_x, r.resolution_y]
    finally:
        (r.resolution_x, r.resolution_y, r.resolution_percentage, r.filepath, space.shading.type,
         space.overlay.show_wireframes, rv3d.view_perspective, rv3d.view_rotation, rv3d.view_location,
         rv3d.view_distance, r.image_settings.file_format) = saved
    if not os.path.isfile(core.long_path(path)):
        raise ToolError("CAPTURE_FAILED", "The viewport render wrote no file", hint="Use render_view instead.")
    return {"filepath": path, "resolution": res, "images": [path]}


# --------------------------------------------------------------------------- references

_MASK_CACHE = {}


def get_ref(name):
    o = core.get_obj(name, required=True)
    if o.type == "CAMERA" and o.get("mf_photo"):
        raise ToolError("PHOTO_NOT_DRAWING", "%r is a photo, not an orthographic reference" % o.name,
                        hint="Use the photo_ tools for it: photo_match_camera, photo_compare, photo_point, line_compare.")
    if not o.get("mf_ref"):
        refs = [x.name for x in core.scene_objects() if x.get("mf_ref")]
        raise ToolError("NOT_A_REFERENCE", "%r is not a loaded reference" % o.name, hint="References: %s" % refs)
    return o


def ref_mask(ref):
    img = ref.data
    crop = list(ref["mf_subject_px"]) if ref.get("mf_subject_px") is not None else None
    outline = ref.get("mf_outline")
    key = (img.filepath, tuple(img.size), tuple(crop) if crop else None, outline)
    hit = _MASK_CACHE.get(ref.name)
    if hit and hit[0] == key:
        return hit[1], hit[2]
    from . import tools_photo
    mask, info = tools_photo.subject_mask(image_to_array(img), json.loads(outline) if outline else None, crop)
    _MASK_CACHE[ref.name] = (key, mask, info)
    return mask, info


def ref_geometry(ref):
    right, up, d = view_basis(ref["mf_axis"])
    return right, up, d, ref.matrix_world.translation.copy(), float(ref["mf_world_w"]), float(ref["mf_world_h"])


def _apply_ref_size(ref, w, h, center=None):
    ref["mf_world_w"], ref["mf_world_h"] = float(w), float(h)
    ref.empty_display_size = max(w, h)
    if center is not None:
        ref.location = center
    cam = core.scene().objects.get("Cam_" + ref.name)
    if cam is not None and cam.type == "CAMERA":
        right, up, d = view_basis(ref["mf_axis"])
        cam.data.ortho_scale = max(w, h)
        cam.matrix_world = basis_matrix(right, up, d, Vector(ref.location) + d * (max(w, h) * 2 + 1))
    core.view_layer().update()


def _bbox_world(ref, info):
    if "bbox_px" not in info:
        return None
    right, up, d, c, w, h = ref_geometry(ref)
    iw, ih = ref.data.size
    x0, y0, x1, y1 = info["bbox_px"]
    lo = c + right * ((x0 / iw - 0.5) * w) + up * ((0.5 - y1 / ih) * h)
    hi = c + right * ((x1 / iw - 0.5) * w) + up * ((0.5 - y0 / ih) * h)
    return {"min": rnd([min(a_, b_) for a_, b_ in zip(lo, hi)]), "max": rnd([max(a_, b_) for a_, b_ in zip(lo, hi)]),
            "width": round((x1 - x0) / iw * w, 5), "height": round((y1 - y0) / ih * h, 5)}


def _subject_px(v, iw, ih):
    if len(v) != 4:
        raise ToolError("BAD_ARGUMENT", "subject_px must be [x0, y0, x1, y1] in image pixels from the top-left")
    x0, x1 = sorted((float(v[0]), float(v[2])))
    y0, y1 = sorted((float(v[1]), float(v[3])))
    x0, y0, x1, y1 = max(0.0, x0), max(0.0, y0), min(float(iw), x1), min(float(ih), y1)
    if x1 - x0 < 2 or y1 - y0 < 2:
        raise ToolError("BAD_ARGUMENT", "subject_px %s is empty inside the %dx%d image" % (list(v), iw, ih))
    return [x0, y0, x1, y1]


@tool("reference_load")
def reference_load(a):
    path = os.path.abspath(bpy.path.abspath(a["filepath"]))
    if not os.path.isfile(core.long_path(path)):
        raise ToolError("FILE_NOT_FOUND", "Reference image not found: %s" % path,
                        hint="Continue with the views that exist and record the missing view as an assumption.")
    axis = a["axis"]
    name = a.get("name") or "Ref_%s" % axis
    if core.scene().objects.get(name) is not None:
        raise ToolError("NAME_TAKEN", "An object named %r already exists" % name, hint="Remove it with reference_remove or pass another name.")
    img = bpy.data.images.load(path, check_existing=False)
    iw, ih = img.size
    if iw == 0 or ih == 0:
        bpy.data.images.remove(img)
        raise ToolError("IMAGE_UNREADABLE", "Could not read image: %s" % path)
    right, up, d = view_basis(axis)
    ref = bpy.data.objects.new(name, None)
    ref.empty_display_type = "IMAGE"
    ref.data = img
    core.scene().collection.objects.link(ref)
    ref.matrix_world = basis_matrix(right, up, d, a["center"])
    ref["mf_ref"], ref["mf_axis"], ref["mf_path"] = 1, axis, path
    ref.use_empty_image_alpha = True
    ref.color = (1, 1, 1, a["opacity"])
    ref.show_empty_image_perspective = False
    ref.empty_image_depth = "BACK"
    ref.hide_render = True
    ref.hide_select = True
    if a.get("subject_px") is not None:
        ref["mf_subject_px"] = _subject_px(a["subject_px"], iw, ih)
    if a.get("outline_px"):
        ref["mf_outline"] = json.dumps(a["outline_px"])
    h = a["height"]
    _apply_ref_size(ref, h * iw / ih, h)
    cam_name = None
    if a["camera_background"]:
        camd = bpy.data.cameras.new("Cam_" + name)
        cam = bpy.data.objects.new("Cam_" + name, camd)
        camd.type = "ORTHO"
        camd.show_background_images = True
        bg = camd.background_images.new()
        bg.image = img
        bg.alpha = a["opacity"]
        core.scene().collection.objects.link(cam)
        cam_name = cam.name
        _apply_ref_size(ref, h * iw / ih, h)
    mask, info = ref_mask(ref)
    sil = dict(info)
    sil["bbox_world"] = _bbox_world(ref, info)
    note = "Silhouette extracted by %s." % info["method"] if info["extractable"] else \
        "No clean silhouette could be extracted (%s); silhouette_compare will be unreliable for this view. " \
        "Use an image with a plain background or transparency, or rely on measure for this view." % info["method"]
    return {"reference": ref.name, "axis": axis, "image_size": [iw, ih], "world_size": rnd([ref["mf_world_w"], ref["mf_world_h"]]),
            "center": rnd(ref.location), "plane_axes": {"horizontal": axis_label(right), "vertical": axis_label(up)},
            "silhouette": sil, "camera": cam_name, "inventory_note": note,
            "check": "silhouette.bbox_px is where the subject was found, [x0, y0, x1, y1] from the top-left. Look at the image: if the "
                     "box is wrong (glow, shadow, a caption), pass subject_px to reference_calibrate."}


@tool("reference_calibrate")
def reference_calibrate(a):
    ref = get_ref(a["reference"])
    iw, ih = ref.data.size
    if a.get("subject_px") is not None:
        ref["mf_subject_px"] = _subject_px(a["subject_px"], iw, ih)
        core.STATE.get("compare_log", {}).pop(ref.name, None)          # earlier comparisons used another outline
    if a.get("outline_px") is not None:
        if a["outline_px"]:
            ref["mf_outline"] = json.dumps(a["outline_px"])
        elif "mf_outline" in ref:
            del ref["mf_outline"]
        core.STATE.get("compare_log", {}).pop(ref.name, None)
    mask, info = ref_mask(ref)
    assumption = None
    if a.get("pixel_a") is not None and a.get("pixel_b") is not None:
        px = math.dist(a["pixel_a"], a["pixel_b"])
        how = "pixels %s to %s" % (a["pixel_a"], a["pixel_b"])
    else:
        if "bbox_px" not in info:
            raise ToolError("NO_SILHOUETTE", "The reference has no extractable silhouette to measure",
                            hint="Pass pixel_a and pixel_b for a known distance instead.")
        x0, y0, x1, y1 = info["bbox_px"]
        px = (y1 - y0) if a["measure_axis"] == "vertical" else (x1 - x0)
        how = "silhouette %s extent" % a["measure_axis"]
    if px <= 0:
        raise ToolError("BAD_ARGUMENT", "Measured pixel distance is zero")
    target = a.get("target_length")
    if target is None:
        cat = (a.get("category") or "").strip().lower()
        sizes = CATEGORY_SIZES.get(cat)
        idx = 0 if a["measure_axis"] == "vertical" else 1
        if sizes:
            target = sizes[idx]
            assumption = "No measurement given: assumed a typical %s is %.2f m %s." % (cat, target, "tall" if idx == 0 else "wide")
        else:
            target = 1.0
            assumption = "No measurement and no known category given: assumed the subject is 1.00 m along the %s axis." % a["measure_axis"]
    elif target <= 0:
        raise ToolError("BAD_ARGUMENT", "target_length must be positive")
    mpp = target / px
    todo = [ref] + ([o for o in core.scene_objects() if o.get("mf_ref") and o != ref] if a["apply_to_all"] else [])
    for r_ in todo:
        rw, rh = r_.data.size
        center = None
        if a["ground"]:
            m_, inf = ref_mask(r_)
            if "bbox_px" in inf:
                right, up, d = view_basis(r_["mf_axis"])
                x0, y0, x1, y1 = inf["bbox_px"]
                u_c = ((x0 + x1) / 2.0 / rw - 0.5) * rw * mpp
                if r_["mf_axis"] in ("top", "bottom"):
                    v_c = (0.5 - (y0 + y1) / 2.0 / rh) * rh * mpp
                else:
                    v_c = (0.5 - y1 / rh) * rh * mpp  # silhouette bottom -> Z = 0
                cur = Vector(r_.location)
                center = right * (-u_c) + up * (-v_c) + d * cur.dot(d)
        _apply_ref_size(r_, rw * mpp, rh * mpp, center)
        if assumption:
            r_["mf_assumption"] = assumption
    return {"reference": ref.name, "meters_per_pixel": round(mpp, 8), "world_size": rnd([ref["mf_world_w"], ref["mf_world_h"]]),
            "center": rnd(ref.location), "measured_px": round(px, 2), "measured": how, "target_length": target,
            "silhouette_world": _bbox_world(ref, info), "assumption": assumption,
            "subject_px": info.get("bbox_px"), "subject_aspect": info.get("aspect"),
            "also_scaled": [r_.name for r_ in todo[1:]]}


@tool("reference_list")
def reference_list(a):
    refs, axes = [], set()
    for o in core.scene_objects():
        if not o.get("mf_ref"):
            continue
        mask, info = ref_mask(o)
        axes.add(o["mf_axis"])
        refs.append({"reference": o.name, "axis": o["mf_axis"], "filepath": o["mf_path"], "image_size": list(o.data.size),
                     "world_size": rnd([o["mf_world_w"], o["mf_world_h"]]), "center": rnd(o.location),
                     "silhouette_extractable": info["extractable"], "silhouette_world": _bbox_world(o, info),
                     "assumption": o.get("mf_assumption")})
    notes, missing = [], []
    pairs = (("front", "back"), ("right", "left"), ("top", "bottom"))
    for p, q in pairs:
        if p not in axes and q not in axes:
            missing.append(p)
            notes.append({"front": "No front or back view: depth profile across X is unknown; assume it follows the top view, or symmetry about the YZ plane.",
                          "right": "No side view: depth along Y is unknown; assume it from the top view or keep proportions typical for the category.",
                          "top": "No top view: the plan outline is unknown; assume the simplest footprint consistent with front and side."}[p])
        elif (p in axes) != (q in axes):
            have = p if p in axes else q
            other = q if have == p else p
            notes.append("No %s view: assuming it mirrors the %s view (symmetry)." % (other, have))
    photos = []
    for o in core.scene_objects():
        if o.type == "CAMERA" and o.get("mf_photo"):
            try:
                p = json.loads(o.get("mf_pose") or "{}")
            except ValueError:
                p = {}
            photos.append({"photo": o.name, "filepath": o["mf_path"], "image_size": list(o["mf_size"]), "camera_solved": bool(o.get("mf_solved")),
                           "pose": p or None, "parts": sorted(json.loads(o.get("mf_parts") or "{}"))})
    if photos and not refs:
        notes = ["Photos only: one photo measures two directions; take the third from subject_facts or a second photo."]
        missing = []
    elif not refs:
        notes = ["No references loaded."]
    return {"references": refs, "photos": photos, "missing_views": missing, "notes": notes}


@tool("reference_remove")
def reference_remove(a):
    ref = get_ref(a["reference"])
    name = ref.name
    img = ref.data
    cam = core.scene().objects.get("Cam_" + name)
    if cam is not None and cam.type == "CAMERA":
        bpy.data.objects.remove(cam, do_unlink=True)
    bpy.data.objects.remove(ref, do_unlink=True)
    _MASK_CACHE.pop(name, None)
    core.STATE.get("compare_log", {}).pop(name, None)
    if isinstance(img, bpy.types.Image) and img.users == 0:
        bpy.data.images.remove(img)
    return {"removed": name}


# --------------------------------------------------------------------------- silhouette comparison

def _verdict(entries, threshold):
    last = entries[-1]["iou"]
    reached = last >= threshold
    flattened = len(entries) >= 4 and (last - entries[-4]["iou"]) < FLATTEN_DELTA
    return {"best": max(e["iou"] for e in entries), "last": last, "iterations": len(entries),
            "reached_threshold": reached, "flattened": flattened, "done": reached or flattened}


@tool("silhouette_compare")
def silhouette_compare(a):
    o = core.scene().objects.get(a["reference"] or "")
    if o is not None and o.type == "CAMERA" and o.get("mf_photo"):   # a photo: compare through its solved camera
        from . import tools_photo
        return tools_photo.photo_compare({"photo": o.name, "objects": a.get("objects"), "resolution": a["resolution"],
                                          "max_regions": a["max_regions"], "threshold": a["threshold"], "log": a["log"],
                                          "label": a.get("label"), "filepath": a.get("filepath"), "ghost": False,
                                          "part_objects": None})
    ref = get_ref(a["reference"])
    objs = core.get_objs(a.get("objects"))
    right, up, d, center, ww, wh = ref_geometry(ref)
    res = a["resolution"]
    w = max(16, int(round(res * ww / max(ww, wh))))
    h = max(16, int(round(res * wh / max(ww, wh))))
    lo, hi = core.world_bbox(objs)
    reach = max((p - center).dot(d) for p in _corners(lo, hi)) + 1.0
    cam_m = basis_matrix(right, up, d, center + d * reach)
    tmp = os.path.join(core.out_dir(), "_sil.png")
    render_to_file(tmp, cam_m, max(ww, wh), (w, h), "silhouette", "auto", objs, True,
                   clip_end=reach * 2 + (hi - lo).length + 10)
    model = read_png(tmp)[..., 3] > 0.5
    os.remove(tmp)
    if model.shape != (h, w):
        model = resample_mask(model, w, h)
    full, info = ref_mask(ref)
    refm = resample_mask(full, w, h)
    inter = model & refm
    union = model | refm
    n_union = int(union.sum())
    if n_union == 0:
        raise ToolError("EMPTY_COMPARISON", "Neither the model nor the reference covers any pixel in this view")
    only_m, only_r = model & ~refm, refm & ~model
    iou = float(inter.sum()) / n_union
    px = ww / w  # meters per pixel (square pixels)

    def to_world(x, y):
        return center + right * ((x / w - 0.5) * ww) + up * ((0.5 - y / h) * wh)

    def extent(mask):
        ys, xs = np.nonzero(mask)
        if not len(xs):
            return None
        return {"left": (xs.min() / w - 0.5) * ww + center.dot(right), "right": ((xs.max() + 1) / w - 0.5) * ww + center.dot(right),
                "top": (0.5 - ys.min() / h) * wh + center.dot(up), "bottom": (0.5 - (ys.max() + 1) / h) * wh + center.dot(up)}

    em, er = extent(model), extent(refm)
    extents = {"axes": {"horizontal": axis_label(right), "vertical": axis_label(up), "depth_not_measured": axis_label(d)},
               "model": {k: round(v, 5) for k, v in em.items()} if em else None,
               "reference": {k: round(v, 5) for k, v in er.items()} if er else None}
    if em and er:
        extents["delta"] = {k: round(em[k] - er[k], 5) for k in em}
        extents["note"] = "delta = model minus reference, in meters along the plane axes; positive right/top means the model reaches further."
    regions = []
    floor = max(6, 0.0005 * n_union)
    hl, vl = axis_label(right), axis_label(up)
    for kind, mask in (("model_only", only_m), ("reference_only", only_r)):
        for c in label_regions(mask):
            if c["area"] < floor:
                break
            cw, chh = (c["x1"] - c["x0"]) * px, (c["y1"] - c["y0"]) * px
            thick = c["area"] * px * px / max(cw, chh, 1e-9)
            p0, p1 = to_world(c["x0"], c["y1"]), to_world(c["x1"], c["y0"])
            cx, cy = c["centroid"]
            if kind == "model_only":
                fix = ("Model sticks out past the reference here by about %.3f m. Pull this part of the outline inward "
                       "(select_elements by box around center_world, then edit_transform) or shrink the object along %s/%s."
                       % (thick, hl, vl))
            else:
                fix = ("Reference is not covered here; about %.3f m is missing. Move this part of the outline outward, "
                       "extrude, or add a primitive to fill the area." % thick)
            regions.append({"kind": kind, "area_px": int(c["area"]), "area_fraction": round(c["area"] / n_union, 4),
                            "center_world": rnd(to_world(cx + 0.5, cy + 0.5)),
                            "bbox_world": {"min": rnd([min(q, r_) for q, r_ in zip(p0, p1)]), "max": rnd([max(q, r_) for q, r_ in zip(p0, p1)])},
                            "size_m": [round(cw, 4), round(chh, 4)], "thickness_m": round(thick, 4), "fix": fix})
    regions.sort(key=lambda r_: -r_["area_px"])
    regions = regions[:a["max_regions"]]
    img = np.zeros((h, w, 4), dtype=np.float32)
    img[..., :3] = (0.10, 0.10, 0.11)
    img[inter, :3] = (0.20, 0.62, 0.30)
    img[only_m, :3] = (0.92, 0.22, 0.20)
    img[only_r, :3] = (0.25, 0.48, 1.00)
    img[..., 3] = 1.0
    overlay = core.out_path(a.get("filepath"), "compare_%s" % ref.name)
    write_png(overlay, img)
    log = core.STATE.setdefault("compare_log", {}).setdefault(ref.name, [])
    entry = {"iteration": len(log) + 1, "iou": round(iou, 5), "label": a.get("label"), "time": time.strftime("%H:%M:%S")}
    if a["log"]:
        log.append(entry)
        verdict = _verdict(log, a["threshold"])
    else:
        verdict = _verdict(log + [entry], a["threshold"])
    out = {"reference": ref.name, "axis": ref["mf_axis"], "iou": round(iou, 5), "iteration": entry["iteration"],
           "threshold": a["threshold"], "reached_threshold": verdict["reached_threshold"], "flattened": verdict["flattened"],
           "done": verdict["done"],
           "areas": {"reference_px": int(refm.sum()), "model_px": int(model.sum()), "intersection_px": int(inter.sum()),
                     "model_only_px": int(only_m.sum()), "reference_only_px": int(only_r.sum())},
           "meters_per_pixel": round(px, 6), "extents": extents, "regions": regions, "overlay": overlay,
           "overlay_legend": "green = match, red = model only (too big), blue = reference only (missing)",
           "images": [overlay]}
    if not info["extractable"]:
        out["warning"] = "The reference silhouette is not clean (%s); treat this IoU as approximate." % info["method"]
    return out


@tool("compare_history")
def compare_history(a):
    logs = core.STATE.setdefault("compare_log", {})
    if a.get("reference"):
        get_ref(a["reference"])
        logs_out = {a["reference"]: list(logs.get(a["reference"], []))}
    else:
        logs_out = {k: list(v) for k, v in logs.items()}
    verdict = {k: _verdict(v, IOU_THRESHOLD) for k, v in logs_out.items() if v}
    if a["clear"]:
        for k in logs_out:
            logs.pop(k, None)
    return {"history": logs_out, "verdict": verdict, "threshold": IOU_THRESHOLD, "flatten_delta": FLATTEN_DELTA}


# --------------------------------------------------------------------------- what is known about the subject
_FACT_DIMS = ("width", "depth", "height")                       # X, Y (front to back), Z
_VIEW_DIMS = {"front": ("width", "height"), "back": ("width", "height"), "right": ("depth", "height"),
              "left": ("depth", "height"), "top": ("width", "depth"), "bottom": ("width", "depth")}


def facts():
    try:
        return json.loads(core.scene().get("mf_facts") or "{}")
    except ValueError:
        return {}


@tool("subject_facts")
def subject_facts(a):
    f = facts()
    action = a["action"]
    if action == "set":
        for k in ("name", "source", "notes"):
            if a.get(k) is not None:
                f[k] = a[k]
        guessed = set(f.get("guessed", []))
        for k in _FACT_DIMS:
            if a.get(k) is not None:
                if a[k] <= 0:
                    raise ToolError("BAD_ARGUMENT", "%s must be positive" % k)
                f[k] = float(a[k])
                guessed.discard(k)
        for k in a.get("guessed") or []:
            if k not in _FACT_DIMS:
                raise ToolError("BAD_ARGUMENT", "guessed takes width, depth and height, not %r" % k)
            guessed.add(k)
        f["guessed"] = sorted(guessed)
        core.scene()["mf_facts"] = json.dumps(f)
    out = {"name": f.get("name"), "source": f.get("source"), "notes": f.get("notes"),
           "dimensions": {k: f.get(k) for k in _FACT_DIMS}, "axes": {"width": "X", "depth": "Y (front to back)", "height": "Z"},
           "guessed": f.get("guessed", []), "unknown": [k for k in _FACT_DIMS if f.get(k) is None]}
    pictures = []
    seen = set()
    for o in core.scene_objects():
        if not o.get("mf_ref"):
            continue
        mask, info = ref_mask(o)
        hd, vd = _VIEW_DIMS[o["mf_axis"]]
        seen.update((hd, vd))
        row = {"reference": o.name, "axis": o["mf_axis"], "shows": [hd, vd], "picture_aspect": info.get("aspect")}
        if f.get(hd) and f.get(vd) and info.get("aspect"):
            want = f[hd] / f[vd]
            row["facts_aspect"] = round(want, 4)
            row["mismatch"] = round(abs(info["aspect"] - want) / want, 4)
            if row["mismatch"] > 0.06:
                row["warning"] = ("The picture's subject is %.2f:1 but the dimensions say %.2f:1. Either the dimensions belong to another "
                                  "variant, or the subject box is wrong (pass subject_px to reference_calibrate)." % (info["aspect"], want))
        pictures.append(row)
    out["pictures"] = pictures
    blind = [k for k in _FACT_DIMS if k not in seen] if pictures else []
    out["not_shown_in_any_picture"] = blind
    todo = []
    for k in _FACT_DIMS:
        if f.get(k) is None:
            todo.append("%s is unknown%s: look up the real measurement or find another view before building; if you must guess, "
                        "record it with guessed=[%r]." % (k, " and no picture shows it" if k in blind else "", k))
        elif k in f.get("guessed", []):
            todo.append("%s is a guess: say so when you report the model." % k)
    out["todo"] = todo
    if action == "check":
        objs = core.get_objs(a.get("objects"))
        lo, hi = core.world_bbox(objs)
        size = dict(zip(_FACT_DIMS, [float(v) for v in (hi - lo)]))
        rows, ok = [], True
        for k in _FACT_DIMS:
            row = {"dimension": k, "model": round(size[k], 5), "fact": f.get(k), "guessed": k in f.get("guessed", [])}
            if f.get(k):
                row["error"] = round((size[k] - f[k]) / f[k], 4)
                row["ok"] = abs(row["error"]) <= a["tolerance"]
                ok = ok and row["ok"]
            rows.append(row)
        out["model_check"] = rows
        out["model_matches"] = bool(ok and any(r.get("fact") for r in rows))
    return out
