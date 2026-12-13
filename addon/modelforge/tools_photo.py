"""Photos as references: a picture taken from any angle, its camera solved from the model, and comparisons through it.

Orthographic reference drawings (tools_eye.reference_load) only fit pictures shot straight from the front, side or top.
Real references are photographs: perspective, three-quarter views, busy backgrounds. Here a photo becomes a camera
object holding the picture; photo_match_camera finds where that camera stood by fitting the model's outline to the
subject's outline, and photo_compare / line_compare / photo_point then work through that camera.
"""
import json
import math
import os
import time

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from . import core
from . import tools_eye as eye
from .core import ToolError, rnd, tool

SENSOR = 36.0
VIEW_YAW = {"front": 0, "front_right": 45, "right": 90, "back_right": 135, "back": 180,
            "back_left": -135, "left": -90, "front_left": -45}
_MASKS = {}


# --------------------------------------------------------------------------- small image operations

def _shift_or(m, r=1):
    """Binary dilation by a (2r+1) square."""
    out = m.copy()
    for _ in range(r):
        p = np.pad(out, 1)
        out = (p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
               | p[:-2, :-2] | p[:-2, 2:] | p[2:, :-2] | p[2:, 2:])
    return out


def dilate(m, r=1):
    return _shift_or(m, r) if r > 0 else m.copy()


def erode(m, r=1):
    return ~_shift_or(~m, r) if r > 0 else m.copy()


def blur(img, passes=2):
    out = img.astype(np.float32)
    for _ in range(passes):
        p = np.pad(out, ((1, 1), (1, 1)) + ((0, 0),) * (out.ndim - 2), mode="edge")
        out = (p[:-2, 1:-1] + 2 * p[1:-1, 1:-1] + p[2:, 1:-1]) / 4.0
        p = np.pad(out, ((1, 1), (1, 1)) + ((0, 0),) * (out.ndim - 2), mode="edge")
        out = (p[1:-1, :-2] + 2 * p[1:-1, 1:-1] + p[1:-1, 2:]) / 4.0
    return out


def sobel(img):
    p = np.pad(img, ((1, 1), (1, 1)) + ((0, 0),) * (img.ndim - 2), mode="edge")
    gx = (p[:-2, 2:] + 2 * p[1:-1, 2:] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[1:-1, :-2] + p[2:, :-2])
    gy = (p[2:, :-2] + 2 * p[2:, 1:-1] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[:-2, 1:-1] + p[:-2, 2:])
    if img.ndim == 3:
        gx, gy = gx.sum(axis=2), gy.sum(axis=2)
    return np.hypot(gx, gy), gx, gy


def shrink(arr, w, h):
    """Area-average an (H, W[, C]) float image to (h, w)."""
    sh, sw = arr.shape[:2]
    if (sh, sw) == (h, w):
        return arr.astype(np.float32)
    if sh < h or sw < w:
        yi = np.minimum(sh - 1, ((np.arange(h) + 0.5) * sh / h).astype(int))
        xi = np.minimum(sw - 1, ((np.arange(w) + 0.5) * sw / w).astype(int))
        return arr[yi][:, xi].astype(np.float32)
    ys = (np.arange(h + 1) * sh / h).astype(int)
    xs = (np.arange(w + 1) * sw / w).astype(int)
    a = arr.astype(np.float64)
    if a.ndim == 2:
        a = a[..., None]
    integ = np.zeros((sh + 1, sw + 1, a.shape[2]))
    integ[1:, 1:] = a.cumsum(0).cumsum(1)
    tot = integ[ys[1:]][:, xs[1:]] - integ[ys[:-1]][:, xs[1:]] - integ[ys[1:]][:, xs[:-1]] + integ[ys[:-1]][:, xs[:-1]]
    area = np.maximum(1, np.outer(ys[1:] - ys[:-1], xs[1:] - xs[:-1]))[..., None]
    out = (tot / area).astype(np.float32)
    return out[..., 0] if arr.ndim == 2 else out


def poly_mask(polys, w, h, sx=1.0, sy=1.0):
    """Even-odd fill of one polygon or a list of polygons given in pixels from the top-left (scaled by sx, sy)."""
    if polys and isinstance(polys[0][0], (int, float)):
        polys = [polys]
    mask = np.zeros((h, w), dtype=bool)
    for poly in polys:
        pts = np.asarray(poly, dtype=np.float64)
        if pts.ndim != 2 or len(pts) < 3:
            continue
        x0, y0 = pts[:, 0] * sx, pts[:, 1] * sy
        x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
        for y in range(max(0, int(math.floor(y0.min()))), min(h, int(math.ceil(y0.max())) + 1)):
            yc = y + 0.5
            cond = ((y0 <= yc) & (y1 > yc)) | ((y1 <= yc) & (y0 > yc))
            if not cond.any():
                continue
            xs = np.sort(x0[cond] + (yc - y0[cond]) * (x1[cond] - x0[cond]) / (y1[cond] - y0[cond]))
            for a_, b_ in zip(xs[0::2], xs[1::2]):
                s, e = max(0, int(math.ceil(a_ - 0.5))), min(w, int(math.floor(b_ - 0.5)) + 1)
                if e > s:
                    mask[y, s:e] ^= True
    return mask


def _kmeans(x, k, iters=8, seed=0):
    rng = np.random.default_rng(seed)
    if len(x) == 0:
        return np.zeros((1, x.shape[1]))
    k = min(k, len(x))
    c = x[rng.choice(len(x), k, replace=False)]
    for _ in range(iters):
        d = ((x[:, None, :] - c[None]) ** 2).sum(-1)
        lab = d.argmin(1)
        for j in range(k):
            sel = x[lab == j]
            if len(sel):
                c[j] = sel.mean(0)
    return c


def _mindist(x, c):
    return np.sqrt(((x[:, None, :] - c[None]) ** 2).sum(-1).min(1))


def segment_colour(arr, box=None):
    """Cut the subject out of a photo with a busy or uneven background, from colour alone: colour clusters of the
    background (outside the box, or a ring at the image border) against colour clusters of the subject (the middle of
    the box), refined a few times, smoothed, holes filled. A GrabCut-style cut without a graph solve."""
    H, W = arr.shape[:2]
    s = min(1.0, 200.0 / max(H, W))
    w, h = max(8, int(W * s)), max(8, int(H * s))
    rgb = shrink(arr[..., :3], w, h)
    if box is None:
        box = [W * 0.02, H * 0.02, W * 0.98, H * 0.98]
    bx0, by0, bx1, by1 = box[0] * w / W, box[1] * h / H, box[2] * w / W, box[3] * h / H
    yy, xx = np.mgrid[0:h, 0:w]
    inside = (xx >= bx0) & (xx < bx1) & (yy >= by0) & (yy < by1)
    ring = max(2, int(0.04 * max(w, h)))
    border = np.zeros((h, w), dtype=bool)
    border[:ring], border[-ring:], border[:, :ring], border[:, -ring:] = True, True, True, True
    bgs = ~inside | (border & ((~inside).sum() < 0.05 * w * h))
    cx, cy, rx, ry = (bx0 + bx1) / 2, (by0 + by1) / 2, (bx1 - bx0) / 2, (by1 - by0) / 2
    seed = ((xx - cx) / max(rx, 1)) ** 2 + ((yy - cy) / max(ry, 1)) ** 2 < 0.3
    f = rgb.reshape(-1, 3)
    rng = np.random.default_rng(1)

    def pick(m, n=3000):
        idx = np.flatnonzero(m.ravel())
        return f[rng.choice(idx, min(n, len(idx)), replace=False)] if len(idx) else f[:1]
    cb = _kmeans(pick(bgs), 10)
    # the middle of the box also shows background between the subject's parts: model the subject only from the
    # middle pixels least like the background
    dseed = _mindist(f, cb).reshape(h, w)
    core_seed = seed & (dseed >= np.percentile(dseed[seed], 50)) if seed.any() else seed
    cf = _kmeans(pick(core_seed), 6)
    # the subject is usually in the middle of its box: far from the middle a pixel needs clearer evidence
    rr = np.minimum(((xx - cx) / max(rx, 1)) ** 2 + ((yy - cy) / max(ry, 1)) ** 2, 1.5)
    lab = seed.copy()
    for _ in range(4):
        df, db = _mindist(f, cf).reshape(h, w), _mindist(f, cb).reshape(h, w)
        lab = inside & (df * (1.0 + 0.5 * rr) < db)
        k = 2
        integ = np.pad(lab.astype(np.float32), k + 1, mode="constant").cumsum(0).cumsum(1)
        n = 2 * k + 1
        tot = integ[n:, n:] - integ[:-n, n:] - integ[n:, :-n] + integ[:-n, :-n]
        lab = (tot[:h, :w] / (n * n) > 0.5) & inside
        regs = eye.label_regions(lab)
        keep = np.zeros_like(lab)
        for c in regs:
            hit = any(seed[y, s_:e_].any() for y, s_, e_ in c["runs"]) or c["area"] > 0.2 * regs[0]["area"]
            if hit and c["area"] >= 0.02 * regs[0]["area"]:
                for y, s_, e_ in c["runs"]:
                    keep[y, s_:e_] = True
        for c in eye.label_regions(~keep):
            if not c["border"] and c["area"] < 0.15 * max(1, keep.sum()):
                for y, s_, e_ in c["runs"]:
                    keep[y, s_:e_] = True
        lab = keep
        if lab.sum() < 10:
            break
        cf = _kmeans(pick(lab), 6, iters=4)
        cb = _kmeans(pick(~lab), 10, iters=4)
    df, db = _mindist(f, cf), _mindist(f, cb)
    sep = float(np.mean(np.abs(df - db)) / (np.mean(df + db) + 1e-6))
    fill = float(lab.sum()) / max(1.0, float(inside.sum()))
    mask = eye.resample_mask(lab, W, H)
    info = {"method": "colour_segmentation", "separation": round(sep, 3), "box_fill": round(fill, 3)}
    info["extractable"] = bool(sep > 0.25 and 0.08 < fill < 0.97)
    return mask, info


def _majority(m, k=1):
    n = 2 * k + 1
    integ = np.pad(m.astype(np.float32), k + 1, mode="constant").cumsum(0).cumsum(1)
    tot = integ[n:, n:] - integ[:-n, n:] - integ[n:, :-n] + integ[:-n, :-n]
    return tot[:m.shape[0], :m.shape[1]] / (n * n) > 0.5


def segment_background(arr, box=None):
    """Cut the subject out of a product-style photo: the background behind every pixel is estimated row by row from
    the image's left and right edges (a wall that darkens downward, a table below a horizon), and a pixel unlike the
    background at its own height is the subject. Below the horizon, a pixel that is only a darker copy of the
    background is a shadow, not the subject. Not used when the estimate does not fit the top and bottom edges."""
    H, W = arr.shape[:2]
    s = min(1.0, 400.0 / max(H, W))
    w, h = max(8, int(W * s)), max(8, int(H * s))
    rgb = shrink(arr[..., :3], w, h).astype(np.float64)
    ring = max(2, int(0.025 * w))
    left = np.median(rgb[:, :ring], axis=1)
    right = np.median(rgb[:, -ring:], axis=1)
    t = (np.arange(w) / max(1.0, w - 1.0))[None, :, None]
    bg = left[:, None, :] * (1 - t) + right[:, None, :] * t
    # the horizon: the row where the edge colour jumps most
    prof = (left + right) / 2
    jump = np.abs(np.diff(blur(prof[:, None, :].repeat(3, 1), 1)[:, 1, :], axis=0)).sum(1) if h > 4 else np.zeros(1)
    hz = int(np.argmax(jump)) + 1 if jump.size and jump.max() > 0.06 else int(h * 0.6)
    diff = np.linalg.norm(rgb - bg, axis=2)
    # a shadow darkens the ground without changing its colour: allow that below the horizon
    k = np.clip((rgb * bg).sum(2) / np.maximum((bg * bg).sum(2), 1e-6), 0.35, 1.1)
    shade = np.linalg.norm(rgb - k[..., None] * bg, axis=2)
    ground = np.zeros((h, w), dtype=bool)
    ground[hz:] = True
    dl = np.where(ground, shade, diff)
    edge = np.zeros((h, w), dtype=bool)
    edge[:ring, ring:-ring] = True
    edge[-ring:, ring:-ring] = True
    noise = float(np.percentile(dl[edge], 95)) if edge.any() else 1.0
    T = max(0.06, 3.0 * noise)
    fg = _majority(dl > T)
    # the subject stands on its shadow even on a backdrop with no horizon: treat a darker copy of the background as
    # shadow in a band at the bottom of the first cut too
    rows = np.flatnonzero(fg.any(1))
    if rows.size:
        y0, y1 = int(rows[0]), int(rows[-1])
        k2 = np.clip((rgb * bg).sum(2) / np.maximum((bg * bg).sum(2), 1e-6), 0.45, 1.1)
        shade2 = np.linalg.norm(rgb - k2[..., None] * bg, axis=2)
        zone = np.zeros((h, w), dtype=bool)
        zone[max(0, y1 - int(0.15 * (y1 - y0 + 1))):] = True
        dl = np.where(ground, dl, np.where(zone, shade2, dl))
        fg = _majority(dl > T)
    if box is not None:
        bx0, by0, bx1, by1 = box[0] * w / W, box[1] * h / H, box[2] * w / W, box[3] * h / H
        yy, xx = np.mgrid[0:h, 0:w]
        fg &= (xx >= bx0) & (xx < bx1) & (yy >= by0) & (yy < by1)
    regs = eye.label_regions(fg) if fg.any() else []
    keep = np.zeros_like(fg)
    if regs:
        for c in regs:
            if c["area"] >= 0.02 * regs[0]["area"]:
                for y, s_, e_ in c["runs"]:
                    keep[y, s_:e_] = True
        for c in eye.label_regions(~keep):          # highlights the colour of the wall; real openings stay open
            if not c["border"] and c["area"] < 0.01 * max(1, keep.sum()):
                for y, s_, e_ in c["runs"]:
                    keep[y, s_:e_] = True
    cov = float(keep.mean())
    touches = bool(keep[:, :1].any() or keep[:, -1:].any())
    info = {"method": "background_model", "background_noise": round(noise, 4), "threshold": round(T, 3),
            "horizon_px": int(round(hz / s))}
    info["extractable"] = bool(noise < 0.06 and 0.003 < cov < 0.8 and not touches)
    return eye.resample_mask(keep, W, H), info


def _finish_info(mask, info):
    regs = eye.label_regions(mask) if mask.any() else []
    info["coverage"] = round(float(mask.mean()), 4)
    if regs:
        info["bbox_px"] = [min(c["x0"] for c in regs), min(c["y0"] for c in regs), max(c["x1"] for c in regs), max(c["y1"] for c in regs)]
        bw, bh = info["bbox_px"][2] - info["bbox_px"][0], info["bbox_px"][3] - info["bbox_px"][1]
        info["aspect"] = round(bw / max(1, bh), 4)
        info["parts"] = len([c for c in regs if c["area"] > 0.015 * regs[0]["area"]])
    else:
        info["extractable"] = False
    return info


def subject_mask(arr, outline=None, box=None):
    """The subject's mask in a picture: a traced outline wins, then transparency or a plain background, then colour
    segmentation inside the subject box."""
    H, W = arr.shape[:2]
    if outline:
        m = poly_mask(outline, W, H)
        return m, _finish_info(m, {"method": "outline", "extractable": bool(m.any())})
    m, info = eye.extract_silhouette(arr, box)
    if info.get("extractable"):
        return m, info
    mb, infob = segment_background(arr, box)
    if infob["extractable"]:
        infob["plain_background_failed"] = info.get("method")
        return mb, _finish_info(mb, infob)
    m2, info2 = segment_colour(arr, box)
    if info2["extractable"] or not info.get("bbox_px"):
        info2["plain_background_failed"] = info.get("method")
        return m2, _finish_info(m2, info2)
    return m, info


# --------------------------------------------------------------------------- photos as camera objects

def is_photo(o):
    return o is not None and o.type == "CAMERA" and bool(o.get("mf_photo"))


def get_photo(name):
    o = core.scene().objects.get(name) if name else None
    if not is_photo(o):
        photos = [x.name for x in core.scene_objects() if is_photo(x)]
        if name is None and len(photos) == 1:
            return core.scene().objects[photos[0]]
        raise ToolError("NOT_A_PHOTO", "%r is not a loaded photo" % name, hint="Photos: %s. Load one with photo_load." % photos)
    return o


def photo_image(cam):
    bg = cam.data.background_images
    img = bg[0].image if len(bg) else None
    if img is None or img.size[0] == 0:
        img = bpy.data.images.load(cam["mf_path"], check_existing=True)
        if len(bg) == 0:
            bg.new()
        bg[0].image = img
    return img


def photo_mask(cam):
    img = photo_image(cam)
    key = (cam.get("mf_path"), tuple(img.size), cam.get("mf_outline"), str(list(cam["mf_subject_px"])) if cam.get("mf_subject_px") else None)
    hit = _MASKS.get(cam.name)
    if hit and hit[0] == key:
        return hit[1], hit[2], hit[3]
    arr = eye.image_to_array(img)
    outline = json.loads(cam["mf_outline"]) if cam.get("mf_outline") else None
    box = list(cam["mf_subject_px"]) if cam.get("mf_subject_px") else None
    m, info = subject_mask(arr, outline, box)
    _MASKS[cam.name] = (key, m, info, arr)
    return m, info, arr


def pose(cam):
    try:
        return json.loads(cam.get("mf_pose") or "{}")
    except ValueError:
        return {}


def _mask_preview(arr, mask, path):
    out = arr[..., :3].copy() * 0.35
    out[mask] = arr[..., :3][mask] * 0.85 + np.array([0.0, 0.25, 0.05]) * 0.6
    edge = mask & ~erode(mask, 1)
    out[dilate(edge, max(1, int(max(mask.shape) / 400)))] = (1.0, 0.85, 0.1)
    s = min(1.0, 720.0 / max(mask.shape))
    if s < 1:
        out = shrink(out, int(mask.shape[1] * s), int(mask.shape[0] * s))
    eye.write_png(path, out)
    return path


@tool("photo_load")
def photo_load(a):
    path = os.path.abspath(bpy.path.abspath(a["filepath"]))
    if not os.path.isfile(core.long_path(path)):
        raise ToolError("FILE_NOT_FOUND", "Photo not found: %s" % path)
    name = a.get("name") or "Photo_" + os.path.splitext(os.path.basename(path))[0][:40]
    if core.scene().objects.get(name) is not None:
        raise ToolError("NAME_TAKEN", "An object named %r already exists" % name, hint="Pass another name, or delete_object it first.")
    img = bpy.data.images.load(path, check_existing=False)
    iw, ih = img.size
    if iw == 0 or ih == 0:
        bpy.data.images.remove(img)
        raise ToolError("IMAGE_UNREADABLE", "Could not read image: %s" % path)
    camd = bpy.data.cameras.new(name)
    camd.type, camd.lens, camd.sensor_fit, camd.sensor_width = "PERSP", float(a.get("lens") or 50.0), "AUTO", SENSOR
    camd.show_background_images = True
    bg = camd.background_images.new()
    bg.image, bg.alpha, bg.display_depth = img, 0.6, "BACK"
    cam = bpy.data.objects.new(name, camd)
    core.scene().collection.objects.link(cam)
    cam["mf_photo"], cam["mf_path"], cam["mf_size"] = 1, path, [iw, ih]
    if a.get("lens"):
        cam["mf_lens_known"] = float(a["lens"])
    if a.get("subject_px") is not None:
        cam["mf_subject_px"] = eye._subject_px(a["subject_px"], iw, ih)
    if a.get("outline_px"):
        cam["mf_outline"] = json.dumps(a["outline_px"])
    cam.location = (0, -5, 1)
    mask, info, arr = photo_mask(cam)
    prev = _mask_preview(arr, mask, core.out_path(a.get("filepath_preview"), "photo_mask_%s" % name))
    out = {"photo": cam.name, "image_size": [iw, ih], "subject": info, "preview": prev, "images": [prev],
           "solved": False,
           "next": "LOOK at the preview: the subject should be tinted green with a yellow edge and nothing else. If the cut is "
                   "wrong, photo_outline with subject_px (a box) or outline_px (a traced polygon). Then build a rough block-out "
                   "at the real size and run photo_match_camera."}
    if not info.get("extractable"):
        out["warning"] = ("The subject could not be cut out cleanly (%s). Trace it: photo_outline outline_px=[[x, y], ...] around "
                          "the subject, in image pixels from the top-left. 12-40 points is plenty." % info.get("method"))
    return out


@tool("photo_outline")
def photo_outline(a):
    cam = get_photo(a.get("photo"))
    iw, ih = cam["mf_size"]
    changed = []
    if a.get("subject_px") is not None:
        cam["mf_subject_px"] = eye._subject_px(a["subject_px"], iw, ih)
        changed.append("subject_px")
    if a.get("outline_px") is not None:
        if a["outline_px"]:
            cam["mf_outline"] = json.dumps(a["outline_px"])
        elif "mf_outline" in cam:
            del cam["mf_outline"]
        changed.append("outline_px")
    parts = json.loads(cam.get("mf_parts") or "{}")
    for k, v in (a.get("parts") or {}).items():
        if v:
            parts[k] = v
        else:
            parts.pop(k, None)
    if a.get("parts") is not None:
        cam["mf_parts"] = json.dumps(parts)
        changed.append("parts")
    core.STATE.get("compare_log", {}).pop(cam.name, None)
    mask, info, arr = photo_mask(cam)
    prev_arr = arr.copy()
    pal = [(1.0, 0.3, 0.3), (0.3, 0.6, 1.0), (1.0, 0.8, 0.2), (0.7, 0.4, 1.0), (0.2, 0.9, 0.9), (1.0, 0.5, 0.0)]
    part_rows = []
    for i, (k, poly) in enumerate(sorted(parts.items())):
        pm = poly_mask(poly, iw, ih)
        col = np.array(pal[i % len(pal)])
        prev_arr[pm, :3] = prev_arr[pm, :3] * 0.4 + col * 0.6
        part_rows.append({"part": k, "area_px": int(pm.sum()), "inside_subject": round(float((pm & mask).sum()) / max(1, int(pm.sum())), 3)})
    prev = _mask_preview(prev_arr, mask, core.out_path(None, "photo_outline_%s" % cam.name))
    return {"photo": cam.name, "changed": changed, "subject": info, "parts": part_rows, "preview": prev, "images": [prev]}


# --------------------------------------------------------------------------- camera geometry

def look_basis(yaw, pitch, roll):
    yaw, pitch, roll = math.radians(yaw), math.radians(max(-89.0, min(89.0, pitch))), math.radians(roll)
    back = np.array([math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)])
    right = np.cross([0.0, 0.0, 1.0], back)
    right /= np.linalg.norm(right)
    up = np.cross(back, right)
    c, s = math.cos(roll), math.sin(roll)
    return right * c + up * s, -right * s + up * c, back


def cam_from_params(p, target):
    """p: yaw, pitch, roll (degrees), distance, lens (mm), shift_x, shift_y."""
    right, up, back = look_basis(p[0], p[1], p[2])
    return right, up, back, np.asarray(target, dtype=np.float64) + back * p[3]


def project(P, right, up, back, pos, lens, shift, w, h):
    rel = P - pos
    depth = -(rel @ back)
    ok = depth > 1e-5
    S = max(w, h)
    f = lens / SENSOR * S
    d = np.where(ok, depth, 1.0)
    px = w / 2.0 + f * (rel @ right) / d - shift[0] * S
    py = h / 2.0 - f * (rel @ up) / d + shift[1] * S
    return px, py, ok, depth


def pixel_ray(x, y, right, up, back, lens, shift, w, h):
    S = max(w, h)
    f = lens / SENSOR * S
    xn = (x - w / 2.0 + shift[0] * S) / f
    yn = (h / 2.0 + shift[1] * S - y) / f
    d = right * xn + up * yn - back
    return d / np.linalg.norm(d)


def splat(px, py, ok, w, h):
    ix, iy = np.floor(px).astype(np.int64), np.floor(py).astype(np.int64)
    sel = ok & (ix >= 0) & (ix < w) & (iy >= 0) & (iy < h)
    g = np.zeros((h, w), dtype=bool)
    g[iy[sel], ix[sel]] = True
    return erode(dilate(g, 1), 1) | g


def sample_points(objs, n=40000, seed=0):
    dg = bpy.context.evaluated_depsgraph_get()
    tris, verts = [], []
    for o in objs:
        if o.type != "MESH":
            continue
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        try:
            me.calc_loop_triangles()
            nv, nt = len(me.vertices), len(me.loop_triangles)
            if not nv or not nt:
                continue
            co = np.empty(nv * 3, dtype=np.float32)
            me.vertices.foreach_get("co", co)
            idx = np.empty(nt * 3, dtype=np.int32)
            me.loop_triangles.foreach_get("vertices", idx)
        finally:
            ev.to_mesh_clear()
        M = np.array(o.matrix_world, dtype=np.float64)
        co = co.reshape(-1, 3).astype(np.float64) @ M[:3, :3].T + M[:3, 3]
        verts.append(co)
        tris.append(co[idx.reshape(-1, 3)])
    if not tris:
        raise ToolError("NO_GEOMETRY", "The objects have no faces to compare")
    T = np.concatenate(tris)
    area = 0.5 * np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
    rng = np.random.default_rng(seed)
    pick = rng.choice(len(T), n, p=area / area.sum()) if area.sum() > 0 else rng.integers(0, len(T), n)
    u, v = rng.random(n), rng.random(n)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    t = T[pick]
    pts = t[:, 0] + (t[:, 1] - t[:, 0]) * u[:, None] + (t[:, 2] - t[:, 0]) * v[:, None]
    V = np.concatenate(verts)
    if len(V) > n // 2:
        V = V[rng.choice(len(V), n // 2, replace=False)]
    return np.concatenate([pts, V])


def _iou(a_, b_):
    u = (a_ | b_).sum()
    return float((a_ & b_).sum()) / u if u else 0.0


def _soft_iou(a_, b_soft, passes):
    """Overlap of blurred masks: changes smoothly as the outline slides, so the camera search does not stall on pixels."""
    sa = blur(a_.astype(np.float32), passes) if passes else a_.astype(np.float32)
    mx = np.maximum(sa, b_soft).sum()
    return float(np.minimum(sa, b_soft).sum()) / mx if mx else 0.0


def nelder_mead(f, x0, steps, iters=120, tol=1e-5):
    n = len(x0)
    pts = [np.array(x0, dtype=np.float64)]
    for i in range(n):
        p = pts[0].copy()
        p[i] += steps[i]
        pts.append(p)
    vals = [f(p) for p in pts]
    for _ in range(iters):
        order = np.argsort(vals)
        pts, vals = [pts[i] for i in order], [vals[i] for i in order]
        if abs(vals[-1] - vals[0]) < tol:
            break
        c = np.mean(pts[:-1], axis=0)
        xr = c + (c - pts[-1])
        fr = f(xr)
        if fr < vals[0]:
            xe = c + 2 * (c - pts[-1])
            fe = f(xe)
            pts[-1], vals[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = xr, fr
        else:
            xc = c + 0.5 * (pts[-1] - c)
            fc = f(xc)
            if fc < vals[-1]:
                pts[-1], vals[-1] = xc, fc
            else:
                for i in range(1, len(pts)):
                    pts[i] = pts[0] + 0.5 * (pts[i] - pts[0])
                    vals[i] = f(pts[i])
    i = int(np.argmin(vals))
    return pts[i], vals[i]


def _yaw_dist(a_, b_):
    d = (a_ - b_ + 180.0) % 360.0 - 180.0
    return abs(d)


def describe_pose(p):
    yaw = (p["yaw"] + 180.0) % 360.0 - 180.0
    names = sorted(VIEW_YAW.items(), key=lambda kv: _yaw_dist(kv[1], yaw))
    side = names[0][0].replace("_", "-")
    elev = p["pitch"]
    height = "level with the subject" if abs(elev) < 8 else ("%d degrees above" % round(elev) if elev > 0 else "%d degrees below" % round(-elev))
    return "camera on the %s side (yaw %d), %s, %d mm lens, %.2f m away" % (side, round(yaw), height, round(p["lens"]), p["distance"])


def set_photo_camera(cam, p, target):
    right, up, back, pos = cam_from_params(p, target)
    cam.matrix_world = eye.basis_matrix(Vector(right), Vector(up), Vector(back), Vector(pos))
    cam.data.lens = float(p[4])
    cam.data.shift_x, cam.data.shift_y = float(p[5]), float(p[6])


def photo_geometry(cam):
    """right, up, back, position (numpy), lens, shift, image width and height."""
    M = np.array(cam.matrix_world, dtype=np.float64)
    right, up, back = M[:3, 0] / np.linalg.norm(M[:3, 0]), M[:3, 1] / np.linalg.norm(M[:3, 1]), M[:3, 2] / np.linalg.norm(M[:3, 2])
    iw, ih = cam["mf_size"]
    return right, up, back, M[:3, 3], float(cam.data.lens), (float(cam.data.shift_x), float(cam.data.shift_y)), int(iw), int(ih)


@tool("photo_match_camera")
def photo_match_camera(a):
    cam = get_photo(a.get("photo"))
    objs = core.get_objs(a.get("objects"))
    mask, info, arr = photo_mask(cam)
    if not mask.any():
        raise ToolError("NO_SUBJECT", "The photo has no subject outline to match", hint="photo_outline outline_px=[...]")
    iw, ih = cam["mf_size"]
    R = 128
    w, h = (R, max(8, int(round(R * ih / iw)))) if iw >= ih else (max(8, int(round(R * iw / ih))), R)
    refm = eye.resample_mask(mask, w, h)
    blur_passes = 2
    ref_soft = blur(refm.astype(np.float32), blur_passes)
    P = sample_points(objs, 30000)
    lo, hi = P.min(0), P.max(0)
    target = (lo + hi) / 2
    diag = float(np.linalg.norm(hi - lo)) or 1.0
    ys, xs = np.nonzero(refm)
    mbox = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
    mcx, mcy = (mbox[0] + mbox[2]) / 2.0, (mbox[1] + mbox[3]) / 2.0
    marea = float((mbox[2] - mbox[0]) * (mbox[3] - mbox[1]))
    lens_fixed = a.get("lens") or cam.get("mf_lens_known")
    lens0 = float(lens_fixed or 50.0)
    marks = []
    for m in a.get("landmarks") or []:
        if "world" in m:
            wp = m["world"]
        elif "object" in m:
            lo_, hi_ = core.world_bbox([core.get_obj(m["object"])])
            wp = list((lo_ + hi_) / 2)
        else:
            raise ToolError("BAD_ARGUMENT", "Each landmark needs world [x, y, z] or object, plus px [x, y]")
        marks.append((np.array(wp, dtype=np.float64), np.array(m["px"], dtype=np.float64) * (w / iw)))
    use_sil = a["use_silhouette"]
    if not use_sil and len(marks) < 4:
        raise ToolError("BAD_ARGUMENT", "Without the silhouette, give at least 4 landmarks")
    lw = a["landmark_weight"]
    # parts marked in the photo (photo_outline parts) pin the camera too: the spout must land on the spout
    part_defs = []
    for pname, poly in sorted(json.loads(cam.get("mf_parts") or "{}").items()):
        sel = _part_objects(pname, objs, a.get("part_objects"))
        if sel:
            part_defs.append((pname, poly, sample_points([objs[i] for i in sel], 6000, seed=2)))
    pw = a["part_weight"]

    def part_masks(w_, h_):
        return [poly_mask(poly, w_, h_, w_ / float(iw), h_ / float(ih)) for _, poly, _ in part_defs]
    pmasks = part_masks(w, h)
    floor_z = None if a["allow_below_floor"] else float(lo[2])

    def score(p):
        if not (12.0 <= p[4] <= 400.0) or p[3] <= 0:
            return 2.0
        right, up, back, pos = cam_from_params(p, target)
        s = 0.0
        if use_sil:
            px, py, ok, _ = project(P, right, up, back, pos, p[4], (p[5], p[6]), w, h)
            if not ok.all():
                return 2.0
            s = 1.0 - _soft_iou(splat(px, py, ok, w, h), ref_soft, blur_passes)
        if part_defs:
            pen = 0.0
            for (_, _, PP), pm in zip(part_defs, pmasks):
                qx, qy, okp, _ = project(PP, right, up, back, pos, p[4], (p[5], p[6]), w, h)
                pen += 1.0 - _iou(splat(qx, qy, okp, w, h), pm)
            s += pw * pen / len(part_defs)
        if marks:
            err = []
            for wp, tp in marks:
                qx, qy, ok, _ = project(wp[None], right, up, back, pos, p[4], (p[5], p[6]), w, h)
                err.append(math.hypot(qx[0] - tp[0], qy[0] - tp[1]) if ok[0] else w)
            s += lw * float(np.mean(err)) / max(w, h) * 4.0
        if not lens_fixed:
            s += 0.002 * abs(math.log(p[4] / 50.0))
        # a mirror-symmetric subject seen from below on the far side has the same outline as from above on the near side;
        # a camera under the floor the subject stands on is impossible, and low shots are rarer than level or high ones
        if floor_z is not None and pos[2] < floor_z + 0.01 * diag:
            s += 0.5 + (floor_z + 0.01 * diag - pos[2]) / diag
        if p[1] < 0:
            s += 0.0015 * (-p[1] / 10.0)
        return s

    def fit_scale_shift(yaw, pitch, lens):
        d0 = diag * 3.0
        right, up, back, pos = cam_from_params([yaw, pitch, 0, d0, lens, 0, 0], target)
        px, py, ok, _ = project(P, right, up, back, pos, lens, (0, 0), w, h)
        pa = max(1e-6, (px.max() - px.min()) * (py.max() - py.min()))
        d = d0 * math.sqrt(pa / max(marea, 1.0))
        right, up, back, pos = cam_from_params([yaw, pitch, 0, d, lens, 0, 0], target)
        px, py, ok, _ = project(P, right, up, back, pos, lens, (0, 0), w, h)
        S = max(w, h)
        return [yaw, pitch, 0.0, d, lens, ((px.max() + px.min()) / 2 - mcx) / S, (mcy - (py.max() + py.min()) / 2) / S]

    yaws = list(range(-180, 180, 15))
    pitches = [-10, 5, 20, 35, 50, 70]
    if a.get("view_hint"):
        y0 = VIEW_YAW[a["view_hint"]]
        yaws = [y0 + d for d in range(-45, 46, 9)]
    if a.get("yaw") is not None:
        yaws = [a["yaw"] + d for d in (-12, -6, 0, 6, 12)]
    if a.get("pitch") is not None:
        pitches = [a["pitch"] - 6, a["pitch"], a["pitch"] + 6]
    t0 = time.time()
    seeds = []
    for yv in yaws:
        for pv in pitches:
            p = fit_scale_shift(float(yv), float(pv), lens0)
            seeds.append((score(p), p))
    seeds.sort(key=lambda t: t[0])
    starts = []
    for sv, p in seeds:
        if all(_yaw_dist(p[0], q[0]) > 20 or abs(p[1] - q[1]) > 14 for _, q in starts):
            starts.append((sv, p))
        if len(starts) >= a["starts"]:
            break
    results = []
    for sv, p in starts:
        x0 = [p[0], p[1], p[2], math.log(p[3]), math.log(p[4]), p[5], p[6]]
        free = [0, 1, 2, 3, 5, 6] + ([] if lens_fixed else [4])

        def fx(x, _x0=x0, _free=free):
            full = list(_x0)
            for i, v in zip(_free, x):
                full[i] = v
            return score([full[0], full[1], full[2], math.exp(full[3]), math.exp(full[4]), full[5], full[6]])
        steps = {0: 8.0, 1: 6.0, 2: 3.0, 3: 0.12, 4: 0.25, 5: 0.02, 6: 0.02}
        xb, vb = nelder_mead(fx, [x0[i] for i in free], [steps[i] for i in free], iters=a["iterations"])
        full = list(x0)
        for i, v in zip(free, xb):
            full[i] = v
        results.append((vb, [full[0], full[1], full[2], math.exp(full[3]), math.exp(full[4]), full[5], full[6]]))
    results.sort(key=lambda t: t[0])
    # the best few again at double resolution with a finer blur: the coarse pass cannot place an outline within a pixel
    R2 = 256
    w2, h2 = (R2, max(8, int(round(R2 * ih / iw)))) if iw >= ih else (max(8, int(round(R2 * iw / ih))), R2)
    scale2 = w2 / float(w)
    w, h, refm = w2, h2, eye.resample_mask(mask, w2, h2)
    blur_passes = 1
    ref_soft = blur(refm.astype(np.float32), blur_passes)
    pmasks = part_masks(w, h)
    marks = [(wp, tp * scale2) for wp, tp in marks]
    P = sample_points(objs, 60000, seed=1)
    free = [0, 1, 2, 3, 5, 6] + ([] if lens_fixed else [4])
    refined = []
    for v0, cand in results[:3]:
        x0 = [cand[0], cand[1], cand[2], math.log(cand[3]), math.log(cand[4]), cand[5], cand[6]]

        def fx2(x, _x0=x0):
            full = list(_x0)
            for i, v in zip(free, x):
                full[i] = v
            return score([full[0], full[1], full[2], math.exp(full[3]), math.exp(full[4]), full[5], full[6]])
        steps = {0: 3.0, 1: 3.0, 2: 1.0, 3: 0.04, 4: 0.08, 5: 0.006, 6: 0.006}
        xb, vb = nelder_mead(fx2, [x0[i] for i in free], [steps[i] for i in free], iters=a["iterations"])
        full = list(x0)
        for i, v in zip(free, xb):
            full[i] = v
        refined.append((vb, [full[0], full[1], full[2], math.exp(full[3]), math.exp(full[4]), full[5], full[6]]))
    refined.sort(key=lambda t: t[0])
    results = refined + results[3:]
    best = refined[0][1]
    right, up, back, pos = cam_from_params(best, target)
    px, py, ok, _ = project(P, right, up, back, pos, best[4], (best[5], best[6]), w, h)
    fit_iou = float(_iou(splat(px, py, ok, w, h), refm))
    set_photo_camera(cam, best, target)
    best = [float(v) for v in best]
    pz = {"yaw": round((best[0] + 180) % 360 - 180, 2), "pitch": round(best[1], 2), "roll": round(best[2], 2), "distance": round(best[3], 4),
          "lens": round(best[4], 2), "shift": [round(best[5], 5), round(best[6], 5)], "target": rnd(Vector(target)), "fit_iou": round(fit_iou, 4)}
    cam["mf_pose"] = json.dumps(pz)
    cam["mf_solved"] = 1
    alts = []
    for v, p in results[1:]:
        if v >= 0.5:
            continue
        if _yaw_dist(p[0], best[0]) > 40 and v < results[0][0] + 0.03:
            alts.append({"yaw": round(float((p[0] + 180) % 360 - 180), 1), "pitch": round(float(p[1]), 1), "fit_iou": round(float(1.0 - v), 4)})
    out = {"photo": cam.name, "pose": pz, "description": describe_pose(pz), "fit_iou": round(fit_iou, 4),
           "seconds": round(time.time() - t0, 2), "parts_used": [d[0] for d in part_defs]}
    if marks:
        errs = []
        for wp, tp in marks:
            qx, qy, okk, _ = project(wp[None], right, up, back, pos, best[4], (best[5], best[6]), w, h)
            errs.append(round(math.hypot(qx[0] - tp[0], qy[0] - tp[1]) * iw / w, 1))
        out["landmark_error_px"] = errs
    if alts:
        out["ambiguous"] = alts[:3]
        out["warning"] = ("Another camera angle fits the outline almost as well (yaw %s). Outlines of near-symmetric objects look the "
                          "same from opposite sides. Check photo_compare's ghost image; if the model looks mirrored or seen from the "
                          "wrong side, re-run with view_hint, yaw, or landmarks (a few world points you are sure of and their pixels)."
                          % [x["yaw"] for x in alts[:3]])
    if fit_iou < 0.6:
        out["note"] = ("The outline fit is loose (%.2f). Either the block-out is still far from the subject (fix the overall proportions "
                       "first: the camera can only be as good as the model it is fitted to), or the subject cut is wrong (check the "
                       "photo_load preview), or the lens is extreme: pass lens if you know it (phones are about 26 mm)." % fit_iou)
    out["next"] = "photo_compare to see where the model and the photo differ through this camera."
    return out


# --------------------------------------------------------------------------- object id renders

def _palette(n):
    vals = [0.04, 0.25, 0.55, 1.0]
    cols = [(r, g, b) for r in vals for g in vals for b in vals if (r, g, b) != (0.04, 0.04, 0.04)]
    return [cols[i % len(cols)] for i in range(n)]


def _srgb(c):
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 0), 1 / 2.4) - 0.055)


def render_ids(objs, matrix, lens, shift, w, h, clip_end, ortho_scale=None):
    """One flat render where every object has its own colour: (h, w) int array of object index, -1 for background."""
    pal = _palette(len(objs))
    saved = [tuple(o.color) for o in objs]
    tmp = os.path.join(core.out_dir(), "_ids.png")
    try:
        for o, c in zip(objs, pal):
            o.color = (c[0], c[1], c[2], 1.0)
        eye.render_to_file(tmp, matrix, ortho_scale or 1.0, (w, h), "ids", "auto", objs, True,
                           perspective_lens=None if ortho_scale else lens, clip_end=clip_end, shift=shift)
        img = eye.read_png(tmp)
    finally:
        for o, c in zip(objs, saved):
            o.color = c
        if os.path.exists(tmp):
            os.remove(tmp)
    if img.shape[:2] != (h, w):
        yi = np.minimum(img.shape[0] - 1, (np.arange(h) * img.shape[0] / h).astype(int))
        xi = np.minimum(img.shape[1] - 1, (np.arange(w) * img.shape[1] / w).astype(int))
        img = img[yi][:, xi]
    rgb, alpha = img[..., :3], img[..., 3]
    ref = np.array([_srgb(c) for c in pal]) if pal else np.zeros((1, 3))
    lin = np.array(pal) if pal else np.zeros((1, 3))
    flat = rgb.reshape(-1, 3)
    fg = alpha.ravel() >= 0.5
    d1 = ((flat[:, None, :] - ref[None]) ** 2).sum(-1)
    d2 = ((flat[:, None, :] - lin[None]) ** 2).sum(-1)
    # the saved picture is either display-encoded or linear depending on how it was read back: use whichever fits
    d = d1 if (not fg.any() or d1[fg].min(1).mean() <= d2[fg].min(1).mean()) else d2
    ids = d.argmin(1).reshape(h, w)
    ids[alpha < 0.5] = -1
    return ids


class Scene3D:
    """A ray-cast tree over the compared objects, to turn picture pixels back into world points."""

    def __init__(self, objs):
        dg = bpy.context.evaluated_depsgraph_get()
        verts, polys, owner = [], [], []
        for k, o in enumerate(objs):
            if o.type != "MESH":
                continue
            ev = o.evaluated_get(dg)
            me = ev.to_mesh()
            try:
                M = o.matrix_world
                base = len(verts)
                verts.extend([tuple(M @ v.co) for v in me.vertices])
                for p in me.polygons:
                    polys.append(tuple(base + i for i in p.vertices))
                    owner.append(k)
            finally:
                ev.to_mesh_clear()
        self.objs, self.owner = objs, owner
        self.tree = BVHTree.FromPolygons(verts, polys) if polys else None

    def cast(self, origin, direction):
        if self.tree is None:
            return None, None
        loc, nrm, idx, dist = self.tree.ray_cast(Vector(origin), Vector(direction))
        if loc is None:
            return None, None
        return np.array(loc), self.objs[self.owner[idx]].name


# --------------------------------------------------------------------------- comparing through the solved camera

def _view_setup(cam, res):
    right, up, back, pos, lens, shift, iw, ih = photo_geometry(cam)
    w, h = (res, max(16, int(round(res * ih / iw)))) if iw >= ih else (max(16, int(round(res * iw / ih))), res)
    return right, up, back, pos, lens, shift, iw, ih, w, h


def _part_objects(name, objs, explicit):
    if explicit and name in explicit:
        want = set(explicit[name])
        return [i for i, o in enumerate(objs) if o.name in want]
    key = name.lower().replace(" ", "").replace("_", "")
    return [i for i, o in enumerate(objs) if key in o.name.lower().replace(" ", "").replace("_", "").replace(".", "")]


@tool("photo_compare")
def photo_compare(a):
    cam = get_photo(a.get("photo"))
    if not cam.get("mf_solved"):
        raise ToolError("CAMERA_NOT_SOLVED", "The photo's camera has not been solved yet",
                        hint="Build a rough block-out at the real size, then photo_match_camera photo=%r." % cam.name)
    objs = core.get_objs(a.get("objects"))
    right, up, back, pos, lens, shift, iw, ih, w, h = _view_setup(cam, a["resolution"])
    lo, hi = core.world_bbox(objs)
    reach = float(np.linalg.norm(np.array(hi) - np.array(lo))) + float(np.linalg.norm(pos - (np.array(lo) + np.array(hi)) / 2)) * 2 + 10
    ids = render_ids(objs, cam.matrix_world.copy(), lens, shift, w, h, reach)
    model = ids >= 0
    full, info, arr = photo_mask(cam)
    refm = eye.resample_mask(full, w, h)
    inter, union = model & refm, model | refm
    if not union.any():
        raise ToolError("EMPTY_COMPARISON", "Neither the model nor the photo's subject covers any pixel through this camera")
    iou = float(inter.sum()) / float(union.sum())
    only_m, only_r = model & ~refm, refm & ~model
    S = max(w, h)
    f = lens / SENSOR * S
    sc3 = Scene3D(objs)
    mys, mxs = np.nonzero(model)
    to_photo = iw / float(w)

    def depth_at(x, y):
        """World hit and distance along the view axis for a pixel, from the model (nearest model pixel if it misses)."""
        d = pixel_ray(x, y, right, up, back, lens, shift, w, h)
        hit, name = sc3.cast(pos, d)
        if hit is None and len(mxs):
            k = int(np.argmin((mxs - x) ** 2 + (mys - y) ** 2))
            d2 = pixel_ray(mxs[k] + 0.5, mys[k] + 0.5, right, up, back, lens, shift, w, h)
            hit2, name = sc3.cast(pos, d2)
            if hit2 is not None:
                z = float((hit2 - pos) @ -back)
                return pos + d * (z / float(d @ -back)), z, name, False
            return None, None, None, False
        if hit is None:
            return None, None, None, False
        return hit, float((hit - pos) @ -back), name, True

    regions = []
    floor = max(6, 0.0008 * union.sum())
    for kind, msk in (("model_only", only_m), ("reference_only", only_r)):
        for c in eye.label_regions(msk):
            if c["area"] < floor:
                break
            cx, cy = c["centroid"]
            wp, z, obj, direct = depth_at(cx + 0.5, cy + 0.5)
            if kind == "model_only":
                sub = ids[c["y0"]:c["y1"], c["x0"]:c["x1"]]
                sub = sub[(sub >= 0) & msk[c["y0"]:c["y1"], c["x0"]:c["x1"]]]
                if len(sub):
                    obj = objs[int(np.bincount(sub).argmax())].name
            thick_px = c["area"] / max(c["x1"] - c["x0"], c["y1"] - c["y0"], 1)
            m_per_px = (z / f) if z else None
            row = {"kind": kind, "area_fraction": round(c["area"] / float(union.sum()), 4),
                   "photo_px": [int(c["x0"] * to_photo), int(c["y0"] * to_photo), int(c["x1"] * to_photo), int(c["y1"] * to_photo)],
                   "object": obj, "world": rnd(wp) if wp is not None else None,
                   "thickness_m": round(thick_px * m_per_px, 4) if m_per_px else None,
                   "size_m": [round((c["x1"] - c["x0"]) * m_per_px, 4), round((c["y1"] - c["y0"]) * m_per_px, 4)] if m_per_px else None}
            if kind == "model_only":
                row["fix"] = ("%s shows here but the photo does not: about %s m too much around world %s. Pull that side of %s in, or "
                              "check its position and size." % (obj or "The model", row["thickness_m"], row["world"], obj or "it"))
            else:
                row["fix"] = ("The photo shows material here that the model lacks: about %s m missing near world %s, next to %s. "
                              "Look at the photo inside photo_px; extend that part outward or add the missing part."
                              % (row["thickness_m"], row["world"], obj))
            regions.append(row)
    regions.sort(key=lambda r: -r["area_fraction"])
    regions = regions[:a["max_regions"]]
    parts_out = []
    parts = json.loads(cam.get("mf_parts") or "{}")
    for name, poly in sorted(parts.items()):
        pm = poly_mask(poly, w, h, w / float(iw), h / float(ih))
        sel = _part_objects(name, objs, a.get("part_objects"))
        row = {"part": name, "objects": [objs[i].name for i in sel]}
        if not sel:
            row["note"] = "no object matches this part's name: name the object after the part, or pass part_objects"
            parts_out.append(row)
            continue
        mm = np.isin(ids, sel)
        row["iou"] = round(_iou(mm, pm), 4)
        if mm.any() and pm.any():
            my, mx = np.nonzero(mm)
            ry, rx = np.nonzero(pm)
            dx, dy = rx.mean() - mx.mean(), ry.mean() - my.mean()
            wp, z, _, _ = depth_at(mx.mean() + 0.5, my.mean() + 0.5)
            if z:
                k = z / f
                move = right * (dx * k) + up * (-dy * k)
                row["move_m"] = rnd(move, 4)
                row["move_length_m"] = round(float(np.linalg.norm(move)), 4)
            row["scale"] = round(math.sqrt(pm.sum() / float(mm.sum())), 3)
            fixes = []
            if row.get("move_length_m") and row["move_length_m"] > 0.01 * float(np.linalg.norm(np.array(hi) - np.array(lo))):
                fixes.append("move %s by about %s m (in the picture plane; depth is not measured from one photo)" % (row["objects"], row["move_m"]))
            if abs(row["scale"] - 1) > 0.08:
                fixes.append("scale it by about %.2f" % row["scale"])
            if fixes:
                row["fix"] = "; ".join(fixes)
        elif not mm.any():
            row["note"] = "the part's objects are hidden or outside the picture from this camera"
        parts_out.append(row)
    # pictures: the photo with the difference tinted on it, and the clay model ghosted over the photo
    small = shrink(arr[..., :3], w, h)
    ov = small * 0.5
    ov[inter] = ov[inter] * 0.6 + np.array([0.2, 0.62, 0.3]) * 0.4
    ov[only_m] = ov[only_m] * 0.3 + np.array([0.95, 0.2, 0.2]) * 0.7
    ov[only_r] = ov[only_r] * 0.3 + np.array([0.25, 0.48, 1.0]) * 0.7
    ov[model & ~erode(model, 1)] = (1, 1, 1)
    overlay = core.out_path(a.get("filepath"), "photo_compare_%s" % cam.name)
    eye.write_png(overlay, ov)
    images = [overlay]
    ghost = None
    if a["ghost"]:
        tmp = os.path.join(core.out_dir(), "_ghost.png")
        eye.render_to_file(tmp, cam.matrix_world.copy(), 1.0, (w, h), "clay", "auto", objs, True,
                           perspective_lens=lens, clip_end=reach, shift=shift)
        clay = eye.read_png(tmp)[..., :3]
        os.remove(tmp)
        if clay.shape[:2] == (h, w):
            # three panels: the photo, the model alone from the same camera, and the model laid over the photo
            alone = np.ones((h, w, 3), dtype=np.float32) * 0.93
            alone[model] = clay[model]
            g = small.copy()
            g[model] = small[model] * 0.5 + clay[model] * 0.5
            g[dilate(model & ~erode(model, 1), 1)] = (0.1, 0.9, 1.0)
            gap = np.ones((h, max(4, w // 60), 3), dtype=np.float32)
            ghost = core.out_path(None, "photo_ghost_%s" % cam.name)
            eye.write_png(ghost, np.concatenate([small, gap, alone, gap, g], axis=1))
            images.append(ghost)
    log = core.STATE.setdefault("compare_log", {}).setdefault(cam.name, [])
    entry = {"iteration": len(log) + 1, "iou": round(iou, 5), "label": a.get("label"), "time": time.strftime("%H:%M:%S")}
    if a["log"]:
        log.append(entry)
        verdict = eye._verdict(log, a["threshold"])
    else:
        verdict = eye._verdict(log + [entry], a["threshold"])
    out = {"photo": cam.name, "iou": round(iou, 5), "iteration": entry["iteration"], "threshold": a["threshold"],
           "reached_threshold": verdict["reached_threshold"], "flattened": verdict["flattened"], "done": verdict["done"],
           "regions": regions, "parts": parts_out, "overlay": overlay, "ghost": ghost,
           "overlay_legend": "photo underneath; green = match, red = model only (too big), blue = photo only (missing), white = model outline",
           "ghost_legend": "three panels: the photo | the model alone from the photo's camera | the model over the photo (cyan outline)",
           "images": images,
           "note": "One photo fixes only two directions; the depth along the camera's view is unchecked. Turn the model "
                   "(render_contact_sheet) and use subject_facts or a second photo for the third."}
    if not info.get("extractable"):
        out["warning"] = "The photo's subject cut is not clean (%s); trace it with photo_outline outline_px for a reliable score." % info.get("method")
    return out


@tool("photo_point")
def photo_point(a):
    """Pixels to world points and back, through a solved photo camera or an orthographic reference."""
    name = a["photo"]
    o = core.scene().objects.get(name)
    out = {"photo": name, "points": []}
    if o is not None and o.get("mf_ref"):
        right, up, d, center, ww, wh = eye.ref_geometry(o)
        iw, ih = o.data.size
        for px in a.get("px") or []:
            wp = center + right * ((px[0] / iw - 0.5) * ww) + up * ((0.5 - px[1] / ih) * wh)
            row = {"px": px, "world": rnd(wp), "unknown_axis": eye.axis_label(d)}
            row["note"] = "%s is not measured by this view: take it from another view or subject_facts" % row["unknown_axis"]
            out["points"].append(row)
        for wp in a.get("world") or []:
            v = Vector(wp) - center
            out["points"].append({"world": wp, "px": [round((v.dot(right) / ww + 0.5) * iw, 1), round((0.5 - v.dot(up) / wh) * ih, 1)]})
        return out
    cam = get_photo(name)
    if not cam.get("mf_solved"):
        raise ToolError("CAMERA_NOT_SOLVED", "Solve the photo's camera first", hint="photo_match_camera photo=%r" % cam.name)
    right, up, back, pos, lens, shift, iw, ih = photo_geometry(cam)
    sc3 = Scene3D(core.get_objs(a.get("objects"))) if a["onto"] == "model" else None
    for px in a.get("px") or []:
        d = pixel_ray(px[0], px[1], right, up, back, lens, shift, iw, ih)
        row = {"px": px}
        if a["onto"] == "model":
            hit, obj = sc3.cast(pos, d)
            row.update({"world": rnd(hit) if hit is not None else None, "object": obj})
            if hit is None:
                row["note"] = "the ray misses the model: this pixel is outside the model from the camera; use onto=ground or onto=plane"
        else:
            if a["onto"] == "ground":
                n, c = np.array([0, 0, 1.0]), np.array([0, 0, a.get("height", 0.0)])
            elif a["onto"] == "symmetry":
                n, c = np.array([1.0, 0, 0]), np.zeros(3)
            else:
                pl = a.get("plane") or {}
                n, c = np.array(pl.get("normal", [0, 0, 1]), dtype=np.float64), np.array(pl.get("point", [0, 0, 0]), dtype=np.float64)
            den = float(d @ n)
            if abs(den) < 1e-9:
                row["world"] = None
                row["note"] = "the ray runs parallel to the plane"
            else:
                t = float((c - pos) @ n) / den
                row["world"] = rnd(pos + d * t) if t > 0 else None
                if t <= 0:
                    row["note"] = "the plane is behind the camera along this pixel"
        out["points"].append(row)
    for wp in a.get("world") or []:
        qx, qy, ok, dep = project(np.array([wp], dtype=np.float64), right, up, back, pos, lens, shift, iw, ih)
        out["points"].append({"world": wp, "px": [round(float(qx[0]), 1), round(float(qy[0]), 1)] if ok[0] else None,
                              "in_frame": bool(ok[0] and 0 <= qx[0] < iw and 0 <= qy[0] < ih)})
    return out


# --------------------------------------------------------------------------- interior lines

def _thin_edges(mag, gx, gy, region, pct, floor=1e-3):
    vals = mag[region]
    if vals.size < 20:
        return np.zeros_like(region)
    t = max(float(np.percentile(vals, pct)), floor)
    ang = (np.degrees(np.arctan2(gy, gx)) + 180.0) % 180.0
    p = np.pad(mag, 1)
    n1 = np.where((ang < 22.5) | (ang >= 157.5), p[1:-1, :-2], np.where(ang < 67.5, p[:-2, :-2], np.where(ang < 112.5, p[:-2, 1:-1], p[:-2, 2:])))
    n2 = np.where((ang < 22.5) | (ang >= 157.5), p[1:-1, 2:], np.where(ang < 67.5, p[2:, 2:], np.where(ang < 112.5, p[2:, 1:-1], p[2:, :-2])))
    e = region & (mag >= t) & (mag >= n1) & (mag >= n2)
    keep = np.zeros_like(e)
    for c in eye.label_regions(e):
        if c["area"] < 6:
            break
        for y, s_, e_ in c["runs"]:
            keep[y, s_:e_] = True
    return keep


@tool("line_compare")
def line_compare(a):
    """Compare the lines inside the outline (creases, seams, part boundaries, window edges) between picture and model."""
    name = a["reference"]
    o = core.scene().objects.get(name)
    objs = core.get_objs(a.get("objects"))
    res = a["resolution"]
    lo, hi = core.world_bbox(objs)
    if is_photo(o):
        cam = o
        if not cam.get("mf_solved"):
            raise ToolError("CAMERA_NOT_SOLVED", "Solve the photo's camera first", hint="photo_match_camera photo=%r" % cam.name)
        right, up, back, pos, lens, shift, iw, ih, w, h = _view_setup(cam, res)
        full, info, arr = photo_mask(cam)
        matrix, ortho, lens_r, shift_r = cam.matrix_world.copy(), None, lens, shift
        reach = float(np.linalg.norm(pos - (np.array(lo) + np.array(hi)) / 2)) * 2 + float(np.linalg.norm(np.array(hi) - np.array(lo))) + 10
        f = lens / SENSOR * max(w, h)
        persp = True
    elif o is not None and o.get("mf_ref"):
        ref = o
        r_, u_, d_, center, ww, wh = eye.ref_geometry(ref)
        iw, ih = ref.data.size
        w, h = (res, max(16, int(round(res * wh / ww)))) if ww >= wh else (max(16, int(round(res * ww / wh))), res)
        full, info = eye.ref_mask(ref)
        arr = eye.image_to_array(ref.data)
        far = max((p - center).dot(d_) for p in eye._corners(lo, hi)) + 1.0
        matrix = eye.basis_matrix(r_, u_, d_, center + d_ * far)
        ortho, lens_r, shift_r = max(ww, wh), None, None
        reach = far * 2 + (hi - lo).length + 10
        right, up, back, pos = np.array(r_), np.array(u_), np.array(d_), np.array(center + d_ * far)
        persp = False
    else:
        raise ToolError("NOT_A_REFERENCE", "%r is neither a loaded photo nor an orthographic reference" % name)
    refm = eye.resample_mask(full, w, h)
    small = shrink(arr[..., :3], w, h)
    lum = blur(small @ np.array([0.299, 0.587, 0.114]), 2)
    mag, gx, gy = sobel(lum)
    tol = max(2, int(round(a["tolerance"] * max(w, h))))
    ref_e = _thin_edges(mag, gx, gy, erode(refm, tol + 1), a["percentile"], floor=0.08)
    ids = render_ids(objs, matrix, lens_r, shift_r, w, h, reach, ortho_scale=ortho)
    model = ids >= 0
    tmp = os.path.join(core.out_dir(), "_lines_n.png")
    eye.render_to_file(tmp, matrix, ortho or 1.0, (w, h), "normals", "auto", objs, True, perspective_lens=lens_r, clip_end=reach, shift=shift_r)
    nimg = eye.read_png(tmp)[..., :3]
    os.remove(tmp)
    if nimg.shape[:2] != (h, w):
        nimg = shrink(nimg, w, h)
    nm, ngx, ngy = sobel(blur(nimg, 1))
    inner = erode(model, tol + 1)
    model_e = _thin_edges(nm, ngx, ngy, inner, 80.0, floor=0.35)      # a real crease changes the normal colour a lot
    p = np.pad(ids, 1, constant_values=-1)
    boundary = (ids >= 0) & ((p[1:-1, :-2] != ids) | (p[1:-1, 2:] != ids) | (p[:-2, 1:-1] != ids) | (p[2:, 1:-1] != ids))
    model_e |= boundary & inner
    dm, dr = dilate(model_e, tol), dilate(ref_e, tol)
    recall = float((ref_e & dm).sum()) / max(1, ref_e.sum())
    precision = float((model_e & dr).sum()) / max(1, model_e.sum())
    sc3 = Scene3D(objs)
    to_img = iw / float(w)

    def locate(cx, cy):
        if persp:
            d = pixel_ray(cx, cy, right, up, back, lens_r, shift_r, w, h)
            org = pos
        else:
            ww_, wh_ = (ortho * w / max(w, h)), (ortho * h / max(w, h))
            org = pos + right * ((cx / w - 0.5) * ww_) + up * ((0.5 - cy / h) * wh_)
            d = -back
        hit, obj = sc3.cast(org, d)
        if hit is None:
            return None, None, None
        z = float((hit - org) @ -back)
        k = (z / f) if persp else (ortho / max(w, h))
        return hit, obj, k

    def clusters(msk, kind, limit):
        rows = []
        min_len = max(6, int(0.03 * max(w, h)))
        for c in eye.label_regions(dilate(msk, 1)):
            span = max(c["x1"] - c["x0"], c["y1"] - c["y0"])
            if span < min_len:
                continue
            cx, cy = c["centroid"]
            hit, obj, k = locate(cx + 0.5, cy + 0.5)
            dx, dy = c["x1"] - c["x0"], c["y1"] - c["y0"]
            orient = "horizontal" if dx > 2.5 * dy else ("vertical" if dy > 2.5 * dx else "diagonal or curved")
            row = {"kind": kind, "picture_px": [int(c["x0"] * to_img), int(c["y0"] * to_img), int(c["x1"] * to_img), int(c["y1"] * to_img)],
                   "length_m": round(span * k, 4) if k else None, "runs": orient, "object": obj, "world": rnd(hit) if hit is not None else None}
            if kind == "missing":
                row["fix"] = ("The picture has a %s line here that the model lacks (on %s near %s). If it is a crease, panel seam, step, "
                              "window or a part boundary, add it (cut_details, edit_loop_cut + edit_bevel, or split the part). If it is a "
                              "colour change, a reflection or a shadow, it belongs in the texture or nowhere." % (orient, obj, row["world"]))
            else:
                row["fix"] = ("The model has a %s edge here that the picture does not show (on %s near %s): a hard edge where the real "
                              "surface is smooth, or a part boundary in the wrong place. Smooth it (shade, bevel, remove the split) or "
                              "move it." % (orient, obj, row["world"]))
            rows.append(row)
            if len(rows) >= limit:
                break
        return rows
    missing = clusters(ref_e & ~dm, "missing", a["max_regions"])
    extra = clusters(model_e & ~dr, "extra", max(3, a["max_regions"] // 2))
    ov = small * 0.35
    ov[ref_e & ~dm] = (1.0, 0.85, 0.1)
    ov[model_e & ~dr] = (0.2, 0.85, 1.0)
    ov[(ref_e & dm) | (model_e & dr)] = (1, 1, 1)
    path = core.out_path(a.get("filepath"), "lines_%s" % name)
    eye.write_png(path, ov)
    return {"reference": name, "recall": round(recall, 4), "precision": round(precision, 4),
            "picture_lines_px": int(ref_e.sum()), "model_lines_px": int(model_e.sum()), "tolerance_px": tol,
            "missing": missing, "extra": extra, "overlay": path, "images": [path],
            "overlay_legend": "yellow = line in the picture the model lacks, cyan = model edge the picture lacks, white = matched",
            "note": "Picture lines also come from colour changes, reflections, shadows and print: treat 'missing' as candidates and "
                    "look at the picture before cutting. recall = share of picture lines the model has; precision = share of model "
                    "edges the picture shows."}


# --------------------------------------------------------------------------- fitting the parts to the photo

def _pose_params(cam):
    pz = pose(cam)
    return [pz["yaw"], pz["pitch"], pz["roll"], pz["distance"], pz["lens"], pz["shift"][0], pz["shift"][1]], np.array(pz["target"], dtype=np.float64)


@tool("photo_fit")
def photo_fit(a):
    """Nudge each part's size and position (and the camera) until the model matches the photo through its camera."""
    cam = get_photo(a.get("photo"))
    if not cam.get("mf_solved"):
        raise ToolError("CAMERA_NOT_SOLVED", "Solve the photo's camera first", hint="photo_match_camera photo=%r" % cam.name)
    objs = core.get_objs(a.get("objects"))
    locked = set(a.get("lock") or [])
    movable = [o for o in objs if o.name not in locked and (o.parent is None or o.parent not in objs)]
    if not movable:
        raise ToolError("NOTHING_TO_FIT", "Every object is locked or parented to another fitted object")
    mask, info, arr = photo_mask(cam)
    iw, ih = cam["mf_size"]
    R = a["resolution"]
    w, h = (R, max(8, int(round(R * ih / iw)))) if iw >= ih else (max(8, int(round(R * iw / ih))), R)
    refm = eye.resample_mask(mask, w, h)
    ref_soft = blur(refm.astype(np.float32), 1)
    cp, target = _pose_params(cam)
    # points per object, in world space now
    pts = {o.name: sample_points([o], 7000, seed=k) for k, o in enumerate(objs)}
    centres = {n: (P.min(0) + P.max(0)) / 2 for n, P in pts.items()}
    allP = np.concatenate(list(pts.values()))
    lo0, hi0 = allP.min(0), allP.max(0)
    diag = float(np.linalg.norm(hi0 - lo0)) or 1.0
    f = facts_dims = None
    try:
        from .tools_eye import facts as _facts
        f = _facts()
        facts_dims = [f.get(k) for k in ("width", "depth", "height")]
    except Exception:       # noqa: BLE001
        facts_dims = [None, None, None]
    want = np.array([facts_dims[i] if facts_dims[i] else float(hi0[i] - lo0[i]) for i in range(3)])
    size_source = "subject_facts" if any(facts_dims) else "the model's current overall size"
    sym = {o.name: abs(float(centres[o.name][0])) < 0.02 * diag and pts[o.name][:, 0].min() < 0 < pts[o.name][:, 0].max() for o in movable}
    part_defs = []
    for pname, poly in sorted(json.loads(cam.get("mf_parts") or "{}").items()):
        sel = _part_objects(pname, objs, None)
        if sel:
            part_defs.append(([objs[i].name for i in sel], poly_mask(poly, w, h, w / float(iw), h / float(ih))))
    state = {o.name: np.zeros(6) for o in movable}      # log scale x, y, z, move x, y, z

    def moved(name):
        P = pts[name]
        st = state.get(name)
        if st is None:
            return P
        c = centres[name]
        return c + (P - c) * np.exp(st[:3]) + st[3:] * diag

    def splat_of(P, camp):
        right, up, back, pos = cam_from_params(camp, target)
        px, py, ok, _ = project(P, right, up, back, pos, camp[4], (camp[5], camp[6]), w, h)
        return splat(px, py, ok, w, h)

    def total(camp, override=None):
        cur = {n: (override[1] if override and n == override[0] else moved(n)) for n in pts}
        sil = np.zeros((h, w), dtype=bool)
        for n, P in cur.items():
            sil |= splat_of(P, camp)
        s = 1.0 - _soft_iou(sil, ref_soft, 1)
        allc = np.concatenate([P[::8] for P in cur.values()])
        dims = allc.max(0) - allc.min(0)
        s += a["size_weight"] * float(np.mean(np.abs(np.log(np.maximum(dims, 1e-6) / want))))
        for names, pm in part_defs:
            ps = np.zeros((h, w), dtype=bool)
            for n in names:
                ps |= splat_of(cur[n], camp)
            s += 0.5 * (1.0 - _iou(ps, pm)) / len(part_defs)
        return s, sil

    start_score, start_sil = total(cp)
    start_iou = _iou(start_sil, refm)
    t0 = time.time()
    for sweep in range(a["sweeps"]):
        for o in sorted(movable, key=lambda x: -len(pts[x.name])):
            name = o.name
            # everything else is fixed while this part moves: cache its outline once
            others = np.zeros((h, w), dtype=bool)
            for n in pts:
                if n != name:
                    others |= splat_of(moved(n), cp)
            allc_others = [moved(n)[::8] for n in pts if n != name]
            free = [0, 1, 2, 3, 4, 5] if not sym[name] else [0, 1, 2, 4, 5]
            base = state[name].copy()
            lim = math.log(a["max_scale_change"])

            def fo(x, _base=base, _name=name, _free=free, _others=others, _allc=allc_others):
                st = _base.copy()
                for i, v in zip(_free, x):
                    st[i] = v
                if np.any(np.abs(st[:3]) > lim) or np.any(np.abs(st[3:]) > a["max_move"]):
                    return 3.0
                c = centres[_name]
                P = c + (pts[_name] - c) * np.exp(st[:3]) + st[3:] * diag
                sil = _others | splat_of(P, cp)
                s = 1.0 - _soft_iou(sil, ref_soft, 1)
                allc = np.concatenate(_allc + [P[::8]]) if _allc else P[::8]
                dims = allc.max(0) - allc.min(0)
                s += a["size_weight"] * float(np.mean(np.abs(np.log(np.maximum(dims, 1e-6) / want))))
                s += 0.01 * float(np.sum(st[:3] ** 2) + np.sum(st[3:] ** 2) * 4)
                for names, pm in part_defs:
                    if _name in names:
                        ps = np.zeros((h, w), dtype=bool)
                        for n in names:
                            ps |= splat_of(P if n == _name else moved(n), cp)
                        s += 0.5 * (1.0 - _iou(ps, pm)) / len(part_defs)
                return s
            steps = [0.08, 0.08, 0.08, 0.02, 0.02, 0.02]
            xb, vb = nelder_mead(fo, [base[i] for i in free], [steps[i] for i in free], iters=a["iterations"])
            for i, v in zip(free, xb):
                state[name][i] = v
        if a["refine_camera"]:
            def fc(x):
                return total([x[0], x[1], x[2], math.exp(x[3]), math.exp(x[4]), x[5], x[6]])[0] + \
                    0.002 * abs(math.log(math.exp(x[4]) / 50.0))
            x0 = [cp[0], cp[1], cp[2], math.log(cp[3]), math.log(cp[4]), cp[5], cp[6]]
            xb, _ = nelder_mead(fc, x0, [2.0, 2.0, 1.0, 0.03, 0.06, 0.005, 0.005], iters=max(30, a["iterations"] // 2))
            cp = [xb[0], xb[1], xb[2], math.exp(xb[3]), math.exp(xb[4]), xb[5], xb[6]]
    end_score, end_sil = total(cp)
    end_iou = _iou(end_sil, refm)
    changes = []
    if end_iou <= start_iou + 0.002:
        return {"photo": cam.name, "applied": False, "iou_before": round(start_iou, 4), "iou_after": round(end_iou, 4),
                "note": "No change improved the match: the remaining difference is in the parts' shapes, not their sizes and places. "
                        "Look at photo_compare's ghost image and reshape the parts it shows."}
    from mathutils import Matrix
    for o in movable:
        st = state[o.name]
        if not np.any(np.abs(st) > 1e-4):
            continue
        c = Vector(centres[o.name])
        s = np.exp(st[:3])
        T = Matrix.Translation(c + Vector(st[3:] * diag)) @ Matrix.Diagonal((s[0], s[1], s[2], 1.0)) @ Matrix.Translation(-c)
        o.matrix_world = T @ o.matrix_world
        changes.append({"object": o.name, "scale": [round(float(v), 3) for v in s], "move_m": rnd(Vector(st[3:] * diag), 4)})
    set_photo_camera(cam, cp, target)
    pz = pose(cam)
    pz.update({"yaw": round(float((cp[0] + 180) % 360 - 180), 2), "pitch": round(float(cp[1]), 2), "roll": round(float(cp[2]), 2),
               "distance": round(float(cp[3]), 4), "lens": round(float(cp[4]), 2), "shift": [round(float(cp[5]), 5), round(float(cp[6]), 5)],
               "fit_iou": round(end_iou, 4)})
    cam["mf_pose"] = json.dumps(pz)
    core.view_layer().update()
    out = {"photo": cam.name, "applied": True, "iou_before": round(start_iou, 4), "iou_after": round(end_iou, 4),
           "changes": changes, "camera": describe_pose(pz), "overall_size_held_to": [round(float(v), 4) for v in want],
           "size_source": size_source, "seconds": round(time.time() - t0, 1),
           "note": "Sizes and places only: the parts keep their shapes. One photo cannot see depth, so check the model turned "
                   "round (render_contact_sheet) and undo with restore if a part went somewhere the photo does not show. "
                   "Apply scale (apply_transforms) before bevels."}
    if not any(facts_dims):
        out["warning"] = "No real size recorded: the overall size was held to the model's current size. Record it with subject_facts."
    return out
