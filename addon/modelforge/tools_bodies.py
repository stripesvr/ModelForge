"""Bodies: how good human and animal models are made, as checks (0.14.0).

figure_check measures a human against the head-unit landmark rail, species_check measures a four-legged animal against
its species (posture, joint directions, contact, size, trunk, tail root), pose_test bends a rig to the extreme poses
reviewers use and measures what breaks, gait_check reads footfall, duty factor and foot sliding off an animation, and
face_shapes_check reads facial blend shapes against Apple's 52 ARKit shapes. The numbers come from the handbook
"How Good Human and Animal Models Are Made" and the anatomy, breed and engine references it cites.
"""
import math
import os
import re

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

from . import core
from . import realworld as rw
from .core import ToolError, rnd, tool
from .tools_audit import _finish, _issues, _meshes
from .tools_judge import _gather, surface_points


# ----------------------------------------------------------------------------------------------------- helpers
def _rig_of(objs):
    for o in objs:
        for m in o.modifiers:
            if m.type == "ARMATURE" and m.object is not None:
                return m.object
        if o.parent is not None and o.parent.type == "ARMATURE":
            return o.parent
    return None


class _Rest:
    """Context: evaluate meshes in the rig's rest pose (joints and landmarks are judged there, not mid-animation)."""

    def __init__(self, arm):
        self.arm = arm
        self.was = None

    def __enter__(self):
        if self.arm is not None:
            self.was = self.arm.data.pose_position
            self.arm.data.pose_position = "REST"
            core.view_layer().update()
        return self

    def __exit__(self, *exc):
        if self.arm is not None:
            self.arm.data.pose_position = self.was
            core.view_layer().update()
        return False


def _side_of(name):
    n = name.lower()
    if re.search(r"(^l[._-]|[._-]l$|left)", n):
        return "L"
    if re.search(r"(^r[._-]|[._-]r$|right)", n):
        return "R"
    return None


def _bones(arm, pattern, side=None):
    """Bones whose name (sides stripped) matches a regex, optionally on one side."""
    out = []
    for b in arm.data.bones:
        base = re.sub(r"(^[lr][._-]|[._-][lr]$|left|right|\.\d+$)", "", b.name.lower()).replace(".", "_")
        if re.search(pattern, base) and (side is None or _side_of(b.name) == side):
            out.append(b)
    return out


def _one(arm, pattern, side=None):
    bs = _bones(arm, pattern, side)
    return bs[0] if bs else None


def _W(arm, v):
    return arm.matrix_world @ v


def _bvh(parts):
    verts, polys, off = [], [], 0
    for _o, co, faces in parts:
        verts += co.tolist()
        polys += [tuple(i + off for i in f) for f in faces]
        off += len(co)
    return BVHTree.FromPolygons(verts, polys, epsilon=0.0) if polys else None


def _weighted_extent(o, arm, bone_names, origin, axis):
    """Farthest reach along `axis` from `origin` of the vertices mostly weighted to these bones (world space)."""
    idx = {g.index for g in o.vertex_groups if g.name in bone_names}
    if not idx:
        return None
    mw = o.matrix_world
    best = None
    for v in o.data.vertices:
        w = sum(g.weight for g in v.groups if g.group in idx)
        if w > 0.5:
            d = (mw @ v.co - origin).dot(axis)
            best = d if best is None else max(best, d)
    return best


# ------------------------------------------------------------------------------------------------- figure_check
CANON = [(1, "chin"), (2, "nipples"), (3, "navel"), (4, "crotch"), (5, "mid-thigh"), (6, "below knee"), (7, "mid-calf")]
STYLE_HEADS = {"realistic": 7.5, "heroic": 8.5, "stylized": 6.5, "chibi": 3.0}


@tool("figure_check")
def figure_check(a):
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    arm = _rig_of(objs)
    style, sex = a["style"], a["sex"]
    real = style in ("realistic", "heroic")
    issues, add = _issues()
    names = [o.name for o in objs]
    with _Rest(arm):
        dg = bpy.context.evaluated_depsgraph_get()
        parts = _gather(objs, dg)
        if not parts:
            raise ToolError("NO_FACES", "Nothing with faces to check")
        V = np.concatenate([p[1] for p in parts])
        zmin, zmax = float(V[:, 2].min()), float(V[:, 2].max())
        H = max(1e-6, zmax - zmin)
        pr = core.run("proportion_check", objects=names, style=style)
        hh = float(pr["head_height"])
        for i in pr["issues"]:
            add(i["severity"], i["problem"], i.get("objects", []), i.get("fix"), i.get("why", ""))
        cx = float((V[:, 0].min() + V[:, 0].max()) / 2)
        mid = V[(V[:, 2] > zmin + 0.4 * H) & (V[:, 2] < zmin + 0.6 * H)]
        cy = float(mid[:, 1].mean()) if len(mid) else float(V[:, 1].mean())
        bvh = _bvh(parts)
        lm = {}                     # landmark heights, metres above the floor
        out = {"height": rnd(H, 4), "height_cm": round(H * 100, 1), "unreal_units": round(H * 100, 1), "unity_units": round(H, 3),
               "head_height": rnd(hh, 4), "heads_tall": pr["heads_tall"], "style": style, "rig": arm.name if arm else None}
        # crotch: the first surface a ray meets going up between the legs
        hit = bvh.ray_cast(Vector((cx, cy, zmin - 0.01 * H)), Vector((0, 0, 1)), 1.2 * H) if bvh else (None,)
        if hit[0] is not None and zmin + 0.25 * H < hit[0].z < zmin + 0.7 * H:
            lm["crotch"] = hit[0].z - zmin
        # joints from the rig when there is one, else the narrowest leg section for the knee
        bones = {}
        if arm is not None:
            for key, pat in (("upper_arm", r"(upper_?arm|uparm|humerus)"), ("forearm", r"(fore_?arm|lower_?arm)"),
                             ("hand", r"^(hand|wrist)"), ("thigh", r"(thigh|upper_?leg|upleg)"), ("shin", r"(shin|calf|lower_?leg)"),
                             ("foot", r"^(foot|ankle)")):
                for sd in ("L", "R"):
                    b = _one(arm, pat, sd)
                    if b is not None:
                        bones["%s.%s" % (key, sd)] = b
        sd = "L" if "shin.L" in bones else "R"
        if "shin." + sd in bones:
            lm["knee"] = _W(arm, bones["shin." + sd].head_local).z - zmin
        else:
            leg = V[(V[:, 2] > zmin + 0.18 * H) & (V[:, 2] < zmin + 0.38 * H) & (V[:, 0] > cx + 0.01 * H)]
            if len(leg) > 40:
                edges = np.linspace(zmin + 0.18 * H, zmin + 0.38 * H, 21)
                w = [(float(np.ptp(s[:, 1])), (edges[i] + edges[i + 1]) / 2) for i in range(20)
                     for s in [leg[(leg[:, 2] >= edges[i]) & (leg[:, 2] < edges[i + 1])]] if len(s) > 4]
                if len(w) > 8:
                    lm["knee"] = min(w)[1] - zmin
        hand_len = None
        if "hand." + sd in bones:
            hb = bones["hand." + sd]
            wrist = _W(arm, hb.head_local)
            axis = (_W(arm, hb.tail_local) - wrist).normalized()
            kids = {hb.name} | {c.name for c in hb.children_recursive}
            body = next((o for o in objs if any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers)), None)
            if body is not None:
                hand_len = _weighted_extent(body, arm, kids, wrist, axis)
            if hand_len is None or hand_len < 0.3 * hb.length:
                hand_len = hb.length
            out["hand_length"] = rnd(hand_len, 4)
            out["hand_share_of_height"] = round(hand_len / H, 3)
            if real and not 0.095 <= hand_len / H <= 0.13:
                add("medium" if hand_len / H < 0.085 else "low",
                    "the hands are %.1f%% of the height (a real hand is about 11%%, as long as the face)" % (100 * hand_len / H), names,
                    "Scale the hands from the wrist toward 11% of the height: hand length = face length, middle finger = half the hand.",
                    "Small hands are the most common figure mistake; they make a figure look soft and unfinished.")
        if "upper_arm." + sd in bones and "forearm." + sd in bones:
            ua, fa = bones["upper_arm." + sd], bones["forearm." + sd]
            sh, el, wr = _W(arm, ua.head_local), _W(arm, ua.tail_local), _W(arm, fa.tail_local)
            upper, fore = (el - sh).length, (wr - el).length
            out["upper_arm"], out["forearm"] = rnd(upper, 4), rnd(fore, 4)
            if hand_len:
                knuckles = fore + 0.5 * hand_len
                r = upper / max(1e-9, knuckles)
                out["upper_arm_over_elbow_to_knuckles"] = round(r, 2)
                if real and not 0.85 <= r <= 1.18:
                    add("low", "the upper arm is %.2f of the elbow-to-knuckles length (they are equal on a real arm)" % r, names,
                        "Move the elbow: shoulder to elbow should equal elbow to knuckles.",
                        "A short forearm or a long upper arm is the arm error reviewers name first.")
                span = 2 * (abs(sh.x - cx) + upper + fore + hand_len)
                out["arm_span"] = rnd(span, 4)
                if real and not 0.95 <= span / H <= 1.09:
                    add("low", "the arm span is %.2f of the height (about 1.0-1.03 on real people)" % (span / H), names,
                        "Lengthen or shorten the arms so the span roughly equals the height.", "Arms that cannot reach look wrong in every pose.")
            hang = (el - sh).normalized().z < -0.75
            if hang:
                lm["elbow"] = el.z - zmin
        if "foot." + sd in bones:
            lm["ankle"] = _W(arm, bones["foot." + sd].head_local).z - zmin
    # the rail
    navel = H - 3 * hh
    rail = {"crown": round(H, 4)}
    for k, label in CANON:
        rail[label] = round(H - k * hh, 4)
    out["rail"] = rail
    out["landmarks"] = {k: round(v, 4) for k, v in lm.items()}
    if "crotch" in lm:
        c = lm["crotch"] / H
        out["crotch_share"] = round(c, 3)
        lo, hi = (0.44, 0.52) if style == "realistic" else (0.45, 0.56) if style == "heroic" else (0.3, 0.6)
        if c < lo:
            add("medium" if real else "low", "the crotch is at %d%% of the height: the legs are short (the half-height line should cross the pubic bone, about 47-50%%)" % round(100 * c), names,
                "Lengthen the legs (the thigh and shin, not the feet) until the crotch sits just under half the height.",
                "Short legs make an adult figure read as a child or a dwarf, even to people who cannot say why.")
        elif c > hi:
            add("low", "the crotch is at %d%% of the height: very long legs for a %s figure" % (round(100 * c), style), names,
                "Shorten the legs or lengthen the torso.", "Very long legs read as a fashion sketch, not a body.")
    if "knee" in lm:
        k = lm["knee"] / H
        out["knee_share"] = round(k, 3)
        if real and not 0.25 <= k <= 0.31:
            add("low", "the knee joint is at %d%% of the height (about 28%% on real people)" % round(100 * k), names,
                "Move the knee: %s." % ("up, the shin is too long" if k < 0.25 else "down, the thigh is too short"),
                "The knee sits above the middle of the leg; at 25% the shin reads too long.")
    if "elbow" in lm:
        d = (lm["elbow"] - navel) / hh
        out["elbow_from_navel_heads"] = round(d, 2)
        if real and abs(d) > 0.4:
            add("low", "with the arms hanging, the elbows are %.1f heads %s the navel line (they sit level with it)" % (abs(d), "above" if d > 0 else "below"), names,
                "Lengthen or shorten the upper arm so the elbow meets the navel line (3 heads down from the crown).",
                "Elbow at the navel is the quickest check of arm length.")
    # eyes: life size and spacing at real scale
    eyes = [o for o in core.scene_objects() if o.type == "MESH" and re.search(r"eye", o.name.lower())
            and not re.search(r"(brow|lash|lid|socket)", o.name.lower())]
    if real and eyes and 1.3 < H < 2.3:
        e = eyes[0]
        if len(eyes) == 1 and e.data.polygons and len(e.data.vertices) > 30:
            co = np.array([e.matrix_world @ v.co for v in e.data.vertices])
            left, right = co[co[:, 0] > cx], co[co[:, 0] <= cx]
            if len(left) > 10 and len(right) > 10:
                dia = float(np.mean([np.ptp(left[:, 2]), np.ptp(right[:, 2])]))
                ipd = float(abs(left[:, 0].mean() - right[:, 0].mean()))
                out["eyeball_mm"], out["ipd_mm"] = round(dia * 1000, 1), round(ipd * 1000, 1)
                if not 0.019 <= dia <= 0.029:
                    add("low", "the eyeballs are %.0f mm across (a real eye is about 24 mm)" % (dia * 1000), [e.name],
                        "Scale the eyeballs to 24 mm and fit the sockets and lids to them.", "Eyes the wrong size are read at once in a face.")
                if not rw.HUMAN["ipd"][0] <= ipd <= rw.HUMAN["ipd"][1]:
                    add("low", "the pupils are %.0f mm apart (adults 50-75 mm, about 63)" % (ipd * 1000), [e.name],
                        "Space the eyes one eye width apart.", "Eye spacing sets the face.")
    if real and not 1.45 <= H <= (2.2 if style == "heroic" else 2.05):
        add("low", "the figure is %.2f m tall, outside adult heights (1.45-2.05 m)" % H, names,
            "Build at real size: choose the height (global mean 1.71 m men, 1.59 m women), then derive every measurement from it.",
            "A character at the wrong scale breaks cameras, collision and animation speed in the engine.")
    if a["image"]:
        path = a.get("filepath") or os.path.join(core.out_dir(), "figure_rail.png")
        _draw_rail(parts, H, zmin, hh, rail, lm, path)
        out["image"] = path
    return _finish(issues, **out)


def _splat(P, ax_u, res_w, res_h, u0, v0, scale, img, color):
    """Paint points (already reduced to u, v) into an image as a solid silhouette."""
    u = ((P[:, 0] - u0) * scale).astype(np.int64)
    v = (res_h - 1 - (P[:, 1] - v0) * scale).astype(np.int64)
    ok = (u >= 0) & (u < res_w) & (v >= 0) & (v < res_h)
    mask = np.zeros((res_h, res_w), dtype=bool)
    mask[v[ok], u[ok]] = True
    for _ in range(2):                    # close the gaps between samples
        m2 = mask.copy()
        m2[1:, :] |= mask[:-1, :]
        m2[:-1, :] |= mask[1:, :]
        m2[:, 1:] |= mask[:, :-1]
        m2[:, :-1] |= mask[:, 1:]
        mask = m2
    img[mask, :3] = color
    return mask


def _draw_rail(parts, H, zmin, hh, rail, lm, path):
    """Front and side silhouettes on one image, with the head-unit rail (grey), the canon landmarks and the measured
    ones (orange) drawn across them."""
    from .tools_present import draw_text
    from .tools_texture import write as write_image
    P = np.concatenate([surface_points(parts, 260000), np.concatenate([p[1] for p in parts])])
    res_h = 900
    scale = (res_h - 80) / H
    xs, ys = P[:, 0], P[:, 1]
    wf, ws = float(np.ptp(xs)), float(np.ptp(ys))
    left = 150
    gap = 80
    res_w = int(left + (wf + ws) * scale + gap * 2 + 40)
    img = np.ones((res_h, res_w, 4), dtype=np.float32) * 0.93
    img[..., 3] = 1
    v0 = zmin - 40 / scale
    _splat(np.stack([xs, P[:, 2]], 1), None, res_w, res_h, xs.min() - left / scale, v0, scale, img, (0.16, 0.16, 0.18))
    _splat(np.stack([ys, P[:, 2]], 1), None, res_w, res_h, ys.min() - (left + wf * scale + gap) / scale, v0, scale, img, (0.16, 0.16, 0.18))

    def row(z):
        return int(round(res_h - 1 - (z - v0) * scale))
    for i in range(0, int(math.ceil(H / hh)) + 1):
        r = row(zmin + H - i * hh)
        if 0 <= r < res_h:
            img[r, left - 20:, :3] = (0.55, 0.55, 0.6)
            draw_text(img, "%d" % i, 8, r - 6, scale=2, color=(0.3, 0.3, 0.35), backing=False)
    for label, z in rail.items():
        if label in ("crown",):
            continue
        r = row(zmin + z)
        if 0 <= r < res_h:
            draw_text(img, label, 30, r + 3, scale=1, color=(0.25, 0.4, 0.75), backing=False)
    r = row(zmin + H / 2)
    img[r, left - 20:, :3] = (0.2, 0.55, 0.25)
    draw_text(img, "half", 30, r - 10, scale=1, color=(0.2, 0.55, 0.25), backing=False)
    for name, z in lm.items():
        r = row(zmin + z)
        if 0 <= r < res_h:
            img[max(0, r - 1):r + 2, left - 20:left + 30, :3] = (0.95, 0.5, 0.1)
            img[max(0, r - 1):r + 2, res_w - 60:res_w - 10, :3] = (0.95, 0.5, 0.1)
            draw_text(img, name, res_w - 58, r + 4, scale=1, color=(0.75, 0.35, 0.05), backing=False)
    draw_text(img, "HEADS %.1f  H %.2f M" % (H / hh, H), left, 8, scale=2, color=(0.2, 0.2, 0.25), backing=False)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    im = bpy.data.images.new("MF_rail", res_w, res_h, alpha=True)
    try:
        write_image(im, img)
        im.filepath_raw = path
        im.file_format = "PNG"
        im.save()
    finally:
        bpy.data.images.remove(im)


# ------------------------------------------------------------------------------------------------ species_check
def _species_of(objs, given):
    if given:
        return given
    for o in objs:
        s = o.get("mf_species")
        if s:
            return str(s)
    for o in objs:
        for w in rw.tokens(o.name):
            if w in rw.SPECIES:
                return w
    return None


def _runs(occ):
    """(start, end) index pairs of the runs of True in a boolean array."""
    out, s = [], None
    for i, v in enumerate(occ):
        if v and s is None:
            s = i
        elif not v and s is not None:
            out.append((s, i - 1))
            s = None
    if s is not None:
        out.append((s, len(occ) - 1))
    return out


@tool("species_check")
def species_check(a):
    objs = _meshes(a.get("objects"))
    if not objs:
        raise ToolError("NO_OBJECTS", "No visible mesh to check")
    sp = _species_of(objs, a.get("species"))
    info = rw.SPECIES.get(sp or "", {})
    style = a["style"]
    real = style == "realistic"
    arm = _rig_of(objs)
    issues, add = _issues()
    names = [o.name for o in objs]
    with _Rest(arm):
        dg = bpy.context.evaluated_depsgraph_get()
        parts = _gather(objs, dg)
        if not parts:
            raise ToolError("NO_FACES", "Nothing with faces to check")
        Vraw = np.concatenate([p[1] for p in parts])
        # long axis along Y, front (the higher end, where the head is) at -Y
        swap = np.ptp(Vraw[:, 0]) > np.ptp(Vraw[:, 1])
        y_ = 0 if swap else 1

        def T(P):
            P = np.array(P, dtype=np.float64)
            if swap:
                P = P[:, [1, 0, 2]]
            return P
        V0 = T(Vraw)
        L = float(np.ptp(V0[:, 1]))
        y0, y1 = float(V0[:, 1].min()), float(V0[:, 1].max())
        # which end is the head: the rig's head bone when there is one, else the end with more surface up high (a tail,
        # even one held up, is thin; a head and neck are not)
        hb = _one(arm, r"^(head|skull)") if arm else None
        if hb is not None:
            hy = float(T([tuple(arm.matrix_world @ hb.head_local)])[0][1])
            flip = hy > (y0 + y1) / 2
        else:
            S0 = surface_points([(o, T(co), f) for o, co, f in parts], 40000)
            zt = S0[:, 2].min() + 0.6 * np.ptp(S0[:, 2])
            top = S0[S0[:, 2] > zt]
            back_n = int((top[:, 1] > y1 - 0.25 * L).sum())
            front_n = int((top[:, 1] < y0 + 0.25 * L).sum())
            flip = back_n > front_n
        sgn = -1.0 if flip else 1.0

        def F(P):
            P = T(P)
            P[:, 1] *= sgn
            return P
        tparts = [(o, F(co), faces) for o, co, faces in parts]
        V = np.concatenate([F(Vraw), surface_points(tparts, 80000)])
        bvh = _bvh(tparts)
    zmin = float(V[:, 2].min())
    ground = a.get("ground_z")
    H = float(np.ptp(V[:, 2]))
    y0, y1 = float(V[:, 1].min()), float(V[:, 1].max())
    L = y1 - y0
    cx = float((V[:, 0].min() + V[:, 0].max()) / 2)
    out = {"species": sp, "posture_expected": info.get("posture"), "length": rnd(L, 4), "height": rnd(H, 4),
           "front_axis": ("-" if sgn > 0 else "+") + ("X" if swap else "Y"), "rig": arm.name if arm else None}
    # belly: the first surface a ray meets going up under the middle of the body
    bel = []
    for t in np.linspace(0.35, 0.6, 7):
        hit = bvh.ray_cast(Vector((cx, y0 + t * L, zmin - 0.01 * H)), Vector((0, 0, 1)), 2 * H)
        if hit[0] is not None:
            bel.append(hit[0].z - zmin)
    if not bel:
        raise ToolError("NO_LEGS", "Could not find the underside of the body between the legs",
                        hint="species_check reads a standing four-legged animal with its legs apart.")
    belly = float(np.median(bel))
    legs_pts = V[(V[:, 2] < zmin + belly * 0.9)]
    # split front and hind at the widest gap in y between leg points
    hist, edges = np.histogram(legs_pts[:, 1], bins=60, range=(y0, y1))
    runs = _runs(hist > max(2, 0.002 * len(legs_pts)))
    legs = {}
    if len(runs) >= 2:
        big = sorted(runs, key=lambda r: -hist[r[0]:r[1] + 1].sum())[:2]
        big.sort()
        cut = (edges[big[0][1] + 1] + edges[big[1][0]]) / 2
        for key, sel in (("front", legs_pts[:, 1] < cut), ("hind", legs_pts[:, 1] >= cut)):
            for sd, xs in (("L", legs_pts[:, 0] > cx), ("R", legs_pts[:, 0] <= cx)):
                pts = legs_pts[sel & xs]
                if len(pts) > 20:
                    legs["%s.%s" % (key, sd)] = pts
    out["legs_found"] = sorted(legs)
    if len(legs) < 4:
        add("low", "found %d separate legs (expected 4)" % len(legs), names, "Stand the animal with the legs apart so each can be read.",
            "The leg, contact and joint tests need four legs.")
    # withers: the top of the body just behind the front legs
    fy = np.mean([legs[k][:, 1].mean() for k in legs if k.startswith("front")]) if any(k.startswith("front") for k in legs) else y0 + 0.25 * L
    hy = np.mean([legs[k][:, 1].mean() for k in legs if k.startswith("hind")]) if any(k.startswith("hind") for k in legs) else y0 + 0.75 * L
    band = V[(V[:, 1] > fy) & (V[:, 1] < fy + 0.15 * L)]
    SH = float(band[:, 2].max() - zmin) if len(band) else H
    out["shoulder_height"] = rnd(SH, 4)
    out["belly_height"] = rnd(belly, 4)
    out["belly_share"] = round(belly / SH, 3) if SH > 0 else None
    if real and SH > 0 and belly / SH < 0.3:
        add("medium" if belly / SH < 0.22 else "low",
            "the belly clears the ground by only %.0f%% of the shoulder height: the legs are short or the body hangs low" % (100 * belly / SH), names,
            "Lengthen the legs (or slim the belly): a standing dog, cat, horse or deer clears about half its shoulder height; heavy, deep-bodied animals such as bears and cattle a little less.",
            "Leg length against body depth is what tells a bear from a badger at a glance.")
    rows = []
    tol = 0.012 * SH
    for key, pts in sorted(legs.items()):
        low = float(pts[:, 2].min() - zmin)
        con = pts[pts[:, 2] < zmin + low + tol]
        foot = float(np.ptp(con[:, 1])) if len(con) > 2 else 0.0
        row = {"leg": key, "lowest_above_floor": rnd(low, 4), "footprint_length": rnd(foot, 4)}
        rows.append(row)
        if low > 0.02 * SH:
            add("medium", "the %s foot floats %.0f mm above the ground" % (key.replace(".", " "), low * 1000), names,
                "Lower that leg or straighten it so the pad or hoof rests on the floor with the others.",
                "Feet that float or sink are the first thing that looks wrong in the engine; the animal skates.")
    out["legs"] = rows
    if ground is not None and abs(zmin - ground) > 0.01 * SH:
        add("low", "the animal %s the ground by %.0f mm" % ("floats above" if zmin > ground else "sinks into", abs(zmin - ground) * 1000), names,
            "Move it so the feet rest on the ground (z=%.3f)." % ground, "Contact sells weight.")
    # hind leg: the hock is the most backward point low on the leg, the stifle the most forward point high on it
    posture = info.get("posture")
    for sd in ("L", "R"):
        pts = legs.get("hind." + sd)
        if pts is None:
            continue
        zs = np.linspace(zmin, zmin + belly * 0.9, 13)
        line = [(float(s[:, 1].mean()), (zs[i] + zs[i + 1]) / 2 - zmin) for i in range(12)
                for s in [pts[(pts[:, 2] >= zs[i]) & (pts[:, 2] < zs[i + 1])]] if len(s) > 3]
        if len(line) < 8:
            continue
        lowp = [p for p in line if 0.06 * SH < p[1] < 0.5 * belly]
        highp = [p for p in line if 0.5 * belly <= p[1]]
        if not lowp or not highp:
            continue
        hock = max(lowp)                   # largest y = furthest back
        stifle = min(highp)
        out["hock_height_share"] = round(hock[1] / SH, 3)
        out["stifle_ahead_of_hock"] = rnd(hock[0] - stifle[0], 4)
        if posture in ("digitigrade", "unguligrade"):
            if hock[0] - stifle[0] < -0.02 * SH:
                add("medium", "the hind legs bend like a human knee: the lowest bend points forward", names,
                    "Hind leg of a %s: stifle (the true knee) high and forward, hock (the heel) lower and pointing back, then the foot down to the toes." % sp,
                    "Reading the hock as a knee is the classic animal mistake; it makes a backwards leg.")
            if hock[1] < 0.1 * SH:
                add("medium", "the heel (hock) is %.0f%% of the shoulder height off the ground: a %s stands on its toes" % (100 * hock[1] / SH, sp), names,
                    "Lift the hock to about a quarter to a third of the shoulder height; only the toes (or the hoof) touch the floor.",
                    "Digitigrade and hoofed animals stand with the heel high; a heel on the floor is a human or bear leg.")
        break
    if posture == "plantigrade" and rows:
        hind = [r for r in rows if r["leg"].startswith("hind")]
        if hind and max(r["footprint_length"] for r in hind) < 0.15 * SH:
            add("medium", "a %s walks on its whole sole, but the hind feet touch the ground only at the toes (%.0f%% of the shoulder height)" % (sp, 100 * max(r["footprint_length"] for r in hind) / SH), names,
                "Bring the hock down to the ground and lay the hind foot flat, heel to toes (a bear's hind foot is about a quarter of its shoulder height long).",
                "Foot posture is the fastest read of a mammal's build; a bear on tiptoe reads as a dog.")
    # front legs drop straight from the shoulder to the toes
    for sd in ("L", "R"):
        pts = legs.get("front." + sd)
        if pts is None:
            continue
        zs = np.linspace(zmin, zmin + belly * 0.9, 10)
        ys_ = [float(s[:, 1].mean()) for i in range(9) for s in [pts[(pts[:, 2] >= zs[i]) & (pts[:, 2] < zs[i + 1])]] if len(s) > 3]
        if len(ys_) >= 6:
            lean = max(ys_) - min(ys_)
            out["front_leg_lean"] = rnd(lean, 4)
            if lean > 0.2 * SH:
                add("low", "the front legs lean %.0f%% of the shoulder height between elbow and toes" % (100 * lean / SH), names,
                    "Stand the forelegs straight under the shoulders (a plumb line from the shoulder blade falls through the foot).",
                    "Conformation judges read the legs against plumb lines; slanted legs look like a stumble.")
        break
    # size against the species
    if real and info.get("shoulder"):
        lo, hi = info["shoulder"]
        out["shoulder_range"] = [lo, hi]
        if not lo <= SH <= hi:
            off = SH / (lo if SH < lo else hi)
            add("medium" if off < 0.75 or off > 1.33 else "low",
                "the shoulder height is %.2f m; a %s stands %.2f-%.2f m" % (SH, sp, lo, hi), names,
                "Scale the whole animal (typical %.2f m at the shoulder); create_creature builds species at life size." % info["typical"],
                "An animal at the wrong scale reads as a toy or a pony next to a person, and breaks collision and camera.")
    # trunk length and nose to rump, read on a slice through the lower chest (under the neck and the tail)
    zt = zmin + belly + 0.3 * (SH - belly)
    sl = V[(np.abs(V[:, 2] - zt) < 0.05 * SH) & (np.abs(V[:, 0] - cx) < 0.5 * np.ptp(V[:, 0]))
           & (V[:, 1] > fy - 0.22 * L) & (V[:, 1] < hy + 0.16 * L)]       # the trunk lies around the legs, not out on the tail
    if len(sl) > 50:
        # only the bins the body fills: it crosses the middle and is wide; a hanging tail is narrow, a leg off-centre
        idx = np.clip(((sl[:, 1] - y0) / max(1e-9, L) * 80).astype(int), 0, 79)
        wid = np.zeros(80)
        full = float(np.ptp(sl[:, 0])) or 1.0
        for b_ in np.unique(idx):
            xs = sl[idx == b_, 0]
            if len(xs) > 1 and xs.min() < cx - 0.08 * full and xs.max() > cx + 0.08 * full:
                wid[b_] = float(np.ptp(xs))
        occ = wid > 0.25 * wid.max() if wid.max() > 0 else wid > 0
        rs = _runs(occ)
        if rs:
            r = max(rs, key=lambda r: r[1] - r[0])
            trunk = (r[1] - r[0] + 1) * L / 80
            rump = y0 + (r[1] + 1) * L / 80
            out["trunk_over_shoulder_height"] = round(trunk / SH, 2)
            out["nose_rump_over_shoulder_height"] = round((rump - y0) / SH, 2)
            if real and info.get("trunk") and not info["trunk"][0] - 0.1 <= trunk / SH <= info["trunk"][1] + 0.1:
                add("low", "the trunk is %.2f times the shoulder height (a %s: %.2f-%.2f)" % (trunk / SH, sp, info["trunk"][0], info["trunk"][1]), names,
                    "Lengthen or shorten the body between the shoulder and the buttock.", "Body length over height is the first measured ratio of a species.")
            if real and info.get("nose_rump") and not info["nose_rump"][0] - 0.1 <= (rump - y0) / SH <= info["nose_rump"][1] + 0.1:
                add("low", "nose to rump is %.2f times the shoulder height (a %s: %.1f-%.1f)" % ((rump - y0) / SH, sp, info["nose_rump"][0], info["nose_rump"][1]), names,
                    "Change the body length.", "Body length over height is the first measured ratio of a species.")
            # tail root: thickness just behind the rump against the depth of the hindquarters
            tail = V[(V[:, 1] > rump + 0.01 * L) & (V[:, 1] < rump + 0.06 * L) & (V[:, 2] > zmin + belly)]
            hq = V[(np.abs(V[:, 1] - hy) < 0.04 * L) & (V[:, 2] > zmin + belly * 0.9)]
            if len(tail) > 10 and len(hq) > 10 and sp not in ("bear", "deer"):
                root = min(float(np.ptp(tail[:, 2])), float(np.ptp(tail[:, 0])))
                depth = float(np.ptp(hq[:, 2]))
                out["tail_root_share"] = round(root / max(1e-9, depth), 3)
                if root < 0.12 * depth:
                    add("low", "the tail root is %d%% of the depth of the hindquarters" % round(100 * root / depth), names,
                        "Thicken the root: the tail continues the spine, as thick as the last vertebrae and their muscle, then tapers.",
                        "A thin tail root is the most common tail mistake; it reads as a stick stuck on.")
    # topline: withers, a slight dip at the loin, the croup
    tops = []
    for yy in np.linspace(fy, hy, 12):
        s = V[np.abs(V[:, 1] - yy) < 0.015 * L]
        if len(s):
            tops.append((yy, float(s[:, 2].max())))
    if len(tops) >= 8:
        t = np.array(tops)
        chord = t[0, 1] + (t[:, 0] - t[0, 0]) * (t[-1, 1] - t[0, 1]) / max(1e-9, t[-1, 0] - t[0, 0])
        dev = float(np.max(np.abs(t[:, 1] - chord)))
        out["topline_shape"] = rnd(dev / SH, 3)
        if dev < 0.01 * SH and real:
            add("low", "the back is a dead straight line from withers to croup", names,
                "Shape the topline: withers high over the shoulder blades, a slight dip at the loin, the croup rising over the hips.",
                "A straight line from withers to tail is almost always wrong; the spine is a beam with a spring in it.")
    # chest: deep and narrow, not wide and shallow
    cs = V[(np.abs(V[:, 1] - fy) < 0.05 * L) & (V[:, 2] > zmin + belly * 0.9)]
    if len(cs) > 20:
        wid, dep = float(np.ptp(cs[:, 0])), float(SH - belly)
        out["chest_width_over_depth"] = round(wid / max(1e-9, dep), 2)
        if real and sp not in ("bear",) and wid > 1.2 * dep:
            add("low", "the chest is %.1f times wider than it is deep" % (wid / dep), names,
                "Narrow the ribcage and deepen it: a four-legged animal's chest is narrow side to side and deep.",
                "Building the ribcage from the front makes a barrel; the quadruped thorax is a deep keel.")
    if arm is not None:
        _rig_species(arm, sp, info, add, out, zmin, SH, F)
    return _finish(issues, **out)


def _rig_species(arm, sp, info, add, out, zmin, SH, F):
    """Bone-level checks of a four-legged rig: scapula, spine, tail chain, root, and joints bending the right way."""
    bones = arm.data.bones
    mw = arm.matrix_world
    deform = [b for b in bones if b.use_deform]
    out["bones"] = len(bones)
    roots = [b for b in bones if b.parent is None]
    if roots and abs(F([mw @ roots[0].head_local])[0][2] - zmin) > 0.05 * SH:
        add("low", "the root bone %s is not on the floor" % roots[0].name, [arm.name],
            "Put a root bone on the floor between the feet and parent the hips to it.",
            "Root motion and foot placement in engines measure from a root on the floor; without it the feet slide.")
    if not _bones(arm, r"(scapula|shoulder_?blade|clavicle|shoulder)"):
        add("low", "no shoulder-blade bone above the front legs", [arm.name],
            "Add a scapula bone between the chest and each upper arm.",
            "A four-legged animal has no collarbone: the shoulder blade slides over the ribs, and a fixed ball joint makes the front leg stiff.")
    spine = _bones(arm, r"^(spine|back|chest|torso)")
    out["spine_bones"] = len(spine)
    if len(spine) < 2:
        add("low", "the back has %d bone%s" % (len(spine), "" if len(spine) == 1 else "s"), [arm.name],
            "Give the spine 2-4 bones between the hips and the chest.", "The gallop folds and stretches the back; one bone cannot.")
    tail = _bones(arm, r"^tail")
    out["tail_bones"] = len(tail)
    want = info.get("tail_bones")
    if tail and want and not want[0] <= len(tail) <= want[1] + 2:
        add("low", "the tail has %d bones (%d-%d for this tail)" % (len(tail), want[0], want[1]), [arm.name],
            "Long tails take 4-6 bones, short ones 2-3.", "Too few bones bend the tail in kinks; too many cost and jitter.")
    # joint directions in the side view (front at -Y): elbow back, stifle forward, hock back
    def W(v):
        return Vector(F([mw @ v])[0])
    for sd in ("L", "R"):
        ua, fa = _one(arm, r"(upper_?arm|humerus)", sd), _one(arm, r"(fore_?arm|radius)", sd)
        th, sh = _one(arm, r"(thigh|femur)", sd), _one(arm, r"(shin|tibia|lower_?leg)", sd)
        hp = _one(arm, r"(hind_?paw|metatars|hind_?foot)", sd)

        def bow(a_, b_, c_):
            """How far b sits behind (+) the line a-c, in the side view (y up the body is back)."""
            a2, b2, c2 = Vector((a_.y, a_.z)), Vector((b_.y, b_.z)), Vector((c_.y, c_.z))
            d = (c2 - a2)
            if d.length < 1e-9:
                return 0.0
            n = Vector((d.y, -d.x)).normalized()       # points back (+y) for a leg going down
            if n.x < 0:
                n = -n
            return (b2 - a2).dot(n)
        if ua and fa and bow(W(ua.head_local), W(ua.tail_local), W(fa.tail_local)) < -0.01 * SH:
            add("medium", "the front elbow (%s) bends forward" % fa.name, [arm.name], "Elbow back: the upper arm runs down and back from the shoulder.",
                "In four-legged animals the elbow points back and the knee (stifle) forward.")
        if th and sh and bow(W(th.head_local), W(th.tail_local), W(sh.tail_local)) > 0.01 * SH:
            add("medium", "the stifle (%s) bends backward" % sh.name, [arm.name], "Stifle forward, hock back.",
                "The hind knee points forward; a backward knee reverses the whole leg.")
        if sh and hp and bow(W(sh.head_local), W(sh.tail_local), W(hp.tail_local)) < -0.01 * SH:
            add("medium", "the hock (%s) bends forward" % hp.name, [arm.name], "The hock (the heel) points back.",
                "A forward hock is a human knee on an animal leg.")
        break


# ---------------------------------------------------------------------------------------------------- pose_test
# Each pose: (bone pattern, side or None for both/centre, degrees, how) where how is a direction the bone's tail moves
# toward at rest ("fwd" -Y, "back" +Y, "up", "down", "out" away from the middle), "twist" about the bone, or "yaw".
HUMAN_POSES = {
    "elbow_bend": [(r"(fore_?arm|lower_?arm)", None, 120, "fwd")],
    "arm_raise": [(r"^(shoulder|clavicle)", None, 30, "up"), (r"(upper_?arm|uparm)", None, 120, "out")],
    "knee_crouch": [(r"(thigh|upper_?leg|upleg)", None, 95, "fwd"), (r"(shin|calf|lower_?leg)", None, 125, "back")],
    "forearm_twist": [(r"(fore_?arm|lower_?arm)", None, 90, "twist")],
    "head_turn": [(r"^neck", None, 35, "yaw"), (r"^head", None, 35, "yaw")],
    "spine_bend": [(r"^(spine|chest)", None, 22, "fwd")],
}
QUAD_POSES = {
    "front_leg_lift": [(r"(upper_?arm|humerus)", None, 55, "fwd"), (r"(fore_?arm|radius)", None, 70, "back"),
                       (r"(front_?paw)", None, 50, "back")],
    "hind_leg_lift": [(r"(thigh|femur)", None, 50, "fwd"), (r"(shin|tibia)", None, 60, "back")],
    "gallop_curve": [(r"^(spine|chest)", None, 12, "down")],
    "head_turn": [(r"^neck", None, 30, "yaw")],
    "jaw_open": [(r"^jaw", None, 25, "down")],
    "tail_swing": [(r"^tail", None, 14, "yaw")],
}


def _is_quadruped(arm):
    return bool(_bones(arm, r"(front_?paw|hind_?paw|scapula|hoof|front_?leg|hind_?leg)"))


def _pose(arm, spec, side_filter=None):
    """Apply one pose; returns the bones it moved."""
    from .tools_craft import _axis_rot
    moved = []
    for pat, side, deg, how in spec:
        for b in _bones(arm, pat, side):
            pb = arm.pose.bones[b.name]
            rest = arm.matrix_world.to_3x3() @ b.matrix_local.to_3x3()
            d = (rest @ Vector((0, 1, 0))).normalized()
            if how == "twist":
                axis = d
            elif how == "yaw":
                axis = Vector((0, 0, 1))
            else:
                sx = 1.0 if (arm.matrix_world @ b.head_local).x >= (arm.matrix_world.translation.x) else -1.0
                target = {"fwd": Vector((0, -1, 0)), "back": Vector((0, 1, 0)), "up": Vector((0, 0, 1)),
                          "down": Vector((0, 0, -1)), "out": Vector((sx, 0, 0))}[how]
                axis = d.cross(target)
                if axis.length < 1e-6:
                    axis = d.cross(Vector((0, -1, 0)))
                axis.normalize()
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = _axis_rot(arm, pb, axis, deg) @ pb.rotation_quaternion
            moved.append(b.name)
    return moved


def _eval_coords(o):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3) @ np.array(o.matrix_world.to_3x3()).T + np.array(o.matrix_world.translation)
        tris = np.array([tuple(t.vertices) for t in me.loop_triangles] if me.loop_triangles else [], dtype=np.int64)
        if not len(tris):
            me.calc_loop_triangles()
            tris = np.array([tuple(t.vertices) for t in me.loop_triangles], dtype=np.int64)
        return co, tris
    finally:
        ev.to_mesh_clear()


def _measure(rest, posed, tris, region_v, twist=None):
    """What the pose did to the skin in the region: collapsed faces, stretch, self-intersection, volume, twist ring."""
    reg_t = tris[region_v[tris].all(axis=1)]
    if not len(reg_t):
        return None
    def areas(P):
        a, b, c = P[reg_t[:, 0]], P[reg_t[:, 1]], P[reg_t[:, 2]]
        return 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    ar, ap = areas(rest), areas(posed)
    ok = ar > 1e-14
    ratio = ap[ok] / ar[ok]
    collapsed = float((ratio < 0.2).mean()) if len(ratio) else 0.0
    E = np.concatenate([reg_t[:, [0, 1]], reg_t[:, [1, 2]], reg_t[:, [2, 0]]])
    lr = np.linalg.norm(rest[E[:, 0]] - rest[E[:, 1]], axis=1)
    lp = np.linalg.norm(posed[E[:, 0]] - posed[E[:, 1]], axis=1)
    good = lr > 1e-9
    stretch = float(np.max(lp[good] / lr[good])) if good.any() else 1.0
    squash = float(np.min(lp[good] / lr[good])) if good.any() else 1.0
    def vol(P):
        c = P[np.unique(reg_t)].mean(axis=0)
        a, b, cc = P[reg_t[:, 0]] - c, P[reg_t[:, 1]] - c, P[reg_t[:, 2]] - c
        return abs(float(np.einsum("ij,ij->i", a, np.cross(b, cc)).sum()) / 6.0)
    vr = vol(rest)
    kept = vol(posed) / vr if vr > 1e-15 else 1.0
    bvh = BVHTree.FromPolygons(posed.tolist(), reg_t.tolist(), epsilon=0.0)
    pairs = bvh.overlap(bvh)
    bad = set()
    for i, j in pairs:
        if i == j:
            continue
        if set(reg_t[i].tolist()) & set(reg_t[j].tolist()):
            continue
        bad.add(i)
        bad.add(j)
    res = {"faces": int(len(reg_t)), "collapsed_share": round(collapsed, 4), "max_stretch": round(stretch, 2),
           "min_squash": round(squash, 2), "volume_kept": round(kept, 3), "self_intersecting_share": round(len(bad) / len(reg_t), 4)}
    if twist is not None:
        h, t, verts = twist
        ax = t - h
        Lb = np.linalg.norm(ax)
        u = ax / max(Lb, 1e-12)
        s = (rest[verts] - h) @ u
        ring = verts[(s > 0.35 * Lb) & (s < 0.65 * Lb)]
        if len(ring) > 6:
            def rad(P):
                c = P[ring].mean(axis=0)
                return float(np.mean(np.linalg.norm(P[ring] - c, axis=1)))
            res["twist_ring_kept"] = round(rad(posed) / max(1e-12, rad(rest)), 3)
    return res


@tool("pose_test")
def pose_test(a):
    objs = [o for o in _meshes(a.get("objects")) if any(m.type == "ARMATURE" and m.object for m in o.modifiers)]
    if not objs:
        raise ToolError("NO_RIG", "No visible mesh here is skinned to an armature",
                        hint="armature_create and armature_bind first, or pass the skinned body in objects.")
    body = max(objs, key=lambda o: len(o.data.vertices))
    arm = next(m.object for m in body.modifiers if m.type == "ARMATURE" and m.object)
    quad = _is_quadruped(arm)
    table = QUAD_POSES if quad else HUMAN_POSES
    wanted = a.get("poses") or list(table)
    unknown = [p for p in wanted if p not in table]
    if unknown:
        raise ToolError("BAD_ARGUMENT", "Unknown poses %s for a %s rig" % (unknown, "four-legged" if quad else "human"),
                        hint="Poses here: %s" % list(table))
    strength = a["strength"]
    issues, add = _issues()
    # keep the animation and the current pose; test from the rest pose
    ad = arm.animation_data
    action = ad.action if ad else None
    saved = {pb.name: (pb.rotation_mode, pb.rotation_quaternion.copy(), pb.rotation_euler.copy(), pb.location.copy(), pb.scale.copy())
             for pb in arm.pose.bones}
    pos_was = arm.data.pose_position
    rows, shots = [], []
    try:
        if action is not None:
            ad.action = None
        arm.data.pose_position = "POSE"
        for pb in arm.pose.bones:
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = (1, 0, 0, 0)
            pb.location = (0, 0, 0)
            pb.scale = (1, 1, 1)
        core.view_layer().update()
        rest, tris = _eval_coords(body)
        vg = {g.index: g.name for g in body.vertex_groups}
        nv = len(body.data.vertices)
        W = {}
        for v in body.data.vertices:
            for g in v.groups:
                if g.weight > 0.2:
                    W.setdefault(vg.get(g.group), []).append(v.index)
        for name in wanted:
            spec = [(p, s, d * strength, h) for p, s, d, h in table[name]]
            moved = _pose(arm, spec)
            core.view_layer().update()
            if not moved:
                rows.append({"pose": name, "skipped": "no matching bones"})
                continue
            posed, _ = _eval_coords(body)
            region = np.zeros(nv, dtype=bool)
            for bn in set(moved) | {arm.data.bones[b].parent.name for b in moved if arm.data.bones[b].parent}:
                region[W.get(bn, [])] = True
            twist = None
            if any(h == "twist" for _p, _s, _d, h in table[name]):
                b = arm.data.bones[moved[0]]
                twist = (np.array(arm.matrix_world @ b.head_local), np.array(arm.matrix_world @ b.tail_local), np.array(W.get(b.name, []), dtype=np.int64))
            m = _measure(rest, posed, tris, region, twist)
            if m is None:
                rows.append({"pose": name, "bones": moved, "skipped": "no skin weighted to these bones"})
            else:
                m.update({"pose": name, "bones": moved})
                rows.append(m)
                where = "%s (%s)" % (name.replace("_", " "), ", ".join(moved[:2]))
                if m["self_intersecting_share"] > 0.1:
                    add("medium", "%s: the skin passes through itself (%.1f%% of the faces there)" % (where, 100 * m["self_intersecting_share"]), [body.name],
                        "Move the joint to the centre of rotation, add supporting loops at the bend, or a corrective shape key for this pose.",
                        "Skin that folds through itself at a bend shows in every animation that reaches the pose.")
                elif m["self_intersecting_share"] > 0.03:
                    add("low", "%s: some skin passes through itself (%.1f%% of the faces there; flesh meeting flesh inside a full bend is normal)" % (where, 100 * m["self_intersecting_share"]), [body.name],
                        "Check the inside of the bend: smooth the weights across the joint or add a loop there.", "Folds through the skin flicker in motion.")
                if m["collapsed_share"] > 0.03:
                    add("medium" if m["collapsed_share"] > 0.08 else "low",
                        "%s: %.0f%% of the faces collapse to almost nothing" % (where, 100 * m["collapsed_share"]), [body.name],
                        "Spread the weights over more of the limb and add edge loops at the joint (3 or more per bend).",
                        "Collapsed faces are the pinch reviewers see first on an elbow or knee.")
                if m["volume_kept"] < 0.8:
                    add("medium" if m["volume_kept"] < 0.7 else "low", "%s: the joint keeps %d%% of its volume" % (where, round(100 * m["volume_kept"])), [body.name],
                        "Add a corrective shape key or helper bone that pushes the volume back, or soften the weights.",
                        "Linear skinning loses volume at a bend; the limb looks like a deflated tube.")
                if m.get("twist_ring_kept") is not None and m["twist_ring_kept"] < 0.75:
                    add("medium", "%s: the limb narrows to %d%% when it twists (the candy-wrapper collapse)" % (where, round(100 * m["twist_ring_kept"])), [body.name],
                        "Add twist bones along the segment (two per segment spread the roll), or a corrective shape.",
                        "One bone carrying the whole twist collapses the limb; twist bones are standard in game rigs.")
                if m["max_stretch"] > 3.0:
                    add("low", "%s: some edges stretch %.1f times" % (where, m["max_stretch"]), [body.name],
                        "Spread the weights more evenly across the joint.", "Stretched faces smear the texture at the bend.")
            if a["image"]:
                shots.append((name, _shot(body, arm)))
            for b in moved:
                pb = arm.pose.bones[b]
                pb.rotation_quaternion = (1, 0, 0, 0)
            core.view_layer().update()
    finally:
        for pb in arm.pose.bones:
            mode, q, e, loc, sc = saved[pb.name]
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = q
            pb.rotation_mode = mode
            pb.rotation_euler = e
            pb.location = loc
            pb.scale = sc
        arm.data.pose_position = pos_was
        if action is not None:
            ad.action = action
        core.scene().frame_set(core.scene().frame_current)
    out = {"object": body.name, "armature": arm.name, "rig": "four-legged" if quad else "human", "strength": strength, "poses": rows}
    tested = [r for r in rows if "faces" in r]
    if tested:
        out["worst"] = min(tested, key=lambda r: (r["volume_kept"], -r["self_intersecting_share"]))["pose"]
    if shots:
        path = a.get("filepath") or os.path.join(core.out_dir(), "pose_test.png")
        _sheet(shots, path)
        out["image"] = path
    return _finish(issues, **out)


def _shot(body, arm):
    from .tools_judge import render_mask
    import tempfile
    dg = bpy.context.evaluated_depsgraph_get()
    co, _t = _eval_coords(body)
    path = os.path.join(tempfile.gettempdir(), "mf_pose_%d.png" % abs(hash(body.name)))
    img, _m = render_mask([body], co[:: max(1, len(co) // 4000)], 35, 12, 360, path, mode="clay")
    return img


def _sheet(shots, path):
    from .tools_present import _fit, draw_text
    from .tools_texture import write as write_image
    n = len(shots)
    cols = min(3, n)
    rows = int(math.ceil(n / cols))
    size = 360
    big = np.ones((rows * size, cols * size, 4), dtype=np.float32) * 0.1
    big[..., 3] = 1
    for i, (name, img) in enumerate(shots):
        r, c = divmod(i, cols)
        tile = _fit(img, size)
        big[r * size:(r + 1) * size, c * size:(c + 1) * size] = tile
        draw_text(big, name.replace("_", " "), c * size + 8, r * size + 8, scale=2)
    im = bpy.data.images.new("MF_pose_sheet", big.shape[1], big.shape[0], alpha=True)
    try:
        write_image(im, big)
        im.filepath_raw = path
        im.file_format = "PNG"
        im.save()
    finally:
        bpy.data.images.remove(im)


# ---------------------------------------------------------------------------------------------------- gait_check
def _feet(arm, given):
    """Foot bones (the part that meets the ground) by leg: front/hind for four legs, else L/R."""
    if given:
        miss = [b for b in given if b not in arm.data.bones]
        if miss:
            raise ToolError("BONE_NOT_FOUND", "No bones %s in %s" % (miss, arm.name), hint="Bones: %s" % [b.name for b in arm.data.bones][:60])
        return {b: arm.data.bones[b] for b in given}
    out = {}
    for sd in ("L", "R"):
        for key, pat in (("front", r"(front_?paw|front_?foot|fore_?foot|front_?hoof|hand)"), ("hind", r"(hind_?paw|hind_?foot|back_?foot|hind_?hoof)")):
            b = _one(arm, pat, sd)
            if b is not None and _is_quadruped(arm):
                out["%s.%s" % (key, sd)] = b
        if not _is_quadruped(arm):
            b = _one(arm, r"^(foot|ankle)", sd) or _one(arm, r"(toe)", sd)
            if b is not None:
                out["foot.%s" % sd] = b
    return out


def _classify(strikes, n_feet):
    """Name the gait from the phase (0-1) at which each foot strikes."""
    ph = dict(strikes)
    times = sorted(ph.values())
    beats = []
    for t in times:
        if not beats or min(min(abs(t - b), 1 - abs(t - b)) for b in beats) > 0.06:
            beats.append(t)
    if n_feet == 2:
        if len(ph) == 2:
            d = abs(ph.get("foot.L", 0) - ph.get("foot.R", 0)) % 1.0
            return ("biped walk or run" if abs(d - 0.5) < 0.08 else "uneven biped step"), len(beats)
        return "unknown", len(beats)
    def gap(a_, b_):
        d = abs(ph[a_] - ph[b_]) % 1.0
        return min(d, 1 - d)
    keys = ("hind.L", "front.L", "hind.R", "front.R")
    if not all(k in ph for k in keys):
        return "unknown", len(beats)
    if gap("hind.L", "front.R") < 0.07 and gap("hind.R", "front.L") < 0.07 and gap("hind.L", "hind.R") > 0.35:
        return "trot", len(beats)
    if gap("hind.L", "front.L") < 0.07 and gap("hind.R", "front.R") < 0.07:
        return "pace", len(beats)
    seq = sorted(keys, key=lambda k: (ph[k] - ph["hind.L"]) % 1.0)
    offs = [(ph[k] - ph["hind.L"]) % 1.0 for k in seq]
    if seq == ["hind.L", "front.L", "hind.R", "front.R"] and all(abs(o - e) < 0.1 for o, e in zip(offs, (0, 0.25, 0.5, 0.75))):
        return "walk (lateral sequence)", len(beats)
    if seq == ["hind.L", "front.R", "hind.R", "front.L"] and all(abs(o - e) < 0.1 for o, e in zip(offs, (0, 0.25, 0.5, 0.75))):
        return "walk (diagonal sequence)", len(beats)
    if gap("hind.L", "hind.R") < 0.2 and gap("front.L", "front.R") < 0.2:
        return "gallop or bound", len(beats)
    return "irregular", len(beats)


@tool("gait_check")
def gait_check(a):
    arm = core.get_obj(a, "armature", required=True)
    if arm.type != "ARMATURE":
        raise ToolError("NOT_AN_ARMATURE", "%r is a %s" % (arm.name, arm.type))
    feet = _feet(arm, a.get("feet"))
    if len(feet) < 2:
        raise ToolError("NO_FEET", "Could not find the foot bones of %s by name" % arm.name,
                        hint="Pass feet=[...] (the bones whose tail touches the ground), e.g. foot.L and foot.R, or front_paw.L ...")
    sc = core.scene()
    ad = arm.animation_data
    act = ad.action if ad else None
    if act is None:
        raise ToolError("NO_ANIMATION", "%s has no action to read" % arm.name, hint="walk_cycle (people) or create_creature walk=true (animals).")
    f0, f1 = a.get("frame_start"), a.get("frame_end")
    if f0 is None or f1 is None:
        r0, r1 = act.frame_range
        if r0 - 0.5 <= sc.frame_start and sc.frame_end <= r1 + 0.5 and sc.frame_end - sc.frame_start >= 4:
            d0, d1 = sc.frame_start, sc.frame_end          # the loop as the scene plays it
        else:
            d0, d1 = int(round(r0)), int(round(r1)) - 1    # the last key repeats the first in a loop
        f0 = d0 if f0 is None else f0
        f1 = d1 if f1 is None else f1
    frames = list(range(int(f0), int(f1) + 1))
    n = len(frames)
    if n < 6:
        raise ToolError("TOO_SHORT", "Only %d frames to read" % n)
    here = sc.frame_current
    mw = arm.matrix_world
    leg = max(b.length for b in arm.data.bones) * 2.5
    thigh = _one(arm, r"(thigh|upper_?leg|femur)")
    shin = _one(arm, r"(shin|lower_?leg|tibia)")
    if thigh and shin:
        leg = (thigh.length + shin.length) * mw.to_scale().z
    hips = _one(arm, r"^(hips?|pelvis)") or next(b for b in arm.data.bones if b.parent is None)
    # the sole: each end of the foot bone lowered by its height above the ground at rest, so an ankle that sits 8 cm up
    # stands for the heel under it and a paw's tip for the pad
    rest_z = {k: ((mw @ b.head_local).z, (mw @ b.tail_local).z) for k, b in feet.items()}
    rest_ground = min(min(v) for v in rest_z.values())

    def sole(k, b):
        pb = arm.pose.bones[b.name]
        h, t = mw @ pb.head, mw @ pb.tail
        hz, tz = h.z - (rest_z[k][0] - rest_ground), t.z - (rest_z[k][1] - rest_ground)
        return Vector((t.x, t.y, tz)) if tz <= hz else Vector((h.x, h.y, hz))
    pos = {k: [] for k in feet}
    mid = {k: [] for k in feet}
    hip_pos = []
    try:
        for f in frames:
            sc.frame_set(f)
            for k, b in feet.items():
                pos[k].append(sole(k, b))
                pb = arm.pose.bones[b.name]
                mid[k].append(tuple(mw @ ((pb.head + pb.tail) * 0.5)))
            hip_pos.append(mw @ arm.pose.bones[hips.name].head)
        sc.frame_set(f1 + 1)
        loop_end = {k: sole(k, b) for k, b in feet.items()}
    finally:
        sc.frame_set(here)
    P = {k: np.array([tuple(v) for v in vs]) for k, vs in pos.items()}
    Hp = np.array([tuple(v) for v in hip_pos])
    ground = a.get("ground_z")
    if ground is None:
        ground = float(min(P[k][:, 2].min() for k in P))
    tol = a["contact_tolerance"] * leg
    travel = float(np.linalg.norm(Hp[-1, :2] - Hp[0, :2]))
    in_place = travel < 0.15 * leg
    issues, add = _issues()
    rows, strikes = [], {}
    down = np.zeros(n, dtype=int)
    stance_speeds = []
    for k, Pk in sorted(P.items()):
        c = Pk[:, 2] < ground + tol
        # a swing foot that only grazes the ground for a frame or two is not a step: keep the contacts at least half as
        # long as the longest
        runs, i = [], 0
        while i < n:
            if c[i]:
                j = i
                while j + 1 < n and c[j + 1]:
                    j += 1
                runs.append((i, j))
                i = j + 1
            else:
                i += 1
        if len(runs) > 1 and c[0] and c[-1]:                 # a contact that wraps round the loop
            runs[0] = (runs[-1][0] - n, runs[0][1])
            runs.pop()
        longest = max((j - i + 1 for i, j in runs), default=0)
        for i, j in runs:
            if j - i + 1 < 0.5 * longest:
                for q in range(i, j + 1):
                    c[q % n] = False
        down += c
        duty = float(c.mean())
        st = [i for i in range(n) if c[i] and not c[i - 1]]
        if st:
            strikes[k] = st[0] / n
        slide = 0.0
        speeds = []
        i = 0
        while i < n:
            if c[i]:
                j = i
                while j + 1 < n and c[j + 1]:
                    j += 1
                if j > i:
                    # the sole point hops from heel to toe as the foot rolls: read the speed off the middle of the foot
                    seg = np.array(mid[k][i:j + 1])[:, :2]
                    if in_place:
                        v = np.linalg.norm(np.diff(seg, axis=0), axis=1)
                        speeds += v.tolist()
                    else:
                        slide = max(slide, float(np.linalg.norm(seg[-1] - seg[0])))
                i = j + 1
            else:
                i += 1
        row = {"foot": k, "bone": feet[k].name, "duty_factor": round(duty, 3), "strike_phase": round(strikes.get(k, -1), 3),
               "lowest_below_ground": rnd(max(0.0, ground - float(Pk[:, 2].min())), 4)}
        if speeds:
            row["stance_speed"] = rnd(float(np.median(speeds)), 5)
            q1, q3 = np.percentile(speeds, [25, 75])
            stance_speeds.append((k, float(np.median(speeds)), float((q3 - q1) / max(1e-9, np.median(speeds)))))
        if not in_place:
            row["slide_in_contact"] = rnd(slide, 4)
            if slide > 0.04 * leg:
                add("medium", "the %s skates %.0f mm while it is planted" % (k, slide * 1000), [arm.name],
                    "Pin the foot while it carries weight (IK on the foot, or key it still) and move the body over it.",
                    "A planted foot that slides is the clearest sign of weightless animation.")
        if duty == 0:
            add("medium", "the %s never touches the ground" % k, [arm.name], "Lower the foot or the root so it plants once per cycle.",
                "A foot that never lands reads as floating.")
        if ground - float(Pk[:, 2].min()) > 0.03 * leg and a.get("ground_z") is not None:
            add("low", "the %s sinks %.0f mm under the ground" % (k, (ground - float(Pk[:, 2].min())) * 1000), [arm.name],
                "Raise the root or shorten the reach.", "Feet through the floor break contact.")
        rows.append(row)
    if in_place and len(stance_speeds) >= 2:
        sp_ = [s for _k, s, _v in stance_speeds]
        spread = (max(sp_) - min(sp_)) / max(1e-9, np.mean(sp_))
        uneven = max(v for _k, _s, v in stance_speeds)
        if spread > 0.2:
            add("medium", "in place, the planted feet move back at different speeds (%.0f%% apart): some will skate when the body moves" % (100 * spread), [arm.name],
                "Every planted foot must travel back at the body's speed: same stride over the same stance time for every leg.",
                "On a treadmill cycle the ground speed is shared; a mismatch becomes foot sliding once root motion is applied.")
        elif uneven > 0.6:
            add("low", "the planted feet do not move at a steady speed", [arm.name], "Key the stance as a straight, even slide back.",
                "Uneven stance speed becomes a stutter when the cycle moves forward.")
    kind, beats = _classify(strikes, len(feet))
    out = {"armature": arm.name, "frames": [frames[0], frames[-1]], "feet": rows, "gait": kind, "beats": beats,
           "in_place": in_place, "root_travel": rnd(travel, 4), "ground_z": rnd(ground, 4), "leg_length": rnd(leg, 4),
           "min_feet_down": int(down.min()), "max_feet_down": int(down.max()),
           "body_bob": rnd(float(np.ptp(Hp[:, 2])), 4)}
    want = a.get("expect")
    if len(feet) == 4:
        if kind.startswith("walk") and down.min() < 2:
            add("medium", "the walk has frames with %d feet on the ground (a walk always has 2 or 3 down)" % down.min(), [arm.name],
                "Lengthen the stance (duty factor about 0.6-0.75 for a walk).", "A walk has no moment of suspension; floating frames read as a hop.")
        if want == "walk" and not kind.startswith("walk"):
            add("medium", "expected a walk, the footfall reads as %s (%d beats)" % (kind, beats), [arm.name],
                "Walk footfall: left hind, left fore, right hind, right fore, a quarter cycle apart.",
                "The footfall order is the first thing an animator checks; a wrong order reads as a limp.")
        if want == "trot" and kind != "trot":
            add("medium", "expected a trot, the footfall reads as %s (%d beats)" % (kind, beats), [arm.name],
                "Trot: diagonal pairs (left hind with right fore) land together, two beats.",
                "A four-beat trot is one of the commonest animal animation errors.")
    elif len(feet) == 2:
        if down.max() == 0:
            add("medium", "neither foot touches the ground", [arm.name], "Lower the root.", "Floating walk.")
        elif kind != "biped walk or run":
            add("low", "the two feet do not alternate half a cycle apart", [arm.name], "Offset the legs by half the cycle.", "An uneven step reads as a limp.")
    if out["body_bob"] < 0.004 * leg:
        add("low", "the body does not rise and fall over the steps", [arm.name], "Let the hips drop as weight lands and rise as the legs pass.",
            "Weight is a property of contact: a body that glides at one height looks weightless.")
    seam = max((loop_end[k] - Vector(P[k][0])).length for k in P)
    out["loop_seam"] = rnd(seam, 4)
    if seam > 0.05 * leg:
        add("low", "the cycle does not loop cleanly: the feet jump %.0f mm from the last frame to the first" % (seam * 1000), [arm.name],
            "Make the first and last keys match (or add a Cycles modifier).", "A pop at the loop shows every cycle.")
    return _finish(issues, **out)



# --------------------------------------------------------------------------------------------- face_shapes_check
def _canon(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


@tool("face_shapes_check")
def face_shapes_check(a):
    objs = [o for o in _meshes(a.get("objects")) if o.data.shape_keys and len(o.data.shape_keys.key_blocks) > 1]
    if not objs:
        raise ToolError("NO_SHAPE_KEYS", "No visible mesh here has shape keys",
                        hint="Facial shapes are shape keys on the head mesh (shape_key action=add).")
    arkit = [n for g in rw.ARKIT.values() for n in g]
    by_canon = {_canon(n): n for n in arkit}
    issues, add = _issues()
    rows = []
    found = {}
    for o in objs:
        kb = o.data.shape_keys.key_blocks
        basis = o.data.shape_keys.reference_key
        nv = len(o.data.vertices)
        B = np.empty(nv * 3)
        basis.data.foreach_get("co", B)
        B = B.reshape(-1, 3)
        M = np.array(o.matrix_world.to_3x3())
        Bw = B @ M.T
        height = float(np.ptp(Bw[:, 2])) or 1.0
        cx = float((Bw[:, 0].min() + Bw[:, 0].max()) / 2)
        facing = a["facing"]
        left_sign = 1.0 if facing == "-Y" else -1.0      # a face looking down -Y has its own left at +X
        for k in kb:
            if k == basis:
                continue
            D = np.empty(nv * 3)
            k.data.foreach_get("co", D)
            D = (D.reshape(-1, 3) - B) @ M.T
            mag = np.linalg.norm(D, axis=1)
            mx = float(mag.max())
            row = {"object": o.name, "shape": k.name, "max_move": rnd(mx, 5)}
            c = _canon(k.name)
            std = by_canon.get(c)
            if std is None:                     # eyeBlink_L, EyeBlinkL, eye_blink_lt ...
                for tail, full in (("lt", "left"), ("rt", "right"), ("l", "left"), ("r", "right")):
                    if c.endswith(tail) and by_canon.get(c[:-len(tail)] + full):
                        std = by_canon[c[:-len(tail)] + full]
                        break
            if std:
                row["arkit"] = std
                found.setdefault(std, []).append(k.name)
                if k.name != std:
                    row["rename_to"] = std
            if mx < 1e-6:
                row["empty"] = True
            else:
                moving = mag > 0.1 * mx
                mean_x = float((Bw[moving, 0] * mag[moving]).sum() / mag[moving].sum()) - cx
                row["moves_side"] = "+X" if mean_x > 0.01 * height else "-X" if mean_x < -0.01 * height else "middle"
                own = ("left" if mean_x * left_sign > 0 else "right") if row["moves_side"] != "middle" else "both"
                row["face_side"] = own
                name_side = "left" if k.name.lower().endswith("left") or re.search(r"(_l$|\.l$|left)", k.name.lower()) else \
                            "right" if k.name.lower().endswith("right") or re.search(r"(_r$|\.r$|right)", k.name.lower()) else None
                if name_side and own != "both" and name_side != own and not k.name.lower().startswith(("eyelookin", "eyelookout")):
                    row["side_flipped"] = True
                if mx > 0.3 * height:
                    row["too_far"] = True
            rows.append(row)
    flipped = [r for r in rows if r.get("side_flipped")]
    empty = [r for r in rows if r.get("empty")]
    rename = [r for r in rows if r.get("rename_to")]
    far = [r for r in rows if r.get("too_far")]
    names = [o.name for o in objs]
    if flipped:
        add("medium", "%d shapes move the other side of the face from their name (e.g. %s moves the face's %s)" % (len(flipped), flipped[0]["shape"], flipped[0]["face_side"]), names,
            "Left and right are the face's own sides (with the face looking down -Y, its left is +X). Swap the pairs or rename them.",
            "Flipped sides are a silent, common bug: capture data drives the wrong eye and nobody notices until it is animated.")
    if empty:
        add("low", "%d shapes move nothing (%s)" % (len(empty), ", ".join(r["shape"] for r in empty[:4])), names,
            "Sculpt them or delete them.", "An empty shape looks like a working control to an animator or a capture app.")
    if rename:
        add("low", "%d shapes are ARKit shapes under another spelling (e.g. %s -> %s)" % (len(rename), rename[0]["shape"], rename[0]["rename_to"]), names,
            "Rename them to the exact ARKit names (camelCase).", "Face capture and engines match blend shapes by exact name.")
    if far:
        add("low", "%d shapes move vertices more than 30%% of the head height (%s)" % (len(far), far[0]["shape"]), names,
            "Check them at 50% and 100%: a facial shape moves millimetres to a few centimetres.", "Runaway vertices tear the face when shapes combine.")
    # pairs should match in strength
    for n in arkit:
        if n.endswith("Left"):
            r_ = n[:-4] + "Right"
            if n in found and r_ in found:
                ml = next(r["max_move"] for r in rows if r["shape"] == found[n][0])
                mr = next(r["max_move"] for r in rows if r["shape"] == found[r_][0])
                if ml and mr and not 0.6 <= ml / mr <= 1.67:
                    add("low", "%s and %s differ in strength (%.1f mm vs %.1f mm)" % (n, r_, ml * 1000, mr * 1000), names,
                        "Mirror one side onto the other, then break symmetry slightly.", "Uneven pairs make a lopsided expression at full strength.")
    have = sorted(found)
    missing = {g: [n for n in ns if n not in found] for g, ns in rw.ARKIT.items()}
    missing = {g: v for g, v in missing.items() if v}
    out = {"objects": names, "shapes": rows, "arkit_found": len(have), "arkit_total": 52,
           "coverage": {g: "%d/%d" % (len([n for n in ns if n in found]), len(ns)) for g, ns in rw.ARKIT.items()},
           "missing": missing}
    if a["standard"] == "arkit" and len(have) < 52:
        sev = "medium" if a.get("target") == "capture" else "low"
        add(sev, "%d of the 52 ARKit shapes are present" % len(have), names,
            "Add the missing shapes (see missing). jawOpen, eyeBlinkLeft/Right and the mouth corners matter most for speech.",
            "Face capture (Live Link Face, ARKit apps) drives exactly these 52 names; missing ones stay still.")
    return _finish(issues, **out)
