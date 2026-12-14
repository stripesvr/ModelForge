"""Four-legged animals for create_creature: one species preset decides the head, ears, tail, legs and coat markings.

Laid out in a box: nose at y = -L/2, rump at y = +L/2 (the tail is extra), front is -Y, paws on z = 0. Each species is a
small table of proportions and colours, so a fox comes out with a narrow snout, tall cupped ears, a big tufted tail with a
white tip, a white chest and muzzle and dark socks, and a bear with a broad head, round ears and a stub tail.
"""
import math
import random

import bmesh
import bpy
from mathutils import Vector, noise

from . import checkpoints, core, geo

SPECIES = {
    #        bulk  leg   snout head  ear(style, height, width)  tail(style, length, radius, droop)
    "fox":  dict(bulk=0.9, leg=0.98, eye=0.105, snout=1.35, head=0.95, ear=("pointed", 0.15, 0.085), tail=("bushy", 0.66, 0.105, 0.55),
                 coat=(0.8, 0.32, 0.06), light=(0.96, 0.93, 0.87), dark=(0.07, 0.05, 0.045), iris=(0.86, 0.55, 0.1),
                 pupil="vslit", snout_w=0.72, rough=0.72,
                 marks=("chest", "muzzle", "socks", "ear_backs", "tail_tip", "cheeks")),
    "wolf": dict(bulk=1.05, leg=1.02, eye=0.1, snout=1.15, head=1.0, ear=("pointed", 0.105, 0.08), tail=("bushy", 0.5, 0.085, 0.85),
                 coat=(0.44, 0.41, 0.37), light=(0.86, 0.82, 0.74), dark=(0.16, 0.14, 0.13), iris=(0.82, 0.62, 0.18),
                 pupil="round", snout_w=0.9, rough=0.75,
                 marks=("chest", "muzzle", "saddle", "cheeks", "tail_tip_dark")),
    "dog":  dict(bulk=1.0, leg=1.06, eye=0.11, snout=1.0, head=1.0, ear=("floppy", 0.12, 0.07), tail=("plain", 0.36, 0.042, -0.6),
                 coat=(0.66, 0.44, 0.22), light=(0.93, 0.86, 0.72), dark=(0.12, 0.08, 0.06), iris=(0.32, 0.2, 0.08),
                 pupil="round", snout_w=1.0, rough=0.7,
                 marks=("chest", "muzzle")),
    "cat":  dict(bulk=0.9, leg=0.82, eye=0.135, snout=0.4, head=1.32, ear=("pointed", 0.085, 0.085), tail=("thin", 0.52, 0.034, -0.9),
                 coat=(0.86, 0.52, 0.22), light=(0.95, 0.88, 0.76), dark=(0.55, 0.26, 0.08), iris=(0.55, 0.72, 0.16),
                 pupil="vslit", snout_w=1.25, rough=0.7,
                 marks=("chest", "muzzle", "stripes")),
    "bear": dict(bulk=1.5, leg=1.08, eye=0.085, snout=0.85, head=1.18, ear=("round", 0.06, 0.07), tail=("stub", 0.08, 0.05, 0.0),
                 coat=(0.3, 0.19, 0.11), light=(0.55, 0.4, 0.27), dark=(0.16, 0.1, 0.06), iris=(0.18, 0.1, 0.05),
                 pupil="round", snout_w=1.1, rough=0.8,
                 marks=("muzzle_light",)),
}


def smooth(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0) if e1 != e0 else 0.0))
    return t * t * (3 - 2 * t)


def seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / max(1e-12, ab.dot(ab))))
    return (p - (a + ab * t)).length, t


def lerp3(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def ear_shell(bm, base, tilt_out, tilt_back, h, w, th, sx):
    """A tall cupped ear: crescent sections that narrow to a point, hollow side facing forward and a little outward."""
    up = Vector((0, 0, 1))
    from mathutils import Matrix
    rot = Matrix.Rotation(math.radians(-tilt_back), 3, "X") @ Matrix.Rotation(math.radians(sx * tilt_out), 3, "Y")
    turn = Matrix.Rotation(math.radians(sx * 22), 3, "Z")       # open side turns a little outward
    m = rot @ turn
    loops = []
    steps = 9
    k = 9
    for i in range(steps + 1):
        t = i / steps
        ww = w * 0.5 * max(0.02, (1 - t) ** 0.85) * (0.55 + 0.45 * smooth(0.0, 0.25, t))   # narrow where it is buried
        c = w * 0.32 * (1 - t) ** 1.2 + 0.0005                  # cup depth
        tt = th * (1 - t * 0.7)
        loop = []
        for j in range(k):                                      # back (outer) curve, left to right
            u = -1 + 2 * j / (k - 1)
            loop.append((u * ww, c * (1 - u * u) + tt * (0.45 + 0.55 * (1 - u * u))))
        for j in range(k - 2, 0, -1):                           # front (inner, hollow) curve, right to left
            u = -1 + 2 * j / (k - 1)
            loop.append((u * ww * 0.86, c * (1 - u * u)))
        z = h * t
        mid = c * 0.6 + tt * 0.5                                 # centre the section on the ear's axis
        loops.append([base + m @ Vector((x, y - mid, z)) for x, y in loop])
    return geo.loft(bm, loops, cap_start=True, cap_end=True)


def build(a, L, rng):
    """Parts, shells, colour and fur fields for one animal. Coordinates are relative to the point under its middle."""
    from .tools_beings import Cap, S
    sp = SPECIES[a.get("species") or "dog"]
    bulk = a.get("bulk") or sp["bulk"]
    leg = a.get("leg_length") or sp["leg"]
    snout = a.get("snout") or sp["snout"]
    head_k = sp["head"]
    ear_style, ear_h, ear_w = sp["ear"]
    ear_style = a.get("ear_style") or ear_style
    tail_style, tail_len, tail_r, droop = sp["tail"]
    tail_style = a.get("tail_style") or tail_style
    if tail_style == "bushy" and sp["tail"][0] != "bushy":
        tail_len, tail_r, droop = 0.55, 0.09, 0.6
    if tail_style in ("thin", "plain") and sp["tail"][0] in ("bushy", "stub"):
        tail_len, tail_r, droop = (0.6, 0.032, -0.8) if tail_style == "thin" else (0.38, 0.042, -0.5)
    if ear_style == "pointed" and sp["ear"][0] != "pointed":
        ear_h, ear_w = 0.11, 0.08
    P = []
    shells = []
    Hb = L * 0.39 * leg                         # height of the body's centre line
    bw = L * 0.21 * bulk                        # body width
    dz = L * 0.32 * bulk ** 0.9                 # chest depth
    # ---- torso: deep chest, tucked waist, rounded hindquarters
    P += [S("body", (0, -L * 0.07, Hb + L * 0.01), (bw * 1.1, L * 0.36, dz)),
          S("body", (0, L * 0.32, Hb + dz * 0.04), (bw * 1.0, L * 0.34, dz * 0.82)),
          Cap("body", (0, -L * 0.05, Hb + dz * 0.15), (0, L * 0.3, Hb + dz * 0.14), dz * 0.32, dz * 0.31),
          S("body", (0, L * 0.13, Hb + dz * 0.14), (bw * 0.82, L * 0.3, dz * 0.52)),           # waist, tucked up
          S("body", (0, -L * 0.09, Hb - dz * 0.12), (bw * 0.9, L * 0.24, dz * 0.8))]           # deep chest (keel)
    # ---- neck and head: skull, cheeks, brow, snout and lower jaw
    snout_len = L * 0.1 * snout
    sw = sp["snout_w"]
    hs = L * 0.185 * head_k                     # skull size
    nose_tip = Vector((0, -L * 0.5, Hb + L * 0.16 * leg ** 0.3))
    hc = nose_tip + Vector((0, snout_len + hs * 0.4, L * 0.03 + hs * 0.08))
    P.append(Cap("body", (0, -L * 0.13, Hb + dz * 0.18), hc + Vector((0, hs * 0.3, -hs * 0.22)), dz * 0.36, hs * 0.34))
    P.append(S("body", hc, (hs * 1.0, hs * 1.08, hs * 0.92)))
    s0 = hc + Vector((0, -hs * 0.32, -hs * 0.16))
    s1 = nose_tip + Vector((0, L * 0.012, 0))
    r0, r1 = hs * 0.3 * sw, L * 0.019 * sw * (1.25 if snout < 0.7 else 1.0)
    P.append(Cap("muzzle", s0, s1, r0, r1))
    j0 = s0 + Vector((0, hs * 0.05, -hs * 0.14))
    j1 = s1 + Vector((0, L * 0.02, -r1 * 0.9))
    P.append(Cap("jaw", j0, j1, r0 * 0.72, r1 * 0.7))
    P.append(S("nose", nose_tip + Vector((0, L * 0.004, r1 * 0.15)), (r1 * 2.3, r1 * 1.6, r1 * 1.7)))
    eyes_at = []
    for sx in (-1, 1):
        P.append(S("body", hc + Vector((sx * hs * 0.32, -hs * 0.08, -hs * 0.12)), (hs * 0.42, hs * 0.55, hs * 0.48)))   # cheek
        P.append(S("body", hc + Vector((sx * hs * 0.2, -hs * 0.3, hs * 0.16)), (hs * 0.3, hs * 0.22, hs * 0.14),
                   rot=(0, sx * 20, 0)))                                                                           # brow
        eyes_at.append((hc + Vector((sx * hs * 0.23, -hs * 0.4, hs * 0.08)), hs * sp["eye"],
                        Vector((sx * (0.4 if snout > 0.8 else 0.3), -0.9, 0.1))))
        if "cheeks" in sp["marks"] or sp["tail"][0] == "bushy":
            # cheek ruff: fur tufts sweeping back and out
            for k_, (dy, dzz) in enumerate(((0.0, -0.22), (0.12, -0.3), (0.22, -0.18))):
                st = hc + Vector((sx * hs * 0.42, hs * dy, hs * dzz))
                en = st + Vector((sx * hs * 0.1, hs * 0.14, -hs * 0.05))
                P.append(Cap("body", st, en, hs * 0.1, hs * 0.045))
    # ---- ears
    ear_spans = []
    for sx in (-1, 1):
        eb = hc + Vector((sx * hs * 0.34, hs * 0.1, hs * 0.3))
        if ear_style == "pointed":
            h, w = L * ear_h * head_k, L * ear_w * head_k
            shells.append(lambda bm, eb=eb, h=h, w=w, sx=sx: ear_shell(bm, eb - Vector((0, 0, h * 0.24)), 20, 10, h * 1.22, w,
                                                                       max(L * 0.016, w * 0.18), sx))
            P.append(S("body", eb + Vector((sx * w * 0.08, 0, h * 0.0)), (w * 0.8, w * 0.5, h * 0.22)))           # fur at the ear base
            ear_spans.append((eb, eb + Vector((sx * h * 0.36, h * 0.17, h * 0.95)), w))
        elif ear_style == "floppy":
            c = hc + Vector((sx * hs * 0.5, hs * 0.1, -hs * 0.08))
            P.append(S("ear", c, (L * 0.028, L * ear_w, L * ear_h), rot=(8, sx * -18, 0)))
            P.append(Cap("ear", eb, c + Vector((0, 0, L * ear_h * 0.35)), L * 0.03, L * 0.02))
            ear_spans.append((c + Vector((0, 0, L * ear_h * 0.5)), c - Vector((0, 0, L * ear_h * 0.5)), L * ear_w))
        else:                                                    # round
            c = eb + Vector((sx * hs * 0.04, 0, hs * 0.06))
            P.append(S("ear", c, (L * ear_w, L * 0.032, L * ear_h), rot=(0, sx * -20, 0)))
            ear_spans.append((c, c + Vector((0, 0, L * ear_h * 0.4)), L * ear_w))
    # ---- legs: shoulder, elbow behind, straight forearm, paw; big thigh, knee forward, hock back
    lw = bulk ** 0.8 * 1.28                     # sturdy legs: thin ones read as stilts
    from . import realworld as _rw
    plantigrade = _rw.SPECIES.get(a.get("species") or "dog", {}).get("posture") == "plantigrade"
    feet = []
    legs_j = []
    for sx in (-1, 1):
        x = sx * bw * 0.36
        sh_ = Vector((x, -L * 0.13, Hb + L * 0.03))
        el = Vector((x, -L * 0.08, Hb * 0.56))
        wr = Vector((x * 0.95, -L * 0.12, Hb * 0.16))
        ft = Vector((x * 0.95, -L * 0.135, L * 0.028))
        if plantigrade:                         # a bear walks on its palms and soles: wrist and heel come down to the ground
            wr = Vector((x * 0.95, -L * 0.115, L * 0.023 * lw))      # capsule radii: the sole rests flat on the ground
            ft = Vector((x * 0.95, -L * 0.185, L * 0.025 * lw))
        P += [S("legs", sh_ + Vector((0, 0, -Hb * 0.14)), (L * 0.085 * lw, L * 0.16, Hb * 0.5)),
              Cap("legs", sh_, el, L * 0.06 * lw, L * 0.036 * lw), Cap("legs", el, wr, L * 0.032 * lw, L * 0.023 * lw),
              Cap("legs", wr, ft, L * 0.023 * lw, L * 0.025 * lw),
              S("legs", ft + Vector((0, -L * 0.024, -L * 0.006)), (L * 0.055 * lw, L * 0.08, L * 0.042))]
        hp = Vector((x, L * 0.3, Hb + L * 0.02))
        kn = Vector((x, L * 0.25, Hb * 0.56))
        hk = Vector((x * 0.95, L * 0.39, Hb * 0.27))
        ft2 = Vector((x * 0.95, L * 0.36, L * 0.028))
        if plantigrade:
            kn = Vector((x, L * 0.255, Hb * 0.5))
            hk = Vector((x * 0.95, L * 0.35, L * 0.022 * lw))
            ft2 = Vector((x * 0.95, L * 0.24, L * 0.025 * lw))
        P += [S("legs", hp + Vector((0, -L * 0.02, -Hb * 0.15)), (L * 0.115 * lw, L * 0.22, Hb * 0.6)),
              Cap("legs", hp, kn, L * 0.07 * lw, L * 0.038 * lw), Cap("legs", kn, hk, L * 0.033 * lw, L * 0.024 * lw),
              Cap("legs", hk, ft2, L * 0.022 * lw, L * 0.025 * lw),
              S("legs", ft2 + Vector((0, -L * 0.024, -L * 0.006)), (L * 0.055 * lw, L * 0.08, L * 0.042))]
        feet += [ft, ft2]
        legs_j.append(dict(side="L" if sx > 0 else "R", shoulder=sh_, elbow=el, wrist=wr, front_foot=ft,
                           hip=hp, stifle=kn, hock=hk, hind_foot=ft2))
    # ---- tail
    t0 = Vector((0, L * 0.47, Hb + dz * 0.22))
    spine = []
    n = 14
    for i in range(n + 1):
        s = i / n
        # out and back, then droop (or rise for a negative droop) with a gentle upturn at the tip
        y = t0.y + L * tail_len * (s * 0.92)
        z = t0.z + L * tail_len * (0.25 * s - droop * 0.55 * s * s + (0.12 * s ** 4 if droop > 0 else 0))
        spine.append(Vector((0, y, z)))
    tail_tufts = []
    if tail_style == "stub":
        P.append(S("body", t0 + Vector((0, L * 0.02, L * 0.01)), (L * tail_r * 1.3, L * tail_r * 1.1, L * tail_r * 1.2)))
        spine = [t0, t0 + Vector((0, L * 0.05, 0))]
        radii = [L * tail_r, L * tail_r]
    else:
        if tail_style == "bushy":
            radii = [L * tail_r * (0.32 + 0.68 * math.sin(math.pi * min(1.0, 0.1 + s * 1.05) ** 0.75)) + L * 0.012
                     for s in (i / n for i in range(n + 1))]
            radii[-1] = L * 0.012
            radii[-2] *= 0.75
        else:
            radii = [L * tail_r * (1.0 - 0.45 * i / n) for i in range(n + 1)]
        for i in range(n):
            P.append(Cap("tail", spine[i], spine[i + 1], radii[i], radii[i + 1]))
        if tail_style == "bushy":
            # fur clumps: pointed tufts lying back along the tail all round it, mirrored left/right
            fr = geo.frames_along(spine)
            for i in range(2, n - 3):
                tg, nn, bb = fr[i]
                r = radii[i]
                for k_ in range(5):
                    ang = math.pi * (k_ + 0.5 + rng.uniform(-0.25, 0.25)) / 5 - math.pi / 2   # right half of the tail
                    off = nn * math.sin(ang) + bb * math.cos(ang)
                    if off.x < 0:
                        off.x = -off.x
                    st = spine[i] + off * r * 0.55
                    en = st + tg * r * rng.uniform(1.1, 1.6) + off * r * 0.42
                    tuft = Cap("tail", st, en, r * 0.42, r * 0.06)
                    P.append(tuft)
                    from .tools_beings import mx
                    P.append(mx(tuft))
                    tail_tufts.append((st, en))
    # ---- coat colours
    coat = tuple(a.get("color") or sp["coat"])
    light = tuple(a.get("belly_color") or sp["light"])
    dark = tuple(a.get("spot_color") or sp["dark"])
    marks = set(sp["marks"]) if a["markings"] else set()
    sock_top = Hb * (0.5 if "socks" in marks else 0.3)
    tip_start = int(n * 0.72)

    def colour(q, nrm):
        col = coat
        # underside always a touch lighter
        under = smooth(0.1, 0.85, -nrm.z) * smooth(Hb * 0.4, Hb * 0.7, q.z)
        col = lerp3(col, light, under * (0.85 if "chest" in marks else 0.35))
        if "saddle" in marks:
            sd = smooth(0.1, 0.7, nrm.z) * smooth(-L * 0.3, -L * 0.12, q.y) * (1 - smooth(L * 0.42, L * 0.55, q.y))
            col = lerp3(col, dark, sd * 0.8)
            col = lerp3(col, light, 0.6 * (1 - smooth(Hb * 0.3, Hb * 0.6, q.z)))       # pale legs
        if "chest" in marks:
            front = smooth(-L * 0.1, -L * 0.22, q.y) * smooth(0.0, -0.5, nrm.y) * smooth(Hb + dz * 0.6, Hb - dz * 0.2, q.z)
            throat = (1 - smooth(hs * 0.2, hs * 0.9, (q - (hc + Vector((0, -hs * 0.05, -hs * 0.45)))).length))
            col = lerp3(col, light, max(front, throat * smooth(0.1, -0.5, nrm.z + nrm.y * 0.3)))
        d_muz, t_muz = seg_dist(q, s0, s1)
        if "muzzle" in marks or "muzzle_light" in marks:
            below = q.z - (s0.z + (s1.z - s0.z) * t_muz)
            if "muzzle_light" in marks:
                m = 1 - smooth(r0 * 0.9, r0 * 1.4, d_muz)
            else:
                m = (1 - smooth(r0 * 1.05, r0 * 1.5, d_muz)) * smooth(r1 * 0.5, -r1 * 0.6, below + abs(q.x) * 0.25)
                dj, _ = seg_dist(q, j0, j1)
                m = max(m, 1 - smooth(r0 * 0.7, r0 * 1.1, dj))
                if "cheeks" in marks:
                    dc = min((q - (hc + Vector((sx * hs * 0.4, -hs * 0.05, -hs * 0.22)))).length for sx in (-1, 1))
                    m = max(m, (1 - smooth(hs * 0.18, hs * 0.32, dc)) * smooth(0.2, -0.3, nrm.z))
            col = lerp3(col, light, m)
        if "socks" in marks:
            col = lerp3(col, dark, (1 - smooth(sock_top * 0.85, sock_top * 1.1, q.z)))
        elif q.z < Hb * 0.25 and "stripes" not in marks:
            col = lerp3(col, light, 0.15 * (1 - smooth(0, Hb * 0.25, q.z)))
        if "stripes" in marks:
            w = math.sin(q.y / L * 34 + noise.noise(q / L * 4) * 0.7 + abs(q.x) / L * 5)
            on_top = smooth(-0.2, 0.5, nrm.z) + (1 - smooth(Hb * 0.2, Hb * 0.8, q.z)) * 0.8
            dt, _ = seg_dist(q, spine[0], spine[-1])
            if dt < L * tail_r * 2.5:
                w = math.sin(q.y / L * 30)
                on_top = 1.0
            col = lerp3(col, dark, smooth(0.35, 0.75, w) * min(1.0, on_top) * (1 - under))
        if "ear_backs" in marks:
            for eb, et, ew in ear_spans:
                d, t = seg_dist(q, eb, et)
                if d < ew * 0.9 and t > 0.1:
                    back = smooth(-0.1, 0.4, nrm.y)
                    col = lerp3(col, dark, back * smooth(0.1, 0.35, t))
                    col = lerp3(col, light, (1 - back) * 0.85 * smooth(0.15, 0.3, t) * (1 - smooth(0.85, 0.95, t)))
        elif ear_style == "pointed":
            for eb, et, ew in ear_spans:
                d, t = seg_dist(q, eb, et)
                if d < ew * 0.9 and t > 0.15:
                    inner = smooth(0.1, -0.4, nrm.y)
                    col = lerp3(col, (0.9, 0.62, 0.6) if a.get("species") == "cat" else lerp3(light, coat, 0.3),
                                inner * 0.8 * (1 - smooth(0.8, 0.95, t)))
        if ("tail_tip" in marks or "tail_tip_dark" in marks) and len(spine) > 3:
            dt, tt = seg_dist(q, spine[tip_start], spine[-1])
            best = min(seg_dist(q, spine[i], spine[i + 1])[0] - radii[i] for i in range(len(spine) - 1))
            if best < L * 0.06:
                yrel = (q - spine[tip_start]).dot((spine[-1] - spine[tip_start]).normalized())
                col = lerp3(col, light if "tail_tip" in marks else dark, smooth(-L * 0.02, L * 0.03, yrel))
        return col

    def fur(q):
        """How strongly the coat is tufted at q (0..1)."""
        f = 0.0
        if tail_style == "bushy":
            d = min(seg_dist(q, spine[i], spine[i + 1])[0] - radii[i] for i in range(len(spine) - 1))
            f = max(f, 0.35 * (1 - smooth(L * 0.01, L * 0.05, d)))       # soft: strong noise reads as lumps
        if sp["tail"][0] == "bushy":
            f = max(f, (1 - smooth(L * 0.02, L * 0.08, abs(q.y + L * 0.22))) * smooth(Hb - dz * 0.4, Hb, q.z) * 0.6)
        return f

    lip = []
    for i in range(7, -1, -1):           # left lip line, back to front, then the right side front to back
        t = 0.2 + 0.8 * i / 7
        c = s0 + (s1 - s0) * t
        r = r0 + (r1 - r0) * t
        lip.append(c + Vector((-math.sin(math.radians(58)) * r, 0, -math.cos(math.radians(58)) * r)))
    lip += [Vector((-p.x, p.y, p.z)) for p in reversed(lip[:-1])]
    def fur_region(q):
        """Vectorised (numpy rows of x, y, z): where fur() can be non-zero."""
        y, z = q[:, 1], q[:, 2]
        return (y > L * 0.42) | ((y > -L * 0.36) & (y < -L * 0.1) & (z > Hb - dz * 0.6))

    return dict(P=P, shells=shells, fur_region=fur_region, eyes_at=eyes_at, mouth=lip, colour=colour, fur=fur, Hb=Hb, iris=sp["iris"],
                pupil=sp["pupil"], rough=sp["rough"], spine=spine, radii=radii, feet=feet, ear_spans=ear_spans, hc=hc, hs=hs,
                muzzle=(s0, s1, r0, r1), nose=nose_tip, dz=dz, tail_style=tail_style, marks=marks,
                species=a.get("species") or "dog", legs=legs_j, bw=bw, L=L)


FUR_LENGTH = {"fox": 0.045, "wolf": 0.05, "dog": 0.028, "cat": 0.03, "bear": 0.06}     # body fur length per metre of body


def _smooth_np(e0, e1, x):
    import numpy as np
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _seg_np(p, a, b):
    """Distance from points p (n,3) to segment a-b, and the position t along it."""
    import numpy as np
    ab = np.array(b - a)
    t = np.clip(((p - np.array(a)) @ ab) / max(1e-12, float(ab @ ab)), 0.0, 1.0)
    return np.linalg.norm(p - (np.array(a) + t[:, None] * ab), axis=1), t


def fur_fields(Q, L, base):
    """Length factor and comb direction over the body, for fur.grow (points are world space, base is the animal's
    origin). Short on the face, paws and ears, none on the nose and round the eyes, long on a bushy tail and ruff."""
    import numpy as np
    base = np.array(base)
    Hb, hs, dz = Q["Hb"], Q["hs"], Q["dz"]
    hc = np.array(Q["hc"])
    s0, s1, r0, r1 = Q["muzzle"]
    spine, radii = Q["spine"], Q["radii"]
    tail_k = {"bushy": 2.4, "thin": 0.55, "plain": 0.8, "stub": 1.4}[Q["tail_style"]]
    ruff = 1.45 if Q["species"] in ("fox", "wolf") else 1.0

    def tail_dist(q):
        best = np.full(len(q), 1e9)
        dirs = np.zeros((len(q), 3))
        for i in range(len(spine) - 1):
            d, _ = _seg_np(q, spine[i], spine[i + 1])
            d = d - radii[i]
            m = d < best
            best[m] = d[m]
            seg = np.array(spine[i + 1] - spine[i])
            dirs[m] = seg / max(1e-9, np.linalg.norm(seg))
        return best, dirs

    def length_fn(p, n):
        q = p - base
        z = q[:, 2]
        f = np.ones(len(q))
        legs = 1 - _smooth_np(Hb * 0.35, Hb * 0.85, z)
        f *= 1 - 0.62 * legs
        f *= 0.25 + 0.75 * _smooth_np(0.0, Hb * 0.12, z)                     # short round the paws, nothing drags
        head = 1 - _smooth_np(hs * 0.45, hs * 0.85, np.linalg.norm(q - hc, axis=1))
        f *= 1 - 0.55 * head
        dm, _ = _seg_np(q, s0, s1)
        f *= 1 - 0.78 * (1 - _smooth_np(r0 * 0.9, r0 * 1.6, dm))
        f *= _smooth_np(r1 * 1.3, r1 * 2.4, np.linalg.norm(q - np.array(Q["nose"]), axis=1))
        for c, r, _look in Q["eyes_at"]:
            f *= _smooth_np(r * 1.15, r * 2.2, np.linalg.norm(q - np.array(c), axis=1))
        for eb, et, ew in Q["ear_spans"]:
            de, te = _seg_np(q, eb, et)
            f *= 1 - 0.7 * (1 - _smooth_np(ew * 0.6, ew * 1.1, de)) * _smooth_np(0.05, 0.25, te)
        if ruff > 1:
            chest = (1 - _smooth_np(L * 0.06, L * 0.16, np.abs(q[:, 1] + L * 0.2))) * _smooth_np(Hb - dz * 0.6, Hb, z)
            f *= 1 + (ruff - 1) * chest * (1 - head)
        td, _ = tail_dist(q)
        on_tail = (1 - _smooth_np(L * 0.005, L * 0.04, td)) * _smooth_np(L * 0.36, L * 0.46, q[:, 1])
        f = f * (1 - on_tail) + tail_k * on_tail
        return f

    def comb_fn(p, n):
        q = p - base
        z = q[:, 2]
        d = np.tile(np.array([0.0, 1.0, -0.35]), (len(q), 1))
        legs = (1 - _smooth_np(Hb * 0.35, Hb * 0.85, z))[:, None]
        d = d * (1 - legs) + np.array([0.0, 0.15, -1.0]) * legs
        td, tdir = tail_dist(q)
        on_tail = ((1 - _smooth_np(L * 0.005, L * 0.05, td)) * _smooth_np(L * 0.36, L * 0.46, q[:, 1]))[:, None]
        d = d * (1 - on_tail) + tdir * on_tail
        return d

    return length_fn, comb_fn


def _gather(acc, bm):
    """Append a small bmesh's vertices and faces to the running lists (fast: never grows one big bmesh)."""
    off = len(acc[0])
    acc[0].extend(tuple(v.co) for v in bm.verts)
    bm.verts.index_update()
    acc[1].extend(tuple(v.index + off for v in f.verts) for f in bm.faces)
    bm.free()


def fuse_with_shells(name, parts, shells, voxel, smooth_passes):
    """blob_blockout with extra closed meshes (ears) fused into the same skin."""
    from .tools_craft import _capsule, prim_segments
    from mathutils import Euler, Matrix
    acc = ([], [])
    for p in parts:
        bm = bmesh.new()
        if p.kind == "capsule":
            r1 = p.k.get("end_radius", p.k["radius"])
            _capsule(bm, p.k["start"], p.k["end"], p.k["radius"], r1, seg=prim_segments(max(p.k["radius"], r1), voxel))
        else:
            rot = Matrix.Identity(4)
            if p.k.get("rotation_deg"):
                rot = Euler([math.radians(v) for v in p.k["rotation_deg"]], "XYZ").to_matrix().to_4x4()
            s = p.k["size"]
            m = Matrix.Translation(p.k["center"]) @ rot @ Matrix.Diagonal((s[0] / 2, s[1] / 2, s[2] / 2, 1.0))
            seg = prim_segments(max(s) / 2, voxel)
            bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=1.0, matrix=m)
        _gather(acc, bm)
    for sh in shells:
        bm = bmesh.new()
        sh(bm)
        _gather(acc, bm)
    me = bpy.data.meshes.new(name)
    me.from_pydata(acc[0], [], acc[1])
    me.update()
    ob = bpy.data.objects.new(name, me)
    core.scene().collection.objects.link(ob)
    core.set_active(ob)
    core.view_layer().update()
    core.run("voxel_remesh", object=ob.name, voxel_size=voxel, smooth_shading=True)
    if smooth_passes:
        taubin(ob.data, 20)
    return ob


def taubin(me, iterations, lam=0.55, mu=-0.58):
    """Taubin smoothing: a shrink step then an inflate step, so voxel stair-steps vanish without the body (or thin ears)
    shrinking."""
    import numpy as np
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    ed = np.empty(len(me.edges) * 2, dtype=np.int64)
    me.edges.foreach_get("vertices", ed)
    a, b = ed[0::2], ed[1::2]
    deg = np.bincount(a, minlength=n) + np.bincount(b, minlength=n)
    deg = np.maximum(deg, 1)[:, None]
    for _ in range(iterations):
        for f in (lam, mu):
            acc = np.zeros_like(co)
            np.add.at(acc, a, co[b])
            np.add.at(acc, b, co[a])
            co += f * (acc / deg - co)
    me.vertices.foreach_set("co", co.ravel().astype(np.float32))
    me.update()


def _arrays(me):
    import numpy as np
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    nr = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("normal", nr)
    return co.reshape(-1, 3), nr.reshape(-1, 3)


def tuft(ob, base, fur, L, region=None):
    """Push the surface in and out in clumps where fur() says the coat is fluffy, stretched along the body (Y)."""
    import numpy as np
    me = ob.data
    co, nr = _arrays(me)          # object space; the body has an identity transform when this runs
    off = np.array(ob.matrix_world.translation - base, dtype=np.float32)
    q_all = co + off
    idx = np.arange(len(co)) if region is None else np.nonzero(region(q_all))[0]
    amp = L * 0.011
    for i in idx:
        q = Vector(q_all[i])
        f = fur(q)
        if f <= 0.0:
            continue
        s = Vector((q.x / (L * 0.025), q.y / (L * 0.07), q.z / (L * 0.025)))
        d = noise.noise(s) * 0.7 + noise.noise(s * 2.3) * 0.3
        co[i] += nr[i] * (amp * f * (d + 0.15))
    me.vertices.foreach_set("co", co.ravel())
    me.update()


def coat_material(name, rough, scale):
    """Fur: the painted 'coat' colours, a little uneven, with a soft sheen and fine strand bump."""
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = bpy.data.materials.new(name)
    checkpoints.note_new("materials", mat.name)
    mat.use_nodes = True
    nt = mat.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    attr = nt.nodes.new("ShaderNodeVertexColor")
    attr.layer_name = "coat"
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0 / scale, 0.6 / scale, 1.0 / scale)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 14.0
    nz.inputs["Detail"].default_value = 3.0
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    vary = nt.nodes.new("ShaderNodeMapRange")
    vary.inputs["To Min"].default_value = 0.88
    vary.inputs["To Max"].default_value = 1.08
    nt.links.new(nz.outputs["Fac"], vary.inputs["Value"])
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs["Factor"].default_value = 1.0
    nt.links.new(attr.outputs["Color"], mul.inputs[6])
    nt.links.new(vary.outputs["Result"], mul.inputs[7])
    nt.links.new(mul.outputs[2], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    for key, val in (("Sheen Weight", 0.2), ("Sheen Roughness", 0.4), ("Subsurface Weight", 0.04), ("Specular IOR Level", 0.3)):
        if key in b.inputs:
            b.inputs[key].default_value = val
    # strands: fine noise stretched along the body
    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 260.0
    n2.inputs["Detail"].default_value = 2.0
    nt.links.new(mp.outputs["Vector"], n2.inputs["Vector"])
    bp = nt.nodes.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.2
    bp.inputs["Distance"].default_value = 0.002 * scale
    nt.links.new(n2.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    mat.diffuse_color = (0.5, 0.3, 0.15, 1.0)
    return mat


def paint_coat(ob, base, colour):
    me = ob.data
    attr = me.color_attributes.get("coat") or me.color_attributes.new("coat", "FLOAT_COLOR", "POINT")
    co, nr = _arrays(me)
    mw = ob.matrix_world
    n3 = mw.to_3x3()
    out = []
    for c, n in zip(co, nr):
        q = mw @ Vector(c) - base
        out.extend(core.to_linear(list(colour(q, (n3 @ Vector(n)).normalized())) + [1.0]))
    attr.data.foreach_set("color", out)
    me.color_attributes.active_color = attr


# ------------------------------------------------------------------------------------------------ rig and gaits
# Species facts used by the rig and the checks: foot posture, ground digits, shoulder height range (m), body length
# (point of shoulder to buttock, roughly nose-to-rump minus head and neck) over shoulder height, gallop type.
DEFAULT_LENGTH = {"fox": 0.65, "wolf": 1.15, "dog": 0.85, "cat": 0.46, "bear": 1.6}   # nose to rump, metres


def rig_bones(Q, off):
    """The 34-bone game rig for a four-legged animal (root on the floor, scapula that slides, 2 spine bones and a chest,
    2 neck bones, head, jaw hinged under the eye, one bone per ear, a 5-bone tail (2 for a stub), and per leg
    scapula/upper_arm/forearm/front_paw/front_toe and thigh/shin/hind_paw/hind_toe). Positions are Q's plus `off`."""
    L, Hb, dz, hc, hs = Q["L"], Q["Hb"], Q["dz"], Q["hc"], Q["hs"]
    B = []

    def bone(nm, h, t, parent=None):
        B.append({"name": nm, "head": list(Vector(h) + off), "tail": list(Vector(t) + off), "parent": parent})

    top = Hb + dz * 0.15
    bone("root", (0, L * 0.05, 0), (0, -L * 0.15, 0))
    bone("hips", (0, L * 0.30, top), (0, L * 0.19, top + dz * 0.02), "root")
    bone("spine.001", (0, L * 0.19, top + dz * 0.02), (0, L * 0.07, top + dz * 0.03), "hips")
    bone("spine.002", (0, L * 0.07, top + dz * 0.03), (0, -L * 0.04, top + dz * 0.04), "spine.001")
    bone("chest", (0, -L * 0.04, top + dz * 0.04), (0, -L * 0.13, top + dz * 0.05), "spine.002")
    nb = Vector((0, -L * 0.13, top + dz * 0.05))
    hb = hc + Vector((0, hs * 0.3, -hs * 0.18))
    mid = nb.lerp(hb, 0.5) + Vector((0, 0, dz * 0.04))
    bone("neck.001", nb, mid, "chest")
    bone("neck.002", mid, hb, "neck.001")
    bone("head", hb, Q["nose"] + Vector((0, L * 0.02, hs * 0.1)), "neck.002")
    s0, s1, r0, r1 = Q["muzzle"]
    hinge = hc + Vector((0, hs * 0.08, -hs * 0.3))            # under and behind the eye, as in dogs and cats
    chin = s1 + Vector((0, L * 0.03, -r1 * 1.1))
    bone("jaw", hinge, chin, "head")
    for (st, en, _w), side in zip(Q["ear_spans"], ("R", "L")):
        bone("ear." + side, st, en, "head")
    spine = Q["spine"]
    nt = 2 if Q["tail_style"] == "stub" else 5
    pts = [spine[min(len(spine) - 1, round(i * (len(spine) - 1) / nt))] for i in range(nt + 1)]
    parent = "hips"
    for i in range(nt):
        nm = "tail.%03d" % (i + 1)
        bone(nm, pts[i], pts[i + 1] if (pts[i + 1] - pts[i]).length > 1e-5 else pts[i] + Vector((0, L * 0.03, 0)), parent)
        parent = nm
    for J in Q["legs"]:
        sd = J["side"]
        sx = 1 if sd == "L" else -1
        blade = Vector((J["shoulder"].x * 0.6, J["shoulder"].y + L * 0.04, top + dz * 0.22))
        bone("scapula." + sd, blade, J["shoulder"], "chest")
        bone("upper_arm." + sd, J["shoulder"], J["elbow"], "scapula." + sd)
        bone("forearm." + sd, J["elbow"], J["wrist"], "upper_arm." + sd)
        bone("front_paw." + sd, J["wrist"], J["front_foot"], "forearm." + sd)
        bone("front_toe." + sd, J["front_foot"], J["front_foot"] + Vector((0, -L * 0.06, -L * 0.018)), "front_paw." + sd)
        bone("thigh." + sd, J["hip"], J["stifle"], "hips")
        bone("shin." + sd, J["stifle"], J["hock"], "thigh." + sd)
        bone("hind_paw." + sd, J["hock"], J["hind_foot"], "shin." + sd)
        bone("hind_toe." + sd, J["hind_foot"], J["hind_foot"] + Vector((0, -L * 0.06, -L * 0.018)), "hind_paw." + sd)
        del sx
    return B


# footfall: the phase at which each foot strikes. Walk (lateral sequence, 4 beats): left hind, left fore, right hind,
# right fore, a quarter cycle apart. Trot (2 beats): diagonal pairs together.
GAITS = {"walk": ({"hind.L": 0.0, "front.L": 0.25, "hind.R": 0.5, "front.R": 0.75}, 0.68, 0.30, 0.055),
         "trot": ({"hind.L": 0.0, "front.R": 0.0, "hind.R": 0.5, "front.L": 0.5}, 0.45, 0.42, 0.075)}
#                                                                                  duty  stride lift (x body length)


def _two_bone(A, C, l1, l2, bend):
    """Middle joint of a 2-bone chain from A reaching for C in the plane of `bend` (a vector the joint bows toward)."""
    d = C - A
    dist = d.length
    if dist < 1e-9:
        return A + bend.normalized() * l1, C
    dist_c = min(dist, (l1 + l2) * 0.999)
    dist_c = max(dist_c, abs(l1 - l2) * 1.001 + 1e-9)
    u = d / dist
    C = A + u * dist_c
    a = (l1 * l1 - l2 * l2 + dist_c * dist_c) / (2 * dist_c)
    h = math.sqrt(max(0.0, l1 * l1 - a * a))
    w = bend - u * bend.dot(u)
    w = w.normalized() if w.length > 1e-9 else Vector((0, 1, 0))
    return A + u * a + w * h, C


def animate_gait(arm, gait="walk", frames=32, start=1):
    """Key an in-place loop on a rig made by rig_bones: each foot plants and moves back at one steady speed while it
    is on the ground, then lifts and swings forward; the back rises and falls, the head nods, the tail sways. Every
    frame is keyed (no IK constraints), so it exports as it plays."""
    from mathutils import Matrix, Quaternion
    order, duty, stride_k, lift_k = GAITS[gait]
    bones = arm.data.bones
    L = (bones["hips"].head_local - bones["chest"].tail_local).length / 0.43
    stride, lift = stride_k * L, lift_k * L
    Rest = {b.name: b.matrix_local.copy() for b in bones}
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    legs = []
    for sd in ("L", "R"):
        legs.append(("front." + sd, "upper_arm." + sd, "forearm." + sd, "front_paw." + sd, Vector((0, 1, 0))))   # elbow bows back
        legs.append(("hind." + sd, "thigh." + sd, "shin." + sd, "hind_paw." + sd, Vector((0, -1, 0))))         # stifle bows forward

    # a stride the legs can reach: a straightened leg would lift the planted paw off the ground (and shorten the stance)
    # the body carries itself a little lower than standing (legs flexed a few percent) so the legs can reach the stride
    bob_max = (0.012 if gait == "walk" else 0.02) * L
    crouch = 0.0
    for key, upper, lower, paw, bend in legs:
        A0, C0 = bones[upper].head_local, bones[paw].head_local
        R = 0.97 * (bones[upper].length + bones[lower].length)
        reach = stride / 2 + abs(C0.y - A0.y)
        need = A0.z - C0.z + bob_max - math.sqrt(max(0.0, R * R - reach * reach)) if R > reach else A0.z - C0.z
        crouch = max(crouch, min(need, 0.11 * (A0.z - C0.z)))
    for key, upper, lower, paw, bend in legs:
        A0, C0 = bones[upper].head_local, bones[paw].head_local
        R = 0.97 * (bones[upper].length + bones[lower].length)
        dz = A0.z - C0.z + bob_max - crouch
        if R > dz:
            stride = min(stride, 2 * max(0.05 * L, math.sqrt(R * R - dz * dz) - abs(C0.y - A0.y)))

    def foot_offset(phase):
        """(dy, dz) of the foot from its rest place at this phase of its own cycle (0 = strike, forward)."""
        p = phase % 1.0
        if p < duty:                                      # stance: from front to back at constant speed
            return -stride / 2 + stride * p / duty, 0.0
        s = (p - duty) / (1 - duty)                       # swing: back to front along a smooth arc
        e = 0.5 - 0.5 * math.cos(math.pi * s)
        return stride / 2 - stride * e, lift * math.sin(math.pi * s) ** 0.8

    def solve(name, P):
        """Pose matrix (armature space) -> basis for a bone, given its parent's pose matrix in P."""
        b = bones[name]
        Rb = Rest[name]
        if b.parent is None:
            return Rb.inverted() @ P[name]
        Rp = Rest[b.parent.name]
        return (Rp.inverted() @ Rb).inverted() @ P[b.parent.name].inverted() @ P[name]

    def aim(name, head, tail):
        Rb = Rest[name]
        b = bones[name]
        q = (b.tail_local - b.head_local).rotation_difference(tail - head)
        return Matrix.Translation(head) @ (q.to_matrix() @ Rb.to_3x3()).to_4x4()

    def follow(name, P):
        """Pose matrix of a bone that just rides on its (already posed) parent."""
        b = bones[name]
        Rp = Rest[b.parent.name]
        return P[b.parent.name] @ Rp.inverted() @ Rest[name]

    keyed = set()
    for f in range(frames + 1):          # the last key repeats the first, so the Cycles modifier loops exactly `frames`
        t = f / frames
        P = {}
        bob = (0.012 if gait == "walk" else 0.02) * L * math.cos(4 * math.pi * t) - crouch
        sway = math.radians(3.0 if gait == "walk" else 1.0) * math.sin(2 * math.pi * t)
        P["root"] = Rest["root"].copy()
        hips_rest = Rest["hips"]
        hd0 = hips_rest.translation.copy()
        P["hips"] = Matrix.Translation((0, 0, bob)) @ Matrix.Translation(hd0) @ Matrix.Rotation(sway, 4, "Z") @ Matrix.Translation(-hd0) @ hips_rest
        for nm, rot in (("spine.001", -sway * 0.5), ("spine.002", -sway * 0.5), ("chest", -sway * 0.6)):
            base = follow(nm, P)
            hd = base.translation.copy()
            P[nm] = Matrix.Translation(hd) @ Matrix.Rotation(rot, 4, "Z") @ Matrix.Translation(-hd) @ base
        nod = math.radians(2.5 if gait == "walk" else 1.5) * math.cos(4 * math.pi * t + 0.6)
        for nm in ("neck.001", "neck.002", "head", "jaw", "ear.L", "ear.R"):
            if nm not in bones:
                continue
            base = follow(nm, P)
            if nm == "neck.001":
                hd = base.translation.copy()
                ax = (base.to_3x3() @ Vector((1, 0, 0))).normalized()
                base = Matrix.Translation(hd) @ Matrix.Rotation(nod, 4, ax) @ Matrix.Translation(-hd) @ base
            P[nm] = base
        tails = sorted(n for n in bones.keys() if n.startswith("tail."))
        for i, nm in enumerate(tails):
            base = follow(nm, P)
            hd = base.translation.copy()
            ang = math.radians(6.0 + 3.0 * i) * math.sin(2 * math.pi * t - 0.7 * (i + 1))
            P[nm] = Matrix.Translation(hd) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Translation(-hd) @ base
        for key, upper, lower, paw, bend in legs:
            sd = key[-1]
            if key.startswith("front"):
                P["scapula." + sd] = follow("scapula." + sd, P)
            dy, dzf = foot_offset(t - order[key])
            pb_paw = bones[paw]
            foot_rest, joint_rest = pb_paw.tail_local, pb_paw.head_local
            foot = foot_rest + Vector((0, dy, dzf))
            # the paw bone tilts back in the swing (the foot folds), and stays at its rest angle on the ground
            vrest = joint_rest - foot_rest
            flat = abs(vrest.z) < abs(vrest.y)               # a plantigrade sole: the heel peels up first in the swing
            fold = 0.0 if dzf == 0.0 else math.radians(35 if key.startswith("front") else 20) * min(1.0, dzf / max(1e-9, lift)) * (1 if key.startswith("front") or flat else -1)
            v = Matrix.Rotation(fold, 3, "X") @ vrest
            Cn = foot + v
            ub = bones[upper]
            A = (P[ub.parent.name] @ Rest[ub.parent.name].inverted() @ ub.head_local.to_4d()).to_3d()
            l1, l2 = ub.length, bones[lower].length
            B_, Cn2 = _two_bone(A, Cn, l1, l2, bend)
            P[upper] = aim(upper, A, B_)
            P[lower] = aim(lower, B_, Cn2)
            P[paw] = aim(paw, Cn2, Cn2 - v)
            toe = paw.replace("paw", "toe")
            P[toe] = follow(toe, P)
        fr = start + f
        for nm, M in P.items():
            pb = arm.pose.bones[nm]
            basis = solve(nm, P)
            loc, rot, _sc = basis.decompose()
            pb.rotation_quaternion = rot
            pb.keyframe_insert("rotation_quaternion", frame=fr)
            if nm in ("hips",) or loc.length > 1e-6:
                pb.location = loc
                pb.keyframe_insert("location", frame=fr)
            keyed.add(nm)
    from .tools_anim import fcurve_sets
    for _bag, curves in fcurve_sets(arm):
        for fc in curves:
            if not any(m.type == "CYCLES" for m in fc.modifiers):
                fc.modifiers.new("CYCLES")
    sc = core.scene()
    sc.frame_start, sc.frame_end = start, start + frames - 1
    sc.frame_set(start)
    return {"gait": gait, "frames": frames, "duty_factor": duty, "stride": round(stride, 4), "crouch": round(crouch, 4), "footfall": order, "keyed_bones": len(keyed)}
